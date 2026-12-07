"""Block mapping over every saved Lawphil decision (old and post-2016 layouts)."""
import re
from pathlib import Path

import pytest

from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.infrastructure.scrapers.lawphil.html_parser import LawphilCaseParser
from app.services.collection.decision_blocks import decision_blocks

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "lawphil_decisions"
PAGES = sorted([*FIXTURES.glob("gr_*.html"), *FIXTURES.glob("digest/gr_*.html")], key=lambda p: p.name)
PONENTE = re.compile(r"^.+,\s*(?:C\.\s?)?J\.\s*:?$")


def parsed(path: Path):
    return LawphilCaseParser().parse(decode_html(path.read_bytes(), "text/html"), f"https://lawphil.net/judjuris/x/{path.name}")


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.name)
def test_caption_runs_to_the_ponente_line_and_body_follows(path):
    blocks = decision_blocks(parsed(path))
    kinds = [b.block_type for b in blocks]
    last_caption = max(i for i, kind in enumerate(kinds) if kind == "caption")

    assert kinds[: last_caption + 1] == ["caption"] * (last_caption + 1)
    assert PONENTE.match(blocks[last_caption].content.strip())
    assert kinds[last_caption + 1] == "body"


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.name)
def test_ruling_is_found_and_opens_the_dispositive_part(path):
    rulings = [b for b in decision_blocks(parsed(path)) if b.block_type == "ruling"]

    assert rulings
    assert re.match(r"^(WHEREFORE|ACCORDINGLY)", rulings[0].content)


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.name)
def test_no_text_is_lost_or_reordered(path):
    case = parsed(path)
    blocks = decision_blocks(case)

    main = [b for b in blocks if b.locator.get("part") == "decision"]
    assert "\n".join(b.content for b in main) == case.full_text
    assert [b.content for b in blocks if b.block_type == "footnote" and not b.title_path] == [f.text for f in case.footnotes]
    for number, opinion in enumerate(case.opinions):
        paragraphs = [b.content for b in blocks if b.locator.get("opinion") == number]
        assert "\n".join(paragraphs) == opinion.text
