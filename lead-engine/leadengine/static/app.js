"use strict";
// All lead data is written with textContent, never innerHTML, so scraped text can't inject code.

const $ = (s, el = document) => el.querySelector(s);
const state = { csrf: null, page: 1, perPage: 50, flag: "", total: 0, meta: null };

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const c of children) if (c != null) e.append(c);
  return e;
}

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body && typeof opts.body !== "string") { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.body); }
  if (opts.method && opts.method !== "GET") headers["X-CSRF-Token"] = state.csrf || "";
  const r = await fetch(path, { ...opts, headers, credentials: "same-origin" });
  if (r.status === 401 && path !== "/api/login") { showLogin(); throw new Error("Please log in"); }
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(data.detail || "Something went wrong");
  return data;
}

function safeUrl(u) {
  if (!u) return null;
  try { const p = new URL(/^https?:\/\//i.test(u) ? u : "http://" + u); return /^https?:$/.test(p.protocol) ? p.href : null; }
  catch { return null; }
}

function ago(iso) {
  if (!iso) return "never";
  const s = Math.round((Date.now() - new Date(iso)) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

// ---------- login ----------
function showLogin() { $("#app").hidden = true; $("#login").hidden = false; }
async function showApp() {
  $("#login").hidden = true; $("#app").hidden = false;
  await loadStats(true); await Promise.all([loadOverview(), loadLeads()]);
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  $("#login-error").textContent = "";
  try {
    const r = await api("/api/login", { method: "POST", body: Object.fromEntries(f) });
    state.csrf = r.csrf; e.target.reset(); await showApp();
  } catch (err) { $("#login-error").textContent = err.message; }
});

$("#logout").addEventListener("click", async () => { try { await api("/api/logout", { method: "POST" }); } finally { showLogin(); } });

// ---------- stats + worker ----------
async function loadStats(fillFilters = false) {
  const s = await api("/api/stats");
  state.meta = s;
  const tiles = [
    ["Leads in your ICP", s.total], ["Hot leads (60+)", s.hot], ["Found today", s.new_today],
    ["No website", s.no_website], ["With an email", s.with_email],
  ];
  $("#stats").replaceChildren(goalTile(s.goal), ...tiles.map(([label, n]) =>
    el("div", { class: "stat" }, el("b", { text: (n ?? 0).toLocaleString() }), el("span", { text: label }))));

  const w = s.worker || {};
  const fresh = w.heartbeat && (Date.now() - new Date(w.heartbeat)) < 15 * 60 * 1000;
  $("#worker").className = "worker " + (fresh ? "live" : "stale");
  $("#worker-text").textContent = fresh ? (w.current || "Working") : `Search engine offline (last seen ${ago(w.heartbeat)})`;

  if (fillFilters) {
    const fill = (sel, items) => $(sel).append(...items.map(v => el("option", { value: v, text: v.replaceAll("_", " ") })));
    fill("#f-sector", s.sectors); fill("#f-province", s.provinces); fill("#f-status", s.statuses);
  }
  renderSystem(s);
}

function goalTile(g) {
  if (!g) return el("div");
  const pct = Math.min(100, Math.round((g.today / g.max) * 100));
  const bar = el("div", { class: "goal-bar" }, el("i"));
  bar.firstChild.style.width = pct + "%";
  const mark = el("span", { class: "goal-mark" }); mark.style.left = Math.round((g.min / g.max) * 100) + "%";
  bar.append(mark);
  const note = g.status === "below" ? `${g.min - g.today} to go for today's minimum`
    : g.status === "on_target" ? "On target today" : "Above target today";
  const best = Math.max(1, ...g.last_7_days.map(d => d.qualified));
  const spark = el("div", { class: "spark", title: "Qualified leads, last 7 days" }, ...g.last_7_days.map(d => {
    const b = el("i", { title: `${d.day}: ${d.qualified}` }); b.style.height = Math.max(6, Math.round(d.qualified / best * 100)) + "%"; return b; }));
  return el("div", { class: "stat accent goal " + g.status },
    el("b", { text: `${g.today} / ${g.min}–${g.max}` }), el("span", { text: "Qualified leads today" }),
    bar, el("small", { text: note + (g.requalified_today ? ` · ${g.requalified_today} re-qualified` : "") }), spark);
}

// ---------- leads ----------
function query() {
  const p = new URLSearchParams({
    q: $("#f-q").value.trim(), sector: $("#f-sector").value, province: $("#f-province").value,
    status: $("#f-status").value, min_score: $("#f-score").value, sort: $("#f-sort").value, flag: state.flag,
  });
  for (const [k, v] of [...p]) if (!v || v === "0") p.delete(k);
  return p;
}

async function loadLeads() {
  const p = query(); p.set("page", state.page); p.set("per_page", state.perPage);
  const r = await api("/api/leads?" + p);
  state.total = r.total;
  $("#count").textContent = `${r.total.toLocaleString()} leads`;
  const pages = Math.max(1, Math.ceil(r.total / state.perPage));
  $("#page").textContent = `Page ${state.page} of ${pages}`;
  $("#prev").disabled = state.page <= 1; $("#next").disabled = state.page >= pages;
  $("#leads").replaceChildren(...(r.leads.length ? r.leads.map(card) :
    [el("p", { class: "muted", text: "No leads match yet. The engine keeps searching; check back soon." })]));
}

function card(l) {
  const c = $("#lead-card").content.firstElementChild.cloneNode(true);
  const sc = $(".score", c); sc.textContent = l.icp_score;
  sc.classList.add(l.icp_score >= 60 ? "hot" : l.icp_score >= 40 ? "warm" : "cool");
  $(".company", c).textContent = l.company;
  const rating = l.rating != null ? ` · ★ ${l.rating.toFixed(1)} (${l.review_count})` : "";
  $(".meta", c).textContent = `${l.sector} · ${l.town || ""}${l.province ? ", " + l.province : ""}${rating}`;
  const contact = [l.contact_name && `${l.contact_name}${l.contact_role ? " (" + l.contact_role + ")" : ""}`, l.email, l.phone].filter(Boolean);
  $(".contact", c).textContent = contact.join(" · ") || "No contact details yet";
  $(".reasons", c).append(...(l.reasons || []).map(r =>
    el("span", { class: "reason" + (/^No website$|Low rating|broken/.test(r) ? " strong" : ""), text: r })));
  $(".status-pill", c).textContent = l.status.replaceAll("_", " ");
  const open = () => openDetail(l.id);
  c.addEventListener("click", open);
  c.addEventListener("keydown", e => { if (e.key === "Enter") open(); });
  return c;
}

const SOURCE_NAMES = { lssa: "Law Society list", google_places: "Google", openstreetmap: "OpenStreetMap",
  manual_no_website: "you (checked: no website)" };

async function openDetail(id, flash = "") {
  const l = await api(`/api/leads/${id}`);
  const url = safeUrl(l.website);
  const checks = l.site_checks || {};
  const rows = [
    ["Sector", l.sector], ["Area", [l.town, l.province].filter(Boolean).join(", ")], ["Address", l.address],
    ["Phone", l.phone], ["Email", l.email ? (l.email_type ? `${l.email} (${l.email_type})` : l.email) : null],
    ["Website", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text: l.website }) : "None found"],
    ["Google rating", l.rating != null ? `${l.rating} from ${l.review_count} reviews` : "Not available"],
    ["Firm size", l.size_band], ["ICP score", String(l.icp_score)],
    ["Why flagged", (l.reasons || []).join("; ") || "-"],
    ["Site checks", l.website ? [checks.reachable ? "online" : "unreachable", checks.https ? "HTTPS" : "no HTTPS",
      checks.mobile_friendly ? "mobile-friendly" : "not mobile-friendly", checks.copyright_year ? "© " + checks.copyright_year : null]
      .filter(Boolean).join(" · ") : "-"],
    ["Found via", (l.sources || []).map(s => SOURCE_NAMES[s] || s).join(", ")], ["First found", new Date(l.created_at).toLocaleString()],
  ];
  const kv = el("dl", { class: "kv" });
  for (const [k, v] of rows) if (v) kv.append(el("dt", { text: k }), el("dd", {}, typeof v === "string" ? v : v));

  const status = el("select", { name: "status" }, ...state.meta.statuses.map(s => {
    const o = el("option", { value: s, text: s.replaceAll("_", " ") }); if (s === l.status) o.selected = true; return o; }));
  const name = el("input", { name: "contact_name", maxlength: "200" }); name.value = l.contact_name || "";
  const role = el("input", { name: "contact_role", maxlength: "200" }); role.value = l.contact_role || "";
  const email = el("input", { name: "email", type: "email", maxlength: "254" }); email.value = l.email || "";
  const phone = el("input", { name: "phone", type: "tel", maxlength: "40" }); phone.value = l.phone || "";
  const site = el("input", { name: "website", type: "url", maxlength: "300", placeholder: "e.g. smithlaw.co.za" }); site.value = l.website || "";
  const noSite = el("input", { name: "no_website_checked", type: "checkbox" });
  noSite.checked = (l.sources || []).includes("manual_no_website");
  const noSiteRow = el("label", { class: "check" }, noSite, "I checked: this firm has no website");
  const syncNoSite = () => { noSiteRow.hidden = !!site.value.trim(); };
  site.addEventListener("input", syncNoSite); syncNoSite();

  // ---- find contact details: open a search in a new tab, then paste what you find below ----
  const where = [l.town, l.province].filter(Boolean).join(" ");
  const words = `${l.company} ${where}`.trim();
  const find = el("a", { class: "btn btn-primary", target: "_blank", rel: "noopener noreferrer",
    href: "https://www.google.com/search?q=" + encodeURIComponent(`${words} contact email phone`), text: "Find contact details" });
  const maps = el("a", { class: "btn", target: "_blank", rel: "noopener noreferrer",
    href: "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(words), text: "Google Maps" });
  const finder = el("section", { class: "finder" },
    el("h3", { text: "Find contact details" }),
    el("p", { class: "muted", text: "Search Google or Maps for this firm, then paste the website, phone or email into the boxes below and press Save. The engine checks a new website within a few minutes, picks up emails and names from it, and re-scores the lead. On Maps you'll also see their star rating." }),
    el("div", { class: "actions" }, find, maps));
  const notes = el("textarea", { name: "notes", maxlength: "5000" }); notes.value = l.notes || "";
  const msg = el("p", { class: "muted", text: flash });

  const save = el("button", { class: "btn btn-primary", text: "Save", onclick: async () => {
    try {
      const before = l.website || "";
      const r = await api(`/api/leads/${id}`, { method: "PATCH", body: {
        status: status.value, contact_name: name.value, contact_role: role.value, email: email.value.trim(),
        phone: phone.value.trim(), website: site.value.trim(), no_website_checked: !site.value.trim() && noSite.checked,
        notes: notes.value } });
      const note = (r.website && r.website !== before)
        ? `Saved. Score now ${r.icp_score}; the engine will check the website within a few minutes.`
        : `Saved. Score now ${r.icp_score}${r.icp_score >= 40 ? " (qualified)" : ""}.`;
      const top = $("#detail").scrollTop;
      await openDetail(id, note);  // redraw with the new score and reasons
      $("#detail").scrollTop = top;
      loadLeads(); loadStats(); loadOverview();
    } catch (e) { msg.textContent = e.message; }
  }});
  const dnc = el("button", { class: "btn", text: "Do not contact", onclick: async () => {
    const value = l.email || l.website || l.phone;
    if (!value || !confirm(`Add ${value} to the do-not-contact list?`)) return;
    await api("/api/dnc", { method: "POST", body: { value, reason: "Opted out" } });
    $("#detail").close(); loadLeads(); loadStats();
  }});

  // ---- cold email draft ----
  const mail = el("section", { class: "mail" }, el("h3", { text: "Cold email" }));
  try {
    const d = await api(`/api/leads/${id}/email`);
    const subj = el("input", { name: "subject", maxlength: "200" }); subj.value = d.subject;
    const body = el("textarea", { name: "body", class: "mail-body", rows: "14" }); body.value = d.body;
    const mmsg = el("span", { class: "muted" });
    const copy = el("button", { class: "btn", text: "Copy", onclick: async () => {
      try { await navigator.clipboard.writeText(`Subject: ${subj.value}\n\n${body.value}`); mmsg.textContent = "Copied"; }
      catch { body.select(); mmsg.textContent = "Select all and copy"; }
    }});
    const mailto = el("a", { class: "btn", text: "Open in email app", target: "_blank", rel: "noopener noreferrer" });
    const setHref = () => { mailto.href = `mailto:${encodeURIComponent(email.value || "").replace("%40", "@")}?subject=${encodeURIComponent(subj.value)}&body=${encodeURIComponent(body.value)}`; };
    for (const x of [subj, body, email]) x.addEventListener("input", setHref);
    setHref();
    const sent = el("button", { class: "btn btn-primary", text: "Mark as sent", onclick: async () => {
      const stamp = new Date().toLocaleDateString("en-ZA");
      const note = `${stamp}: cold email sent ("${subj.value}")`;
      notes.value = notes.value ? `${notes.value}\n${note}` : note;
      status.value = "contacted";
      try {
        await api(`/api/leads/${id}`, { method: "PATCH", body: { status: "contacted", notes: notes.value } });
        mmsg.textContent = "Marked as contacted"; loadLeads(); loadStats(); loadOverview();
      } catch (e) { mmsg.textContent = e.message; }
    }});
    mail.append(el("p", { class: "muted", text: `Angle: ${d.angle.replaceAll("_", " ")}. Edit anything before sending.` }),
      el("label", {}, "Subject", subj), el("label", {}, "Message", body),
      el("div", { class: "actions" }, copy, mailto, sent, mmsg));
    if (!l.email) mail.append(el("p", { class: "muted", text: "No email found yet: add one above, or use this as a call script." }));
  } catch (e) { mail.append(el("p", { class: "muted", text: e.message })); }

  $("#detail-body").replaceChildren(
    el("h2", { text: l.company }), kv, finder,
    el("label", {}, "Status", status), el("label", {}, "Contact person", name), el("label", {}, "Role", role),
    el("label", {}, "Email", email), el("label", {}, "Phone", phone), el("label", {}, "Website", site), noSiteRow,
    el("label", {}, "Notes", notes),
    el("div", { class: "actions" }, save, dnc), msg, mail);
  if (!$("#detail").open) $("#detail").showModal();
}

// ---------- filters ----------
let debounce;
$("#f-q").addEventListener("input", () => { clearTimeout(debounce); debounce = setTimeout(() => { state.page = 1; loadLeads(); }, 300); });
for (const id of ["#f-sector", "#f-province", "#f-status", "#f-score", "#f-sort"])
  $(id).addEventListener("change", () => { state.page = 1; loadLeads(); });
$("#f-flag").addEventListener("click", (e) => {
  const b = e.target.closest(".chip"); if (!b) return;
  document.querySelectorAll("#f-flag .chip").forEach(c => c.classList.toggle("active", c === b));
  state.flag = b.dataset.flag; state.page = 1; loadLeads();
});
$("#prev").addEventListener("click", () => { state.page--; loadLeads(); });
$("#next").addEventListener("click", () => { state.page++; loadLeads(); });
$("#export").addEventListener("click", () => { location.href = "/api/export.csv?" + query(); });
$("#export-xlsx").addEventListener("click", () => { location.href = "/api/export.xlsx?" + query(); });

// ---------- views + system ----------
function showView(view) {
  document.querySelectorAll(".tab[data-view]").forEach(x => x.classList.toggle("active", x.dataset.view === view));
  for (const v of ["overview", "leads", "system"]) $(`#view-${v}`).hidden = v !== view;
  if (view === "system") loadSystem();
  if (view === "overview") loadOverview();
  window.scrollTo(0, 0);
}
document.querySelectorAll(".tab[data-view]").forEach(t => t.addEventListener("click", () => showView(t.dataset.view)));
document.querySelectorAll("[data-goto]").forEach(b => b.addEventListener("click", () => showView(b.dataset.goto)));

function renderSystem(s) {
  const w = s.worker || {};
  const rows = [
    ["Status", w.current || "-"], ["Last heartbeat", ago(w.heartbeat)],
    ["Areas searched", `${s.jobs_done} of ${s.jobs_total} searches (${s.towns} towns and suburbs)`],
    ["Google Places", s.google_enabled ? `${s.google_calls_today} of ${s.google_daily_limit} calls used today` : "Not connected (free sources only)"],
    ["Set aside", `${s.excluded} large firms, chains or opt-outs`],
  ];
  $("#sys-worker").replaceChildren(...rows.flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })]));
  $("#sys-backup").textContent = "Last backup: " + (w.last_backup || "none yet");
  const dg = s.digest || {};
  $("#sys-digest").textContent = !dg.enabled ? "Turned off (DIGEST_ENABLED=0)."
    : dg.missing ? `Not set up yet. Missing on the server: ${dg.missing}.`
    : `Sending to ${dg.to}. Last sent: ${dg.last_sent ? new Date(dg.last_sent).toLocaleString() : "not yet"}.`;
}

