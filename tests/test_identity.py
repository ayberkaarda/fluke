from collections.abc import Callable
from dataclasses import dataclass, field

import pytest

from fluke.honesty.identity import strategy_key


class Side:
    """Points at another one in two ways, like the parts of a tree."""

    other: "Side"
    again: "Side"
    size: int

    def __init__(self, size: int) -> None:
        self.size = size


def pair(size: int) -> Side:
    one, two = Side(size), Side(2)
    one.other = one.again = two
    two.other = two.again = one
    return one


@dataclass
class Late:
    size: int
    fitted: float = field(init=False)


def rule_with_an_unset_name(size: int) -> Callable[[], int]:
    def rule() -> int:
        return later + size

    if size < 0:
        later = 1
    return rule


def rule_that_calls_itself(size: int) -> Callable[[int], int]:
    def rule(n: int) -> int:
        return rule(n - 1) if n else size

    return rule


@pytest.mark.parametrize("make", [pair, Late, rule_with_an_unset_name, rule_that_calls_itself])
def test_unusual_strategies_have_a_key_as_well(make: Callable[[int], object]) -> None:
    assert strategy_key(make(1)) == strategy_key(make(1)) != strategy_key(make(3))
