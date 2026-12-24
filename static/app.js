const $ = (s, el = document) => el.querySelector(s);
const form = $("#form");
let results = [], years = [];

// One way to call the API. On the static (GitHub Pages) build there is no server, so
// engine.js answers the same requests in the browser with the same rules.
async function api(path, body) {
  try {
    if (window.rcEngine) return await window.rcEngine.call(path, body);
    const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
    return { ok: r.ok, json: await r.json() };
  } catch {
    return { ok: false, json: { error: "The cutoffs could not be loaded. Check your internet, then try again." } };
  }
}

// Tabs
document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button").forEach(x => x.setAttribute("aria-selected", x === b));
  $("#tab-predict").hidden = b.dataset.tab !== "predict";
  $("#tab-target").hidden = b.dataset.tab !== "target";
}));

// Show category / PwD rank boxes only when they apply.
function toggleFields() {
  const reserved = form.category.value !== "OPEN";
  document.querySelectorAll(".catonly").forEach(l => l.hidden = !reserved);
  document.querySelectorAll(".pwdonly").forEach(l => l.hidden = !form.pwd.checked);
}
form.category.addEventListener("change", toggleFields);
form.pwd.addEventListener("change", toggleFields);
toggleFields();

// Remember the last inputs on this device, so a student can come back to them.
const saved = JSON.parse(localStorage.getItem("rc-form") || "{}");
for (const [k, v] of Object.entries(saved)) {
  if (k === "inst_types") form.querySelectorAll("[name=inst_types]").forEach(c => c.checked = v.includes(c.value));
  else if (form[k]?.type === "checkbox") form[k].checked = v;
  else if (form[k]) form[k].value = v;
}
toggleFields();

function readForm() {
  const d = {};
  for (const el of form.elements) {
    if (!el.name || el.name === "inst_types") continue;
    d[el.name] = el.type === "checkbox" ? el.checked : el.value.trim();
  }
  d.inst_types = [...form.querySelectorAll("[name=inst_types]:checked")].map(c => c.value);
  if (d.category === "OPEN") { d.main_cat = ""; d.adv_cat = ""; }
  if (!d.pwd) { d.main_pwd = ""; d.adv_pwd = ""; }
  return d;
}

form.addEventListener("submit", async e => {
  e.preventDefault();
  const d = readForm();
  $("#error").textContent = "";
  if (!d.state) { $("#error").textContent = "Choose your home state: it decides your Home State quota seats."; return; }
  localStorage.setItem("rc-form", JSON.stringify(d));
  $("#summary").textContent = "Checking every seat…";
  const { ok, json: j } = await api("/api/predict", d);
  if (!ok) { $("#error").textContent = j.error; $("#summary").textContent = ""; return; }
  results = j.results; years = j.years;
  render();
  $("#summary").scrollIntoView({ behavior: "smooth", block: "start" });
});

const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = n => n.toLocaleString("en-IN");

const ORDER = { Safe: 0, Likely: 1, Reach: 2 };
function visibleRows(show, q) {
  const rows = results.filter(r => show.has(r.chance) && (!q || (r.institute + " " + r.branch).toLowerCase().includes(q)));
  const by = $("#sort").value;
  if (by === "safe") rows.sort((a, b) => ORDER[a.chance] - ORDER[b.chance] || a.closing - b.closing);
  else if (by === "inst") rows.sort((a, b) => a.institute.localeCompare(b.institute) || a.branch.localeCompare(b.branch));
  else rows.sort((a, b) => a.closing - b.closing);
  return rows;
}

function currentRows() {
  const show = new Set([...document.querySelectorAll("#filters [data-chance]:checked")].map(c => c.dataset.chance));
  return visibleRows(show, $("#search").value.toLowerCase());
}

