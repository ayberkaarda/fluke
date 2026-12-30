set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List the available recipes.
default:
    @just --list

# Install the locked packages of both languages.
setup:
    uv sync --locked
    pnpm --dir lab install --frozen-lockfile

# Programs that run tests at the same time. Three leave the computer usable.
workers := env("FLUKE_WORKERS", "3")

# Everything CI runs, except the scanners. The parts follow each other, as each uses all workers.
check: python bounds lab e2e site

# Format, lint, type-check and test the Python package.
python: lint tests

# Look at the Python code without running it.
lint:
    uv run --locked ruff format --check
    uv run --locked ruff check
    uv run --locked mypy

# Run the Python tests.
tests:
    uv run --locked pytest --numprocesses {{workers}} --dist worksteal

# Run the Python tests once more with bounds checks in the compiled code.
[env("NUMBA_BOUNDSCHECK", "1")]
bounds:
    uv run --locked pytest --numprocesses {{workers}} --dist worksteal

# Build the page.
build:
    pnpm --dir lab build

# Type-check, lint, test and build the lab.
lab: && build
    pnpm --dir lab types
    pnpm --dir lab lint
    pnpm --dir lab test

# Browser tests against the built lab, headless.
e2e: build
    pnpm --dir lab e2e

# The site as it is published: with the forecast of the study, opened as GitHub Pages offers it.
site: build
    uv run --locked python -m scripts.release check-site
    pnpm --dir lab site

# The same look at a site in another folder.
look-at $SITE:
    pnpm --dir lab site

# Compute all golden files anew and compare them. This takes minutes; the tests take a part.
[env("FLUKE_GOLDEN", "all")]
golden:
    uv run --locked pytest tests/test_golden.py

# Measure the speed of the engine on this computer.
bench:
    uv run --locked fluke bench
