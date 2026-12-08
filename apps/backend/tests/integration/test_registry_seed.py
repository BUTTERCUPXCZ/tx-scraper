import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update

from app.cli import CONFIG_DIR, main
from app.dto.registry_seed import RegistrySeed
from app.models import LawRegistry, RegistryLink, Source
from app.services.registry.seed import RegistrySeedService

REGISTRY_JSON = CONFIG_DIR / "law_registry.json"
LINKS_JSON = CONFIG_DIR / "amendment_links.json"


def project_seed() -> RegistrySeed:
    return RegistrySeed.load(REGISTRY_JSON, LINKS_JSON)


def raw_seed() -> dict:
    registry = json.loads(REGISTRY_JSON.read_text())
    return {**registry, "links": json.loads(LINKS_JSON.read_text())["links"]}


def count(session_factory, model) -> int:
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(model))


# -- the project's own config files -----------------------------------------------------------


def test_project_seed_files_are_valid_and_complete():
    seed = project_seed()
    assert len(seed.entries) == 37
    assert len(seed.links) == 16
    assert {e.category for e in seed.entries} == {
        "core_customs", "trade_taxation", "agri_import_export", "regulated_commodities", "export_ecozones",
    }
    assert {"RA 7042", "RA 11647"} <= {e.identifier for e in seed.entries}
    assert {s.key: s.allowed_hosts for s in seed.sources} == {
        "lawphil": ["lawphil.net"], "elibrary": ["elibrary.judiciary.gov.ph"],
    }
    # every Act is on Lawphil today; a fallback address is recorded only for one that is not (docs/SPEC-elibrary-fallback.md)
    assert all(e.fallback_url is None for e in seed.entries)


# -- seeding ----------------------------------------------------------------------------------


def test_seeding_twice_inserts_once(session_factory):
    service = RegistrySeedService(session_factory)

    first = service.seed(project_seed())
    second = service.seed(project_seed())

    assert (first.sources_added, first.entries_added, first.links_added) == (2, 37, 16)
    assert (second.sources_added, second.entries_added, second.links_added) == (0, 0, 0)
    assert (second.entries_kept, second.links_kept) == (37, 16)
    assert count(session_factory, Source) == 2
    assert count(session_factory, LawRegistry) == 37
    assert count(session_factory, RegistryLink) == 16


def test_seeded_links_are_unverified_and_from_seed(session_factory):
    RegistrySeedService(session_factory).seed(project_seed())

    with session_factory() as session:
        links = session.scalars(select(RegistryLink)).all()
    assert {(link.verified, link.origin) for link in links} == {(False, "seed")}


def test_user_changes_survive_reseeding(session_factory):
    service = RegistrySeedService(session_factory)
    service.seed(project_seed())
    with session_factory.begin() as session:
        session.execute(update(LawRegistry).where(LawRegistry.identifier == "RA 10863").values(enabled=False, priority="P2"))
        session.execute(update(RegistryLink).values(verified=True, reviewer_label="reviewer"))

    service.seed(project_seed())

    with session_factory() as session:
        act = session.scalar(select(LawRegistry).where(LawRegistry.identifier == "RA 10863"))
        verified = session.scalars(select(RegistryLink.verified)).all()
    assert (act.enabled, act.priority) == (False, "P2")
    assert all(verified)


def test_new_seed_entries_are_added_to_an_existing_registry(session_factory):
    data = raw_seed()
    smaller = {**data, "entries": data["entries"][:-1], "links": [l for l in data["links"] if data["entries"][-1]["identifier"] not in (l["source"], l["target"])]}
    service = RegistrySeedService(session_factory)
    service.seed(RegistrySeed.model_validate(smaller))

    report = service.seed(project_seed())

    assert report.entries_added == 1
    assert count(session_factory, LawRegistry) == 37


def test_decision_entries_are_accepted():
    data = raw_seed()
    data["entries"].append({
        "source_key": "lawphil", "jurisdiction": "PH", "document_type": "decision", "identifier": "G.R. No. 180046",
        "year": 2009, "category": "core_customs", "priority": "P1",
        "target_url": "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html",
    })
    assert RegistrySeed.model_validate(data).entries[-1].document_type == "decision"


# -- E-Library fallback address ---------------------------------------------------------------

ELIBRARY_RA_10863 = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"


def _seed_with_fallback(identifier: str = "RA 10863", url: str = ELIBRARY_RA_10863) -> RegistrySeed:
    data = copy.deepcopy(raw_seed())
    next(e for e in data["entries"] if e["identifier"] == identifier)["fallback_url"] = url
    return RegistrySeed.model_validate(data)


def fallback_of(session_factory, identifier: str) -> str | None:
    with session_factory() as session:
        return session.scalar(select(LawRegistry.fallback_url).where(LawRegistry.identifier == identifier))


def test_a_new_entry_gets_its_fallback_address(session_factory):
    RegistrySeedService(session_factory).seed(_seed_with_fallback())
    assert fallback_of(session_factory, "RA 10863") == ELIBRARY_RA_10863
    assert fallback_of(session_factory, "RA 9280") is None


def test_fallback_url_is_normalized_like_any_allowed_url():
    seed = _seed_with_fallback(url="https://ELibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014#x")
    assert next(e for e in seed.entries if e.identifier == "RA 10863").fallback_url == ELIBRARY_RA_10863


