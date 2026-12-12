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
  await loadStats(true); await loadLeads();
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

async function openDetail(id) {
  const l = await api(`/api/leads/${id}`);
  const url = safeUrl(l.website);
  const checks = l.site_checks || {};
  const rows = [
    ["Sector", l.sector], ["Area", [l.town, l.province].filter(Boolean).join(", ")], ["Address", l.address],
    ["Phone", l.phone], ["Email", l.email ? `${l.email} (${l.email_type || "?"})` : null],
    ["Website", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text: l.website }) : "None found"],
    ["Google rating", l.rating != null ? `${l.rating} from ${l.review_count} reviews` : "Not available"],
    ["Firm size", l.size_band], ["ICP score", String(l.icp_score)],
    ["Why flagged", (l.reasons || []).join("; ") || "-"],
    ["Site checks", l.website ? [checks.reachable ? "online" : "unreachable", checks.https ? "HTTPS" : "no HTTPS",
      checks.mobile_friendly ? "mobile-friendly" : "not mobile-friendly", checks.copyright_year ? "© " + checks.copyright_year : null]
      .filter(Boolean).join(" · ") : "-"],
    ["Found via", (l.sources || []).join(", ")], ["First found", new Date(l.created_at).toLocaleString()],
  ];
  const kv = el("dl", { class: "kv" });
  for (const [k, v] of rows) if (v) kv.append(el("dt", { text: k }), el("dd", {}, typeof v === "string" ? v : v));

  const status = el("select", { name: "status" }, ...state.meta.statuses.map(s => {
    const o = el("option", { value: s, text: s.replaceAll("_", " ") }); if (s === l.status) o.selected = true; return o; }));
  const name = el("input", { name: "contact_name", maxlength: "200" }); name.value = l.contact_name || "";
  const role = el("input", { name: "contact_role", maxlength: "200" }); role.value = l.contact_role || "";
  const email = el("input", { name: "email", type: "email", maxlength: "254" }); email.value = l.email || "";
  const notes = el("textarea", { name: "notes", maxlength: "5000" }); notes.value = l.notes || "";
  const msg = el("p", { class: "muted" });

  const save = el("button", { class: "btn btn-primary", text: "Save", onclick: async () => {
    try {
      await api(`/api/leads/${id}`, { method: "PATCH", body: {
        status: status.value, contact_name: name.value, contact_role: role.value, email: email.value || null, notes: notes.value } });
      msg.textContent = "Saved"; loadLeads(); loadStats();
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
        mmsg.textContent = "Marked as contacted"; loadLeads(); loadStats();
      } catch (e) { mmsg.textContent = e.message; }
    }});
    mail.append(el("p", { class: "muted", text: `Angle: ${d.angle.replaceAll("_", " ")}. Edit anything before sending.` }),
      el("label", {}, "Subject", subj), el("label", {}, "Message", body),
      el("div", { class: "actions" }, copy, mailto, sent, mmsg));
    if (!l.email) mail.append(el("p", { class: "muted", text: "No email found yet: add one above, or use this as a call script." }));
  } catch (e) { mail.append(el("p", { class: "muted", text: e.message })); }

  $("#detail-body").replaceChildren(
    el("h2", { text: l.company }), kv,
    el("label", {}, "Status", status), el("label", {}, "Contact person", name), el("label", {}, "Role", role),
    el("label", {}, "Email", email), el("label", {}, "Notes", notes),
    el("div", { class: "actions" }, save, dnc), msg, mail);
  $("#detail").showModal();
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

// ---------- tabs + system ----------
document.querySelectorAll(".tab[data-view]").forEach(t => t.addEventListener("click", () => {
  document.querySelectorAll(".tab[data-view]").forEach(x => x.classList.toggle("active", x === t));
  $("#view-leads").hidden = t.dataset.view !== "leads";
  $("#view-system").hidden = t.dataset.view !== "system";
  if (t.dataset.view === "system") loadSystem();
}));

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

// ---------- start ----------
setInterval(() => { if (!$("#app").hidden) loadStats().catch(() => {}); }, 30000);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
api("/api/me").then(r => { state.csrf = r.csrf; showApp(); }).catch(showLogin);
