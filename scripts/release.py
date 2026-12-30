"""Packs, tries and describes what a release offers. All of it lies in dist/.

    python scripts/release.py packages       wheel and sdist, with a look at what is inside
    python scripts/release.py try FILE       install one of them in a clean environment and use it
    python scripts/release.py check-site     fail if lab/dist is not fit to be published
    python scripts/release.py site           lab/dist as a zip file
    python scripts/release.py checksums      SHA256SUMS of all files that are there
    python scripts/release.py notes TAG      the part of CHANGELOG.md for the version of the project

It needs only Python, and uv for the first two.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parent.parent
DIST: Final = ROOT / "dist"
NOTICES: Final = ("LICENSE", "THIRD-PARTY-NOTICES.md")
SITE: Final = ("index.html", "licenses.txt", "data/forecast.json")
KINDS: Final = (".whl", ".gz", ".zip")

SITE_README: Final = """Fluke {version}, the lab

These are the files of a static page. Any web server can offer them, in a folder of any name:

    python -m http.server --bind 127.0.0.1

Then open http://127.0.0.1:8000. Browsers do not run the page from a file:// address. Nothing is
sent to a server. licenses.txt has the licences of what is in the page.

This is a tool for learning statistics. It gives no investment advice.
"""

RULE: Final = """import numpy as np

def signal(bars):
    return np.sign(bars.close - bars.open)
