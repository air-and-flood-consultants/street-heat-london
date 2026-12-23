"""Which neighbourhoods come out on top under most sets of weights.

A usual heat risk score adds up heat, age, health and so on with weights someone picked. Pick others and the list changes. So we try
thousands of sets of weights and count how often each neighbourhood lands in the top tenth.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REASONS = {
    "day_heat": "hot ground by day",
    "warm_nights": "warm nights",
    "age": "many older people or under fives",
    "health": "many people in poor health",
    "income": "many people on low incomes",
    "homes": "many flats and crowded homes",
}
HEAT = ("day_heat", "warm_nights")
LEAST_HEAT = 1 / 3  # the two heat measures together always get at least this share of the weight
TOP = 0.10
FIRM = 0.90  # in the top tenth for at least this share of the sets of weights
RARE = 0.02


def standing(d: pd.DataFrame) -> pd.DataFrame:
    """Each measure as the share of London's neighbourhoods that are lower on it, 0 to 1."""
    r = lambda v: v.rank(pct=True)  # noqa: E731
    return pd.DataFrame({
        "day_heat": r(d.day_heat),
        "warm_nights": r(d.night_warmth),
        "age": r(d.over_65_pct + d.under_5_pct),
        "health": r(d.poor_health_pct),
        "income": r(d.low_income_pct),
        "homes": r(r(d.flats_pct) + r(d.overcrowded_pct)),
    })


def weights(n=5000, seed=0, least=LEAST_HEAT, most=1.0, without=None):
    """Random sets of weights, every mix equally likely, keeping only those that give heat its share.

    ``without`` names a measure to leave out altogether.
    """
    rng, out = np.random.default_rng(seed), np.zeros((0, len(REASONS)))
    heat = [list(REASONS).index(h) for h in HEAT]
    while len(out) < n:
        w = rng.gamma(np.array([0.0 if k == without else 1.0 for k in REASONS]), size=(4 * n, len(REASONS)))
        w /= w.sum(axis=1, keepdims=True)
        share = w[:, heat].sum(axis=1)
        out = np.vstack([out, w[(share >= least) & (share <= most)]])
    return out[:n]


def in_top(scores: np.ndarray, top=TOP) -> np.ndarray:
    """Mark the highest tenth in every column."""
    k = int(round(top * len(scores)))
    order = np.argpartition(-scores, k - 1, axis=0)[:k]
    out = np.zeros(scores.shape, bool)
    np.put_along_axis(out, order, True, axis=0)
    return out


def how_often(stand: pd.DataFrame, w: np.ndarray) -> np.ndarray:
    """Share of the sets of weights that put each neighbourhood in the top tenth."""
    return in_top(stand[list(REASONS)].to_numpy() @ w.T).mean(axis=1)
