"""Put every GPS trace on the street map.

A trace is noisy and has gaps of up to 45 seconds. For each trip the streets close to its points are made
cheap and all others expensive, and the cheapest connection from first to last point becomes the matched
path. Trips that wander, and matches that do not fit the measured distance, are set aside.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from bikelab import streets as S
from bikelab.geo import to_xy
from bikelab.cities import CITIES

ROOT = Path(__file__).resolve().parents[1]


def densify(xy, step=25.0):
    d = np.sqrt((np.diff(xy, axis=0) ** 2).sum(1))
    out = [xy[:1]]
    for a, b, k in zip(xy[:-1], xy[1:], np.maximum(1, np.ceil(d / step)).astype(int)):
        out.append(a + (b - a) * (np.arange(1, k + 1) / k)[:, None])
    return np.concatenate(out)


def match(st, gps, trips, reach=60.0, far=9.0):
    mid = (st.xy[st.u] + st.xy[st.v]) / 2
    # long street segments get extra anchor points so that nearness is judged along their whole length
    k = np.maximum(1, np.ceil(st.length / 20).astype(int))
    e = np.repeat(np.arange(len(k)), k)
    f = np.concatenate([(np.arange(m) + 0.5) / m for m in k])[:, None]
    anchor = st.xy[st.u][e] * (1 - f) + st.xy[st.v][e] * f
    tree = cKDTree(anchor)
    nodes = cKDTree(st.xy)
    rows, why = [], {"too few points": 0, "wandering": 0, "round trip": 0, "poor fit": 0}
    o, d = trips["o"].to_numpy(), trips["d"].to_numpy()
    for tid, g in gps.groupby("trip", sort=True):
        if o[tid] == d[tid]:
            why["round trip"] += 1
            continue
        xy = np.column_stack([g["x"], g["y"]])
        keep = np.r_[True, np.sqrt((np.diff(xy, axis=0) ** 2).sum(1)) > 3]
        xy = xy[keep]
        if len(xy) < 6:
            why["too few points"] += 1
            continue
        leg = np.sqrt((np.diff(xy, axis=0) ** 2).sum(1))
        gps_len, crow = leg.sum(), np.hypot(*(xy[-1] - xy[0]))
        if crow < 300 or gps_len > 2.6 * crow:
            why["wandering"] += 1
            continue
        p = densify(xy)
        pt = cKDTree(p)
        near = np.unique(e[np.concatenate(tree.query_ball_point(p[::2], reach * 1.6)).astype(int)])
        lo, hi = xy.min(0) - 250, xy.max(0) + 250
        box = np.flatnonzero(((mid > lo) & (mid < hi)).all(1))
        sub = np.union1d(near, box)
        q = pt.query(np.concatenate([mid[sub], st.xy[st.u[sub]], st.xy[st.v[sub]]]), distance_upper_bound=reach)[
            0
        ].reshape(3, -1)
        q = np.minimum(q, reach)
        gap = q.mean(0)
        w = st.length[sub] * (0.15 + far * (gap / reach) ** 1.5)
        ids = np.unique(np.concatenate([st.u[sub], st.v[sub]]))
        a, b = np.searchsorted(ids, st.u[sub]), np.searchsorted(ids, st.v[sub])
        A = csr_matrix((np.r_[w, w], (np.r_[a, b], np.r_[b, a])), (len(ids), len(ids)))
        s = np.searchsorted(ids, _closest(nodes, xy[0], ids))
        t = np.searchsorted(ids, _closest(nodes, xy[-1], ids))
        D, P = dijkstra(A, directed=True, indices=s, return_predecessors=True)
        if not np.isfinite(D[t]):
            why["poor fit"] += 1
            continue
        path = ids[S.path_nodes(P, t)]
        L = np.sqrt((np.diff(st.xy[path], axis=0) ** 2).sum(1)).sum()
        off = pt.query(st.xy[path])[0]
        back = cKDTree(densify(st.xy[path], 15)).query(p)[0]
        if len(path) < 4 or np.quantile(off, 0.9) > 40 or np.quantile(back, 0.9) > 45 or not 0.75 < L / gps_len < 1.3:
            why["poor fit"] += 1
            continue
        rows.append((tid, path.astype(np.int32), float(L), float(gps_len)))
    return rows, why


def _closest(tree, xy, ids):
    for k in (1, 8, 64):
        d, i = tree.query(xy, k=k)
        for j in np.atleast_1d(i):
            z = np.searchsorted(ids, j)
            if z < len(ids) and ids[z] == j:
                return j
    return ids[0]


if __name__ == "__main__":
    data, ctx = Path(sys.argv[1]), sys.argv[2]
    st = S.load_streets(ctx, "tartu", walkable=True)
    gps = pd.read_parquet(data / "gps.parquet")
    trips = pd.read_parquet(data / "trips.parquet")
    gps["x"], gps["y"] = to_xy(gps["lat"].to_numpy(), gps["lon"].to_numpy(), *CITIES["tartu"].center)
    gps = gps[(gps["x"].abs() < 6000) & (gps["y"].abs() < 6000)]
    rows, why = match(st, gps, trips)
    np.savez_compressed(
        data / "paths.npz",
        trip=np.array([r[0] for r in rows]),
        start=np.cumsum([0] + [len(r[1]) for r in rows]),
        nodes=np.concatenate([r[1] for r in rows]),
        length=np.array([r[2] for r in rows]),
        gps_length=np.array([r[3] for r in rows]),
    )
    print("matched", len(rows), "of", gps["trip"].nunique(), why)
