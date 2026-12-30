"""Write the forecast that the lab shows, from the published study of the models.

    uv run python -m studies.lab_forecast

The study has computed everything. The schema refuses what the lab could not read, and a test fails
if the committed file is not what this writes.
"""

import json
from pathlib import Path
from typing import Final

from fluke.report import Forecast

ROOT: Final = Path(__file__).parents[1]
STUDY: Final = ROOT / "studies" / "models_2.json"
FILE: Final = ROOT / "lab" / "public" / "data" / "forecast.json"


def text(study: Path = STUDY) -> str:
    """The whole file."""
    page = json.loads(study.read_text(encoding="utf-8"))["page data"]
    return Forecast.model_validate_json(json.dumps(page)).model_dump_json() + "\n"


if __name__ == "__main__":
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(text(), encoding="utf-8", newline="\n")
