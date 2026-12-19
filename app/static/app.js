/* RhinoDocs web client. Plain JS, no build step, CSP-safe (no inline handlers). */
"use strict";
const S = { me: null, types: [], orgs: [], brand: "RhinoDocs", version: "" };
const $ = (s, r = document) => r.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const md = t => DOMPurify.sanitize(marked.parse(t || ""));
const canEdit = () => S.me && S.me.role !== "viewer";
const isAdmin = () => S.me && S.me.role === "admin";
const typeBy = slug => S.types.find(t => t.slug === slug);
const fmt = d => d ? new Date(d.endsWith("Z") ? d : d + "Z").toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
const fmtD = d => d ? new Date(d.endsWith("Z") ? d : d + "Z").toLocaleDateString([], { dateStyle: "medium" }) : "";
const ago = d => {
  if (!d) return ""; const s = (Date.now() - new Date(d.endsWith("Z") ? d : d + "Z")) / 1000;
  if (s < 60) return "just now"; if (s < 3600) return Math.floor(s / 60) + "m ago"; if (s < 86400) return Math.floor(s / 3600) + "h ago";
  if (s < 86400 * 30) return Math.floor(s / 86400) + "d ago"; return fmtD(d);
};
const singular = n => n.replace(/ies$/, "y").replace(/s$/, "").replace(/ & Licensing$/, "").replace(/^Internet \/ WAN$/, "WAN Circuit");

/* ---------- icons (Lucide, self-hosted sprite) */
const ICONS = new Set(["layout-dashboard", "building-2", "book-open", "key-round", "server", "user", "map-pin", "network", "globe", "radio-tower", "lock", "package", "hard-drive", "handshake", "settings", "search", "plus", "pencil", "trash-2", "printer", "download", "copy", "eye", "eye-off", "refresh-cw", "link-2", "unlink", "x", "check", "triangle-alert", "clock", "file-text", "folder", "history", "log-out", "sun", "moon", "users", "puzzle", "plug", "key-square", "scroll-text", "archive", "chevron-right", "dices", "external-link", "box", "monitor", "laptop", "cctv", "wifi", "router", "smartphone", "cloud", "cpu", "factory", "mail", "shield", "database", "wrench", "tag", "phone", "circle-check", "circle-alert", "info", "arrow-up-right", "shield-check", "calendar-clock", "file-plus", "list-checks"]);
const TYPE_ICONS = ["box", "printer", "cctv", "wifi", "router", "monitor", "laptop", "smartphone", "phone", "cloud", "cpu", "database", "server", "shield", "factory", "mail", "wrench", "tag", "package", "globe"];
const ic = (n, c = "") => `<svg class="ic ${c}" aria-hidden="true"><use href="/static/icons.svg#i-${ICONS.has(n) ? n : "box"}"/></svg>`;
const KIND_ICON = { org: "building-2", password: "key-round", document: "file-text" };

/* ---------- theme */
const getTheme = () => { try { return localStorage.getItem("rd-theme") || "light"; } catch { return "light"; } };
const applyTheme = t => { document.documentElement.dataset.theme = t; try { localStorage.setItem("rd-theme", t); } catch { } };
applyTheme(getTheme());

/* ---------- small renderers */
const scoreCol = s => s >= 80 ? "var(--ok)" : s >= 50 ? "var(--warn)" : "var(--bad)";
const score = s => `<span class="score" title="Documentation health ${s}/100"><span class="ring" style="--v:${s};--c:${scoreCol(s)}"></span>${s}</span>`;
const daysBadge = d => d < 0 ? `<span class="badge bad">Expired ${-d}d ago</span>` : `<span class="badge ${d <= 30 ? "warn" : "ok"}">${d === 0 ? "Today" : "In " + d + "d"}</span>`;
const empty = (msg, icon = "info") => `<div class="empty">${ic(icon)}${msg}</div>`;
const card = (title, body, { actions = "", meta = "", flush = false } = {}) =>
  `<div class="card">${title ? `<div class="card-h"><h2>${title}</h2><div class="row">${meta ? `<span class="meta">${meta}</span>` : ""}${actions}</div></div>` : ""}<div class="card-b ${flush ? "flush" : ""}">${body}</div></div>`;
const crumbs = list => `<div class="crumbs">${list.map(([l, h]) => h ? `<a href="${h}">${esc(l)}</a>` : `<span>${esc(l)}</span>`).join(ic("chevron-right"))}</div>`;
const pageHead = ({ trail, title, icon, sub, actions = "", extra = "" }) =>
  `<div class="page-head"><div>${trail ? crumbs(trail) : ""}<h1>${icon ? `<span class="title-ic">${ic(icon)}</span>` : ""}${title}${extra}</h1>${sub ? `<div class="sub">${sub}</div>` : ""}</div><div class="row">${actions}</div></div>`;
const btn = (label, act, attrs = "", cls = "", icon = "") => `<a class="btn ${cls}" data-act="${act}" ${attrs}>${icon ? ic(icon) : ""}${label}</a>`;
const lbtn = (label, href, cls = "", icon = "", extra = "") => `<a class="btn ${cls}" href="${href}" ${extra}>${icon ? ic(icon) : ""}${label}</a>`;
const copyBtn = v => `<a class="icon-link" data-act="copy" data-v="${esc(v)}" title="Copy">${ic("copy", "sm")}</a>`;
const safeUrl = u => /^https?:\/\//i.test(u) ? u : "https://" + u;

async function api(method, path, body) {
  const opt = { method, headers: { "X-RhinoDocs": "1" }, credentials: "same-origin" };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  if (r.status === 401 && !path.startsWith("/api/auth/") && S.me) { S.me = null; boot(); throw new Error("Your session has expired. Sign in again."); }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(data && data.detail ? (typeof data.detail === "string" ? data.detail : "Some fields are invalid.") : `Request failed (${r.status})`);
  return data;
}
const GET = p => api("GET", p), POST = (p, b) => api("POST", p, b || {}), PUT = (p, b) => api("PUT", p, b), DEL = p => api("DELETE", p);

function toast(msg, err) {
  const d = document.createElement("div"); if (err) d.className = "err";
  d.innerHTML = ic(err ? "circle-alert" : "circle-check") + `<span>${esc(msg)}</span>`;
  $("#toast").appendChild(d); setTimeout(() => d.remove(), 3500);
}
async function safe(fn) { try { return await fn(); } catch (e) { toast(e.message, true); } }

function modal(html, wide) {
  $("#modal-root").innerHTML = `<div class="modal-bg" data-act="bgclose"><div class="modal ${wide ? "wide" : ""}" role="dialog">${html}</div></div>`;
  const first = $("#modal-root .modal-b input:not([type=hidden]):not([readonly]),#modal-root .modal-b textarea,#modal-root .modal-b select"); if (first) first.focus();
}
const formModal = (title, form, body, { submit = "Save", wide = false } = {}) => modal(
  `<form data-form="${form}"><div class="modal-h"><h2>${title}</h2><a class="btn ghost icon" data-act="close" title="Close">${ic("x")}</a></div>
   <div class="modal-b">${body}</div><div class="modal-f"><a class="btn" data-act="close">Cancel</a><button class="btn primary">${submit}</button></div></form>`, wide);
const closeModal = () => { $("#modal-root").innerHTML = ""; };
async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied to clipboard"); }
  catch { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); toast("Copied to clipboard"); }
}
function formData(form) {
  const o = {};
  form.querySelectorAll("[name]").forEach(el => {
    if (el.type === "radio" && !el.checked) return;
    const v = el.type === "checkbox" ? el.checked : el.type === "number" ? (el.value === "" ? "" : Number(el.value)) : el.value;
    if (el.name.startsWith("d.")) (o.data = o.data || {})[el.name.slice(2)] = v; else o[el.name] = v;
  });
  return o;
}

/* ---------- event delegation */
const A = {}, F = {}, INIT = {};
document.addEventListener("click", e => {
  const el = e.target.closest("[data-act]");
  if (el) {
    if (el.dataset.act === "bgclose" && e.target !== el) return;
    e.preventDefault(); e.stopPropagation(); const fn = A[el.dataset.act]; if (fn) safe(() => fn(el, e)); return;
  }
  const nav = e.target.closest("[data-href]");
  if (nav && !e.target.closest("a[href]")) location.hash = nav.dataset.href;
});
document.addEventListener("submit", e => {
  const f = e.target.closest("form[data-form]"); if (!f) return;
  e.preventDefault(); const fn = F[f.dataset.form]; if (fn) safe(() => fn(f, formData(f)));
});
A.close = closeModal; A.bgclose = closeModal;
A.copy = el => copy(el.dataset.v);
A.print = () => window.print();
A.theme = () => { applyTheme(getTheme() === "dark" ? "light" : "dark"); renderTopRight(); };
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); const q = $(".search input"); if (q) { q.focus(); q.select(); } }
  if (e.key === "Escape") { closeModal(); hideResults(); }
});

/* ---------- boot & auth */
async function boot() {
  const st = await GET("/api/setup");
  S.brand = st.brand; S.version = st.version; document.title = st.brand;
  if (st.needs_setup) return renderAuth("setup");
  try { S.me = await api("GET", "/api/auth/me"); } catch { S.me = null; }
  if (!S.me) return renderAuth("login");
  await refreshMeta(); renderShell(); route();
}
async function refreshMeta() { [S.types, S.orgs] = await Promise.all([GET("/api/types"), GET("/api/orgs")]); }

function renderAuth(mode, err) {
  const setup = mode === "setup", code = mode === "code";
  $("#app").innerHTML = `<div class="auth"><div class="auth-brand">
    <div class="brand"><img src="/static/logo.png" alt=""><div>${esc(S.brand)}<span>by RhinoPCTec</span></div></div>
    <div><h2>Every client environment, documented and searchable.</h2><p>Assets, credentials, networks, procedures and renewals in one place, so any technician can pick up any ticket.</p></div>
    <div class="foot">${esc(S.brand)} ${esc(S.version)}</div></div>
  <div class="auth-form"><form data-form="${mode}">
    <h1>${setup ? "Create the administrator" : code ? "Enter your code" : "Sign in"}</h1><div class="sub">${code ? "Open your authenticator app to get the 6-digit code." : setup ? "This account will manage users and settings." : "Use your RhinoDocs account."}</div>
    ${err ? `<div class="alert">${ic("circle-alert")}${esc(err)}</div>` : ""}
    ${setup ? `<div class="f"><label>Full name</label><input name="name" required autocomplete="name"></div>` : ""}
    ${code ? `<div class="f"><label>Code</label><input name="code" required autocomplete="one-time-code" spellcheck="false"><div class="hint">Lost your phone? Enter a recovery code instead.</div></div>` : `
    <div class="f"><label>Email</label><input name="email" type="email" required autocomplete="username"></div>
    <div class="f"><label>Password</label><input name="password" type="password" ${setup ? 'minlength="10" autocomplete="new-password"' : 'autocomplete="current-password"'} required>${setup ? `<div class="hint">At least 10 characters.</div>` : ""}</div>`}
    <button class="btn primary block">${setup ? "Create account" : "Sign in"}</button>
    ${code ? `<p style="text-align:center"><a href="#" data-act="loginRestart">Use a different account</a></p>` : ""}</form></div></div>`;
  const f = $(".auth-form input"); if (f) f.focus();
}
let pendingLogin = null; // email and password, held only while waiting for the code
F.login = async (f, d) => {
  try {
    const r = await api("POST", "/api/auth/login", d);
    if (r.code_required) { pendingLogin = d; return renderAuth("code"); }
    boot();
  } catch (e) { renderAuth("login", e.message); }
};
F.code = async (f, d) => {
  if (!pendingLogin) return renderAuth("login");
  try { await api("POST", "/api/auth/login", { ...pendingLogin, code: d.code }); pendingLogin = null; boot(); }
  catch (e) { renderAuth("code", e.message); }
};
A.loginRestart = () => { pendingLogin = null; renderAuth("login"); };
F.setup = async (f, d) => { try { await POST("/api/setup", d); boot(); } catch (e) { renderAuth("setup", e.message); } };
A.logout = async () => { await POST("/api/auth/logout"); S.me = null; location.hash = ""; boot(); };

