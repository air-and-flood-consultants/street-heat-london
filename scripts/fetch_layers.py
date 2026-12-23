"""Fetch the other layers: tree canopy, plant cover, neighbourhood boundaries and weather stations.

    python scripts/fetch_layers.py canopy   --out <folder>/heat
    python scripts/fetch_layers.py plants   --out <folder>/heat
    python scripts/fetch_layers.py nights   --out <folder>/heat
    python scripts/fetch_layers.py places   --out <folder>/heat
    python scripts/fetch_layers.py stations --out <folder>/heat

No account is needed. The canopy step reads about 1 GB over the network and keeps 2 MB.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_landsat import API, BAD, CELL, EAST, NORTH, SHAPE, SOUTH, WEST, read  # noqa: E402

WEB = requests.Session()
WEB.mount("https://", HTTPAdapter(max_retries=Retry(6, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=None), pool_maxsize=8))
CHM = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float"
TILES = ("031313113", "031313131", "120202002", "120202020")
TREE = 3  # metres: anything this tall that the canopy map marks as plant cover counts as tree
GREEN_SCENES = ("2020-08-05", "2024-07-31", "2026-07-29")
STATIONS = {
    "037720": ("Heathrow", 51.479, -0.449), "036720": ("Northolt", 51.553, -0.418), "037683": ("London City Airport", 51.505, 0.055),
    "037700": ("St James's Park", 51.504, -0.129), "037663": ("Biggin Hill", 51.331, 0.033), "037810": ("Kenley", 51.300, -0.083),
    "037690": ("Charlwood", 51.144, -0.230), "037760": ("Gatwick", 51.148, -0.190), "036733": ("Luton Airport", 51.875, -0.368),
    "036580": ("Benson", 51.620, -1.100),
}


def canopy_tile(tile):
    """Count canopy pixels and all pixels in every 25 m cell."""
    to_bng = Transformer.from_crs(3857, 27700, always_xy=True)
    to_web = Transformer.from_crs(27700, 3857, always_xy=True)
    n = SHAPE[0] * SHAPE[1]
    tall, every = np.zeros(n), np.zeros(n)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2, GDAL_CACHEMAX=128):
        with rasterio.open(f"{CHM}/chm/{tile}.tif") as src:
            xs, ys = to_web.transform([WEST, WEST, EAST, EAST], [SOUTH, NORTH, SOUTH, NORTH])
            r0, c0 = src.index(min(xs), max(ys))
            r1, c1 = src.index(max(xs), min(ys))
            r0, r1, c0, c1 = max(r0, 0), min(r1, src.height), max(c0, 0), min(c1, src.width)
            for r in range(r0, r1, 256):
                h = min(256, r1 - r)
                a = src.read(1, window=Window(c0, r, c1 - c0, h))
                # exact at every 64th pixel, straight lines between: good to a few centimetres
                gr, gc = np.arange(0, h + 64, 64), np.arange(0, c1 - c0 + 64, 64)
                gx, gy = src.transform * (np.add.outer(gr * 0, gc) + c0 + 0.5, np.add.outer(gr, gc * 0) + r + 0.5)
                e, no = to_bng.transform(gx, gy)
                fr, fc = np.arange(h) / 64, np.arange(c1 - c0) / 64
                i, j = fr.astype(int), fc.astype(int)
                wr, wc = (fr - i)[:, None].astype(np.float32), (fc - j)[None].astype(np.float32)

                def fine(g):
                    g = g.astype(np.float64)
                    left = g[i][:, j] * (1 - wr) + g[i + 1][:, j] * wr
                    return left * (1 - wc) + (g[i][:, j + 1] * (1 - wr) + g[i + 1][:, j + 1] * wr) * wc

                col, row = np.floor((fine(e) - WEST) / CELL).astype(np.int32), np.floor((NORTH - fine(no)) / CELL).astype(np.int32)
                ok = (col >= 0) & (col < SHAPE[1]) & (row >= 0) & (row < SHAPE[0]) & (a != 255)
                k = row[ok] * SHAPE[1] + col[ok]
                every += np.bincount(k, minlength=n)
                tall += np.bincount(k, a[ok] >= TREE, minlength=n)
    dates = []
    try:
        meta = WEB.get(f"{CHM}/metadata/{tile}.geojson", timeout=60).json()
        dates = sorted({f["properties"].get("acq_date", "")[:10] for f in meta["features"]})
    except (requests.RequestException, ValueError, KeyError):
        pass
    print(tile, f"{every.sum() / 1e9:.2f} billion pixels", dates[:1], dates[-1:], len(dates), flush=True)
    return tall, every


def canopy(out):
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(canopy_tile, TILES))
    tall, every = sum(g[0] for g in got), sum(g[1] for g in got)
    share = np.where(every > 0, tall / np.maximum(every, 1), np.nan).reshape(SHAPE)
    np.savez_compressed(out / "canopy.npz", share255=np.where(np.isnan(share), 255, np.round(share * 200)).astype(np.uint8))
    print(f"canopy over the whole window: {np.nanmean(share):.1%}")


def plants(out):
    """Median NDVI of three fully clear summer scenes, and the share of sunlight each cell reflects."""
    token = WEB.get(f"{API}/sas/v1/token/landsat-c2-l2", timeout=30).json()["token"]
    ndvi, bright = [], []
    for day in GREEN_SCENES:
        body = {"collections": ["landsat-c2-l2"], "bbox": [-0.2, 51.45, 0.0, 51.55], "datetime": f"{day}T00:00:00Z/{day}T23:59:59Z", "limit": 10}
        f = next(f for f in WEB.post(f"{API}/stac/v1/search", json=body, timeout=60).json()["features"] if f["properties"]["landsat:wrs_row"] == "024")
        bands = ("blue", "red", "nir08", "swir16", "swir22", "qa_pixel")
        with ThreadPoolExecutor(6) as pool:
            b = dict(zip(bands, pool.map(lambda k: read(f["assets"][k]["href"], token, Resampling.nearest if k == "qa_pixel" else Resampling.bilinear), bands)))
        ok = ((b["qa_pixel"] & BAD) == 0) & (b["qa_pixel"] != 0)
        r = {k: np.where(ok & (v > 0), v * 2.75e-05 - 0.2, np.nan) for k, v in b.items() if k != "qa_pixel"}
        ndvi.append((r["nir08"] - r["red"]) / np.maximum(r["nir08"] + r["red"], 0.02))
        # Liang (2001) shortwave albedo for Landsat, as adjusted for these bands
        bright.append(0.356 * r["blue"] + 0.130 * r["red"] + 0.373 * r["nir08"] + 0.085 * r["swir16"] + 0.072 * r["swir22"] - 0.0018)
        print(day, f"{ok.mean():.0%} clear", flush=True)
    a, z = np.nanmedian(ndvi, axis=0), np.nanmedian(bright, axis=0)
    pack = lambda v: np.where(np.isnan(v), -9999, np.round(np.clip(v, -1, 1) * 1000)).astype(np.int16)  # noqa: E731
    np.savez_compressed(out / "plants.npz", ndvi1000=pack(a), albedo1000=pack(z))


def nights(out):
    """Mean summer night surface temperature, 2018 to 2025, from NASA's Aqua satellite: about 01:30, 1 km, 8-day averages of clear nights."""
    west, south, east, north = WEST - 45_000, SOUTH - 25_000, EAST + 5_000, NORTH + 25_000  # wide enough for ten weather stations
    shape = ((north - south) // 500, (east - west) // 500)
    urls = []
    for y in range(2018, 2026):
        body = {"collections": ["modis-11A2-061"], "bbox": [-0.5, 51.3, 0.3, 51.7], "datetime": f"{y}-06-01T00:00:00Z/{y}-08-31T23:59:59Z", "limit": 200}
        for f in WEB.post(f"{API}/stac/v1/search", json=body, timeout=60).json()["features"]:
            if f["id"].startswith("MYD"):
                urls.append((f["id"].split(".")[1], f["assets"]["LST_Night_1km"]["href"]))

    token = WEB.get(f"{API}/sas/v1/sign", params={"href": urls[0][1]}, timeout=30).json()["href"].split("?", 1)[1]

    def one(u):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2):
            with rasterio.open(f"{u[1]}?{token}") as src, WarpedVRT(
                src, crs="EPSG:27700", transform=from_origin(west, north, 500, 500), width=shape[1], height=shape[0], resampling=Resampling.nearest, src_nodata=0, nodata=0
            ) as v:
                return u[0], v.read(1).astype(np.float32) * 0.02 - 273.15

    dates = {}
    with ThreadPoolExecutor(8) as pool:
        for d, a in pool.map(one, urls):
            a[a < -50] = np.nan
            dates[d] = np.fmax(dates[d], a) if d in dates else a
    stack = np.stack(list(dates.values()))
    stack = stack[np.isfinite(stack).mean(axis=(1, 2)) > 0.6]
    diff = stack - np.nanmean(stack, axis=(1, 2), keepdims=True)
    np.savez_compressed(out / "nights.npz", warmer=np.nanmean(diff, axis=0).astype(np.float32), west=west, north=north, cell=500, periods=len(stack))
    print(len(urls), "files", len(stack), "clear 8-day periods; range", np.nanpercentile(np.nanmean(diff, axis=0), [1, 50, 99]).round(1))


