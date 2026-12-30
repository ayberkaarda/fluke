import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studies.lab_forecast import FILE, STUDY, text


def test_the_lab_shows_the_forecast_of_the_study() -> None:
    assert FILE.read_text(encoding="utf-8") == text(), "run python -m studies.lab_forecast"


def test_nothing_is_lost_on_the_way() -> None:
    assert json.loads(text()) == json.loads(STUDY.read_text(encoding="utf-8"))["page data"]


def test_a_forecast_of_another_shape_is_refused(tmp_path: Path) -> None:
    study = json.loads(STUDY.read_text(encoding="utf-8"))
    study["page data"]["advice"] = 1
    (tmp_path / "study.json").write_text(json.dumps(study), encoding="utf-8")
    with pytest.raises(ValidationError, match="advice"):
        text(tmp_path / "study.json")
