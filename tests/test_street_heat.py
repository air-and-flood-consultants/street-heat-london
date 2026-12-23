import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from street_heat import cli, priority, tables, tool
from street_heat.model import NAMES, around, cover, inputs, plant

ROOT = Path(__file__).resolve().parents[1]
METRICS = json.loads((ROOT / "results/metrics.json").read_text())


# --- ground cover


def ground(n=9):
    g = {"canopy": np.full((n, n), 0.1), "plants": np.full((n, n), 0.4), "buildings": np.full((n, n), 0.3), "water": np.zeros((n, n))}
    return g, np.ones((n, n), bool)


def test_cover_shares_stay_between_nothing_and_everything():
    s = cover(ground()[0])
    assert s["plants"][0, 0] == pytest.approx((0.4 - 0.15) / 0.65 - 0.1)
    assert all((v >= 0).all() and (v <= 1).all() for v in s.values())


def test_around_ignores_cells_outside_london():
    v, inside = np.ones((9, 9)), np.zeros((9, 9), bool)
    inside[:, :5] = True
    v[:, 5:] = 100
    assert np.allclose(around(v, inside)[:, :5], 1)


def test_planting_takes_hard_ground_first_and_never_a_roof_or_water():
    g, _ = ground()
    g["buildings"][:] = 0.85
    s = cover(g)
    more = plant(s, 0.3)
    free = 1 - s["trees"] - s["plants"] - s["buildings"]
    assert (more["buildings"] == s["buildings"]).all() and (more["water"] == s["water"]).all()
    assert np.allclose(more["trees"] - s["trees"], np.minimum(0.3, np.clip(free, 0, 1) + s["plants"]))
    assert sum(more[k] for k in more).max() <= max(1.0, sum(s[k] for k in s).max()) + 1e-9


def test_inputs_have_one_layer_per_name():
    g, inside = ground()
    assert inputs(cover(g), np.zeros((9, 9)), inside).shape == (9, 9, len(NAMES))


# --- priorities


def test_weights_add_up_and_heat_gets_its_share():
    w = priority.weights(500)
    heat = [list(priority.REASONS).index(h) for h in priority.HEAT]
    assert w.shape == (500, 6) and np.allclose(w.sum(axis=1), 1) and (w >= 0).all()
    assert w[:, heat].sum(axis=1).min() >= priority.LEAST_HEAT
    assert priority.weights(500, most=0.5)[:, heat].sum(axis=1).max() <= 0.5


def test_a_place_that_is_worst_on_everything_is_always_first():
    s = pd.DataFrame(np.random.default_rng(0).uniform(0, 0.9, (200, 6)), columns=list(priority.REASONS))
    s.iloc[7], s.iloc[8] = 1.0, 0.0
    f = priority.how_often(s, priority.weights(300))
    assert f[7] == 1 and f[8] == 0 and f.mean() == pytest.approx(0.1)


def test_the_top_tenth_is_a_tenth_in_every_column():
    x = np.random.default_rng(1).normal(size=(4994, 7))
    assert (priority.in_top(x).sum(axis=0) == 499).all()


# --- the published tables


def test_tables_are_whole():
    d = tables.neighbourhoods()
    assert len(d) == 4994 and d.code.is_unique and d.borough.nunique() == 33
    assert d[["day_heat", "night_warmth", "how_often", "people", "tree_cover"]].notna().all().all()
    assert d.people.sum() == pytest.approx(8.8e6, rel=0.01)
    assert tables.postcodes().index.is_unique and tables.postcodes().between(1, 4994).all()


def test_the_published_priorities_match_a_fresh_calculation():
    d = tables.neighbourhoods()
    fresh = priority.how_often(priority.standing(d), priority.weights())
    assert np.abs(fresh - d.how_often).max() < 0.02


def test_more_trees_never_warm_a_place_in_the_model():
    p = tables.planting()
    for k in ("cell", "area"):
        assert np.nanmax(p[f"{k}_10"]) <= 0 and np.nanmax(p[f"{k}_30"] - p[f"{k}_10"]) <= 0.011
    assert np.nanmean(p["area_10"]) < np.nanmean(p["cell_10"])


# --- the three questions


def test_one_area_by_postcode_code_or_name():
    a = tool.area("e13 8jh")
    assert a["borough"] == "Newham"
    assert tool.area(a["code"].lower()) == a == tool.area(a["neighbourhood"].upper())


def test_a_borough_is_sorted_and_counts_agree():
    r = tool.borough("newham", 100)
    v = [x["in_top_tenth_for_pct_of_weights"] for x in r["first"]]
    assert v == sorted(v, reverse=True) and r["firm_priorities"] == sum(x["standing"] == "a firm priority" for x in r["first"])
    assert tool.borough("London Borough of Newham", 100) == r


def test_a_square_without_a_reading_says_so(capsys):
    r = tool.place(505000, 176000)  # a terminal roof at Heathrow
    assert r["day_heat_against_average"] is None
    assert cli.main(["place", "505000", "176000"]) == 0 and "no satellite reading here" in capsys.readouterr().out
    assert cli.main(["place", "505000", "176000", "--json"]) == 0 and "NaN" not in capsys.readouterr().out


