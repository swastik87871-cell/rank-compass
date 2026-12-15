"""Backtest: are the Safe / Likely / Reach labels honest?

Pretend it's before counselling in TEST_YEAR. For every seat, label hypothetical ranks
using only earlier years' final-round closing ranks, then check against what really
happened in TEST_YEAR. A good "Safe" label should almost always have got the seat.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import predictor as P  # noqa: E402

KEY = ["institute", "branch", "degree", "quota", "seat_type", "gender"]
# Test ranks as a fraction of the seat's latest known closing rank: 50% (much better) to 130% (worse).
RATIOS = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2, 1.3]


def backtest(df, test_year):
    final = df[df["round"] == df.groupby("year")["round"].transform("max")]
    wide = final.pivot_table(index=KEY, columns="year", values="closing")
    past_years = [y for y in wide.columns if y < test_year]
    wide = wide.dropna(subset=[past_years[-1], test_year])  # seat must exist last year and this year
    rows = []
    for _, r in wide.iterrows():
        latest = r[past_years[-1]]
        history = [r[y] for y in past_years if pd.notna(r[y])]
        for ratio in RATIOS:
            rank = max(1, round(latest * ratio))
            label = P.chance(rank, latest, history)
            if label:
                rows.append((label, rank <= r[test_year]))
    out = pd.DataFrame(rows, columns=["label", "got_seat"])
    return out.groupby("label")["got_seat"].agg(cases="size", hit_rate="mean").reindex(["Safe", "Likely", "Reach"])


if __name__ == "__main__":
    df = P.load()
    for year in sorted(df.year.unique())[1:]:
        res = backtest(df, year)
        print(f"\nPredict {year} using only earlier years:")
        print((res.assign(hit_rate=lambda x: (x.hit_rate * 100).round(1).astype(str) + "%")).to_string())
