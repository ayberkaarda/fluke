"""The product gives no advice, and its texts must not sound like it."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
FORBIDDEN = re.compile(r"\b(buy(?!-and-hold|_and_hold)|sell now|profitable|safe)\b", re.IGNORECASE)
FORBIDDEN_TURKISH = re.compile(
    r"\b(satın al|şimdi sat|hemen sat|kârlı|karlı|güvenli)\b",  # noqa: RUF001
    re.IGNORECASE,
)
NAMES_THE_WORDS = {"0004-no-recommendations.md"}
"""The decision that forbids them has to name them."""


def texts() -> list[Path]:
    folders = ("src", "docs", "studies", "scripts", "lab/src", "lab/public")
    found = [file for folder in folders for file in (ROOT / folder).rglob("*")]
    names = ("README.md", "README.tr.md", "CHANGELOG.md", "lab/index.html")
    found += [ROOT / name for name in names]
    kinds = {".py", ".md", ".ts", ".tsx", ".json", ".toml", ".html"}
    return [
        file
        for file in found
        if file.suffix in kinds and ".test." not in file.name and file.name not in NAMES_THE_WORDS
    ]


def test_there_are_texts() -> None:
    assert len(texts()) > 40


@pytest.mark.parametrize("file", texts(), ids=lambda file: file.relative_to(ROOT).as_posix())
def test_no_text_recommends_anything(file: Path) -> None:
    text = file.read_text(encoding="utf-8")
    for pattern in (FORBIDDEN, FORBIDDEN_TURKISH):
        found = pattern.search(text)
        assert found is None, f"{file.name}: {found.group()}" if found else ""
