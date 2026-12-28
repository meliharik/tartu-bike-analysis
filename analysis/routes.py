"""Which streets will a rider take, and can we tell where they are going while they ride?

Three questions, all answered on 26 July 2019, a day no model has seen. The other GPS days are for learning.

1. Given start and end, which path? From the plain shortest path up to a turn by turn model.
2. At the next junction, which way?
3. Without knowing the end, where is this bike heading, and how early can we tell?
"""

import json
import pickle
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from bikelab import streets as S
from bikelab.destination import Habits, slot_of
from bikelab.util import clean_json

TEST_DAY = "2019-07-26"
FEATURES = ["bike", "busy", "main", "rough", "climb"]


class World:
    def __init__(self, data, ctx):
        self.st = S.load_streets(ctx, "tartu", walkable=True)
        st = self.st
        self.trips = pd.read_parquet(data / "trips.parquet")
        self.stations = pd.read_csv(data / "stations.csv")
        z = np.load(data / "paths.npz")
        self.tid, self.start, self.nodes, self.length = z["trip"], z["start"], z["nodes"], z["length"]
        self.edge = S._edge_lookup(st)
        a, b = self.nodes[:-1], self.nodes[1:]
        inner = np.ones(len(a), bool)
        inner[self.start[1:-1] - 1] = False
        self.eid = np.full(len(a), -1)
        self.sgn = np.zeros(len(a))
        e, s = self.edge(a[inner], b[inner])
        self.eid[inner], self.sgn[inner] = e, s
        day = pd.to_datetime(self.trips["t"].to_numpy()[self.tid], unit="s").strftime("%Y-%m-%d").to_numpy()
        self.test = np.flatnonzero(day == TEST_DAY)
        self.train = np.flatnonzero(day != TEST_DAY)
        self.n = len(st.lat)
        steep = np.abs(st.climb) / st.length
        self.X = {
            "bike": st.bike,
            "busy": (st.stress == 2).astype(float),
            "main": (st.stress >= 3).astype(float),
            "rough": np.isin(st.kind, ["path", "track", "footway"]) * (1 - st.bike),
            "climb": steep,
        }

    def path(self, i):
        return self.nodes[self.start[i] : self.start[i + 1]]

    def edges(self, i):
        return self.eid[self.start[i] : self.start[i + 1] - 1]

    def cost(self, w, popular=None):
        """Perceived length of every street, in both directions."""
        f = np.exp(sum(w.get(k, 0) * self.X[k] for k in FEATURES if k != "climb"))
        base = self.st.length * f
        if popular is not None:
            base = base * popular
        c = w.get("climb", 0)
        return base + c * np.maximum(0, self.st.climb), base + c * np.maximum(0, -self.st.climb)

    def solve(self, which, fwd, back):
        """Cheapest path for every listed trip, from its own first to its own last point."""
        A = S._pairs_graph(self.st, fwd, back, self.n)
        s = np.array([self.nodes[self.start[i]] for i in which])
        t = np.array([self.nodes[self.start[i + 1] - 1] for i in which])
        out = [None] * len(which)
        u, inv = np.unique(s, return_inverse=True)
        for k0 in range(0, len(u), 48):
            _, P = dijkstra(A, directed=True, indices=u[k0 : k0 + 48], return_predecessors=True)
            for j in np.flatnonzero((inv >= k0) & (inv < k0 + 48)):
                out[j] = np.array(S.path_nodes(P[inv[j] - k0], t[j]))
        return out


def keep(folder, name, make):
    """Slow steps are stored, so an interrupted run picks up where it stopped."""
    f = folder / f"cache_{name}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    x = make()
    f.write_bytes(pickle.dumps(x))
    return x


def dens(xy, step=15.0):
    d = np.sqrt((np.diff(xy, axis=0) ** 2).sum(1))
    k = np.maximum(1, np.ceil(d / step)).astype(int)
    e = np.repeat(np.arange(len(k)), k)
    f = np.concatenate([(np.arange(m) + 0.5) / m for m in k])[:, None]
    return xy[:-1][e] * (1 - f) + xy[1:][e] * f


def overlap(W, i, path, tol=25.0):
    """Share of the ridden path that lies within 25 metres of the predicted one."""
    a, b = dens(W.st.xy[W.path(i)]), W.st.xy[path]
    if len(b) < 2:
        return 0.0
    return float((cKDTree(dens(b)).query(a, distance_upper_bound=tol)[0] <= tol).mean())


def judge(W, which, paths):
    o = np.array([overlap(W, i, p) for i, p in zip(which, paths)])
    return {
        "overlap": float(o.mean() * 100),
        "nearly_all": float((o >= 0.9).mean() * 100),
        "mostly_wrong": float((o < 0.5).mean() * 100),
    }, o