/* ---------- shell */
function renderShell() {
  $("#app").innerHTML = `<div class="layout"><aside class="side">
    <div class="brand"><img src="/static/logo.png" alt=""><div>${esc(S.brand)}<span>IT Documentation</span></div></div>
    <nav class="nav" id="nav"></nav><div class="side-foot"><span>${esc(S.brand)} ${esc(S.version)}</span><span>RhinoPCTec</span></div></aside>
    <div class="main"><header class="top"><div class="search">${ic("search")}<input placeholder="Search hostnames, IPs, serials, documents…" autocomplete="off" spellcheck="false"><kbd>Ctrl K</kbd><div class="results" hidden></div></div>
    <div class="top-right" id="topright"></div></header><main class="content" id="content"></main></div></div>`;
  renderNav(); renderTopRight();
  const q = $(".search input"); let t;
  q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => quickSearch(q.value), 160); });
  q.addEventListener("keydown", e => {
    const items = [...document.querySelectorAll(".results a")]; let i = items.findIndex(a => a.classList.contains("sel"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); items.forEach(a => a.classList.remove("sel")); i = e.key === "ArrowDown" ? Math.min(i + 1, items.length - 1) : Math.max(i - 1, 0); if (items[i]) items[i].classList.add("sel"); }
    if (e.key === "Enter") { e.preventDefault(); const s = items[i]; location.hash = s ? s.getAttribute("href") : "#/search/" + encodeURIComponent(q.value); hideResults(); q.blur(); }
  });
  document.addEventListener("click", e => { if (!e.target.closest(".search")) hideResults(); });
}
function renderTopRight() {
  const initials = (S.me.name || S.me.email).split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join("");
  $("#topright").innerHTML = `<a class="btn ghost icon" data-act="theme" title="Switch to ${getTheme() === "dark" ? "light" : "dark"} theme">${ic(getTheme() === "dark" ? "sun" : "moon")}</a>
    <a class="btn ghost" href="#/profile" title="${esc(S.me.email)} (${esc(S.me.role)})"><span class="avatar">${esc(initials)}</span>${esc(S.me.name || S.me.email)}</a>
    <a class="btn ghost icon" data-act="logout" title="Sign out">${ic("log-out")}</a>`;
}
function renderNav() {
  const h = location.hash || "#/";
  const on = href => h === href || (href !== "#/" && h.startsWith(href + "/"));
  const L = (href, icon, label, count) => `<a href="${href}" class="${on(href) ? "on" : ""}">${ic(icon)}<span>${esc(label)}</span>${count !== undefined ? `<span class="count">${count}</span>` : ""}</a>`;
  $("#nav").innerHTML = L("#/", "layout-dashboard", "Dashboard") + L("#/orgs", "building-2", "Organizations", S.orgs.length) + L("#/kb", "book-open", "Knowledge Base") + L("#/vault", "key-round", "Passwords") +
    `<div class="sec">Asset types</div>` + S.types.map(t => L("#/all/" + t.slug, t.icon, t.name)).join("") +
    (isAdmin() ? `<div class="sec">Settings</div>` + L("#/admin", "settings", "Administration") : "") +
    (S.orgs.length ? `<div class="sec">Organizations</div>` + S.orgs.slice(0, 30).map(o => `<a href="#/org/${o.id}" class="${on("#/org/" + o.id) ? "on" : ""}"><span class="org-dot" style="background:${scoreCol(o.health)}"></span><span>${esc(o.name)}</span></a>`).join("") : "");
}
const hideResults = () => { const r = $(".results"); if (r) r.hidden = true; };
const hrefFor = (kind, id) => ({ record: "#/record/", password: "#/password/", document: "#/doc/", org: "#/org/" }[kind] + id);
async function quickSearch(q) {
  const box = $(".results"); if (q.trim().length < 2) { box.hidden = true; return; }
  const res = await GET("/api/search?q=" + encodeURIComponent(q));
  box.innerHTML = res.length ? res.slice(0, 12).map(r => `<a href="${hrefFor(r.kind, r.id)}">${ic(r.icon)}<div>${esc(r.label)}${r.archived ? ' <span class="badge">Archived</span>' : ""}<small>${esc(r.sub)}</small></div></a>`).join("") +
    `<a class="foot" href="#/search/${encodeURIComponent(q)}">${res.length === 1 ? "Open result page" : "View all " + res.length + " results"}</a>` : empty(`No matches for “${esc(q)}”`, "search");
  box.hidden = false;
}

