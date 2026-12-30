"""Everything the page about Tartu draws, and every number it prints.

python analysis/page.py work/tartu context results nordic-bikes/site/data

It needs the results of all other steps, and the helpers in nordic-bikes/site/make on the path. The page itself is
built from what this file writes: tartu.json for the drawings, tartu.facts.json for the numbers in the text, and tartu/
with a table for each drawing.
"""

import datetime as dt
import pickle
import sys
from pathlib import Path

import closer
import machine as forecasts
import numpy as np
import pandas as pd
from citymap import water
from pack import DAYS, drawn, likely, pack, pack_steps, read, rounded, tidy, whole, write
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from sklearn.linear_model import QuantileRegressor
from sklearn.mixture import GaussianMixture

from bikelab import streets as S
from bikelab.cities import CITIES
from bikelab.exposure import simplify
from bikelab.geo import to_xy

HOUR, DAY = 3600, 86400
JULY = int(pd.Timestamp("2019-07-01").timestamp())  # local time, it was a Monday
WORKDAYS, WEEKEND_DAYS = 23, 8
CENTRE = CITIES["tartu"].center
CONCERT = "Metallica parkla"
PHOTO_BIKE, PHOTO_RIDE = 2240, "2019-07-14 16:25:45"  # the bike on the first screen, and the ride it left for

MAIN = ["trunk", "primary", "secondary", "tertiary"]
MAIN += [k + "_link" for k in MAIN]
ROAD = MAIN + ["residential", "unclassified", "living_street", "cycleway", "pedestrian"]


class Month:
    """All rides of July 2019 and everything the other steps found out about them."""

    def __init__(self, work, context, results):
        self.work, self.context = Path(work), context
        self.result = lambda name: read(results, name)
        self.streets = S.load_streets(context, "tartu", walkable=True)
        self.trips = pd.read_parquet(self.work / "trips.parquet")
        self.stands = pd.read_csv(self.work / "stations.csv")
        self.name = self.stands.set_index("sid").name
        self.x, self.y = to_xy(self.stands.lat.to_numpy(), self.stands.lon.to_numpy(), *CENTRE)
        self.records = pd.read_parquet(self.work / "all_records.parquet")
        with np.load(self.work / "routes.npz") as q:
            self.metres, self.up, self.down = q["metres"], q["up"], q["down"]
        with np.load(self.work / "paths.npz") as q:
            trip, start, nodes = q["trip"].tolist(), q["start"], q["nodes"]
        self.path = {t: nodes[a:b] for t, a, b in zip(trip, start, start[1:])}  # the matched way of each ride with GPS
        self.tests = pickle.loads((self.work / "test_rides.pkl").read_bytes())
        self.concert = int(self.stands.sid[self.stands.name == CONCERT].iloc[0])
        t = self.trips
        self.day, self.hour = (t.t - JULY) // DAY + 1, (t.t % DAY) // HOUR
        self.weekday = (self.day - 1) % 7
        self.double = double_meters(self)

    def line(self, nodes, tolerance):
        """A way through the streets as text."""
        xy = self.streets.xy[nodes]
        return line(xy, tolerance)


def line(xy, tolerance):
    xy = np.asarray(xy, float)
    return pack_steps(np.round(xy[simplify(xy, tolerance)] if len(xy) > 2 else xy).astype(int))


def date(day, form="%a %-d July"):
    return pd.Timestamp(2019, 7, int(day)).strftime(form)


def span(seconds):
    return f"{int(seconds // HOUR)} h {int(round(seconds % HOUR / 60))} min"


def on_the_road(start, length):
    """The largest number of bikes out at the same time, and when that was."""
    at, step = np.r_[start, start + length], np.r_[np.ones(len(start)), -np.ones(len(start))]
    order = np.lexsort((step, at))
    out = np.cumsum(step[order])
    return int(out.max()), pd.to_datetime(at[order][out.argmax()], unit="s")


def double_meters(m):
    """Four bikes count every metre about twice. They stay out of everything about distance."""
    t = m.trips[m.trips.o != m.trips.d]
    way = m.metres[t.o, t.d]
    ok = np.isfinite(way) & (way > 600)
    q = (t.dist[ok] / way[ok]).groupby(t.bike[ok]).agg(low=lambda v: v.quantile(0.2), mid="median", n="size")
    return q.index[(q.low > 1.35) | ((q.mid > 1.5) & (q.n > 30))].tolist()