function yieldTable(rows, label) {
  const t = el("table", { class: "yield" }, el("tr", {}, ...[label, "Searches", "Google calls / runs", "New leads", "Qualified", "Qualified per call"].map(h => el("th", { text: h }))));
  for (const r of rows) t.append(el("tr", {}, ...[String(r.key).replaceAll("_", " "), r.runs, r.calls, r.new_leads, r.qualified, r.qualified_per_call ?? "-"].map(v => el("td", { text: String(v) }))));
  return rows.length ? t : el("p", { class: "muted", text: "No searches recorded yet." });
}

async function loadSystem() {
  const [dnc, audit, yld] = await Promise.all([api("/api/dnc"), api("/api/audit"), api("/api/yield")]);
  $("#yield").replaceChildren(
    el("h3", { text: "By source" }), yieldTable(yld.by_source, "Source"),
    el("h3", { text: "By practice type" }), yieldTable(yld.by_category, "Practice type"),
    el("h3", { text: "Best search keywords" }),
    yieldTable(yld.keywords.map(k => ({ ...k, key: `${k.phrase} (${k.category.replaceAll("_", " ")})` })), "Keyword"),
    el("h3", { text: "Best towns" }), yieldTable(yld.best_towns, "Town"),
    el("h3", { text: "Weakest towns (searched 3+ times)" }), yieldTable(yld.weakest_towns, "Town"));
  $("#dnc-list").replaceChildren(...dnc.map(d => el("li", {},
    el("span", { text: `${d.value}${d.reason ? " · " + d.reason : ""}` }),
    el("button", { class: "btn", text: "Remove", onclick: async () => { await api(`/api/dnc/${d.id}`, { method: "DELETE" }); loadSystem(); } }))));
  $("#audit-list").replaceChildren(...audit.map(a => el("li", { text: `${new Date(a.at).toLocaleString()} · ${a.actor} · ${a.action} ${a.detail || ""}` })));
}

