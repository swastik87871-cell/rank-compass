"""Clean the raw JoSAA CSVs in data/raw/ into one tidy file: data/cutoffs.csv.

Raw files are named raw_<year>_r<round>.csv, exactly as scripts/fetch_josaa.py saved them.
"""
import glob
import os
import re

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw")
OUT = os.path.join(HERE, "..", "data", "cutoffs.csv")


def institute_type(name):
    if name.startswith("Indian Institute of Technology"):
        return "IIT"
    if "indian institute of information technology" in name.lower():
        return "IIIT"
    if "National Institute of Technology" in name:
        return "NIT"
    return "GFTI"


def parse_program(p):
    """'Computer Science and Engineering (4 Years, Bachelor of Technology)' -> (branch, '4 Years, Bachelor of Technology')"""
    m = re.match(r"^(.*?)\s*\((\d Years?),\s*(.*)\)\s*$", p)
    if not m:
        return p, ""
    return m.group(1).strip(), f"{m.group(2)}, {m.group(3)}"


def load_one(path):
    year, rnd = map(int, re.search(r"raw_(\d{4})_r(\d+)\.csv$", path).groups())
    df = pd.read_csv(path, dtype=str).dropna(subset=["Institute", "Closing Rank"])
    df = df.rename(columns={
        "Institute": "institute", "Academic Program Name": "program", "Quota": "quota",
        "Seat Type": "seat_type", "Gender": "gender", "Opening Rank": "opening", "Closing Rank": "closing",
    })
    df["institute"] = df["institute"].str.replace(r"\s+", " ", regex=True).str.strip()
    df["program"] = df["program"].str.replace(r"\s+", " ", regex=True).str.strip()
    # Ranks ending in "P" belong to the preparatory-course list, a different list. We drop them.
    df["prep"] = df["closing"].str.endswith("P") | df["opening"].str.endswith("P")
    df = df[~df["prep"]].drop(columns="prep")
    df["opening"] = pd.to_numeric(df["opening"], errors="coerce")
    df["closing"] = pd.to_numeric(df["closing"], errors="coerce")
    df = df.dropna(subset=["closing"])
    df["gender"] = df["gender"].map(lambda g: "Female-only" if g.startswith("Female") else "Neutral")
    df["year"], df["round"] = year, rnd
    return df


def build():
    files = sorted(glob.glob(os.path.join(RAW, "raw_*_r*.csv")))
    if not files:
        raise SystemExit(f"No raw files in {RAW}. Run scripts/fetch_josaa.py first.")
    df = pd.concat([load_one(f) for f in files], ignore_index=True)
    df["inst_type"] = df["institute"].map(institute_type)
    parsed = df["program"].map(parse_program)
    df["branch"] = parsed.str[0]
    df["degree"] = parsed.str[1]
    # B.Arch / B.Planning seats are filled from JEE Main Paper 2 ranks, a different rank list.
    df = df[~df["degree"].str.contains("Architecture|Planning")]
    df[["opening", "closing"]] = df[["opening", "closing"]].astype(int)
    cols = ["year", "round", "inst_type", "institute", "branch", "degree", "quota",
            "seat_type", "gender", "opening", "closing"]
    df = df[cols].sort_values(cols[:9]).reset_index(drop=True)
    df.to_csv(OUT, index=False)
    print(f"wrote {OUT}: {len(df)} rows from {len(files)} files")
    return df


if __name__ == "__main__":
    build()
