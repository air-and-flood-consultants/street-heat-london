"""Test the maps and the model, then score every neighbourhood.

    python scripts/evaluate.py

Four tests:

1. The day map is made without the clearest hot day on record, 18 July 2022. Does it find that day's hottest neighbourhoods?
2. Do the day map and the night map match air temperature at weather stations?
3. Can the model tell the surface heat of a borough it has not seen, from what the ground is made of? Each borough is left out in turn.
4. How much does the priority list change when the weights do?
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import DMatrix, XGBRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from street_heat import priority, tables  # noqa: E402
from street_heat.model import DIRECTION, NAMES, around, cover, inputs, plant  # noqa: E402

DATA = ROOT / "data"
SETTINGS = dict(n_estimators=250, max_depth=6, learning_rate=0.08, subsample=0.7, colsample_bytree=0.7, min_child_weight=20, tree_method="hist", n_jobs=4, random_state=0)


def overlap(a, b, share=0.1):
    k = int(round(share * len(a)))
    return round(len(set(a.nlargest(k).index) & set(b.nlargest(k).index)) / k, 3)


def line(x, y, keep):
    a = np.column_stack([np.ones(keep.sum()), x[keep]])
    w = np.linalg.solve(a.T @ a + 1e-6 * np.eye(a.shape[1]), a.T @ y[keep])
    return lambda z: w[0] + z @ w[1:], w


def trees(x, y, keep):
    return XGBRegressor(**SETTINGS, monotone_constraints=DIRECTION).fit(x[keep], y[keep])


def worst(error, borough, names):
    per = {names[int(t) - 1]: float(error[borough == t].mean()) for t in np.unique(borough)}
    k = max(per, key=per.get)
    return {"worst_borough_error": round(per[k], 2), "worst_borough": k}


def main():
    raw = pd.read_csv(DATA / "neighbourhoods.csv.gz")
    d = raw.rename(columns={"typical": "day_heat", "night": "night_warmth", "canopy": "tree_cover"})
    grid, about = tables.grid(), tables.about()
    inside = grid["borough"] > 0
    result = {"scenes": len(about["scenes"]), "neighbourhoods": len(d)}

    # 1 and part of 2: do the maps hold up?
    s = pd.read_csv(ROOT / "not_published/stations.csv")
    six = s.day_surface.notna()
    r = lambda a, b: round(float(np.corrcoef(a, b)[0, 1]), 2)  # noqa: E731
    result["maps"] = {
        "day_map_and_record_day": {"correlation": r(d.day_heat, d.record_day), "hottest_tenth_shared": overlap(d.day_heat, d.record_day)},
        "building_cover_and_record_day": {"correlation": r(d.buildings, d.record_day), "hottest_tenth_shared": overlap(d.buildings, d.record_day)},
        "lack_of_green_and_record_day": {"correlation": r(-d.plants, d.record_day), "hottest_tenth_shared": overlap(-d.plants, d.record_day)},
        "early_years_and_2026": {"correlation": r(d.early, d.latest), "hottest_tenth_shared": overlap(d.early, d.latest)},
        "day_map_and_night_map": {"correlation": r(d.day_heat, d.night_warmth), "hottest_tenth_shared": overlap(d.day_heat, d.night_warmth)},
    }
    # the night map is ten times coarser, so compare again with the day map blurred to match
    km = around(grid["typical"], inside, 10)
    row, col = tables.cell(d.e, d.n)
    km = pd.Series(km[row, col], index=d.index)
    result["maps"]["day_map_at_1km_and_night_map"] = {"correlation": r(km, d.night_warmth), "hottest_tenth_shared": overlap(km, d.night_warmth)}
    result["stations"] = {
        "hot_days": int(s.hot_days[0]), "hot_days_at_all_ten": int(s.air_max_hot_days_n[0]), "hot_nights_at_all_ten": int(s.air_min_hot_nights_n[0]),
        "day_surface_with_hot_day_maximum": {"correlation": r(s.day_surface[six], s.air_max_hot_days[six]), "stations": int(six.sum())},
        "day_surface_with_hot_night_minimum": {"correlation": r(s.day_surface[six], s.air_min_hot_nights[six]), "stations": int(six.sum())},
        "night_surface_with_hot_night_minimum": {"correlation": r(s.night_surface, s.air_min_hot_nights), "stations": int(len(s))},
        "night_surface_with_hot_night_minimum_same_six": {"correlation": r(s.night_surface[six], s.air_min_hot_nights[six]), "stations": int(six.sum())},
    }

    # 3: the model, on boroughs it has not seen
    share = cover(grid)
    x_all = inputs(share, grid["height"], inside)
    ok = inside & (grid["water"] < 0.5) & np.isfinite(x_all).all(axis=-1) & np.isfinite(grid["typical"])
    x, y, b, green = x_all[ok], grid["typical"][ok].astype(np.float64), grid["borough"][ok], grid["plants"][ok][:, None]
    guess = {k: np.zeros(len(y)) for k in ("average_of_other_boroughs", "greenness_only", "straight_lines", "boosted_trees")}
    for t in np.unique(b):
        keep, out = b != t, b == t
        guess["average_of_other_boroughs"][out] = y[keep].mean()
        guess["greenness_only"][out] = line(green, y, keep)[0](green[out])
        guess["straight_lines"][out] = line(x, y, keep)[0](x[out])
        guess["boosted_trees"][out] = trees(x, y, keep).predict(x[out])
    result["unseen_boroughs"] = {
        k: {"typical_error": round(float(np.abs(p - y).mean()), 2), "share_explained": round(float(1 - ((p - y) ** 2).mean() / y.var()), 2),
            **worst(np.abs(p - y), b, about["boroughs"])}
        for k, p in guess.items()
    }
    result["cells"] = int(ok.sum())

    # what makes a cell hot, and what trees would do
    final = trees(x, y, np.ones(len(y), bool))
    why = np.abs(final.get_booster().predict(DMatrix(x[::5]), pred_contribs=True)[:, :-1]).mean(axis=0)
    joined = {k: float(why[i] + (why[NAMES.index(k + "_around")] if k + "_around" in NAMES else 0)) for i, k in enumerate(NAMES[:5])}
    result["what_drives_day_heat"] = {k: round(v / sum(joined.values()), 2) for k, v in joined.items()}
    now = final.predict(x)
    straight, w = line(x, y, np.ones(len(y), bool))
    result["straight_line_weights"] = dict(zip(("base", *NAMES), np.round(w, 2).tolist()))
    change = {}
    for extra in (0.1, 0.3):
        own = plant(share, extra)
        everywhere = inputs(own, grid["height"], inside)[ok]
        alone = x.copy()  # only this cell is planted: a 25th of the 500 m around it
        for i, k in enumerate(("trees", "green")):
            step = everywhere[:, i] - x[:, i]
            alone[:, i] = everywhere[:, i]
            alone[:, NAMES.index(k + "_around")] += step / 25
        alone = np.round(alone.astype(np.float64), 4).astype(np.float32)
        change[extra] = (final.predict(alone) - now, final.predict(everywhere) - now, straight(alone) - straight(x), straight(everywhere) - straight(x))
    lived = ok & (grid["buildings"] > 0.05)
    k = lived[ok]
    result["ten_points_more_tree_cover"] = {
        "one_cell_alone": {"boosted_trees": round(float(change[0.1][0][k].mean()), 2), "straight_lines": round(float(change[0.1][2][k].mean()), 2)},
        "whole_neighbourhood": {"boosted_trees": round(float(change[0.1][1][k].mean()), 2), "straight_lines": round(float(change[0.1][3][k].mean()), 2)},
    }

    def layer(v):
        out = np.full(inside.shape, np.nan, np.float32)
        out[ok] = v
        return out

    np.savez_compressed(DATA / "planting.npz", **{f"{name}_{int(100 * e)}": np.where(np.isnan(layer(v)), -9999, np.round(layer(v) * 100)).astype(np.int16)
                                                  for e in change for name, v in (("cell", change[e][0]), ("area", change[e][1]))})
    built = np.where(lived, layer(change[0.1][1]), np.nan)
    ids = tables.neighbourhood_ids()
    good = np.isfinite(built) & (ids > 0)
    n = np.bincount(ids[good], minlength=len(d) + 1)[1:]
    d["cooling_from_10_points_more_trees"] = np.where(n > 0, np.bincount(ids[good], built[good], minlength=len(d) + 1)[1:] / np.maximum(n, 1), np.nan)

    # 4: the priority list
    stand, w = priority.standing(d), priority.weights()
    d["how_often"] = priority.how_often(stand, w)
    equal = priority.in_top(stand.to_numpy().mean(axis=1, keepdims=True))[:, 0]
    d["equal_weights_top"] = equal
    again = priority.how_often(stand, priority.weights(seed=1))
    people = d.people
    firm, rare = d.how_often >= priority.FIRM, d.how_often <= priority.RARE
    middle = priority.how_often(stand, priority.weights(most=2 / 3))
    any_weight = priority.how_often(stand, priority.weights(least=0.0))
    without = {}
    for c in priority.REASONS:
        f2 = priority.how_often(stand, priority.weights(without=c)) >= priority.FIRM
        without[c] = {"firm": int(f2.sum()), "of_the_original": int((f2 & firm).sum())}
    result["leave_out_one_measure"] = without
    result["firm_if_the_bar_is"] = {f"{int(100 * k)}%": int((d.how_often >= k).sum()) for k in (0.8, 0.9, 0.95)}
    result["priority"] = {
        "sets_of_weights": len(w), "top_tenth": int(equal.sum()),
        "firm": int(firm.sum()), "people_there": int(people[firm].sum()),
        "rarely_or_never": int(rare.sum()), "depends": int((~firm & ~rare).sum()),
        "still_firm_if_heat_gets_a_third_to_two_thirds": int((firm & (middle >= priority.FIRM)).sum()),
        "still_firm_if_heat_can_get_any_weight": int((firm & (any_weight >= priority.FIRM)).sum()), "firm_if_heat_can_get_any_weight": int((any_weight >= priority.FIRM).sum()),
        "equal_weights_list_that_drops_out_for_most_weights": int((equal & (d.how_often < 0.5)).sum()),
        "largest_difference_with_other_random_weights": round(float(np.abs(again - d.how_often).max()), 3),
        "by_borough": d[firm].borough.value_counts().to_dict(),
    }
    for c in priority.REASONS:
        d[f"rank_{c}"] = stand[c].round(3)
    drop = ["record_day", "early", "latest", "over_75_pct", "plants", "reflect"]
    d.drop(columns=drop).round({"how_often": 3, "cooling_from_10_points_more_trees": 2}).to_csv(DATA / "priorities.csv.gz", index=False)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