def places(out):
    """Neighbourhood (LSOA 2021) outlines for the window, simplified to 5 m."""
    url = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/LSOA_2021_EW_BFE_V10_RUC/FeatureServer/3/query"
    q = {"where": "1=1", "geometry": f"{WEST},{SOUTH},{EAST},{NORTH}", "geometryType": "esriGeometryEnvelope", "inSR": 27700, "outSR": 27700,
         "outFields": "LSOA21CD,LSOA21NM", "f": "geojson", "maxAllowableOffset": 5, "orderByFields": "LSOA21CD", "resultRecordCount": 250}
    feats, start = [], 0
    while True:
        r = WEB.post(url, data={**q, "resultOffset": start}, timeout=120).json()
        feats += r["features"]
        if len(r["features"]) < 250:
            break
        start += 250
    (out / "lsoa.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print(len(feats), "neighbourhoods")


def stations(out):
    (out / "stations").mkdir(exist_ok=True)

    def get(k):
        i, y = k
        r = WEB.get(f"https://noaa-isd-pds.s3.amazonaws.com/isd-lite/data/{y}/{i}-99999-{y}.gz", timeout=60)
        if r.ok:
            (out / f"stations/{i}-99999-{y}.gz").write_bytes(r.content)
        return i, y, r.status_code

    with ThreadPoolExecutor(8) as pool:
        for i, y, code in pool.map(get, [(i, y) for i in STATIONS for y in range(2018, 2026)]):
            if code != 200:
                print(STATIONS[i][0], y, code)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("what", choices=["canopy", "plants", "nights", "places", "stations"])
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    {"canopy": canopy, "plants": plants, "nights": nights, "places": places, "stations": stations}[a.what](a.out)
