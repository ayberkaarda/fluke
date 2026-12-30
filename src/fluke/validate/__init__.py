"""Ways to split a time series, so that a model is never tested on what it has seen."""

from fluke.validate.folds import Split, forward_folds, purged_folds, shuffled_folds, walk_forward

__all__ = ["Split", "forward_folds", "purged_folds", "shuffled_folds", "walk_forward"]
