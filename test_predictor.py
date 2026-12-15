import pandas as pd
import pytest

import predictor as P
from app import app


def rows(*specs):
    """Build a tiny fake cutoffs table. Each spec: (year, inst_type, institute, quota, seat_type, gender, closing)."""
    return pd.DataFrame([
        dict(year=y, round=6, inst_type=t, institute=i, branch="CSE", degree="4 Years, B.Tech",
             quota=q, seat_type=st, gender=g, opening=1, closing=c)
        for y, t, i, q, st, g, c in specs
    ])


NIT = "National Institute of Technology Calicut"  # home state Kerala


def test_chance_labels():
    assert P.chance(800, 1000, [1000, 1100]) == "Safe"
    assert P.chance(800, 1000, [700, 1000]) == "Likely"    # failed in an earlier year, so not Safe
    assert P.chance(1000, 1000, [1000]) == "Likely"        # equal to closing rank still gets in
    assert P.chance(1100, 1000, [1000]) == "Reach"
    assert P.chance(1300, 1000, [1400, 1000]) == "Reach"   # worked in an earlier year
    assert P.chance(1300, 1000, [1000]) is None


def test_home_state_vs_other_state():
    df = rows((2025, "NIT", NIT, "HS", "OPEN", "Neutral", 5000), (2025, "NIT", NIT, "OS", "OPEN", "Neutral", 2000))
    kerala = P.eligible_rows(df, P.Student(state="Kerala", main_crl=3000))
    assert list(kerala.quota) == ["HS"]
    other = P.eligible_rows(df, P.Student(state="Bihar", main_crl=3000))
    assert list(other.quota) == ["OS"]


def test_female_only_seats_need_female():
    df = rows((2025, "NIT", NIT, "AI", "OPEN", "Female-only", 5000))
    assert P.eligible_rows(df, P.Student(state="Bihar", main_crl=10)).empty
    assert len(P.eligible_rows(df, P.Student(state="Bihar", female=True, main_crl=10))) == 1


def test_category_rank_used_for_category_seats_and_crl_for_open():
    df = rows((2025, "NIT", NIT, "AI", "OPEN", "Neutral", 5000), (2025, "NIT", NIT, "AI", "SC", "Neutral", 900),
              (2025, "NIT", NIT, "AI", "ST", "Neutral", 900))
    r = P.eligible_rows(df, P.Student(category="SC", state="Bihar", main_crl=40000, main_cat=800))
    assert dict(zip(r.seat_type, r.your_rank)) == {"OPEN": 40000, "SC": 800}   # never ST


def test_iit_uses_advanced_rank_others_use_main():
    df = rows((2025, "IIT", "Indian Institute of Technology Bombay", "AI", "OPEN", "Neutral", 70),
              (2025, "NIT", NIT, "AI", "OPEN", "Neutral", 5000))
    r = P.eligible_rows(df, P.Student(state="Bihar", main_crl=3000, adv_crl=50))
    assert dict(zip(r.inst_type, r.your_rank)) == {"IIT": 50, "NIT": 3000}
    # No Advanced rank -> no IIT seats at all.
    assert set(P.eligible_rows(df, P.Student(state="Bihar", main_crl=3000)).inst_type) == {"NIT"}


def test_predict_uses_history_and_drops_out_of_range():
    df = rows((2024, "NIT", NIT, "AI", "OPEN", "Neutral", 3000), (2025, "NIT", NIT, "AI", "OPEN", "Neutral", 4000))
    [r] = P.predict(df, P.Student(state="Bihar", main_crl=3200))
    assert r["chance"] == "Likely" and r["history"] == {2024: 3000, 2025: 4000}
    assert P.predict(df, P.Student(state="Bihar", main_crl=9000)) == []


def test_round1_reported_and_final_round_used_for_chance():
    df = rows((2025, "NIT", NIT, "AI", "OPEN", "Neutral", 4000))
    r1 = df.assign(round=1, closing=2500)
    [r] = P.predict(pd.concat([df, r1]), P.Student(state="Bihar", main_crl=3000))
    assert r["closing"] == 4000 and r["round1"] == 2500