$("#dnc-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await api("/api/dnc", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
  e.target.reset(); alert(`Added. ${r.leads_marked} matching lead(s) marked do-not-contact.`); loadSystem(); loadStats();
});

$("#backup-now").addEventListener("click", async (e) => {
  e.target.disabled = true;
  try { await api("/api/backup", { method: "POST" }); $("#sys-backup").textContent = "Backup started…"; setTimeout(loadStats, 8000); }
  catch (err) { alert(err.message); } finally { setTimeout(() => (e.target.disabled = false), 8000); }
});

$("#digest-test").addEventListener("click", async (e) => {
  e.target.disabled = true;
  try { const r = await api("/api/digest/test", { method: "POST" }); alert(`Test email sent with ${r.leads} lead(s). Check your inbox.`); }
  catch (err) { alert(err.message); } finally { e.target.disabled = false; }
});

// ---------- overview (the lead monitor) ----------
const NS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) k === "text" ? (e.textContent = v) : e.setAttribute(k, v);
  for (const c of kids) if (c != null) e.append(c);
  return e;
}
const ICONS = {
  check: "M20 6 9 17l-5-5", search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
  mail: "M4 5h16v14H4zM4 6l8 7 8-7", send: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  reply: "M9 17l-5-5 5-5M4 12h11a5 5 0 0 1 5 5v2", cal: "M4 5h16v15H4zM4 10h16M9 3v4M15 3v4",
};
const icon = (name, warm) => el("span", { class: "ico" + (warm ? " warm" : "") },
  svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: ICONS[name] })));
