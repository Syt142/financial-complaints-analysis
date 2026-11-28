"""Prospective scoring of product-month counts with a frozen development-period forest."""
from __future__ import annotations

import math
import random
import statistics
import time
from functools import lru_cache
from numbers import Integral
from typing import NamedTuple

from .phase2 import months, score_point


METHODS = ("mad", "seasonal", "iforest")
N_TREES = 64
SAMPLE_SIZE = 64
YEAR = 12


def _features(current, history):
    """Log ratios against the twelve-month median, previous month and previous year."""
    baseline = statistics.median(history)
    level = math.log1p(current)
    return baseline, tuple(level - math.log1p(reference)
                           for reference in (baseline, history[-1], history[0]))


def _expected_path(size):
    # Exact c(n) = 2 H(n-1) - 2(n-1)/n for the terminal node correction.
    if size < 2:
        return 0.0
    return 2.0 * (sum(1 / k for k in range(1, size)) - (size - 1) / size)


class _Branch(NamedTuple):
    feature: int
    cut: float
    left: _Branch | float
    right: _Branch | float


def _grow(points, rng, depth, limit, corrections):
    if depth < limit and len(points) > 1:
        bounds = [(min(values), max(values)) for values in zip(*points)]
        variable = [i for i, (lo, hi) in enumerate(bounds) if hi > lo]
        if variable:
            feature = rng.choice(variable)
            lo, hi = bounds[feature]
            cut = hi - rng.random() * (hi - lo)
            if cut <= lo:  # Rounding can reproduce the lower endpoint.
                cut = hi
            left = []
            right = []
            for point in points:
                (left if point[feature] < cut else right).append(point)
            return _Branch(feature, cut, _grow(left, rng, depth+1, limit, corrections),
                           _grow(right, rng, depth+1, limit, corrections))
    return depth + corrections[len(points)]


def _path(tree, point):
    while isinstance(tree, _Branch):
        tree = tree.left if point[tree.feature] < tree.cut else tree.right
    return tree


class PanelScorer:
    """Fit once on development, then score full splits or one changed product-month.

    Each call returns fresh rows. A hypothetical change is applied to both its own
    row and later rows whose historical features depend on it. Clearing the three
    per-model point caches allows independent cold inference timings.
    """

    def __init__(self, counts, cfg, seed=0):
        timeline = months(cfg["panel_start"], cfg["panel_end"])
        self._positions = {m: i for i, m in enumerate(timeline)}
        self._development_end = self._positions[cfg["development_end"]]
        self._products = tuple(cfg["products"])
        if not self._products or len(set(self._products)) != len(self._products):
            raise ValueError("Expected nonempty, distinct product labels")
        self._series = {p: tuple(counts.get((m, p)) for m in timeline) for p in self._products}
        self._floor = cfg["scale_floor"]
        self._multiplier = cfg["mad_multiplier"]
        if self._floor <= 0 or self._multiplier <= 0:
            raise ValueError("MAD floor and multiplier must be positive")

        started = time.perf_counter()
        training = []
        for product, values in self._series.items():
            for i in range(YEAR, self._development_end + 1):
                history = values[i-YEAR:i]
                self._validate_counts(history + (values[i],), product, timeline[i])
                training.append(_features(values[i], history)[1])
        self.training_rows = len(training)
        self.sample_size = min(self.training_rows, SAMPLE_SIZE)
        if self.sample_size < 2:
            raise ValueError("Forest needs at least two development rows with twelve historical months")
        self.trees = N_TREES
        self.max_depth = math.ceil(math.log2(self.sample_size))
        corrections = tuple(_expected_path(n) for n in range(self.sample_size + 1))
        self._normalizer = corrections[-1]
        rng = random.Random(seed)
        self._forest = [_grow(rng.sample(training, self.sample_size), rng, 0,
                              self.max_depth, corrections) for _ in range(self.trees)]
        self.fit_seconds = time.perf_counter() - started
        self._points = {
            "mad": lru_cache(maxsize=8192)(self._mad),
            "seasonal": lru_cache(maxsize=8192)(self._seasonal),
            "iforest": lru_cache(maxsize=8192)(self._iforest),
        }

    @staticmethod
    def _validate_counts(values, product, month):
        if any(v is None for v in values):
            raise ValueError(f"Missing product-month for {product} at or before {month}")
        if any(isinstance(v, bool) or not isinstance(v, Integral) or v < 0 for v in values):
            raise ValueError(f"Expected nonnegative integer counts: {product}, {month}")

    def clear_score_cache(self):
        for point in self._points.values():
            point.cache_clear()

    def _mad(self, current, history):
        row = score_point(current, history, self._floor, self._multiplier)
        return row["baseline"], row["score"]

    @staticmethod
    def _seasonal(current, history):
        previous_year = history[0]
        return previous_year, max(0.0, (current - previous_year) / max(previous_year, 1))

    def _iforest(self, current, history):
        baseline, point = _features(current, history)
        if current <= baseline:
            return baseline, 0.0
        mean_path = sum(_path(tree, point) for tree in self._forest) / self.trees
        return baseline, 2.0 ** (-mean_path / self._normalizer)

    def score(self, months_to_score, *, override=None, window=12, seasonal_window=12, models=METHODS):
        """Score months after development; override is (month, product, replacement_count)."""
        if not isinstance(window, int) or isinstance(window, bool) or window < 1 or seasonal_window != YEAR:
            raise ValueError("MAD window must be positive; the seasonal lag is twelve months")
        methods = (models,) if isinstance(models, str) else tuple(models)
        if not methods or len(set(methods)) != len(methods) or not set(methods).issubset(METHODS):
            raise ValueError("Select distinct methods from mad, seasonal, iforest")
        target = list(months_to_score)
        if not target or len(set(target)) != len(target):
            raise ValueError("Expected nonempty, distinct target months")
        if any(m not in self._positions or self._positions[m] <= self._development_end for m in target):
            raise ValueError("Target months must follow the development period and be in the panel")
        changed_at, changed_product, replacement = -1, None, None
        if override is not None:
            m, changed_product, replacement = override
            if (m not in self._positions or self._positions[m] <= self._development_end
                    or changed_product not in self._series):
                raise ValueError("Override must identify a post-development product-month")
            self._validate_counts((replacement,), changed_product, m)
            changed_at = self._positions[m]

        widths = {method: (window if method == "mad" else YEAR) for method in methods}
        needed = max(widths.values())
        rows = {method: [] for method in methods}
        for m in sorted(target):
            i = self._positions[m]
            if i < needed:
                raise ValueError(f"Insufficient history for {m}: requested {needed} months")
            for product, values in self._series.items():
                current = replacement if product == changed_product and i == changed_at else values[i]
                history = values[i-needed:i]
                if product == changed_product and i-needed <= changed_at < i:
                    offset = changed_at - (i-needed)
                    history = history[:offset] + (replacement,) + history[offset+1:]
                self._validate_counts(history + (current,), product, m)
                for method, width in widths.items():
                    baseline, score = self._points[method](current, history[-width:])
                    rows[method].append({"month": m, "product": product, "count": current,
                                         "baseline": baseline, "score": score})
        return rows


def prepare_scorer(counts, cfg, seed=0):
    return PanelScorer(counts, cfg, seed)


def score_models(counts, cfg, months_to_score, seed=0, window=12, seasonal_window=12):
    scorer = prepare_scorer(counts, cfg, seed)
    return scorer.score(months_to_score, window=window, seasonal_window=seasonal_window)
