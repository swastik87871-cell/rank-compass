"""Build a static copy of the site in site/ for free hosting (GitHub Pages).

Same page and same JavaScript; static/engine.js runs the rules in the browser
using data.json, in place of the Flask API.
"""
import json
import os
import shutil
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import predictor as P  # noqa: E402
from app import app  # noqa: E402

OUT = os.path.join(ROOT, "site")


def compact_data(df):
    """Columnar JSON: names stored once in lists, rows store their index. About 5x smaller than CSV-as-JSON."""
    lists = {c: sorted(df[c].unique()) for c in ["institute", "branch", "degree", "quota", "seat_type"]}
    idx = {c: {v: i for i, v in enumerate(vals)} for c, vals in lists.items()}
    inst_type = df.drop_duplicates("institute").set_index("institute").inst_type
    rows = [[int(r.year), int(r.round), idx["institute"][r.institute], idx["branch"][r.branch], idx["degree"][r.degree],
             idx["quota"][r.quota], idx["seat_type"][r.seat_type], int(r.gender == "Female-only"), int(r.opening), int(r.closing)]
            for r in df.itertuples(index=False)]
    return {
        "years": sorted(int(y) for y in df.year.unique()),
        "institutes": lists["institute"], "inst_types": [inst_type[i] for i in lists["institute"]],
        "branches": lists["branch"], "degrees": lists["degree"], "quotas": lists["quota"], "seat_types": lists["seat_type"],
        "inst_state": P.INSTITUTE_STATE, "special_quota_state": P.SPECIAL_QUOTA_STATE,
        "states": P.STATES, "categories": P.CATEGORIES, "rows": rows,
    }


def build():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(OUT, "static"))
    html = app.test_client().get("/").get_data(as_text=True)
    app_js = '<script src="static/app.js"></script>'
    html = html.replace("/static/", "static/")
    assert app_js in html
    html = html.replace(app_js, '<script src="static/engine.js"></script>\n' + app_js)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(OUT, "data.json"), "w", encoding="utf-8") as f:
        json.dump(compact_data(P.load()), f, separators=(",", ":"))
    print("built", OUT, f"data.json = {os.path.getsize(os.path.join(OUT, 'data.json')) / 1e6:.1f} MB")


if __name__ == "__main__":
    build()