const prev = { qualified: null };

function greeting(user) {
  const h = Number(new Intl.DateTimeFormat("en-ZA", { hour: "numeric", hour12: false, timeZone: "Africa/Johannesburg" }).format(new Date()));
  const part = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  const name = user ? user.charAt(0).toUpperCase() + user.slice(1) : "";
  return name ? `${part}, ${name}` : part;
}

function kpiCard(k, iconName, warm) {
  const trend = el("span", { class: "trend" });
  if (k.change_pct == null) trend.append(k.previous === 0 && k.value > 0 ? "New this week" : "No change from last week");
  else {
    const up = k.change_pct >= 0;
    trend.append(el("span", { class: up ? "up" : "down", text: `${up ? "▲" : "▼"} ${Math.abs(k.change_pct)}%` }), " vs last week");
  }
  return el("div", { class: "kpi" }, icon(iconName, warm), el("span", { class: "lbl", text: k.label }),
    el("b", { text: k.value.toLocaleString() }), trend);
}

// Smooth line through points without overshooting (monotone cubic), as an SVG path string.
function smooth(pts) {
  const n = pts.length;
  if (n < 3) return pts.map((p, i) => `${i ? "L" : "M"}${p[0]},${p[1]}`).join("");
  const d = [], m = [];
  for (let i = 0; i < n - 1; i++) d.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
    if (s > 9) { const t = 3 / Math.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]; }
  }
  let path = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 0; i < n - 1; i++) {
    const h = (pts[i + 1][0] - pts[i][0]) / 3;
    path += `C${pts[i][0] + h},${pts[i][1] + m[i] * h} ${pts[i + 1][0] - h},${pts[i + 1][1] - m[i + 1] * h} ${pts[i + 1][0]},${pts[i + 1][1]}`;
  }
  return path;
}

