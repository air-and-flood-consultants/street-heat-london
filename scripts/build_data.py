"""Turn the downloads into the small tables the tool needs.

    python scripts/build_data.py --raw <folder>

Everything is put on one 25 m grid first. The published grid is 100 m, because that is what the satellite's heat sensor can see.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import rasterio.features
import shapely
from rasterio.transform import from_origin
from pyproj import Transformer
from scipy.ndimage import map_coordinates, uniform_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_landsat import CELL, EAST, NORTH, SHAPE, SOUTH, WEST  # noqa: E402
from fetch_layers import STATIONS  # noqa: E402

RECORD = "2022-07-18"  # the day before 40 C was passed for the first time, and fully clear at the satellite's pass
LONDON_POST_AREAS = set("br cr da e ec en ha ig kt n nw rm se sm sw tn tw ub w wc wd".split())
BIG = 4  # 25 m cells to a side of a 100 m cell


def heat(folder):
    """How much hotter or cooler each cell is than the whole window on the same day, averaged over days.

    Not every scene covers every cell, so the day's level and the cell's difference are settled in turn.
    """
    files = {f.name[:10] + f.name[10:]: f for f in sorted(folder.glob("*.npz"))}
    groups = {
        "typical": [f for k, f in files.items() if not k.startswith(RECORD)],
        "early": [f for k, f in files.items() if k[:4] <= "2021"],
        "latest": [f for k, f in files.items() if k[:4] == "2026"],
    }

    def scene(f):
        a = np.load(f)["celsius10"].astype(np.float32)
        a[a == -9999] = np.nan
        return a / 10

    out = {}
    for name, fs in groups.items():
        cell = np.zeros(SHAPE, np.float32)
        for _ in range(4):
            total, n = np.zeros(SHAPE, np.float32), np.zeros(SHAPE, np.uint8)
            for f in fs:
                a = scene(f)
                level = np.nanmean(a - cell)
                ok = np.isfinite(a)
                total[ok] += a[ok] - level
                n += ok
            new = np.where(n >= min(3, len(fs)), total / np.maximum(n, 1), np.nan)
            cell = np.where(np.isfinite(new), new, 0)
        out[name] = new
        print(name, len(fs), "scenes; cells seen on", int(n[n > 0].min()), "to", int(n.max()), "days", flush=True)
    a = scene(next(f for k, f in files.items() if k.startswith(RECORD)))
    out["record_day"] = a - np.nanmean(a)
    return out, sorted(k[:10] for k in files)


def night(raw):
    """Night warmth on the 25 m grid, smoothed between the satellite's 1 km pixels, as a difference from the window's own mean."""
    z = np.load(raw / "heat/nights.npz")
    a, w, n, c = z["warmer"], float(z["west"]), float(z["north"]), float(z["cell"])
    a = uniform_filter(np.where(np.isnan(a), np.nanmean(a), a), 3)
    y, x = NORTH - (np.arange(SHAPE[0]) + 0.5) * CELL, WEST + (np.arange(SHAPE[1]) + 0.5) * CELL
    r, q = np.meshgrid((n - y) / c - 0.5, (x - w) / c - 0.5, indexing="ij")
    out = map_coordinates(a, [r, q], order=1).astype(np.float32)
    return out - out.mean(), (a - out.mean(), w, n, c)


def weather(raw, day, night_map):
    """Air temperature at ten weather stations against the two satellite maps at the same spots."""
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    a, w, n0, c = night_map
    rows, lows, highs = [], {}, {}
    for i, (name, lat, lon) in STATIONS.items():
        files = sorted((raw / "heat/stations").glob(f"{i}-*.gz"))
        d = pd.concat(pd.read_csv(f, sep=r"\s+", header=None, na_values=-9999) for f in files)
        t = pd.to_datetime(dict(year=d[0], month=d[1], day=d[2], hour=d[3]))
        d = d.assign(t=t, air=d[4] / 10, hour=d[3])[d[1].isin([6, 7, 8])]
        dark, light = d[(d.hour >= 20) | (d.hour <= 6)], d[(d.hour >= 9) & (d.hour <= 18)]
        lo = dark.groupby((dark.t + pd.Timedelta("6h")).dt.date - pd.Timedelta("1D")).air.agg(["min", "count"])
        hi = light.groupby(light.t.dt.date).air.agg(["max", "count"])
        lows[name], highs[name] = lo["min"][lo["count"] >= 9], hi["max"][hi["count"] >= 8]
        e, n = to.transform(lon, lat)
        r, q = int((NORTH - n) // CELL), int((e - WEST) // CELL)
        inside = 8 <= r < SHAPE[0] - 8 and 8 <= q < SHAPE[1] - 8
        rows.append({
            "station": name, "e": int(e), "n": int(n),
            "day_surface": float(np.nanmean(day[r - 8 : r + 9, q - 8 : q + 9])) if inside else np.nan,
            "night_surface": float(a[int((n0 - n) // c), int((e - w) // c)]),
        })
    hi, lo = pd.DataFrame(highs), pd.DataFrame(lows)
    core = [r["station"] for r in rows if np.isfinite(r["day_surface"])]
    hot = hi[core].mean(axis=1)
    hot = hot.index[hot >= 27]
    hi, lo = hi.reindex(hot), lo.reindex(hot)
    d = pd.DataFrame(rows).set_index("station")
    for k, v in (("air_max_hot_days", hi), ("air_min_hot_nights", lo)):
        v = v.dropna()
        d[k] = v.mean()
        d[k + "_n"] = len(v)
    d["hot_days"] = len(hot)
    (ROOT / "not_published").mkdir(exist_ok=True)
    d.round(2).reset_index().to_csv(ROOT / "not_published/stations.csv", index=False)
    print(d.round(2).to_string())


def cover(raw, layer, fine=5):
    """Share of every 25 m cell covered by an OS OpenMap Local layer."""
    k = CELL // fine
    burn = np.zeros((SHAPE[0] * k, SHAPE[1] * k), np.uint8)
    for sq in ("TQ", "TL"):
        path = f"/vsizip/{raw}/heat/osm_local/opmplc_{sq.lower()}.zip/OS OpenMap Local (ESRI Shape File) {sq}/data/{sq}_{layer}.shp"
        try:
            g = pyogrio.read_dataframe(path, columns=[], bbox=(WEST, SOUTH, EAST, NORTH)).geometry
        except pyogrio.errors.DataSourceError:
            continue
        if len(g):
            rasterio.features.rasterize(((s, 1) for s in g), out=burn, transform=from_origin(WEST, NORTH, fine, fine))
    return burn.reshape(SHAPE[0], k, SHAPE[1], k).mean(axis=(1, 3), dtype=np.float32)


def ground(raw):
    """Height above sea level in metres, from the 50 m grid."""
    out = np.full(((NORTH - SOUTH) // 50, (EAST - WEST) // 50), np.nan, np.float32)
    with zipfile.ZipFile(raw / "os/terrain50.zip") as z:
        for name in z.namelist():
            tile = name.rsplit("/", 1)[-1][:4].lower()
            if tile[:2] not in {"tq", "tl"} or not name.endswith(".zip"):
                continue
            with zipfile.ZipFile(io.BytesIO(z.read(name))) as y:
                asc = next(n for n in y.namelist() if n.endswith(".asc"))
                text = y.read(asc).decode().splitlines()
            head = {a.split()[0].lower(): float(a.split()[1]) for a in text[:5]}
            x0, y0 = head["xllcorner"], head["yllcorner"]
            if x0 >= EAST or x0 + 10_000 <= WEST or y0 >= NORTH or y0 + 10_000 <= SOUTH:
                continue
            a = np.array([list(map(float, r.split())) for r in text[5:] if r.strip()], np.float32)
            r0, c0 = int((NORTH - y0 - 10_000) // 50), int((x0 - WEST) // 50)
            rs, cs = np.arange(200) + r0, np.arange(200) + c0
            r, c = (rs >= 0) & (rs < out.shape[0]), (cs >= 0) & (cs < out.shape[1])
            out[np.ix_(rs[r], cs[c])] = a[-200:][np.ix_(r, c)]
    return np.repeat(np.repeat(out, 2, 0), 2, 1)


def census(raw):
    def read(t):
        with zipfile.ZipFile(raw / f"ons/{t}.zip") as z:
            d = pd.read_csv(z.open(f"census2021-{t}-lsoa.csv")).set_index("geography code")
        return d.drop(columns=["date", "geography"]).rename(columns=lambda c: c.split(": ", 1)[1])

    age, health, homes, rooms = read("ts007a"), read("ts037"), read("ts044"), read("ts052")
    young = age["Aged 4 years and under"]
    old = age[[c for c in age if any(c.startswith(f"Aged {a}") for a in (65, 70, 75, 80, 85))]].sum(axis=1)
    over75 = age[[c for c in age if any(c.startswith(f"Aged {a}") for a in (75, 80, 85))]].sum(axis=1)
    flats = homes[[c for c in homes if c.startswith(("In a purpose-built", "Part of", "In a commercial"))]].sum(axis=1)
    crowded = rooms[[c for c in rooms if c.endswith(("-1", "-2 or less"))]].sum(axis=1)
    d = pd.DataFrame({
        "people": age["Total"], "over_65_pct": 100 * old / age["Total"], "over_75_pct": 100 * over75 / age["Total"], "under_5_pct": 100 * young / age["Total"],
        "poor_health_pct": 100 * (health["Bad health"] + health["Very bad health"]) / health["Total: All usual residents"],
        "flats_pct": 100 * flats / homes["Total: All households"], "overcrowded_pct": 100 * crowded / rooms["Total: All households"],
    })
    iod = pd.read_csv(raw / "ons/iod2025_file7.csv").set_index("LSOA code (2021)")
    d["low_income_pct"] = 100 * iod["Income Score (rate)"].reindex(d.index)
    d["borough"] = iod["Local Authority District name (2024)"].reindex(d.index)
    d["borough_code"] = iod["Local Authority District code (2024)"].reindex(d.index)
    d["name"] = iod["LSOA name (2021)"].reindex(d.index)
    return d[d.borough_code.fillna("").str.startswith("E09")]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw = ap.parse_args().raw.resolve()
    (ROOT / "data").mkdir(exist_ok=True)

    lst, days = heat(raw / "heat/landsat")
    c = np.load(raw / "heat/canopy.npz")["share255"].astype(np.float32)
    p = np.load(raw / "heat/plants.npz")
    unpack = lambda a: np.where(a == -9999, np.nan, a / 1000).astype(np.float32)  # noqa: E731
    warm, night_map = night(raw)
    weather(raw, lst["typical"], night_map)
    fine = {
        **lst, "night": warm, "canopy": np.where(c == 255, np.nan, c / 200), "plants": unpack(p["ndvi1000"]), "reflect": unpack(p["albedo1000"]),
        "buildings": cover(raw, "Building"), "water": np.maximum(cover(raw, "SurfaceWater_Area"), cover(raw, "TidalWater")), "height": ground(raw),
    }
    for k, v in fine.items():
        print(f"{k:10s} mean {np.nanmean(v):6.2f}  missing {np.isnan(v).mean():.1%}", flush=True)

    d = census(raw)
    g = pyogrio.read_dataframe(raw / "heat/lsoa.geojson").set_index("LSOA21CD")
    g = g.set_crs(27700, allow_override=True).loc[d.index]
    d = d.assign(id=np.arange(1, len(d) + 1))
    ids = rasterio.features.rasterize(zip(g.geometry, d.id), out_shape=SHAPE, transform=from_origin(WEST, NORTH, CELL, CELL), dtype=np.int32)

    # neighbourhood figures are for where the buildings are, so a big park or field does not hide a hot estate
    lived = (uniform_filter(fine["buildings"], 3) > 0.02) & (fine["water"] < 0.5)
    k = np.where(lived, ids, 0).ravel()
    n = np.bincount(k, minlength=len(d) + 1)[1:]
    d["lived_in_ha"] = n * CELL**2 / 1e4
    for name, v in fine.items():
        ok = np.isfinite(v.ravel())
        w = np.bincount(k[ok], minlength=len(d) + 1)[1:]
        d[name] = np.bincount(k[ok], v.ravel()[ok], minlength=len(d) + 1)[1:] / np.maximum(w, 1)
        d.loc[w == 0, name] = np.nan
    pt = g.geometry.representative_point()
    d["e"], d["n"] = pt.x.round().astype(int).to_numpy(), pt.y.round().astype(int).to_numpy()
    keep = ["name", "borough", "e", "n", "people", "lived_in_ha", "over_65_pct", "over_75_pct", "under_5_pct", "poor_health_pct", "low_income_pct", "flats_pct", "overcrowded_pct", *fine]
    d[keep].round(3).rename_axis("code").reset_index().to_csv(ROOT / "data/neighbourhoods.csv.gz", index=False)

    # outlines for the demo map, simplified together so that neighbours still meet
    thin = pyogrio.read_dataframe(raw / "heat/lsoa.geojson").set_index("LSOA21CD").geometry.set_crs(27700, allow_override=True).loc[d.index]
    thin[:] = shapely.coverage_simplify(thin.to_numpy(), 25)
    rings = []
    for shape in thin.to_crs(4326):
        parts = shapely.get_parts(shape)
        # whole numbers of 0.0001 degrees, each point as the step from the one before
        rings.append([np.diff(np.round(np.array(q.exterior.coords)[:, ::-1] * 1e4).astype(int), axis=0, prepend=0).ravel().tolist() for q in parts if not q.is_empty])
    (ROOT / "data/outlines.json").write_text(json.dumps(rings, separators=(",", ":")))

    # every London postcode, to the neighbourhood it is in
    parts = []
    with zipfile.ZipFile(raw / "os/codepo_gb.zip") as z:
        for name in z.namelist():
            area = name.rsplit("/", 1)[-1][:-4].lower()
            if name.endswith(".csv") and "/CSV/" in name and area in LONDON_POST_AREAS:
                parts.append(pd.read_csv(z.open(name), header=None, usecols=[0, 1, 2, 3], names=["postcode", "quality", "e", "n"]))
    pc = pd.concat(parts, ignore_index=True)
    pc = pc[(pc.quality < 60) & pc.e.between(WEST, EAST - 1) & pc.n.between(SOUTH + 1, NORTH)]
    pc["row"] = ids[(NORTH - pc.n).to_numpy() // CELL, (pc.e - WEST).to_numpy() // CELL]
    pc = pc[pc.row > 0].assign(postcode=pc.postcode.str.replace(" ", ""))
    pc[["postcode", "row"]].sort_values("postcode").to_csv(ROOT / "data/postcodes.csv.gz", index=False)
    print(f"{len(pc):,} postcodes")

    # 100 m grid
    def coarse(v):
        a = v.reshape(SHAPE[0] // BIG, BIG, SHAPE[1] // BIG, BIG)
        return np.nanmean(a, axis=(1, 3))

    boroughs = sorted(d.borough.unique())
    b = np.zeros(len(d) + 1, np.uint8)
    b[1:] = d.borough.map({x: i + 1 for i, x in enumerate(boroughs)})
    where = b[ids][BIG // 2 :: BIG, BIG // 2 :: BIG]
    pack = {"borough": where, "neighbourhood": ids[BIG // 2 :: BIG, BIG // 2 :: BIG].astype(np.int16)}
    with np.errstate(all="ignore"):
        for name, v in fine.items():
            scale = 1 if name == "height" else 1000 if name in {"plants", "reflect"} else 100
            a = coarse(v)
            pack[name] = np.where(np.isnan(a) | (where == 0), -9999, np.round(a * scale)).astype(np.int16)
    np.savez_compressed(ROOT / "data/grid.npz", **pack)
    (ROOT / "data/about.json").write_text(json.dumps({
        "west": WEST, "north": NORTH, "cell": CELL * BIG, "boroughs": boroughs, "scenes": days, "record_day": RECORD}, indent=1) + "\n")
    print(d[["typical", "record_day", "canopy", "buildings"]].describe().round(2).to_string())
    print(len(d), "neighbourhoods", (ROOT / "data/grid.npz").stat().st_size // 1000, "KB grid")


if __name__ == "__main__":
    main()