def learn_preferences(W, rng, sample=700, rounds=90):
    """Search for street preferences that make the cheapest paths look like the ridden ones."""
    pick = rng.choice(W.train, sample, replace=False)

    def fit(v):
        w = dict(zip(FEATURES, v))
        return judge(W, pick, W.solve(pick, *W.cost(w)))[0]["overlap"]

    best = np.array([-0.15, 0.15, 0.3, 0.2, 4.0])
    scale = np.array([0.15, 0.15, 0.25, 0.25, 4.0])
    top = fit(best)
    first = fit(np.zeros(5))
    for r in range(rounds):
        k = 0.97**r
        v = best + rng.normal(size=5) * scale * max(0.2, k) * (rng.random(5) < 0.6)
        v[4] = max(0, v[4])
        s = fit(v)
        if s > top:
            best, top = v, s
    return dict(zip(FEATURES, best.tolist())), first, top


def crowd(W):
    """How often each street was used in training, as a price: popular streets are cheap."""
    c = np.zeros(len(W.st.length))
    for i in W.train:
        np.add.at(c, W.edges(i), 1)
    return c


def turns(W, dist_to, which, counts, follow):
    """Every junction on every path: one row per possible way out."""
    st = W.st
    A = S._pairs_graph(st, st.length, st.length, W.n)
    ptr, nb = A.indptr, A.indices
    deg = np.diff(ptr)
    rows, group, label, meta = [], [], [], []
    head = np.arctan2
    for i in which:
        p = W.path(i)
        t = W.dest_index[p[-1]]
        D = dist_to[t]
        J = np.flatnonzero(deg[p[1:-1]] >= 3) + 1
        for j in J:
            a, b = p[j - 1], p[j]
            q = nb[ptr[b] : ptr[b + 1]]
            q = q[q != a]
            if len(q) < 2 or p[j + 1] not in q:
                continue
            e, s = W.edge(np.full(len(q), b), q)
            v0 = st.xy[b] - st.xy[a]
            v1 = st.xy[q] - st.xy[b]
            turn = np.abs((head(v1[:, 1], v1[:, 0]) - head(v0[1], v0[0]) + np.pi) % (2 * np.pi) - np.pi)
            go = st.length[e] + D[q]
            extra = go - go.min()
            goal = st.xy[p[-1]] - st.xy[b]
            aim = np.abs((head(v1[:, 1], v1[:, 0]) - head(goal[1], goal[0]) + np.pi) % (2 * np.pi) - np.pi)
            pop = np.log1p(counts[e])
            prev = follow.get((a, b), {})
            tot = sum(prev.values())
            fol = np.array([prev.get(int(x), 0) / tot if tot else 0.0 for x in q])
            rows.append(
                np.column_stack(
                    [
                        extra,
                        extra / max(50, go.min()),
                        turn,
                        aim,
                        pop,
                        pop - pop.max(),
                        fol,
                        np.full(len(q), np.log1p(tot)),
                        st.bike[e],
                        st.stress[e],
                        W.X["rough"][e],
                        np.maximum(0, s * st.climb[e]) / st.length[e],
                        np.full(len(q), go.min()),
                        np.full(len(q), len(q)),
                    ]
                )
            )
            group.append(len(q))
            label.append((q == p[j + 1]).astype(int))
            meta.append(i)
    return np.concatenate(rows), np.array(group), np.concatenate(label), np.array(meta)


TURN_NAMES = [
    "extra metres",
    "extra share",
    "turn angle",
    "angle to goal",
    "popularity",
    "popularity gap",
    "others did next",
    "others seen",
    "bike lane",
    "traffic stress",
    "rough",
    "uphill",
    "metres left",
    "ways out",
]


def pick_best(score, group):
    g = np.repeat(np.arange(len(group)), group)
    o = np.lexsort((-score, g))
    first = np.r_[0, np.cumsum(group)[:-1]]
    return o[first]