function areaChart(series, groups) {
  const W = 640, H = 230, L = 30, R = 8, T = 10, B = 26;
  const totals = series.map(d => groups.reduce((a, g) => a + d[g], 0));
  const max = Math.max(4, ...totals);
  const step = Math.ceil(max / 4);
  const top = step * 4;
  const x = i => L + (i * (W - L - R)) / (series.length - 1);
  const y = v => T + (H - T - B) * (1 - v / top);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `Qualified leads per day for the last ${series.length} days. Today: ${totals[totals.length - 1]}.` });
  for (let v = 0; v <= top; v += step) {
    root.append(svg("line", { class: "grid-line", x1: L, x2: W - R, y1: y(v), y2: y(v) }),
      svg("text", { class: "axis", x: L - 8, y: y(v) + 4, "text-anchor": "end", text: String(v) }));
  }
  series.forEach((d, i) => {
    if (i % 7 === (series.length - 1) % 7) {
      const label = new Date(d.day + "T12:00:00").toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
      root.append(svg("text", { class: "axis", x: x(i), y: H - 6, "text-anchor": i === series.length - 1 ? "end" : "middle", text: label }));
    }
  });
  // stacked, smoothed bands: first group at the bottom; each band's top edge in its own colour
  const base = series.map(() => 0);
  const layers = groups.map(g => {
    const lower = base.slice();
    series.forEach((d, i) => { base[i] += d[g]; });
    return { lower, upper: base.slice() };
  });
  layers.slice().reverse().forEach((ly, ri) => {
    const gi = layers.length - 1 - ri;
    const top = ly.upper.map((v, i) => [x(i), y(v)]);
    const bottom = ly.lower.map((v, i) => [x(i), y(v)]).reverse();
    const area = smooth(top) + "L" + smooth(bottom).slice(1) + "Z";
    root.append(svg("path", { class: `area c${gi}`, d: area }));
  });
  layers.forEach((ly, gi) => root.append(svg("path", { class: `area-line c${gi}`, d: smooth(ly.upper.map((v, i) => [x(i), y(v)])) })));
  // hover targets: one invisible column per day with a tooltip
  series.forEach((d, i) => {
    const w = (W - L - R) / (series.length - 1);
    root.append(svg("rect", { x: x(i) - w / 2, y: T, width: w, height: H - T - B, fill: "transparent" },
      svg("title", { text: `${d.day}: ${groups.map(g => `${g} ${d[g]}`).join(", ")} (total ${totals[i]})` })));
  });
  return root;
}