/* ---------- router */
window.addEventListener("hashchange", () => { if (S.me) { closeModal(); hideResults(); renderNav(); route(); } });
async function route() {
  const p = (location.hash.replace(/^#\/?/, "") || "").split("/").map(decodeURIComponent);
  const c = $("#content"); c.innerHTML = "";
  const R = {
    "": pageDashboard, orgs: pageOrgs, org: () => pageOrg(+p[1], p[2] || "overview"), record: () => pageRecord(+p[1]),
    kb: pageKB, doc: () => (p[2] === "edit" ? pageDocEdit(+p[1]) : pageDoc(+p[1])), newdoc: () => pageDocEdit(null, p[1]),
    vault: pageVault, password: () => pagePassword(+p[1]), all: () => pageAll(p[1]), search: () => pageSearch(p[1] || ""),
    admin: () => pageAdmin(p[1] || "users"), profile: pageProfile,
  };
  await safe(async () => {
    c.innerHTML = await (R[p[0]] || pageDashboard)();
    c.querySelectorAll("[data-init]").forEach(el => INIT[el.dataset.init] && INIT[el.dataset.init](el));
    window.scrollTo(0, 0);
  });
}

/* ---------- dashboard */
const VERBS = { create: "created", update: "updated", delete: "deleted", reveal: "viewed password", reviewed: "reviewed" };
const activity = list => list.length ? `<table>${list.map(a => `<tr><td class="nowrap muted small" style="width:110px" title="${esc(fmt(a.ts))}">${ago(a.ts)}</td><td class="strong" style="width:220px">${esc(a.user)}</td><td>${esc(VERBS[a.action] || a.action)} ${a.action === "reveal" ? "" : esc(a.kind)} <b>${esc(a.detail)}</b></td><td class="muted">${esc(a.org_name || "")}</td></tr>`).join("")}</table>` : empty("No activity yet.");
function expTable(list, showOrg) {
  return list.length ? `<table>${list.map(e => `<tr class="click" data-href="#/record/${e.record_id}"><td><span class="cell-ic">${ic(e.icon)}<span><b>${esc(e.name)}</b><div class="small muted">${esc(e.field)}</div></span></span></td>${showOrg ? `<td>${esc(e.org_name)}</td>` : ""}<td class="nowrap">${esc(e.date)}</td><td class="num">${daysBadge(e.days_left)}</td></tr>`).join("")}</table>` : empty("Nothing expires in the next 60 days.", "calendar-clock");
}
async function pageDashboard() {
  const d = await GET("/api/dashboard"), t = d.totals, expired = d.expirations.filter(e => e.days_left < 0).length;
  const stat = (n, l, href, icon) => `<a class="stat" href="${href}"><div class="l">${ic(icon, "sm")}${l}</div><div class="n">${n}</div></a>`;
  return pageHead({ title: "Dashboard", sub: `Signed in as ${esc(S.me.name || S.me.email)}`, actions: canEdit() ? btn("New organization", "newOrg", "", "primary", "plus") : "" }) +
    `<div class="stats">${stat(t.organizations, "Organizations", "#/orgs", "building-2")}${stat(t.records, "Assets", "#/all/configuration", "server")}${stat(t.passwords, "Passwords", "#/vault", "key-round")}${stat(t.documents, "Documents", "#/kb", "file-text")}
    ${stat(`${d.expirations.length}${expired ? ` <small>${expired} expired</small>` : ""}`, "Renewals due (60d)", "#/", "calendar-clock")}${stat(d.rotation_due.length, "Rotations overdue", "#/vault", "refresh-cw")}</div>
    <div class="grid g2">
      ${card("Documentation health", d.health.length ? `<table><tr><th>Organization</th><th>Score</th><th style="width:40%"></th></tr>${d.health.map(h => `<tr class="click" data-href="#/org/${h.org_id}"><td class="strong">${esc(h.name)}</td><td>${score(h.score)}</td><td><div class="bar"><i style="width:${h.score}%;background:${scoreCol(h.score)}"></i></div></td></tr>`).join("")}</table>` : empty("Add an organization to start tracking documentation health.", "building-2"), { flush: true, meta: "Lowest first" })}
      ${card("Upcoming renewals", expTable(d.expirations, true), { flush: true, meta: "Next 60 days" })}
      ${card("Password rotation", d.rotation_due.length ? `<table>${d.rotation_due.map(p => `<tr class="click" data-href="#/password/${p.id}"><td><span class="cell-ic">${ic("key-round")}<b>${esc(p.name)}</b></span></td><td>${esc(p.org_name)}</td><td class="num"><span class="badge bad">Due ${esc(p.rotation_due)}</span></td></tr>`).join("")}</table>` : empty("No passwords are overdue for rotation.", "shield-check"), { flush: true })}
      ${card("Documents due for review", d.stale_docs.length ? `<table>${d.stale_docs.map(x => `<tr class="click" data-href="#/doc/${x.id}"><td><span class="cell-ic">${ic("file-text")}<b>${esc(x.title)}</b></span></td><td>${esc(x.org_name)}</td><td class="num muted small">Updated ${fmtD(x.updated)}</td></tr>`).join("")}</table>` : empty("All documents are within their review window.", "list-checks"), { flush: true })}
    </div><div style="margin-top:16px">${card("Recent activity", activity(d.recent), { flush: true })}</div>`;
}

/* ---------- organizations */
async function pageOrgs() {
  S.orgs = await GET("/api/orgs"); renderNav();
  return pageHead({ title: "Organizations", sub: `${S.orgs.length} total`, actions: canEdit() ? btn("New organization", "newOrg", "", "primary", "plus") : "" }) +
    `<div class="toolbar"><input placeholder="Filter organizations" data-init="filter"></div>` +
    card("", S.orgs.length ? `<table class="filterable"><tr><th>Name</th><th>Type</th><th>Status</th><th class="num">Assets</th><th>Health</th><th>Updated</th></tr>
    ${S.orgs.map(o => `<tr class="click" data-href="#/org/${o.id}"><td><b>${esc(o.name)}</b> <span class="muted small">${esc(o.short_name)}</span></td><td>${esc(o.org_type)}</td><td><span class="badge ${o.status === "Active" ? "ok" : ""}">${esc(o.status)}</span></td><td class="num">${o.record_count}</td><td>${score(o.health)}</td><td class="muted small">${fmtD(o.updated)}</td></tr>`).join("")}</table>`
      : empty("No organizations yet. Create one for your own company (type Internal) and one per client.", "building-2"), { flush: true });
}
function orgForm(o = {}) {
  const sel = (n, opts, v) => `<select name="${n}">${opts.map(x => `<option ${x === v ? "selected" : ""}>${x}</option>`).join("")}</select>`;
  formModal(o.id ? "Edit organization" : "New organization", "saveOrg", `<input type="hidden" name="id" value="${o.id || ""}">
  <div class="formgrid"><div class="f"><label>Name</label><input name="name" required value="${esc(o.name)}"></div>
  <div class="f"><label>Short name</label><input name="short_name" value="${esc(o.short_name)}" placeholder="e.g. ACME"></div>
  <div class="f"><label>Type</label>${sel("org_type", ["Client", "Internal", "Prospect", "Vendor", "Partner"], o.org_type || "Client")}</div>
  <div class="f"><label>Status</label>${sel("status", ["Active", "Onboarding", "Inactive", "Offboarded"], o.status || "Active")}</div>
  <div class="f wide"><label>Description</label><textarea name="description">${esc(o.description)}</textarea></div>
  <div class="f wide"><label>Quick notes</label><textarea name="quick_notes" placeholder="After-hours number, alarm codes, VIP users, known quirks">${esc(o.quick_notes)}</textarea><div class="hint">Shown at the top of the organization. Markdown supported.</div></div></div>`, { submit: o.id ? "Save changes" : "Create organization" });
}
A.newOrg = () => orgForm();
A.editOrg = async el => orgForm(await GET("/api/orgs/" + el.dataset.id));
F.saveOrg = async (f, d) => {
  const id = d.id; delete d.id;
  const o = id ? await PUT("/api/orgs/" + id, d) : await POST("/api/orgs", d);
  closeModal(); await refreshMeta(); renderNav(); toast(id ? "Organization updated" : "Organization created");
  if (location.hash === "#/org/" + o.id) route(); else location.hash = "#/org/" + o.id;
};
A.delOrg = async el => {
  const name = prompt(`Deleting "${el.dataset.name}" removes all of its assets, passwords and documents. This cannot be undone.\n\nType the organization name to confirm:`);
  if (name === null) return; if (name !== el.dataset.name) return toast("Name didn't match. Nothing was deleted.", true);
  await DEL("/api/orgs/" + el.dataset.id); await refreshMeta(); toast("Organization deleted"); location.hash = "#/orgs";
};

async function pageOrg(id, tab) {
  const o = await GET("/api/orgs/" + id);
  const tabs = [["overview", "Overview", "", "layout-dashboard"]].concat(S.types.map(t => [t.slug, t.name, o.counts[t.slug] || 0, t.icon]))
    .concat([["passwords", "Passwords", o.counts.passwords, "key-round"], ["documents", "Documents", o.counts.documents, "file-text"]]);
  const head = pageHead({
    trail: [["Organizations", "#/orgs"], [o.org_type]], title: esc(o.name), icon: "building-2", extra: `<span style="font-size:13.5px;font-weight:500;margin-left:4px">${score(o.health.score)}</span>`,
    actions: (canEdit() ? btn("Edit", "editOrg", `data-id="${id}"`, "", "pencil") : "") + lbtn("Export handbook", `/api/orgs/${id}/export.md`, "", "download", "download") +
      (isAdmin() ? btn("Delete", "delOrg", `data-id="${id}" data-name="${esc(o.name)}"`, "danger", "trash-2") : "")
  }) + `<div class="tabs">${tabs.map(([k, l, n, i]) => `<a href="#/org/${id}/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${esc(l)}${n !== "" ? `<span class="n">${n}</span>` : ""}</a>`).join("")}</div>`;
  if (tab === "overview") return head + orgOverview(o);
  if (tab === "passwords") return head + await passwordsTable(id);
  if (tab === "documents") return head + await docsList(id);
  return head + await recordsTable(tab, id);
}
function orgOverview(o) {
  const h = o.health, p = h.parts;
  const meter = (l, v) => `<div class="meter"><span>${l}</span><div class="bar"><i style="width:${v}%;background:${scoreCol(v)}"></i></div><span class="v">${v}%</span></div>`;
  const findHref = f => ["record", "password", "document"].includes(f.kind) ? hrefFor(f.kind, f.id) : f.kind === "type" ? `#/org/${o.id}/${f.id}` : f.kind === "documents" ? `#/org/${o.id}/documents` : "";
  const sevLabel = { high: "High", medium: "Medium", low: "Low" };
  return `${o.quick_notes ? `<div class="callout">${ic("info")}<div class="md-body">${md(o.quick_notes)}</div></div>` : ""}
  ${o.description ? `<p class="muted" style="margin:-4px 0 16px">${esc(o.description)}</p>` : ""}
  <div class="stats">${S.types.map(t => `<a class="stat" href="#/org/${o.id}/${t.slug}"><div class="l">${ic(t.icon, "sm")}${esc(t.name)}</div><div class="n">${o.counts[t.slug] || 0}</div></a>`).join("")}
   <a class="stat" href="#/org/${o.id}/passwords"><div class="l">${ic("key-round", "sm")}Passwords</div><div class="n">${o.counts.passwords}</div></a><a class="stat" href="#/org/${o.id}/documents"><div class="l">${ic("file-text", "sm")}Documents</div><div class="n">${o.counts.documents}</div></a></div>
  <div class="grid g2">
   ${card("Documentation health", `<div class="card-b" style="padding:12px 16px">${meter("Required fields", p.completeness)}${meter("Core areas covered", p.coverage)}${meter("Documents reviewed", p.documents)}${meter("Passwords rotated", p.passwords)}${meter("Nothing expired", p.expirations)}</div>
     ${h.findings.length ? `<table><tr><th style="width:90px">Priority</th><th>Action item</th></tr>${h.findings.slice(0, 15).map(f => { const href = findHref(f); return `<tr ${href ? `class="click" data-href="${href}"` : ""}><td><span class="badge ${f.severity}">${sevLabel[f.severity]}</span></td><td>${esc(f.text)}</td></tr>`; }).join("")}</table>` : empty("No open action items.", "circle-check")}`, { flush: true, meta: `${h.score} / 100` })}
   <div>${o.tickets.length ? card("Open tickets", `<table>${o.tickets.slice(0, 25).map(t => `<tr><td class="muted small nowrap">${esc(t.number)}</td><td>${/^https?:\/\//i.test(t.url) ? `<a href="${esc(t.url)}" target="_blank" rel="noopener noreferrer">${esc(t.title)}</a>` : esc(t.title)}</td><td class="num nowrap"><span class="badge">${esc(t.state)}</span></td></tr>`).join("")}</table>`, { flush: true, meta: `${o.tickets.length} open` }) + '<div style="height:16px"></div>' : ""}${card("Renewals", expTable(o.expirations), { flush: true, meta: "Expired or due within 60 days" })}</div></div>`;
}

/* ---------- records */
async function refNames(orgId, t) {
  const slugs = [...new Set(t.fields.filter(f => f.type === "ref").map(f => f.ref))]; const map = {};
  await Promise.all(slugs.map(async s => (await GET(`/api/records?type=${s}${orgId ? "&org_id=" + orgId : ""}`)).forEach(r => map[r.id] = r.name)));
  return map;
}
const MONO_KEYS = /(^ip$|_ip|ips|mac|serial|asset_tag|hostname|cidr|gateway|dns|vlan|circuit|rmm_id|snipeit_id|account_number)/;
function cell(f, v, refs) {
  if (v === undefined || v === null || v === "") return `<span class="empty-v">—</span>`;
  if (f.type === "bool") return v ? ic("check", "sm") : "";
  if (f.type === "ref") return refs[v] ? `<a href="#/record/${esc(v)}">${esc(refs[v])}</a>` : esc(v);
  if (f.type === "url") return `<a href="${esc(safeUrl(v))}" target="_blank" rel="noopener noreferrer">${esc(v)} ${ic("arrow-up-right", "sm")}</a>`;
  if (f.type === "email") return `<a href="mailto:${esc(v)}">${esc(v)}</a>`;
  if (f.type === "phone") return `<a href="tel:${esc(v)}">${esc(v)}</a>`;
  if (f.type === "date" && f.expiry) { const d = Math.round((new Date(v) - new Date(new Date().toDateString())) / 864e5); return `<span class="nowrap">${esc(v)}</span> ${d <= 60 ? daysBadge(d) : ""}`; }
  if (f.type === "textarea") return `<div class="pre">${esc(v)}</div>`;
  if (f.type === "ip" || MONO_KEYS.test(f.key)) return `<span class="mono">${esc(v)}</span> ${copyBtn(v)}`;
  return esc(v);
}
async function recordsTable(slug, orgId, global) {
  const t = typeBy(slug); if (!t) return empty("This asset type doesn't exist.");
  const showArch = sessionStorage.getItem("arch") === "1";
  const [rows, refs] = await Promise.all([GET(`/api/records?type=${slug}${orgId ? "&org_id=" + orgId : ""}${showArch ? "&archived=true" : ""}`), refNames(orgId, t)]);
  const cols = t.fields.filter(f => f.list).slice(0, 7);
  return `<div class="toolbar"><input placeholder="Filter ${esc(t.name.toLowerCase())}" data-init="filter">
   <div class="row">${btn(showArch ? "Show active" : "Show archived", "toggleArch", "", "ghost sm", "archive")}${canEdit() && orgId ? btn("Add " + singular(t.name).toLowerCase(), "newRecord", `data-type="${slug}" data-org="${orgId}"`, "primary", "plus") : ""}</div></div>` +
    card("", rows.length ? `<table class="filterable"><tr><th>Name</th>${global ? "<th>Organization</th>" : ""}${cols.map(f => `<th>${esc(f.label)}</th>`).join("")}<th>Updated</th></tr>
  ${rows.map(r => `<tr class="click" data-href="#/record/${r.id}"><td><b>${esc(r.name)}</b>${r.source !== "manual" ? ` <span class="badge" title="Synced from ${esc(r.source)}">${esc(r.source)}</span>` : ""}</td>${global ? `<td>${esc(r.org_name)}</td>` : ""}${cols.map(f => `<td>${cell(f, r.data[f.key], refs)}</td>`).join("")}<td class="muted small nowrap" title="${esc(fmt(r.updated))}">${ago(r.updated)}</td></tr>`).join("")}</table>`
      : empty(showArch ? `No archived ${esc(t.name.toLowerCase())}.` : `No ${esc(t.name.toLowerCase())} yet.`, t.icon), { flush: true });
}
A.toggleArch = () => { sessionStorage.setItem("arch", sessionStorage.getItem("arch") === "1" ? "0" : "1"); route(); };
INIT.filter = el => el.addEventListener("input", () => {
  const q = el.value.toLowerCase(); document.querySelectorAll("table.filterable tr.click").forEach(tr => tr.hidden = !tr.textContent.toLowerCase().includes(q));
});
async function pageAll(slug) {
  const t = typeBy(slug);
  return pageHead({ title: t ? esc(t.name) : "", icon: t && t.icon, sub: "All organizations" }) + await recordsTable(slug, null, true);
}

async function fieldInput(f, v, orgId) {
  const name = "d." + f.key; v = v ?? "";
  switch (f.type) {
    case "textarea": return `<textarea name="${name}">${esc(v)}</textarea>`;
    case "bool": return `<label class="check"><input type="checkbox" name="${name}" ${v ? "checked" : ""}> Yes</label>`;
    case "select": return `<select name="${name}"><option value="">Select…</option>${(f.options || []).map(o => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    case "ref": { const recs = await GET(`/api/records?type=${f.ref}&org_id=${orgId}`); return `<select name="${name}"><option value="">None</option>${recs.map(r => `<option value="${r.id}" ${String(r.id) === String(v) ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>`; }
    case "date": return `<input type="date" name="${name}" value="${esc(v)}">`;
    case "number": return `<input type="number" name="${name}" value="${esc(v)}">`;
    case "email": return `<input type="email" name="${name}" value="${esc(v)}">`;
    default: return `<input name="${name}" value="${esc(v)}" ${f.type === "url" ? 'placeholder="https://"' : ""} ${f.type === "ip" || MONO_KEYS.test(f.key) ? 'class="mono" spellcheck="false"' : ""}>`;
  }
}
async function recordForm(t, orgId, r = { data: {} }) {
  const inputs = await Promise.all(t.fields.map(async f => `<div class="f ${f.type === "textarea" ? "wide" : ""}"><label>${esc(f.label)}${f.required ? ' <span class="faint">(required)</span>' : ""}</label>${await fieldInput(f, r.data[f.key], orgId)}</div>`));
  formModal(`${r.id ? "Edit" : "New"} ${esc(singular(t.name).toLowerCase())}`, "saveRecord", `
  <input type="hidden" name="id" value="${r.id || ""}"><input type="hidden" name="org_id" value="${orgId}"><input type="hidden" name="type" value="${t.slug}">
  <div class="formgrid"><div class="f wide"><label>Name</label><input name="name" required value="${esc(r.name)}"></div>${inputs.join("")}
  <div class="f wide"><label>Tags</label><input name="tags" value="${esc(r.tags)}" placeholder="Comma separated"></div></div>
  ${r.id ? `<label class="check"><input type="checkbox" name="archived" ${r.archived ? "checked" : ""}> Archived (hidden from lists and health score)</label>` : ""}`, { wide: true, submit: r.id ? "Save changes" : "Create" });
}
A.newRecord = el => recordForm(typeBy(el.dataset.type), +el.dataset.org);
A.editRecord = async el => { const r = await GET("/api/records/" + el.dataset.id); recordForm(typeBy(r.type), r.org_id, r); };
F.saveRecord = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = +d.org_id; d.archived = !!d.archived;
  const r = id ? await PUT("/api/records/" + id, d) : await POST("/api/records", d);
  closeModal(); toast(id ? "Changes saved" : "Record created"); if (location.hash === "#/record/" + r.id) route(); else location.hash = "#/record/" + r.id;
};
A.delRecord = async el => {
  if (!confirm("Delete this record permanently?\n\nTo keep its history, edit it and mark it Archived instead.")) return;
  const r = await GET("/api/records/" + el.dataset.id); await DEL("/api/records/" + el.dataset.id); toast("Record deleted"); location.hash = `#/org/${r.org_id}/${r.type}`;
};
async function pageRecord(id) {
  const r = await GET("/api/records/" + id), t = typeBy(r.type), refs = await refNames(r.org_id, t);
  return pageHead({
    trail: [[r.org_name, "#/org/" + r.org_id], [t.name, `#/org/${r.org_id}/${r.type}`]], title: esc(r.name), icon: t.icon,
    extra: r.archived ? ` <span class="badge">Archived</span>` : "", sub: `Updated ${fmt(r.updated)} by ${esc(r.updated_by)}${r.source !== "manual" ? ` · Source: ${esc(r.source)}` : ""}`,
    actions: (canEdit() ? btn("Edit", "editRecord", `data-id="${id}"`, "", "pencil") : "") + btn("Print", "print", "", "", "printer") + (canEdit() ? btn("Delete", "delRecord", `data-id="${id}"`, "danger", "trash-2") : "")
  }) + `<div class="grid side-panel">${card("Details", `<div class="fields">${t.fields.map(f => `<div class="k">${esc(f.label)}</div><div>${cell(f, r.data[f.key], refs)}</div>`).join("")}
   <div class="k">Tags</div><div>${r.tags ? r.tags.split(",").map(x => `<span class="badge">${esc(x.trim())}</span>`).join(" ") : '<span class="empty-v">—</span>'}</div></div>`, { flush: true })}
  <div>${servicesCard(r)}${await relationsCard("record", id)}</div></div>`;
}

function servicesCard(r) {
  const id = k => String(r.data[k] || "").replace(/\s/g, ""), remote = [];
  const open = (label, href, v) => `<tr><td class="strong">${label}</td><td class="mono small">${esc(v)} ${copyBtn(v)}</td><td class="num">${href ? `<a class="btn sm primary" href="${esc(href)}" ${href.startsWith("http") ? 'target="_blank" rel="noopener noreferrer"' : ""}>Connect</a>` : ""}</td></tr>`;
  if (id("teamviewer_id")) remote.push(open("TeamViewer", "https://start.teamviewer.com/" + encodeURIComponent(id("teamviewer_id")), id("teamviewer_id")));
  if (id("anydesk_id")) remote.push(open("AnyDesk", "anydesk:" + encodeURIComponent(id("anydesk_id")), id("anydesk_id")));
  if (id("anyviewer_id")) remote.push(open("AnyViewer", "", id("anyviewer_id")));
  const links = (r.links || []).map(l => `<tr><td class="strong">${esc(l.service)} <span class="small muted" style="font-weight:400">${ago(l.seen)}</span><div style="margin-top:3px">${l.detail ? `<span class="badge ${STATE_TONE[l.state] || ""}" style="white-space:normal;text-align:left;height:auto">${esc(l.detail)}</span>` : ""}</div></td><td class="num">${/^https?:\/\//i.test(l.url) ? `<a class="btn sm ${l.kind === "rhinoconnect" ? "primary" : ""}" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${l.kind === "rhinoconnect" ? "Connect" : "Open"}</a>` : ""}</td></tr>`);
  return (remote.length ? card("Remote access", `<table>${remote.join("")}</table>`, { flush: true }) + '<div style="height:16px"></div>' : "") + (links.length ? card("Connected services", `<table>${links.join("")}</table>`, { flush: true }) + '<div style="height:16px"></div>' : "");
}

/* ---------- relationships */
async function relationsCard(kind, id) {
  const rel = await GET(`/api/relations?kind=${kind}&id=${id}`);
  return card("Related items", `<div class="list">${rel.length ? rel.map(x => `<a class="item" href="${hrefFor(x.kind, x.id)}"><span class="cell-ic">${ic(x.icon)}<span>${esc(x.label)}<small>${esc(x.sub)}${x.note && x.note !== "via field" ? ` · ${esc(x.note)}` : ""}</small></span></span>${x.relation_id && canEdit() ? `<span class="icon-link" data-act="unlink" data-id="${x.relation_id}" title="Remove link">${ic("unlink", "sm")}</span>` : ""}</a>`).join("")
    : empty("No related items. Link the passwords, backups, runbooks and vendors that belong with this.", "link-2")}</div>`,
    { flush: true, actions: canEdit() ? btn("Link", "linkPicker", `data-kind="${kind}" data-id="${id}"`, "sm", "plus") : "" });
}
A.linkPicker = el => {
  modal(`<div class="modal-h"><h2>Link an item</h2><a class="btn ghost icon" data-act="close">${ic("x")}</a></div><div class="modal-b">
  <div class="f"><label>Find</label><input id="lp-q" placeholder="Search assets, passwords and documents" data-kind="${el.dataset.kind}" data-id="${el.dataset.id}"></div>
  <div class="f"><label>Relationship <span class="faint">(optional)</span></label><input id="lp-note" placeholder="e.g. admin login, backs up, runs on"></div>
  <div class="card list" id="lp-res">${empty("Type at least two characters.", "search")}</div></div>`);
  let t; $("#lp-q").addEventListener("input", e => {
    clearTimeout(t); t = setTimeout(async () => {
      const res = e.target.value.length < 2 ? [] : await GET("/api/search?q=" + encodeURIComponent(e.target.value));
      const items = res.filter(x => !(x.kind === el.dataset.kind && String(x.id) === el.dataset.id)).slice(0, 15);
      $("#lp-res").innerHTML = items.length ? items.map(x => `<a class="item" data-act="doLink" data-kind="${x.kind}" data-id="${x.id}"><span class="cell-ic">${ic(x.icon)}<span>${esc(x.label)}<small>${esc(x.sub)}</small></span></span>${ic("plus", "sm")}</a>`).join("") : empty("No matches.", "search");
    }, 180);
  });
};
A.doLink = async el => {
  const q = $("#lp-q");
  await POST("/api/relations", { a_kind: q.dataset.kind, a_id: +q.dataset.id, b_kind: el.dataset.kind, b_id: +el.dataset.id, note: $("#lp-note").value });
  closeModal(); toast("Items linked"); route();
};
A.unlink = async el => { await DEL("/api/relations/" + el.dataset.id); toast("Link removed"); route(); };

/* ---------- passwords */
async function passwordsTable(orgId) {
  const rows = await GET(`/api/passwords${orgId ? "?org_id=" + orgId : ""}`);
  return `<div class="toolbar"><input placeholder="Filter passwords" data-init="filter">${canEdit() && orgId ? btn("Add password", "newPw", `data-org="${orgId}"`, "primary", "plus") : ""}</div>` +
    card("", rows.length ? `<table class="filterable"><tr><th>Name</th>${orgId ? "" : "<th>Organization</th>"}<th>Category</th><th>Username</th><th>Password</th><th>Rotation</th><th></th></tr>
  ${rows.map(p => `<tr class="click" data-href="#/password/${p.id}"><td><b>${esc(p.name)}</b></td>${orgId ? "" : `<td>${esc(p.org_name)}</td>`}<td>${esc(p.category)}</td>
  <td>${p.username ? `<span class="mono">${esc(p.username)}</span> ${copyBtn(p.username)}` : '<span class="empty-v">—</span>'}</td>
  <td class="nowrap">${canEdit() ? `<span class="secret" id="pw-${p.id}">••••••••••</span> <a class="icon-link" data-act="reveal" data-id="${p.id}" title="Show for 20 seconds">${ic("eye", "sm")}</a><a class="icon-link" data-act="copyPw" data-id="${p.id}" title="Copy password">${ic("copy", "sm")}</a>` : '<span class="faint">Hidden</span>'}</td>
  <td>${p.rotate_days ? `<span class="badge ${p.overdue ? "bad" : "ok"}">${p.overdue ? "Overdue" : "Due"} ${esc(p.rotation_due)}</span>` : '<span class="faint small">No policy</span>'}</td>
  <td class="num">${p.url ? `<a class="icon-link" href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer" title="${esc(p.url)}">${ic("external-link", "sm")}</a>` : ""}</td></tr>`).join("")}</table>`
      : empty("No passwords stored. Passwords are encrypted at rest and every view is logged.", "key-round"), { flush: true });
}
async function pageVault() { return pageHead({ title: "Passwords", icon: "key-round", sub: "All organizations. Every view and copy is recorded in the audit log." }) + await passwordsTable(null); }
A.reveal = async el => {
  const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); const span = $("#pw-" + el.dataset.id);
  span.textContent = s.password; setTimeout(() => { if (span) span.textContent = "••••••••••"; }, 20000);
};
A.copyPw = async el => { const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); copy(s.password); };
function pwForm(orgId, p = {}) {
  formModal(p.id ? "Edit password" : "New password", "savePw", `<input type="hidden" name="id" value="${p.id || ""}"><input type="hidden" name="org_id" value="${orgId}">
  <div class="formgrid"><div class="f"><label>Name</label><input name="name" required value="${esc(p.name)}" placeholder="e.g. Domain administrator"></div>
  <div class="f"><label>Category</label><input name="category" list="pwcats" value="${esc(p.category || "General")}"><datalist id="pwcats">${["Active Directory", "Microsoft 365", "Network Device", "Server Local Admin", "Application", "Vendor Portal", "Wi-Fi", "Domain Registrar", "Backup", "Service Account", "Database"].map(c => `<option>${c}</option>`).join("")}</datalist></div>
  <div class="f"><label>Username</label><input name="username" value="${esc(p.username)}" autocomplete="off" class="mono" spellcheck="false"></div>
  <div class="f"><label>Password</label><div class="row" style="flex-wrap:nowrap"><input name="password" id="pwfield" type="text" class="mono" spellcheck="false" autocomplete="new-password" ${p.id ? 'placeholder="Leave blank to keep current"' : "required"}>${btn("", "genPw", 'title="Generate"', "icon", "dices")}</div></div>
  <div class="f"><label>URL</label><input name="url" value="${esc(p.url)}" placeholder="https://"></div>
  <div class="f"><label>Rotate every</label><div class="row" style="flex-wrap:nowrap"><input name="rotate_days" type="number" min="0" value="${p.rotate_days || 0}" style="max-width:110px"><span class="muted">days (0 = no policy)</span></div></div>
  <div class="f wide"><label>Notes</label><textarea name="notes" placeholder="Encrypted along with the password">${esc(p.notes)}</textarea></div></div>`, { submit: p.id ? "Save changes" : "Save password" });
}
A.newPw = el => pwForm(+el.dataset.org);
A.editPw = async el => { const [list, s] = await Promise.all([GET("/api/passwords"), POST(`/api/passwords/${el.dataset.id}/reveal`)]); const x = list.find(i => i.id === +el.dataset.id); pwForm(x.org_id, { ...x, notes: s.notes }); };
A.genPw = async () => { $("#pwfield").value = (await GET("/api/generate-password?length=24")).password; };
F.savePw = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = +d.org_id; d.rotate_days = +d.rotate_days || 0; if (id && !d.password) d.password = null;
  const p = id ? await PUT("/api/passwords/" + id, d) : await POST("/api/passwords", d);
  closeModal(); toast(id ? "Password updated" : "Password saved"); if (location.hash === "#/password/" + p.id) route(); else location.hash = "#/password/" + p.id;
};
A.delPw = async el => { if (!confirm("Delete this password permanently?")) return; await DEL("/api/passwords/" + el.dataset.id); toast("Password deleted"); location.hash = "#/org/" + el.dataset.org + "/passwords"; };
async function pagePassword(id) {
  const p = (await GET("/api/passwords")).find(x => x.id === id); if (!p) return empty("Password not found.");
  const link = p.url ? `<a href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer">${esc(p.url)} ${ic("arrow-up-right", "sm")}</a>` : '<span class="empty-v">—</span>';
  return pageHead({
    trail: [[p.org_name, "#/org/" + p.org_id], ["Passwords", `#/org/${p.org_id}/passwords`]], title: esc(p.name), icon: "key-round", sub: `Updated ${fmt(p.updated)} by ${esc(p.updated_by)}`,
    actions: canEdit() ? btn("Edit", "editPw", `data-id="${id}"`, "", "pencil") + btn("Delete", "delPw", `data-id="${id}" data-org="${p.org_id}"`, "danger", "trash-2") : ""
  }) + `<div class="grid side-panel">${card("Credential", `<div class="fields">
   <div class="k">Category</div><div>${esc(p.category)}</div>
   <div class="k">Username</div><div>${p.username ? `<span class="mono">${esc(p.username)}</span> ${copyBtn(p.username)}` : '<span class="empty-v">—</span>'}</div>
   <div class="k">Password</div><div>${canEdit() ? `<span class="secret" id="pw-${p.id}">••••••••••</span> <a class="icon-link" data-act="reveal" data-id="${p.id}" title="Show for 20 seconds">${ic("eye", "sm")}</a><a class="icon-link" data-act="copyPw" data-id="${p.id}" title="Copy">${ic("copy", "sm")}</a>` : '<span class="faint">Viewers cannot see passwords</span>'}</div>
   <div class="k">URL</div><div>${link}</div>
   <div class="k">Rotation</div><div>${p.rotate_days ? `Every ${p.rotate_days} days <span class="badge ${p.overdue ? "bad" : "ok"}">${p.overdue ? "Overdue since" : "Next due"} ${esc(p.rotation_due)}</span>` : '<span class="empty-v">No policy</span>'}</div>
   <div class="k">Last changed</div><div>${fmt(p.rotated_at)}</div>
   <div class="k">Notes</div><div>${canEdit() ? `<a data-act="revealNotes" data-id="${p.id}">Show notes</a><div id="notes-${p.id}" class="pre"></div>` : '<span class="empty-v">—</span>'}</div></div>`, { flush: true, meta: "Views are logged" })}
  ${await relationsCard("password", id)}</div>`;
}
A.revealNotes = async el => { const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); $("#notes-" + el.dataset.id).textContent = s.notes || "No notes."; el.remove(); };

