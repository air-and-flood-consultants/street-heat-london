"""The three questions this tool answers, as plain functions that return plain dictionaries.

``area``     how hot is this neighbourhood by day and by night, who lives there, and how firm is its place in the queue?
``borough``  which neighbourhoods in this borough should come first?
``place``    what is the ground made of at this spot, how hot does it get, and what would more trees do?
"""

from __future__ import annotations

import numpy as np
from pyproj import Transformer

from . import tables
from .priority import FIRM, RARE, REASONS

NOTE = (
    "Day heat is the temperature of the ground, roofs and treetops seen by satellite around noon on clear summer days, not air temperature. "
    "Night warmth is a 1 km picture. Neither says how hot it gets inside a home. A first look from open data, not a heat risk assessment."
)
TREES = (
    "The tree figure compares places that have more and fewer trees today. It is not a before and after, it includes the cool treetops "
    "themselves, and the air cools far less."
)
WEIGHTS = "We tried 5,000 random sets of weights over six measures. Heat always gets at least a third of the weight."
HIGH = 0.8  # a measure stands out when at least this share of London is lower


class NotFound(ValueError):
    """No neighbourhood, borough or place matches."""


def _deg(v):
    """One decimal, never "-0.0", and None where the satellite has no reading."""
    return round(float(v), 1) + 0.0 if np.isfinite(v) else None


def _standing(v):
    return "a firm priority" if v >= FIRM else "depends on the weights you choose" if v > RARE else "rarely or never comes first"


def _row(r, mean) -> dict:
    ranks = {c: float(r[f"rank_{c}"]) for c in REASONS}
    cooling = r.cooling_from_10_points_more_trees
    return {
        "code": r.code,
        "neighbourhood": r["name"],
        "borough": r.borough,
        "people": int(r.people),
        "day_heat_against_average": _deg(r.day_heat - mean.day_heat),
        "night_warmth_against_average": _deg(r.night_warmth - mean.night_warmth),
        "tree_cover_pct": round(100 * float(r.tree_cover)),
        "in_top_tenth_for_pct_of_weights": round(100 * float(r.how_often)),
        "standing": _standing(r.how_often),
        "what_stands_out": [REASONS[c] for c, v in sorted(ranks.items(), key=lambda kv: -kv[1]) if v >= HIGH],
        "higher_than_pct_of_london": {REASONS[c]: round(100 * v) for c, v in ranks.items()},
        "day_heat_change_with_10_points_more_trees": _deg(cooling),
    }


def _mean():
    return tables.neighbourhoods()[["day_heat", "night_warmth"]].mean()


def area(query: str) -> dict:
    """One neighbourhood of about 1,700 people, by postcode, census code (E01...) or census name (Newham 031A)."""
    d, q = tables.neighbourhoods(), " ".join(str(query).split())
    if len(q) < 4:
        raise NotFound("Give a London postcode, or a census neighbourhood code or name.")
    hit = d[(d.code == q.upper()) | (d.name.str.lower() == q.lower())]
    if hit.empty:
        row = tables.postcodes().get(q.replace(" ", "").upper())
        if row is None:
            raise NotFound(f"{q} is not in our list. We cover Greater London only. If the postcode is in London, try one next to it.")
        hit = d.iloc[[int(row) - 1]]
    return {**_row(hit.iloc[0], _mean()), "weights": WEIGHTS, "note": f"{NOTE} {TREES}"}


def borough(name: str, top: int = 10) -> dict:
    """A borough's neighbourhoods, those that come first for the most sets of weights at the top. ``top`` is 1 to 100."""
    d = tables.neighbourhoods()
    if not 1 <= int(top) <= 100:
        raise NotFound("top must be between 1 and 100")
    q = " ".join(str(name).lower().replace("&", " and ").split()).removesuffix(" council")
    if q != "city of london":
        for start in ("london borough of ", "royal borough of ", "city of ", "lb "):
            q = q.removeprefix(start)
    names = {b.lower(): b for b in d.borough.unique()}
    if q not in names:
        near = sorted(b for k, b in names.items() if q and q in k)
        raise NotFound(f"{name} is not a London borough." + (f" Did you mean {', '.join(near)}?" if near else ""))
    b, mean = d[d.borough == names[q]], _mean()
    first = b.sort_values(["how_often", "day_heat"], ascending=False).head(int(top))
    return {
        "borough": names[q],
        "neighbourhoods": len(b),
        "people": int(b.people.sum()),
        "day_heat_against_average": _deg(b.day_heat.mean() - mean.day_heat),
        "night_warmth_against_average": _deg(b.night_warmth.mean() - mean.night_warmth),
        "tree_cover_pct": round(100 * float(b.tree_cover.mean())),
        "firm_priorities": int((b.how_often >= FIRM).sum()),
        "first": [_row(r, mean) for _, r in first.iterrows()],
        "weights": WEIGHTS,
        "note": f"{NOTE} {TREES}",
    }


def place(x: float, y: float, trees: float = 10) -> dict:
    """The 100 m square around a spot in London, and what more tree cover there would do.

    ``x, y`` are easting and northing in metres, or latitude and longitude in degrees. ``trees`` is how many points of tree cover to
    add, 0 to 30: 10 means going from, say, 8% to 18% of the ground.
    """
    x, y, trees = float(x), float(y), float(trees)
    if not 0 <= trees <= 30:  # also catches "not a number"
        raise NotFound("trees must be between 0 and 30 points of extra cover")
    if 49 <= x <= 56 and -7 <= y <= 2.5:
        x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform(y, x)
    g = tables.grid()
    if not (np.isfinite(x) and np.isfinite(y)):
        raise NotFound("Give easting and northing, or latitude and longitude.")
    r, c = (int(v) for v in tables.cell(x, y))
    if not (0 <= r < g["borough"].shape[0] and 0 <= c < g["borough"].shape[1]) or not g["borough"][r, c]:
        raise NotFound("That spot is not in London. Give easting and northing in metres, or latitude then longitude.")
    v = {k: float(a[r, c]) for k, a in g.items()}
    out = {
        "easting": int(round(x)),
        "northing": int(round(y)),
        "borough": tables.about()["boroughs"][int(v["borough"]) - 1],
        "day_heat_against_average": _deg(v["typical"] - _mean().day_heat),
        "night_warmth_against_average": _deg(v["night"] - _mean().night_warmth),
        "ground_pct": {"trees": round(100 * v["canopy"]), "buildings": round(100 * v["buildings"]), "water": round(100 * v["water"])},
    }
    p = {k: float(a[r, c]) for k, a in tables.planting().items()}
    if np.isfinite(p["cell_10"]):
        change = {k: _deg(np.interp(trees, [0, 10, 30], [0, p[f"{k}_10"], p[f"{k}_30"]])) for k in ("cell", "area")}
        out["day_heat_change_with_more_trees"] = {"points_added": trees, "only_this_square": change["cell"], "all_squares_around_it_too": change["area"]}
    return {**out, "note": f"{NOTE} {TREES}"}


__all__ = ["area", "borough", "place", "NotFound"]
