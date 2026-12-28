"""Where Tartu rides, and where the shortest path would have sent it: one weight of each kind per street."""

import json
import pickle
import sys
from pathlib import Path

import numpy as np

from bikelab.exposure import encode, simplify
from routes import World


def runs(W, a, b, least=6):
    """Join neighbouring street pieces of one way while their counts stay similar, to keep the file small."""
    st = W.st
    order = np.lexsort((np.arange(len(st.way)), st.way))
    out, cur = [], None
    for e in order:
        if max(a[e], b[e]) < least:
            cur = None
            continue
        same = (
            cur
            and cur["way"] == st.way[e]
            and cur["nodes"][-1] == st.u[e]
            and abs(a[e] - cur["a"]) <= 0.15 * max(20, cur["a"])
            and abs(b[e] - cur["b"]) <= 0.15 * max(20, cur["b"])
        )
        if same:
            cur["nodes"].append(int(st.v[e]))
        else:
            cur = {"way": st.way[e], "nodes": [int(st.u[e]), int(st.v[e])], "a": float(a[e]), "b": float(b[e])}
            out.append(cur)
    return out


def main(data, ctx, out):
    W = World(data, ctx)
    sp = pickle.loads((data / "cache_shortest.pkl").read_bytes())
    a, b = np.zeros(len(W.st.length)), np.zeros(len(W.st.length))
    for i in range(len(W.tid)):
        np.add.at(a, W.edges(i), 1)
        np.add.at(b, W.edge(sp[i][:-1], sp[i][1:])[0], 1)
    rows = runs(W, a, b)
    lines = [encode(W.st.xy[r["nodes"]][simplify(W.st.xy[r["nodes"]], 5.0)]) for r in rows]
    (out / "streets.json").write_text(
        json.dumps(
            {
                "rides": len(W.tid),
                "lines": lines,
                "ridden": [int(r["a"]) for r in rows],
                "shortest": [int(r["b"]) for r in rows],
            },
            separators=(",", ":"),
        )
    )
    print(len(rows), "pieces,", (out / "streets.json").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
