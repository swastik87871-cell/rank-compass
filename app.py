"""Rank Compass web app: a thin Flask layer over predictor.py."""
from flask import Flask, jsonify, render_template, request

import predictor as P

app = Flask(__name__)
DF = P.load()
META = {
    "years": sorted(int(y) for y in DF.year.unique()),
    "states": P.STATES,
    "categories": P.CATEGORIES,
    "inst_types": ["IIT", "NIT", "IIIT", "GFTI"],
    "institutes": sorted(DF.institute.unique()),
}


def _int(v):
    """Turn a form value into a positive int, or None when blank. Raises ValueError on junk."""
    if v is None or str(v).strip() == "":
        return None
    n = int(str(v).replace(",", "").strip())
    if n < 1:
        raise ValueError
    return n


@app.get("/")
def index():
    return render_template("index.html", meta=META)


@app.get("/api/meta")
def meta():
    return jsonify(META)


@app.post("/api/predict")
def api_predict():
    d = request.get_json(silent=True) or {}
    try:
        s = P.Student(
            category=d.get("category", "OPEN"), female=bool(d.get("female")), pwd=bool(d.get("pwd")),
            state=d.get("state", ""),
            main_crl=_int(d.get("main_crl")), main_cat=_int(d.get("main_cat")), main_pwd=_int(d.get("main_pwd")),
            adv_crl=_int(d.get("adv_crl")), adv_cat=_int(d.get("adv_cat")), adv_pwd=_int(d.get("adv_pwd")),
        )
    except (ValueError, TypeError):
        return jsonify(error="ranks must be whole numbers"), 400
    errors = s.validate()
    if s.state and s.state not in P.STATES:
        errors.append("unknown state")
    if errors:
        return jsonify(error="; ".join(errors)), 400
    types = [t for t in d.get("inst_types", []) if t in META["inst_types"]]
    results = P.predict(DF, s, inst_types=types or None, branch_query=str(d.get("branch", ""))[:60])
    return jsonify(count=len(results), results=results[:1500], years=META["years"])


@app.get("/api/programs")
def programs():
    inst = request.args.get("institute", "")
    branches = sorted(DF[DF.institute == inst].branch.unique())
    return jsonify(branches=branches)


@app.get("/api/trend")
def api_trend():
    a = request.args
    rows = P.trend(DF, a.get("institute", ""), a.get("branch", ""),
                   seat_type=a.get("seat_type", "OPEN"), gender=a.get("gender", "Neutral"))
    return jsonify(rows=rows)


if __name__ == "__main__":
    app.run(debug=True)
