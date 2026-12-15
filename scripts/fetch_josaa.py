"""Download one year + round of JoSAA opening/closing ranks from the official archive to a CSV.

Usage:  python scripts/fetch_josaa.py 2025 6 data/raw/raw_2025_r6.csv

The archive is an ASP.NET WebForms page: each dropdown change is a POST ("postback")
that must send back the hidden __VIEWSTATE / __EVENTVALIDATION fields from the page
it got last. So we replay what a browser does: choose each dropdown in order, then
press Submit, then read the results table.
"""
import csv
import html
import re
import sys

import requests

URL = "https://josaa.admissions.nic.in/applicant/seatmatrix/openingclosingrankarchieve.aspx"
P = "ctl00$ContentPlaceHolder1$"  # prefix ASP.NET puts on every form field name on this page


def hidden_fields(page):
    """The server's hidden state fields (__VIEWSTATE etc.) from the last page we received."""
    return dict(re.findall(r'<input type="hidden" name="(__[A-Z]+)" id="[^"]*" value="([^"]*)"', page))


def fetch(year, rnd):
    s = requests.Session()  # keeps cookies between requests, like one browser tab
    s.headers["User-Agent"] = "Mozilla/5.0 (rank-compass educational project)"
    page = s.get(URL, timeout=60).text
    form = {}
    # Each dropdown fills the next one, so the order matters. "ALL" gets every seat in one table.
    for field, value in [("ddlYear", year), ("ddlroundno", rnd), ("ddlInstype", "ALL"),
                         ("ddlInstitute", "ALL"), ("ddlBranch", "ALL"), ("ddlSeatType", "ALL")]:
        form[P + field] = value
        data = hidden_fields(page) | form | {"__EVENTTARGET": P + field, "__EVENTARGUMENT": ""}
        page = s.post(URL, data=data, timeout=180).text
    data = hidden_fields(page) | form | {"__EVENTTARGET": "", "__EVENTARGUMENT": "", P + "btnSubmit": "Submit"}
    page = s.post(URL, data=data, timeout=300).text

    table = re.search(r'<table[^>]*id="ctl00_ContentPlaceHolder1_GridView1".*?</table>', page, re.S)
    if not table:
        raise SystemExit(f"No results table for year {year} round {rnd}. Does that round exist?")
    rows = []
    for tr in re.findall(r"<tr.*?</tr>", table.group(0), re.S):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)
        rows.append([html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cells])
    return rows


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    year, rnd, out = sys.argv[1:]
    rows = fetch(year, rnd)
    with open(out, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    print(f"{out}: {len(rows) - 1} rows, columns {rows[0]}")