/* ---------- documents */
const TEMPLATES = {
  "Blank": "",
  "Network overview": "## Summary\n\n## Internet / WAN\n| ISP | Circuit | Static IPs | Support |\n|---|---|---|---|\n|  |  |  |  |\n\n## Firewall\n- Model:\n- Management URL:\n- Credentials: link from Passwords\n\n## VLANs and subnets\n| VLAN | Name | Subnet | Gateway | DHCP |\n|---|---|---|---|---|\n|  |  |  |  |  |\n\n## Wireless\n| SSID | VLAN | Security | Notes |\n|---|---|---|---|\n\n## Diagram\nLink the current network diagram.",
  "New user onboarding": "## Request\n- Requested by:\n- Approved by:\n- Start date:\n\n## Accounts\n- [ ] Create directory account (first.last)\n- [ ] Assign Microsoft 365 license\n- [ ] Add to security groups:\n- [ ] Line-of-business applications:\n- [ ] Enroll MFA\n\n## Hardware\n- [ ] Assign laptop and link the configuration\n- [ ] Enroll in RMM and EDR\n- [ ] Record asset in Snipe-IT\n\n## Handoff\n- [ ] Deliver credentials securely\n- [ ] Acceptable use policy signed",
  "User offboarding": "## Details\n- User:\n- Last day:\n- Approving manager:\n\n## Checklist\n- [ ] Disable account at end of day\n- [ ] Revoke sessions and MFA methods\n- [ ] Convert mailbox to shared or set forwarding\n- [ ] Transfer OneDrive data\n- [ ] Remove groups and licenses\n- [ ] Rotate shared passwords the user knew\n- [ ] Collect and wipe device, update asset record\n- [ ] Remove VPN and remote access",
  "Backup and restore": "## Scope\n\n## Schedule and retention\n\n## 3-2-1 status\n- Copies:\n- Media:\n- Offsite or immutable copy:\n\n## Restore procedure\n1. \n2. \n3. \n\n## Restore test log\n| Date | Restored | Result | Technician |\n|---|---|---|---|",
  "Incident response contacts": "## Escalation\n| Role | Name | Phone | Email | Hours |\n|---|---|---|---|---|\n| Primary IT |  |  |  |  |\n| Business owner |  |  |  |  |\n| Cyber insurance |  |  |  | 24/7 |\n| Legal counsel |  |  |  |  |\n\n## Out-of-band communication\n\n## Decisions that need approval\n- Isolating production systems\n- Contacting law enforcement\n- Any ransom discussion (legal and insurer first)",
  "Server runbook": "## Purpose\n\n## Specifications\n- Operating system:\n- Roles and services:\n- Applications:\n\n## Startup and shutdown order\n1. \n\n## Patching\n- Window:\n- Reboot notes:\n\n## Monitoring\n\n## Known issues\n| Symptom | Resolution |\n|---|---|",
  "Standard operating procedure": "## Purpose\n\n## Scope\n\n## Prerequisites\n\n## Procedure\n1. \n2. \n3. \n\n## Verification\n\n## Rollback",
};
async function docsList(orgId) {
  const docs = await GET(orgId ? `/api/documents?org_id=${orgId}` : `/api/documents?scope=global`);
  const folders = {}; docs.forEach(d => (folders[d.folder] = folders[d.folder] || []).push(d));
  return `<div class="toolbar"><input placeholder="Filter documents" data-init="filter">${canEdit() ? lbtn("New document", `#/newdoc/${orgId || "kb"}`, "primary", "file-plus") : ""}</div>` +
    (docs.length ? `<div class="grid">${Object.keys(folders).sort().map(f => card(`<span class="cell-ic">${ic("folder")}${esc(f)}</span>`, `<table class="filterable">${folders[f].map(d => `<tr class="click" data-href="#/doc/${d.id}"><td><b>${esc(d.title)}</b> ${d.tags ? d.tags.split(",").map(t => `<span class="badge">${esc(t.trim())}</span>`).join(" ") : ""}</td><td class="muted small nowrap" style="width:240px">Updated ${ago(d.updated)} by ${esc(d.updated_by.split("@")[0])}</td><td class="num" style="width:120px">${d.stale ? '<span class="badge warn">Review due</span>' : ""}</td></tr>`).join("")}</table>`, { flush: true, meta: `${folders[f].length}` })).join("")}</div>`
      : card("", empty("No documents yet. Templates are available for network overviews, onboarding, offboarding, backups, IR contacts, runbooks and SOPs.", "file-text")));
}
async function pageKB() { return pageHead({ title: "Knowledge Base", icon: "book-open", sub: "Internal standards, procedures and how-tos shared across all organizations" }) + await docsList(null); }
async function pageDoc(id) {
  const d = await GET("/api/documents/" + id);
  const trail = d.org_id ? [[d.org_name, "#/org/" + d.org_id], ["Documents", `#/org/${d.org_id}/documents`], [d.folder]] : [["Knowledge Base", "#/kb"], [d.folder]];
  return pageHead({
    trail, title: esc(d.title), extra: d.stale ? ` <span class="badge warn">Review due</span>` : "", sub: `Updated ${fmt(d.updated)} by ${esc(d.updated_by)} · Last reviewed ${fmtD(d.reviewed)}`,
    actions: (canEdit() ? lbtn("Edit", `#/doc/${id}/edit`, "", "pencil") + btn("Mark reviewed", "reviewed", `data-id="${id}"`, "", "check") : "") + btn("History", "versions", `data-id="${id}"`, "", "history") + btn("Print", "print", "", "", "printer") +
      (canEdit() ? btn("Delete", "delDoc", `data-id="${id}" data-org="${d.org_id || ""}"`, "danger", "trash-2") : "")
  }) + `<div class="grid side-panel"><div class="card"><div class="card-b md-body" style="padding:24px 28px">${md(d.body) || '<span class="muted">This document is empty.</span>'}</div></div>${await relationsCard("document", id)}</div>`;
}
async function pageDocEdit(id, orgKey) {
  const d = id ? await GET("/api/documents/" + id) : { title: "", folder: "General", body: "", tags: "", review_days: 0, org_id: orgKey === "kb" ? null : +orgKey };
  const cancel = id ? "#/doc/" + id : d.org_id ? "#/org/" + d.org_id + "/documents" : "#/kb";
  return pageHead({ title: id ? "Edit document" : "New document", actions: id ? "" : `<label style="margin:0" class="muted">Template</label><select id="tpl" data-init="tpl" style="width:220px">${Object.keys(TEMPLATES).map(k => `<option>${k}</option>`).join("")}</select>` }) +
    `<form data-form="saveDoc" class="card"><div class="card-b"><input type="hidden" name="id" value="${id || ""}"><input type="hidden" name="org_id" value="${d.org_id || ""}">
  <div class="formgrid"><div class="f"><label>Title</label><input name="title" required value="${esc(d.title)}"></div>
  <div class="f"><label>Folder</label><input name="folder" value="${esc(d.folder)}" list="folders"><datalist id="folders">${["General", "Procedures", "Network", "Security", "Onboarding", "Offboarding", "Backups", "Incident Response", "Vendors", "Policies", "Troubleshooting"].map(x => `<option>${x}</option>`).join("")}</datalist></div>
  <div class="f"><label>Tags</label><input name="tags" value="${esc(d.tags)}" placeholder="Comma separated"></div>
  <div class="f"><label>Review every</label><div class="row" style="flex-wrap:nowrap"><input type="number" min="0" name="review_days" value="${d.review_days || 0}" style="max-width:110px"><span class="muted">days (0 = default)</span></div></div></div>
  <div class="split"><div><label>Content (Markdown)</label><textarea class="md" name="body" id="mdsrc" data-init="mdlive">${esc(d.body)}</textarea></div><div><label>Preview</label><div class="card md-body" id="mdprev" style="min-height:520px;max-height:72vh;overflow:auto;padding:16px 20px"></div></div></div></div>
  <div class="modal-f">${lbtn("Cancel", cancel)}<button class="btn primary">${id ? "Save changes" : "Create document"}</button></div></form>`;
}
INIT.mdlive = el => { const upd = () => $("#mdprev").innerHTML = md(el.value); el.addEventListener("input", upd); upd(); };
INIT.tpl = el => el.addEventListener("change", () => {
  const s = $("#mdsrc"); if (s.value && !confirm("Replace the current content with this template?")) return;
  s.value = TEMPLATES[el.value]; s.dispatchEvent(new Event("input")); const t = $("input[name=title]"); if (!t.value && el.value !== "Blank") t.value = el.value;
});
F.saveDoc = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = d.org_id ? +d.org_id : null; d.review_days = +d.review_days || 0;
  const r = id ? await PUT("/api/documents/" + id, d) : await POST("/api/documents", d); toast(id ? "Document saved" : "Document created"); location.hash = "#/doc/" + r.id;
};
A.reviewed = async el => { await POST(`/api/documents/${el.dataset.id}/reviewed`); toast("Marked as reviewed"); route(); };
A.delDoc = async el => { if (!confirm("Delete this document and its version history?")) return; await DEL("/api/documents/" + el.dataset.id); toast("Document deleted"); location.hash = el.dataset.org ? `#/org/${el.dataset.org}/documents` : "#/kb"; };
A.versions = async el => {
  const v = await GET(`/api/documents/${el.dataset.id}/versions`); S._versions = v;
  modal(`<div class="modal-h"><h2>Version history</h2><a class="btn ghost icon" data-act="close">${ic("x")}</a></div><div class="modal-b"><div class="grid" style="grid-template-columns:240px 1fr">
  <div class="card list">${v.map((x, i) => `<a class="item" data-act="showVer" data-i="${i}"><span>${fmt(x.created)}<small style="display:block;margin:0">${esc(x.author)}</small></span></a>`).join("")}</div>
  <div class="card"><div class="card-b md-body" id="verbody" style="max-height:66vh;overflow:auto">${empty("Select a version to view it.", "history")}</div></div></div></div>`, true);
};
A.showVer = el => { const x = S._versions[+el.dataset.i]; $("#verbody").innerHTML = `<h2>${esc(x.title)}</h2>` + md(x.body); };

