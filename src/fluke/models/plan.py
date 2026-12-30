"""When the models learn, and from when on they are judged."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fluke.models.features import WARM_UP


class Plan(BaseModel):
    """The walk through time. All numbers are bars."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: int = Field(default=1000, ge=WARM_UP + 200)
    """The first forecast."""
    step: int = Field(default=250, ge=1)
    """How often the models learn anew."""
    horizon: int = Field(default=5, ge=1, le=250)
    """How far volatility and range look ahead. Direction always means the next bar."""
    embargo: int = Field(default=5, ge=0, le=250)
    judged_from: int = Field(default=1500, ge=0)
    """The first bar that counts. The calibration learns from the forecasts before."""

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.judged_from < self.start + 100 + self.horizon:
            raise ValueError("The calibration needs at least 100 known forecasts before it counts")
        return self
