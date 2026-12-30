"""What a change of position costs."""

from typing import Annotated, Final, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from fluke.compiled import Floats, kernel

VOLATILITY_BARS: Final = 20
"""How many of the last returns decide about the slippage."""

type Fraction = Annotated[float, Field(ge=0, le=0.5, allow_inf_nan=False)]


class CostModel(BaseModel):
    """Costs as a fraction of the traded amount. Every part has to be stated."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fee: Fraction
    """Paid for each trade."""
    spread: Fraction
    """Distance between bid and ask. A trade pays half of it."""
    slippage: Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)]
    """Multiple of the usual size of a move that a trade loses."""

    @classmethod
    def none(cls) -> Self:
        """No costs. Results then have to be shown as without costs."""
        return cls(fee=0, spread=0, slippage=0)

    @property
    def is_free(self) -> bool:
        """Whether results are without costs."""
        return self.fee == self.spread == self.slippage == 0

    def rates(self, close: Floats) -> Floats:
        """The cost of trading at the close of each bar, computed from this bar and earlier ones."""
        return self.fee + self.spread / 2 + self.slippage * _usual_move(close, VOLATILITY_BARS)


@kernel
def _usual_move(close: Floats, window: int) -> Floats:
    """Root mean square of the last returns that are known at each close.

    The first bars use the returns there are. The very first one has none, and gets 0.
    """
    n = len(close)
    move = np.zeros(n)
    for t in range(1, n):
        first = max(1, t - window + 1)
        total = 0.0
        for i in range(first, t + 1):
            total += (close[i] / close[i - 1] - 1) ** 2
        move[t] = np.sqrt(total / (t - first + 1))
    return move
