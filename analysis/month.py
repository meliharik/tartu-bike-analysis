"""Small extracts for the page: the days of July with their weather, and the stand that existed for one concert.

python analysis/month.py work context results
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from bikelab import context as C, trips as T
from bikelab.util import day_number

HALF_HOUR = 1800
NAME = "Metallica parkla"  # the car park beside the airfield where Metallica played on 18 July 2019


def days(trips, weather):
    a, b = day_number("2019-07-01"), day_number("2019-07-31")
    w = (
        weather[weather["day"].between(a, b) & weather["hour"].between(6, 22)]
        .groupby("day")
        .agg(temp=("temp", "mean"), rain=("rain", "sum"))
    )
    n = trips.groupby(["day", "kind"]).size().unstack(fill_value=0)
    return [
        {
            "date": str(pd.Timestamp(d, unit="D").date()),
            "electric": int(n.loc[d, "electric"]),
            "regular": int(n.loc[d, "regular"]),
            "temp": round(float(w.loc[d, "temp"]), 1),
            "rain": round(float(w.loc[d, "rain"]), 1),
        }
        for d in range(a, b + 1)
    ]


def concert(trips, stations):
    """Arrivals and departures every half hour, for the day of the concert and the morning after."""
    k = int(np.flatnonzero(stations["name"] == NAME)[0])
    start = day_number("2019-07-18") * 86400
    end = trips["t"] + trips["dur"]
    count = lambda s: np.bincount(((s - start) // HALF_HOUR).astype(int), minlength=72)
    inside = lambda s: (s >= start) & (s < start + 72 * HALF_HOUR)
    came = end[(trips["d"] == k) & inside(end)]
    left = trips.loc[(trips["o"] == k) & inside(trips["t"]), "t"]
    return {
        "arrive": count(came).tolist(),
        "leave": count(left).tolist(),
        "arrivals": int(len(came)),
        "departures": int(len(left)),
    }


def gps(folder):
    g = pd.read_parquet(folder / "gps.parquet")
    step = g.groupby("trip")["t"].diff().dropna()
    return {"gps_rides": int(g["trip"].nunique()), "gps_points": int(len(g)), "gps_seconds": float(step.median())}


def main(data, ctx, out):
    trips, stations = T.load(data / "tartu")
    usual = [
        np.bincount(trips.loc[trips["day"] == day_number(d), "hour"], minlength=24)
        for d in ("2019-07-04", "2019-07-11", "2019-07-25")
    ]
    res = {
        "days": days(trips, C.hourly_weather(ctx, "tartu")),
        "concert": concert(trips, stations),
        "hour": {
            "concert": np.bincount(trips.loc[trips["day"] == day_number("2019-07-18"), "hour"], minlength=24).tolist(),
            "usual": np.mean(usual, 0).round(1).tolist(),
        },
        "members": trips["member"].value_counts().to_dict(),
        "bikes": int(trips["bike"].nunique()),
        "kind_bikes": trips.groupby("kind")["bike"].nunique().to_dict(),
        "per_bike": float(len(trips) / trips["bike"].nunique() / 31),
        **gps(data / "tartu"),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "tartu_more.json").write_text(json.dumps(res, ensure_ascii=False))
    print(res["concert"]["arrivals"], "bikes came to the concert,", res["concert"]["departures"], "left")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
