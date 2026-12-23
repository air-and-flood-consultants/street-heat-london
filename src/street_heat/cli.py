"""Command line: street-heat area | borough | place"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .tool import NotFound, area, borough, place


def _than(v, what):
    if v is None:
        return "no satellite reading here"
    return f"{abs(v)} C {'hotter' if v > 0 else 'cooler'} than the average London neighbourhood{what}" if v else f"average for London{what}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="street-heat", description="Where London's streets are hottest by day and by night, and where to act first.")
    ap.add_argument("--version", action="version", version=__version__)
    either = argparse.ArgumentParser(add_help=False)
    either.add_argument("--json", action="store_true", help="print the full answer as JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("area", help="one neighbourhood, by postcode or census name", parents=[either])
    s.add_argument("query", nargs="+")
    b = sub.add_parser("borough", help="a borough's neighbourhoods, the firmest priorities first", parents=[either])
    b.add_argument("name", nargs="+")
    b.add_argument("--top", type=int, default=10)
    p = sub.add_parser("place", help="a spot: easting northing, or latitude longitude", parents=[either])
    p.add_argument("x", type=float)
    p.add_argument("y", type=float)
    p.add_argument("--trees", type=float, default=10, help="points of tree cover to add, 0 to 30")
    a = ap.parse_args(argv)
    try:
        r = area(" ".join(a.query)) if a.cmd == "area" else borough(" ".join(a.name), a.top) if a.cmd == "borough" else place(a.x, a.y, a.trees)
    except NotFound as e:
        print(e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "borough":
        print(f"{r['borough']}: {r['neighbourhoods']} neighbourhoods, {r['people']:,} people, tree cover {r['tree_cover_pct']}%.")
        print(f"By day: {_than(r['day_heat_against_average'], '')}. At night: {_than(r['night_warmth_against_average'], '')}.")
        print(f"Firm priorities: {r['firm_priorities']}. They are in London's top tenth for at least 9 in 10 of the sets of weights we tried.")
        print(f"  {'Neighbourhood':<30}{'In top tenth':>13}{'Day':>7}{'Night':>7}{'Trees':>7}  What stands out")
        for m in r["first"]:
            print(
                f"  {m['neighbourhood']:<30}{m['in_top_tenth_for_pct_of_weights']:>12}%{m['day_heat_against_average']:>+7}"
                f"{m['night_warmth_against_average']:>+7}{m['tree_cover_pct']:>6}%  {', '.join(m['what_stands_out'])}"
            )
        print("In top tenth: the share of 5,000 sets of weights that put it in London's top tenth. Heat always gets at least a third of the weight.")
    else:
        if a.cmd == "area":
            print(f"{r['neighbourhood']} ({r['code']}), {r['people']:,} people, tree cover {r['tree_cover_pct']}%")
        else:
            g = r["ground_pct"]
            print(f"{r['borough']}, the 100 m square at {r['easting']}, {r['northing']}: trees {g['trees']}%, buildings {g['buildings']}%, water {g['water']}%")
        print(f"Ground by day: {_than(r['day_heat_against_average'], '')}.")
        print(f"At night: {_than(r['night_warmth_against_average'], '')}.")
        if a.cmd == "area":
            print(f"In London's top tenth for {r['in_top_tenth_for_pct_of_weights']}% of the sets of weights we tried: {r['standing']}.")
            print(r["weights"])
            if r["what_stands_out"]:
                print("What stands out: " + ", ".join(r["what_stands_out"]) + ".")
            if r["day_heat_change_with_10_points_more_trees"] is not None:
                v = r["day_heat_change_with_10_points_more_trees"]
                print(f"With ten points more tree cover in place of roads and yards, our model puts the ground by day about {abs(v)} C {'cooler' if v < 0 else 'warmer'}.")
        elif "day_heat_change_with_more_trees" in r:
            t = r["day_heat_change_with_more_trees"]
            print(f"Places with {t['points_added']:g} points more tree cover, ground by day: {t['only_this_square']:+} C if only here, {t['all_squares_around_it_too']:+} C if all around too.")
    print(r["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
