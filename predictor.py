"""The prediction logic. No web code here, so it can be tested on its own.

The one idea: JoSAA publishes, for every seat, the rank of the LAST person admitted
(the closing rank). If your rank is at or below that number, a student like you
got that seat that year. We check that across several past years to see how
stable it is.
"""
import os
from dataclasses import dataclass, field

import pandas as pd

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cutoffs.csv")

CATEGORIES = ["OPEN", "EWS", "OBC-NCL", "SC", "ST"]

# Home state of each institute that has a Home State (HS) quota in JoSAA.
# shortcut: one state per institute; a few NITs' HS quota covers several states/UTs. Check the JoSAA business rules before relying on HS results.
INSTITUTE_STATE = {
    "Assam University, Silchar": "Assam",
    "Birla Institute of Technology, Deoghar Off-Campus": "Jharkhand",
    "Birla Institute of Technology, Mesra, Ranchi": "Jharkhand",
    "Birla Institute of Technology, Patna Off-Campus": "Bihar",
    "Dr. B R Ambedkar National Institute of Technology, Jalandhar": "Punjab",
    "Ghani Khan Choudhary Institute of Engineering and Technology, Malda, West Bengal": "West Bengal",
    "Indian Institute of Engineering Science and Technology, Shibpur": "West Bengal",
    "Institute of Chemical Technology, Mumbai: Indian Oil Odisha Campus, Bhubaneswar": "Odisha",
    "Islamic University of Science and Technology Kashmir": "Jammu and Kashmir",
    "Malaviya National Institute of Technology Jaipur": "Rajasthan",
    "Maulana Azad National Institute of Technology Bhopal": "Madhya Pradesh",
    "Motilal Nehru National Institute of Technology Allahabad": "Uttar Pradesh",
    "National Institute of Technology Agartala": "Tripura",
    "National Institute of Technology Arunachal Pradesh": "Arunachal Pradesh",
    "National Institute of Technology Calicut": "Kerala",
    "National Institute of Technology Delhi": "Delhi",
    "National Institute of Technology Durgapur": "West Bengal",
    "National Institute of Technology Goa": "Goa",
    "National Institute of Technology Hamirpur": "Himachal Pradesh",
    "National Institute of Technology Karnataka, Surathkal": "Karnataka",
    "National Institute of Technology Meghalaya": "Meghalaya",
    "National Institute of Technology Nagaland": "Nagaland",
    "National Institute of Technology Patna": "Bihar",
    "National Institute of Technology Puducherry": "Puducherry",
    "National Institute of Technology Raipur": "Chhattisgarh",
    "National Institute of Technology Sikkim": "Sikkim",
    "National Institute of Technology, Andhra Pradesh": "Andhra Pradesh",
    "National Institute of Technology, Jamshedpur": "Jharkhand",
    "National Institute of Technology, Kurukshetra": "Haryana",
    "National Institute of Technology, Manipur": "Manipur",
    "National Institute of Technology, Mizoram": "Mizoram",
    "National Institute of Technology, Rourkela": "Odisha",
    "National Institute of Technology, Silchar": "Assam",
    "National Institute of Technology, Srinagar": "Jammu and Kashmir",
    "National Institute of Technology, Tiruchirappalli": "Tamil Nadu",
    "National Institute of Technology, Uttarakhand": "Uttarakhand",
    "National Institute of Technology, Warangal": "Telangana",
    "Puducherry Technological University, Puducherry": "Puducherry",
    "Punjab Engineering College, Chandigarh": "Chandigarh",
    "Sardar Vallabhbhai National Institute of Technology, Surat": "Gujarat",
    "Visvesvaraya National Institute of Technology, Nagpur": "Maharashtra",
}
# Special state quotas: quota code -> the state whose residents can use it.
SPECIAL_QUOTA_STATE = {"JK": "Jammu and Kashmir", "LA": "Ladakh", "GO": "Goa"}

STATES = sorted(set(INSTITUTE_STATE.values()) | set(SPECIAL_QUOTA_STATE.values()) | {
    "Bihar", "Dadra and Nagar Haveli and Daman and Diu", "Lakshadweep",
    "Andaman and Nicobar Islands", "Other / Outside India"})


@dataclass
class Student:
    category: str = "OPEN"          # one of CATEGORIES
    female: bool = False
    pwd: bool = False
    state: str = ""
    main_crl: int | None = None      # JEE Main Common Rank List rank
    main_cat: int | None = None      # JEE Main category rank (not needed for OPEN)
    main_pwd: int | None = None      # JEE Main PwD rank in your category
    adv_crl: int | None = None       # JEE Advanced CRL rank (None = not qualified)
    adv_cat: int | None = None
    adv_pwd: int | None = None

    def validate(self):
        errors = []
        if self.category not in CATEGORIES:
            errors.append(f"category must be one of {CATEGORIES}")
        ranks = [self.main_crl, self.main_cat, self.main_pwd, self.adv_crl, self.adv_cat, self.adv_pwd]
        if any(r is not None and (not isinstance(r, int) or r < 1 or r > 2_000_000) for r in ranks):
            errors.append("ranks must be whole numbers between 1 and 20,00,000")
        if self.main_crl is None and self.adv_crl is None and self.main_cat is None and self.adv_cat is None:
            errors.append("enter at least one JEE Main or JEE Advanced rank")
        return errors