function donut(items) {
  const total = items.reduce((a, b) => a + b.count, 0);
  const r = 62, C = 2 * Math.PI * r;
  const root = svg("svg", { viewBox: "0 0 170 170", width: "170", height: "170", role: "img",
    "aria-label": items.map(i => `${i.status}: ${i.count}`).join(", ") });
  root.append(svg("circle", { class: "donut-track", cx: 85, cy: 85, r, "stroke-width": 18 }));
  let off = 0;
  items.forEach((it, i) => {
    if (!it.count) return;
    const len = (it.count / total) * C;
    root.append(svg("circle", { class: `donut-seg c${i}`, cx: 85, cy: 85, r, "stroke-width": 18,
      "stroke-dasharray": `${Math.max(0, len - 2)} ${C}`, "stroke-dashoffset": -off, transform: "rotate(-90 85 85)", fill: "none" },
      svg("title", { text: `${it.status}: ${it.count}` })));
    off += len;
  });
  root.append(svg("text", { class: "donut-big", x: 85, y: 88, "text-anchor": "middle", text: total.toLocaleString() }),
    svg("text", { class: "donut-small", x: 85, y: 106, "text-anchor": "middle", text: "leads" }));
  return root;
}

function goalRing(g) {
  const r = 62, C = 2 * Math.PI * r, frac = Math.min(1, g.today / g.min);
  const root = svg("svg", { viewBox: "0 0 150 150", role: "img", "aria-label": `${g.today} of ${g.min} qualified leads today` },
    svg("circle", { class: "ring-track", cx: 75, cy: 75, r }),
    svg("circle", { class: "ring-val" + (g.status === "below" ? " below" : ""), cx: 75, cy: 75, r,
      "stroke-dasharray": `${frac * C} ${C}`, transform: "rotate(-90 75 75)" }),
    svg("text", { class: "ring-big", x: 75, y: 80, "text-anchor": "middle", text: String(g.today) }),
    svg("text", { class: "ring-small", x: 75, y: 98, "text-anchor": "middle", text: `of ${g.min} today` }));
  const note = g.status === "below" ? `${g.min - g.today} to go for today's minimum`
    : g.status === "on_target" ? "On target today" : "Above target today";
  const best = Math.max(1, ...g.last_7_days.map(d => d.qualified));
  const spark = el("div", { class: "spark", title: "Qualified leads, last 7 days" }, ...g.last_7_days.map(d => {
    const b = el("i", { title: `${d.day}: ${d.qualified}` }); b.style.height = Math.max(8, Math.round(d.qualified / best * 100)) + "%"; return b; }));
  return [root, el("p", { class: "goal-note", text: note }),
    el("p", { class: "muted small", text: `Target ${g.min}–${g.max} a day` + (g.requalified_today ? ` · ${g.requalified_today} back on the list` : "") }), spark];
}

