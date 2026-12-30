import hashlib
import re
import shutil
from pathlib import Path

import pytest

from scripts import release
from studies import lab_forecast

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


def built(folder: Path) -> Path:
    (folder / "data").mkdir()
    for name in ("index.html", "404.html", "licenses.txt"):
        (folder / name).write_text("x")
    shutil.copy(ROOT / "LICENSE", folder / "LICENSE.txt")
    (folder / "data" / "forecast.json").write_bytes(lab_forecast.text().encode())
    return folder


def test_a_lab_with_the_forecast_of_the_study_can_be_published(tmp_path: Path) -> None:
    assert sorted(release.site_files(built(tmp_path))) == sorted(release.SITE)


@pytest.mark.parametrize("name", release.SITE)
def test_a_lab_without_one_of_its_files_cannot(tmp_path: Path, name: str) -> None:
    (built(tmp_path) / name).unlink()
    with pytest.raises(SystemExit, match=re.escape(name)):
        release.site_files(tmp_path)


@pytest.mark.parametrize("name", ["data/forecast.json", "LICENSE.txt"])
def test_a_lab_with_another_forecast_or_licence_cannot(tmp_path: Path, name: str) -> None:
    (built(tmp_path) / name).write_text('{"version": 1, "periods": [{}]}')
    with pytest.raises(SystemExit, match=re.escape(name)):
        release.site_files(tmp_path)


def test_the_page_comes_with_the_licence_of_fluke() -> None:
    assert (ROOT / "lab/public/LICENSE.txt").read_bytes() == (ROOT / "LICENSE").read_bytes()


def test_the_links_of_the_notices_work_from_an_installed_package() -> None:
    links = re.findall(r"\]\(([^)]+)\)", (ROOT / "THIRD-PARTY-NOTICES.md").read_text("utf-8"))
    assert links
    assert all(link.startswith("https://") for link in links)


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


def test_the_site_is_opened_before_it_is_deployed_or_attached() -> None:
    pages, tag, ci = (
        (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8")
        for name in ("pages", "release", "ci")
    )
    assert "- run: just site\n" in ci
    assert pages.index("- run: just site\n") < pages.index("actions/upload-pages-artifact@")
    packed = tag.index("scripts.release site")
    opened = tag.index("- run: just look-at ")
    assert packed < opened < tag.index("name: site")
    # A run that waits is not replaced by one for an older commit.
    assert "  queue: max\n" in pages


def test_the_draft_is_only_made_for_the_commit_that_was_tested() -> None:
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    checkouts = text.count("actions/checkout@")
    assert text.count("ref: ${{ needs.notes.outputs.commit }}") == checkouts - 1
    draft = text[text.index("  draft:") :]
    parts = [match.start() for match in re.finditer("sh scripts/check-tag.sh", draft)]
    assert len(parts) == 2
    assert parts[0] < draft.index("gh release create") < parts[1]


def test_an_unknown_address_leads_to_the_published_lab() -> None:
    text = (ROOT / "lab/public/404.html").read_text(encoding="utf-8")
    assert re.search(r'http-equiv="refresh" content="0; url=/fluke/"', text)
    addresses = re.findall(r'(?:href|src)="([^"]*)"', text)
    assert addresses
    assert all(address.startswith("/fluke/") for address in addresses)
