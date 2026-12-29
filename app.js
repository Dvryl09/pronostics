const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const pct = p => Math.round(p * 100) + " %";
const when = d => new Date(d).toLocaleString("fr-FR", {weekday:"short", day:"numeric", month:"short", hour:"2-digit", minute:"2-digit"});
const row = (label, p) => `<div class="row"><span>${esc(label)}</span><b>${pct(p)}</b></div><div class="bar"><i style="width:${p*100}%"></i></div>`;

function lines(m, kind, title) {
  const x = m[kind];
  if (!x) return "";
  return `<h3>${title} <span class="muted">(attendus : ${x.total.toFixed(1)} — ${x.home.toFixed(1)} / ${x.away.toFixed(1)})</span></h3>` +
    Object.entries(x.over).map(([l, p]) => row(`Plus de ${l}`, p)).join("");
}

function people(list, title) {
  if (!list.length) return `<h3>${title}</h3><p class="muted">Données non disponibles.</p>`;
  return `<h3>${title}</h3>` + list.map(p => row(`${p.name} (${p.team})`, p.prob)).join("");
}

function card(m) {
  const g = m.goals;
  return `<details><summary>${esc(m.home)} – ${esc(m.away)}<br><span class="muted">${esc(m.league)} · ${when(m.date)}</span></summary>
  <h3>Résultat</h3>${row(m.home, g.home)}${row("Match nul", g.draw)}${row(m.away, g.away)}
  <h3>Buts <span class="muted">(score le plus probable ${esc(g.score)})</span></h3>
  ${row("Les deux équipes marquent", g.btts)}${Object.entries(g.over).map(([l, p]) => row(`Plus de ${l} buts`, p)).join("")}
  ${people(m.scorers, "Buteurs probables")}
  ${lines(m, "corners", "Corners")}
  ${lines(m, "sot", "Tirs cadrés")}
  ${lines(m, "cards", "Cartons")}
  <p class="muted">Basé sur au moins ${m.sample} matchs par équipe.</p></details>`;
}

function render(d) {
  $("meta").textContent = `Mis à jour le ${when(d.updated)} · ${d.source}`;
  $("day").textContent = d.day ? `— ${new Date(d.day + "T12:00:00Z").toLocaleDateString("fr-FR", {day:"numeric", month:"long"})}` : "";
  const r = d.record;
  $("record").textContent = r.total ? `Bilan : ${r.won} réussis sur ${r.total} (${pct(r.won / r.total)})` : "Bilan : en attente des premiers résultats.";
  $("top").innerHTML = d.top5.map((p, i) => `<div class="card"><div class="muted">${esc(p.league)} · ${when(p.date)}</div>
    <b>${i + 1}. ${esc(p.match)}</b>${row(p.label, p.prob)}
    ${p.result === true ? '<span class="won">✔ Réussi</span>' : p.result === false ? '<span class="lost">✘ Raté</span>' : ""}</div>`).join("")
    || "<p class='muted'>Aucun pronostic assez solide pour le moment.</p>";

  const show = league => {
    const list = d.matches.filter(m => !league || m.league === league);
    $("matches").innerHTML = list.map(card).join("") || "<p class='muted'>Aucun match dans les prochains jours.</p>";
    for (const b of $("filters").children) b.classList.toggle("on", b.dataset.l === league);
  };
  const leagues = ["", ...new Set(d.matches.map(m => m.league))];
  $("filters").innerHTML = leagues.map(l => `<button data-l="${esc(l)}">${esc(l || "Tous")}</button>`).join("");
  $("filters").onclick = e => e.target.tagName === "BUTTON" && show(e.target.dataset.l);
  show("");
}

fetch("data.json", {cache: "no-store"})
  .then(r => { if (!r.ok) throw new Error(); return r.json(); })
  .then(render)
  .catch(() => $("meta").textContent = "Pas encore de données : lancez le workflow dans l'onglet Actions.");