def roll_out(W, model, dist_to, which, counts, follow, limit=600):
    """Let the turn model ride the whole way on its own, starting from the first street only."""
    st = W.st
    A = S._pairs_graph(st, st.length, st.length, W.n)
    ptr, nb = A.indptr, A.indices
    state = []
    for i in which:
        p = W.path(i)
        state.append({"i": i, "path": [int(p[0])], "goal": int(p[-1]), "seen": {int(p[0])}, "on": True})
    for _ in range(limit):
        act = [s for s in state if s["on"]]
        if not act:
            break
        feats, sizes, cands = [], [], []
        for s in act:
            b = s["path"][-1]
            a = s["path"][-2] if len(s["path"]) > 1 else None
            q = nb[ptr[b] : ptr[b + 1]]
            q = np.array([x for x in q if x != a and x not in s["seen"]])
            if len(q) == 0:
                s["on"] = False
                sizes.append(0)
                cands.append(q)
                continue
            D = dist_to[W.dest_index[s["goal"]]]
            e, sg = W.edge(np.full(len(q), b), q)
            v0 = st.xy[b] - st.xy[a] if a is not None else st.xy[s["goal"]] - st.xy[b]
            v1 = st.xy[q] - st.xy[b]
            an = lambda v: np.arctan2(v[..., 1], v[..., 0])
            wrap = lambda x: np.abs((x + np.pi) % (2 * np.pi) - np.pi)
            go = st.length[e] + D[q]
            extra = go - go.min()
            pop = np.log1p(counts[e])
            prev = follow.get((a, b), {})
            tot = sum(prev.values())
            fol = np.array([prev.get(int(x), 0) / tot if tot else 0.0 for x in q])
            feats.append(
                np.column_stack(
                    [
                        extra,
                        extra / max(50, go.min()),
                        wrap(an(v1) - an(v0)),
                        wrap(an(v1) - an(st.xy[s["goal"]] - st.xy[b])),
                        pop,
                        pop - pop.max(),
                        fol,
                        np.full(len(q), np.log1p(tot)),
                        st.bike[e],
                        st.stress[e],
                        W.X["rough"][e],
                        np.maximum(0, sg * st.climb[e]) / st.length[e],
                        np.full(len(q), go.min()),
                        np.full(len(q), len(q)),
                    ]
                )
            )
            sizes.append(len(q))
            cands.append(q)
        if not feats:
            continue
        score = model.predict(np.concatenate(feats))
        k = 0
        for s, m, q in zip(act, sizes, cands):
            if m == 0:
                continue
            x = int(q[int(np.argmax(score[k : k + m]))])
            k += m
            s["path"].append(x)
            s["seen"].add(x)
            if x == s["goal"]:
                s["on"] = False
    out = []
    for s in state:
        if s["path"][-1] != s["goal"]:  # finish the last stretch the plain way
            p = W.finish(s["path"][-1], s["goal"])
            s["path"] += p[1:]
        out.append(np.array(s["path"]))
    return out


def bucket_overlap(W, a, b, tol=25.0):
    """Overlap for paths given as node lists: how much of a is close to b."""
    A, B = dens(W.st.xy[a]), dens(W.st.xy[b])
    return float((cKDTree(B).query(A, distance_upper_bound=tol)[0] <= tol).mean())


class Memory:
    """What a set of past rides knows: street counts, turns, and the rides on every pair of stations."""

    def __init__(self, W, rides):
        self.W, self.count = W, np.zeros(len(W.st.length))
        self.follow, self.pair = {}, {}
        o, d = W.trips["o"].to_numpy(), W.trips["d"].to_numpy()
        for i in rides:
            np.add.at(self.count, W.edges(i), 1)
            p = W.path(i).tolist()
            for a, b, n in zip(p[:-2], p[1:-1], p[2:]):
                f = self.follow.setdefault((a, b), {})
                f[n] = f.get(n, 0) + 1
            t = W.tid[i]
            self.pair.setdefault((int(o[t]), int(d[t])), []).append(i)

    def typical(self, o, d, skip=-1, cap=12):
        """Rides on this pair, the most typical first, near copies removed."""
        r = [i for i in self.pair.get((o, d), []) if i != skip][-cap:]
        if len(r) < 2:
            return r, np.ones(len(r))
        P = [self.W.path(i) for i in r]
        S = np.array([[1.0 if a is b else bucket_overlap(self.W, a, b) for b in P] for a in P])
        S = (S + S.T) / 2
        score = (S.sum(1) - 1) / (len(r) - 1)
        out, order = [], np.argsort(-score)
        for k in order:
            if all(S[k, j] < 0.85 for j in out):
                out.append(k)
            if len(out) == 3:
                break
        return [r[k] for k in out], score[out]

    def turn_score(self, p):
        """Average log chance that others made the same turns, with a mild prior for turns nobody made."""
        v = []
        for a, b, n in zip(p[:-2], p[1:-1], p[2:]):
            f = self.follow.get((a, b))
            if f:
                t = sum(f.values())
                v.append(np.log((f.get(n, 0) + 0.3) / (t + 0.9)))
            else:
                v.append(np.log(1 / 3))
        return float(np.mean(v)) if v else 0.0


SETTINGS = [(0.6, 10.0), (1.5, 10.0), (1.5, 30.0), (4.0, 20.0)]
WAYS = [
    "shortest",
    "taste",
    "crowd, light",
    "crowd, medium",
    "crowd, wide",
    "crowd, strong",
    "typical ride",
    "second typical ride",
    "third typical ride",
    "typical ride back",
]