function when(iso) {
  const d = new Date(iso), today = new Date();
  return d.toDateString() === today.toDateString()
    ? d.toLocaleTimeString("en-ZA", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

function toast(text, strong) {
  const t = $("#toast");
  t.replaceChildren(el("b", { text: strong }), " " + text);
  t.hidden = false; clearTimeout(toast.timer); toast.timer = setTimeout(() => (t.hidden = true), 7000);
}

async function loadOverview() {
  const o = await api("/api/overview");
  $("#greet").textContent = greeting(o.user);
  const g = o.goal;
  $("#greet-sub").textContent = g.today
    ? `${g.today} qualified lead${g.today === 1 ? "" : "s"} came in today. Here's the picture.`
    : "Here's what's coming in today.";
  $("#today-date").textContent = new Date().toLocaleDateString("en-ZA", { weekday: "short", day: "numeric", month: "long", year: "numeric" });

  const icons = [["check", false], ["search", false], ["mail", true], ["send", true]];
  $("#kpis").replaceChildren(...o.kpis.map((k, i) => kpiCard(k, ...icons[i])));

  $("#area-chart").replaceChildren(areaChart(o.series, o.groups));
  $("#area-legend").replaceChildren(...o.groups.map((name, i) => el("li", {}, el("span", { class: `sw c${i}` }), name)));

  const total = o.pipeline.reduce((a, b) => a + b.count, 0) || 1;
  $("#donut").replaceChildren(donut(o.pipeline));
  $("#pipeline").replaceChildren(...o.pipeline.map((p, i) => el("li", {}, el("span", { class: `sw c${i}` }),
    el("span", { text: p.status }), el("b", { text: `${p.count.toLocaleString()} · ${Math.round(p.count / total * 100)}%` }))));

  const head = el("tr", {}, ...["Firm", "What happened", "When"].map(h => el("th", { text: h })));
  $("#recent").replaceChildren(el("thead", {}, head), el("tbody", {}, ...(o.recent.length ? o.recent.map(r => {
    const tr = el("tr", { "data-id": r.lead_id, tabindex: "0" },
      el("td", { text: r.company, title: `${r.company}${r.town ? ", " + r.town : ""}` }),
      el("td", {}, el("span", { class: "tag" + (r.kind.startsWith("status_") ? " warm" : ""), text: r.label })),
      el("td", { class: "when", text: when(r.at) }));
    tr.addEventListener("click", () => openDetail(r.lead_id));
    tr.addEventListener("keydown", e => { if (e.key === "Enter") openDetail(r.lead_id); });
    return tr;
  }) : [el("tr", {}, el("td", { colspan: "3", class: "empty", text: "Nothing yet. New leads appear here as the engine finds them." }))])));

  $("#ring").replaceChildren(...goalRing(g));

  $("#follow").replaceChildren(...(o.follow_ups.length ? o.follow_ups.map(f => {
    const replied = f.status === "replied";
    const li = el("li", { tabindex: "0" }, icon(replied ? "reply" : "cal", !replied),
      el("div", {}, el("b", { text: f.company }), el("small", { text: `${replied ? "Replied, waiting on you" : "Meeting booked"} · ${when(f.since)}` })),
      el("span", { class: "chev", text: "›" }));
    li.addEventListener("click", () => openDetail(f.lead_id));
    li.addEventListener("keydown", e => { if (e.key === "Enter") openDetail(f.lead_id); });
    return li;
  }) : [el("li", { class: "empty", text: "No replies waiting. Mark a lead as replied or meeting and it shows here." })]));

  if (prev.qualified != null && g.today > prev.qualified) {
    const n = g.today - prev.qualified;
    toast(`new qualified lead${n === 1 ? "" : "s"} just came in`, `+${n}`);
  }
  prev.qualified = g.today;
  document.title = g.today ? `(${g.today}) Seamwise Lead Engine` : "Seamwise Lead Engine";
}

// ---------- start ----------
setInterval(() => {
  if ($("#app").hidden) return;
  loadStats().catch(() => {});
  loadOverview().catch(() => {});
}, 30000);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
api("/api/me").then(r => { state.csrf = r.csrf; showApp(); }).catch(showLogin);