def test_results_sorted_most_competitive_first():
    df = rows((2025, "NIT", NIT, "AI", "OPEN", "Neutral", 9000), (2025, "NIT", "National Institute of Technology Patna", "AI", "OPEN", "Neutral", 5000))
    assert [r["closing"] for r in P.predict(df, P.Student(state="Bihar", main_crl=3000))] == [5000, 9000]


def test_validation():
    assert P.Student().validate()                               # no ranks at all
    assert P.Student(main_crl=0).validate()
    assert P.Student(category="GEN", main_crl=5).validate()
    assert P.Student(main_crl=5).validate() == []


def test_every_home_state_institute_is_mapped():
    df = P.load()
    hs = set(df[df.quota == "HS"].institute)
    assert hs <= set(P.INSTITUTE_STATE), hs - set(P.INSTITUTE_STATE)


@pytest.fixture
def client():
    return app.test_client()


def test_api_predict_real_data(client):
    r = client.post("/api/predict", json={"category": "OPEN", "state": "Kerala", "main_crl": "15,000"})
    assert r.status_code == 200
    j = r.get_json()
    assert j["count"] > 0 and all(x["inst_type"] != "IIT" for x in j["results"])


@pytest.mark.parametrize("body", [{"state": "Kerala"}, {"state": "Kerala", "main_crl": "abc"},
                                  {"state": "Kerala", "main_crl": "-5"}, {"state": "Mars", "main_crl": "5"}])
def test_api_rejects_bad_input(client, body):
    assert client.post("/api/predict", json=body).status_code == 400


def test_api_trend(client):
    r = client.get("/api/trend", query_string={"institute": NIT, "branch": "Computer Science and Engineering"})
    assert r.status_code == 200 and r.get_json()["rows"]


def test_static_engine_matches_python(tmp_path):
    """The GitHub Pages build runs static/engine.js in the browser. It must agree with predictor.py."""
    import json, random, shutil, subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    from scripts.export_static import compact_data
    data = tmp_path / "data.json"
    data.write_text(json.dumps(compact_data(P.load())))
    random.seed(7)
    cases = []
    for _ in range(25):
        cases.append({"category": random.choice(P.CATEGORIES), "state": random.choice(P.STATES),
                      "female": random.random() < .5, "pwd": random.random() < .3,
                      "main_crl": str(random.randint(1, 300000)), "main_cat": str(random.randint(1, 50000)),
                      "main_pwd": str(random.randint(1, 3000)), "adv_crl": random.choice(["", str(random.randint(1, 30000))]),
                      "adv_cat": str(random.randint(1, 6000)), "adv_pwd": str(random.randint(1, 500)),
                      "inst_types": random.choice([[], ["NIT"], ["IIT", "IIIT"]]), "branch": random.choice(["", "Computer", "civil"])})
    cases.append({"state": "Kerala", "main_crl": "abc"})
    script = ("const e=require(process.argv[1]);e.setData(require(process.argv[2]));"
              "const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(cases.map(c=>e.call('/api/predict',c))))")
    out = subprocess.run([node, "-e", script, str(__import__('pathlib').Path(P.__file__).parent / "static" / "engine.js"), str(data)],
                         input=json.dumps(cases), capture_output=True, text=True, check=True).stdout
    key = lambda r: (r["closing"], r["institute"], r["branch"], r["degree"], r["quota"], r["seat_type"], r["gender"])
    client = app.test_client()
    for case, js in zip(cases, json.loads(out)):
        py = client.post("/api/predict", json=case)
        assert js["ok"] == (py.status_code == 200), case
        if js["ok"]:
            pj = py.get_json()
            assert js["json"]["count"] == pj["count"], case
            norm = lambda rs: sorted(({**r, "history": {str(k): v for k, v in r["history"].items()}} for r in rs), key=key)
            assert norm(js["json"]["results"]) == norm(pj["results"]), case