def options(W, rides, mem, sp, pref):
    """Up to ten candidate paths for every ride, none of which has seen the ride itself."""
    c = mem.count
    crowded = lambda lam, ref: (1 + ref / (ref + c) * lam * 2) / (1 + 2 * lam)
    solved = [[sp[i] for i in rides], W.solve(rides, *W.cost(pref))] + [
        W.solve(rides, *W.cost(pref, crowded(*s))) for s in SETTINGS
    ]
    o, d = W.trips["o"].to_numpy(), W.trips["d"].to_numpy()
    kind, member = (
        (W.trips["kind"] == "electric").to_numpy(),
        W.trips["member"].to_numpy() if "member" in W.trips else np.zeros(len(W.trips)),
    )
    member = pd.Series(member).astype("category").cat.codes.to_numpy()
    hour = (W.trips["t"].to_numpy() % 86400) // 3600
    X, Y, G, WAY, PATH = [], [], [], [], []
    st = W.st
    for k, i in enumerate(rides):
        t = W.tid[i]
        cand = [(w, s[k]) for w, s in enumerate(solved)]
        typ, score = mem.typical(int(o[t]), int(d[t]))
        cand += [(6 + j, W.path(r)) for j, r in enumerate(typ)]
        back, _ = mem.typical(int(d[t]), int(o[t]), cap=6)
        cand += [(9, W.path(r)[::-1]) for r in back[:1]]
        cand = [(w, p) for w, p in cand if len(p) > 2]
        real = W.path(i)
        D = [dens(st.xy[p]) for _, p in cand]
        T = [cKDTree(q) for q in D]
        near = lambda a, tb: float((tb.query(a, distance_upper_bound=25.0)[0] <= 25.0).mean())
        S = np.array([[near(a, tb) for tb in T] for a in D])
        me = dens(st.xy[real])
        n_pair, n_back = len(mem.pair.get((int(o[t]), int(d[t])), [])), len(mem.pair.get((int(d[t]), int(o[t])), []))
        base = st.length[W.edge(sp[i][:-1], sp[i][1:])[0]].sum()
        rows = []
        for j, (w, p) in enumerate(cand):
            e, sg = W.edge(np.asarray(p[:-1]), np.asarray(p[1:]))
            L = st.length[e]
            pop = np.log1p(c[e])
            to_typ = S[j][[q for q, (v, _) in enumerate(cand) if 6 <= v <= 8]]
            rows.append(
                [
                    w,
                    L.sum(),
                    L.sum() / base,
                    (L * st.bike[e]).sum() / L.sum(),
                    (L * st.stress[e]).sum() / L.sum(),
                    (L * (st.stress[e] >= 3)).sum() / L.sum(),
                    np.maximum(0, sg * st.climb[e]).sum() / L.sum(),
                    (L * pop).sum() / L.sum(),
                    np.quantile(np.repeat(pop, np.maximum(1, (L / 15).astype(int))), 0.15),
                    mem.turn_score(np.asarray(p).tolist()),
                    (S[j].sum() - 1) / max(1, len(cand) - 1),
                    (S[:, j].sum() - 1) / max(1, len(cand) - 1),
                    to_typ.max() if len(to_typ) else -1,
                    to_typ.mean() if len(to_typ) else -1,
                    score[w - 6] if 6 <= w <= 8 else -1,
                    n_pair,
                    n_back,
                    len(cand),
                    kind[t],
                    member[t],
                    hour[t],
                ]
            )
            Y.append(near(me, T[j]))
            WAY.append(w)
            PATH.append(np.asarray(p))
        X += rows
        G.append(len(cand))
    return np.array(X, float), np.array(Y), np.array(G), np.array(WAY), PATH


OPTION_NAMES = [
    "kind of candidate",
    "length",
    "length against shortest",
    "bike lane share",
    "traffic stress",
    "main road share",
    "climb",
    "popularity",
    "least popular part",
    "turns others made",
    "agreement with other candidates",
    "covered by other candidates",
    "closest typical ride",
    "average typical ride",
    "how typical",
    "rides on the pair",
    "rides back",
    "candidates",
    "electric bike",
    "member",
    "hour",
]


