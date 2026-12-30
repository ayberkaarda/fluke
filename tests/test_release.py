import hashlib
import json
import re
from pathlib import Path

import pytest

from scripts import release

ROOT = Path(__file__).parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def project(folder: Path, changes: str) -> Path:
    (folder / "pyproject.toml").write_text('[project]\nversion = "1.2.0"\n')
    (folder / "CHANGELOG.md").write_text(changes)
    return folder


def test_the_notes_are_the_part_about_this_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "somebody/fluke")
    changes = (
        "# Changes\n\n## 1.2.0\n\nNew [doc](docs/a.md), [web](https://b.c).\n\n## 1.1.0\n\nOld\n"
    )
    assert release.notes("v1.2.0", project(tmp_path, changes)) == (
        "New [doc](https://github.com/somebody/fluke/blob/v1.2.0/docs/a.md), [web](https://b.c).\n"
    )


@pytest.mark.parametrize(
    ("tag", "changes", "problem"),
    [
        ("v1.2.1", "## 1.2.0\n\nNew\n", "does not fit version 1.2.0"),
        ("1.2.0", "## 1.2.0\n\nNew\n", "does not fit"),
        ("v1.2.0", "## 1.2.0-beta\n\nNew\n", "says nothing about 1.2.0"),
        ("v1.2.0", "## 1.2.0\n\n## 1.1.0\n\nOld\n", "says nothing"),
    ],
)
def test_no_notes_for_another_version(tmp_path: Path, tag: str, changes: str, problem: str) -> None:
    with pytest.raises(SystemExit, match=problem):
        release.notes(tag, project(tmp_path, changes))


def test_there_are_notes_for_the_present_version() -> None:
    assert release.notes(f"v{release.version()}")


def built(folder: Path, forecast: str | None) -> Path:
    (folder / "data").mkdir()
    for name in ("index.html", "licenses.txt"):
        (folder / name).write_text("x")
    if forecast is not None:
        (folder / "data" / "forecast.json").write_text(forecast)
    return folder


def test_a_lab_with_a_forecast_can_be_published(tmp_path: Path) -> None:
    files = release.site_files(built(tmp_path, json.dumps({"version": 1, "periods": [{}]})))
    assert sorted(files) == sorted(release.SITE)


@pytest.mark.parametrize("forecast", [None, "", "{}", "[]", '{"version": 1, "periods": []}'])
def test_a_lab_without_a_forecast_cannot(tmp_path: Path, forecast: str | None) -> None:
    with pytest.raises(SystemExit, match=r"forecast\.json"):
        release.site_files(built(tmp_path, forecast))


def test_the_sums_are_the_ones_of_all_three_files(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("x")
    for name in ("b.zip", "a.tar.gz"):
        (tmp_path / name).write_text(name)
    with pytest.raises(SystemExit, match="one wheel, one sdist and one site"):
        release.checksums(tmp_path)
    (tmp_path / "c.whl").write_text("c.whl")
    release.checksums(tmp_path)
    assert (tmp_path / "SHA256SUMS").read_bytes() == b"".join(
        f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n".encode()
        for name in ("c.whl", "a.tar.gz", "b.zip")
    )


def test_only_files_of_the_package_belong_into_it() -> None:
    good = ["fluke/py.typed", "fluke/models/weeks2.py", "fluke-1.0.dist-info/licenses/LICENSE"]
    bad = [
        "fluke/__pycache__/cli.cpython-313.pyc",
        "fluke/data/prices.parquet",
        "fluke/study.ledger",
        "tests/test_cli.py",
        "fluke-1.0/.env",
    ]
    assert release.stray(good + bad, "fluke/") == bad


@pytest.mark.parametrize("file", WORKFLOWS, ids=lambda file: file.name)
def test_workflows_pin_everything_and_may_do_little(file: Path) -> None:
    text = file.read_text(encoding="utf-8")
    uses = re.findall(r"uses: (.+)", text)
    assert uses
    for used in uses:
        assert re.fullmatch(r"[\w-]+/[\w-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", used), used
    assert "\npermissions:\n  contents: read\n\n" in text, "the default of all jobs"
    writes = {
        "ci.yml": [],
        "pages.yml": ["pages: write", "id-token: write"],
        "release.yml": ["contents: write"],
    }
    assert re.findall(r"[\w-]+: write\b", text) == writes[file.name]
    assert text.count("actions/checkout@") == text.count("persist-credentials: false")


def test_the_pages_are_not_built_without_the_forecast() -> None:
    text = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    look, build = "test -s lab/public/data/forecast.json", "pnpm --dir lab build"
    assert text.index(look) < text.index(build) < text.index("release.py check-site")


def test_an_unknown_address_leads_to_the_published_lab() -> None:
    text = (ROOT / "lab/public/404.html").read_text(encoding="utf-8")
    assert re.search(r'http-equiv="refresh" content="0; url=/fluke/"', text)
    addresses = re.findall(r'(?:href|src)="([^"]*)"', text)
    assert addresses
    assert all(address.startswith("/fluke/") for address in addresses)
