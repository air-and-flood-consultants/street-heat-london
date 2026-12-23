"""Read the London window of every clear summer Landsat 8 and 9 scene and save the surface temperature on a 25 m grid.

    python scripts/fetch_landsat.py --out <folder>/heat/landsat

No account is needed: Microsoft's Planetary Computer hands out anonymous read links to the USGS files. About 200 MB in all.
Cloud, cloud shadow, cirrus and snow are masked with the scene's own quality band.
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

API = "https://planetarycomputer.microsoft.com/api"
WEST, SOUTH, EAST, NORTH, CELL = 503_000, 155_000, 562_000, 201_000, 25
SHAPE = ((NORTH - SOUTH) // CELL, (EAST - WEST) // CELL)
BAD = 0b111110  # quality band bits 1 to 5: dilated cloud, cirrus, cloud, cloud shadow, snow


def scenes():
    out, body = {}, {
        "collections": ["landsat-c2-l2"], "bbox": [-0.51, 51.29, 0.33, 51.69], "datetime": "2018-06-01T00:00:00Z/2026-08-31T23:59:59Z",
        "query": {"eo:cloud_cover": {"lt": 40}, "platform": {"in": ["landsat-8", "landsat-9"]}}, "limit": 500,
    }
    for f in requests.post(f"{API}/stac/v1/search", json=body, timeout=60).json()["features"]:
        p = f["properties"]
        if p["datetime"][5:7] in {"06", "07", "08"} and p["landsat:wrs_row"] == "024" and "lwir11" in f["assets"]:
            out[f["id"]] = (p["datetime"], f["assets"]["lwir11"]["href"], f["assets"]["qa_pixel"]["href"])
    return out


def read(url, token, how):
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=4, GDAL_HTTP_RETRY_DELAY=2):
        with rasterio.open(f"{url}?{token}") as src, WarpedVRT(
            src, crs="EPSG:27700", transform=from_origin(WEST, NORTH, CELL, CELL), width=SHAPE[1], height=SHAPE[0], resampling=how, src_nodata=0 if how != Resampling.nearest else None, nodata=0
        ) as v:
            return v.read(1)


def one(job):
    out, name, (when, st, qa), token = job
    path = out / f"{when[:10]}_{name[:4]}_{name[10:16]}.npz"
    if path.exists():
        return path.name, "have it"
    q = read(qa, token, Resampling.nearest)
    ok = ((q & BAD) == 0) & (q != 0) & ((q & 1) == 0)
    if ok.mean() < 0.6:
        return path.name, f"only {ok.mean():.0%} clear, skipped"
    raw = read(st, token, Resampling.bilinear)
    c = np.where(ok & (raw > 0), raw * 0.00341802 + 149.0 - 273.15, np.nan)
    np.savez_compressed(path, celsius10=np.where(np.isnan(c), -9999, np.round(c * 10)).astype(np.int16), when=when)
    return path.name, f"{np.isfinite(c).mean():.0%} clear, median {np.nanmedian(c):.1f} C"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    out = ap.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    token = requests.get(f"{API}/sas/v1/token/landsat-c2-l2", timeout=30).json()["token"]
    t0, found = time.time(), scenes()
    print(len(found), "scenes to look at")
    with ThreadPoolExecutor(6) as pool:
        for name, note in pool.map(one, [(out, k, v, token) for k, v in sorted(found.items(), key=lambda kv: kv[1][0])]):
            print(name, note, flush=True)
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