// CSV of what's on screen, to plan choice filling in a spreadsheet.
$("#csv").addEventListener("click", () => {
  const head = ["chance", "inst_type", "institute", "branch", "degree", "quota", "seat_type", "gender", "your_rank", ...years.map(y => "closing_" + y), "latest_round1"];
  const q = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [head.join(",")].concat(currentRows().map(r =>
    [r.chance, r.inst_type, r.institute, r.branch, r.degree, r.quota, r.seat_type, r.gender, r.your_rank, ...years.map(y => r.history[y] ?? ""), r.round1 ?? ""].map(q).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  a.download = "rank-compass-seats.csv";
  a.click();
  URL.revokeObjectURL(a.href);
});

function render() {
  const show = new Set([...document.querySelectorAll("#filters [data-chance]:checked")].map(c => c.dataset.chance));
  const q = $("#search").value.toLowerCase();
  const rows = visibleRows(show, q);
  const counts = { Safe: 0, Likely: 0, Reach: 0 };
  results.forEach(r => counts[r.chance]++);
  $("#summary").innerHTML = results.length
    ? `<b>${fmt(results.length)}</b> seats in range: <span class="b Safe">${counts.Safe} safe</span> <span class="b Likely">${counts.Likely} likely</span> <span class="b Reach">${counts.Reach} reach</span>.`
    : "No seats in range. Check your ranks and category, or widen the filters.";
  $("#filters").hidden = $("#results").hidden = !results.length;
  $("#results tbody").innerHTML = rows.slice(0, 600).map(r => `<tr>
    <td><span class="b ${r.chance}">${r.chance}</span></td>
    <td>${esc(r.institute)}<div class="muted">${r.inst_type}</div></td>
    <td>${esc(r.branch)}<div class="muted">${esc(r.degree)}</div></td>
    <td>${r.quota} · ${esc(r.seat_type)}${r.gender === "Female-only" ? " · F" : ""}</td>
    <td>${fmt(r.your_rank)}</td>
    <td class="hist">${years.map(y => r.history[y] ? `<span title="${y}" class="${r.your_rank <= r.history[y] ? "ok" : "no"}">${y}: ${fmt(r.history[y])}</span>` : `<span class="muted">${y}: n/a</span>`).join("")}</td>
    <td>${r.round1 ? `<span class="${r.your_rank <= r.round1 ? "ok" : "no"}">${fmt(r.round1)}</span>` : '<span class="muted">n/a</span>'}</td>
  </tr>`).join("") + (rows.length > 600 ? `<tr><td colspan="7" class="muted">Showing 600 of ${rows.length}. Use the filter box to narrow down.</td></tr>` : "");
}
document.querySelectorAll("#filters input, #sort").forEach(i => i.addEventListener("input", render));

// "What rank do I need?" tab
$("#t-inst").addEventListener("change", async () => {
  const inst = $("#t-inst").value, sel = $("#t-branch");
  sel.disabled = !inst;
  if (!inst) return;
  const { ok, json: j } = await api("/api/programs?institute=" + encodeURIComponent(inst));
  $("#t-out").textContent = ok ? "" : j.error;
  if (!ok) { $("#t-inst").value = ""; sel.disabled = true; return; }
  sel.innerHTML = "<option value=''>Choose…</option>" + j.branches.map(b => `<option>${esc(b)}</option>`).join("");
});
["#t-branch", "#t-seat", "#t-female"].forEach(s => $(s).addEventListener("change", loadTrend));

async function loadTrend() {
  const inst = $("#t-inst").value, br = $("#t-branch").value;
  if (!inst || !br) return;
  const p = new URLSearchParams({ institute: inst, branch: br, seat_type: $("#t-seat").value, gender: $("#t-female").checked ? "Female-only" : "Neutral" });
  const { json: j } = await api("/api/trend?" + p);
  if (!j.rows.length) { $("#t-out").innerHTML = "<p class='card'>No seats of this type for this program.</p>"; return; }
  const byQuota = {};
  j.rows.forEach(r => (byQuota[r.quota] ??= []).push(r));
  const names = { AI: "All India", HS: "Home State", OS: "Other State", JK: "J&K", LA: "Ladakh", GO: "Goa" };
  $("#t-out").innerHTML = Object.entries(byQuota).map(([q, rs]) => {
    const max = Math.max(...rs.map(r => r.closing));
    return `<div class="card"><h3>${names[q] || q} quota</h3><table class="trend"><thead><tr><th>Year</th><th>Round</th><th>Opening</th><th>Closing</th><th></th></tr></thead><tbody>${
      rs.map(r => `<tr><td>${r.year}</td><td>${r.round}</td><td>${fmt(r.opening)}</td><td><b>${fmt(r.closing)}</b></td><td class="barcell"><div class="bar" style="width:${(r.closing / max * 100).toFixed(1)}%"></div></td></tr>`).join("")
    }</tbody></table><p class="muted">Lower closing rank = harder to get. Aim for a rank comfortably below the latest final-round number.</p></div>`;
  }).join("");
}
