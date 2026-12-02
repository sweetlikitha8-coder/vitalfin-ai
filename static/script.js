const $ = s => document.querySelector(s);
const inr = n => "Rs." + Math.round(n).toLocaleString("en-IN");
const charts = {};
const C = {pine: "#0B3B3C", teal: "#2A9D8F", amber: "#E9A23B", red: "#D64550", mist: "#9DB8B3"};

function draw(id, type, labels, data, colors, opts = {}) {
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($("#" + id), {type, data: {labels, datasets: [{data, backgroundColor: colors, borderColor: colors, tension: .3, fill: false}]},
    options: {plugins: {legend: {display: type === "doughnut"}}, ...opts}});
}
async function api(url, body, method) {
  const r = await fetch(url, body ? {method: method || "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : undefined);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "Something went wrong");
  return j;
}

document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => {
  document.querySelectorAll(".tabs button").forEach(x => x.classList.toggle("on", x === b));
  document.querySelectorAll(".tab").forEach(t => t.hidden = t.id !== b.dataset.t);
  if (b.dataset.t === "money") loadMoney();
});

/* ---------- Health ---------- */
$("#hform").onsubmit = async e => {
  e.preventDefault(); $("#herr").hidden = true;
  try {
    const r = await api("/api/predict", Object.fromEntries(new FormData(e.target)));
    const col = {Low: C.teal, Moderate: C.amber, High: C.red}[r.label];
    $("#result").innerHTML = `<h3>Result</h3><div class="badge" style="background:${col}">${r.label} risk</div>
      <p class="big">${inr(r.yearly_cost)} <small>estimated medical cost / year</small></p>
      <p class="muted">About ${inr(r.monthly_cost)} per month.</p><h4>Advice</h4><ul>${r.tips.map(t => `<li>${t}</li>`).join("")}</ul>`;
    draw("cProb", "bar", ["Low", "Moderate", "High"], r.probs, [C.teal, C.amber, C.red], {scales: {y: {max: 100}}});
    draw("cImp", "bar", r.importance.map(i => i[0]), r.importance.map(i => i[1]), C.pine, {indexAxis: "y"});
    loadHistory();
  } catch (err) { $("#herr").textContent = err.message; $("#herr").hidden = false; }
};
async function loadHistory() {
  const h = await api("/api/history");
  draw("cHist", "line", h.map(x => x.day), h.map(x => x.p_high), C.red);
}

/* ---------- Money ---------- */
async function loadMoney() {
  const s = await api("/api/summary");
  const pct = Math.min(100, s.spent / s.budget * 100);
  $("#kpis").innerHTML = `<div class="card"><small>Spent this month</small><b>${inr(s.spent)}</b>
    <div class="bar"><i style="width:${pct}%;background:${pct > 90 ? C.red : C.teal}"></i></div></div>
    <div class="card"><small>Budget</small><b>${inr(s.budget)}</b></div>
    <div class="card"><small>Projected month-end</small><b>${inr(s.forecast)}</b></div>
    <div class="card"><small>Suggested medical reserve</small><b>${s.reserve ? inr(s.reserve) : "Run a health check"}</b></div>`;
  $("#budget").value = s.budget;
  $("#advice").innerHTML = s.advice.map(a => `<li>${a}</li>`).join("");
  const k = Object.keys(s.categories);
  draw("cCat", "doughnut", k, Object.values(s.categories), [C.pine, C.teal, C.amber, C.red, C.mist, "#6D597A", "#B56576"]);
  draw("cMon", "bar", Object.keys(s.months), Object.values(s.months), C.amber);
  const ex = await api("/api/expenses");
  $("#tbl").innerHTML = ex.length ? ex.map(x => `<tr><td>${x.day}</td><td>${x.category}</td><td>${inr(x.amount)}</td>
    <td><button class="x" onclick="del(${x.id})" aria-label="Delete">×</button></td></tr>`).join("") : "<tr><td class='muted'>No expenses yet. Add your first one.</td></tr>";
}
window.del = async id => { await fetch("/api/expenses/" + id, {method: "DELETE"}); loadMoney(); };
$("#eform").onsubmit = async e => {
  e.preventDefault(); $("#eerr").hidden = true;
  try { await api("/api/expenses", Object.fromEntries(new FormData(e.target))); e.target.reset(); loadMoney(); }
  catch (err) { $("#eerr").textContent = err.message; $("#eerr").hidden = false; }
};
$("#bsave").onclick = async () => { await api("/api/budget", {budget: $("#budget").value}); loadMoney(); };
loadHistory();