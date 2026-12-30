"""The models that learn: boosted trees, a weighted regression and a logistic one.

A model lives in the memory of the run that trained it. Nothing here writes or reads model files,
because LightGBM 4.7.0 can write outside its memory when it reads a crafted one.

Everything uses one thread. The order of a sum over several threads depends on their number.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any, Final

import lightgbm as lgb
import numpy as np
from scipy.optimize import nnls
from sklearn.linear_model import LogisticRegression
from threadpoolctl import ThreadpoolController  # type: ignore[import-untyped]

from fluke.compiled import Floats
from fluke.validate import purged_folds

FOLDS: Final = 5
MOST_TREES: Final = 200
PENALTY: Final = 100.0
"""How strongly the logistic regression is pulled towards no opinion."""
METRICS: Final = {"gamma": "gamma", "binary": "binary_logloss"}
SETTINGS: Final[dict[str, Any]] = {
    "learning_rate": 0.05,
    "num_leaves": 4,
    "min_data_in_leaf": 100,
    "lambda_l2": 1.0,
    "verbosity": -1,
    "seed": 1,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 1,
}


@cache
def _controller() -> ThreadpoolController:
    return ThreadpoolController()


@contextmanager
def one_thread() -> Iterator[None]:
    """Keep the library for matrices on one thread."""
    with _controller().limit(limits=1, user_api="blas"):
        yield


def boosted(
    objective: str,
    past: Floats,
    labels: Floats,
    now: Floats,
    *,
    horizon: int,
    embargo: int,
    trees: int | None = None,
) -> tuple[Floats, int]:
    """Learn from the past and forecast. Returns the number of trees as well.

    Unless it is given, the number is the one with the smallest loss in purged folds of the past. It
    can be 0, and then the forecast is the mean of the labels.
    """
    given = SETTINGS | {"objective": objective, "metric": METRICS[objective]}
    if trees is None:
        trees = _best_count(given, past, labels, horizon, embargo)
    if trees == 0:
        return np.full(len(now), labels.mean()), 0
    # Otherwise LightGBM writes the model to a text and reads it back.
    model = lgb.train(
        given, lgb.Dataset(past, labels, params=given), trees, keep_training_booster=True
    )
    return np.asarray(model.predict(now, num_threads=1), dtype=np.float64), trees


def _best_count(
    settings: dict[str, Any], past: Floats, labels: Floats, horizon: int, embargo: int
) -> int:
    """How many trees do best in folds that know nothing about the labels they are tested on."""
    total = np.zeros(MOST_TREES + 1)
    for split in purged_folds(len(past), FOLDS, horizon=horizon, embargo=embargo):
        learn = lgb.Dataset(past[split.train], labels[split.train], params=settings)
        test = lgb.Dataset(past[split.test], labels[split.test], reference=learn, params=settings)
        seen: dict[str, Any] = {}
        lgb.train(
            settings,
            learn,
            MOST_TREES,
            valid_sets=[test],
            valid_names=["test"],
            callbacks=[lgb.record_evaluation(seen)],
            keep_training_booster=True,
        )
        mean = np.full(len(split.test), labels[split.train].mean())
        first = loss(settings["objective"], labels[split.test], mean).mean()
        total += len(split.test) * np.array([first, *seen["test"][settings["metric"]]])
    return int(np.argmin(total))


def loss(objective: str, labels: Floats, forecasts: Floats) -> Floats:
    """What the trees make small, for each label: the likelihood of a size or of a chance."""
    result: Floats
    if objective == "gamma":
        result = labels / forecasts + np.log(forecasts)
    else:
        result = -np.where(labels > 0, np.log(forecasts), np.log1p(-forecasts))
    return result


def weighted_regression(past: Floats, labels: Floats, weights: Floats, now: Floats) -> Floats:
    """Least squares with an intercept, where no coefficient is below 0.

    So a forecast of a variance can never be negative.
    """
    root = np.sqrt(weights)[:, None]
    with one_thread():
        table = np.column_stack([np.ones(len(past)), past]) * root
        scale = np.sqrt((table**2).sum(axis=0))
        scale[scale == 0] = 1.0
        found = nnls(table / scale, labels * root[:, 0])[0] / scale
    forecast: Floats = found[0] + (now * found[1:]).sum(axis=1)
    return forecast


def logistic(past: Floats, labels: Floats, now: Floats) -> Floats:
    """The chance that a label is 1, from a logistic regression on standardised features."""
    mean, deviation = past.mean(axis=0), past.std(axis=0)
    deviation[deviation == 0] = 1.0
    if labels.min() == labels.max():
        return np.full(len(now), labels[0])
    with one_thread():
        model = LogisticRegression(alpha=PENALTY, max_iter=1000)
        model.fit((past - mean) / deviation, labels)
        return np.asarray(model.predict_proba((now - mean) / deviation)[:, 1], dtype=np.float64)
