"""What the ground is made of, cell by cell, and how that goes into the model of daytime surface heat.

Each 100 m cell is split into trees, other plants, buildings, water and the rest (roads, yards, bare ground). The model sees the
cell itself and the average of the 500 m around it.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter

AROUND = 5  # cells to a side: 500 m
NAMES = ("trees", "green", "buildings", "water", "height", "trees_around", "green_around", "buildings_around", "water_around")
DIRECTION = (-1, -1, 0, -1, 0, -1, -1, 0, -1)  # more trees, green cover or water may cool a place in the model but never warm it
BARE, FULL = 0.15, 0.80  # greenness (NDVI) of ground with no plants, and of ground fully covered


def around(v, inside, cells=AROUND):
    """Average over the square around each cell, counting only cells inside London."""
    n = uniform_filter(inside.astype(np.float64), cells)
    return uniform_filter(np.where(inside, np.nan_to_num(v), 0).astype(np.float64), cells) / np.maximum(n, 1e-9)


def cover(grid):
    """Trees come from the canopy map; other plants are what the satellite sees as green beyond the trees."""
    trees = grid["canopy"]
    green = np.clip((grid["plants"] - BARE) / (FULL - BARE), 0, 1)
    return {"trees": trees, "plants": np.clip(green - trees, 0, 1), "buildings": grid["buildings"], "water": grid["water"]}


def inputs(share, height, inside):
    """All nine inputs, one layer each, in the order of NAMES.

    Green cover is trees and other plants together, so a tree in place of grass leaves it as it was and can only cool.
    """
    own = [share["trees"], share["trees"] + share["plants"], share["buildings"], share["water"]]
    layers = np.stack([*own, height, *(around(v, inside) for v in own)], axis=-1)
    return np.round(layers.astype(np.float64), 4).astype(np.float32)  # or the last decimal of 1.0 can fall on the other side of a branch


def plant(share, extra, where=None):
    """The same ground with ``extra`` more tree cover, taken first from hard ground, then from grass and other plants.

    Roofs and water stay as they are, so a cell may get less than asked for.
    """
    free = np.clip(1 - share["trees"] - share["plants"] - share["buildings"] - share["water"], 0, 1)
    add = np.minimum(extra, free + share["plants"])
    if where is not None:
        add = np.where(where, add, 0)
    from_grass = np.maximum(add - free, 0)
    return {**share, "trees": share["trees"] + add, "plants": share["plants"] - from_grass}