/* ---------- search */
async function pageSearch(q) {
  const res = await GET("/api/search?q=" + encodeURIComponent(q)); const groups = {};
  res.forEach(r => (groups[r.kind] = groups[r.kind] || []).push(r));
  const names = { org: "Organizations", record: "Assets", password: "Passwords", document: "Documents" };
  return pageHead({ title: `Results for “${esc(q)}”`, sub: `${res.length} ${res.length === 1 ? "match" : "matches"}` }) +
    (res.length ? `<div class="grid">${Object.keys(groups).map(k => card(names[k], `<div class="list">${groups[k].map(r => `<a class="item" href="${hrefFor(r.kind, r.id)}"><span class="cell-ic">${ic(r.icon)}<span>${esc(r.label)}<small>${esc(r.sub)}</small></span></span></a>`).join("")}</div>`, { flush: true, meta: groups[k].length })).join("")}</div>` : card("", empty("Nothing matched. Try a hostname, IP address, serial number or part of a document.", "search")));
}

/* ---------- profile */
const keysTable = keys => keys.length ? `<table><tr><th>Name</th><th>Key</th><th>Last used</th><th></th></tr>${keys.map(k => `<tr><td class="strong">${esc(k.name)}</td><td class="mono">${esc(k.prefix)}…</td><td class="muted small">${k.last_used ? ago(k.last_used) : "Never"}</td><td class="num"><a class="btn sm danger" data-act="delKey" data-id="${k.id}">Revoke</a></td></tr>`).join("")}</table>` : empty("No API keys.", "key-square");
async function pageProfile() {
  const keys = await GET("/api/apikeys");
  return pageHead({ title: "Account", sub: `${esc(S.me.email)} · ${esc(S.me.role)}` }) + `<div class="grid g2">
  ${card("Change password", `<form data-form="chpw"><div class="f"><label>Current password</label><input type="password" name="current" required autocomplete="current-password"></div><div class="f"><label>New password</label><input type="password" name="new" minlength="10" required autocomplete="new-password"><div class="hint">At least 10 characters.</div></div><button class="btn primary">Update password</button></form>`)}
  ${card("Authenticator app", S.me.authenticator
    ? `<p class="muted" style="margin-top:0">You need a code from your authenticator app each time you sign in.</p><div class="row">${btn("New recovery codes", "totpCodes")}${btn("Turn off", "totpOff", "", "danger")}</div>`
    : `<p class="muted" style="margin-top:0">Ask for a 6-digit code as well as your password when you sign in. Works with Microsoft Authenticator, Google Authenticator, Authy, 1Password and similar apps.</p>${btn("Set up authenticator", "totpStart", "", "primary", "smartphone")}`,
    { actions: S.me.authenticator ? '<span class="badge ok">On</span>' : '<span class="badge">Off</span>' })}
  ${card("API keys", `<p class="muted" style="margin:0 16px 12px">For scripts and automation. Send the key in the <code>X-API-Key</code> header. <a href="/api/docs" target="_blank" rel="noopener">API reference</a></p>${keysTable(keys)}
   ${canEdit() ? `<form data-form="newKey" class="row" style="padding:12px 16px;border-top:1px solid var(--line);flex-wrap:nowrap"><input name="name" placeholder="Key name, e.g. n8n" required><button class="btn">Create key</button></form>` : ""}`, { flush: true })}</div>`;
}
F.chpw = async (f, d) => { await POST("/api/auth/password", d); toast("Password updated"); f.reset(); };
const TOTP = "/api/auth/authenticator";
const pwField = `<div class="f"><label>Your password</label><input type="password" name="password" required autocomplete="current-password"></div>`;
const codeField = hint => `<div class="f"><label>Code</label><input name="code" required autocomplete="one-time-code" spellcheck="false"><div class="hint">${hint}</div></div>`;
const showRecoveryCodes = codes => modal(`<div class="modal-h"><h2>Save your recovery codes</h2></div><div class="modal-b"><p style="margin-top:0">If you lose your phone, use one of these instead of a code. Each works once. Save them in your password manager now, because you won't see them again.</p>
  <pre class="secret" style="display:block;padding:10px 12px;margin:0;columns:2">${codes.map(esc).join("\n")}</pre></div>
  <div class="modal-f">${btn("Copy codes", "copy", `data-v="${esc(codes.join("\n"))}"`, "", "copy")}${btn("I've saved them", "closeRoute", "", "primary")}</div>`);
