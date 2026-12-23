"""The versions of the heat model we tried and did not use, on boroughs left out. Writes results/variants.json.

    python scripts/compare_models.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from xgboost import XGBRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from evaluate import SETTINGS  # noqa: E402
from street_heat import tables  # noqa: E402
from street_heat.model import DIRECTION, around, cover, inputs  # noqa: E402


def main():
    g = tables.grid()
    inside, s = g["borough"] > 0, cover(g)
    x = inputs(s, g["height"], inside)
    ok = inside & (g["water"] < 0.5) & np.isfinite(x).all(axis=-1) & np.isfinite(g["typical"])
    y, b, base = g["typical"][ok].astype(float), g["borough"][ok], x[ok]
    wide = np.stack([around(v, inside, 11) for v in (s["trees"], s["trees"] + s["plants"], s["buildings"], s["water"])], axis=-1)[ok]

    def error(z, rule):
        p = np.zeros(len(y))
        for t in np.unique(b):
            k = b != t
            p[~k] = XGBRegressor(**SETTINGS, **({"monotone_constraints": rule} if rule else {})).fit(z[k], y[k]).predict(z[~k])
        return round(float(np.abs(p - y).mean()), 2)

    out = {
        "used": error(base, DIRECTION),
        "without_the_rule_that_planting_never_warms": error(base, None),
        "with_a_wider_ring_of_1100_m": error(np.hstack([base, wide]), DIRECTION + (-1, -1, 0, -1)),
        "with_reflected_sunlight": error(np.hstack([base, g["reflect"][ok][:, None]]), DIRECTION + (0,)),
    }
    (ROOT / "results/variants.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out)


if __name__ == "__main__":
    main()
