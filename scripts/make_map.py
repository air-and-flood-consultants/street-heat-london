"""Write docs/index.html, the demo page.

    python scripts/make_map.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from page import bars, legend, render, table  # noqa: E402
from street_heat import tables  # noqa: E402
from street_heat.priority import FIRM, REASONS  # noqa: E402

RAMP = ["#fde6d3", "#f9bb8b", "#ee8342", "#c0531a", "#7a2f0b"]  # one orange ramp, light to dark
LAYERS = {
    "first": ("Where to act first", ["never in the top tenth", "for up to a quarter of weights", "a quarter to two thirds", "two thirds to nine tenths", "nine tenths or more: firm"], [0.0005, 0.25, 2 / 3, FIRM]),
    "day": ("Hot ground by day", ["2 °C or more below average", "2 to 0.7 below", "within 0.7 of average", "0.7 to 2 above", "2 °C or more above average"], [-2, -0.7, 0.7, 2]),
    "night": ("Warm nights", ["0.6 °C or more below average", "0.6 to 0.2 below", "within 0.2 of average", "0.2 to 0.6 above", "0.6 °C or more above average"], [-0.6, -0.2, 0.2, 0.6]),
}


def main():
    d = tables.neighbourhoods()
    m = json.loads((ROOT / "results/metrics.json").read_text())
    boroughs = sorted(d.borough.unique())
    day, night = d.day_heat - d.day_heat.mean(), d.night_warmth - d.night_warmth.mean()
    why = [[i for i, c in enumerate(REASONS) if r[f"rank_{c}"] >= 0.8] for _, r in d.iterrows()]
    areas = [
        [r["name"], boroughs.index(r.borough), int(r.people), round(r.how_often, 3), round(x, 1) + 0.0, round(y, 1) + 0.0, round(100 * r.tree_cover), w]
        for (_, r), x, y, w in zip(d.iterrows(), day, night, why)
    ]
    keys = {k: legend(list(zip(RAMP, labels))) for k, (_, labels, _) in LAYERS.items()}
    js = f"""
