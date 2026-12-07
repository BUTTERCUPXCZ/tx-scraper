"""CLI job commands end to end on a fresh data dir, with the fake Lawphil injected (no network)."""
import pytest

from app.cli import main
from app.infrastructure.storage.runner_lock import runner_lock
from app.models import ScrapingJob

GR = ["G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046"]


@pytest.fixture
def cli(settings, monkeypatch, decisions, lawphil):
    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))
    return lambda *argv: main(list(argv), scraper=lawphil.scraper())


def test_batch_then_list_and_show(cli, capsys):
    assert cli("batch", *GR) == 0
    out = capsys.readouterr().out
    assert "job 1 completed: 3/3 done, 3 succeeded (collected=3)" in out

    assert cli("jobs") == 0 and "job 1 completed" in capsys.readouterr().out
    assert cli("jobs", "1") == 0
    assert "  G.R. No. 173931: collected" in capsys.readouterr().out


def test_failed_item_exits_nonzero_and_retry_fixes_it(cli, capsys, lawphil):
    lawphil.fail["gr_173931_2009.html"] = 503
    assert cli("batch", *GR) == 1
    out = capsys.readouterr().out
    assert "G.R. No. 173931: failed source_unavailable" in out and "partial_failed" in out

    lawphil.fail.clear()
    assert cli("retry", "1") == 0
    assert "job 2 completed: 1/1 done, 1 succeeded" in capsys.readouterr().out


def test_unknown_identifier_is_an_error(cli, capsys):
    assert cli("batch", "G.R. No. 1") == 1
    assert "unknown_registry_entry" in capsys.readouterr().err


def test_batch_recovers_a_crashed_job_first(cli, capsys, session_factory, decisions):
    with session_factory.begin() as session:  # left behind by a killed process
        session.add(ScrapingJob(status="running", total=1))

    assert cli("batch", GR[0]) == 0
    out = capsys.readouterr().out
    assert "recovery: 1 job(s)" in out and "job 2 completed" in out


def test_recover_and_batch_refused_while_another_process_runs(cli, capsys, settings):
    with runner_lock(settings.runner_lock_path):
        assert cli("recover") == 1
        assert cli("batch", GR[0]) == 1
    assert capsys.readouterr().err.count("runner_busy") == 2
    assert cli("recover") == 0
    assert "recovery: 0 job(s)" in capsys.readouterr().out


def test_cancel_refused_for_finished_job(cli, capsys):
    cli("batch", GR[0])
    assert cli("cancel", "1") == 1
    assert "job_not_active" in capsys.readouterr().err
