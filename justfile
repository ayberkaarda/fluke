set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List the available recipes.
default:
    @just --list

# Install the locked packages of both languages.
setup:
    uv sync --locked
    pnpm --dir lab install --frozen-lockfile

# Everything CI runs, except the scanners.
check: python lab e2e

# Format, lint, type-check and test the Python package.
python:
    uv run --locked ruff format --check
    uv run --locked ruff check
    uv run --locked mypy
    uv run --locked pytest

# Type-check, lint, test and build the lab.
lab:
    pnpm --dir lab types
    pnpm --dir lab lint
    pnpm --dir lab test
    pnpm --dir lab build

# Browser tests against the built lab, headless.
e2e: lab
    pnpm --dir lab e2e
