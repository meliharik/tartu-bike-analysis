"""Turn the raw Tartu files into clean trips and GPS traces.

The workbook in data/ holds every unlock of July 2019. Version 1 of this project read it as a
column description and only used the four GPS days, so weekends were missing. They are here now.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from bikelab import trips as T

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "work"
UNKNOWN = ["Undetermined", "-- Määramata --"]
NOT_PUBLIC = ["Töökoda", "Warehouse", "SPARK Demo"]  # workshop, storage, demo rack

MEMBER = {
    "free membership (with bus card)": "bus card",
    "3-month free membership": "free trial",
    "3 month free membership": "free trial",
    "1 month free membership": "free trial",
    "1-month free membership": "free trial",
    "1 day membership": "day",
    "1 week membership": "week",
    "1 year membership": "year",
    "technician": "technician",
}


def read_month():
    x = pd.read_excel(ROOT / "data" / "Smart Bike Tartu_july 2019.xlsx", sheet_name=1)
    x.columns = ["d0", "t0", "d1", "t1", "member", "km", "min", "bike", "kind", "cost", "start", "end"]
    rows = len(x)
    good = x["t0"].astype(str).str.match(r"^\d\d:\d\d:\d\d(\+00)?$") & x["member"].notna()
    x = x[good].copy()
    for a, b, c in (("d0", "t0", "begin"), ("d1", "t1", "finish")):
        x[c] = pd.to_datetime(x[a].astype(str).str[:10] + " " + x[b].astype(str).str[:8], errors="coerce")
    x["member"] = x["member"].str.strip().str.lower().map(MEMBER)
    x["bike"] = x["bike"].astype(int)
    x["km"] = pd.to_numeric(x["km"], errors="coerce").fillna(0)
    x["dur"] = (x["finish"] - x["begin"]).dt.total_seconds()
    return x.sort_values(["bike", "begin"], kind="stable").reset_index(drop=True), rows


def repair_unknown_starts(x):
    """A bike starts where it last stopped. That holds for 99.5 percent of rider trips with a known start."""
    seen = x["end"].where(~x["end"].isin(UNKNOWN))
    last = seen.groupby(x["bike"]).ffill().groupby(x["bike"]).shift()
    known = ~x["start"].isin(UNKNOWN) & last.notna() & (x["member"] != "technician")
    agree = float((last[known] == x.loc[known, "start"]).mean())
    miss = x["start"].isin(UNKNOWN) & last.notna()
    x["repaired"] = miss
    x.loc[miss, "start"] = last[miss]
    return x, agree, int(miss.sum())


def read_gps():
    files = sorted((ROOT / "data").glob("locations_*.csv"))
    g = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    g["t"] = (
        pd.to_datetime(g["coord_date"] + " " + g["coord_time"].str[:8], errors="coerce") - pd.Timestamp(0)
    ) // pd.Timedelta(seconds=1)
    r = pd.concat([pd.read_csv(f) for f in sorted((ROOT / "data").glob("routes_*.csv"))], ignore_index=True)
    r["begin"] = pd.to_datetime(r["unlockedat"] + " " + r["unlockedattime"].str[:8])
    return g[["route_code", "latitude", "longitude", "t"]], r[["route_code", "cyclenumber", "begin"]]


def main():
    x, rows = read_month()
    x, agree, repaired = repair_unknown_starts(x)
    crew = x[x["member"] == "technician"]
    r = x[(x["member"] != "technician")].copy()
    report = {
        "rows in workbook": rows,
        "technician records": int(len(crew)),
        "unknown starts repaired from the last stop": repaired,
        "agreement where start is known": round(agree, 4),
    }
    false_start = (r["dur"] < 60) & (r["km"] < 0.1)
    report["false starts under one minute"] = int(false_start.sum())
    public = ~r["start"].isin(UNKNOWN + NOT_PUBLIC) & ~r["end"].isin(UNKNOWN + NOT_PUBLIC)
    long = r["dur"] > 3 * 3600
    report["not at a public station"] = int((~public & ~false_start).sum())
    report["longer than three hours"] = int((long & public & ~false_start).sum())
    clean = r[~false_start & public & ~long & r["dur"].notna()].copy()
    report["trips kept"] = int(len(clean))

    gps, routes = read_gps()
    key = routes.merge(
        clean[["begin", "bike", "start", "end"]].reset_index(),
        left_on=["begin", "cyclenumber"],
        right_on=["begin", "bike"],
        how="inner",
    ).drop_duplicates("route_code")
    g = gps[gps["route_code"].isin(key["route_code"])]
    first, last = g.groupby("route_code").first(), g.groupby("route_code").last()
    ends = pd.concat(
        [
            key.set_index("route_code")["start"].to_frame("id").join(first[["latitude", "longitude"]]),
            key.set_index("route_code")["end"].to_frame("id").join(last[["latitude", "longitude"]]),
        ]
    )
    st = ends.groupby("id")[["latitude", "longitude"]].median().rename(columns={"latitude": "lat", "longitude": "lon"})
    names = sorted(set(clean["start"]) | set(clean["end"]))
    st = st.reindex(names)
    report["stations without a position"] = [n for n in names if np.isnan(st.loc[n, "lat"])]
    st = st.dropna()
    clean = clean[clean["start"].isin(st.index) & clean["end"].isin(st.index)]
    st["name"] = st.index
    st.insert(0, "sid", range(len(st)))
    idx = st["sid"].to_dict()
    clean = clean.sort_values("begin")
    t = ((clean["begin"] - pd.Timestamp(0)) // pd.Timedelta(seconds=1)).to_numpy("int64")
    trips = pd.DataFrame(
        {
            "t": t,
            "utc": np.asarray(T.local_to_utc(t, "Europe/Tallinn")),
            "dur": clean["dur"].astype("int32"),
            "o": clean["start"].map(idx).astype("int16"),
            "d": clean["end"].map(idx).astype("int16"),
            "dist": (clean["km"] * 1000).round().astype("int32"),
            "bike": clean["bike"].astype("int32"),
            "kind": clean["kind"].map({"Pedelec": "electric", "Bike": "regular"}).fillna("unknown"),
            "member": clean["member"],
        }
    ).reset_index(drop=True)
    T.save(trips, st.reset_index(), OUT, report)
    row = pd.Series(np.arange(len(clean)), index=clean.index)
    key["trip"] = key["index"].map(row)
    key = key.dropna(subset=["trip"])
    g = g.merge(key[["route_code", "trip"]], on="route_code")
    g["trip"] = g["trip"].astype("int32")
    g.sort_values(["trip", "t"], kind="stable")[["trip", "t", "latitude", "longitude"]].rename(
        columns={"latitude": "lat", "longitude": "lon"}
    ).to_parquet(OUT / "gps.parquet", index=False)
    crew[["begin", "finish", "bike", "start", "end"]].to_parquet(OUT / "crew.parquet", index=False)
    full = x[["begin", "finish", "bike", "start", "end", "member", "dur", "km", "kind", "repaired"]]
    full.to_parquet(OUT / "all_records.parquet", index=False)
    print(report)
    print(len(trips), "trips,", len(st), "stations,", g["trip"].nunique(), "trips with GPS")


if __name__ == "__main__":
    main()
