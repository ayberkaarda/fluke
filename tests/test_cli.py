import pytest
from typer.testing import CliRunner

from fluke import __version__
from fluke.cli import app


def test_version() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output == f"fluke {__version__}\n"


@pytest.mark.parametrize("arguments", [["--help"], []])
def test_help_says_what_it_is_not(arguments: list[str]) -> None:
    result = CliRunner().invoke(app, arguments)
    assert "not investment advice" in " ".join(result.output.split())