def rank_options(W, sp, pref, data, rng, folds=4, per_fold=1500):
    """Learn which candidate a rider takes. Candidates for training rides come from the other folds only."""
    order = rng.permutation(W.train)
    parts = np.array_split(order, folds)

    def learn():
        out = []
        for f in range(folds):
            mem = Memory(W, np.concatenate([parts[g] for g in range(folds) if g != f]))
            out.append(options(W, parts[f][:per_fold], mem, sp, pref)[:4])
            print("  candidates for fold", f, flush=True)
        return out

    tr = keep(data, "options_train", learn)
    X, Y = np.concatenate([a[0] for a in tr]), np.concatenate([a[1] for a in tr])
    G = np.concatenate([a[2] for a in tr])
    full = Memory(W, W.train)
    XT, YT, GT, WT, PT = keep(data, "options_test", lambda: options(W, W.test, full, sp, pref))
    q = {
        "objective": "regression",
        "learning_rate": 0.04,
        "num_leaves": 31,
        "min_data_in_leaf": 60,
        "feature_fraction": 0.7,
        "bagging_fraction": 0.7,
        "bagging_freq": 1,
        "lambda_l2": 5,
        "num_threads": 2,
        "verbose": -1,
        "seed": 0,
    }
    g = np.repeat(np.arange(len(G)), G)
    hold = g >= int(0.8 * len(G))
    centre = lambda y, gg: y - np.bincount(gg, y)[gg] / np.bincount(gg)[gg]
    y = centre(Y, g)  # only the order inside a ride matters
    probe = lgb.train(
        q,
        lgb.Dataset(X[~hold], y[~hold]),
        800,
        valid_sets=[lgb.Dataset(X[hold], y[hold])],
        callbacks=[lgb.early_stopping(40, verbose=False)],
    )
    m = lgb.train(q, lgb.Dataset(X, y), probe.best_iteration)
    s = m.predict(XT)
    first = np.r_[0, np.cumsum(GT)[:-1]]
    gt = np.repeat(np.arange(len(GT)), GT)
    chosen = pick_best(s, GT)
    rank = np.lexsort((-s, gt)) - 0
    best3 = np.array([YT[rank[a : a + 3]].max() for a in first])
    oracle = np.maximum.reduceat(YT, first)
    per_way = {}
    for w, name in enumerate(WAYS):
        k = WT == w
        if k.sum() > 100:
            per_way[name] = {
                "overlap": float(YT[k].mean() * 100),
                "share_of_rides": float(k.sum() / len(GT) * 100),
                "chosen": float((WT[chosen] == w).mean() * 100),
            }
    # how much two riders on the same pair agree with each other
    o, d = W.trips["o"].to_numpy(), W.trips["d"].to_numpy()
    agree, mine, rides = [], [], []
    for j, i in enumerate(W.test):
        t = W.tid[i]
        r = [x for x in full.pair.get((int(o[t]), int(d[t])), [])]
        if r:
            r = rng.permutation(r)[:8]
            agree.append(np.mean([bucket_overlap(W, W.path(i), W.path(x)) for x in r]))
            mine.append(YT[chosen[j]])
            rides.append(len(full.pair[(int(o[t]), int(d[t]))]))
    agree, mine, rides = np.array(agree), np.array(mine), np.array(rides)
    imp = m.feature_importance("gain")
    out = {
        "overlap": float(YT[chosen].mean() * 100),
        "nearly_all": float((YT[chosen] >= 0.9).mean() * 100),
        "mostly_wrong": float((YT[chosen] < 0.5).mean() * 100),
    }
    info = {
        "best_of_three": float(best3.mean() * 100),
        "best_candidate": float(oracle.mean() * 100),
        "by_way": per_way,
        "trees": int(m.num_trees()),
        "riders_agree": float(agree.mean() * 100),
        "model_same_rides": float(mine.mean() * 100),
        "same_pair_share": float(len(agree) / len(W.test) * 100),
        "by_rides": [
            {
                "from": a,
                "to": b,
                "model": float(mine[(rides >= a) & (rides < b)].mean() * 100),
                "agree": float(agree[(rides >= a) & (rides < b)].mean() * 100),
                "n": int(((rides >= a) & (rides < b)).sum()),
            }
            for a, b in ((1, 3), (3, 8), (8, 20), (20, 999))
            if ((rides >= a) & (rides < b)).sum() > 20
        ],
        "importance": sorted([[n, float(v / imp.sum() * 100)] for n, v in zip(OPTION_NAMES, imp)], key=lambda r: -r[1])[
            :12
        ],
    }
    return out, info, [PT[k] for k in chosen], YT[chosen]


class Scorer(torch.nn.Module):
    """One small network that scores any candidate station from how the ride looks so far."""

    def __init__(self, k):
        super().__init__()
        self.f = torch.nn.Sequential(
            torch.nn.Linear(k, 48), torch.nn.GELU(), torch.nn.Linear(48, 48), torch.nn.GELU(), torch.nn.Linear(48, 1)
        )
        self.prior = torch.nn.Parameter(torch.tensor(1.0))

    def forward(self, x, prior):
        return self.f(x).squeeze(-1) + self.prior * prior