@pytest.mark.parametrize("name", ["Hammersmith & Fulham", "LB Newham", "Newham Council", "City of Westminster", "City of London"])
def test_other_ways_to_write_a_borough_work(name):
    assert tool.borough(name, 1)["borough"] in {"Hammersmith and Fulham", "Newham", "Westminster", "City of London"}


def test_london_on_its_own_is_not_a_borough():
    with pytest.raises(tool.NotFound):
        tool.borough("London")


def test_the_heat_condition_is_always_stated(capsys):
    assert cli.main(["area", "E13", "8JH"]) == 0 and "at least a third" in capsys.readouterr().out
    assert cli.main(["borough", "Newham"]) == 0 and "at least a third" in capsys.readouterr().out


def test_both_kinds_of_coordinates_agree_and_trees_cool():
    a, b = tool.place(540500, 183000, 20), tool.place(51.5267, 0.0247, 20)
    assert a["borough"] == b["borough"] == "Newham"
    t = a["day_heat_change_with_more_trees"]
    assert t["all_squares_around_it_too"] <= t["only_this_square"] <= 0
    assert set(tool.place(540500, 183000, 0)["day_heat_change_with_more_trees"].values()) == {0.0}


@pytest.mark.parametrize("ask", [
    lambda: tool.area(""), lambda: tool.area("M1 1AE"), lambda: tool.area("E1"), lambda: tool.borough(""), lambda: tool.borough("Leeds"),
    lambda: tool.borough("Newham", 0), lambda: tool.place(48.8, 2.3), lambda: tool.place(0, 0), lambda: tool.place(float("nan"), 1),
    lambda: tool.place(540500, 183000, 90), lambda: tool.place(540500, 183000, float("nan")),
])
def test_bad_questions_are_refused_in_words(ask):
    with pytest.raises(tool.NotFound, match=r"\w+ \w+"):
        ask()


@pytest.mark.parametrize("args", [["area", "E13", "8JH"], ["borough", "Tower", "Hamlets", "--top", "3"], ["place", "51.5133", "-0.0886", "--trees", "5"]])
def test_command_line_prints_an_answer(args, capsys):
    assert cli.main(args) == 0 and "not air temperature" in capsys.readouterr().out
    assert cli.main([*args, "--json"]) == 0 and json.loads(capsys.readouterr().out)["note"]


def test_command_line_says_what_went_wrong(capsys):
    assert cli.main(["borough", "Hammersmith"]) == 2 and "Hammersmith and Fulham" in capsys.readouterr().err


def test_the_readme_quotes_the_measured_results():
    text = " ".join((ROOT / "README.md").read_text().split())
    p, u, s, w = METRICS["priority"], METRICS["unseen_boroughs"], METRICS["stations"], METRICS["maps"]
    assert f"**{p['firm']} neighbourhoods, home to about {round(p['people_there'], -3):,} people, are firm priorities" in text
    assert f"{p['by_borough']['Newham']} of them are in Newham" in text and f"{p['by_borough']['Southwark']} in Southwark" in text
    assert f"{p['equal_weights_list_that_drops_out_for_most_weights']} of the {p['top_tenth']}" in text
    assert f"{w['day_map_and_night_map']['hottest_tenth_shared']:.0%} of the neighbourhoods" in text
    assert f"{w['day_map_and_record_day']['hottest_tenth_shared']:.0%} of that day" in text
    assert f"{p['still_firm_if_heat_can_get_any_weight']} of the {p['firm']} stay firm" in text
    for label, key in {"Average of the other boroughs": "average_of_other_boroughs", "Greenness alone": "greenness_only", "with straight lines": "straight_lines", "with boosted trees": "boosted_trees"}.items():
        line = next(v for v in (ROOT / "README.md").read_text().splitlines() if v.startswith("|") and label in v)
        assert f"{u[key]['typical_error']:.2f}" in line and f"{u[key]['worst_borough_error']:.1f}" in line, label
    assert f"correlation {s['night_surface_with_hot_night_minimum']['correlation']}" in text and f"correlation {s['day_surface_with_hot_night_minimum']['correlation']}" in text
    out = [v["of_the_original"] for v in METRICS["leave_out_one_measure"].values()]
    assert f"between {min(out)} and {max(out)} of the {p['firm']} stay firm" in text
    assert f"finds {w['building_cover_and_record_day']['hottest_tenth_shared']:.0%}, and lack of green {w['lack_of_green_and_record_day']['hottest_tenth_shared']:.0%}" in text
    t = METRICS["ten_points_more_tree_cover"]["whole_neighbourhood"]
    assert f"{abs(t['straight_lines']):.1f} to {abs(t['boosted_trees']):.1f} °C" in text


def test_the_mcp_server_offers_the_questions_and_gives_reasons():
    pytest.importorskip("mcp")
    import asyncio

    from mcp.server.mcpserver.exceptions import ToolError

    from street_heat import mcp_server

    assert {t.name for t in asyncio.run(mcp_server.server.list_tools())} == {"neighbourhood_heat", "borough_heat_priorities", "place_heat"}
    with pytest.raises(ToolError, match="Hammersmith and Fulham"):
        mcp_server.borough_heat_priorities("Hammersmith")