def test_reseeding_never_changes_an_existing_entrys_fallback(session_factory):
    """Existing entries are never updated (user choices win): a fallback the user set or cleared survives, and an
    address added to the seed later does not reach an entry already in the registry."""
    service = RegistrySeedService(session_factory)
    service.seed(_seed_with_fallback())
    with session_factory.begin() as session:
        session.execute(update(LawRegistry).where(LawRegistry.identifier == "RA 10863").values(fallback_url=None))
    service.seed(_seed_with_fallback())
    service.seed(_seed_with_fallback("RA 9280", "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/1"))
    assert fallback_of(session_factory, "RA 10863") is None
    assert fallback_of(session_factory, "RA 9280") is None


def test_a_decision_cannot_have_a_fallback_address():
    data = copy.deepcopy(raw_seed())
    data["entries"].append({
        "source_key": "lawphil", "jurisdiction": "PH", "document_type": "decision", "identifier": "G.R. No. 180046",
        "year": 2009, "category": "core_customs", "priority": "P1",
        "target_url": "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html",
        "fallback_url": ELIBRARY_RA_10863,
    })
    with pytest.raises(ValidationError, match="Republic Acts"):
        RegistrySeed.model_validate(data)


# -- rejected seeds ---------------------------------------------------------------------------


def _mutated(change) -> dict:
    data = copy.deepcopy(raw_seed())
    change(data)
    return data


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda d: d["entries"][0].update(target_url="http://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html"), id="http"),
        pytest.param(lambda d: d["entries"][0].update(target_url="https://evil.com/statutes/repacts/ra2016/ra_10863_2016.html"), id="host"),
        pytest.param(lambda d: d["entries"][0].update(target_url="https://lawphil.net/statutes/repacts/ra2016/ra_10864_2016.html"), id="url-names-other-act"),
        pytest.param(lambda d: d["entries"][0].update(year=2015), id="year-mismatch"),
        pytest.param(lambda d: d["entries"][0].update(category="customs"), id="category"),
        pytest.param(lambda d: d["entries"][0].update(priority="P3"), id="priority"),
        pytest.param(lambda d: d["entries"][0].update(identifier="R.A. 10863"), id="identifier-format"),
        pytest.param(lambda d: d["entries"][0].update(source_key="nope"), id="unknown-source"),
        # the E-Library is a fallback only: an entry's primary address stays on Lawphil
        pytest.param(lambda d: d["entries"][0].update(source_key="elibrary"), id="elibrary-as-primary-source"),
        pytest.param(lambda d: d["entries"][0].update(fallback_url="https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html"), id="fallback-not-elibrary"),
        pytest.param(lambda d: d["entries"][0].update(fallback_url="https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014"), id="fallback-decision-category"),
        pytest.param(lambda d: d["entries"][0].update(fallback_url="http://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"), id="fallback-http"),
        pytest.param(
            lambda d: (d["entries"][0].update(fallback_url=ELIBRARY_RA_10863), d.update(sources=[s for s in d["sources"] if s["key"] != "elibrary"])),
            id="fallback-without-elibrary-source",
        ),
        pytest.param(lambda d: d["entries"][0].update(surprise=True), id="unknown-field"),
        pytest.param(lambda d: d["entries"].append(dict(d["entries"][0])), id="duplicate-entry"),
        pytest.param(lambda d: d["links"].append({"source": "RA 1", "relationship": "amends", "target": "RA 8424"}), id="link-unknown-act"),
        pytest.param(lambda d: d["links"].append({"source": "RA 8424", "relationship": "amends", "target": "RA 8424"}), id="self-link"),
        pytest.param(lambda d: d["links"].append({"source": "RA 9853", "relationship": "cites", "target": "RA 9280"}), id="relationship"),
        pytest.param(lambda d: d["links"].append(dict(d["links"][0])), id="duplicate-link"),
        pytest.param(
            lambda d: d["entries"].append({
                "source_key": "lawphil", "jurisdiction": "PH", "document_type": "decision", "identifier": "G.R. No. 180047",
                "year": 2009, "category": "core_customs", "priority": "P1",
                "target_url": "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html",
            }),
            id="decision-url-other-number",
        ),
    ],
)
def test_invalid_seed_is_rejected(change):
    with pytest.raises(ValidationError):
        RegistrySeed.model_validate(_mutated(change))


def test_rejected_seed_writes_nothing(session_factory, tmp_path):
    bad = _mutated(lambda d: d["entries"][-1].update(category="nope"))
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({k: v for k, v in bad.items() if k != "links"}))

    with pytest.raises(ValidationError):
        RegistrySeedService(session_factory).seed(RegistrySeed.load(path, LINKS_JSON))
    assert count(session_factory, LawRegistry) == 0


# -- CLI --------------------------------------------------------------------------------------


def test_cli_migrates_and_seeds_a_fresh_data_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TXDS_DATA_DIR", str(tmp_path))

    assert main(["migrate"]) == 0
    assert main(["seed"]) == 0
    assert "entries_added=37" in capsys.readouterr().out
    assert (tmp_path / "database" / "tx_datasets.db").exists()


def test_cli_refuses_without_data_dir(monkeypatch, capsys):
    monkeypatch.delenv("TXDS_DATA_DIR", raising=False)

    assert main(["migrate"]) == 2
    assert "TXDS_DATA_DIR" in capsys.readouterr().err