"""


def version(root: Path = ROOT) -> str:
    """The one in pyproject.toml, which everything else has to fit."""
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return str(project["version"])


def _uv(*arguments: str) -> None:
    subprocess.run(["uv", *arguments], check=True, cwd=ROOT)  # noqa: S603, S607 - as in the justfile


def stray(names: list[str], inside: str) -> list[str]:
    """What does not belong into a package whose files begin with `inside`."""
    allowed = re.compile(
        rf"{re.escape(inside)}([a-z0-9_]+/)*([a-z0-9_]+\.py|py\.typed)"
        r"|fluke-[^/]+\.dist-info/(METADATA|WHEEL|RECORD|entry_points\.txt|licenses/[^/]+)"
        r"|fluke-[^/]+/(PKG-INFO|README\.md|pyproject\.toml(\.orig)?|LICENSE|THIRD-PARTY-NOTICES\.md)"
    )
    return [name for name in names if not allowed.fullmatch(name)]


def packages() -> None:
    """Build the wheel from the sdist, so that both are known to be complete."""
    _uv("build", "--no-create-gitignore", "--out-dir", str(DIST))
    name = f"fluke-{version()}"
    with zipfile.ZipFile(DIST / f"{name}-py3-none-any.whl") as wheel:
        _inspect([part for part in wheel.namelist() if not part.endswith("/")], "fluke/")
    with tarfile.open(DIST / f"{name}.tar.gz") as sdist:
        _inspect([part.name for part in sdist.getmembers() if part.isfile()], f"{name}/src/fluke/")


def _inspect(names: list[str], inside: str) -> None:
    wrong = stray(names, inside)
    if wrong:
        sys.exit(f"these files do not belong into a package: {', '.join(wrong)}")
    code = {name.removeprefix(inside) for name in names if name.startswith(inside)}
    source = ROOT / "src" / "fluke"
    wanted = {file.relative_to(source).as_posix() for file in source.rglob("*.py")}
    if missing := wanted - code:
        sys.exit(f"these files are missing in a package: {', '.join(sorted(missing))}")
    for notice in NOTICES:
        if not any(name.endswith(f"/{notice}") for name in names):
            sys.exit(f"{notice} is missing in a package")
    print(f"{len(names)} files, and {', '.join(NOTICES)} are among them")


def attempt(package: Path) -> None:
    """Use the package like somebody who has nothing else of Fluke."""
    with tempfile.TemporaryDirectory(prefix="fluke-") as made:
        folder = Path(made)
        home = folder / "environment"
        _uv("venv", "--quiet", "--no-config", "--python", "3.13", str(home))
        programs = home / ("Scripts" if os.name == "nt" else "bin")
        python = programs / ("python.exe" if os.name == "nt" else "python")
        _uv("pip", "install", "--quiet", "--no-config", "--python", str(python), str(package))
        (folder / "rule.py").write_text(RULE, encoding="utf-8")
        market = ("data", "synthetic", "--weather", "clusters", "--bars", "800", "--folder", ".")
        _fluke(programs, folder, "--version")
        _fluke(programs, folder, "--help")
        _fluke(programs, folder, *market)
        prices = next(folder.glob("*.parquet")).name
        costs = ("--fee", "0.001", "--spread", "0.0005", "--slippage", "0.1")
        book = ("--ledger", "study.ledger", "--report", "report.json")
        _fluke(programs, folder, "run", "rule.py", "--market", prices, *book, *costs)
        _fluke(programs, folder, "report", "report.json")


def _fluke(programs: Path, folder: Path, *arguments: str) -> None:
    print(f"$ fluke {' '.join(arguments)}", flush=True)
    program = programs / ("fluke.exe" if os.name == "nt" else "fluke")
    # Python would find the source here if it were asked to look for it.
    clean = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    subprocess.run([str(program), *arguments], check=True, cwd=folder, env=clean)  # noqa: S603


def site_files(folder: Path) -> dict[str, bytes]:
    """All files of the built lab. It is refused without its forecast."""
    files = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }
    for needed in SITE:
        if needed not in files:
            sys.exit(f"{folder.name} has no {needed}")
    try:
        forecast = json.loads(files["data/forecast.json"])
        fits = forecast["version"] == 1 and len(forecast["periods"]) > 0
    except (ValueError, KeyError, TypeError):
        fits = False
    if not fits:
        sys.exit("data/forecast.json is not a forecast of version 1")
    return files


def site() -> None:
    """Pack the lab. The times are left out, so the same files make the same archive."""
    files = site_files(ROOT / "lab" / "dist")
    files.pop("404.html", None)  # It leads to the address of the published lab.
    files["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    files["README.txt"] = SITE_README.format(version=version()).encode()
    name = f"fluke-lab-{version()}"
    DIST.mkdir(exist_ok=True)
    with zipfile.ZipFile(DIST / f"{name}.zip", "w", compresslevel=9) as archive:
        for file, content in sorted(files.items()):
            entry = zipfile.ZipInfo(f"{name}/{file}")
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, content)
    print(f"{name}.zip: {len(files)} files, {(DIST / f'{name}.zip').stat().st_size:,} bytes")


def checksums(folder: Path = DIST) -> None:
    """Write the sums in the form that `sha256sum --check` reads."""
    files = [path for path in folder.iterdir() if path.suffix in KINDS]
    files.sort(key=lambda path: KINDS.index(path.suffix))
    if [path.suffix for path in files] != list(KINDS):
        sys.exit(f"{folder.name} should have one wheel, one sdist and one site")
    lines = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files]
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8", newline="\n")
    print("".join(lines), end="")


def notes(tag: str, root: Path = ROOT) -> str:
    """What CHANGELOG.md says about this version, with links that work on another page."""
    if tag != f"v{version(root)}":
        sys.exit(f"the tag {tag} does not fit version {version(root)} in pyproject.toml")
    text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    found = re.search(
        rf"^## {re.escape(version(root))}$\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    if found is None or not found[1].strip():
        sys.exit(f"CHANGELOG.md says nothing about {version(root)}")
    files = f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'owner/fluke')}/blob/{tag}/"
    return re.sub(r"\]\((?!https?:)", lambda _: f"]({files}", found[1].strip()) + "\n"


def main() -> None:
    """Do what the arguments say."""
    match sys.argv[1:]:
        case ["packages"]:
            packages()
        case ["try", file]:
            attempt(Path(file).resolve())
        case ["check-site"]:
            print(f"{len(site_files(ROOT / 'lab' / 'dist'))} files are fit to be published")
        case ["site"]:
            site()
        case ["checksums"]:
            checksums()
        case ["notes", tag]:
            DIST.mkdir(exist_ok=True)
            (DIST / "notes.md").write_text(notes(tag), encoding="utf-8", newline="\n")
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