# ---------- the streets
def chains(edges, length, used, kind):
    """Streets between junctions as one piece each. Short dead ends that nobody rode are only noise."""
    at = {}
    for i, (a, b) in enumerate(edges):
        at.setdefault(a, []).append((b, i))
        at.setdefault(b, []).append((a, i))

    def walk():
        ends, seen, out = {a for a, q in at.items() if len(q) != 2}, set(), []
        for a in ends:
            for b, i in at[a]:
                if i in seen:
                    continue
                path, on = [a, b], [i]
                while path[-1] not in ends:
                    b, i = next((q for q in at[path[-1]] if q[1] != on[-1]), (None, None))
                    if b is None or i in seen:
                        break
                    path.append(b)
                    on.append(i)
                    seen.add(i)
                seen.update(on)
                out.append((path, length[on].sum(), int(used[on].max()), int(kind[on].min())))
        return out

    for _ in range(3):
        for path, metres, rides, k in walk():
            dead_end = len(at[path[0]]) == 1 or len(at[path[-1]]) == 1
            if dead_end and rides == 0 and (k == 2 or metres < 60):
                for a, b in zip(path[:-1], path[1:]):
                    at[a] = [q for q in at[a] if q[0] != b]
                    at[b] = [q for q in at[b] if q[0] != a]
        at = {a: q for a, q in at.items() if q}
    return [c for c in walk() if c[0][0] != c[0][-1]]


