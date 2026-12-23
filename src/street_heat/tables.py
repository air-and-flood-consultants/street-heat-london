"""Load the published tables."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

SCALE = {"height": 1, "plants": 1000, "reflect": 1000}


@lru_cache(maxsize=1)
def folder() -> Path:
    here = Path(__file__).resolve()
    for d in (here.parent / "data", here.parents[2] / "data"):
        if (d / "grid.npz").exists():
            return d
    raise FileNotFoundError("the data folder is missing; run scripts/build_data.py")


@lru_cache(maxsize=1)
def about() -> dict:
    return json.loads((folder() / "about.json").read_text())


@lru_cache(maxsize=1)
def grid() -> dict:
    """100 m layers, row 0 in the north. Heat in degrees above or below the whole map's average on the same days; cover as shares."""
    z = np.load(folder() / "grid.npz")
    out = {"borough": z["borough"]}
    for k in z.files:
        if k not in {"borough", "neighbourhood"}:
            out[k] = np.where(z[k] == -9999, np.nan, z[k] / SCALE.get(k, 100)).astype(np.float32)
    return out


@lru_cache(maxsize=1)
def neighbourhood_ids() -> np.ndarray:
    """Which row of the neighbourhood table each 100 m cell belongs to, counted from 1; 0 is outside London."""
    return np.load(folder() / "grid.npz")["neighbourhood"].astype(int)


@lru_cache(maxsize=1)
def planting() -> dict:
    """Change in daytime surface heat from more tree cover, in degrees."""
    z = np.load(folder() / "planting.npz")
    return {k: np.where(z[k] == -9999, np.nan, z[k] / 100).astype(np.float32) for k in z.files}


@lru_cache(maxsize=1)
def neighbourhoods() -> pd.DataFrame:
    return pd.read_csv(folder() / "priorities.csv.gz")


@lru_cache(maxsize=1)
def postcodes() -> pd.Series:
    d = pd.read_csv(folder() / "postcodes.csv.gz")
    return pd.Series(d.row.to_numpy(), index=d.postcode)


def cell(e, n):
    """Row and column of the 100 m cell that holds each point."""
    a = about()
    return ((a["north"] - np.asarray(n)) // a["cell"]).astype(int), ((np.asarray(e) - a["west"]) // a["cell"]).astype(int)
