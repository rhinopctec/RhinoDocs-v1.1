/* RhinoDocs web client. Plain JS, no build step, CSP-safe (no inline handlers). */
"use strict";
/* ---------- language: text is written in English here, and static/lang/<code>.js holds the translation */
const LANG = window.RD_LANG || null, LOCALE = LANG ? LANG.code : [];
const T = (s, ...a) => ((LANG && LANG.text[s]) || s).replace(/\{(\d)\}/g, (m, i) => a[i] ?? m);
const label = s => (LANG && (LANG.fields[s] || LANG.text[s])) || s; // asset types, fields and their options
const SERVER = LANG ? Object.entries(LANG.server).map(([k, v]) => [new RegExp("^" + k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{\d#\}/g, "([\\d-]+)").replace(/\{\d\}/g, "([^]*?)") + "$"), v]) : [];
const lowLabels = LANG ? Object.fromEntries(Object.entries({ ...LANG.text, ...LANG.fields }).map(([k, v]) => [k.toLowerCase(), /^.[a-zá-ú]/.test(v) ? v[0].toLowerCase() + v.slice(1) : v])) : {};
function TS(s) { // messages from the server, which can contain names and numbers
  if (!LANG || !s) return s ?? "";
  if (LANG.server[s] || LANG.text[s]) return LANG.server[s] || LANG.text[s];
  for (const [re, v] of SERVER) { const m = re.exec(s); if (m) return v.replace(/\{(\d)(L?)\}/g, (x, i, low) => low ? m[+i + 1].split(", ").map(w => lowLabels[w.toLowerCase()] || w).join(", ") : m[+i + 1]); }
  return s;
}
const localType = t => LANG && t.builtin !== false ? { ...t, name: label(t.name), fields: t.fields.map(f => ({ ...f, label: label(f.label) })) } : t;
const subText = s => { const p = String(s || "").split(" · "); p[0] = label(p[0]); if (p[1] === "Global KB") p[1] = T("Knowledge Base"); return p.join(" · "); };

const S = { me: null, types: [], orgs: [], brand: "RhinoDocs", version: "" };
const $ = (s, r = document) => r.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const md = t => DOMPurify.sanitize(marked.parse(t || ""));
const canEdit = () => S.me && ["admin", "editor"].includes(S.me.role);
const isClient = () => S.me && S.me.role === "client";
const isAdmin = () => S.me && S.me.role === "admin";
const typeBy = slug => S.types.find(t => t.slug === slug);
const fmt = d => d ? new Date(d.endsWith("Z") ? d : d + "Z").toLocaleString(LOCALE, { dateStyle: "medium", timeStyle: "short" }) : "";
const fmtD = d => d ? new Date(d.endsWith("Z") ? d : d + "Z").toLocaleDateString(LOCALE, { dateStyle: "medium" }) : "";
const ago = d => {
  if (!d) return ""; const s = (Date.now() - new Date(d.endsWith("Z") ? d : d + "Z")) / 1000;
  if (s < 60) return T("just now"); if (s < 3600) return T("{0}m ago", Math.floor(s / 60)); if (s < 86400) return T("{0}h ago", Math.floor(s / 3600));
  if (s < 86400 * 30) return T("{0}d ago", Math.floor(s / 86400)); return fmtD(d);
};
const singular = n => LANG ? LANG.singular(n) : n.replace(/ies$/, "y").replace(/s$/, "").replace(/ & Licensing$/, "").replace(/^Internet \/ WAN$/, "WAN Circuit");

/* ---------- icons (Lucide, self-hosted sprite) */
const ICONS = new Set(["layout-dashboard", "building-2", "book-open", "key-round", "server", "user", "map-pin", "network", "globe", "radio-tower", "lock", "package", "hard-drive", "handshake", "settings", "search", "plus", "pencil", "trash-2", "printer", "download", "copy", "eye", "eye-off", "refresh-cw", "link-2", "unlink", "x", "check", "triangle-alert", "clock", "file-text", "folder", "history", "log-out", "sun", "moon", "users", "puzzle", "plug", "key-square", "scroll-text", "archive", "chevron-right", "dices", "external-link", "box", "monitor", "laptop", "cctv", "wifi", "router", "smartphone", "cloud", "cpu", "factory", "mail", "shield", "database", "wrench", "tag", "phone", "circle-check", "circle-alert", "info", "arrow-up-right", "shield-check", "calendar-clock", "file-plus", "list-checks", "folder-kanban"]);
const TYPE_ICONS = ["box", "printer", "cctv", "wifi", "router", "monitor", "laptop", "smartphone", "phone", "cloud", "cpu", "database", "server", "shield", "factory", "mail", "wrench", "tag", "package", "globe"];
const ic = (n, c = "") => `<svg class="ic ${c}" aria-hidden="true"><use href="/static/icons.svg#i-${ICONS.has(n) ? n : "box"}"/></svg>`;
const KIND_ICON = { org: "building-2", password: "key-round", document: "file-text" };

/* ---------- theme */
const getTheme = () => { try { return localStorage.getItem("rd-theme") || "light"; } catch { return "light"; } };
const applyTheme = t => { document.documentElement.dataset.theme = t; try { localStorage.setItem("rd-theme", t); } catch { } };
applyTheme(getTheme());

/* ---------- small renderers */
const scoreCol = s => s >= 80 ? "var(--ok)" : s >= 50 ? "var(--warn)" : "var(--bad)";
const score = s => `<span class="score" title="${T("Documentation health")} ${s}/100"><span class="ring" style="--v:${s};--c:${scoreCol(s)}"></span>${s}</span>`;
const daysBadge = d => d < 0 ? `<span class="badge bad">${T("Expired {0}d ago", -d)}</span>` : `<span class="badge ${d <= 30 ? "warn" : "ok"}">${d === 0 ? T("Today") : T("In {0}d", d)}</span>`;
const empty = (msg, icon = "info") => `<div class="empty">${ic(icon)}${msg}</div>`;
const card = (title, body, { actions = "", meta = "", flush = false } = {}) =>
  `<div class="card">${title ? `<div class="card-h"><h2>${title}</h2><div class="row">${meta ? `<span class="meta">${meta}</span>` : ""}${actions}</div></div>` : ""}<div class="card-b ${flush ? "flush" : ""}">${body}</div></div>`;
const crumbs = list => `<div class="crumbs">${list.map(([l, h]) => h ? `<a href="${h}">${esc(l)}</a>` : `<span>${esc(l)}</span>`).join(ic("chevron-right"))}</div>`;
const pageHead = ({ trail, title, icon, sub, actions = "", extra = "" }) =>
  `<div class="page-head"><div>${trail ? crumbs(trail) : ""}<h1>${icon ? `<span class="title-ic">${ic(icon)}</span>` : ""}${title}${extra}</h1>${sub ? `<div class="sub">${sub}</div>` : ""}</div><div class="row">${actions}</div></div>`;
const btn = (label, act, attrs = "", cls = "", icon = "") => `<a class="btn ${cls}" data-act="${act}" ${attrs}>${icon ? ic(icon) : ""}${label}</a>`;
const lbtn = (label, href, cls = "", icon = "", extra = "") => `<a class="btn ${cls}" href="${href}" ${extra}>${icon ? ic(icon) : ""}${label}</a>`;
const copyBtn = v => `<a class="icon-link" data-act="copy" data-v="${esc(v)}" title="${T("Copy")}">${ic("copy", "sm")}</a>`;
const safeUrl = u => /^https?:\/\//i.test(u) ? u : "https://" + u;

async function api(method, path, body) {
  const opt = { method, headers: { "X-RhinoDocs": "1" }, credentials: "same-origin" };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  if (r.status === 401 && !path.startsWith("/api/auth/") && S.me) { S.me = null; boot(); throw new Error(T("Your session has expired. Sign in again.")); }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(data && data.detail ? (typeof data.detail === "string" ? TS(data.detail) : T("Some fields are invalid.")) : T("Request failed ({0})", r.status));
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
const formModal = (title, form, body, { submit = T("Save"), wide = false } = {}) => modal(
  `<form data-form="${form}"><div class="modal-h"><h2>${title}</h2><a class="btn ghost icon" data-act="close" title="${T("Close")}">${ic("x")}</a></div>
   <div class="modal-b">${body}</div><div class="modal-f"><a class="btn" data-act="close">${T("Cancel")}</a><button class="btn primary">${submit}</button></div></form>`, wide);
const closeModal = () => { $("#modal-root").innerHTML = ""; };
async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast(T("Copied to clipboard")); }
  catch { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); toast(T("Copied to clipboard")); }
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
  S.brand = st.brand; S.version = st.version; S.sso = st.sso; document.title = st.brand;
  if (st.needs_setup) return renderAuth("setup");
  try { S.me = await api("GET", "/api/auth/me"); } catch { S.me = null; }
  if (!S.me) {
    const why = new URLSearchParams(location.search).get("sso"); if (why) history.replaceState(null, "", "/");
    return renderAuth("login", why && (SSO_ERRORS[why] || SSO_ERRORS.failed));
  }
  if (!isClient()) await refreshMeta(); renderShell(); route();
}
const SSO_ERRORS = {
  failed: T("Single sign-on didn't work. Try again, or ask an administrator to check the audit log."), off: T("Single sign-on is turned off."),
  denied: T("Sign-in was cancelled or refused by your provider."), expired: T("That sign-in took too long. Try again."),
  no_account: T("There's no active account for you here. Ask an administrator to add you."), unverified: T("Your provider hasn't verified your email address."),
  linked: T("This account is already linked to someone else. Ask an administrator to unlink it."),
};
async function refreshMeta() { [S.types, S.orgs] = await Promise.all([GET("/api/types"), GET("/api/orgs")]); S.types = S.types.map(localType); }

function renderAuth(mode, err) {
  const setup = mode === "setup", code = mode === "code";
  $("#app").innerHTML = `<div class="auth"><div class="auth-brand">
    <div class="brand"><img src="/static/logo.png" alt=""><div>${esc(S.brand)}<span>${T("by RhinoPCTec")}</span></div></div>
    <div><h2>${T("Every client environment, documented and searchable.")}</h2><p>${T("Assets, credentials, networks, procedures and renewals in one place, so any technician can pick up any ticket.")}</p></div>
    <div class="foot">${esc(S.brand)} ${esc(S.version)} · ${langLink()}</div></div>
  <div class="auth-form"><form data-form="${mode}">
    <h1>${setup ? T("Create the administrator") : code ? T("Enter your code") : T("Sign in")}</h1><div class="sub">${code ? T("Open your authenticator app to get the 6-digit code.") : setup ? T("This account will manage users and settings.") : T("Use your RhinoDocs account.")}</div>
    ${err ? `<div class="alert">${ic("circle-alert")}${esc(err)}</div>` : ""}
    ${setup ? `<div class="f"><label>${T("Full name")}</label><input name="name" required autocomplete="name"></div>` : ""}
    ${code ? `<div class="f"><label>${T("Code")}</label><input name="code" required autocomplete="one-time-code" spellcheck="false"><div class="hint">${T("Lost your phone? Enter a recovery code instead.")}</div></div>` : `
    <div class="f"><label>${T("Email")}</label><input name="email" type="email" required autocomplete="username"></div>
    <div class="f"><label>${T("Password")}</label><input name="password" type="password" ${setup ? 'minlength="10" autocomplete="new-password"' : 'autocomplete="current-password"'} required>${setup ? `<div class="hint">${T("At least 10 characters.")}</div>` : ""}</div>`}
    <button class="btn primary block">${setup ? T("Create account") : T("Sign in")}</button>
    ${mode === "login" && S.sso ? `<div class="or">${T("or")}</div><a class="btn block" href="/api/auth/sso/login">${ic("shield-check")}${T("Sign in with")} ${esc(S.sso)}</a>` : ""}
    ${code ? `<p style="text-align:center"><a href="#" data-act="loginRestart">${T("Use a different account")}</a></p>` : ""}</form></div></div>`;
  const f = $(".auth-form input"); if (f) f.focus();
}
// The choice is kept in a cookie, because the server sends the page with the right translation
const LANGS = { en: 'English', es: 'Español' };
const langLink = () => Object.keys(LANGS).filter(k => k !== document.documentElement.lang).map(k => `<a href="#" data-act="setLang" data-lang="${k}" lang="${k}" style="color:inherit;text-decoration:underline">${LANGS[k]}</a>`).join(" ");
const setLang = k => { document.cookie = 'rd-lang=' + k + '; path=/; max-age=31536000; samesite=lax'; location.reload(); };
A.setLang = el => setLang(el.dataset.lang);
F.myLang = (f, d) => setLang(d.language);
const langSelect = v => `<select name="language">${Object.entries(LANGS).map(([k, l]) => `<option value="${k}" ${k === v ? "selected" : ""}>${l}</option>`).join("")}</select>`;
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
    <div class="brand"><img src="/static/logo.png" alt=""><div>${esc(S.brand)}<span>${T("IT Documentation")}</span></div></div>
    <nav class="nav" id="nav"></nav><div class="side-foot"><span>${esc(S.brand)} ${esc(S.version)}</span><span>RhinoPCTec</span></div></aside>
    <div class="main"><header class="top"><div class="search">${ic("search")}<input placeholder="${T("Search hostnames, IPs, serials, documents…")}" autocomplete="off" spellcheck="false"><kbd>Ctrl K</kbd><div class="results" hidden></div></div>
    <div class="top-right" id="topright"></div></header><main class="content" id="content"></main></div></div>`;
  renderNav(); renderTopRight();
  if (isClient()) { $(".search").style.visibility = "hidden"; return; }
  const q = $(".search input"); let t;
  q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => quickSearch(q.value), 160); });
  q.addEventListener("keydown", e => {
    const items = [...document.querySelectorAll(".results a")]; let i = items.findIndex(a => a.classList.contains("sel"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); items.forEach(a => a.classList.remove("sel")); i = e.key === "ArrowDown" ? Math.min(i + 1, items.length - 1) : Math.max(i - 1, 0); if (items[i]) items[i].classList.add("sel"); }
    if (e.key === "Enter") { e.preventDefault(); const s = items[i]; location.hash = s ? s.getAttribute("href") : "#/search/" + encodeURIComponent(q.value); hideResults(); q.blur(); }
  });
  document.addEventListener("click", e => { if (!e.target.closest(".search")) hideResults(); });
}
const roleName = r => T(r[0].toUpperCase() + r.slice(1));
function renderTopRight() {
  const initials = (S.me.name || S.me.email).split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join("");
  $("#topright").innerHTML = `<a class="btn ghost icon" data-act="theme" title="${getTheme() === "dark" ? T("Switch to light theme") : T("Switch to dark theme")}">${ic(getTheme() === "dark" ? "sun" : "moon")}</a>
    <a class="btn ghost" href="#/profile" title="${esc(S.me.email)} (${esc(roleName(S.me.role))})"><span class="avatar">${esc(initials)}</span>${esc(S.me.name || S.me.email)}</a>
    <a class="btn ghost icon" data-act="logout" title="${T("Sign out")}">${ic("log-out")}</a>`;
}
function renderNav() {
  const h = location.hash || "#/";
  const on = href => h === href || (href !== "#/" && h.startsWith(href + "/"));
  const L = (href, icon, label, count) => `<a href="${href}" class="${on(href) ? "on" : ""}">${ic(icon)}<span>${esc(label)}</span>${count !== undefined ? `<span class="count">${count}</span>` : ""}</a>`;
  if (isClient()) { $("#nav").innerHTML = `<a href="#/" class="${h === "#/profile" ? "" : "on"}">${ic("building-2")}<span>${T("Documentation")}</span></a>` + L("#/profile", "user", T("Account")); return; }
  $("#nav").innerHTML = L("#/", "layout-dashboard", T("Dashboard")) + L("#/orgs", "building-2", T("Organizations"), S.orgs.length) + L("#/kb", "book-open", T("Knowledge Base")) + L("#/vault", "key-round", T("Passwords")) + L("#/projects", "folder-kanban", T("Projects")) + L("#/checklists", "list-checks", T("On & offboarding")) +
    `<div class="sec">${T("Asset types")}</div>` + S.types.map(t => L("#/all/" + t.slug, t.icon, t.name)).join("") +
    (isAdmin() ? `<div class="sec">${T("Settings")}</div>` + L("#/admin", "settings", T("Administration")) : "") +
    (S.orgs.length ? `<div class="sec">${T("Organizations")}</div>` + S.orgs.slice(0, 30).map(o => `<a href="#/org/${o.id}" class="${on("#/org/" + o.id) ? "on" : ""}"><span class="org-dot" style="background:${scoreCol(o.health)}"></span><span>${esc(o.name)}</span></a>`).join("") : "");
}
const hideResults = () => { const r = $(".results"); if (r) r.hidden = true; };
const hrefFor = (kind, id) => ({ record: "#/record/", password: "#/password/", document: "#/doc/", org: "#/org/", project: "#/project/" }[kind] + id);
async function quickSearch(q) {
  const box = $(".results"); if (q.trim().length < 2) { box.hidden = true; return; }
  const res = await GET("/api/search?q=" + encodeURIComponent(q));
  box.innerHTML = res.length ? res.slice(0, 12).map(r => `<a href="${hrefFor(r.kind, r.id)}">${ic(r.icon)}<div>${esc(r.label)}${r.archived ? ` <span class="badge">${T("Archived")}</span>` : ""}<small>${esc(subText(r.sub))}</small></div></a>`).join("") +
    `<a class="foot" href="#/search/${encodeURIComponent(q)}">${res.length === 1 ? T("Open result page") : T("View all {0} results", res.length)}</a>` : empty(`${T("No matches for “")}${esc(q)}”`, "search");
  box.hidden = false;
}

/* ---------- router */
window.addEventListener("hashchange", () => { if (S.me) { closeModal(); hideResults(); renderNav(); route(); } });
async function route() {
  const p = (location.hash.replace(/^#\/?/, "") || "").split("/").map(decodeURIComponent);
  const c = $("#content"); c.innerHTML = "";
  const R = isClient() ? { "": () => pagePortal(S.me.org_id), portal: () => pagePortal(S.me.org_id, p[2], p[3]), profile: pageProfile } : {
    portal: () => pagePortal(+p[1], p[2], p[3]), "": pageDashboard, orgs: pageOrgs, org: () => pageOrg(+p[1], p[2] || "overview"), record: () => pageRecord(+p[1]),
    kb: pageKB, doc: () => (p[2] === "edit" ? pageDocEdit(+p[1]) : pageDoc(+p[1])), newdoc: () => pageDocEdit(null, p[1]),
    vault: pageVault, password: () => pagePassword(+p[1]), all: () => pageAll(p[1]), search: () => pageSearch(p[1] || ""), checklists: () => pageChecklists(p[1] || "active"), checklist: () => pageChecklist(+p[1]), projects: () => pageProjects(p[1] || "open"), project: () => pageProject(+p[1]),
    admin: () => pageAdmin(p[1] || "users"), profile: pageProfile,
  };
  await safe(async () => {
    c.innerHTML = await (R[p[0]] || R[""])();
    c.querySelectorAll("[data-init]").forEach(el => INIT[el.dataset.init] && INIT[el.dataset.init](el));
    window.scrollTo(0, 0);
  });
}

/* ---------- dashboard */
const VERBS = { create: "created", update: "updated", delete: "deleted", reveal: "viewed password", reviewed: "reviewed" };
const activity = list => list.length ? `<table>${list.map(a => `<tr><td class="nowrap muted small" style="width:110px" title="${esc(fmt(a.ts))}">${ago(a.ts)}</td><td class="strong" style="width:220px">${esc(a.user)}</td><td>${esc(T(VERBS[a.action] || a.action))} ${a.action === "reveal" ? "" : esc(T(a.kind))} <b>${esc(a.detail)}</b></td><td class="muted">${esc(a.org_name || "")}</td></tr>`).join("")}</table>` : empty(T("No activity yet."));
function expTable(list, showOrg) {
  return list.length ? `<table>${list.map(e => `<tr class="click" data-href="#/record/${e.record_id}"><td><span class="cell-ic">${ic(e.icon)}<span><b>${esc(e.name)}</b><div class="small muted">${esc(label(e.field))}</div></span></span></td>${showOrg ? `<td>${esc(e.org_name)}</td>` : ""}<td class="nowrap">${esc(e.date)}</td><td class="num">${daysBadge(e.days_left)}</td></tr>`).join("")}</table>` : empty(T("Nothing expires in the next 60 days."), "calendar-clock");
}
async function pageDashboard() {
  const d = await GET("/api/dashboard"), t = d.totals, expired = d.expirations.filter(e => e.days_left < 0).length;
  const stat = (n, l, href, icon) => `<a class="stat" href="${href}"><div class="l">${ic(icon, "sm")}${l}</div><div class="n">${n}</div></a>`;
  return pageHead({ title: T("Dashboard"), sub: `${T("Signed in as")} ${esc(S.me.name || S.me.email)}`, actions: canEdit() ? btn(T("New organization"), "newOrg", "", "primary", "plus") : "" }) +
    `<div class="stats">${stat(t.organizations, T("Organizations"), "#/orgs", "building-2")}${stat(t.records, T("Assets"), "#/all/configuration", "server")}${stat(t.passwords, T("Passwords"), "#/vault", "key-round")}${stat(t.documents, T("Documents"), "#/kb", "file-text")}
    ${stat(`${d.expirations.length}${expired ? ` <small>${expired} ${T("expired")}</small>` : ""}`, T("Renewals due (60d)"), "#/", "calendar-clock")}${stat(d.rotation_due.length, T("Rotations overdue"), "#/vault", "refresh-cw")}</div>
    ${d.checklists.length ? `<div style="margin-bottom:16px">${card(T("Client onboarding and offboarding"), checklistTable(d.checklists), { flush: true })}</div>` : ""}
    ${d.projects.length ? `<div style="margin-bottom:16px">${card(T("Projects in progress"), projectTable(d.projects), { flush: true })}</div>` : ""}
    <div class="grid g2">
      ${card(T("Documentation health"), d.health.length ? `<table><tr><th>${T("Organization")}</th><th>${T("Score")}</th><th style="width:40%"></th></tr>${d.health.map(h => `<tr class="click" data-href="#/org/${h.org_id}"><td class="strong">${esc(h.name)}</td><td>${score(h.score)}</td><td><div class="bar"><i style="width:${h.score}%;background:${scoreCol(h.score)}"></i></div></td></tr>`).join("")}</table>` : empty(T("Add an organization to start tracking documentation health."), "building-2"), { flush: true, meta: T("Lowest first") })}
      ${card(T("Upcoming renewals"), expTable(d.expirations, true), { flush: true, meta: T("Next 60 days") })}
      ${card(T("Password rotation"), d.rotation_due.length ? `<table>${d.rotation_due.map(p => `<tr class="click" data-href="#/password/${p.id}"><td><span class="cell-ic">${ic("key-round")}<b>${esc(p.name)}</b></span></td><td>${esc(p.org_name)}</td><td class="num"><span class="badge bad">${T("Due")} ${esc(p.rotation_due)}</span></td></tr>`).join("")}</table>` : empty(T("No passwords are overdue for rotation."), "shield-check"), { flush: true })}
      ${card(T("Documents due for review"), d.stale_docs.length ? `<table>${d.stale_docs.map(x => `<tr class="click" data-href="#/doc/${x.id}"><td><span class="cell-ic">${ic("file-text")}<b>${esc(x.title)}</b></span></td><td>${esc(x.org_name)}</td><td class="num muted small">${T("Updated")} ${fmtD(x.updated)}</td></tr>`).join("")}</table>` : empty(T("All documents are within their review window."), "list-checks"), { flush: true })}
    </div><div style="margin-top:16px">${card(T("Recent activity"), activity(d.recent), { flush: true })}</div>`;
}

/* ---------- organizations */
async function pageOrgs() {
  S.orgs = await GET("/api/orgs"); renderNav();
  return pageHead({ title: T("Organizations"), sub: `${S.orgs.length} ${T("total")}`, actions: canEdit() ? btn(T("New organization"), "newOrg", "", "primary", "plus") : "" }) +
    `<div class="toolbar"><input placeholder="${T("Filter organizations")}" data-init="filter"></div>` +
    card("", S.orgs.length ? `<table class="filterable"><tr><th>${T("Name")}</th><th>${T("Type")}</th><th>${T("Status")}</th><th class="num">${T("Assets")}</th><th>${T("Health")}</th><th>${T("Updated")}</th></tr>
    ${S.orgs.map(o => `<tr class="click" data-href="#/org/${o.id}"><td><b>${esc(o.name)}</b> <span class="muted small">${esc(o.short_name)}</span></td><td>${esc(T(o.org_type))}</td><td><span class="badge ${o.status === 'Active' ? "ok" : ""}">${esc(T(o.status))}</span></td><td class="num">${o.record_count}</td><td>${score(o.health)}</td><td class="muted small">${fmtD(o.updated)}</td></tr>`).join("")}</table>`
      : empty(T("No organizations yet. Create one for your own company (type Internal) and one per client."), "building-2"), { flush: true });
}
function orgForm(o = {}) {
  const sel = (n, opts, v) => `<select name="${n}">${opts.map(x => `<option value="${x}" ${x === v ? "selected" : ""}>${T(x)}</option>`).join("")}</select>`;
  formModal(o.id ? T("Edit organization") : T("New organization"), "saveOrg", `<input type="hidden" name="id" value="${o.id || ""}">
  <div class="formgrid"><div class="f"><label>${T("Name")}</label><input name="name" required value="${esc(o.name)}"></div>
  <div class="f"><label>${T("Short name")}</label><input name="short_name" value="${esc(o.short_name)}" placeholder="${T("e.g. ACME")}"></div>
  <div class="f"><label>${T("Type")}</label>${sel("org_type", ['Client', 'Internal', 'Prospect', 'Vendor', 'Partner'], o.org_type || 'Client')}</div>
  <div class="f"><label>${T("Status")}</label>${sel("status", ['Active', 'Onboarding', 'Inactive', 'Offboarded'], o.status || 'Active')}</div>
  <div class="f wide"><label>${T("Description")}</label><textarea name="description">${esc(o.description)}</textarea></div>
  <div class="f wide"><label>${T("Quick notes")}</label><textarea name="quick_notes" placeholder="${T("After-hours number, alarm codes, VIP users, known quirks")}">${esc(o.quick_notes)}</textarea><div class="hint">${T("Shown at the top of the organization. Markdown supported.")}</div></div></div>`, { submit: o.id ? T("Save changes") : T("Create organization") });
}
A.newOrg = () => orgForm();
A.editOrg = async el => orgForm(await GET("/api/orgs/" + el.dataset.id));
F.saveOrg = async (f, d) => {
  const id = d.id; delete d.id;
  const o = id ? await PUT("/api/orgs/" + id, d) : await POST("/api/orgs", d);
  closeModal(); await refreshMeta(); renderNav(); toast(id ? T("Organization updated") : T("Organization created"));
  if (location.hash === "#/org/" + o.id) route(); else location.hash = "#/org/" + o.id;
};
A.delOrg = async el => {
  const name = prompt(T("Deleting “{0}” removes all of its assets, passwords, documents and projects. This cannot be undone.\n\nType the organization name to confirm:", el.dataset.name));
  if (name === null) return; if (name !== el.dataset.name) return toast(T("Name didn't match. Nothing was deleted."), true);
  await DEL("/api/orgs/" + el.dataset.id); await refreshMeta(); toast(T("Organization deleted")); location.hash = "#/orgs";
};

async function pageOrg(id, tab) {
  const o = await GET("/api/orgs/" + id);
  const tabs = [["overview", T("Overview"), "", "layout-dashboard"], ["checklists", T("On & offboarding"), o.counts.checklists || "", "list-checks"], ["projects", T("Projects"), o.counts.projects || "", "folder-kanban"]].concat(S.types.map(t => [t.slug, t.name, o.counts[t.slug] || 0, t.icon]))
    .concat([["passwords", T("Passwords"), o.counts.passwords, "key-round"], ["documents", T("Documents"), o.counts.documents, "file-text"], ["files", T("Files"), o.counts.files, "folder"], ["diagram", T("Network diagram"), "", "router"]]);
  const head = pageHead({
    trail: [[T("Organizations"), "#/orgs"], [T(o.org_type)]], title: esc(o.name), icon: "building-2", extra: `<span style="font-size:13.5px;font-weight:500;margin-left:4px">${score(o.health.score)}</span>`,
    actions: (canEdit() ? btn(T("Edit"), "editOrg", `data-id="${id}"`, "", "pencil") : "") + lbtn(T("Preview portal"), `#/portal/${id}`, "", "eye") + lbtn(T("Export handbook"), `/api/orgs/${id}/export.md`, "", "download", "download") +
      (isAdmin() ? btn(T("Delete"), "delOrg", `data-id="${id}" data-name="${esc(o.name)}"`, "danger", "trash-2") : "")
  }) + `<div class="tabs">${tabs.map(([k, l, n, i]) => `<a href="#/org/${id}/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${esc(l)}${n !== "" ? `<span class="n">${n}</span>` : ""}</a>`).join("")}</div>`;
  if (tab === "overview") return head + orgOverview(o);
  if (tab === "passwords") return head + await passwordsTable(id);
  if (tab === "documents") return head + await docsList(id);
  if (tab === "files") return head + await orgFiles(id);
  if (tab === "diagram") return head + await orgDiagram(id);
  if (tab === "checklists") return head + await orgChecklists(id);
  if (tab === "projects") return head + await orgProjects(id);
  return head + await recordsTable(tab, id);
}
function orgOverview(o) {
  const h = o.health, p = h.parts;
  const meter = (l, v) => `<div class="meter"><span>${l}</span><div class="bar"><i style="width:${v}%;background:${scoreCol(v)}"></i></div><span class="v">${v}%</span></div>`;
  const findHref = f => ["record", "password", "document"].includes(f.kind) ? hrefFor(f.kind, f.id) : f.kind === "type" ? `#/org/${o.id}/${f.id}` : f.kind === "documents" ? `#/org/${o.id}/documents` : "";
  const sevLabel = { high: T("High"), medium: T("Medium"), low: T("Low") };
  return `${o.quick_notes ? `<div class="callout">${ic("info")}<div class="md-body">${md(o.quick_notes)}</div></div>` : ""}
  ${o.description ? `<p class="muted" style="margin:-4px 0 16px">${esc(o.description)}</p>` : ""}
  <div class="stats">${S.types.map(t => `<a class="stat" href="#/org/${o.id}/${t.slug}"><div class="l">${ic(t.icon, "sm")}${esc(t.name)}</div><div class="n">${o.counts[t.slug] || 0}</div></a>`).join("")}
   <a class="stat" href="#/org/${o.id}/passwords"><div class="l">${ic("key-round", "sm")}${T("Passwords")}</div><div class="n">${o.counts.passwords}</div></a><a class="stat" href="#/org/${o.id}/documents"><div class="l">${ic("file-text", "sm")}${T("Documents")}</div><div class="n">${o.counts.documents}</div></a></div>
  <div class="grid g2">
   ${card(T("Documentation health"), `<div class="card-b" style="padding:12px 16px">${meter(T("Required fields"), p.completeness)}${meter(T("Core areas covered"), p.coverage)}${meter(T("Documents reviewed"), p.documents)}${meter(T("Passwords rotated"), p.passwords)}${meter(T("Nothing expired"), p.expirations)}</div>
     ${h.findings.length ? `<table><tr><th style="width:90px">${T("Priority")}</th><th>${T("Action item")}</th></tr>${h.findings.slice(0, 15).map(f => { const href = findHref(f); return `<tr ${href ? `class="click" data-href="${href}"` : ""}><td><span class="badge ${f.severity}">${sevLabel[f.severity]}</span></td><td>${esc(TS(f.text))}</td></tr>`; }).join("")}</table>` : empty(T("No open action items."), "circle-check")}`, { flush: true, meta: `${h.score} / 100` })}
   <div>${o.tickets.length ? card(T("Open tickets"), `<table>${o.tickets.slice(0, 25).map(t => `<tr><td class="muted small nowrap">${esc(t.number)}</td><td>${/^https?:\/\//i.test(t.url) ? `<a href="${esc(t.url)}" target="_blank" rel="noopener noreferrer">${esc(t.title)}</a>` : esc(t.title)}</td><td class="num nowrap"><span class="badge">${esc(t.state)}</span></td></tr>`).join("")}</table>`, { flush: true, meta: `${o.tickets.length} ${T("open")}` }) + '<div style="height:16px"></div>' : ""}${card(T("Renewals"), expTable(o.expirations), { flush: true, meta: T("Expired or due within 60 days") })}</div></div>`;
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
  return esc(f.type === "select" ? label(v) : v);
}
async function recordsTable(slug, orgId, global) {
  const t = typeBy(slug); if (!t) return empty(T("This asset type doesn't exist."));
  const showArch = sessionStorage.getItem("arch") === "1";
  const [rows, refs] = await Promise.all([GET(`/api/records?type=${slug}${orgId ? "&org_id=" + orgId : ""}${showArch ? "&archived=true" : ""}`), refNames(orgId, t)]);
  const cols = t.fields.filter(f => f.list).slice(0, 7);
  return `<div class="toolbar"><input placeholder="${T("Filter {0}", esc(t.name.toLowerCase()))}" data-init="filter">
   <div class="row">${btn(showArch ? T("Show active") : T("Show archived"), "toggleArch", "", "ghost sm", "archive")}${canEdit() && orgId ? btn(T("Add {0}", esc(singular(t.name).toLowerCase())), "newRecord", `data-type="${slug}" data-org="${orgId}"`, "primary", "plus") : ""}</div></div>` +
    card("", rows.length ? `<table class="filterable"><tr><th>${T("Name")}</th>${global ? `<th>${T("Organization")}</th>` : ""}${cols.map(f => `<th>${esc(f.label)}</th>`).join("")}<th>${T("Updated")}</th></tr>
  ${rows.map(r => `<tr class="click" data-href="#/record/${r.id}"><td><b>${esc(r.name)}</b>${r.source !== "manual" ? ` <span class="badge" title="${T("Synced from {0}", esc(r.source))}">${esc(r.source)}</span>` : ""}</td>${global ? `<td>${esc(r.org_name)}</td>` : ""}${cols.map(f => `<td>${cell(f, r.data[f.key], refs)}</td>`).join("")}<td class="muted small nowrap" title="${esc(fmt(r.updated))}">${ago(r.updated)}</td></tr>`).join("")}</table>`
      : empty(showArch ? T("No archived {0}.", esc(t.name.toLowerCase())) : T("No {0} yet.", esc(t.name.toLowerCase())), t.icon), { flush: true });
}
A.toggleArch = () => { sessionStorage.setItem("arch", sessionStorage.getItem("arch") === "1" ? "0" : "1"); route(); };
INIT.filter = el => el.addEventListener("input", () => {
  const q = el.value.toLowerCase(); document.querySelectorAll("table.filterable tr.click").forEach(tr => tr.hidden = !tr.textContent.toLowerCase().includes(q));
});
async function pageAll(slug) {
  const t = typeBy(slug);
  return pageHead({ title: t ? esc(t.name) : "", icon: t && t.icon, sub: T("All organizations") }) + await recordsTable(slug, null, true);
}

async function fieldInput(f, v, orgId) {
  const name = "d." + f.key; v = v ?? "";
  switch (f.type) {
    case "textarea": return `<textarea name="${name}">${esc(v)}</textarea>`;
    case "bool": return `<label class="check"><input type="checkbox" name="${name}" ${v ? "checked" : ""}> ${T("Yes")}</label>`;
    case "select": return `<select name="${name}"><option value="">${T("Select…")}</option>${(f.options || []).map(o => `<option value="${esc(o)}" ${o === v ? "selected" : ""}>${esc(label(o))}</option>`).join("")}</select>`;
    case "ref": { const recs = await GET(`/api/records?type=${f.ref}&org_id=${orgId}`); return `<select name="${name}"><option value="">${T("None")}</option>${recs.map(r => `<option value="${r.id}" ${String(r.id) === String(v) ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>`; }
    case "date": return `<input type="date" name="${name}" value="${esc(v)}">`;
    case "number": return `<input type="number" name="${name}" value="${esc(v)}">`;
    case "email": return `<input type="email" name="${name}" value="${esc(v)}">`;
    default: return `<input name="${name}" value="${esc(v)}" ${f.type === "url" ? 'placeholder="https://"' : ""} ${f.type === "ip" || MONO_KEYS.test(f.key) ? 'class="mono" spellcheck="false"' : ""}>`;
  }
}
async function recordForm(t, orgId, r = { data: {} }) {
  const inputs = await Promise.all(t.fields.map(async f => `<div class="f ${f.type === "textarea" ? "wide" : ""}"><label>${esc(f.label)}${f.required ? ` <span class="faint">${T("(required)")}</span>` : ""}</label>${await fieldInput(f, r.data[f.key], orgId)}</div>`));
  formModal(T(r.id ? "Edit {0}" : "New {0}", esc(singular(t.name).toLowerCase())), "saveRecord", `
  <input type="hidden" name="id" value="${r.id || ""}"><input type="hidden" name="org_id" value="${orgId}"><input type="hidden" name="type" value="${t.slug}">
  <div class="formgrid"><div class="f wide"><label>${T("Name")}</label><input name="name" required value="${esc(r.name)}"></div>${inputs.join("")}
  <div class="f wide"><label>${T("Tags")}</label><input name="tags" value="${esc(r.tags)}" placeholder="${T("Comma separated")}"></div></div>
  ${r.id ? `<label class="check"><input type="checkbox" name="archived" ${r.archived ? "checked" : ""}> ${T("Archived (hidden from lists and health score)")}</label>` : ""}`, { wide: true, submit: r.id ? T("Save changes") : T("Create") });
}
A.newRecord = el => recordForm(typeBy(el.dataset.type), +el.dataset.org);
A.editRecord = async el => { const r = await GET("/api/records/" + el.dataset.id); recordForm(typeBy(r.type), r.org_id, r); };
F.saveRecord = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = +d.org_id; d.archived = !!d.archived;
  const r = id ? await PUT("/api/records/" + id, d) : await POST("/api/records", d);
  closeModal(); toast(id ? T("Changes saved") : T("Record created")); if (location.hash === "#/record/" + r.id) route(); else location.hash = "#/record/" + r.id;
};
A.delRecord = async el => {
  if (!confirm(T("Delete this record permanently?\n\nTo keep its history, edit it and mark it Archived instead."))) return;
  const r = await GET("/api/records/" + el.dataset.id); await DEL("/api/records/" + el.dataset.id); toast(T("Record deleted")); location.hash = `#/org/${r.org_id}/${r.type}`;
};
async function pageRecord(id) {
  const r = await GET("/api/records/" + id), t = typeBy(r.type), refs = await refNames(r.org_id, t);
  return pageHead({
    trail: [[r.org_name, "#/org/" + r.org_id], [t.name, `#/org/${r.org_id}/${r.type}`]], title: esc(r.name), icon: t.icon,
    extra: r.archived ? ` <span class="badge">${T("Archived")}</span>` : "", sub: `${T("Updated")} ${fmt(r.updated)} ${T("by")} ${esc(r.updated_by)}${r.source !== "manual" ? ` · ${T("Source:")} ${esc(r.source)}` : ""}`,
    actions: (canEdit() ? btn(T("Edit"), "editRecord", `data-id="${id}"`, "", "pencil") : "") + btn(T("Print"), "print", "", "", "printer") + (canEdit() ? btn(T("Delete"), "delRecord", `data-id="${id}"`, "danger", "trash-2") : "")
  }) + `<div class="grid side-panel">${card(T("Details"), `<div class="fields">${t.fields.map(f => `<div class="k">${esc(f.label)}</div><div>${cell(f, r.data[f.key], refs)}</div>`).join("")}
   <div class="k">${T("Tags")}</div><div>${r.tags ? r.tags.split(",").map(x => `<span class="badge">${esc(x.trim())}</span>`).join(" ") : '<span class="empty-v">—</span>'}</div></div>`, { flush: true })}
  <div>${servicesCard(r)}${await filesCard("record", id)}${await relationsCard("record", id)}</div></div>`;
}

function servicesCard(r) {
  const id = k => String(r.data[k] || "").replace(/\s/g, ""), remote = [];
  const open = (label, href, v) => `<tr><td class="strong">${label}</td><td class="mono small">${esc(v)} ${copyBtn(v)}</td><td class="num">${href ? `<a class="btn sm primary" href="${esc(href)}" ${href.startsWith("http") ? 'target="_blank" rel="noopener noreferrer"' : ""}>${T("Connect")}</a>` : ""}</td></tr>`;
  if (id("teamviewer_id")) remote.push(open("TeamViewer", "https://start.teamviewer.com/" + encodeURIComponent(id("teamviewer_id")), id("teamviewer_id")));
  if (id("anydesk_id")) remote.push(open("AnyDesk", "anydesk:" + encodeURIComponent(id("anydesk_id")), id("anydesk_id")));
  if (id("anyviewer_id")) remote.push(open("AnyViewer", "", id("anyviewer_id")));
  const links = (r.links || []).map(l => `<tr><td class="strong">${esc(l.service)} <span class="small muted" style="font-weight:400">${ago(l.seen)}</span><div style="margin-top:3px">${l.detail ? `<span class="badge ${STATE_TONE[l.state] || ""}" style="white-space:normal;text-align:left;height:auto">${esc(TS(l.detail))}</span>` : ""}</div></td><td class="num">${/^https?:\/\//i.test(l.url) ? `<a class="btn sm ${l.kind === "rhinoconnect" ? "primary" : ""}" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${l.kind === "rhinoconnect" ? T("Connect") : T("Open")}</a>` : ""}</td></tr>`);
  return (remote.length ? card(T("Remote access"), `<table>${remote.join("")}</table>`, { flush: true }) + '<div style="height:16px"></div>' : "") + (links.length ? card(T("Connected services"), `<table>${links.join("")}</table>`, { flush: true }) + '<div style="height:16px"></div>' : "");
}

/* ---------- relationships */
async function relationsCard(kind, id) {
  const rel = await GET(`/api/relations?kind=${kind}&id=${id}`);
  return card(T("Related items"), `<div class="list">${rel.length ? rel.map(x => `<a class="item" href="${hrefFor(x.kind, x.id)}"><span class="cell-ic">${ic(x.icon)}<span>${esc(x.label)}<small>${esc(subText(x.sub))}${x.note && x.note !== "via field" ? ` · ${esc(x.note)}` : ""}</small></span></span>${x.relation_id && canEdit() ? `<span class="icon-link" data-act="unlink" data-id="${x.relation_id}" title="${T("Remove link")}">${ic("unlink", "sm")}</span>` : ""}</a>`).join("")
    : empty(T("No related items. Link the passwords, backups, runbooks and vendors that belong with this."), "link-2")}</div>`,
    { flush: true, actions: canEdit() ? btn(T("Link"), "linkPicker", `data-kind="${kind}" data-id="${id}"`, "sm", "plus") : "" });
}
A.linkPicker = el => {
  modal(`<div class="modal-h"><h2>${T("Link an item")}</h2><a class="btn ghost icon" data-act="close">${ic("x")}</a></div><div class="modal-b">
  <div class="f"><label>${T("Find")}</label><input id="lp-q" placeholder="${T("Search assets, passwords and documents")}" data-kind="${el.dataset.kind}" data-id="${el.dataset.id}"></div>
  <div class="f"><label>${T("Relationship")} <span class="faint">${T("(optional)")}</span></label><input id="lp-note" placeholder="${T("e.g. admin login, backs up, runs on")}"></div>
  <div class="card list" id="lp-res">${empty(T("Type at least two characters."), "search")}</div></div>`);
  let t; $("#lp-q").addEventListener("input", e => {
    clearTimeout(t); t = setTimeout(async () => {
      const res = e.target.value.length < 2 ? [] : await GET("/api/search?q=" + encodeURIComponent(e.target.value));
      const items = res.filter(x => !(x.kind === el.dataset.kind && String(x.id) === el.dataset.id)).slice(0, 15);
      $("#lp-res").innerHTML = items.length ? items.map(x => `<a class="item" data-act="doLink" data-kind="${x.kind}" data-id="${x.id}"><span class="cell-ic">${ic(x.icon)}<span>${esc(x.label)}<small>${esc(subText(x.sub))}</small></span></span>${ic("plus", "sm")}</a>`).join("") : empty(T("No matches."), "search");
    }, 180);
  });
};
A.doLink = async el => {
  const q = $("#lp-q");
  await POST("/api/relations", { a_kind: q.dataset.kind, a_id: +q.dataset.id, b_kind: el.dataset.kind, b_id: +el.dataset.id, note: $("#lp-note").value });
  closeModal(); toast(T("Items linked")); route();
};
A.unlink = async el => { await DEL("/api/relations/" + el.dataset.id); toast(T("Link removed")); route(); };

/* ---------- passwords */
async function passwordsTable(orgId) {
  const rows = await GET(`/api/passwords${orgId ? "?org_id=" + orgId : ""}`);
  return `<div class="toolbar"><input placeholder="${T("Filter passwords")}" data-init="filter">${canEdit() && orgId ? btn(T("Add password"), "newPw", `data-org="${orgId}"`, "primary", "plus") : ""}</div>` +
    card("", rows.length ? `<table class="filterable"><tr><th>${T("Name")}</th>${orgId ? "" : `<th>${T("Organization")}</th>`}<th>${T("Category")}</th><th>${T("Username")}</th><th>${T("Password")}</th><th>${T("Rotation")}</th><th></th></tr>
  ${rows.map(p => `<tr class="click" data-href="#/password/${p.id}"><td><b>${esc(p.name)}</b></td>${orgId ? "" : `<td>${esc(p.org_name)}</td>`}<td>${esc(T(p.category))}</td>
  <td>${p.username ? `<span class="mono">${esc(p.username)}</span> ${copyBtn(p.username)}` : '<span class="empty-v">—</span>'}</td>
  <td class="nowrap">${canEdit() ? `<span class="secret" id="pw-${p.id}">••••••••••</span> <a class="icon-link" data-act="reveal" data-id="${p.id}" title="${T("Show for 20 seconds")}">${ic("eye", "sm")}</a><a class="icon-link" data-act="copyPw" data-id="${p.id}" title="${T("Copy password")}">${ic("copy", "sm")}</a>` : `<span class="faint">${T("Hidden")}</span>`}</td>
  <td>${p.rotate_days ? `<span class="badge ${p.overdue ? "bad" : "ok"}">${p.overdue ? T("Overdue") : T("Due")} ${esc(p.rotation_due)}</span>` : `<span class="faint small">${T("No policy")}</span>`}</td>
  <td class="num">${p.url ? `<a class="icon-link" href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer" title="${esc(p.url)}">${ic("external-link", "sm")}</a>` : ""}</td></tr>`).join("")}</table>`
      : empty(T("No passwords stored. Passwords are encrypted at rest and every view is logged."), "key-round"), { flush: true });
}
async function pageVault() { return pageHead({ title: T("Passwords"), icon: "key-round", sub: T("All organizations. Every view and copy is recorded in the audit log.") }) + await passwordsTable(null); }
A.reveal = async el => {
  const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); const span = $("#pw-" + el.dataset.id);
  span.textContent = s.password; setTimeout(() => { if (span) span.textContent = "••••••••••"; }, 20000);
};
A.copyPw = async el => { const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); copy(s.password); };
function pwForm(orgId, p = {}) {
  formModal(p.id ? T("Edit password") : T("New password"), "savePw", `<input type="hidden" name="id" value="${p.id || ""}"><input type="hidden" name="org_id" value="${orgId}">
  <div class="formgrid"><div class="f"><label>${T("Name")}</label><input name="name" required value="${esc(p.name)}" placeholder="${T("e.g. Domain administrator")}"></div>
  <div class="f"><label>${T("Category")}</label><input name="category" list="pwcats" value="${esc(p.category || T("General"))}"><datalist id="pwcats">${[T("Active Directory"), T("Microsoft 365"), T("Network Device"), T("Server Local Admin"), T("Application"), T("Vendor Portal"), "Wi-Fi", T("Domain Registrar"), T("Backup"), T("Service Account"), T("Database")].map(c => `<option>${c}</option>`).join("")}</datalist></div>
  <div class="f"><label>${T("Username")}</label><input name="username" value="${esc(p.username)}" autocomplete="off" class="mono" spellcheck="false"></div>
  <div class="f"><label>${T("Password")}</label><div class="row" style="flex-wrap:nowrap"><input name="password" id="pwfield" type="text" class="mono" spellcheck="false" autocomplete="new-password" ${p.id ? `placeholder="${T("Leave blank to keep current")}"` : "required"}>${btn("", "genPw", `title="${T("Generate")}"`, "icon", "dices")}</div></div>
  <div class="f"><label>${T("URL")}</label><input name="url" value="${esc(p.url)}" placeholder="https://"></div>
  <div class="f"><label>${T("Rotate every")}</label><div class="row" style="flex-wrap:nowrap"><input name="rotate_days" type="number" min="0" value="${p.rotate_days || 0}" style="max-width:110px"><span class="muted">${T("days (0 = no policy)")}</span></div></div>
  <div class="f wide"><label>${T("Notes")}</label><textarea name="notes" placeholder="${T("Encrypted along with the password")}">${esc(p.notes)}</textarea></div></div>`, { submit: p.id ? T("Save changes") : T("Save password") });
}
A.newPw = el => pwForm(+el.dataset.org);
A.editPw = async el => { const [list, s] = await Promise.all([GET("/api/passwords"), POST(`/api/passwords/${el.dataset.id}/reveal`)]); const x = list.find(i => i.id === +el.dataset.id); pwForm(x.org_id, { ...x, notes: s.notes }); };
A.genPw = async () => { $("#pwfield").value = (await GET("/api/generate-password?length=24")).password; };
F.savePw = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = +d.org_id; d.rotate_days = +d.rotate_days || 0; if (id && !d.password) d.password = null;
  const p = id ? await PUT("/api/passwords/" + id, d) : await POST("/api/passwords", d);
  closeModal(); toast(id ? T("Password updated") : T("Password saved")); if (location.hash === "#/password/" + p.id) route(); else location.hash = "#/password/" + p.id;
};
A.delPw = async el => { if (!confirm(T("Delete this password permanently?"))) return; await DEL("/api/passwords/" + el.dataset.id); toast(T("Password deleted")); location.hash = "#/org/" + el.dataset.org + "/passwords"; };
async function pagePassword(id) {
  const p = (await GET("/api/passwords")).find(x => x.id === id); if (!p) return empty(T("Password not found."));
  const link = p.url ? `<a href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer">${esc(p.url)} ${ic("arrow-up-right", "sm")}</a>` : '<span class="empty-v">—</span>';
  return pageHead({
    trail: [[p.org_name, "#/org/" + p.org_id], [T("Passwords"), `#/org/${p.org_id}/passwords`]], title: esc(p.name), icon: "key-round", sub: `${T("Updated")} ${fmt(p.updated)} ${T("by")} ${esc(p.updated_by)}`,
    actions: canEdit() ? btn(T("Edit"), "editPw", `data-id="${id}"`, "", "pencil") + btn(T("Delete"), "delPw", `data-id="${id}" data-org="${p.org_id}"`, "danger", "trash-2") : ""
  }) + `<div class="grid side-panel">${card(T("Credential"), `<div class="fields">
   <div class="k">${T("Category")}</div><div>${esc(T(p.category))}</div>
   <div class="k">${T("Username")}</div><div>${p.username ? `<span class="mono">${esc(p.username)}</span> ${copyBtn(p.username)}` : '<span class="empty-v">—</span>'}</div>
   <div class="k">${T("Password")}</div><div>${canEdit() ? `<span class="secret" id="pw-${p.id}">••••••••••</span> <a class="icon-link" data-act="reveal" data-id="${p.id}" title="${T("Show for 20 seconds")}">${ic("eye", "sm")}</a><a class="icon-link" data-act="copyPw" data-id="${p.id}" title="${T("Copy")}">${ic("copy", "sm")}</a>` : `<span class="faint">${T("Viewers cannot see passwords")}</span>`}</div>
   <div class="k">${T("URL")}</div><div>${link}</div>
   <div class="k">${T("Rotation")}</div><div>${p.rotate_days ? `${T("Every")} ${p.rotate_days} ${T("days")} <span class="badge ${p.overdue ? "bad" : "ok"}">${p.overdue ? T("Overdue since") : T("Next due")} ${esc(p.rotation_due)}</span>` : `<span class="empty-v">${T("No policy")}</span>`}</div>
   <div class="k">${T("Last changed")}</div><div>${fmt(p.rotated_at)}</div>
   <div class="k">${T("Notes")}</div><div>${canEdit() ? `<a data-act="revealNotes" data-id="${p.id}">${T("Show notes")}</a><div id="notes-${p.id}" class="pre"></div>` : '<span class="empty-v">—</span>'}</div></div>`, { flush: true, meta: T("Views are logged") })}
  ${await relationsCard("password", id)}</div>`;
}
A.revealNotes = async el => { const s = await POST(`/api/passwords/${el.dataset.id}/reveal`); $("#notes-" + el.dataset.id).textContent = s.notes || T("No notes."); el.remove(); };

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
const templates = () => (LANG && LANG.templates) || TEMPLATES;
async function docsList(orgId) {
  const docs = await GET(orgId ? `/api/documents?org_id=${orgId}` : `/api/documents?scope=global`);
  const folders = {}; docs.forEach(d => (folders[d.folder] = folders[d.folder] || []).push(d));
  return `<div class="toolbar"><input placeholder="${T("Filter documents")}" data-init="filter">${canEdit() ? lbtn(T("New document"), `#/newdoc/${orgId || "kb"}`, "primary", "file-plus") : ""}</div>` +
    (docs.length ? `<div class="grid">${Object.keys(folders).sort().map(f => card(`<span class="cell-ic">${ic("folder")}${esc(T(f))}</span>`, `<table class="filterable">${folders[f].map(d => `<tr class="click" data-href="#/doc/${d.id}"><td><b>${esc(d.title)}</b> ${d.tags ? d.tags.split(",").map(t => `<span class="badge">${esc(t.trim())}</span>`).join(" ") : ""}</td><td class="muted small nowrap" style="width:240px">${T("Updated")} ${ago(d.updated)} ${T("by")} ${esc(d.updated_by.split("@")[0])}</td><td class="num nowrap" style="width:150px">${d.shared ? `<span class="badge ok">${T("Shared")}</span> ` : ""}${d.stale ? `<span class="badge warn">${T("Review due")}</span>` : ""}</td></tr>`).join("")}</table>`, { flush: true, meta: `${folders[f].length}` })).join("")}</div>`
      : card("", empty(T("No documents yet. Templates are available for network overviews, onboarding, offboarding, backups, IR contacts, runbooks and SOPs."), "file-text")));
}
async function pageKB() { return pageHead({ title: T("Knowledge Base"), icon: "book-open", sub: T("Internal standards, procedures and how-tos shared across all organizations") }) + await docsList(null); }
async function pageDoc(id) {
  const d = await GET("/api/documents/" + id);
  const trail = d.org_id ? [[d.org_name, "#/org/" + d.org_id], [T("Documents"), `#/org/${d.org_id}/documents`], [T(d.folder)]] : [[T("Knowledge Base"), "#/kb"], [T(d.folder)]];
  return pageHead({
    trail, title: esc(d.title), extra: (d.shared ? ` <span class="badge ok">${T("Shared")}</span>` : "") + (d.stale ? ` <span class="badge warn">${T("Review due")}</span>` : ""), sub: `${T("Updated")} ${fmt(d.updated)} ${T("by")} ${esc(d.updated_by)} · ${T("Last reviewed")} ${fmtD(d.reviewed)}`,
    actions: (canEdit() ? lbtn(T("Edit"), `#/doc/${id}/edit`, "", "pencil") + btn(T("Mark reviewed"), "reviewed", `data-id="${id}"`, "", "check") + (d.org_id ? btn(d.shared ? T("Stop sharing") : T("Share with client"), "shareDoc", `data-id="${id}" data-on="${d.shared ? "" : 1}"`, "", d.shared ? "eye-off" : "eye") : "") : "") + btn(T("History"), "versions", `data-id="${id}"`, "", "history") + (canEdit() ? btn(d.letterhead ? T("Remove letterhead") : T("Add letterhead"), "brandDoc", `data-id="${id}" data-on="${d.letterhead ? "" : 1}"`, "", "tag") : "") + btn(T("Print or save as PDF"), "printDoc", "", "", "printer") +
      (canEdit() ? btn(T("Delete"), "delDoc", `data-id="${id}" data-org="${d.org_id || ""}"`, "danger", "trash-2") : "")
  }) + `<div class="grid side-panel"><div class="card"><div class="card-b md-body" style="padding:24px 28px${accent(d.letterhead)}">${letterhead(d.letterhead)}${md(d.body) || `<span class="muted">${T("This document is empty.")}</span>`}</div></div><div>${await filesCard("document", id, !!d.org_id)}${await relationsCard("document", id)}</div></div>`;
}
async function pageDocEdit(id, orgKey) {
  const d = id ? await GET("/api/documents/" + id) : { title: "", folder: T("General"), body: "", tags: "", review_days: 0, org_id: orgKey === "kb" ? null : +orgKey };
  const cancel = id ? "#/doc/" + id : d.org_id ? "#/org/" + d.org_id + "/documents" : "#/kb";
  return pageHead({ title: id ? T("Edit document") : T("New document"), actions: id ? "" : `<label style="margin:0" class="muted">${T("Template")}</label><select id="tpl" data-init="tpl" style="width:220px">${Object.keys(templates()).map(k => `<option>${k}</option>`).join("")}</select>` }) +
    `<form data-form="saveDoc" class="card"><div class="card-b"><input type="hidden" name="id" value="${id || ""}"><input type="hidden" name="org_id" value="${d.org_id || ""}">
  <div class="formgrid"><div class="f"><label>${T("Title")}</label><input name="title" required value="${esc(d.title)}"></div>
  <div class="f"><label>${T("Folder")}</label><input name="folder" value="${esc(d.folder)}" list="folders"><datalist id="folders">${[T("General"), T("Procedures"), T("Network"), T("Security"), T("Onboarding"), T("Offboarding"), T("Backups"), T("Incident Response"), T("Vendors"), T("Policies"), T("Troubleshooting")].map(x => `<option>${x}</option>`).join("")}</datalist></div>
  <div class="f"><label>${T("Tags")}</label><input name="tags" value="${esc(d.tags)}" placeholder="${T("Comma separated")}"></div>
  <div class="f"><label>${T("Review every")}</label><div class="row" style="flex-wrap:nowrap"><input type="number" min="0" name="review_days" value="${d.review_days || 0}" style="max-width:110px"><span class="muted">${T("days (0 = default)")}</span></div></div></div>
  <div class="split"><div><label>${T("Content (Markdown)")}</label><textarea class="md" name="body" id="mdsrc" data-init="mdlive">${esc(d.body)}</textarea></div><div><label>${T("Preview")}</label><div class="card md-body" id="mdprev" style="min-height:520px;max-height:72vh;overflow:auto;padding:16px 20px"></div></div></div></div>
  <div class="modal-f">${lbtn(T("Cancel"), cancel)}<button class="btn primary">${id ? T("Save changes") : T("Create document")}</button></div></form>`;
}
INIT.mdlive = el => { const upd = () => $("#mdprev").innerHTML = md(el.value); el.addEventListener("input", upd); upd(); };
INIT.tpl = el => el.addEventListener("change", () => {
  const s = $("#mdsrc"); if (s.value && !confirm(T("Replace the current content with this template?"))) return;
  s.value = templates()[el.value]; s.dispatchEvent(new Event("input")); const t = $("input[name=title]"); if (!t.value && el.selectedIndex) t.value = el.value;
});
F.saveDoc = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = d.org_id ? +d.org_id : null; d.review_days = +d.review_days || 0;
  const r = id ? await PUT("/api/documents/" + id, d) : await POST("/api/documents", d); toast(id ? T("Document saved") : T("Document created")); location.hash = "#/doc/" + r.id;
};
A.reviewed = async el => { await POST(`/api/documents/${el.dataset.id}/reviewed`); toast(T("Marked as reviewed")); route(); };
A.delDoc = async el => { if (!confirm(T("Delete this document and its version history?"))) return; await DEL("/api/documents/" + el.dataset.id); toast(T("Document deleted")); location.hash = el.dataset.org ? `#/org/${el.dataset.org}/documents` : "#/kb"; };
A.versions = async el => {
  const v = await GET(`/api/documents/${el.dataset.id}/versions`); S._versions = v;
  modal(`<div class="modal-h"><h2>${T("Version history")}</h2><a class="btn ghost icon" data-act="close">${ic("x")}</a></div><div class="modal-b"><div class="grid" style="grid-template-columns:240px 1fr">
  <div class="card list">${v.map((x, i) => `<a class="item" data-act="showVer" data-i="${i}"><span>${fmt(x.created)}<small style="display:block;margin:0">${esc(x.author)}</small></span></a>`).join("")}</div>
  <div class="card"><div class="card-b md-body" id="verbody" style="max-height:66vh;overflow:auto">${empty(T("Select a version to view it."), "history")}</div></div></div></div>`, true);
};
A.showVer = el => { const x = S._versions[+el.dataset.i]; $("#verbody").innerHTML = `<h2>${esc(x.title)}</h2>` + md(x.body); };

/* ---------- search */
async function pageSearch(q) {
  const res = await GET("/api/search?q=" + encodeURIComponent(q)); const groups = {};
  res.forEach(r => (groups[r.kind] = groups[r.kind] || []).push(r));
  const names = { org: T("Organizations"), record: T("Assets"), password: T("Passwords"), document: T("Documents") };
  return pageHead({ title: `${T("Results for “")}${esc(q)}”`, sub: T(res.length === 1 ? "{0} match" : "{0} matches", res.length) }) +
    (res.length ? `<div class="grid">${Object.keys(groups).map(k => card(names[k], `<div class="list">${groups[k].map(r => `<a class="item" href="${hrefFor(r.kind, r.id)}"><span class="cell-ic">${ic(r.icon)}<span>${esc(r.label)}<small>${esc(subText(r.sub))}</small></span></span></a>`).join("")}</div>`, { flush: true, meta: groups[k].length })).join("")}</div>` : card("", empty(T("Nothing matched. Try a hostname, IP address, serial number or part of a document."), "search")));
}

/* ---------- profile */
const keysTable = keys => keys.length ? `<table><tr><th>${T("Name")}</th><th>${T("Key")}</th><th>${T("Last used")}</th><th></th></tr>${keys.map(k => `<tr><td class="strong">${esc(k.name)}</td><td class="mono">${esc(k.prefix)}…</td><td class="muted small">${k.last_used ? ago(k.last_used) : T("Never")}</td><td class="num"><a class="btn sm danger" data-act="delKey" data-id="${k.id}">${T("Revoke")}</a></td></tr>`).join("")}</table>` : empty(T("No API keys."), "key-square");
async function pageProfile() {
  const keys = isClient() ? [] : await GET("/api/apikeys");
  return pageHead({ title: T("Account"), sub: `${esc(S.me.email)} · ${esc(roleName(S.me.role))}` }) + `<div class="grid g2">
  ${card(T("Change password"), `<form data-form="chpw"><div class="f"><label>${T("Current password")}</label><input type="password" name="current" required autocomplete="current-password"></div><div class="f"><label>${T("New password")}</label><input type="password" name="new" minlength="10" required autocomplete="new-password"><div class="hint">${T("At least 10 characters.")}</div></div><button class="btn primary">${T("Update password")}</button></form>`)}
  ${card(T("Authenticator app"), S.me.authenticator
    ? `<p class="muted" style="margin-top:0">${T("You need a code from your authenticator app each time you sign in.")}</p><div class="row">${btn(T("New recovery codes"), "totpCodes")}${btn(T("Turn off"), "totpOff", "", "danger")}</div>`
    : `<p class="muted" style="margin-top:0">${T("Ask for a 6-digit code as well as your password when you sign in. Works with Microsoft Authenticator, Google Authenticator, Authy, 1Password and similar apps.")}</p>${btn(T("Set up authenticator"), "totpStart", "", "primary", "smartphone")}`,
    { actions: S.me.authenticator ? `<span class="badge ok">${T("On")}</span>` : `<span class="badge">${T("Off")}</span>` })}
  ${card(T("Language"), `<form data-form="myLang"><div class="f"><label>${T("Language on this device")}</label>${langSelect(document.documentElement.lang)}</div><button class="btn primary">${T("Save language")}</button></form>`)}
  ${isClient() ? "" : card(T("API keys"), `<p class="muted" style="margin:0 16px 12px">${T("For scripts and automation. Send the key in the")} <code>X-API-Key</code> ${T("header.")} <a href="/api/docs" target="_blank" rel="noopener">${T("API reference")}</a></p>${keysTable(keys)}
   ${canEdit() ? `<form data-form="newKey" class="row" style="padding:12px 16px;border-top:1px solid var(--line);flex-wrap:nowrap"><input name="name" placeholder="${T("Key name, e.g. n8n")}" required><button class="btn">${T("Create key")}</button></form>` : ""}`, { flush: true })}</div>`;
}
F.chpw = async (f, d) => { await POST("/api/auth/password", d); toast(T("Password updated")); f.reset(); };
const TOTP = "/api/auth/authenticator";
const pwField = `<div class="f"><label>${T("Your password")}</label><input type="password" name="password" required autocomplete="current-password"></div>`;
const codeField = hint => `<div class="f"><label>${T("Code")}</label><input name="code" required autocomplete="one-time-code" spellcheck="false"><div class="hint">${hint}</div></div>`;
const showRecoveryCodes = codes => modal(`<div class="modal-h"><h2>${T("Save your recovery codes")}</h2></div><div class="modal-b"><p style="margin-top:0">${T("If you lose your phone, use one of these instead of a code. Each works once. Save them in your password manager now, because you won't see them again.")}</p>
  <pre class="secret" style="display:block;padding:10px 12px;margin:0;columns:2">${codes.map(esc).join("\n")}</pre></div>
  <div class="modal-f">${btn(T("Copy codes"), "copy", `data-v="${esc(codes.join("\n"))}"`, "", "copy")}${btn(T("I've saved them"), "closeRoute", "", "primary")}</div>`);
A.totpStart = () => formModal(T("Set up authenticator"), "totpStart", pwField, { submit: T("Continue") });
F.totpStart = async (f, d) => {
  const r = await POST(TOTP + "/setup", d);
  formModal(T("Set up authenticator"), "totpEnable", `<p style="margin-top:0">${T("Scan this with your authenticator app, then enter the 6-digit code it shows.")}</p>
    <div style="text-align:center"><img src="${esc(r.qr)}" alt="QR code for your authenticator app" style="width:220px;height:220px;border-radius:8px"></div>
    <p class="small muted">${T("Can't scan it? Enter this key in the app:")} <span class="secret" style="word-break:break-all">${esc(r.secret.match(/.{1,4}/g).join(" "))}</span> ${copyBtn(r.secret)}</p>${codeField(T("Codes change every 30 seconds."))}`, { submit: T("Turn on") });
};
F.totpEnable = async (f, d) => { const r = await POST(TOTP + "/enable", d); S.me.authenticator = true; route(); showRecoveryCodes(r.recovery_codes); };
A.totpCodes = () => formModal(T("New recovery codes"), "totpCodes", `<p style="margin-top:0">${T("Your old recovery codes will stop working.")}</p>${pwField}${codeField(T("From your authenticator app."))}`, { submit: T("Create new codes") });
F.totpCodes = async (f, d) => showRecoveryCodes((await POST(TOTP + "/recovery-codes", d)).recovery_codes);
A.totpOff = () => formModal(T("Turn off authenticator"), "totpOff", `<p style="margin-top:0">${T("You will sign in with only your password.")}</p>${pwField}${codeField(T("From your authenticator app, or a recovery code."))}`, { submit: T("Turn off") });
F.totpOff = async (f, d) => { await POST(TOTP + "/disable", d); S.me.authenticator = false; closeModal(); toast(T("Authenticator turned off")); route(); };
A.totpReset = async el => { if (!confirm(T("Turn off the authenticator for {0}? They will sign in with only their password until they set it up again.", el.dataset.email))) return; await DEL(`/api/users/${el.dataset.id}/authenticator`); toast(T("Authenticator reset")); route(); };
F.newKey = async (f, d) => {
  const k = await POST("/api/apikeys", d);
  modal(`<div class="modal-h"><h2>${T("API key created")}</h2></div><div class="modal-b"><p style="margin-top:0">${T("Copy this key now. You won't be able to see it again.")}</p><div class="secret" style="display:block;word-break:break-all;padding:10px 12px">${esc(k.key)}</div></div>
  <div class="modal-f">${btn(T("Copy key"), "copy", `data-v="${esc(k.key)}"`, "", "copy")}${btn(T("Done"), "closeRoute", "", "primary")}</div>`);
};
A.closeRoute = () => { closeModal(); route(); };
A.delKey = async el => { if (!confirm(T("Revoke this API key? Anything using it will stop working."))) return; await DEL("/api/apikeys/" + el.dataset.id); toast("API key revoked"); route(); };

/* ---------- administration */
async function pageAdmin(tab) {
  const tabs = [["users", T("Users"), "users"], ["types", T("Asset types"), "puzzle"], ["integrations", T("Integrations"), "plug"], ["alerts", T("Alerts"), "mail"], ["access", T("Sign-in and portal"), "shield-check"], ["apikeys", T("API keys"), "key-square"], ["audit", T("Audit log"), "scroll-text"], ["backup", T("Backup"), "database"]];
  let body = "";
  if (tab === "users") {
    const users = await GET("/api/users");
    body = `<div class="toolbar"><span class="muted small">${T("Admins manage everything. Editors create and edit and can view passwords. Viewers have read-only access and cannot view passwords. Clients see only their own organization, in the client portal.")}</span>${btn(T("Add user"), "userForm", "", "primary", "plus")}</div>` +
      card("", `<table><tr><th>${T("Name")}</th><th>${T("Email")}</th><th>${T("Role")}</th><th>${T("Status")}</th><th>${T("Authenticator")}</th><th>${T("Last sign-in")}</th><th></th></tr>${users.map(u => `<tr><td class="strong">${esc(u.name || "—")}</td><td>${esc(u.email)}</td><td>${esc(roleName(u.role))}${u.role === "client" ? `<div class="small muted">${esc((S.orgs.find(o => o.id === u.org_id) || { name: T("No organization") }).name)}</div>` : ""}</td><td>${u.active ? `<span class="badge ok">${T("Active")}</span>` : `<span class="badge bad">${T("Disabled")}</span>`}</td><td>${u.authenticator ? `<span class="badge ok">${T("On")}</span>` : `<span class="badge">${T("Off")}</span>`}</td><td class="muted small">${u.last_login ? ago(u.last_login) : T("Never")}</td><td class="num nowrap">${u.authenticator && u.id !== S.me.id ? btn(T("Reset authenticator"), "totpReset", `data-id="${u.id}" data-email="${esc(u.email)}"`, "sm") + " " : ""}${u.sso ? btn(T("Unlink SSO"), "ssoUnlink", `data-id="${u.id}" data-email="${esc(u.email)}"`, "sm") + " " : ""}<a class="btn sm" data-act="userForm" data-u='${esc(JSON.stringify(u))}'>${T("Edit")}</a></td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "types") {
    body = `<div class="toolbar"><span class="muted small">${T("Built-in types update with RhinoDocs. Add custom types for anything else, such as printers, cameras, Microsoft 365 tenants or OT devices.")}</span>${btn(T("Add custom type"), "typeForm", "", "primary", "plus")}</div>` +
      card("", `<table><tr><th>${T("Type")}</th><th>${T("Fields")}</th><th>${T("Source")}</th><th></th></tr>${S.types.map(t => `<tr><td><span class="cell-ic">${ic(t.icon)}<b>${esc(t.name)}</b></span></td><td class="small">${t.fields.map(f => esc(f.label)).join(", ")}</td><td>${t.builtin ? `<span class="badge">${T("Built-in")}</span>` : `<span class="badge ok">${T("Custom")}</span>`}</td><td class="num nowrap">${t.builtin ? "" : btn(T("Edit"), "typeForm", `data-id="${t.id}"`, "sm") + " " + btn(T("Delete"), "delType", `data-id="${t.id}"`, "sm danger")}</td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "integrations") {
    const [st, cs] = await Promise.all([GET("/api/integrations"), GET("/api/connections")]);
    S.catalog = cs.catalog; S.connections = cs.connections;
    const box = (k, name, desc, env) => card(name, `<p class="muted" style="margin-top:0">${desc}</p>
    ${st[k].configured ? `<div class="fields card" style="margin-bottom:14px"><div class="k">${T("Endpoint")}</div><div class="mono">${esc(st[k].url)}</div><div class="k">${T("Last sync")}</div><div>${st[k].last_ok ? ago(st[k].last_ok) : T("Never")}${st[k].error ? ` <span class="badge bad">${T("Failed")}</span> <span class="small">${esc(TS(st[k].error))}</span>` : ""}</div></div><label class="check" style="margin-bottom:14px"><input type="checkbox" id="co-${k}" checked> ${T("Create organizations that don't exist yet")}</label>${btn(T("Sync now"), "sync", `data-k="${k}"`, "primary", "refresh-cw")}`
      : `<p class="small">${T("Add these to")} <code>.env</code> ${T("and run")} <code>docker compose up -d</code>:</p><pre class="secret" style="display:block;white-space:pre-wrap;padding:10px 12px;margin:0">${env}</pre>`}<div id="sync-${k}" style="margin-top:12px"></div>`,
      { actions: st[k].configured ? `<span class="badge ok">${T("Connected")}</span>` : `<span class="badge">${T("Not configured")}</span>` });
    body = `<div class="toolbar"><span class="muted small">${T("RhinoDocs only reads from these services. It never changes them.")}</span><span class="row">${btn(T("Import from Vaultwarden"), "bwImport", "", "", "key-round")}${btn(T("Add integration"), "connPick", "", "primary", "plus")}</span></div>` +
      card(T("Connected services"), connTable(cs.connections), { flush: true }) + `<div style="height:16px"></div><div class="grid g2">${box("snipeit", "Snipe-IT", T("Imports hardware into Configurations. Each Snipe-IT company maps to an organization. Serial number, asset tag, model, status, warranty and purchase date stay in sync."), "SNIPEIT_URL=https://snipeit.example.com\nSNIPEIT_TOKEN=&lt;API token&gt;")}
    ${box("tacticalrmm", "TacticalRMM", T("Imports agents into Configurations. Each TacticalRMM client maps to an organization. Devices that already exist from Snipe-IT are matched by serial number or hostname and merged."), "TRMM_URL=https://api.example.com\nTRMM_API_KEY=&lt;API key&gt;")}</div>
    ${st.snipeit.configured || st.tacticalrmm.configured ? `<div style="margin-top:16px">${card(T("Snipe-IT and TacticalRMM schedule"), `<form data-form="envSync"><div class="formgrid"><div class="f"><label>${T("Sync")}</label>${intervalSelect(st.schedule.interval)}</div></div><label class="check" style="margin-bottom:14px"><input type="checkbox" name="create_orgs" ${st.schedule.create_orgs ? "checked" : ""}> ${T("Create organizations that don't exist yet")}</label><button class="btn primary">${T("Save schedule")}</button></form>`)}</div>` : ""}
    <div style="margin-top:16px">${card(T("REST API"), `<p class="muted" style="margin-top:0">${T("Everything in RhinoDocs is available over the API. Create a key under Account, then see the")} <a href="/api/docs" target="_blank" rel="noopener">${T("API reference")}</a>. ${T("Example: register a laptop from a provisioning script.")}</p>
    <pre class="secret" style="display:block;white-space:pre;overflow:auto;padding:12px;margin:0">$h = @{ "X-API-Key" = "rd_..." }
$body = @{ org_id = 1; type = "configuration"; name = $env:COMPUTERNAME
  data = @{ kind = "Laptop"; hostname = $env:COMPUTERNAME
            serial = (Get-CimInstance Win32_BIOS).SerialNumber
            os = (Get-CimInstance Win32_OperatingSystem).Caption } } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri "https://docs.example.com/api/records" -Headers $h -Body $body -ContentType "application/json"</pre>`)}</div>`;
    pollRunning();
  } else if (tab === "alerts") {
    body = alertsPage(await GET("/api/alerts"));
  } else if (tab === "access") {
    body = await accessPage();
  } else if (tab === "apikeys") {
    body = card(T("All API keys"), keysTable(await GET("/api/apikeys")), { flush: true, meta: T("Users create their own keys under Account") });
  } else if (tab === "audit") {
    const log = await GET("/api/audit?limit=500");
    const tone = a => ({ reveal: "warn", login_failed: "bad", sso_failed: "bad", share: "warn", sync_failed: "bad", code_failed: "bad", authenticator_off: "warn", authenticator_reset: "warn", delete: "bad", login: "ok" }[a] || "");
    body = `<div class="toolbar"><input placeholder="${T("Filter audit log")}" data-init="filter"><span class="muted small">${T("Latest 500 events. Source IP comes from Cloudflare when proxied.")}</span></div>` +
      card("", `<table class="filterable"><tr><th>${T("Time")}</th><th>${T("User")}</th><th>${T("Event")}</th><th>${T("Object")}</th><th>${T("Detail")}</th><th>${T("Source IP")}</th></tr>${log.map(a => `<tr class="click"><td class="muted small nowrap">${fmt(a.ts)}</td><td>${esc(a.user)}</td><td><span class="badge ${tone(a.action)}">${esc(T(a.action.replace("_", " ")))}</span></td><td class="small">${esc(T(a.kind))}${a.obj_id ? " #" + a.obj_id : ""}</td><td>${esc(a.detail)}</td><td class="mono small">${esc(a.ip)}</td></tr>`).join("")}</table>`, { flush: true });
  } else if (tab === "backup") {
    body = `<div class="grid g2">${card(T("Export"), `<p class="muted" style="margin-top:0">${T("Downloads organizations, asset types, records, documents and relationships as JSON. Passwords and attached files are not included.")}</p>${lbtn(T("Download export"), "/api/backup", "primary", "download", "download")}
    <p class="small muted" style="margin-bottom:0">${T("An export that includes decrypted passwords is available at")} <code>/api/backup?include_secrets=true</code>. ${T("Store that file as carefully as the passwords themselves.")}</p>`)}
    ${card(T("Scheduled backups"), `<p class="muted" style="margin-top:0">${T("The database and attached files are stored in the")} <code>rhinodocs_data</code> ${T("volume. Run this nightly from cron and copy")} <code>/data/backups</code> ${T("offsite:")}</p><pre class="secret" style="display:block;white-space:pre-wrap;padding:10px 12px">docker compose exec -T rhinodocs python -m app.backup</pre><p class="small muted" style="margin-bottom:0">${T("Keep the vault key")} (<code>RHINODOCS_SECRET_KEY</code>${T(") separately. Passwords in a backup can't be decrypted without it.")}</p>`)}</div>`;
  }
  return pageHead({ title: T("Administration"), icon: "settings" }) + `<div class="tabs">${tabs.map(([k, l, i]) => `<a href="#/admin/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${l}</a>`).join("")}</div>${body}`;
}
A.userForm = el => {
  const u = el.dataset.u ? JSON.parse(el.dataset.u) : { role: "editor", active: true };
  formModal(u.id ? T("Edit user") : T("Add user"), "saveUser", `<input type="hidden" name="id" value="${u.id || ""}">
  <div class="formgrid"><div class="f"><label>${T("Full name")}</label><input name="name" value="${esc(u.name)}"></div><div class="f"><label>${T("Email")}</label><input name="email" type="email" required value="${esc(u.email)}" ${u.id ? "readonly" : ""}></div>
  <div class="f"><label>${T("Role")}</label><select name="role" id="user-role">${[["admin", T("Admin")], ["editor", T("Editor")], ["viewer", T("Viewer")], ["client", T("Client (portal only)")]].map(([v, l]) => `<option value="${v}" ${v === u.role ? "selected" : ""}>${l}</option>`).join("")}</select></div>
  <div class="f"><label>${u.id ? T("New password") : T("Password")}</label><input name="password" type="password" autocomplete="new-password" ${u.id ? `placeholder="${T("Leave blank to keep current")}"` : 'required minlength="10"'}></div>
  <div class="f" id="user-org"><label>${T("Organization they can see")}</label><select name="org_id"><option value="">${T("Select…")}</option>${S.orgs.map(o => `<option value="${o.id}" ${o.id === u.org_id ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></div></div>
  <label class="check"><input type="checkbox" name="active" ${u.active ? "checked" : ""}> ${T("Account active")}</label>`, { submit: u.id ? T("Save changes") : T("Add user") });
  INIT.userRole($("#user-role"));
};
F.saveUser = async (f, d) => { const id = d.id; delete d.id; if (!d.password) d.password = null; d.org_id = d.role === "client" ? +d.org_id : null; id ? await PUT("/api/users/" + id, d) : await POST("/api/users", d); closeModal(); toast(id ? T("User updated") : T("User added")); route(); };
A.sync = async el => {
  const k = el.dataset.k, out = $("#sync-" + k); out.innerHTML = `<span class="muted small">${T("Syncing…")}</span>`;
  try { const r = await POST(`/api/integrations/${k}/sync`, { create_orgs: $("#co-" + k).checked }); out.innerHTML = `<span class="badge ok">${T("{0} created, {1} updated, {2} skipped", r.created, r.updated, r.skipped)}</span>`; await refreshMeta(); renderNav(); }
  catch (e) { out.innerHTML = `<span class="badge bad">${esc(e.message)}</span>`; }
};
/* ---------- integrations */
const INTERVALS = [[0, T("Only when I choose Sync now")], [15, T("Every 15 minutes")], [60, T("Every hour")], [360, T("Every 6 hours")], [1440, T("Every day")]];
const intervalSelect = v => `<select name="interval">${INTERVALS.map(([n, l]) => `<option value="${n}" ${n === v ? "selected" : ""}>${l}</option>`).join("")}</select>`;
const STATE_TONE = { ok: "ok", warn: "warn", bad: "bad", off: "", "": "" };
function connResult(c) {
  if (c.running) return `<span class="badge">${T("Syncing…")}</span>`;
  if (c.last_error) return `<span class="badge bad">${T("Failed")}</span> <span class="small">${esc(TS(c.last_error))}</span>`;
  if (!c.last_ok) return `<span class="muted small">${c.interval ? T("Starts within a minute") : T("Not run yet")}</span>`;
  const r = c.last_result || {}, parts = [["created", "added"], ["updated", "updated"], ["matched", "unchanged"], ["tickets", "tickets"], ["skipped", "skipped"]].filter(([k]) => r[k]).map(([k, l]) => T("{0} " + l, r[k]));
  return `<span class="badge ok">OK</span> <span class="small">${ago(c.last_ok)}: ${parts.join(", ") || T("nothing found")}</span>${(r.warnings || []).map(w => `<div class="small muted">${esc(TS(w))}</div>`).join("")}`;
}
const connTable = list => list.length ? `<table><tr><th>${T("Name")}</th><th>${T("Organization")}</th><th>${T("Schedule")}</th><th>${T("Last sync")}</th><th></th></tr>${list.map(c => `<tr><td class="strong">${esc(c.name)}${c.name !== c.service ? `<div class="small muted">${esc(c.service)}</div>` : ""}</td>
  <td>${c.org_id ? esc((S.orgs.find(o => o.id === c.org_id) || {}).name) : `<span class="muted">${T("Matched by name")}</span>`}</td><td class="small">${c.once ? T("One time") : c.interval ? INTERVALS.find(i => i[0] === c.interval)?.[1] || T("Every {0} minutes", c.interval) : T("Manual")}</td><td>${connResult(c)}</td>
  <td class="num nowrap">${c.running ? "" : btn(c.once ? T("Run import") : T("Sync now"), "connSync", `data-id="${c.id}"`, "sm") + " "}${btn(T("Edit"), "connForm", `data-id="${c.id}"`, "sm")} ${btn(T("Remove"), "connDel", `data-id="${c.id}" data-name="${esc(c.name)}"`, "sm danger")}</td></tr>`).join("")}</table>` : empty(T("No services connected yet."), "plug");
let pollTimer;
function pollRunning() {
  clearTimeout(pollTimer);
  if (S.connections.some(c => c.running)) pollTimer = setTimeout(() => { if (location.hash.startsWith("#/admin/integrations") && !$("#modal-root").innerHTML) route(); else pollRunning(); }, 2500);
}
A.connPick = () => {
  const groups = {};
  Object.entries(S.catalog).forEach(([k, v]) => (groups[v.group] = groups[v.group] || []).push([k, v]));
  modal(`<div class="modal-h"><h2>${T("Add integration")}</h2><a class="btn ghost icon" data-act="close" title="${T("Close")}">${ic("x")}</a></div><div class="modal-b">${Object.entries(groups).map(([g, list]) => `<h3 style="margin:14px 0 8px;font-size:13px">${esc(TS(g))}</h3><table>${list.map(([k, v]) => `<tr class="click" data-act="connForm" data-kind="${k}"><td class="strong nowrap" style="width:160px">${esc(v.name)}</td><td class="small">${esc(TS(v.desc))}</td></tr>`).join("")}</table>`).join("")}
    <h3 style="margin:14px 0 8px;font-size:13px">AnyViewer</h3><p class="small muted" style="margin:0">${T("AnyViewer doesn't offer a way to connect. Type a device's AnyViewer ID into its configuration to get a copy button there.")}</p></div>`, true);
};
A.connForm = el => {
  const c = el.dataset.id ? S.connections.find(x => x.id === +el.dataset.id) : null, kind = c ? c.kind : el.dataset.kind, v = S.catalog[kind], s = c ? c.settings : {};
  const input = f => `<div class="f"><label>${esc(TS(f.label))}</label>${f.options.length ? `<select name="s.${f.key}">${f.options.map(o => `<option ${o === s[f.key] ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
    : `<input name="s.${f.key}" ${f.secret ? `type="password" autocomplete="new-password"` : `value="${esc(s[f.key])}" spellcheck="false"`} ${c && f.secret ? `placeholder="${T("Saved. Leave blank to keep it")}"` : `required placeholder="${esc(f.placeholder)}"`}>`}</div>`;
  formModal(c ? T("Edit {0}", esc(c.name)) : T("Connect {0}", esc(v.name)), "saveConn", `<input type="hidden" name="id" value="${c ? c.id : ""}"><input type="hidden" name="kind" value="${kind}">
    <p style="margin-top:0">${esc(TS(v.desc))}</p><p class="small muted">${esc(TS(v.help))}</p>
    <div class="formgrid"><div class="f"><label>${T("Name")}</label><input name="name" required value="${esc(c ? c.name : v.name)}"></div>
    <div class="f"><label>${T("Organization")}</label><select name="org_id"><option value="">${v.by_name ? T("Match by name in {0}", esc(v.name)) : v.create ? T("Choose an organization") : T("Any (match devices by name or IP)")}</option>${S.orgs.map(o => `<option value="${o.id}" ${c && c.org_id === o.id ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></div>
    ${v.fields.map(input).join("")}${v.once ? "" : `<div class="f"><label>${T("Sync")}</label>${intervalSelect(c ? c.interval : v.interval)}</div>`}</div>
    ${v.group === "Cloud and tickets" && kind === "zammad" ? "" : `<label class="check"><input type="checkbox" name="create_items" ${(c ? c.create_items : v.create) ? "checked" : ""}> ${T("Add items that aren't in RhinoDocs yet")}</label>`}
    ${v.by_name ? `<label class="check"><input type="checkbox" name="create_orgs" ${(c ? c.create_orgs : v.once) ? "checked" : ""}> ${T("Create organizations that don't exist yet")}</label>` : ""}
    ${v.self_hosted ? `<label class="check"><input type="checkbox" name="s.verify_tls" ${s.verify_tls === false ? "" : "checked"}> ${T("Check the server's certificate (turn off only for self-signed certificates)")}</label>` : ""}`, { wide: true, submit: c ? T("Save changes") : v.once ? T("Save and run import") : T("Connect") });
};
F.saveConn = async (f, d) => {
  const body = { kind: d.kind, name: d.name, org_id: +d.org_id || null, interval: +d.interval || 0, create_orgs: !!d.create_orgs, create_items: !!d.create_items, settings: {} };
  Object.keys(d).filter(k => k.startsWith("s.")).forEach(k => body.settings[k.slice(2)] = d[k]);
  const r = d.id ? await PUT("/api/connections/" + d.id, body) : await POST("/api/connections", body);
  await POST(`/api/connections/${r.id}/sync`); closeModal(); toast(d.id ? T("Saved. Syncing now") : T("Connected. Syncing now")); route();
};
A.connSync = async el => { await POST(`/api/connections/${el.dataset.id}/sync`); route(); };
A.connDel = async el => { if (!confirm(T("Remove {0}? Everything it added stays in RhinoDocs.", el.dataset.name))) return; await DEL("/api/connections/" + el.dataset.id); toast(T("Integration removed")); route(); };
F.envSync = async (f, d) => { await PUT("/api/integrations/schedule", { interval: +d.interval, create_orgs: d.create_orgs }); toast(T("Schedule saved")); };
A.bwImport = () => formModal(T("Import from Vaultwarden"), "bwImport", `<p style="margin-top:0">${T("In Vaultwarden or Bitwarden, open Tools, then Export vault, and choose the plain")} <b>.json</b> ${T("format. That file holds readable passwords, so delete it when you're done.")}</p>
  <div class="f"><label>${T("Export file")}</label><input type="file" id="bwfile" accept=".json,application/json" required></div>
  <div class="f"><label>${T("Organization")}</label><select name="org_id" required><option value="">${T("Choose an organization")}</option>${S.orgs.map(o => `<option value="${o.id}">${esc(o.name)}</option>`).join("")}</select><div class="hint">${T("Collections or folders named after another organization go there instead. Admins and editors can view imported passwords.")}</div></div>`, { submit: T("Import") });
F.bwImport = async (f, d) => {
  let data; try { data = JSON.parse(await $("#bwfile").files[0].text()); } catch { throw new Error(T("That file isn't a JSON export.")); }
  const r = await POST("/api/import/bitwarden", { org_id: +d.org_id, data }); closeModal(); toast(T("{0} passwords imported, {1} already here", r.created, r.skipped)); (r.warnings || []).forEach(w => toast(TS(w))); route();
};

/* ---------- alerts */
function alertsPage(a) {
  const saved = k => a.saved.includes(k), check = (k, l) => `<label class="check"><input type="checkbox" name="${k}" ${a[k] ? "checked" : ""}> ${l}</label>`;
  const secret = (k, l, ph) => `<div class="f"><label>${l}</label><input name="${k}" type="password" autocomplete="new-password" placeholder="${saved(k) ? T("Saved. Leave blank to keep it") : ph}">${saved(k) ? `<label class="check small"><input type="checkbox" data-clear="${k}"> ${T("Remove the saved one")}</label>` : ""}</div>`;
  const tz = a.last_sent || a.enabled || a.timezone !== "UTC" ? a.timezone : Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  return `<form data-form="alerts"><div class="grid g2">${card(T("What to send"), `${check("enabled", `<b>${T("Send alerts")}</b>`)}<p class="small muted">${T("Sent once a day when something new needs attention. Each item is announced at first notice, then 14, 7 and 1 day before, and when it expires.")}</p>
    ${check("expirations", T("Warranties, domains, certificates, licenses and contracts"))}${check("rotations", T("Passwords due for rotation"))}${check("backups", T("Failed or old backups from Veeam and Datto"))}${check("sync_failures", T("Integrations that stop syncing"))}${check("checklists", T("Overdue onboarding and offboarding tasks"))}${check("projects", T("Overdue projects and their tasks"))}${check("weekly", T("Also send the full list every Monday"))}
    <div class="formgrid" style="margin-top:14px"><div class="f"><label>${T("First notice (days before)")}</label><input name="days" type="number" min="1" max="365" required value="${a.days}"></div>
    <div class="f"><label>${T("Time")}</label><select name="hour">${[...Array(24).keys()].map(h => `<option value="${h}" ${h === a.hour ? "selected" : ""}>${LANG ? `${h}:00` : `${h % 12 || 12}:00 ${h < 12 ? "AM" : "PM"}`}</option>`).join("")}</select></div>
    <div class="f"><label>${T("Time zone")}</label><input name="timezone" required value="${esc(tz)}" placeholder="${T("America/New_York")}"></div><div class="f"><label>${T("Address of RhinoDocs")}</label><input name="app_url" value="${esc(a.app_url || location.origin)}"></div></div>`, { meta: a.last_sent ? `${T("Last sent")} ${ago(a.last_sent)}` : "" })}
    <div>${card(T("Email"), `<div class="formgrid"><div class="f"><label>${T("Send to")}</label><input name="email_to" value="${esc(a.email_to)}" placeholder="${T("it@example.com, lead@example.com")}"></div><div class="f"><label>${T("Send from")}</label><input name="email_from" value="${esc(a.email_from)}" placeholder="docs@example.com"></div>
    <div class="f"><label>${T("Mail server")}</label><input name="smtp_host" value="${esc(a.smtp_host)}" placeholder="smtp.example.com"></div><div class="f"><label>${T("Port")}</label><input name="smtp_port" type="number" required value="${a.smtp_port}"></div>
    <div class="f"><label>${T("Security")}</label><select name="smtp_security">${[["starttls", "STARTTLS (587)"], ["ssl", "SSL/TLS (465)"], ["none", T("None")]].map(([v, l]) => `<option value="${v}" ${v === a.smtp_security ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="f"><label>${T("User name")}</label><input name="smtp_user" autocomplete="off" value="${esc(a.smtp_user)}"></div>${secret("smtp_password", T("Password"), "")}</div>`)}<div style="height:16px"></div>
    ${card(T("Teams and Slack"), `${secret("teams_url", T("Teams webhook"), "https://…")}<p class="small muted" style="margin-top:-6px">${T("In Teams, open the channel's Workflows and add the one that posts when a webhook request is received.")}</p>${secret("slack_url", T("Slack webhook"), "https://hooks.slack.com/…")}`)}</div></div>
    ${Object.entries(a.errors).map(([k, v]) => `<p><span class="badge bad">${esc(T(k))}: ${T("failed")}</span> ${esc(TS(v))}</p>`).join("")}
    <div class="row" style="margin-top:16px"><button class="btn primary">${T("Save alerts")}</button>${btn(T("Send test message"), "alertTest", "", "", "mail")}</div><div id="alert-test" style="margin-top:12px"></div></form>`;
}
F.alerts = async (f, d) => { d.hour = +d.hour; d.clear = [...f.querySelectorAll("[data-clear]:checked")].map(x => x.dataset.clear); await PUT("/api/alerts", d); toast(T("Alerts saved")); route(); };
A.alertTest = async () => {
  const out = $("#alert-test"); out.innerHTML = `<span class="muted small">${T("Sending with the saved settings…")}</span>`;
  try { out.innerHTML = Object.entries(await POST("/api/alerts/test")).map(([k, e]) => `<p>${e ? `<span class="badge bad">${esc(T(k))}: ${T("failed")}</span> ${esc(TS(e))}` : `<span class="badge ok">${esc(T(k))}: ${T("sent")}</span>`}</p>`).join(""); }
  catch (e) { out.innerHTML = `<span class="badge bad">${esc(e.message)}</span>`; }
};

const FTYPES = [["text", T("Text")], ["textarea", T("Long text")], ["number", T("Number")], ["date", T("Date")], ["bool", T("Yes / No")], ["select", T("Dropdown")], ["url", "URL"], ["ip", T("IP address")], ["email", T("Email")], ["phone", T("Phone")], ["ref", T("Link to asset")]];
function fieldRow(f = { type: "text" }) {
  return `<tr class="frow"><td><input class="fl" value="${esc(f.label)}" placeholder="${T("Field label")}"></td><td><select class="ft">${FTYPES.map(([v, l]) => `<option value="${v}" ${v === f.type ? "selected" : ""}>${l}</option>`).join("")}</select></td>
  <td><input class="fo" value="${esc((f.options || []).join(", "))}" placeholder="${T("Dropdown options")}"></td><td><select class="fr"><option value="">—</option>${S.types.map(t => `<option value="${t.slug}" ${t.slug === f.ref ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></td>
  <td style="text-align:center"><input type="checkbox" class="freq" ${f.required ? "checked" : ""}></td><td style="text-align:center"><input type="checkbox" class="fexp" ${f.expiry ? "checked" : ""}></td><td style="text-align:center"><input type="checkbox" class="flist" ${f.list ? "checked" : ""}></td><td><a class="icon-link" data-act="rmField" title="${T("Remove field")}">${ic("x", "sm")}</a></td></tr>`;
}
A.typeForm = el => {
  const t = el.dataset.id ? S.types.find(x => x.id === +el.dataset.id) : { name: "", icon: "box", fields: [{ label: T("Notes"), type: "textarea" }], sort: 100 };
  const cur = ICONS.has(t.icon) ? t.icon : "box";
  formModal(t.id ? T("Edit asset type") : T("New asset type"), "saveType", `<input type="hidden" name="id" value="${t.id || ""}">
  <div class="f"><label>${T("Name")}</label><input name="name" required value="${esc(t.name)}" placeholder="${T("Plural, e.g. Printers")}"></div>
  <div class="f"><label>${T("Icon")}</label><div class="row">${TYPE_ICONS.map(n => `<label class="btn icon ${n === cur ? "primary" : ""}" title="${n}" style="margin:0"><input type="radio" name="icon" value="${n}" ${n === cur ? "checked" : ""} hidden data-init="iconpick">${ic(n)}</label>`).join("")}</div></div>
  <label>${T("Fields")}</label><table class="ftable"><tr><th>${T("Label")}</th><th>${T("Type")}</th><th>${T("Options")}</th><th>${T("Links to")}</th><th>${T("Required")}</th><th>${T("Expiry")}</th><th>${T("Column")}</th><th></th></tr><tbody id="frows">${t.fields.map(fieldRow).join("")}</tbody></table>
  <p>${btn(T("Add field"), "addField", "", "sm", "plus")}</p><div class="hint">${T("Expiry dates appear in renewals and the health score. Column shows the field in list views.")}</div>`, { wide: true, submit: t.id ? T("Save changes") : T("Create type") });
  document.querySelectorAll("input[name=icon]").forEach(r => r.addEventListener("change", () => document.querySelectorAll("input[name=icon]").forEach(x => x.parentElement.classList.toggle("primary", x.checked))));
};
A.addField = () => $("#frows").insertAdjacentHTML("beforeend", fieldRow());
A.rmField = el => el.closest("tr").remove();
F.saveType = async (f, d) => {
  const fields = [...f.querySelectorAll(".frow")].map(r => ({ label: $(".fl", r).value.trim(), type: $(".ft", r).value, options: $(".fo", r).value.split(",").map(x => x.trim()).filter(Boolean), ref: $(".fr", r).value, required: $(".freq", r).checked, expiry: $(".fexp", r).checked, list: $(".flist", r).checked })).filter(x => x.label);
  const body = { name: d.name, icon: d.icon || "box", fields, sort: 100 };
  d.id ? await PUT("/api/types/" + d.id, body) : await POST("/api/types", body);
  closeModal(); await refreshMeta(); renderNav(); toast(T("Asset type saved")); route();
};
A.delType = async el => { if (!confirm(T("Delete this asset type?"))) return; await DEL("/api/types/" + el.dataset.id); await refreshMeta(); renderNav(); toast(T("Asset type deleted")); route(); };

/* ---------- files */
const fileSize = n => n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1)} MB`;
const isImg = f => f.mime.startsWith("image/");
const thumbs = (files, href) => files.some(isImg) ? `<div class="thumbs">${files.filter(isImg).map(f => `<a href="${href(f)}" target="_blank" rel="noopener" title="${esc(f.name)}"><img loading="lazy" src="${href(f)}" alt="${esc(f.name)}"></a>`).join("")}</div>` : "";
const fileHref = f => "/api/files/" + f.id;
function fileRows(files, withParent) {
  const share = !withParent || withParent === "org";
  return `<table class="files">${files.map(f => `<tr><td style="word-break:break-word"><a href="${fileHref(f)}" target="_blank" rel="noopener"><b>${esc(f.name)}</b></a><div class="small muted">${fileSize(f.size)} · ${fmtD(f.created)} ${T("by")} ${esc(f.created_by.split("@")[0])}${withParent && f.parent ? ` · ${T("on")} <a href="${hrefFor(f.parent.kind, f.parent.id)}">${esc(f.parent.label)}</a>` : ""}</div></td>
  <td class="num nowrap">${f.shared ? `<span class="badge ok">${T("Shared")}</span> ` : ""}${canEdit() ? (share ? `<a class="icon-link" data-act="shareFile" data-id="${f.id}" data-on="${f.shared ? "" : 1}" title="${f.shared ? T("Hide from the client portal") : T("Show in the client portal")}">${ic(f.shared ? "eye-off" : "eye", "sm")}</a>` : "") + `<a class="icon-link" data-act="delFile" data-id="${f.id}" data-name="${esc(f.name)}" title="${T("Delete")}">${ic("trash-2", "sm")}</a>` : ""}</td></tr>`).join("")}</table>`;
}
const uploadBtn = (kind, id, cls = "sm") => canEdit() ? btn(T("Add files"), "pickFiles", "", cls, "plus") + `<input type="file" multiple hidden data-upload data-kind="${kind}" data-id="${id}">` : "";
async function filesCard(kind, id, canShare = true) {
  const files = await GET(`/api/files?kind=${kind}&obj_id=${id}`);
  return card(T("Files"), files.length ? thumbs(files, fileHref) + fileRows(files, canShare ? "" : "kb") : empty(T("No files. Add diagrams, PDFs or photos."), "folder"), { flush: true, actions: uploadBtn(kind, id) }) + '<div style="height:16px"></div>';
}
async function orgFiles(id) {
  const files = await GET(`/api/orgs/${id}/files`);
  return `<div class="toolbar"><span class="muted small">${T("Includes files on this organization's assets and documents. Clients see only files marked Shared.")}</span><span>${uploadBtn("org", id, "primary")}</span></div>` +
    card("", files.length ? thumbs(files, fileHref) + fileRows(files, "org") : empty(T("No files yet. Add diagrams, PDFs or photos of racks."), "folder"), { flush: true });
}
A.pickFiles = el => el.nextElementSibling.click();
document.addEventListener("change", e => { if (e.target.matches("[data-upload]")) safe(() => uploadFiles(e.target)); });
async function uploadFiles(el) {
  const { kind, id } = el.dataset, files = [...el.files]; let done = 0;
  for (const f of files) {
    toast(T("Uploading {0}…", f.name));
    try {
      const r = await fetch(`/api/files?kind=${kind}&obj_id=${id}&name=${encodeURIComponent(f.name)}`, { method: "POST", headers: { "X-RhinoDocs": "1", "Content-Type": "application/octet-stream" }, credentials: "same-origin", body: f });
      if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(typeof e.detail === "string" ? TS(e.detail) : T("Upload failed ({0})", r.status)); }
      done++;
    } catch (e) { toast(`${f.name}: ${e.message}`, true); }
  }
  if (done) { toast(done === 1 ? T("File added") : T("{0} files added", done)); route(); }
}
A.shareFile = async el => { await PUT(`/api/files/${el.dataset.id}/shared`, { shared: !!el.dataset.on }); toast(el.dataset.on ? T("Shown in the client portal") : T("Hidden from the client portal")); route(); };
A.delFile = async el => { if (!confirm(T("Delete {0} permanently?", el.dataset.name))) return; await DEL("/api/files/" + el.dataset.id); toast(T("File deleted")); route(); };
A.shareDoc = async el => { await PUT(`/api/documents/${el.dataset.id}/shared`, { shared: !!el.dataset.on }); toast(el.dataset.on ? T("Shown in the client portal") : T("Hidden from the client portal")); route(); };

/* ---------- client onboarding and offboarding */
const CK = { onboarding: T("Onboarding"), offboarding: T("Offboarding") }, CK_DATE = { onboarding: T("Go-live date"), offboarding: T("Last day of service") };
const plainDate = d => d ? new Date(d + "T00:00").toLocaleDateString(LOCALE, { dateStyle: "medium" }) : "";
const progress = c => { const v = c.total ? Math.round(c.done / c.total * 100) : 0; return `<div class="bar" style="min-width:90px"><i style="width:${v}%;background:${v === 100 ? "var(--ok)" : "var(--brand)"}"></i></div><div class="small muted nowrap" style="margin-top:3px">${c.done} ${T("of")} ${c.total}</div>`; };
const kindBadge = k => `<span class="badge ${k === "offboarding" ? "warn" : ""}">${CK[k]}</span>`;
const checklistTable = (list, org) => `<table><tr>${org ? "" : `<th>${T("Client")}</th>`}<th>${T("Type")}</th><th style="width:16%">${T("Progress")}</th><th>${T("Date")}</th><th>${T("Next task")}</th></tr>${list.map(c => `<tr class="click" data-href="#/checklist/${c.id}">${org ? "" : `<td class="strong">${esc(c.org_name)}</td>`}<td>${kindBadge(c.kind)}</td><td>${progress(c)}</td><td class="nowrap">${plainDate(c.target)}</td>
  <td>${!c.active ? `<span class="badge ok">${T("Finished")}</span> <span class="small muted">${fmtD(c.finished)}</span>` : c.next ? esc(c.next.title) : T("Ready to finish")}${c.overdue ? ` <span class="badge bad">${c.overdue} ${T("overdue")}</span>` : ""}</td></tr>`).join("")}</table>`;
const startButtons = org => canEdit() ? btn(T("Start offboarding"), "startChecklist", `data-kind="offboarding" data-org="${org || ""}"`) + btn(T("Start onboarding"), "startChecklist", `data-kind="onboarding" data-org="${org || ""}"`, "primary", "plus") : "";
const personSelect = (name, v, none) => `<select name="${name}"><option value="">${none}</option>${S.staff.filter(x => x.active || x.id === v).map(x => `<option value="${x.id}" ${x.id === v ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>`;
const personName = id => (S.staff.find(x => x.id === id) || {}).name || "";

async function pageChecklists(tab) {
  const tabs = [["active", T("In progress"), "list-checks"], ["finished", T("Finished"), "archive"]].concat(isAdmin() ? [["tasks", T("Task lists"), "scroll-text"], ["documents", T("Document templates"), "file-text"]] : []);
  let body;
  if (tab === "tasks" && isAdmin()) body = taskListsPage(await GET("/api/checklist-templates"));
  else if (tab === "documents" && isAdmin()) body = paperworkPage(S.paper = await GET("/api/paperwork"));
  else {
    const d = await GET("/api/checklists"), list = d.items.filter(c => c.active === (tab !== "finished")); S.staff = d.staff;
    if (tab === "finished") list.sort((a, b) => a.finished < b.finished ? 1 : -1);
    body = card("", list.length ? checklistTable(list) : empty(tab === "finished" ? T("Nothing finished yet.") : T("No client is being onboarded or offboarded. Start one to get a checklist with due dates."), "list-checks"), { flush: true });
  }
  return pageHead({ title: T("Client onboarding and offboarding"), icon: "list-checks", sub: T("Checklists and documents for clients who are joining or leaving"), actions: startButtons() }) +
    `<div class="tabs">${tabs.map(([k, l, i]) => `<a href="#/checklists/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${l}</a>`).join("")}</div>${body}`;
}
async function orgChecklists(id) {
  const d = await GET("/api/checklists?org_id=" + id); S.staff = d.staff; d.items.sort((a, b) => b.active - a.active);
  return `<div class="toolbar"><span class="muted small">${T("Tasks, dates and documents for this client joining or leaving.")}</span><div class="row">${startButtons(id)}</div></div>` +
    card("", d.items.length ? checklistTable(d.items, true) : empty(T("No onboarding or offboarding for this client yet."), "list-checks"), { flush: true });
}
A.startChecklist = async el => {
  const kind = el.dataset.kind, on = kind === "onboarding", org = +el.dataset.org || 0;
  if (!S.staff) S.staff = (await GET("/api/checklists")).staff;
  const orgs = S.orgs.filter(o => o.id === org || !['Internal', 'Vendor'].includes(o.org_type) && o.status !== 'Offboarded');
  formModal(on ? T("Start onboarding") : T("Start offboarding"), "startChecklist", `<input type="hidden" name="kind" value="${kind}"><div class="formgrid">
    <div class="f"><label>${T("Client")}</label><select name="org_id" id="ck-org" ${on ? "" : "required"}><option value="">${on ? T("New client…") : T("Choose a client")}</option>${orgs.map(o => `<option value="${o.id}" ${o.id === org ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></div>
    ${on ? `<div class="f" id="ck-new"><label>${T("New client's name")}</label><input name="org_name" maxlength="200"></div>` : ""}
    <div class="f"><label>${CK_DATE[kind]}</label><input name="target" type="date" required></div>
    <div class="f"><label>${T("Led by")}</label>${personSelect("owner_id", S.me.id, T("Nobody yet"))}</div></div>
    <p class="small muted" style="margin-bottom:0">${on ? T("Due dates are set around the go-live date. You can change every task afterward. The client's status becomes Onboarding until you finish.") : T("Due dates are set around the last day. You can change every task afterward. The client's status becomes Offboarded when you finish.")}</p>`, { submit: on ? T("Start onboarding") : T("Start offboarding") });
  if (on) { const s = $("#ck-org"), n = $("#ck-new"), upd = () => { n.hidden = !!s.value; n.querySelector("input").required = !s.value; }; s.addEventListener("change", upd); upd(); }
};
F.startChecklist = async (f, d) => {
  const r = await POST("/api/checklists", { kind: d.kind, org_id: +d.org_id || null, org_name: d.org_id ? "" : d.org_name || "", target: d.target, owner_id: +d.owner_id || null });
  closeModal(); await refreshMeta(); toast(d.kind === "onboarding" ? T("Onboarding started") : T("Offboarding started")); location.hash = "#/checklist/" + r.id;
};

function taskCards(c, edit) {
  const groups = [];
  c.tasks.forEach(t => { let g = groups.find(x => x[0] === t.section); if (!g) groups.push(g = [t.section, []]); g[1].push(t); });
  const row = t => `<tr class="${t.state === "open" ? "" : "off"}"><td><button type="button" class="tick ${t.state}" role="checkbox" aria-checked="${t.state === "done"}" aria-label="${esc(t.title)}" data-act="taskTick" data-id="${t.id}" data-to="${t.state === "open" ? "done" : "open"}" ${edit ? "" : "disabled"}>${t.state === "done" ? ic("check") : t.state === "skipped" ? ic("x") : ""}</button></td>
    <td><b>${esc(t.title)}</b>${t.detail ? `<div class="small muted">${esc(t.detail)}</div>` : ""}${t.note ? `<div class="small pre" style="margin-top:4px">${esc(t.note)}</div>` : ""}
    ${t.state !== "open" ? `<div class="small muted">${t.state === "done" ? T("Done") : T("Not needed")} · ${esc(t.done_by)}, ${fmtD(t.done_at)}</div>` : ""}</td>
    <td class="wh small">${esc(personName(t.owner_id))}</td><td class="wh">${t.overdue ? `<span class="badge bad">${T("Due")} ${plainDate(t.due)}</span>` : `<span class="small muted">${plainDate(t.due)}</span>`}</td>
    <td class="wh">${edit ? `<a class="icon-link" data-act="taskForm" data-id="${t.id}" title="${T("Edit task")}">${ic("pencil", "sm")}</a>` : ""}</td></tr>`;
  return groups.map(([s, list]) => `<div style="margin-bottom:16px">${card(esc(s || T("Tasks")), `<table class="tasks">${list.map(row).join("")}</table>`, { flush: true, meta: `${list.filter(t => t.state !== "open").length} ${T("of")} ${list.length}` })}</div>`).join("") || card("", empty(T("No tasks. Add one to get started."), "list-checks"));
}
async function pageChecklist(id) {
  const c = S.check = await GET("/api/checklists/" + id); S.staff = c.staff; c.taskUrl = "/api/checklist-tasks/"; c.addUrl = `/api/checklists/${id}/tasks`;
  const edit = canEdit() && c.active;
  const on = c.kind === "onboarding", left = c.total - c.done, k = `data-id="${id}"`;
  return pageHead({
    trail: [[T("On & offboarding"), "#/checklists"], [c.org_name, "#/org/" + c.org_id]], title: `${CK[c.kind]}: ${esc(c.org_name)}`, icon: "list-checks", extra: c.active ? "" : ` <span class="badge ok">${T("Finished")}</span>`,
    sub: c.active ? `${CK_DATE[c.kind]}: <b>${plainDate(c.target)}</b>${c.owner_id ? ` · ${T("Led by")} ${esc(personName(c.owner_id))}` : ""}` : `${T("Finished")} ${fmtD(c.finished)} ${T("by")} ${esc(c.finished_by)}`,
    actions: (edit ? btn(T("Add task"), "taskForm", "", "", "plus") + btn(T("Edit"), "checkForm", "", "", "pencil") : "") + btn(T("Print"), "print", "", "", "printer") + (isAdmin() ? btn(T("Delete"), "checkDel", k, "danger", "trash-2") : "") +
      (!canEdit() ? "" : c.active ? btn(on ? T("Finish onboarding") : T("Finish offboarding"), "checkFinish", k, left ? "" : "primary", "check") : btn(T("Reopen"), "checkReopen", k, "", "history"))
  }) + `<div class="grid side-panel"><div>${taskCards(c, edit)}</div>
  <div>${card(T("Progress"), `${progress(c)}${c.overdue ? `<p style="margin:10px 0 0"><span class="badge bad">${c.overdue} ${T("overdue")}</span></p>` : ""}`)}<div style="height:16px"></div>
   ${card(T("Documents"), c.documents.length ? `<div class="list">${c.documents.map(d => `<a class="item" href="#/doc/${d.id}"><span class="cell-ic">${ic("file-text")}<span>${esc(d.title)}<div class="small muted">${ago(d.updated)}</div></span></span></a>`).join("")}</div>` : empty(on ? T("Create a welcome letter, onboarding plan or sign-off.") : T("Create a confirmation letter, handover document or sign-off."), "file-text"), { flush: true, actions: canEdit() ? btn(T("Generate"), "genDoc", k, "sm primary", "file-plus") : "" })}<div style="height:16px"></div>
   ${on ? healthCard(c) : stillOpenCard(c)}</div></div>`;
}
function healthCard(c) {
  return card(T("Documentation so far"), c.health.findings.length ? `<table>${c.health.findings.map(f => `<tr><td class="small">${esc(TS(f.text))}</td></tr>`).join("")}</table>` : empty(T("Nothing missing."), "circle-check"), { flush: true, actions: lbtn(T("Open"), "#/org/" + c.org_id, "sm"), meta: `${c.health.score} / 100` });
}
function stillOpenCard(c) {
  const s = c.still_open, n = (k, one, many) => `${k} ${T(k === 1 ? one : many)}`;
  const row = (bad, text, sub, href) => `<tr ${href ? `class="click" data-href="${href}"` : ""}><td><span class="cell-ic">${ic(bad ? "triangle-alert" : "circle-check")}<span>${text}${sub ? `<div class="small muted">${esc(sub)}</div>` : ""}</span></span></td></tr>`;
  return card(`${T("Still open in")} ${esc(S.brand)}`, `<table>${row(s.portal_users.length, n(s.portal_users.length, "active portal user", "active portal users"), s.portal_users.join(", "), isAdmin() && s.portal_users.length ? "#/admin/users" : "")}
    ${row(s.integrations.length, n(s.integrations.length, "integration for this client", "integrations for this client"), s.integrations.join(", "), isAdmin() && s.integrations.length ? "#/admin/integrations" : "")}
    ${row(s.shared_documents, n(s.shared_documents, "shared document", "shared documents"), "", `#/org/${c.org_id}/documents`)}
    ${row(s.passwords, n(s.passwords, "saved password", "saved passwords"), s.passwords ? T("Delete them when you no longer need to keep them") : "", `#/org/${c.org_id}/passwords`)}</table>`, { flush: true });
}
async function stay() { const y = window.scrollY; await route(); window.scrollTo(0, y); }
A.taskTick = async el => { await PUT(`${S.check.taskUrl}${el.dataset.id}/state`, { state: el.dataset.to }); await stay(); };
A.taskForm = el => {
  const t = S.check.tasks.find(x => x.id === +el.dataset.id) || { state: "open" }, sections = [...new Set(S.check.tasks.map(x => x.section).filter(Boolean))];
  formModal(t.id ? T("Edit task") : T("Add task"), "saveTask", `<input type="hidden" name="id" value="${t.id || ""}"><div class="formgrid">
    <div class="f wide"><label>${T("Task")}</label><input name="title" required maxlength="300" value="${esc(t.title)}"></div>
    <div class="f wide"><label>${T("Details")}</label><input name="detail" maxlength="1000" value="${esc(t.detail)}"></div>
    <div class="f"><label>${T("Section")}</label><input name="section" maxlength="200" value="${esc(t.section)}" list="ck-sections"><datalist id="ck-sections">${sections.map(s => `<option>${esc(s)}</option>`).join("")}</datalist></div>
    <div class="f"><label>${T("Status")}</label><select name="state">${[["open", T("To do")], ["done", T("Done")], ["skipped", T("Not needed")]].map(([v, l]) => `<option value="${v}" ${v === t.state ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="f"><label>${T("Due")}</label><input name="due" type="date" value="${esc(t.due)}"></div><div class="f"><label>${T("Assigned to")}</label>${personSelect("owner_id", t.owner_id, T("Whoever leads it"))}</div>
    <div class="f wide"><label>${T("Notes")}</label><textarea name="note" maxlength="5000">${esc(t.note)}</textarea><div class="hint">${T("Don't put passwords here. Save them under Passwords.")}</div></div></div>
    ${t.id ? btn(T("Delete task"), "taskDel", `data-id="${t.id}"`, "sm danger", "trash-2") : ""}`, { submit: t.id ? T("Save changes") : T("Add task") });
};
F.saveTask = async (f, d) => {
  const id = d.id; delete d.id; d.due = d.due || null; d.owner_id = +d.owner_id || null;
  id ? await PUT(S.check.taskUrl + id, d) : await POST(S.check.addUrl, d); closeModal(); toast(id ? T("Task saved") : T("Task added")); await stay();
};
A.taskDel = async el => { if (!confirm(T("Delete this task? To keep a record of it, set its status to Not needed instead."))) return; await DEL(S.check.taskUrl + el.dataset.id); closeModal(); toast(T("Task deleted")); await stay(); };
A.checkForm = () => formModal(S.check.kind === "onboarding" ? T("Edit onboarding") : T("Edit offboarding"), "saveCheck", `<div class="formgrid"><div class="f"><label>${CK_DATE[S.check.kind]}</label><input name="target" type="date" required value="${esc(S.check.target)}"><div class="hint">${T("Due dates of open tasks move by the same number of days.")}</div></div>
  <div class="f"><label>${T("Led by")}</label>${personSelect("owner_id", S.check.owner_id, T("Nobody yet"))}</div></div>`, { submit: T("Save changes") });
F.saveCheck = async (f, d) => { await PUT("/api/checklists/" + S.check.id, { target: d.target, owner_id: +d.owner_id || null }); closeModal(); toast(T("Saved")); route(); };
A.checkFinish = async el => {
  const c = S.check, s = c.still_open, left = c.total - c.done;
  if (left) throw new Error(T(left === 1 ? "{0} task left. Finish it, or mark it as not needed." : "{0} tasks left. Finish them, or mark them as not needed.", left));
  const warn = s ? [s.portal_users.length && T("- its portal users can still sign in"), s.integrations.length && T("- its integrations are still syncing")].filter(Boolean) : [];
  if (!confirm(T(s ? "Finish offboarding for {0}? Its status becomes Offboarded." : "Finish onboarding for {0}? Its status becomes Active.", c.org_name) + (warn.length ? "\n\n" + T("Still open:") + "\n" + warn.join("\n") : ""))) return;
  await POST(`/api/checklists/${el.dataset.id}/finish`); await refreshMeta(); toast(c.kind === "onboarding" ? T("Onboarding finished") : T("Offboarding finished")); route();
};
A.checkReopen = async el => { await POST(`/api/checklists/${el.dataset.id}/reopen`); await refreshMeta(); toast(T("Reopened")); route(); };
A.checkDel = async el => { if (!confirm(T("Delete this checklist and its notes? The client and its documents stay."))) return; await DEL("/api/checklists/" + el.dataset.id); await refreshMeta(); toast(T("Checklist deleted")); location.hash = "#/checklists"; };

/* ---------- projects */
const PJ = { planned: T("Planned"), active: T("In progress"), on_hold: T("On hold"), done: T("Completed"), cancelled: T("Cancelled") };
const pjBadge = s => `<span class="badge ${{ on_hold: "warn", done: "ok" }[s] || ""}">${PJ[s]}</span>`;
const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const projectTable = (list, org) => `<table><tr><th>${T("Project")}</th>${org ? "" : `<th>${T("Client")}</th>`}<th>${T("Status")}</th><th style="width:16%">${T("Progress")}</th><th>${T("Due date")}</th><th>${T("Next task")}</th></tr>${list.map(p => `<tr class="click" data-href="#/project/${p.id}"><td class="strong">${esc(p.name)}</td>${org ? "" : `<td>${esc(p.org_name)}</td>`}<td>${pjBadge(p.status)}</td><td>${progress(p)}</td>
  <td class="nowrap">${p.late ? `<span class="badge bad">${plainDate(p.due)}</span>` : plainDate(p.due)}</td><td>${!p.active ? `<span class="small muted">${fmtD(p.closed)}</span>` : p.next ? esc(p.next.title) : p.total ? T("Ready to finish") : T("No tasks yet")}${p.overdue ? ` <span class="badge bad">${p.overdue} ${T("overdue")}</span>` : ""}</td></tr>`).join("")}</table>`;
const newProject = org => canEdit() ? btn(T("New project"), "projectForm", `data-org="${org || ""}"`, "primary", "plus") : "";

async function pageProjects(tab) {
  const tabs = [["open", T("Open projects"), "folder-kanban"], ["mine", T("My tasks"), "user"], ["closed", T("Closed"), "archive"]].concat(isAdmin() ? [["templates", T("Templates"), "scroll-text"]] : []);
  let body;
  if (tab === "templates" && isAdmin()) body = projectTemplates(S.projectTemplates = await GET("/api/project-templates"));
  else if (tab === "mine") body = myTasks(await GET("/api/my-tasks"));
  else {
    const d = await GET("/api/projects"), list = d.items.filter(p => p.active === (tab !== "closed")); S.staff = d.staff;
    if (tab === "closed") list.sort((a, b) => a.closed < b.closed ? 1 : -1);
    body = card("", list.length ? projectTable(list) : empty(tab === "closed" ? T("No closed projects yet.") : T("No open projects. Create one from a template, such as a server replacement, or start with an empty one."), "folder-kanban"), { flush: true });
  }
  return pageHead({ title: T("Projects"), icon: "folder-kanban", sub: T("Jobs for your clients, with tasks, owners and due dates"), actions: newProject() }) +
    `<div class="tabs">${tabs.map(([k, l, i]) => `<a href="#/projects/${k}" class="${tab === k ? "on" : ""}">${ic(i, "sm")}${l}</a>`).join("")}</div>${body}`;
}
async function orgProjects(id) {
  const d = await GET("/api/projects?org_id=" + id); S.staff = d.staff; d.items.sort((a, b) => b.active - a.active);
  return `<div class="toolbar"><span class="muted small">${T("Migrations, replacements and other jobs for this client.")}</span><div class="row">${newProject(id)}</div></div>` +
    card("", d.items.length ? projectTable(d.items, true) : empty(T("No projects for this client yet."), "folder-kanban"), { flush: true });
}
function myTasks(list) {
  return card("", list.length ? `<table><tr><th>${T("Task")}</th><th>${T("Client")}</th><th>${T("Part of")}</th><th>${T("Due date")}</th></tr>${list.map(t => `<tr class="click" data-href="#/${t.parent === "project" ? "project" : "checklist"}/${t.parent_id}"><td class="strong">${esc(t.title)}</td><td>${esc(t.org_name)}</td><td>${esc(t.parent_name || CK[t.parent])}</td>
    <td class="nowrap">${t.overdue ? `<span class="badge bad">${plainDate(t.due)}</span>` : plainDate(t.due)}</td></tr>`).join("")}</table>` : empty(T("Nothing assigned to you. Open tasks from projects, onboarding and offboarding appear here."), "circle-check"), { flush: true });
}
A.projectForm = async el => {
  const p = el.dataset.id ? S.check : { org_id: +el.dataset.org || 0, start: today(), owner_id: S.me.id }, list = p.id ? [] : await GET("/api/project-templates");
  if (!S.staff) S.staff = (await GET("/api/projects")).staff;
  formModal(p.id ? T("Edit project") : T("New project"), "saveProject", `<input type="hidden" name="id" value="${p.id || ""}"><div class="formgrid">
    <div class="f"><label>${T("Project name")}</label><input name="name" required maxlength="200" value="${esc(p.name)}"></div>
    <div class="f"><label>${T("Client")}</label><select name="org_id" required><option value="">${T("Choose a client")}</option>${S.orgs.map(o => `<option value="${o.id}" ${o.id === p.org_id ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></div>
    ${p.id ? "" : `<div class="f"><label>${T("Template")}</label><select name="template" id="pj-template"><option value="">${T("Empty project")}</option>${list.map(t => `<option value="${esc(t.slug)}">${esc(t.name)}</option>`).join("")}</select></div>
    <div class="f"><label>${T("Status")}</label><select name="status">${["active", "planned", "on_hold"].map(k => `<option value="${k}">${PJ[k]}</option>`).join("")}</select></div>`}
    <div class="f"><label>${T("Start date")}</label><input name="start" type="date" required value="${esc(p.start)}"><div class="hint">${p.id ? T("Due dates of open tasks move by the same number of days.") : T("The template's due dates count from this day.")}</div></div>
    <div class="f"><label>${T("Due date")}</label><input name="due" type="date" value="${esc(p.due)}"><div class="hint">${p.id ? T("This doesn't move with the start date.") : T("Leave empty to use the last task's date.")}</div></div>
    <div class="f"><label>${T("Led by")}</label>${personSelect("owner_id", p.owner_id, T("Nobody yet"))}</div>
    <div class="f wide"><label>${T("Description")}</label><textarea name="description" maxlength="5000">${esc(p.description)}</textarea><div class="hint">${T("Don't put passwords here. Save them under Passwords.")}</div></div></div>`, { submit: p.id ? T("Save changes") : T("Create project") });
  const s = $("#pj-template"), n = $("#modal-root [name=name]"); // a template's name is a good start for the project's name
  if (s) { let filled = ""; s.addEventListener("change", () => { if (n.value === filled) n.value = filled = s.value ? s.selectedOptions[0].textContent : ""; }); }
};
F.saveProject = async (f, d) => {
  const id = d.id; delete d.id; d.org_id = +d.org_id; d.owner_id = +d.owner_id || null; d.due = d.due || null;
  const p = id ? await PUT("/api/projects/" + id, d) : await POST("/api/projects", d); closeModal(); toast(id ? T("Saved") : T("Project created"));
  if (id) await stay(); else location.hash = "#/project/" + p.id;
};
async function pageProject(id) {
  const p = S.check = await GET("/api/projects/" + id); S.staff = p.staff; p.taskUrl = "/api/project-tasks/"; p.addUrl = `/api/projects/${id}/tasks`;
  const edit = canEdit() && p.active, left = p.total - p.done, k = `data-id="${id}"`;
  return pageHead({
    trail: [[T("Projects"), "#/projects"], [p.org_name, "#/org/" + p.org_id]], title: esc(p.name), icon: "folder-kanban", extra: " " + pjBadge(p.status),
    sub: p.active ? `${T("Start date")}: <b>${plainDate(p.start)}</b>${p.due ? ` · ${T("Due date")}: <b>${plainDate(p.due)}</b>` : ""}${p.owner_id ? ` · ${T("Led by")} ${esc(personName(p.owner_id))}` : ""}` : `${PJ[p.status]} ${fmtD(p.closed)} ${T("by")} ${esc(p.closed_by)}`,
    actions: (edit ? btn(T("Add task"), "taskForm", "", "", "plus") + btn(T("Edit"), "projectForm", k, "", "pencil") : "") + btn(T("Print"), "print", "", "", "printer") +
      (isAdmin() ? (p.total ? btn(T("Save as template"), "projectTemplate", k, "", "copy") : "") + btn(T("Delete"), "projectDel", k, "danger", "trash-2") : "") +
      (!canEdit() ? "" : p.active ? btn(T("Finish project"), "projectState", `${k} data-to="done"`, p.total && !left ? "primary" : "", "check") : btn(T("Reopen"), "projectState", `${k} data-to="active"`, "", "history"))
  }) + `<div class="grid side-panel"><div>${taskCards(p, edit)}</div>
  <div>${card(T("Progress"), `${progress(p)}${p.late || p.overdue ? `<p style="margin:10px 0 0">${p.late ? `<span class="badge bad">${T("Project overdue")}</span> ` : ""}${p.overdue ? `<span class="badge bad">${p.overdue} ${T("overdue")}</span>` : ""}</p>` : ""}
    ${edit ? `<div class="f" style="margin:14px 0 0"><label>${T("Status")}</label><select data-init="projectStatus" data-id="${id}">${Object.entries(PJ).map(([v, l]) => `<option value="${v}" ${v === p.status ? "selected" : ""}>${l}</option>`).join("")}</select><div class="hint">${T("Projects on hold don't show or send overdue warnings.")}</div></div>` : ""}`)}
    ${p.description ? `<div style="height:16px"></div>${card(T("Description"), `<div class="pre">${esc(p.description)}</div>`)}` : ""}</div></div>`;
}
async function setProject(id, status) {
  const left = S.check.total - S.check.done;
  if (status === "done" && left) throw new Error(T(left === 1 ? "{0} task left. Finish it, or mark it as not needed." : "{0} tasks left. Finish them, or mark them as not needed.", left));
  await PUT(`/api/projects/${id}/status`, { status }); toast(status === "done" ? T("Project finished") : T("Status changed")); await stay();
}
INIT.projectStatus = el => el.addEventListener("change", () => safe(async () => { const was = S.check.status; try { await setProject(el.dataset.id, el.value); } catch (e) { el.value = was; throw e; } }));
A.projectState = el => setProject(el.dataset.id, el.dataset.to);
A.projectDel = async el => { if (!confirm(T("Delete this project with its tasks and notes? This cannot be undone. To keep a record of it, set its status to Cancelled instead."))) return; await DEL("/api/projects/" + el.dataset.id); toast(T("Project deleted")); location.hash = "#/projects"; };
A.projectTemplate = el => formModal(T("Save as template"), "projectTemplate", `<input type="hidden" name="id" value="${el.dataset.id}"><div class="f"><label>${T("Name")}</label><input name="name" required maxlength="150" value="${esc(S.check.name)}"></div>
  <p class="small muted" style="margin-bottom:0">${T("Copies the tasks, sections, details and timing. Notes and owners are left out. Check the tasks for client names before you use it for someone else.")}</p>`, { submit: T("Save template") });
F.projectTemplate = async (f, d) => { await POST(`/api/projects/${d.id}/template`, { name: d.name }); closeModal(); toast(T("Template saved")); location.hash = "#/projects/templates"; };
function projectTemplates(list) {
  return card(T("Project templates"), `<table><tr><th>${T("Name")}</th><th>${T("Source")}</th><th></th></tr>${list.map(t => `<tr><td class="strong">${esc(t.name)}</td><td>${t.builtin ? `<span class="badge ${t.changed ? "ok" : ""}">${t.changed ? T("Customized") : T("Built-in")}</span>` : `<span class="badge ok">${T("Added here")}</span>`}</td>
    <td class="num nowrap">${btn(T("Edit"), "projTplForm", `data-k="${esc(t.slug)}"`, "sm")}${!t.builtin || t.changed ? " " + btn(t.builtin ? T("Restore") : T("Delete"), "projTplDel", `data-k="${esc(t.slug)}" data-b="${t.builtin ? 1 : ""}"`, "sm danger") : ""}</td></tr>`).join("")}</table>`, { flush: true, actions: btn(T("Add template"), "projTplForm", "", "sm primary", "plus") });
}
A.projTplForm = el => {
  const t = S.projectTemplates.find(x => x.slug === el.dataset.k) || { text: T("# Plan\n0 | First task | Details\n7 | A task due a week after the start\n") };
  formModal(t.slug ? T("Edit {0}", esc(t.name)) : T("Add a project template"), "saveProjTpl", `<input type="hidden" name="slug" value="${esc(t.slug)}"><div class="f"><label>${T("Name")}</label><input name="name" required maxlength="150" value="${esc(t.name)}"></div>
    <div class="f"><label>${T("Tasks")}</label><textarea name="text" required style="height:380px;font-family:var(--mono);font-size:12px;white-space:pre;overflow:auto">${esc(t.text)}</textarea>
    <div class="hint">${T("One task per line:")} <code>${T("days | task | details")}</code>. ${T("Days count from the start date, so 7 is a week after it. Leave the days empty for no due date. Lines starting with # are sections. Changes apply to projects you create from now on.")}</div></div>`, { wide: true, submit: T("Save template") });
};
F.saveProjTpl = async (f, d) => { const k = d.slug; delete d.slug; k ? await PUT("/api/project-templates/" + k, d) : await POST("/api/project-templates", d); closeModal(); toast(T("Template saved")); await stay(); };
A.projTplDel = async el => { if (!confirm(el.dataset.b ? T("Replace your version with the built-in one?") : T("Delete this template? Projects already created from it stay."))) return; await DEL("/api/project-templates/" + el.dataset.k); toast(el.dataset.b ? T("Built-in template restored") : T("Template deleted")); await stay(); };

/* ---------- onboarding and offboarding documents */
A.genDoc = async el => {
  const list = (await GET("/api/paperwork")).templates.filter(t => t.kind === S.check.kind);
  formModal(T("Generate a document"), "genDoc", `<input type="hidden" name="cid" value="${el.dataset.id}"><div class="f"><label>${T("Document")}</label><select name="template">${list.map(t => `<option value="${esc(t.slug)}">${esc(t.name)}</option>`).join("")}</select></div>
    <p class="small muted" style="margin-bottom:0">${T("It's filled in with this client's details and saved under Documents, where you can edit it, print it or save it as PDF. Passwords are never included. Read it before you send it.")}</p>`, { submit: T("Generate") });
};
F.genDoc = async (f, d) => {
  const r = await POST(`/api/checklists/${d.cid}/documents`, { template: d.template }); closeModal(); location.hash = "#/doc/" + r.id;
  toast(r.missing.length ? T("Fill in the parts in [brackets]: {0}", r.missing.join(", ")) : T("Document created"));
};
const accent = b => b ? ";--accent:" + b.color : "";
function letterhead(b) {
  if (!b) return "";
  const lines = [b.address, [b.phone, b.email].filter(Boolean).join(" · "), b.website].filter(Boolean);
  return `<header class="letterhead"><img src="${esc(b.logo)}" alt="${esc(b.name || T("Company logo"))}">${b.name || lines.length ? `<div>${b.name ? `<b>${esc(b.name)}</b>` : ""}${lines.map(x => `<span>${esc(x)}</span>`).join("")}</div>` : ""}</header>`;
}
A.brandDoc = async el => { await PUT(`/api/documents/${el.dataset.id}/branded`, { branded: !!el.dataset.on }); toast(el.dataset.on ? T("Letterhead added") : T("Letterhead removed")); route(); };
A.printDoc = () => {
  const root = document.documentElement, theme = root.dataset.theme; root.dataset.theme = "light"; // dark mode would print pale text
  document.body.classList.add("doc-print"); document.body.classList.toggle("titled", !!$(".md-body h1"));
  window.print(); document.body.classList.remove("doc-print", "titled"); if (theme) root.dataset.theme = theme; else delete root.dataset.theme;
};
function taskListsPage(t) {
  return `<p class="muted small">${T("One task per line:")} <code>${T("days | task | details")}</code>. ${T("Days count from the go-live date or last day, so -7 is a week before. Leave the days empty for no due date. Lines starting with # are sections. Changes apply to checklists you start from now on.")}</p>
  <div class="grid g2">${Object.keys(CK).map(k => card(CK[k], `<form data-form="saveTaskList"><input type="hidden" name="kind" value="${k}"><textarea name="text" spellcheck="true" style="height:520px;font-family:var(--mono);font-size:12px;white-space:pre;overflow:auto" aria-label="${CK[k]}">${esc(t[k].text)}</textarea>
    <div class="row" style="margin-top:12px"><button class="btn primary">${T("Save tasks")}</button>${t[k].custom ? btn(T("Restore the built-in list"), "resetTaskList", `data-kind="${k}"`) : ""}</div></form>`, { actions: t[k].custom ? `<span class="badge ok">${T("Customized")}</span>` : `<span class="badge">${T("Built-in")}</span>` })).join("")}</div>`;
}
F.saveTaskList = async (f, d) => { if (!d.text.trim()) throw new Error(T("Add at least one task")); await PUT("/api/checklist-templates/" + d.kind, { text: d.text }); toast(T("Task list saved")); await stay(); };
A.resetTaskList = async el => { if (!confirm(T("Replace your list with the built-in one?"))) return; await PUT("/api/checklist-templates/" + el.dataset.kind, { text: "" }); toast(T("Built-in list restored")); route(); };
function paperworkPage(p) {
  const co = p.company, f = (k, l, ph) => `<div class="f"><label>${l}</label><input name="${k}" value="${esc(co[k])}" placeholder="${ph}"></div>`;
  return card(T("Your company details"), `<form data-form="saveCompany"><p class="muted" style="margin-top:0">${T("Used in letters and forms.")}</p><div class="formgrid">${f("name", T("Company name"), T("Example IT"))}${f("address", T("Address"), T("1 Main St, Springfield, IL 62701"))}${f("phone", T("Support phone"), "555-0100")}${f("email", T("Support email"), "support@example.com")}${f("website", T("Website"), "example.com")}</div><button class="btn primary">${T("Save details")}</button></form>`) + `<div style="height:16px"></div>` + brandingCard(p.letterhead) + `<div style="height:16px"></div>` +
    card(T("Document templates"), `<table><tr><th>${T("Document")}</th><th>${T("Used for")}</th><th>${T("Source")}</th><th></th></tr>${p.templates.map(t => `<tr><td class="strong">${esc(t.name)}</td><td>${kindBadge(t.kind)}</td><td>${t.builtin ? `<span class="badge ${t.changed ? "ok" : ""}">${t.changed ? T("Customized") : T("Built-in")}</span>` : `<span class="badge ok">${T("Added here")}</span>`}</td>
      <td class="num nowrap">${btn(T("Edit"), "paperForm", `data-k="${esc(t.slug)}"`, "sm")}${!t.builtin || t.changed ? " " + btn(t.builtin ? T("Restore") : T("Delete"), "paperDel", `data-k="${esc(t.slug)}" data-b="${t.builtin ? 1 : ""}"`, "sm danger") : ""}</td></tr>`).join("")}</table>`, { flush: true, actions: btn(T("Add template"), "paperForm", "", "sm primary", "plus") });
}
function brandingCard(b) {
  return card(T("Branding"), `<form data-form="saveBranding"><p class="muted" style="margin-top:0">${T("Shown at the top of generated documents, on screen, in the client portal and in PDFs.")}</p>
    <div class="md-body letterhead-preview" style="--accent:${b.color}">${letterhead(b)}</div>
    <div class="formgrid"><div class="f"><label>${T("Logo")}</label><input type="file" name="logo" accept="image/png,image/jpeg,image/gif,image/webp"><div class="hint">${T("Up to 1 MB. A wide logo on a white or transparent background looks best.")}</div></div>
    <div class="f"><label>${T("Accent color")}</label><input type="color" name="color" value="${b.color}" style="width:72px;height:36px;padding:3px"></div></div>
    <div class="row"><button class="btn primary">${T("Save branding")}</button>${b.own_logo ? btn(T("Use the built-in logo"), "resetLogo") : ""}</div></form>`);
}
F.saveBranding = async f => {
  const file = f.elements.logo.files[0]; let logo = null;
  if (file) {
    if (file.size > 1024 * 1024) throw new Error(T("The logo can be up to 1 MB"));
    logo = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(new Error(T("The file couldn't be read"))); r.readAsDataURL(file); });
  }
  await PUT("/api/branding", { color: f.elements.color.value, logo }); toast(T("Branding saved")); await stay();
};
A.resetLogo = async () => { await PUT("/api/branding", { color: S.paper.letterhead.color, logo: "" }); toast(T("Built-in logo restored")); await stay(); };
F.saveCompany = async (f, d) => { await PUT("/api/company", d); toast(T("Company details saved")); await stay(); };

A.paperForm = el => {
  const t = S.paper.templates.find(x => x.slug === el.dataset.k) || { kind: "onboarding", body: T("# Title\n\nDear {{contact}},\n") };
  formModal(t.slug ? T("Edit {0}", esc(t.name)) : T("Add a document template"), "savePaper", `<input type="hidden" name="slug" value="${esc(t.slug)}"><div class="formgrid"><div class="f"><label>${T("Name")}</label><input name="name" required maxlength="150" value="${esc(t.name)}"></div>
    <div class="f"><label>${T("Used for")}</label><select name="kind">${Object.entries(CK).map(([k, l]) => `<option value="${k}" ${k === t.kind ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="f wide"><label>${T("Text (Markdown)")}</label><textarea name="body" required style="height:380px;font-family:var(--mono);font-size:12px">${esc(t.body)}</textarea></div></div>
    <details><summary class="small">${T("Placeholders you can use")}</summary><table>${Object.entries(S.paper.placeholders).map(([k, l]) => `<tr><td class="mono small nowrap">{{${k}}}</td><td class="small">${esc(TS(l))}</td></tr>`).join("")}</table></details>`, { wide: true, submit: T("Save template") });
};
F.savePaper = async (f, d) => { const k = d.slug; delete d.slug; k ? await PUT("/api/paperwork/" + k, d) : await POST("/api/paperwork", d); closeModal(); toast(T("Template saved")); await stay(); };
A.paperDel = async el => { if (!confirm(el.dataset.b ? T("Replace your version with the built-in one?") : T("Delete this template? Documents already created from it stay."))) return; await DEL("/api/paperwork/" + el.dataset.k); toast(el.dataset.b ? T("Built-in template restored") : T("Template deleted")); await stay(); };

/* ---------- network diagram */
const RANK = { Firewall: 2, Router: 2, Switch: 3, "Access Point": 4, Server: 5, Hypervisor: 5, "NAS / SAN": 5, "Virtual Machine": 6, UPS: 8, Workstation: 8, Laptop: 8, Printer: 8, Phone: 8, Other: 8 };
const rankOf = n => n.type === "internet" ? 1 : n.type === "network" ? 4 : n.type === "configuration" ? RANK[n.kind] || 8 : n.type === "application" ? 7 : 9;
function diagramSvg(g, link) {
  const W = 176, H = 50, GX = 22, GY = 62, STEP = H + 12, TALL = 8, near = new Map(g.nodes.map(n => [n.id, []]));
  g.edges.forEach(e => { near.get(e.a).push([e.b, e.note]); near.get(e.b).push([e.a, e.note]); });
  const linked = g.nodes.filter(n => near.get(n.id).length).sort((a, b) => rankOf(a) - rankOf(b)), loose = g.nodes.filter(n => !near.get(n.id).length);
  if (!linked.length) return { svg: "", loose };
  // Build a tree from the internet down, so lines only run between neighbouring levels
  const by = new Map(linked.map(n => [n.id, { ...n, kids: [], note: "" }])), seen = new Set(), roots = [], key = (a, b) => a < b ? a + "-" + b : b + "-" + a, tree = new Set();
  const grow = start => { const todo = [...start]; while (todo.length) { const n = todo.shift(); near.get(n.id).map(([i, note]) => [by.get(i), note]).sort((a, b) => rankOf(a[0]) - rankOf(b[0])).forEach(([k, note]) => { if (seen.has(k.id)) return; seen.add(k.id); Object.assign(k, { depth: n.depth + 1, note }); n.kids.push(k); tree.add(key(n.id, k.id)); todo.push(k); }); } };
  const root = n => { n.depth = 0; seen.add(n.id); roots.push(n); return n; };
  grow(linked.filter(n => n.type === "internet").map(n => root(by.get(n.id))));
  linked.forEach(n => { if (!seen.has(n.id)) grow([root(by.get(n.id))]); });
  const extra = g.edges.filter(e => !tree.has(key(e.a, e.b))), busy = new Set(extra.flatMap(e => [e.a, e.b]));
  // Place each item above its children. Long lists of single devices are stacked in columns.
  const top = d => 20 + d * (H + GY), lines = []; let bottom = 0;
  const place = (n, x) => {
    const single = n.kids.filter(k => !k.kids.length && !busy.has(k.id)), stack = single.length > 4 ? single : [], rest = n.kids.filter(k => !stack.includes(k)), y = top(n.depth), kidY = top(n.depth + 1); let w = 0;
    rest.forEach(k => { w += place(k, x + w) + GX; });
    const cols = Math.ceil(stack.length / TALL), from = x + w;
    stack.forEach((k, i) => { const c = Math.floor(i / TALL); k.x = from + c * (W + 16 + GX) + 16; k.y = kidY + (i % TALL) * STEP; k.stacked = true; bottom = Math.max(bottom, k.y + H); });
    w += cols * (W + 16 + GX);
    const total = Math.max(W, w - GX), mids = [...rest.map(k => k.x + W / 2), ...Array.from({ length: cols }, (_, c) => from + c * (W + 16 + GX) + 6)];
    n.x = mids.length ? Math.max(x, Math.min(x + total - W, (Math.min(...mids) + Math.max(...mids)) / 2 - W / 2)) : x; n.y = y; bottom = Math.max(bottom, y + H);
    const px = n.x + W / 2, bar = y + H + 26;
    rest.forEach(k => lines.push(`<path d="M${px} ${y + H}V${bar}H${k.x + W / 2}V${kidY}"/>`));
    stack.forEach(k => lines.push(`<path d="M${px} ${y + H}V${bar}H${k.x - 10}V${k.y + H / 2}H${k.x}"/>`));
    return total;
  };
  let width = 20; roots.forEach(r => { width += place(r, width) + GX * 2; }); width += 20 - GX * 2;
  const cut = (s, n) => s.length > n ? s.slice(0, n - 1) + "…" : s;
  extra.forEach((e, i) => { let [a, b] = [by.get(e.a), by.get(e.b)]; if (a.y > b.y) [a, b] = [b, a]; const off = 10 + i % 3 * 5, ax = a.x + W / 2 + 12 + i % 3 * 8, bx = b.x + W / 2 - 12 - i % 3 * 8; lines.push(`<path class="extra" d="M${ax} ${a.y + H}v${off}H${bx}V${a.y === b.y ? b.y + H : b.y}"><title>${esc(e.note)}</title></path>`); });
  const KIND = { Firewall: "shield", Router: "router", Switch: "router", "Access Point": "wifi", "NAS / SAN": "hard-drive", Workstation: "monitor", Laptop: "laptop", Printer: "printer", Phone: "phone" };
  const boxes = [...by.values()].map(n => {
    const sub = [n.sub || label(n.kind), n.stacked && n.note].filter(Boolean).join(" · ");
    return (n.note && !n.stacked ? `<text class="note" x="${n.x + W / 2}" y="${n.y - 14}">${esc(cut(n.note, 26))}</text>` : "") +
      `<a href="${link(n)}"><g class="node ${n.state}" transform="translate(${n.x} ${n.y})"><title>${esc([n.name, label(n.kind), n.sub, n.note].filter(Boolean).join(" · "))}</title><rect width="${W}" height="${H}" rx="8"/><svg class="ic" x="12" y="17" width="16" height="16"><use href="/static/icons.svg#i-${KIND[n.kind] || (ICONS.has(n.icon) ? n.icon : "box")}"/></svg><text x="38" y="21" class="nm">${esc(cut(n.name, 18))}</text><text x="38" y="37" class="sb">${esc(cut(sub, 22))}</text>${["ok", "warn", "bad"].includes(n.state) ? `<circle cx="${W - 12}" cy="12" r="4"/>` : ""}</g></a>`; }).join("");
  return { svg: `<div class="diagram"><svg viewBox="0 0 ${width} ${bottom + 20}" width="${width}" height="${bottom + 20}" role="img" aria-label="${T("Network diagram")}"><g class="edges">${lines.join("")}</g>${boxes}</svg></div>`, loose };
}
function diagramView(g, link, head = "") {
  const { svg, loose } = diagramSvg(g, link);
  return head + card("", svg || empty(T("Nothing is connected yet. Link items to draw the diagram."), "network"), { flush: true }) +
    (loose.length ? `<div style="height:16px"></div>${card(T("Not connected"), `<div class="chips">${loose.map(n => `<a class="badge" href="${link(n)}">${esc(n.name)}</a>`).join("")}</div>`, { meta: `${loose.length}` })}` : "");
}
async function orgDiagram(id) {
  const g = await GET(`/api/orgs/${id}/diagram`); S.diagram = g;
  return diagramView(g, n => "#/record/" + n.id, `<div class="toolbar"><span class="muted small">${T("Drawn from the links between items. Dashed lines are extra links, and the dot shows monitoring status.")}</span><span class="row">${btn(T("Print"), "print", "", "", "printer")}${canEdit() && g.nodes.length > 1 ? btn(T("Connect items"), "connectItems", "", "primary", "plus") : ""}</span></div>`);
}
A.connectItems = () => {
  const opts = `<option value="">${T("Select…")}</option>${S.diagram.nodes.map(n => `<option value="${n.id}">${esc(n.name)} (${esc(label(n.kind))})</option>`).join("")}`;
  formModal(T("Connect items"), "connectItems", `<div class="formgrid"><div class="f"><label>${T("Item")}</label><select name="a" required>${opts}</select></div><div class="f"><label>${T("Connects to")}</label><select name="b" required>${opts}</select></div></div>
  <div class="f"><label>${T("Label")} <span class="faint">${T("(optional)")}</span></label><input name="note" maxlength="300" placeholder="${T("e.g. port 24, uplink, runs on")}"></div>`, { submit: T("Connect") });
};
F.connectItems = async (f, d) => {
  if (d.a === d.b) return toast(T("Choose two different items."), true);
  if (S.diagram.edges.some(e => (e.a === +d.a && e.b === +d.b) || (e.a === +d.b && e.b === +d.a))) return toast(T("These items are already connected."), true);
  await POST("/api/relations", { a_kind: "record", a_id: +d.a, b_kind: "record", b_id: +d.b, note: d.note }); closeModal(); toast(T("Items connected")); route();
};

/* ---------- client portal */
async function pagePortal(oid, tab = "overview", item) {
  if (!oid) return pageHead({ title: T("Client portal") }) + card("", empty(T("Your account isn't linked to an organization yet. Ask your IT provider."), "building-2"));
  const q = isClient() ? "" : "?org_id=" + oid, d = await GET("/api/portal" + q), base = `#/portal/${oid}/`;
  const href = f => `/api/portal/files/${f.id}${q}`, recHref = r => base + "item/" + r.id;
  d.types = d.types.map(localType);
  const types = d.types.map(t => ({ ...t, rows: d.records.filter(r => r.type === t.slug) })).filter(t => t.rows.length);
  const rec = tab === "item" && d.records.find(r => r.id === +item), on = rec ? rec.type : tab === "doc" ? "documents" : tab;
  const tabs = [["overview", T("Overview"), "", "layout-dashboard"], ...types.map(t => [t.slug, t.name, t.rows.length, t.icon]), ["documents", T("Documents"), d.documents.length, "file-text"], ["files", T("Files"), d.files.length, "folder"], ["diagram", T("Network diagram"), "", "router"]];
  const head = (isClient() ? "" : `<div class="callout">${ic("eye")}<div>${T("This is what")} ${esc(d.org.name)} ${T("sees in the client portal.")} <a href="#/org/${oid}">${T("Back to the organization")}</a></div></div>`) +
    pageHead({ title: esc(d.org.name), icon: "building-2", sub: T("IT documentation") }) + `<div class="tabs">${tabs.map(([k, l, n, i]) => `<a href="${base}${k}" class="${on === k ? "on" : ""}">${ic(i, "sm")}${esc(l)}${n !== "" ? `<span class="n">${n}</span>` : ""}</a>`).join("")}</div>`;
  const files = list => list.length ? thumbs(list, href) + `<table>${list.map(f => `<tr><td><a href="${href(f)}" target="_blank" rel="noopener"><b>${esc(f.name)}</b></a></td><td class="num muted small nowrap">${fileSize(f.size)} · ${fmtD(f.created)}</td></tr>`).join("")}</table>` : "";
  const its = (kind, id) => { const l = d.files.filter(f => f.kind === kind && f.obj_id === id); return l.length ? '<div style="height:16px"></div>' + card(T("Files"), files(l), { flush: true }) : ""; };
  const docs = d.documents.length ? `<table>${d.documents.map(x => `<tr class="click" data-href="${base}doc/${x.id}"><td><span class="cell-ic">${ic("file-text")}<b>${esc(x.title)}</b></span></td><td class="num muted small">${T("Updated")} ${fmtD(x.updated)}</td></tr>`).join("")}</table>` : empty(T("No documents have been shared with you yet."), "file-text");
  if (rec) {
    const t = d.types.find(x => x.slug === rec.type), shown = t.fields.filter(f => rec.data[f.key] !== undefined);
    return head + card(esc(rec.name), shown.length ? `<div class="fields">${shown.map(f => `<div class="k">${esc(f.label)}</div><div>${cell(f, rec.data[f.key], {})}</div>`).join("")}</div>` : empty(T("No details recorded.")), { flush: true, actions: btn(T("Print"), "print", "", "sm", "printer") }) + its("record", rec.id);
  }
  if (tab === "doc") {
    const x = await GET(`/api/portal/documents/${+item}${q}`);
    return head + card(esc(x.title), `<div class="md-body" style="padding:8px 12px${accent(x.letterhead)}">${letterhead(x.letterhead)}${md(x.body)}</div>`, { meta: `${T("Updated")} ${fmtD(x.updated)}`, actions: btn(T("Print or save as PDF"), "printDoc", "", "sm", "printer") }) + its("document", x.id);
  }
  if (tab === "documents") return head + card("", docs, { flush: true });
  if (tab === "files") return head + card("", files(d.files) || empty(T("No files have been shared with you yet."), "folder"), { flush: true });
  if (tab === "diagram") return head + diagramView(await GET("/api/portal/diagram" + q), recHref);
  const t = types.find(x => x.slug === tab);
  if (t) {
    const cols = t.fields.filter(f => f.list).slice(0, 6);
    return head + `<div class="toolbar"><input placeholder="${T("Filter {0}", esc(t.name.toLowerCase()))}" data-init="filter"></div>` + card("", `<table class="filterable"><tr><th>${T("Name")}</th>${cols.map(f => `<th>${esc(f.label)}</th>`).join("")}</tr>${t.rows.map(r => `<tr class="click" data-href="${recHref(r)}"><td><b>${esc(r.name)}</b></td>${cols.map(f => `<td>${cell(f, r.data[f.key], {})}</td>`).join("")}</tr>`).join("")}</table>`, { flush: true });
  }
  return head + (types.length ? `<div class="stats">${types.map(x => `<a class="stat" href="${base}${x.slug}"><div class="l">${ic(x.icon, "sm")}${esc(x.name)}</div><div class="n">${x.rows.length}</div></a>`).join("")}</div>` : "") +
    `<div class="grid g2">${card(T("Documents"), docs, { flush: true })}${card(T("Files"), files(d.files) || empty(T("No files have been shared with you yet."), "folder"), { flush: true })}</div>`;
}

/* ---------- sign-in and portal settings */
async function accessPage() {
  const [s, types, lang] = await Promise.all([GET("/api/sso"), GET("/api/portal-settings"), GET("/api/language")]), url = s.app_url || location.origin;
  return `<div class="grid g2">${card(T("Single sign-on"), `<form data-form="sso"><p class="muted" style="margin-top:0">${T("Sign in with Microsoft Entra ID, Keycloak or another OpenID Connect provider. Passwords keep working too.")}</p>
    <label class="check" style="margin-bottom:14px"><input type="checkbox" name="enabled" ${s.enabled ? "checked" : ""}> <b>${T("Allow single sign-on")}</b></label>
    <div class="formgrid"><div class="f wide"><label>${T("Issuer address")}</label><input name="issuer" value="${esc(s.issuer)}" spellcheck="false" placeholder="https://login.microsoftonline.com/<tenant-id>/v2.0"><div class="hint">${T("For Keycloak: https://keycloak.example.com/realms/your-realm")}</div></div>
    <div class="f"><label>${T("Client ID")}</label><input name="client_id" value="${esc(s.client_id)}" autocomplete="off" spellcheck="false"></div>
    <div class="f"><label>${T("Client secret")}</label><input name="client_secret" type="password" autocomplete="new-password" placeholder="${s.saved ? T("Saved. Leave blank to keep it") : ""}"></div>
    <div class="f"><label>${T("Address of RhinoDocs")}</label><input name="app_url" data-init="ssoUrl" value="${esc(url)}" spellcheck="false"></div>
    <div class="f"><label>${T("Button text")}</label><input name="label" maxlength="40" value="${esc(s.label)}" placeholder="${T("e.g. Microsoft")}"></div>
    <div class="f wide"><label>${T("Redirect address to enter at the provider")}</label><div class="secret" style="display:block;word-break:break-all;padding:8px 12px" id="sso-cb"></div></div></div>
    <label class="check"><input type="checkbox" name="create_users" ${s.create_users ? "checked" : ""}> ${T("Create an account for anyone the provider lets in")}</label>
    <p class="small muted">${T("New accounts can see every organization, so limit who can use the app at the provider first. When this is off, people need an account here with the same email.")}</p>
    <div class="f" style="max-width:240px"><label>${T("Role for new accounts")}</label><select name="role">${[["viewer", T("Viewer")], ["editor", T("Editor")]].map(([v, l]) => `<option value="${v}" ${v === s.role ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <p class="small muted">${T("Single sign-on doesn't ask for a RhinoDocs authenticator code. Require multi-factor sign-in at the provider.")}</p>
    <button class="btn primary">${T("Save single sign-on")}</button></form>`, { actions: s.enabled ? `<span class="badge ok">${T("On")}</span>` : `<span class="badge">${T("Off")}</span>` })}
  ${card(T("Client portal"), `<form data-form="portalTypes"><p class="muted" style="margin-top:0">${T("Add a user with the")} <b>${T("Client")}</b> ${T("role to give a customer read-only access to their own organization. Choose what clients can see:")}</p>
    ${types.map(t => `<label class="check" style="align-items:flex-start;margin-bottom:9px"><input type="checkbox" value="${esc(t.slug)}" ${t.shown ? "checked" : ""}><span><b>${esc(label(t.name))}</b><br><span class="small muted">${esc(t.fields.map(label).join(", ") || T("Name only"))}</span></span></label>`).join("")}
    <p class="small muted">${T("Documents and files appear only when marked as shared. Passwords, notes, tags, tickets and the knowledge base never appear.")}</p><button class="btn primary">${T("Save portal")}</button></form>`)}
  ${card(T("Default language"), `<form data-form="appLang"><p class="muted" style="margin-top:0">${T("Used for the sign-in page, letters, checklists, the handbook and alerts. Each person can choose another language for their screens under Account. Documents and checklists that already exist don't change.")}</p><div class="f" style="max-width:240px"><label>${T("Language")}</label>${langSelect(lang.language)}</div><button class="btn primary">${T("Save language")}</button></form>`)}</div>`;
}
F.appLang = async (f, d) => { await PUT("/api/language", { language: d.language }); toast(T("Language saved")); if (d.language !== document.documentElement.lang) setLang(d.language); };
INIT.ssoUrl = el => { const upd = () => $("#sso-cb").textContent = el.value.trim().replace(/\/+$/, "") + "/api/auth/sso/callback"; el.addEventListener("input", upd); upd(); };
F.sso = async (f, d) => { await PUT("/api/sso", d); toast(T("Single sign-on saved")); route(); };
F.portalTypes = async f => { await PUT("/api/portal-settings", { types: [...f.querySelectorAll("input:checked")].map(x => x.value) }); toast(T("Portal saved")); };
A.ssoUnlink = async el => { if (!confirm(T("Unlink {0} from single sign-on? The next person who signs in at the provider with this email address gets this account.", el.dataset.email))) return; await DEL(`/api/users/${el.dataset.id}/sso`); toast(T("Unlinked")); route(); };
INIT.userRole = el => { const upd = () => { const c = el.value === "client", o = $("#user-org"); o.hidden = !c; o.querySelector("select").required = c; }; el.addEventListener("change", upd); upd(); };

boot();