def load(path=DATA):
    return pd.read_csv(path)


def eligible_rows(df, s: Student):
    """Return the rows (seats) this student may compete for, each with the student's
    rank that JoSAA would compare against that seat's closing rank."""
    df = df.copy()
    if not s.female:
        df = df[df.gender == "Neutral"]

    # Quota: AI is open to all; HS only for residents of the institute's state;
    # OS only for everyone else; JK/LA/GO only for residents of that state/UT.
    inst_state = df.institute.map(INSTITUTE_STATE)
    home = inst_state == s.state
    q = df.quota
    special_ok = q.map(SPECIAL_QUOTA_STATE) == s.state
    df = df[(q == "AI") | ((q == "HS") & home) | ((q == "OS") & ~home) | special_ok]

    # Seat type -> which of the student's ranks applies.
    is_iit = df.inst_type == "IIT"
    def pick(crl, cat, pwd):
        out = pd.Series(pd.NA, index=df.index, dtype="Int64")
        st = df.seat_type
        if crl is not None:
            out[st == "OPEN"] = crl
        if s.category != "OPEN" and cat is not None:
            out[st == s.category] = cat
        # shortcut: a reserved-category PwD student can also use OPEN (PwD) with a CRL-PwD rank; we don't ask for it, so those seats are skipped (results err on the cautious side).
        if s.pwd and pwd is not None:
            out[st == f"{s.category} (PwD)"] = pwd
        return out
    main = pick(s.main_crl, s.main_cat, s.main_pwd)
    adv = pick(s.adv_crl, s.adv_cat, s.adv_pwd)
    df["your_rank"] = adv.where(is_iit, main)
    return df.dropna(subset=["your_rank"]).astype({"your_rank": int})


def chance(your_rank, latest_close, past_closes):
    """Label how likely a seat is, using the latest year plus earlier years.

    Safe:   within 85% of the latest closing rank AND enough in every year we have.
    Likely: at or below the latest closing rank.
    Reach:  up to 15% above the latest closing rank, or it would have worked in some earlier year.
    None:   out of range.
    """
    ok_years = sum(your_rank <= c for c in past_closes)
    if your_rank <= 0.85 * latest_close and ok_years == len(past_closes):
        return "Safe"
    if your_rank <= latest_close:
        return "Likely"
    if your_rank <= 1.15 * latest_close or ok_years > 0:
        return "Reach"
    return None


def predict(df, s: Student, final_round_only=True, inst_types=None, branch_query=""):
    rows = eligible_rows(df, s)
    key = ["inst_type", "institute", "branch", "degree", "quota", "seat_type", "gender"]
    # Round 1 closing rank of the latest year, if we have it: tells you whether the seat
    # is likely in the first allotment or only after others leave in later rounds.
    r1 = rows[(rows.year == rows.year.max()) & (rows["round"] == 1)]
    round1 = {tuple(t[:-1]): int(t[-1]) for t in r1[key + ["closing"]].itertuples(index=False)}
    if final_round_only:
        last_round = rows.groupby("year")["round"].transform("max")
        rows = rows[rows["round"] == last_round]
    if inst_types:
        rows = rows[rows.inst_type.isin(inst_types)]
    if branch_query:
        rows = rows[rows.branch.str.contains(branch_query, case=False, regex=False)]
    if rows.empty:
        return []

    # One row per seat in the latest year, and a seats x years table of closing ranks.
    latest_year = rows.year.max()
    latest = rows[rows.year == latest_year].set_index(key)[["opening", "closing", "your_rank"]]
    hist = rows.pivot_table(index=key, columns="year", values="closing").reindex(latest.index)
    # Same rule as chance(), done for all seats at once (pandas is much faster than a Python loop).
    ok_all = hist.ge(latest.your_rank, axis=0).sum(axis=1) == hist.notna().sum(axis=1)
    ok_any = hist.ge(latest.your_rank, axis=0).any(axis=1)
    r, c = latest.your_rank, latest.closing
    label = pd.Series(None, index=latest.index, dtype=object)
    label[ok_any | (r <= 1.15 * c)] = "Reach"
    label[r <= c] = "Likely"
    label[(r <= 0.85 * c) & ok_all] = "Safe"
    keep = label.notna()
    results = []
    for k, row, lab, h in zip(latest.index[keep], latest[keep].itertuples(index=False), label[keep], hist[keep].itertuples(index=False)):
        history = {int(y): int(v) for y, v in zip(hist.columns, h) if pd.notna(v)}
        results.append(dict(zip(key, k)) | {
            "chance": lab, "your_rank": int(row.your_rank), "closing": int(row.closing),
            "opening": int(row.opening), "history": history,
            "round1": round1.get(k),
        })
    # Most competitive seats first (lowest closing rank), so the best options lead.
    results.sort(key=lambda r: r["closing"])
    return results


def trend(df, institute, branch, quota=None, seat_type="OPEN", gender="Neutral"):
    """Closing rank by year and round for one program, for the 'what rank do I need' view."""
    g = df[(df.institute == institute) & (df.branch == branch) & (df.seat_type == seat_type) & (df.gender == gender)]
    if quota:
        g = g[g.quota == quota]
    return g.sort_values(["quota", "year", "round"])[["quota", "year", "round", "opening", "closing"]].to_dict("records")