A.totpStart = () => formModal("Set up authenticator", "totpStart", pwField, { submit: "Continue" });
F.totpStart = async (f, d) => {
  const r = await POST(TOTP + "/setup", d);
  formModal("Set up authenticator", "totpEnable", `<p style="margin-top:0">Scan this with your authenticator app, then enter the 6-digit code it shows.</p>
    <div style="text-align:center"><img src="${esc(r.qr)}" alt="QR code for your authenticator app" style="width:220px;height:220px;border-radius:8px"></div>
    <p class="small muted">Can't scan it? Enter this key in the app: <span class="secret" style="word-break:break-all">${esc(r.secret.match(/.{1,4}/g).join(" "))}</span> ${copyBtn(r.secret)}</p>${codeField("Codes change every 30 seconds.")}`, { submit: "Turn on" });
};
F.totpEnable = async (f, d) => { const r = await POST(TOTP + "/enable", d); S.me.authenticator = true; route(); showRecoveryCodes(r.recovery_codes); };
A.totpCodes = () => formModal("New recovery codes", "totpCodes", `<p style="margin-top:0">Your old recovery codes will stop working.</p>${pwField}${codeField("From your authenticator app.")}`, { submit: "Create new codes" });
F.totpCodes = async (f, d) => showRecoveryCodes((await POST(TOTP + "/recovery-codes", d)).recovery_codes);
A.totpOff = () => formModal("Turn off authenticator", "totpOff", `<p style="margin-top:0">You will sign in with only your password.</p>${pwField}${codeField("From your authenticator app, or a recovery code.")}`, { submit: "Turn off" });
F.totpOff = async (f, d) => { await POST(TOTP + "/disable", d); S.me.authenticator = false; closeModal(); toast("Authenticator turned off"); route(); };
A.totpReset = async el => { if (!confirm(`Turn off the authenticator for ${el.dataset.email}? They will sign in with only their password until they set it up again.`)) return; await DEL(`/api/users/${el.dataset.id}/authenticator`); toast("Authenticator reset"); route(); };
F.newKey = async (f, d) => {
  const k = await POST("/api/apikeys", d);
  modal(`<div class="modal-h"><h2>API key created</h2></div><div class="modal-b"><p style="margin-top:0">Copy this key now. You won't be able to see it again.</p><div class="secret" style="display:block;word-break:break-all;padding:10px 12px">${esc(k.key)}</div></div>
  <div class="modal-f">${btn("Copy key", "copy", `data-v="${esc(k.key)}"`, "", "copy")}${btn("Done", "closeRoute", "", "primary")}</div>`);
};
A.closeRoute = () => { closeModal(); route(); };
A.delKey = async el => { if (!confirm("Revoke this API key? Anything using it will stop working.")) return; await DEL("/api/apikeys/" + el.dataset.id); toast("API key revoked"); route(); };