const C={json.dumps(RAMP)},CUT={json.dumps({k: v[2] for k, v in LAYERS.items()})},COL={{first:3,day:4,night:5}},KEY={json.dumps(keys)};
const sign=v=>(v>0?'+':'')+v+' °C';
const say=a=>tip({{'Neighbourhood':a[0],'People':a[2].toLocaleString('en-GB'),'In London\\'s top tenth for':Math.round(100*a[3])+'% of weights','Ground by day, against average':sign(a[4]),
'At night, against average':sign(a[5]),'Tree cover':a[6]+'%','Stands out for':a[7].map(i=>DATA.reasons[i]).join(', ')||'nothing'}});
let layer='first';
const shade=a=>C[CUT[layer].filter(c=>a[COL[layer]]>=c).length];
const look=a=>({{color:'#fff',weight:.4,opacity:.6,fillColor:shade(a),fillOpacity:.82}});
const open=r=>{{let y=0,x=0;const p=[];for(let i=0;i<r.length;i+=2){{y+=r[i];x+=r[i+1];p.push([y/1e4,x/1e4])}}return p}};
const shapes=DATA.areas.map((a,i)=>L.polygon(DATA.rings[i].map(r=>[open(r)]),look(a)).bindTooltip(()=>say(a),{{sticky:true}}).addTo(map));
document.querySelectorAll('input[name=layer]').forEach(b=>b.addEventListener('change',()=>{{layer=b.value;shapes.forEach((s,i)=>s.setStyle(look(DATA.areas[i])));
document.getElementById('key').innerHTML=KEY[layer]}}));
document.getElementById('go').addEventListener('change',e=>{{const k=+e.target.value;if(k<0){{map.setView([51.49,-0.1],10);return}}
map.fitBounds(L.featureGroup(shapes.filter((s,i)=>DATA.areas[i][1]===k)).getBounds())}});
"""
    pick = "".join(
        f'<label style="margin-right:16px"><input type="radio" name="layer" value="{k}"{" checked" if k == "first" else ""}> {v[0]}</label>' for k, v in LAYERS.items()
    )
    choose = "".join(f'<option value="{i}">{b}</option>' for i, b in enumerate(boroughs))
    g = d.assign(day=day, night=night, firm=d.how_often >= FIRM).groupby("borough")
    rows = [
        [b, len(v), int(v.firm.sum()), f"{int(v.people[v.firm].sum()):,}", f"{v.day.mean() + 0.0:+.1f}", f"{v.night.mean() + 0.0:+.1f}", f"{100 * v.tree_cover.mean():.0f}%"]
        for b, v in sorted(g, key=lambda x: (-x[1].firm.sum(), -x[1].day.mean()))
    ]
    first = d[d.how_often >= FIRM].sort_values(["how_often", "day_heat"], ascending=False)
    top = [
        [r["name"], f"{r.people:,}", f"{100 * r.how_often:.0f}%", f"{r.day_heat - d.day_heat.mean():+.1f}", f"{r.night_warmth - d.night_warmth.mean():+.1f}", f"{100 * r.tree_cover:.0f}%"]
        for _, r in first.iterrows()
    ]
    p, u, maps = m["priority"], m["unseen_boroughs"], m["maps"]
    page = render(
        title="Summer heat in London: where should we act first?",
        lede=f"{m['neighbourhoods']:,} neighbourhoods scored on hot ground by day, warm nights, age, health, income and homes, under {p['sets_of_weights']:,} different sets of weights. "
        "Heat always counts for at least a third. A place is a firm priority when it is in London's top tenth for at least nine in ten of the sets. The six measures are "
        'our choice: see <a href="https://github.com/air-and-flood-consultants/street-heat-london#limits">the limits</a> and '
        '<a href="https://github.com/air-and-flood-consultants/street-heat-london/blob/main/docs/METHOD.md">the method</a>.'
        f'</p><div class="lede" style="display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;max-width:none"><span>{pick}</span>'
        f'<label>Go to <select id="go" style="font:inherit;padding:4px 8px"><option value="-1">all of London</option>{choose}</select></label></div><p hidden>',
        tiles=[
            (f"{p['firm']}", f"neighbourhoods are firm priorities, home to {p['people_there']:,} people"),
            (f"{p['equal_weights_list_that_drops_out_for_most_weights'] / p['top_tenth']:.0%}", "of the list you get by counting everything equally drops out under most other weights"),
            (f"{maps['day_map_and_night_map']['hottest_tenth_shared']:.0%}", "of the neighbourhoods hottest by day are also among the warmest at night"),
        ],
        data={"areas": areas, "rings": json.loads((ROOT / "data/outlines.json").read_text()), "reasons": list(REASONS.values())},
        map_js=js,
        legend_html=f'<div id="key">{keys["first"]}</div>',
        body="<h2>Firm priorities</h2><p class=\"lede\">In the top tenth for at least nine in ten sets of weights. Day and night are °C against the average London neighbourhood.</p>"
        + table(["Neighbourhood", "People", "In top tenth", "Ground by day", "At night", "Tree cover"], top)
        + "<h2>By borough</h2>"
        + table(["Borough", "Neighbourhoods", "Firm priorities", "People there", "Ground by day", "At night", "Tree cover"], rows)
        + "<h2>Can we tell how hot the ground gets from what it is made of?</h2><p class=\"lede\">Typical error in °C in boroughs left out of the fit. Shorter is better.</p>"
        + bars([
            ("Average of other boroughs", u["average_of_other_boroughs"]["typical_error"], True),
            ("Greenness alone", u["greenness_only"]["typical_error"], True),
            ("Ground cover, straight lines", u["straight_lines"]["typical_error"], True),
            ("Ground cover, boosted trees (this model)", u["boosted_trees"]["typical_error"], False),
        ], top=2.4, fmt="{:.2f}"),
        footer="A first look from open data, not a heat risk assessment. Day heat is the temperature of the ground, roofs and treetops seen by satellite at about noon, not air "
        "temperature. Night warmth comes from 1 km pixels. Landsat images courtesy of the US Geological Survey, MODIS from NASA. Tree cover: Meta and World Resources "
        "Institute, High Resolution Canopy Height Maps, CC BY 4.0, source imagery &copy; 2016 Maxar. Source: Office for National Statistics, and Ministry of Housing, Communities and Local Government, licensed under the Open Government Licence v3.0. "
        "Contains OS data &copy; Crown copyright and database right 2026. Built by Air &amp; Flood Consultants. Code: Apache 2.0.",
        centre=(51.49, -0.1),
        zoom=10,
    )
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/index.html").write_text(page)
    print(f"docs/index.html {len(page) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
