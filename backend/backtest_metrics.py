"""
backtest_metrics.py
Error metrics used by backtest_index.py to compare the computed index with
a reference series. Kept separate so they can be unit tested.
"""
import math


def _check_inputs(computed, reference):
    if len(computed) != len(reference):
        raise ValueError("computed and reference must be the same length")
    if len(computed) == 0:
        raise ValueError("computed and reference cannot be empty")


def mean_absolute_error(computed, reference):
    _check_inputs(computed, reference)
    return sum(abs(c - r) for c, r in zip(computed, reference)) / len(computed)


def root_mean_squared_error(computed, reference):
    _check_inputs(computed, reference)
    return math.sqrt(sum((c - r) ** 2 for c, r in zip(computed, reference)) / len(computed))


def mean_absolute_pct_error(computed, reference):
    _check_inputs(computed, reference)
    errors = [abs((c - r) / r) for c, r in zip(computed, reference) if r != 0]
    if not errors:
        raise ValueError("reference values are all zero; cannot compute MAPE")
    return sum(errors) / len(errors) * 100


def max_absolute_error(computed, reference):
    _check_inputs(computed, reference)
    return max(abs(c - r) for c, r in zip(computed, reference))


def mean_error(computed, reference):
    """Average signed error: negative when the computed index runs below the reference."""
    _check_inputs(computed, reference)
    return sum(c - r for c, r in zip(computed, reference)) / len(computed)