STEPS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def heading(W, which, prior, dist_from, station_xy):
    """What is known after each tenth of the ride, for all candidate stations."""
    X, P, Y, F, I = [], [], [], [], []
    st = W.st
    d = W.trips["d"].to_numpy()
    for i in which:
        p = W.path(i)
        xy = st.xy[p]
        cum = np.r_[0, np.cumsum(np.sqrt((np.diff(xy, axis=0) ** 2).sum(1)))]
        t = W.tid[i]
        for f in STEPS:
            j = int(np.searchsorted(cum, f * cum[-1]))
            here, gone = p[j], cum[j]
            left = dist_from[:, here]
            total = dist_from[:, p[0]]
            detour = gone + left - total
            back = int(np.searchsorted(cum, max(0, gone - 250)))
            v = xy[j] - xy[back]
            w = station_xy - xy[j]
            norm = np.hypot(*v) * np.hypot(w[:, 0], w[:, 1])
            cos = (w @ v) / np.maximum(1, norm) if gone > 60 else np.zeros(len(w))
            progress = (total - left) / np.maximum(200, total)
            X.append(
                np.column_stack(
                    [
                        detour / 500,
                        detour / np.maximum(300, gone),
                        left / 1500,
                        progress,
                        cos,
                        np.full(len(w), gone / 1500),
                        (left < 80).astype(float),
                        np.full(len(w), f == 0),
                        np.log1p(total / 500),
                    ]
                )
            )
            P.append(prior[t])
            Y.append(d[t])
            F.append(f)
            I.append(i)
    return np.stack(X).astype("float32"), np.stack(P).astype("float32"), np.array(Y), np.array(F), np.array(I)