/* ---------- administration */
async function pageAdmin(tab) {
  const tabs = [["users", "Users", "users"], ["types", "Asset types", "puzzle"], ["integrations", "Integrations", "plug"], ["alerts", "Alerts", "mail"], ["apikeys", "API keys", "key-square"], ["audit", "Audit log", "scroll-text"], ["backup", "Backup", "database"]];
  let body = "";
  if (tab === "users") {
    const users = await GET("/api/users");
    body = `<div class="toolbar"><span class="muted small">Admins manage everything. Editors create and edit and can view passwords. Viewers have read-only access and cannot view passwords.</span>${btn("Add user", "userForm", "", "primary", "plus")}</div>` +
      card("", `<table><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Authenticator</th><th>Last sign-in</th><th></th></tr>${users.map(u => `<tr><td class="strong">${esc(u.name || "—")}</td><td>${esc(u.email)}</td><td>${esc(u.role[0].toUpperCase() + u.role.slice(1))}</td><td>${u.active ? '<span class="badge ok">Active</span>' : '<span class="badge bad">Disabled</span>'}</td><td>${u.authenticator ? '<span class="badge ok">On</span>' : '<span class="badge">Off</span>'}</td><td class="muted small">${u.last_login ? ago(u.last_login) : "Never"}</td><td class="num nowrap">${u.authenticator && u.id !== S.me.id ? btn("Reset authenticator", "totpReset", `data-id="${u.id}" data-email="${esc(u.email)}"`, "sm") + " " : ""}<a class="btn sm" data-act="userForm" data-u='${esc(JSON.stringify(u))}'>Edit</a></td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "types") {
    body = `<div class="toolbar"><span class="muted small">Built-in types update with RhinoDocs. Add custom types for anything else, such as printers, cameras, Microsoft 365 tenants or OT devices.</span>${btn("Add custom type", "typeForm", "", "primary", "plus")}</div>` +
      card("", `<table><tr><th>Type</th><th>Fields</th><th>Source</th><th></th></tr>${S.types.map(t => `<tr><td><span class="cell-ic">${ic(t.icon)}<b>${esc(t.name)}</b></span></td><td class="small">${t.fields.map(f => esc(f.label)).join(", ")}</td><td>${t.builtin ? '<span class="badge">Built-in</span>' : '<span class="badge ok">Custom</span>'}</td><td class="num nowrap">${t.builtin ? "" : btn("Edit", "typeForm", `data-id="${t.id}"`, "sm") + " " + btn("Delete", "delType", `data-id="${t.id}"`, "sm danger")}</td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "integrations") {
    const [st, cs] = await Promise.all([GET("/api/integrations"), GET("/api/connections")]);
    S.catalog = cs.catalog; S.connections = cs.connections;
    const box = (k, name, desc, env) => card(name, `<p class="muted" style="margin-top:0">${desc}</p>
    ${st[k].configured ? `<div class="fields card" style="margin-bottom:14px"><div class="k">Endpoint</div><div class="mono">${esc(st[k].url)}</div><div class="k">Last sync</div><div>${st[k].last_ok ? ago(st[k].last_ok) : "Never"}${st[k].error ? ` <span class="badge bad">Failed</span> <span class="small">${esc(st[k].error)}</span>` : ""}</div></div><label class="check" style="margin-bottom:14px"><input type="checkbox" id="co-${k}" checked> Create organizations that don't exist yet</label>${btn("Sync now", "sync", `data-k="${k}"`, "primary", "refresh-cw")}`
      : `<p class="small">Add these to <code>.env</code> and run <code>docker compose up -d</code>:</p><pre class="secret" style="display:block;white-space:pre-wrap;padding:10px 12px;margin:0">${env}</pre>`}<div id="sync-${k}" style="margin-top:12px"></div>`,
      { actions: st[k].configured ? '<span class="badge ok">Connected</span>' : '<span class="badge">Not configured</span>' });
    body = `<div class="toolbar"><span class="muted small">RhinoDocs only reads from these services. It never changes them.</span><span class="row">${btn("Import from Vaultwarden", "bwImport", "", "", "key-round")}${btn("Add integration", "connPick", "", "primary", "plus")}</span></div>` +
      card("Connected services", connTable(cs.connections), { flush: true }) + `<div style="height:16px"></div><div class="grid g2">${box("snipeit", "Snipe-IT", "Imports hardware into Configurations. Each Snipe-IT company maps to an organization. Serial number, asset tag, model, status, warranty and purchase date stay in sync.", "SNIPEIT_URL=https://snipeit.example.com\nSNIPEIT_TOKEN=&lt;API token&gt;")}
    ${box("tacticalrmm", "TacticalRMM", "Imports agents into Configurations. Each TacticalRMM client maps to an organization. Devices that already exist from Snipe-IT are matched by serial number or hostname and merged.", "TRMM_URL=https://api.example.com\nTRMM_API_KEY=&lt;API key&gt;")}</div>
    ${st.snipeit.configured || st.tacticalrmm.configured ? `<div style="margin-top:16px">${card("Snipe-IT and TacticalRMM schedule", `<form data-form="envSync"><div class="formgrid"><div class="f"><label>Sync</label>${intervalSelect(st.schedule.interval)}</div></div><label class="check" style="margin-bottom:14px"><input type="checkbox" name="create_orgs" ${st.schedule.create_orgs ? "checked" : ""}> Create organizations that don't exist yet</label><button class="btn primary">Save schedule</button></form>`)}</div>` : ""}
    <div style="margin-top:16px">${card("REST API", `<p class="muted" style="margin-top:0">Everything in RhinoDocs is available over the API. Create a key under Account, then see the <a href="/api/docs" target="_blank" rel="noopener">API reference</a>. Example: register a laptop from a provisioning script.</p>
    <pre class="secret" style="display:block;white-space:pre;overflow:auto;padding:12px;margin:0">$h = @{ "X-API-Key" = "rd_..." }
$body = @{ org_id = 1; type = "configuration"; name = $env:COMPUTERNAME
  data = @{ kind = "Laptop"; hostname = $env:COMPUTERNAME
            serial = (Get-CimInstance Win32_BIOS).SerialNumber
            os = (Get-CimInstance Win32_OperatingSystem).Caption } } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri "https://docs.example.com/api/records" -Headers $h -Body $body -ContentType "application/json"</pre>`)}</div>`;
    pollRunning();
  } else if (tab === "alerts") {
    body = alertsPage(await GET("/api/alerts"));
  } else if (tab === "apikeys") {
    body = card("All API keys", keysTable(await GET("/api/apikeys")), { flush: true, meta: "Users create their own keys under Account" });
  } else if (tab === "audit") {
    const log = await GET("/api/audit?limit=500");
    const tone = a => ({ reveal: "warn", login_failed: "bad", sync_failed: "bad", code_failed: "bad", authenticator_off: "warn", authenticator_reset: "warn", delete: "bad", login: "ok" }[a] || "");
    body = `<div class="toolbar"><input placeholder="Filter audit log" data-init="filter"><span class="muted small">Latest 500 events. Source IP comes from Cloudflare when proxied.</span></div>` +
      card("", `<table class="filterable"><tr><th>Time</th><th>User</th><th>Event</th><th>Object</th><th>Detail</th><th>Source IP</th></tr>${log.map(a => `<tr class="click"><td class="muted small nowrap">${fmt(a.ts)}</td><td>${esc(a.user)}</td><td><span class="badge ${tone(a.action)}">${esc(a.action.replace("_", " "))}</span></td><td class="small">${esc(a.kind)}${a.obj_id ? " #" + a.obj_id : ""}</td><td>${esc(a.detail)}</td><td class="mono small">${esc(a.ip)}</td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "backup") {
    body = `<div class="grid g2">${card("Export", `<p class="muted" style="margin-top:0">Downloads organizations, asset types, records, documents and relationships as JSON. Passwords are not included.</p>${lbtn("Download export", "/api/backup", "primary", "download", "download")}
    <p class="small muted" style="margin-bottom:0">An export that includes decrypted passwords is available at <code>/api/backup?include_secrets=true</code>. Store that file as carefully as the passwords themselves.</p>`)}
    ${card("Scheduled backups", `<p class="muted" style="margin-top:0">The database is stored in the <code>rhinodocs_data</code> volume. Run this nightly from cron and copy <code>/data/backups</code> offsite:</p><pre class="secret" style="display:block;white-space:pre-wrap;padding:10px 12px">docker compose exec -T rhinodocs python -m app.backup</pre><p class="small muted" style="margin-bottom:0">Keep the vault key (<code>RHINODOCS_SECRET_KEY</code>) separately. Passwords in a backup can't be decrypted without it.</p>`)}</div>`;
  }
  return pageHead({ title: "Administration", icon: "settings" }) + `<div class="tabs">${tabs.map(([k, l, i]) => `<a href="#/admin/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${l}</a>`).join("")}</div>${body}`;
}
A.userForm = el => {
  const u = el.dataset.u ? JSON.parse(el.dataset.u) : { role: "editor", active: true };
  formModal(u.id ? "Edit user" : "Add user", "saveUser", `<input type="hidden" name="id" value="${u.id || ""}">
  <div class="formgrid"><div class="f"><label>Full name</label><input name="name" value="${esc(u.name)}"></div><div class="f"><label>Email</label><input name="email" type="email" required value="${esc(u.email)}" ${u.id ? "readonly" : ""}></div>
  <div class="f"><label>Role</label><select name="role">${[["admin", "Admin"], ["editor", "Editor"], ["viewer", "Viewer"]].map(([v, l]) => `<option value="${v}" ${v === u.role ? "selected" : ""}>${l}</option>`).join("")}</select></div>
  <div class="f"><label>${u.id ? "New password" : "Password"}</label><input name="password" type="password" autocomplete="new-password" ${u.id ? 'placeholder="Leave blank to keep current"' : 'required minlength="10"'}></div></div>
  <label class="check"><input type="checkbox" name="active" ${u.active ? "checked" : ""}> Account active</label>`, { submit: u.id ? "Save changes" : "Add user" });
};
F.saveUser = async (f, d) => { const id = d.id; delete d.id; if (!d.password) d.password = null; id ? await PUT("/api/users/" + id, d) : await POST("/api/users", d); closeModal(); toast(id ? "User updated" : "User added"); route(); };
A.sync = async el => {
  const k = el.dataset.k, out = $("#sync-" + k); out.innerHTML = `<span class="muted small">Syncing…</span>`;
  try { const r = await POST(`/api/integrations/${k}/sync`, { create_orgs: $("#co-" + k).checked }); out.innerHTML = `<span class="badge ok">${r.created} created, ${r.updated} updated, ${r.skipped} skipped</span>`; await refreshMeta(); renderNav(); }
  catch (e) { out.innerHTML = `<span class="badge bad">${esc(e.message)}</span>`; }
};
/* ---------- integrations */
const INTERVALS = [[0, "Only when I choose Sync now"], [15, "Every 15 minutes"], [60, "Every hour"], [360, "Every 6 hours"], [1440, "Every day"]];
const intervalSelect = v => `<select name="interval">${INTERVALS.map(([n, l]) => `<option value="${n}" ${n === v ? "selected" : ""}>${l}</option>`).join("")}</select>`;
const STATE_TONE = { ok: "ok", warn: "warn", bad: "bad", off: "", "": "" };
function connResult(c) {
  if (c.running) return `<span class="badge">Syncing…</span>`;
  if (c.last_error) return `<span class="badge bad">Failed</span> <span class="small">${esc(c.last_error)}</span>`;
  if (!c.last_ok) return `<span class="muted small">${c.interval ? "Starts within a minute" : "Not run yet"}</span>`;
  const r = c.last_result || {}, parts = [["created", "added"], ["updated", "updated"], ["matched", "unchanged"], ["tickets", "tickets"], ["skipped", "skipped"]].filter(([k]) => r[k]).map(([k, l]) => `${r[k]} ${l}`);
  return `<span class="badge ok">OK</span> <span class="small">${ago(c.last_ok)}: ${parts.join(", ") || "nothing found"}</span>${(r.warnings || []).map(w => `<div class="small muted">${esc(w)}</div>`).join("")}`;
}
const connTable = list => list.length ? `<table><tr><th>Name</th><th>Organization</th><th>Schedule</th><th>Last sync</th><th></th></tr>${list.map(c => `<tr><td class="strong">${esc(c.name)}${c.name !== c.service ? `<div class="small muted">${esc(c.service)}</div>` : ""}</td>
  <td>${c.org_id ? esc((S.orgs.find(o => o.id === c.org_id) || {}).name) : '<span class="muted">Matched by name</span>'}</td><td class="small">${c.once ? "One time" : c.interval ? INTERVALS.find(i => i[0] === c.interval)?.[1] || `Every ${c.interval} minutes` : "Manual"}</td><td>${connResult(c)}</td>
  <td class="num nowrap">${c.running ? "" : btn(c.once ? "Run import" : "Sync now", "connSync", `data-id="${c.id}"`, "sm") + " "}${btn("Edit", "connForm", `data-id="${c.id}"`, "sm")} ${btn("Remove", "connDel", `data-id="${c.id}" data-name="${esc(c.name)}"`, "sm danger")}</td></tr>`).join("")}</table>` : empty("No services connected yet.", "plug");
let pollTimer;
function pollRunning() {
  clearTimeout(pollTimer);
  if (S.connections.some(c => c.running)) pollTimer = setTimeout(() => { if (location.hash.startsWith("#/admin/integrations") && !$("#modal-root").innerHTML) route(); else pollRunning(); }, 2500);
}
A.connPick = () => {
  const groups = {};
  Object.entries(S.catalog).forEach(([k, v]) => (groups[v.group] = groups[v.group] || []).push([k, v]));
  modal(`<div class="modal-h"><h2>Add integration</h2><a class="btn ghost icon" data-act="close" title="Close">${ic("x")}</a></div><div class="modal-b">${Object.entries(groups).map(([g, list]) => `<h3 style="margin:14px 0 8px;font-size:13px">${esc(g)}</h3><table>${list.map(([k, v]) => `<tr class="click" data-act="connForm" data-kind="${k}"><td class="strong nowrap" style="width:160px">${esc(v.name)}</td><td class="small">${esc(v.desc)}</td></tr>`).join("")}</table>`).join("")}
    <h3 style="margin:14px 0 8px;font-size:13px">AnyViewer</h3><p class="small muted" style="margin:0">AnyViewer doesn't offer a way to connect. Type a device's AnyViewer ID into its configuration to get a copy button there.</p></div>`, true);
};
A.connForm = el => {
  const c = el.dataset.id ? S.connections.find(x => x.id === +el.dataset.id) : null, kind = c ? c.kind : el.dataset.kind, v = S.catalog[kind], s = c ? c.settings : {};
  const input = f => `<div class="f"><label>${esc(f.label)}</label>${f.options.length ? `<select name="s.${f.key}">${f.options.map(o => `<option ${o === s[f.key] ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
    : `<input name="s.${f.key}" ${f.secret ? `type="password" autocomplete="new-password"` : `value="${esc(s[f.key])}" spellcheck="false"`} ${c && f.secret ? 'placeholder="Saved. Leave blank to keep it"' : `required placeholder="${esc(f.placeholder)}"`}>`}</div>`;
  formModal(c ? `Edit ${esc(c.name)}` : `Connect ${esc(v.name)}`, "saveConn", `<input type="hidden" name="id" value="${c ? c.id : ""}"><input type="hidden" name="kind" value="${kind}">
    <p style="margin-top:0">${esc(v.desc)}</p><p class="small muted">${esc(v.help)}</p>
    <div class="formgrid"><div class="f"><label>Name</label><input name="name" required value="${esc(c ? c.name : v.name)}"></div>
    <div class="f"><label>Organization</label><select name="org_id"><option value="">${v.by_name ? "Match by name in " + esc(v.name) : v.create ? "Choose an organization" : "Any (match devices by name or IP)"}</option>${S.orgs.map(o => `<option value="${o.id}" ${c && c.org_id === o.id ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></div>
    ${v.fields.map(input).join("")}${v.once ? "" : `<div class="f"><label>Sync</label>${intervalSelect(c ? c.interval : v.interval)}</div>`}</div>
    ${v.group === "Cloud and tickets" && kind === "zammad" ? "" : `<label class="check"><input type="checkbox" name="create_items" ${(c ? c.create_items : v.create) ? "checked" : ""}> Add items that aren't in RhinoDocs yet</label>`}
    ${v.by_name ? `<label class="check"><input type="checkbox" name="create_orgs" ${(c ? c.create_orgs : v.once) ? "checked" : ""}> Create organizations that don't exist yet</label>` : ""}
    ${v.self_hosted ? `<label class="check"><input type="checkbox" name="s.verify_tls" ${s.verify_tls === false ? "" : "checked"}> Check the server's certificate (turn off only for self-signed certificates)</label>` : ""}`, { wide: true, submit: c ? "Save changes" : v.once ? "Save and run import" : "Connect" });
};
F.saveConn = async (f, d) => {
  const body = { kind: d.kind, name: d.name, org_id: +d.org_id || null, interval: +d.interval || 0, create_orgs: !!d.create_orgs, create_items: !!d.create_items, settings: {} };
  Object.keys(d).filter(k => k.startsWith("s.")).forEach(k => body.settings[k.slice(2)] = d[k]);
  const r = d.id ? await PUT("/api/connections/" + d.id, body) : await POST("/api/connections", body);
  await POST(`/api/connections/${r.id}/sync`); closeModal(); toast(d.id ? "Saved. Syncing now" : "Connected. Syncing now"); route();
};
A.connSync = async el => { await POST(`/api/connections/${el.dataset.id}/sync`); route(); };
A.connDel = async el => { if (!confirm(`Remove ${el.dataset.name}? Everything it added stays in RhinoDocs.`)) return; await DEL("/api/connections/" + el.dataset.id); toast("Integration removed"); route(); };
F.envSync = async (f, d) => { await PUT("/api/integrations/schedule", { interval: +d.interval, create_orgs: d.create_orgs }); toast("Schedule saved"); };
A.bwImport = () => formModal("Import from Vaultwarden", "bwImport", `<p style="margin-top:0">In Vaultwarden or Bitwarden, open Tools, then Export vault, and choose the plain <b>.json</b> format. That file holds readable passwords, so delete it when you're done.</p>
  <div class="f"><label>Export file</label><input type="file" id="bwfile" accept=".json,application/json" required></div>
  <div class="f"><label>Organization</label><select name="org_id" required><option value="">Choose an organization</option>${S.orgs.map(o => `<option value="${o.id}">${esc(o.name)}</option>`).join("")}</select><div class="hint">Collections or folders named after another organization go there instead. Admins and editors can view imported passwords.</div></div>`, { submit: "Import" });
F.bwImport = async (f, d) => {
  let data; try { data = JSON.parse(await $("#bwfile").files[0].text()); } catch { throw new Error("That file isn't a JSON export."); }
  const r = await POST("/api/import/bitwarden", { org_id: +d.org_id, data }); closeModal(); toast(`${r.created} passwords imported, ${r.skipped} already here`); (r.warnings || []).forEach(w => toast(w)); route();
};

/* ---------- alerts */
function alertsPage(a) {
  const saved = k => a.saved.includes(k), check = (k, l) => `<label class="check"><input type="checkbox" name="${k}" ${a[k] ? "checked" : ""}> ${l}</label>`;
  const secret = (k, l, ph) => `<div class="f"><label>${l}</label><input name="${k}" type="password" autocomplete="new-password" placeholder="${saved(k) ? "Saved. Leave blank to keep it" : ph}">${saved(k) ? `<label class="check small"><input type="checkbox" data-clear="${k}"> Remove the saved one</label>` : ""}</div>`;
  const tz = a.last_sent || a.enabled || a.timezone !== "UTC" ? a.timezone : Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  return `<form data-form="alerts"><div class="grid g2">${card("What to send", `${check("enabled", "<b>Send alerts</b>")}<p class="small muted">Sent once a day when something new needs attention. Each item is announced at first notice, then 14, 7 and 1 day before, and when it expires.</p>
    ${check("expirations", "Warranties, domains, certificates, licenses and contracts")}${check("rotations", "Passwords due for rotation")}${check("backups", "Failed or old backups from Veeam and Datto")}${check("sync_failures", "Integrations that stop syncing")}${check("weekly", "Also send the full list every Monday")}
    <div class="formgrid" style="margin-top:14px"><div class="f"><label>First notice (days before)</label><input name="days" type="number" min="1" max="365" required value="${a.days}"></div>
    <div class="f"><label>Time</label><select name="hour">${[...Array(24).keys()].map(h => `<option value="${h}" ${h === a.hour ? "selected" : ""}>${h % 12 || 12}:00 ${h < 12 ? "AM" : "PM"}</option>`).join("")}</select></div>
    <div class="f"><label>Time zone</label><input name="timezone" required value="${esc(tz)}" placeholder="America/New_York"></div><div class="f"><label>Address of RhinoDocs</label><input name="app_url" value="${esc(a.app_url || location.origin)}"></div></div>`, { meta: a.last_sent ? `Last sent ${ago(a.last_sent)}` : "" })}
    <div>${card("Email", `<div class="formgrid"><div class="f"><label>Send to</label><input name="email_to" value="${esc(a.email_to)}" placeholder="it@example.com, lead@example.com"></div><div class="f"><label>Send from</label><input name="email_from" value="${esc(a.email_from)}" placeholder="docs@example.com"></div>
    <div class="f"><label>Mail server</label><input name="smtp_host" value="${esc(a.smtp_host)}" placeholder="smtp.example.com"></div><div class="f"><label>Port</label><input name="smtp_port" type="number" required value="${a.smtp_port}"></div>
    <div class="f"><label>Security</label><select name="smtp_security">${[["starttls", "STARTTLS (587)"], ["ssl", "SSL/TLS (465)"], ["none", "None"]].map(([v, l]) => `<option value="${v}" ${v === a.smtp_security ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="f"><label>User name</label><input name="smtp_user" autocomplete="off" value="${esc(a.smtp_user)}"></div>${secret("smtp_password", "Password", "")}</div>`)}<div style="height:16px"></div>
    ${card("Teams and Slack", `${secret("teams_url", "Teams webhook", "https://…")}<p class="small muted" style="margin-top:-6px">In Teams, open the channel's Workflows and add the one that posts when a webhook request is received.</p>${secret("slack_url", "Slack webhook", "https://hooks.slack.com/…")}`)}</div></div>
    ${Object.entries(a.errors).map(([k, v]) => `<p><span class="badge bad">${esc(k)} failed</span> ${esc(v)}</p>`).join("")}
    <div class="row" style="margin-top:16px"><button class="btn primary">Save alerts</button>${btn("Send test message", "alertTest", "", "", "mail")}</div><div id="alert-test" style="margin-top:12px"></div></form>`;
}
F.alerts = async (f, d) => { d.hour = +d.hour; d.clear = [...f.querySelectorAll("[data-clear]:checked")].map(x => x.dataset.clear); await PUT("/api/alerts", d); toast("Alerts saved"); route(); };
A.alertTest = async () => {
  const out = $("#alert-test"); out.innerHTML = `<span class="muted small">Sending with the saved settings…</span>`;
  try { out.innerHTML = Object.entries(await POST("/api/alerts/test")).map(([k, e]) => `<p>${e ? `<span class="badge bad">${esc(k)} failed</span> ${esc(e)}` : `<span class="badge ok">${esc(k)} sent</span>`}</p>`).join(""); }
  catch (e) { out.innerHTML = `<span class="badge bad">${esc(e.message)}</span>`; }
};

const FTYPES = [["text", "Text"], ["textarea", "Long text"], ["number", "Number"], ["date", "Date"], ["bool", "Yes / No"], ["select", "Dropdown"], ["url", "URL"], ["ip", "IP address"], ["email", "Email"], ["phone", "Phone"], ["ref", "Link to asset"]];
function fieldRow(f = { type: "text" }) {
  return `<tr class="frow"><td><input class="fl" value="${esc(f.label)}" placeholder="Field label"></td><td><select class="ft">${FTYPES.map(([v, l]) => `<option value="${v}" ${v === f.type ? "selected" : ""}>${l}</option>`).join("")}</select></td>
  <td><input class="fo" value="${esc((f.options || []).join(", "))}" placeholder="Dropdown options"></td><td><select class="fr"><option value="">—</option>${S.types.map(t => `<option value="${t.slug}" ${t.slug === f.ref ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></td>
  <td style="text-align:center"><input type="checkbox" class="freq" ${f.required ? "checked" : ""}></td><td style="text-align:center"><input type="checkbox" class="fexp" ${f.expiry ? "checked" : ""}></td><td style="text-align:center"><input type="checkbox" class="flist" ${f.list ? "checked" : ""}></td><td><a class="icon-link" data-act="rmField" title="Remove field">${ic("x", "sm")}</a></td></tr>`;
}
A.typeForm = el => {
  const t = el.dataset.id ? S.types.find(x => x.id === +el.dataset.id) : { name: "", icon: "box", fields: [{ label: "Notes", type: "textarea" }], sort: 100 };
  const cur = ICONS.has(t.icon) ? t.icon : "box";
  formModal(t.id ? "Edit asset type" : "New asset type", "saveType", `<input type="hidden" name="id" value="${t.id || ""}">
  <div class="f"><label>Name</label><input name="name" required value="${esc(t.name)}" placeholder="Plural, e.g. Printers"></div>
  <div class="f"><label>Icon</label><div class="row">${TYPE_ICONS.map(n => `<label class="btn icon ${n === cur ? "primary" : ""}" title="${n}" style="margin:0"><input type="radio" name="icon" value="${n}" ${n === cur ? "checked" : ""} hidden data-init="iconpick">${ic(n)}</label>`).join("")}</div></div>
  <label>Fields</label><table class="ftable"><tr><th>Label</th><th>Type</th><th>Options</th><th>Links to</th><th>Required</th><th>Expiry</th><th>Column</th><th></th></tr><tbody id="frows">${t.fields.map(fieldRow).join("")}</tbody></table>
  <p>${btn("Add field", "addField", "", "sm", "plus")}</p><div class="hint">Expiry dates appear in renewals and the health score. Column shows the field in list views.</div>`, { wide: true, submit: t.id ? "Save changes" : "Create type" });
  document.querySelectorAll("input[name=icon]").forEach(r => r.addEventListener("change", () => document.querySelectorAll("input[name=icon]").forEach(x => x.parentElement.classList.toggle("primary", x.checked))));
};
A.addField = () => $("#frows").insertAdjacentHTML("beforeend", fieldRow());
A.rmField = el => el.closest("tr").remove();
F.saveType = async (f, d) => {
  const fields = [...f.querySelectorAll(".frow")].map(r => ({ label: $(".fl", r).value.trim(), type: $(".ft", r).value, options: $(".fo", r).value.split(",").map(x => x.trim()).filter(Boolean), ref: $(".fr", r).value, required: $(".freq", r).checked, expiry: $(".fexp", r).checked, list: $(".flist", r).checked })).filter(x => x.label);
  const body = { name: d.name, icon: d.icon || "box", fields, sort: 100 };
  d.id ? await PUT("/api/types/" + d.id, body) : await POST("/api/types", body);
  closeModal(); await refreshMeta(); renderNav(); toast("Asset type saved"); route();
};
A.delType = async el => { if (!confirm("Delete this asset type?")) return; await DEL("/api/types/" + el.dataset.id); await refreshMeta(); renderNav(); toast("Asset type deleted"); route(); };

boot();