def street_map(m, D, F):
    """A small street graph that the page can ride on, and how many rides used each piece."""
    st, used = m.streets, np.load(m.work / "street_use.npy")
    inside = lambda pad: (
        (st.xy[:, 0] > m.x.min() - pad)
        & (st.xy[:, 0] < m.x.max() + pad)
        & (st.xy[:, 1] > m.y.min() - pad)
        & (st.xy[:, 1] < m.y.max() + pad)
    )
    near, road = inside(900), np.isin(st.kind, ROAD)
    keep = ((used >= 1) | road) & near[st.u] & near[st.v] & (st.u != st.v)
    n = len(st.xy)
    _, part = connected_components(csr_matrix((np.ones(keep.sum()), (st.u[keep], st.v[keep])), (n, n)), directed=False)
    keep &= part[st.u] == np.bincount(part[np.r_[st.u[keep], st.v[keep]]]).argmax()
    kind = np.where(np.isin(st.kind, MAIN), 0, np.where(road, 1, 2))
    pieces = chains(list(zip(st.u[keep].tolist(), st.v[keep].tolist())), st.length[keep], used[keep], kind[keep])

    near = inside(700)
    pieces = [(p, c, u) for p, _, u, c in pieces if near[p[0]] and near[p[-1]] and not (c == 2 and u < 3)]
    ends = np.array(sorted({p[i] for p, *_ in pieces for i in (0, -1)}))
    at = np.round(st.xy[ends]).astype(int)
    order = np.lexsort(
        (at[:, 0], at[:, 1] // 200)
    )  # neighbours get numbers close to each other, that keeps the text short
    ends, at = ends[order], at[order]
    number = {int(e): i for i, e in enumerate(ends)}
    rows = []
    for p, c, u in pieces:
        a, b = number[p[0]], number[p[-1]]
        rows.append((min(a, b), max(a, b), c, u, p if a < b else p[::-1]))
    rows.sort()

    text, before = [], 0
    for a, b, c, _, p in rows:
        xy = st.xy[p]
        middle = np.round(xy[simplify(xy, 4.0)][1:-1]).astype(int)[:63]
        steps = np.diff(np.vstack([at[a], middle]), axis=0).ravel().tolist()
        text += [a - before, b - a, c * 64 + len(middle), *steps]
        before = a
    D["map"] = {
        "nodes": pack_steps(at),
        "n": len(at),
        "edges": pack(text),
        "m": len(rows),
        "water": water("tartu", m.context, CENTRE, 4),
    }

    # rides on every piece, as they were and as they would have been on the shortest way
    real = rides_on(m.path.values(), n)
    short = rides_on(pickle.loads((m.work / "cache_shortest.pkl").read_bytes()), n)
    text, before = [], 0
    for i, (*_, p) in enumerate(rows):
        a, b = (max(q.get(min(u, v) * n + max(u, v), 0) for u, v in zip(p[:-1], p[1:])) for q in (real, short))
        if max(a, b) >= 3:
            text += [i - before, a, b]
            before = i
    D["use"] = pack(text)


def rides_on(paths, n):
    """How many rides used each edge. A ride counts once, however often it passes."""
    count = {}
    for p in paths:
        p = np.asarray(p, np.int64)
        for k in set((np.minimum(p[:-1], p[1:]) * n + np.maximum(p[:-1], p[1:])).tolist()):
            count[k] = count.get(k, 0) + 1
    return count


# ---------- when
def when(m, D, F):
    t, day = m.trips, m.trips.groupby(m.day).size()
    week = day.groupby((day.index - 1) % 7).mean()
    D["days"] = day.tolist()
    D["weather"] = [[round(q["temp"]), q["rain"]] for q in m.result("tartu_more")["days"]]
    F.update(rides=whole(len(t)), avgday=whole(day.mean()), avgdayraw=int(round(day.mean())), perday=whole(day.mean()))
    for word, d, w in (("max", day.idxmax(), week.idxmax()), ("min", day.idxmin(), week.idxmin())):
        F.update({f"{word}day": date(d), f"{word}daylong": date(d, "%A"), f"{word}daynum": int(d)})
        F.update({f"{word}dayn": whole(day[d]), f"{word}dayraw": int(day[d]), f"{word}date": date(d, "%-d %b %Y")})
        F.update({f"{word}week": DAYS[w] + "s", f"{word}weekn": whole(week[w]), f"{word}weekraw": int(round(week[w]))})

    work = m.weekday < 5
    usual = t.groupby(m.hour).size() / 31
    D["hours"] = {
        name: [round(float(v), 1) for v in np.bincount(m.hour[on], minlength=24) / days]
        for name, on, days in (("workday", work, WORKDAYS), ("weekend", ~work, WEEKEND_DAYS))
    }
    for word, h in (("max", usual.idxmax()), ("min", usual.idxmin())):
        F.update({f"{word}hour": f"{h}:00 to {h + 1}:00", f"{word}hourn": whole(usual[h])})
    F.update(peak=f"{usual.idxmax()}:00", recordn=whole(t.groupby([m.day, m.hour]).size().max()))
    most, at = on_the_road(t.t.to_numpy(), t.dur.to_numpy())
    F.update(once=whole(most), onceat=f"{date(at.day)}, {at.strftime('%-H:%M')}")


def friday(m, D, F):
    """26 July, all rides whose GPS track could be laid on the streets."""
    start = JULY + 25 * DAY
    q = m.trips.iloc[m.tests["trip"]]
    rows = sorted(zip((q.t.to_numpy() - start) // 10, q.dur.to_numpy() // 10, m.tests["trip"]))
    a, b = 5 * HOUR, 24.6 * HOUR
    t, dur = m.trips.t.to_numpy() - start, m.trips.dur.to_numpy()
    D["day"] = {
        "rides": [[int(s), int(max(3, d)), m.line(m.path[i], 7)] for s, d, i in rows],
        "hist": np.bincount((t[(t >= a) & (t < b)] - a) // 900, minlength=79).tolist(),
        "out": [int(((t <= s) & (t + dur > s)).sum()) for s in range(a, int(b) + 1, 300)],
    }
    q = m.trips[m.day == 26]
    km = np.where(q.bike.isin(m.double), q.dist / 2, q.dist).sum() / 1000
    F.update(friday=whole(len(q)), fridaykm=whole(round(km, -2)), fridaydrawn=whole(len(rows)))
    F["fridaymost"] = on_the_road(q.t.to_numpy(), q.dur.to_numpy())[0]


# ---------- the rides
def rides(m, D, F):
    t, minutes = m.trips, m.trips.dur / 60
    D["minutes"] = np.histogram(minutes, np.arange(0, 92, 2))[0].tolist()
    D["mean"] = drawn([minutes.mean(), minutes.median()])
    twice = t.bike.isin(m.double)
    km = np.where(twice, t.dist / 2, t.dist).sum() / 1000
    F.update(avgmin=whole(minutes.mean()), midmin=whole(minutes.median()), avgkm=f"{t.dist[~twice].mean() / 1000:.1f}")
    F.update(under5=whole((minutes < 5).mean() * 100), over60=whole((minutes > 60).mean() * 100))
    F.update(halfmin=likely(*minutes.quantile([0.25, 0.75])), tenthmin=whole(minutes.quantile(0.9)))
    F.update(
        halfkm=likely(*(t.dist[~twice] / 1000).quantile([0.25, 0.75]), 1), midkm=f"{t.dist[~twice].median() / 1000:.1f}"
    )
    F.update(totalkm=whole(round(km, -4)), totalhours=whole(round(t.dur.sum() / HOUR, -3)))
    F.update(round=whole((t.o == t.d).mean() * 100), electric=whole((t.kind == "electric").mean() * 100))

    # the farthest and the longest, among all records and not only the clean rides up to three hours
    x = m.records[(m.records.member != "technician") & ~m.records.bike.isin(m.double) & (m.records.dur > 60)]
    speed = x.km / (x.dur / HOUR)
    x = x[(speed > 5) & (speed < 25)]
    far, long = x.loc[x.km.idxmax()], x.loc[x.dur.idxmax()]
    F.update(farkm=f"{far.km:.0f}", fardate=far.begin.strftime("%-d %B"), farplace=far.start)
    F.update(longtime=span(long.dur), longdate=long.begin.strftime("%-d %B"))

    kinds = m.result("extras_tartu")["kinds"]
    D["hill"] = {
        k: [
            [b["from"], b["to"], drawn(b["slower"]), b["pairs"], *drawn([b["low"], b["high"]])]
            for b in kinds[k]["climb"]["bands"]
        ]
        for k in ("regular", "electric")
    }
    for k, bands in D["hill"].items():
        _, _, slower, _, low, high = next(b for b in bands if b[0] == 1.5)
        F[f"hill_{k}"], F[f"hill_{k}_range"] = f"{slower:.0f}", likely(low, high)
        F[f"hill_{k}_pairs"] = whole(kinds[k]["climb"]["pairs"])


def needed(m, t):
    """The time that the way of a ride needs, learned from all rides: four in ten are faster."""
    way, up, down = (q[t.o, t.d] for q in (m.metres, m.up, m.down))
    x = np.column_stack([np.log(way), np.log(way) ** 2, up / way * 100, down / way * 100])
    some = np.random.default_rng(0).choice(len(t), 15000, replace=False)
    model = QuantileRegressor(quantile=0.4, alpha=0, solver="highs")
    return pd.Series(np.exp(model.fit(x[some], np.log(t.dur.to_numpy(float))[some]).predict(x)), index=t.index)


def with_a_way(m, mixed=False):
    """Rides between two different stands that are far enough apart to say how long they should take."""
    t = m.trips[(m.trips.o != m.trips.d) & (m.trips.dur < 3 * HOUR)]
    if mixed:
        t = t.sample(frac=1, random_state=0)
    way = m.metres[t.o, t.d]
    return t[np.isfinite(way) & (way > 250)]


def in_no_hurry(m, D, F):
    t = with_a_way(m)
    late = t.dur / needed(m, t) > 1.5
    F["hurry"] = whole(late.mean() * 100)
    ticket, hour = late.groupby(t.member).mean(), late.groupby(m.hour).mean()
    F.update(hday=whole(ticket["day"] * 100), hyear=whole(ticket["year"] * 100))
    for h in (8, 12, 21):
        F[f"hurry_h{h}"] = whole(hour[h] * 100)


# ---------- rides with GPS
class Tracks:
    def __init__(self, m):
        g = pd.read_parquet(m.work / "gps.parquet").sort_values(["trip", "t"])
        g["x"], g["y"] = to_xy(g.lat.to_numpy(), g.lon.to_numpy(), *CENTRE)
        self.of = {i: q.to_numpy() for i, q in g.groupby("trip")[["t", "x", "y"]]}

    def clean(self, i, tolerance):
        """Without jumps, without standing still, and no finer than a small drawing needs."""
        q = self.of[i]
        q = q[np.r_[True, np.hypot(*np.diff(q[:, 1:], axis=0).T) > 1]]
        keep = [0]
        for k in range(1, len(q)):
            a, b = q[keep[-1]], q[k]
            if np.hypot(*(b[1:] - a[1:])) / max(1, b[0] - a[0]) < 13:  # metres a second
                keep.append(k)
        return q[keep][simplify(q[keep][:, 1:], tolerance)] if len(keep) > 2 else None

    @staticmethod
    def text(q, start):
        """Half seconds since the start, metres east and north."""
        return pack_steps(np.round(np.column_stack([(q[:, 0] - start) / 2, q[:, 1:]])).astype(int))


def hundred(m, tracks, D, F):
    """A hundred real rides for the race between those who had to arrive and those who did not."""
    t = with_a_way(m, mixed=True)
    usual = needed(m, t)
    ratio = np.clip(np.log(t.dur / usual), -1.2, 2.5).to_numpy()[:, None]
    two = GaussianMixture(2, random_state=0, means_init=[[0.0], [0.8]]).fit(ratio)
    slow = int(np.argmax(two.means_.ravel()))
    p = np.where(ratio[:, 0] < two.means_[1 - slow, 0], 0, two.predict_proba(ratio)[:, slow])
    wander, late = pd.Series(p, index=t.index), t.dur / usual

    rng = np.random.default_rng(11)
    pool = [i for i in t.index if i in tracks.of and 120 < t.dur[i] < 5400 and m.day[i] in (19, 25, 26)]
    free = [i for i in pool if wander[i] > 0.7 and late[i] > 1.55]
    direct = [i for i in pool if wander[i] < 0.2 and 0.6 < late[i] < 1.32]
    rng.shuffle(free)
    rng.shuffle(direct)
    out = []
    for some, n, in_hurry in ((free, 37, False), (direct, 63, True)):
        full = len(out) + n
        for i in some:
            q, way = tracks.clean(i, 8), m.metres[t.o[i], t.d[i]]
            if q is None or len(q) < 5:
                continue
            length, seconds = np.hypot(*np.diff(q[:, 1:], axis=0).T).sum(), q[-1, 0] - q[0, 0]
            if length < 500 or np.ptp(q[:, 1:], axis=0).max() > 9000 or not 0.75 < seconds / t.dur[i] < 1.1:
                continue
            if in_hurry and length > way * 1.5:
                continue
            q = np.column_stack([(q[:, 0] - q[0, 0]) * t.dur[i] / seconds, q[:, 1:]])
            ride = {"w": int(not in_hurry), "s": int(t.dur[i]), "need": int(round(usual[i])), "m": int(length)}
            out.append({**ride, "direct": int(way), "o": int(t.o[i]), "d": int(t.d[i]), "p": tracks.text(q, 0)})
            if len(out) == full:
                break
    D["hundred"] = [out[i] for i in rng.permutation(100)]


def night(m, tracks, D, F):
    """The evening of 18 July, when Metallica played on the old airfield."""
    start, k = JULY + 17 * DAY, m.concert
    t = m.trips
    rows = []
    for i in t.index[(t.o == k) | (t.d == k)]:
        q = tracks.clean(i, 14) if i in tracks.of else None
        if q is not None:
            way = int(t.d[i] == k) + 2 * int(t.o[i] == k)
            rows.append([way, int((t.t[i] - start) // 2), tracks.text(q, q[0, 0])])
    came, left = (t.t + t.dur - start)[t.d == k], (t.t - start)[t.o == k]
    quarters = lambda s: np.histogram(s, 900 * np.arange(60, 101))[0].tolist()  # from three in the afternoon
    D["night"] = {"stand": k, "rides": sorted(rows, key=lambda r: r[1]), "came": quarters(came), "left": quarters(left)}
    count = m.result("tartu_more")["concert"]
    F.update(came=count["arrivals"], left=count["departures"], late=int((left // HOUR).between(22, 23).sum()))


# ---------- the city
def stands(m, D, F):
    t, s = m.trips, m.stands
    starts = np.bincount(t.o, minlength=len(s))
    D["stands"] = [
        [n, int(round(x)), int(round(y)), round(float(e)), drawn(v / 31)]
        for n, x, y, e, v in zip(s.name, m.x, m.y, s.elev, starts.tolist())
    ]
    order = np.argsort(-starts)
    for j, i in enumerate(order[:5]):
        F[f"top{j + 1}"], F[f"top{j + 1}n"] = s.name[i], whole(starts[i] / 31)
    low = [i for i in order if starts[i] > 31 and i != m.concert][-1]
    F.update(stands=len(s), laststands=len(s), quiet=s.name[low], quietn=whole(starts[low] / 31))

    a, b = t[["o", "d"]].min(axis=1), t[["o", "d"]].max(axis=1)
    pair = t[t.o != t.d].groupby([a, b]).size().sort_values(ascending=False)
    D["pairs"] = [[int(p), int(q), int(n)] for (p, q), n in pair.head(60).items()]
    for j, (p, q, n) in enumerate(D["pairs"][:5]):
        F[f"pair{j + 1}"] = f"{s.name[p]} and {s.name[q]}"
        F[f"pair{j + 1}n"], F[f"pair{j + 1}raw"] = whole(n), n
    p, q, _ = D["pairs"][0]
    F["pairmin"] = F["pair1min"] = whole(t.dur[(a == p) & (b == q)].median() / 60)
    F["pairkm"] = f"{m.metres[p, q] / 1000:.1f}".replace(".0", "")


def bikes(m, D, F):
    """The month of the bike in the photo, and how long a parked bike waits for its next rider."""
    t = m.trips.sort_values("t")
    q = t[t.bike == PHOTO_BIKE]
    rows = []
    for i, r in q.iterrows():
        way = [m.line(m.path[i], 6)] if i in m.path else []
        rows.append([int((r.t - JULY) // 60), int(r.o), int(r.d), int(round(r.dist / 10)), *way])
    photo = int(np.flatnonzero(q.t == int(pd.Timestamp(PHOTO_RIDE).timestamp()))[0])
    D["bike"] = {"id": PHOTO_BIKE, "photo": photo, "rides": rows}
    day, far = q.groupby(m.day).size(), q.dist.idxmax()
    F.update(b_rides=len(q), b_km=whole(q.dist.sum() / 1000), b_hours=whole(q.dur.sum() / HOUR))
    F.update(b_stands=len(set(q.o) | set(q.d)), b_day=f"{day.idxmax()} July", b_dayn=int(day.max()))
    F.update(b_far=f"{q.dist[far] / 1000:.0f}", b_fardate=f"{m.day[far]} July")

    t = t.sort_values(["bike", "t"])
    free = t.t + t.dur
    stays = (t.bike == t.bike.shift(-1)) & (t.d == t.o.shift(-1))
    wait = ((t.t.shift(-1) - free)[stays] / 60).loc[lambda v: v >= 0]
    by = wait.groupby((free % DAY // HOUR)[wait.index]).median()
    F.update(wait=whole(wait.median()), wait17=whole(by[17]), wait0=f"{by[0] / 60:.0f}")
    r = m.records.sort_values(["bike", "begin"])
    gone = (r.bike == r.bike.shift(-1)) & (r.end != r.start.shift(-1))  # it starts where nobody left it
    F["moved"] = whole(round((gone & ((r.begin.shift(-1) - r.finish).dt.total_seconds() >= 300)).sum(), -2))

    per = t.groupby("bike").size()
    more = m.result("tartu_more")
    F.update(bikes=more["bikes"], perbike=f"{more['per_bike']:.0f}", biken=whole(per.max()))
    F["bikekmday"] = whole(400_000 / more["bikes"] / 31)


# ---------- the machine
def guesses(m, D, F):
    """Rides of 26 July for the two games: which way did they take, and where did they go."""
    q = m.tests
    t = m.trips.iloc[q["trip"]].reset_index(drop=True)
    metres = np.asarray(q["metres"])
    crow = np.hypot(m.x[t.o] - m.x[t.d], m.y[t.o] - m.y[t.d])
    rng = np.random.default_rng(5)

    def ride(j, **more):
        r = t.iloc[j]
        at = dt.datetime.fromtimestamp(int(r.t), dt.UTC).strftime("%H:%M")
        what = {"t": at, "min": int(round(r.dur / 60)), "e": r.kind == "electric", "o": int(r.o), "d": int(r.d)}
        return {**what, "m": int(metres[j]), "real": m.line(m.path[q["trip"][j]], 3), **more}

    # one ride from every twelfth of the ranking, from hopeless to perfect, and no stand twice
    ok = np.flatnonzero((metres > 1500) & (metres < 4600) & (crow > 900) & (t.dur < 2400))
    ranked = ok[np.argsort(np.asarray(q["model"])[ok])]
    edges, seen, ways = (np.linspace(0, 1, 13) * len(ranked)).astype(int), set(), []
    for a, b in zip(edges[:-1], edges[1:]):
        pool = ranked[a:b]
        rng.shuffle(pool)
        j = next(j for j in pool if t.o[j] not in seen and t.d[j] not in seen)
        seen |= {t.o[j], t.d[j]}
        ways.append(j)
    score = lambda j: [round(q["shortest"][j] * 100), round(q["model"][j] * 100)]
    order = (8, 5, 9, 3, 6, 10, 1, 4, 7, 11, 2, 0)
    D["way"] = [ride(j, model=m.line(q["path"][j], 3), so=score(j)) for j in (ways[i] for i in order)]

    # rides whose end the machine knows for good after four tenths of the way, after seven, and so on
    steps = {i: np.flatnonzero(q["of"] == i) for i in np.unique(q["of"])}
    right = q["belief"].argmax(1) == q["end"]
    known = lambda j: next((k for k in range(10) if right[steps[q["ride"][j]][k:]].all()), 10)
    belief = lambda r: [[int(s), round(float(q["belief"][r, s] * 100), 1)] for s in np.argsort(-q["belief"][r])[:6]]
    ok = np.flatnonzero((metres > 1500) & (metres < 5000) & (crow > 900) & (t.dur < 2400))
    after = np.array([known(j) for j in ok])
    seen, ends = {int(t.o[j]) for j in ways[:3]}, []
    for k in (4, 7, 2, 9, 5, 10, 6, 3, 8, 1):
        pool = ok[after == k]
        rng.shuffle(pool)
        j = next(j for j in pool if t.d[j] not in seen and j not in ways)
        seen.add(int(t.d[j]))
        ends.append(j)
    D["end"] = [ride(j, belief=[belief(r) for r in steps[q["ride"][j]]]) for j in ends]


def machine(m, D, F):
    r, near = m.result("tartu/routes"), m.result("transfer")
    ways, taste, turns = r["ladder"], r["behaviour"], r["turns"]
    D["heading"] = [round(q["top1"], 2) for q in r["heading"]]
    for k in (0, 50, 80):
        F[f"end{k}"] = f"{next(q['top1'] for q in r['heading'] if int(q['after']) == k):.0f}"
    F.update(train=whole(r["train"]), test=whole(r["test"]), turn=f"{turns['turn model']:.0f}")
    F.update(machine=f"{ways['pick among candidates']['overlap']:.0f}", agree=f"{r['ranker']['riders_agree']:.0f}")
    F.update(shortest=f"{ways['shortest path']['overlap']:.0f}", detour=f"{taste['detour_median']:.0f}")
    for word, k in (("cycle", "bike_share"), ("main", "main_share")):
        F[word], F[word + "_short"] = f"{taste[k]:.0f}", f"{taste[k + '_short']:.0f}"

    here = m.result("forecast_tartu")
    last = max(near["histories"], key=lambda q: q["days"])["models"]
    F.update(ceiling=f"{here['ceiling'] * 100:.0f}", usual=f"{here['models']['usual level']['r2'] * 100:.0f}")
    tomorrow = last["borrowed, two graphs"]["by_horizon"]["24"]  # the forecast made one day before
    F.update(borrowed=whole(tomorrow["r2"] * 100), miss=whole(tomorrow["city_miss"]))
    F["local"] = whole(last["local, two graphs"]["by_horizon"]["24"]["r2"] * 100)
    F["usualmiss"] = whole(here["models"]["usual level"]["city_miss"])

    # the last week at the busiest stand, each hour foreseen one day ahead by the network from elsewhere
    q = near["sample"]
    at, one = q["ahead_24"]["hour"], q["ahead_24"]
    model, days = one["station and route graph"]["one"], []
    for d in range(25, 32):
        i = [k for k, h in enumerate(at) if h // 24 == JULY // DAY + d - 1 and 5 <= h % 24 <= 23]
        real, guess = [int(one["one"][k]) for k in i], [round(max(0, model[k]), 1) for k in i]
        days.append({"day": date(d, "%A"), "date": d, "real": real, "model": guess})
    D["week"] = {"stand": q["station"], "hours": list(range(5, 24)), "days": days}

    # kinds of stands, what each piece of knowledge adds, and the two graphs of the thesis
    forecasts.kinds(m.result("tartu"), D, F)
    forecasts.looks(m.result("knowledge_tartu"), here["ceiling"], D, F)
    forecasts.two_graphs(m.result("graphs_tartu"), CENTRE, D)
    forecasts.streets_or_not(here, F)


# ---------- a closer look
def closer_look(m, D, F):
    """An average week, where the bikes gather during a workday, and every stand on its own."""
    study, t = m.result("tartu"), m.trips
    w = np.array(study["week"])
    D["hourweek"] = [int(round(v)) for v in w.ravel()]
    d, h = np.unravel_index(w.argmax(), w.shape)
    F.update(weekday1=DAYS[d], weekhour1=f"{h}:00 to {h + 1}:00", weekhour1n=whole(w.max()))
    year = study["years"][0]
    F.update(rush=whole(year["rush_share"] * 100), free=whole(year["weekend_ratio"] * 100))
    work = m.weekday < 5
    F.update(nightshare=whole(year["night_share"] * 100), evening=whole((m.hour[work] >= 18).mean() * 100))

    starts = np.bincount(t.o, minlength=len(m.stands))
    D["order"] = [int(i) for i in np.argsort(-starts) if starts[i] > 31 and i != m.concert]
    closer.tide(study["stations"], D, F)
    closer.profiles(t.o, t.d, t.t // DAY, m.hour, t.dur, [2019], D)

    done = study["cleaning"]
    F.update(published=whole(done["rows in workbook"]), technicians=whole(done["technician records"]))
    F.update(falsestarts=whole(done["false starts under one minute"]), oddstands=whole(done["not at a public station"]))
    F.update(
        repaired=whole(done["unknown starts repaired from the last stop"]),
        over3h=whole(done["longer than three hours"]),
    )
    out = ("technician records", "false starts under one minute", "not at a public station", "longer than three hours")
    F["unreadable"] = done["rows in workbook"] - sum(done[k] for k in out) - done["trips kept"]
    F["repairedright"] = f"{done['agreement where start is known'] * 100:.1f}"
    more = m.result("tartu_more")
    F.update(gpsrides=whole(more["gps_rides"]), gpspoints=f"{more['gps_points'] / 1e6:.1f}")
    F["matched"] = whole(m.result("tartu/routes")["matched"])


# ---------- the table behind each drawing
def tables(m, D):
    name, r, near = m.stands.name, m.result("tartu/routes"), m.result("transfer")
    here = m.result("forecast_tartu")["models"]
    last = max(near["histories"], key=lambda q: q["days"])["models"]
    clock = lambda s: f"{int(s) // HOUR % 24:02d}:{int(s) % HOUR // 60:02d}"
    score = lambda k, v: [k, round(v["r2"] * 100, 1), round(v["mae"], 2), round(v["city_miss"], 1)]
    taste = r["behaviour"]
    return {
        "bike": (
            ["ride", "start", "from", "to", "km"],
            [
                [i + 1, str(pd.Timestamp((JULY + 60 * a) * 10**9))[:16], name[o], name[d], round(km / 100, 2)]
                for i, (a, o, d, km, *_) in enumerate(D["bike"]["rides"])
            ],
        ),
        "day": (
            ["time", "rides_started_in_15_minutes", "bikes_on_the_road"],
            [[clock(5 * HOUR + 900 * i), v, D["day"]["out"][3 * i]] for i, v in enumerate(D["day"]["hist"][:-1])],
        ),
        "days": (
            ["day", "weekday", "rides", "average_temperature", "rain_mm"],
            [[f"2019-07-{i + 1:02d}", DAYS[i % 7], v, *D["weather"][i]] for i, v in enumerate(D["days"])],
        ),
        "hours": (
            ["hour", "workday_rides", "weekend_rides"],
            [[h, a, b] for h, (a, b) in enumerate(zip(D["hours"]["workday"], D["hours"]["weekend"]))],
        ),
        "week": (
            ["weekday", *(f"{h}:00" for h in range(24))],
            [[DAYS[d], *D["hourweek"][24 * d : 24 * d + 24]] for d in range(7)],
        ),
        "length": (
            ["from_minutes", "to_minutes", "rides"],
            [[2 * i, 2 * i + 2, v] for i, v in enumerate(D["minutes"])],
        ),
        "hill": (
            "bike rise_from_percent rise_to_percent extra_time_percent likely_from likely_to pairs_of_stands".split(),
            [[k, a, b, *tidy([[v, lo, hi]])[0], n] for k, q in D["hill"].items() for a, b, v, n, lo, hi in q],
        ),
        "hundred": (
            [
                "ride",
                "from",
                "to",
                "minutes",
                "minutes_that_the_way_needs",
                "metres_ridden",
                "metres_of_the_likely_way",
            ],
            [
                [i + 1, name[q["o"]], name[q["d"]], *rounded([q["s"] / 60, q["need"] / 60]), q["m"], q["direct"]]
                for i, q in enumerate(D["hundred"])
            ],
        ),
        "stands": closer.stand_table(m.stands, D),
        "find": closer.stand_table(m.stands, D),
        "tide": closer.tide_table(name, D),
        "kinds": forecasts.kinds_table(D, m.stands),
        "looks": forecasts.looks_table(m.result("knowledge_tartu")),
        "graphs": forecasts.graphs_table(m.result("graphs_tartu")),
        "trips": (["stand", "other_stand", "rides_both_ways"], [[name[a], name[b], n] for a, b, n in D["pairs"]]),
        "calm": (
            ["part_of_the_way_percent", "real_rides", "shortest_ways"],
            [
                [word, round(taste[k], 1), round(taste[k + "_short"], 1)]
                for word, k in (("on cycle paths", "bike_share"), ("on main roads", "main_share"))
            ],
        ),
        "night": (
            ["time", "bikes_arriving_in_15_minutes", "bikes_leaving"],
            [
                [clock(15 * HOUR + 900 * i), a, b]
                for i, (a, b) in enumerate(zip(D["night"]["came"], D["night"]["left"]))
            ],
        ),
        "way": (
            ["method", "part_of_the_real_way_percent", "nearly_all_of_it_percent_of_rides"],
            [[k, round(v["overlap"], 1), round(v["nearly_all"], 1)] for k, v in r["ladder"].items()],
        ),
        "end": (
            ["part_of_the_ride_seen_percent", "right_on_first_guess_percent", "among_three", "typical_error_m"],
            [[int(q["after"]), *rounded([q["top1"], q["top3"]]), round(q["error_m"])] for q in r["heading"]],
        ),
        "tomorrow": (
            ["method", "explained_percent", "average_miss_bikes", "whole_city_miss_percent"],
            [score(k, v) for k, v in here.items()]
            + [
                score(f"{k}, 24 days of local rides", v) for k, v in last.items() if k.startswith(("borrowed", "tuned"))
            ],
        ),
    }


def main(work, context, results, out):
    m, D, F = Month(work, context, results), {}, {}
    tracks = Tracks(m)
    for part in (stands, street_map, when, friday, rides, in_no_hurry, bikes, guesses, machine, closer_look):
        part(m, D, F)
    for part in (hundred, night):
        part(m, tracks, D, F)
    write("tartu", D, F, out, tables(m, D))


if __name__ == "__main__":
    main(*sys.argv[1:5])