def main(data, ctx, out):
    rng = np.random.default_rng(0)
    torch.manual_seed(0)
    W = World(data, ctx)
    st = W.st
    res = {"matched": len(W.tid), "train": len(W.train), "test": len(W.test)}
    ends = np.array([W.path(i)[-1] for i in range(len(W.tid))])
    uniq, inv = np.unique(ends, return_inverse=True)
    W.dest_index = {int(n): k for k, n in enumerate(uniq)}
    plain = S._pairs_graph(st, st.length, st.length, W.n)
    dist_to = keep(
        data,
        "dist_to",
        lambda: np.concatenate(
            [dijkstra(plain, indices=uniq[k : k + 64]).astype("float32") for k in range(0, len(uniq), 64)]
        ),
    )
    print("goals", len(uniq), flush=True)

    # how people ride compared with the shortest way
    sp = keep(data, "shortest", lambda: W.solve(np.arange(len(W.tid)), st.length, st.length))
    L = lambda e: st.length[e]
    share = lambda e, x: float((L(e) * x[e]).sum() / L(e).sum())
    rows = []
    for i in range(len(W.tid)):
        e = W.edges(i)
        q, _ = W.edge(sp[i][:-1], sp[i][1:])
        rows.append(
            (
                L(e).sum(),
                L(q).sum(),
                share(e, st.bike),
                share(q, st.bike),
                share(e, (st.stress >= 3).astype(float)),
                share(q, (st.stress >= 3).astype(float)),
            )
        )
    r = pd.DataFrame(rows, columns=["ridden", "short", "bike", "bike_short", "main", "main_short"])
    r["detour"] = r["ridden"] / r["short"] - 1
    r["kind"] = W.trips["kind"].to_numpy()[W.tid]
    r["hour"] = (W.trips["t"].to_numpy()[W.tid] % 86400) // 3600
    res["behaviour"] = {
        "detour_median": float(r["detour"].median() * 100),
        "detour_mean": float((r["ridden"].sum() / r["short"].sum() - 1) * 100),
        "within_5": float((r["detour"] < 0.05).mean() * 100),
        "bike_share": float(np.average(r["bike"], weights=r["ridden"]) * 100),
        "bike_share_short": float(np.average(r["bike_short"], weights=r["short"]) * 100),
        "main_share": float(np.average(r["main"], weights=r["ridden"]) * 100),
        "main_share_short": float(np.average(r["main_short"], weights=r["short"]) * 100),
        "by_kind": {
            k: {
                "detour": float(g["detour"].median() * 100),
                "bike_share": float(np.average(g["bike"], weights=g["ridden"]) * 100),
                "km": float(g["ridden"].median() / 1000),
                "n": int(len(g)),
            }
            for k, g in r.groupby("kind")
        },
    }
    print(res["behaviour"], flush=True)

    te = W.test
    ladder = {}
    ladder["shortest path"], o1 = judge(W, te, [sp[i] for i in te])
    pref, first, top = keep(data, "taste", lambda: learn_preferences(W, rng))
    res["preferences"] = {
        "weights": pref,
        "feels_like": {k: float(np.exp(pref[k])) for k in FEATURES if k != "climb"},
        "climb_metres": pref["climb"],
        "train_overlap": [first, top],
    }
    print(res["preferences"], flush=True)
    ladder["learned street taste"], o2 = judge(W, te, W.solve(te, *W.cost(pref)))
    c = crowd(W)
    crowded = lambda lam, ref: (1 + ref / (ref + c) * lam * 2) / (1 + 2 * lam)

    def tune_crowd():
        pick = rng.choice(W.train, 500, replace=False)
        return max(
            (judge(W, pick, W.solve(pick, *W.cost(pref, crowded(lam, ref))))[0]["overlap"], lam, ref)
            for lam in (0.3, 0.6, 1.0, 1.5)
            for ref in (3.0, 10.0, 30.0)
        )

    best = keep(data, "crowd", tune_crowd)
    price = crowded(*best[1:])
    crowd_paths = W.solve(te, *W.cost(pref, price))
    ladder["streets others used"], o3 = judge(W, te, crowd_paths)
    print(ladder, flush=True)

    follow = {}
    for i in W.train:
        p = W.path(i).tolist()
        for a, b, n in zip(p[:-2], p[1:-1], p[2:]):
            follow.setdefault((a, b), {}).setdefault(n, 0)
            follow[(a, b)][n] += 1
    half = rng.permutation(W.train)
    cut = len(half) // 2
    fa, ca = {}, np.zeros(len(st.length))  # popularity learned on one half, turns on the other, so nothing leaks
    for i in half[:cut]:
        p = W.path(i).tolist()
        np.add.at(ca, W.edges(i), 1)
        for a, b, n in zip(p[:-2], p[1:-1], p[2:]):
            fa.setdefault((a, b), {}).setdefault(n, 0)
            fa[(a, b)][n] += 1
    X, G, y, _ = turns(W, dist_to, half[cut:], ca, fa)
    model = lgb.train(
        {
            "objective": "lambdarank",
            "metric": "ndcg",
            "ndcg_eval_at": [1],
            "learning_rate": 0.06,
            "num_leaves": 63,
            "min_data_in_leaf": 80,
            "lambdarank_truncation_level": 4,
            "num_threads": 2,
            "verbose": -1,
            "seed": 0,
        },
        lgb.Dataset(X, y, group=G),
        350,
    )
    XT, GT, yT, mT = turns(W, dist_to, te, c, follow)
    acc = lambda s: float(yT[pick_best(s, GT)].mean() * 100)
    res["turns"] = {
        "junctions": int(len(GT)),
        "ways_out": float(GT.mean()),
        "random": float((1 / GT).mean() * 100),
        "straight on": acc(-XT[:, 2]),
        "shortest way": acc(-XT[:, 0] - 1e-3 * XT[:, 2]),
        "what others did": acc(XT[:, 6] * 10 + XT[:, 5] * 0.1 - XT[:, 0] * 1e-4),
        "turn model": acc(model.predict(XT)),
        "importance": sorted(
            [
                [n, float(v)]
                for n, v in zip(
                    TURN_NAMES, model.feature_importance("gain") / model.feature_importance("gain").sum() * 100
                )
            ],
            key=lambda q: -q[1],
        ),
    }
    print(res["turns"], flush=True)

    def finish(a, b):
        D, P = dijkstra(plain, indices=a, return_predecessors=True)
        return [int(v) for v in S.path_nodes(P, b)]

    W.finish = finish
    rolled = keep(data, "rolled", lambda: roll_out(W, model, dist_to, te, c, follow))
    ladder["turn by turn model"], o4 = judge(W, te, rolled)
    pair = {}
    for i in W.train:
        t = W.tid[i]
        pair.setdefault((int(W.trips["o"].iloc[t]), int(W.trips["d"].iloc[t])), []).append(i)
    known = np.array([(int(W.trips["o"].iloc[W.tid[i]]), int(W.trips["d"].iloc[W.tid[i]])) in pair for i in te])
    ladder["pick among candidates"], res["ranker"], chosen, o5 = rank_options(
        W, sp, pref, data, np.random.default_rng(1)
    )
    print(ladder["pick among candidates"], res["ranker"], flush=True)
    res["ladder"] = ladder
    res["seen_pair"] = {
        "share": float(known.mean() * 100),
        "overlap_seen": float(o5[known].mean() * 100),
        "overlap_new": float(o5[~known].mean() * 100),
    }
    dist = W.length[te]
    res["by_length"] = [
        {
            "from": a,
            "to": b,
            "shortest": float(o1[m].mean() * 100),
            "model": float(o5[m].mean() * 100),
            "n": int(m.sum()),
        }
        for a, b in ((0, 1000), (1000, 2000), (2000, 3000), (3000, 5000), (5000, 20000))
        for m in [(dist >= a) & (dist < b)]
        if m.sum() > 30
    ]
    print(ladder, res["seen_pair"], flush=True)

    # where is it going
    n = len(W.stations)
    T = W.trips
    h = Habits(n, 1e9)
    day = pd.to_datetime(T["t"], unit="s").dt.strftime("%Y-%m-%d").to_numpy()
    ok = day != TEST_DAY
    s_all = slot_of(((T["t"] % 86400) // 3600).to_numpy(), ((T["t"] // 86400 + 3) % 7).to_numpy())
    np.add.at(h.od, (T["o"].to_numpy()[ok], T["d"].to_numpy()[ok]), 1)
    np.add.at(h.ods, (s_all[ok], T["o"].to_numpy()[ok], T["d"].to_numpy()[ok]), 1)
    prior = np.full((len(T), n), 0, "float32")
    use = W.tid
    _, _, ps = h.rows(T["o"].to_numpy()[use], s_all[use])
    ps[np.arange(len(use)), T["o"].to_numpy()[use]] = 0  # round trips are not in this set
    prior[use] = np.log(ps / ps.sum(1, keepdims=True) + 1e-6)
    sxy = np.column_stack(S.to_xy(W.stations["lat"], W.stations["lon"], *S.CITIES["tartu"].center))
    snode = cKDTree(st.xy).query(sxy)[1]
    dist_from = dijkstra(plain, indices=snode).astype("float32")
    tr = rng.choice(W.train, min(5000, len(W.train)), replace=False)
    XA, PA, YA, FA, _ = heading(W, tr, prior, dist_from, sxy)
    XB, PB, YB, FB, IB = heading(W, te, prior, dist_from, sxy)
    net = Scorer(XA.shape[2])
    opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-3)
    XA, PA, YA = torch.tensor(XA), torch.tensor(PA), torch.tensor(YA.astype("int64"))
    for _ in range(14):
        for i in torch.randperm(len(YA)).split(512):
            loss = torch.nn.functional.cross_entropy(net(XA[i], PA[i]), YA[i])
            opt.zero_grad()
            loss.backward()
            opt.step()
    with torch.no_grad():
        Q = torch.softmax(net(torch.tensor(XB), torch.tensor(PB)), 1).numpy()
    rank = (Q > Q[np.arange(len(YB)), YB][:, None]).sum(1)
    habit = (PB > PB[np.arange(len(YB)), YB][:, None]).sum(1)
    near = XB[:, :, 2].argmin(1) == YB
    gap = np.hypot(*(sxy[Q.argmax(1)] - sxy[YB]).T)
    res["heading"] = [
        {
            "after": f * 100,
            "top1": float((rank[FB == f] == 0).mean() * 100),
            "top3": float((rank[FB == f] < 3).mean() * 100),
            "habit": float((habit[FB == f] == 0).mean() * 100),
            "nearest": float(near[FB == f].mean() * 100),
            "error_m": float(np.median(gap[FB == f])),
        }
        for f in STEPS
    ]
    print(pd.DataFrame(res["heading"]).round(1).to_string(), flush=True)

    out.mkdir(parents=True, exist_ok=True)
    (out / "routes.json").write_text(json.dumps(clean_json(res), ensure_ascii=False, indent=1))
    show = demo(W, te, o1, o5, sp, chosen, Q, YB, FB, IB)
    (out / "route_demo.json").write_text(json.dumps(clean_json(show), ensure_ascii=False, separators=(",", ":")))
    use = np.zeros(len(st.length))
    for i in range(len(W.tid)):
        np.add.at(use, W.edges(i), 1)
    np.save(data / "street_use.npy", use)


def demo(W, te, short, model, sp, rolled, Q, YB, FB, IB, k=14):
    """A spread of test rides for the page: long enough to be interesting, picked by quantile of model fit."""
    ok = np.flatnonzero((W.length[te] > 1800) & (W.length[te] < 5200))
    order = ok[np.argsort(model[ok])]
    pick = order[np.linspace(0.06, 0.97, k).__mul__(len(order)).astype(int)]
    out = []
    ll = lambda p: [[round(float(W.st.lat[n]), 5), round(float(W.st.lon[n]), 5)] for n in p]
    for j in pick:
        i = te[j]
        t = W.tid[i]
        T = W.trips.iloc[t]
        steps = []
        for f in STEPS:
            m = np.flatnonzero((IB == i) & (FB == f))[0]
            top = np.argsort(-Q[m])[:5]
            steps.append([[int(s), round(float(Q[m, s] * 100), 1)] for s in top])
        out.append(
            {
                "start": pd.to_datetime(T["t"], unit="s").strftime("%H:%M"),
                "o": int(T["o"]),
                "d": int(T["d"]),
                "km": W.length[i] / 1000,
                "short_overlap": short[j] * 100,
                "model_overlap": model[j] * 100,
                "ridden": ll(W.path(i)),
                "shortest": ll(sp[i]),
                "model": ll(rolled[j]),
                "guess": steps,
            }
        )
    return out


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
