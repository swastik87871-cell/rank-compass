// Browser copy of predictor.py, used only by the static GitHub Pages build (no server there).
// It must give the same answers as predictor.py: test_static_matches_python checks that.
// Works in the browser (window.rcEngine) and in Node (module.exports), so the test can run it.
(function () {
  let D = null;

  async function load(url) {
    if (!D) D = await (await fetch(url)).json();
    return D;
  }

  function validate(s) {
    const errors = [];
    if (!D.categories.includes(s.category)) errors.push("category must be one of " + D.categories.join(", "));
    const ranks = [s.main_crl, s.main_cat, s.main_pwd, s.adv_crl, s.adv_cat, s.adv_pwd];
    if (ranks.some(r => r !== null && (!Number.isInteger(r) || r < 1 || r > 2000000)))
      errors.push("ranks must be whole numbers between 1 and 20,00,000");
    if (s.main_crl === null && s.adv_crl === null && s.main_cat === null && s.adv_cat === null)
      errors.push("enter at least one JEE Main or JEE Advanced rank");
    if (s.state && !D.states.includes(s.state)) errors.push("unknown state");
    return errors;
  }

  const toInt = v => {
    if (v === null || v === undefined || String(v).trim() === "") return null;
    const t = String(v).replace(/,/g, "").trim();
    return /^-?\d+$/.test(t) ? parseInt(t, 10) : NaN;
  };

  // Same rules as eligible_rows() in predictor.py. Returns the student's rank for a row, or null.
  function rankFor(s, r) {
    const [, , inst, , , quota, seat, female] = r;
    if (female && !s.female) return null;
    const home = D.inst_state[D.institutes[inst]] === s.state;
    const q = D.quotas[quota];
    const special = D.special_quota_state[q] === s.state;
    if (!(q === "AI" || (q === "HS" && home) || (q === "OS" && !home) || special)) return null;
    const iit = D.inst_types[inst] === "IIT";
    const [crl, cat, pwd] = iit ? [s.adv_crl, s.adv_cat, s.adv_pwd] : [s.main_crl, s.main_cat, s.main_pwd];
    const st = D.seat_types[seat];
    if (st === "OPEN") return crl;
    if (s.category !== "OPEN" && st === s.category) return cat;
    if (s.pwd && st === s.category + " (PwD)") return pwd;
    return null;
  }

  function predict(s, instTypes, branchQuery) {
    // rows: [year, round, inst, branch, degree, quota, seat, female, opening, closing]
    let rows = [];
    for (const r of D.rows) { const y = rankFor(s, r); if (y !== null) rows.push([r, y]); }
    if (!rows.length) return [];
    const keyOf = r => [r[2], r[3], r[4], r[5], r[6], r[7]].join("|");
    const maxYear = Math.max(...rows.map(([r]) => r[0]));
    const round1 = new Map();
    for (const [r] of rows) if (r[0] === maxYear && r[1] === 1) round1.set(keyOf(r), r[9]);
    const lastRound = {};
    for (const [r] of rows) lastRound[r[0]] = Math.max(lastRound[r[0]] || 0, r[1]);
    rows = rows.filter(([r]) => r[1] === lastRound[r[0]]);
    if (instTypes && instTypes.length) rows = rows.filter(([r]) => instTypes.includes(D.inst_types[r[2]]));
    if (branchQuery) { const q = branchQuery.toLowerCase(); rows = rows.filter(([r]) => D.branches[r[3]].toLowerCase().includes(q)); }
    if (!rows.length) return [];

    const latestYear = Math.max(...rows.map(([r]) => r[0]));
    const seats = new Map();
    for (const [r, y] of rows) {
      const k = keyOf(r);
      if (!seats.has(k)) seats.set(k, { history: {}, latest: null });
      seats.get(k).history[r[0]] = r[9];
      if (r[0] === latestYear) seats.get(k).latest = [r, y];
    }
    const out = [];
    for (const [k, { history, latest }] of seats) {
      if (!latest) continue;
      const [r, y] = latest, close = r[9];
      const past = Object.values(history);
      const okYears = past.filter(c => y <= c).length;
      let label = null;
      if (y <= 0.85 * close && okYears === past.length) label = "Safe";
      else if (y <= close) label = "Likely";
      else if (y <= 1.15 * close || okYears > 0) label = "Reach";
      if (!label) continue;
      out.push({
        inst_type: D.inst_types[r[2]], institute: D.institutes[r[2]], branch: D.branches[r[3]], degree: D.degrees[r[4]],
        quota: D.quotas[r[5]], seat_type: D.seat_types[r[6]], gender: r[7] ? "Female-only" : "Neutral",
        chance: label, your_rank: y, closing: close, opening: r[8], history, round1: round1.get(k) ?? null,
      });
    }
    return out.sort((a, b) => a.closing - b.closing);
  }

  function call(path, body) {
    const [route, qs] = path.split("?");
    const p = new URLSearchParams(qs || "");
    if (route === "/api/predict") {
      const s = { category: body.category || "OPEN", female: !!body.female, pwd: !!body.pwd, state: body.state || "" };
      for (const f of ["main_crl", "main_cat", "main_pwd", "adv_crl", "adv_cat", "adv_pwd"]) s[f] = toInt(body[f]);
      if (Object.values(s).some(v => Number.isNaN(v))) return { ok: false, json: { error: "ranks must be whole numbers" } };
      const errors = validate(s);
      if (errors.length) return { ok: false, json: { error: errors.join("; ") } };
      const types = (body.inst_types || []).filter(t => ["IIT", "NIT", "IIIT", "GFTI"].includes(t));
      const results = predict(s, types, String(body.branch || "").slice(0, 60));
      return { ok: true, json: { count: results.length, results: results.slice(0, 1500), years: D.years } };
    }
    if (route === "/api/programs") {
      const i = D.institutes.indexOf(p.get("institute"));
      const b = new Set(D.rows.filter(r => r[2] === i).map(r => D.branches[r[3]]));
      return { ok: true, json: { branches: [...b].sort() } };
    }
    if (route === "/api/trend") {
      const i = D.institutes.indexOf(p.get("institute")), br = D.branches.indexOf(p.get("branch"));
      const st = D.seat_types.indexOf(p.get("seat_type") || "OPEN"), fem = p.get("gender") === "Female-only" ? 1 : 0;
      const rows = D.rows.filter(r => r[2] === i && r[3] === br && r[6] === st && r[7] === fem)
        .map(r => ({ quota: D.quotas[r[5]], year: r[0], round: r[1], opening: r[8], closing: r[9] }))
        .sort((a, b) => a.quota.localeCompare(b.quota) || a.year - b.year || a.round - b.round);
      return { ok: true, json: { rows } };
    }
    return { ok: false, json: { error: "not found" } };
  }

  const engine = { load, call, setData: d => { D = d; } };
  if (typeof module !== "undefined") module.exports = engine;
  else window.rcEngine = { call: async (path, body) => { await load("data.json"); return call(path, body); } };
})();
