/* AI Integration Builder - single-page UI (no build step) */
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const main = $("#main");
const I = (n) => (window.ICONS || {})[n] || "";
const ICON = I;
function ringSVG(v) {
  const r = 52, len = 2 * Math.PI * r, off = v == null ? len : len * (1 - Math.min(100, v) / 100);
  return `<div style="position:relative;width:132px;height:132px"><svg class="gauge-ring" viewBox="0 0 132 132" width="132" height="132"><circle class="track" cx="66" cy="66" r="${r}"/>
    <circle class="val" cx="66" cy="66" r="${r}" stroke-dasharray="${len.toFixed(2)}" stroke-dashoffset="${off.toFixed(2)}" data-len="${len.toFixed(2)}"/></svg>
    <b class="display" style="position:absolute;inset:0;display:grid;place-items:center;font-size:26px" data-count>${v == null ? "—" : v + "%"}</b></div>`;
}
let CONFIG = {};
let ACTOR = localStorage.getItem("ib_actor") || "you";

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "content-type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.detail) || data || r.statusText);
  return data;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3800); }
async function pollJob(jid, onEvent) {
  let since = 0;
  for (;;) {
    const j = await api(`/api/jobs/${jid}?since=${since}`);
    j.events.forEach(onEvent); since = j.next;
    if (j.status === "done") return j.result;
    if (j.status === "error") throw new Error(j.error);
    await new Promise((r) => setTimeout(r, 600));
  }
}
const fmtTime = (ts) => ts ? new Date(ts * 1000).toLocaleString() : "—";
const pct = (x) => (x == null ? "—" : Math.round(x * 100) + "%");
function confBar(c) {
  const v = Math.round((c ?? 0) * 100); const col = v >= 80 ? "var(--ok)" : v >= 55 ? "#f59e0b" : "var(--bad)";
  return `<div class="conf"><i style="width:${v}%;background:${col}"></i></div><div class="hint">AI confidence ${v}%</div>`;
}
function groundBadge(g) {
  const s = (g || {}).status;
  return { verified: `<span class="badge b-ok">✓ Verified in docs</span>`, partial: `<span class="badge b-warn">≈ Close match: please check</span>`,
    unverified: `<span class="badge b-bad">⚠ Not found in docs</span>`, missing: `<span class="badge b-bad">⚠ No evidence given</span>`,
    human_confirmed: `<span class="badge b-acc">✓ Confirmed by you</span>` }[s] || `<span class="badge b-mute">unchecked</span>`;
}
const STATUS = { draft: ["Draft", "b-mute"], profiled: ["Needs review", "b-warn"], confirmed: ["Profile confirmed", "b-info"],
  tests_failed: ["Tests failed", "b-bad"], tests_passed: ["Tests passed", "b-ok"], approved: ["Approved", "b-acc"], live: ["Live", "b-ok"] };
const statusBadge = (s) => { const [t, c] = STATUS[s] || [s, "b-mute"]; return `<span class="badge ${c}">${esc(t)}</span>`; };

/* ---------- tiny python highlighter ---------- */
function highlight(code) {
  const re = /(#[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?'''|[fr]?"(?:\\.|[^"\\\n])*"|[fr]?'(?:\\.|[^'\\\n])*')|\b(def|class|return|if|elif|else|for|while|in|not|and|or|is|None|True|False|import|from|as|try|except|finally|raise|with|yield|break|continue|pass|lambda|self)\b|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_]\w*)(?=\()/g;
  const toks = []; let last = 0, m;
  while ((m = re.exec(code))) {
    if (m.index > last) toks.push(["", code.slice(last, m.index)]);
    toks.push([m[1] ? "c" : m[2] ? "s" : m[3] ? "k" : m[4] ? "nb" : "f", m[0]]); last = re.lastIndex;
  }
  toks.push(["", code.slice(last)]);
  const lines = [[]];
  for (const [cls, text] of toks) text.split("\n").forEach((part, i) => {
    if (i > 0) lines.push([]); if (part) lines[lines.length - 1].push(cls ? `<span class="${cls}">${esc(part)}</span>` : esc(part));
  });
  if (lines.length && lines[lines.length - 1].length === 0) lines.pop();
  return `<div class="code">${lines.map((l, i) => `<div class="ln"><span class="no">${i + 1}</span><code>${l.join("") || " "}</code></div>`).join("")}</div>`;
}
function diffView(d) {
  if (!d) return "";
  return `<div class="code diff">${d.split("\n").map((l) => `<div class="ln ${l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : l.startsWith("@@") ? "hunk" : ""}"><code>${esc(l) || " "}</code></div>`).join("")}</div>`;
}
function logsView(logs) {
  return `<div class="logs">${(logs || []).map((l) => `<div class="${l.level}">[${String(l.t).padStart(6)}s] ${esc(l.msg)}</div>`).join("") || "No logs"}</div>`;
}
function checksView(checks) {
  return (checks || []).map((c) => {
    const ic = c.status === "pass" ? "✓" : c.status === "fail" ? "✕" : c.status === "warn" ? "!" : "–";
    const long = c.detail && (c.detail.length > 90 || c.detail.includes("\n"));
    return `<div class="check"><span class="ic ${c.status}">${ic}</span><div style="flex:1"><b>${esc(c.name)}</b>${c.required ? "" : ' <span class="badge b-mute">advisory</span>'}
      ${c.detail ? long ? `<details ${c.status === "fail" ? "open" : ""}><summary>details</summary><pre>${esc(c.detail)}</pre></details>` : `<div class="hint">${esc(c.detail)}</div>` : ""}</div></div>`;
  }).join("");
}
function mdLite(s) {
  return esc(s || "").replace(/`([^`]+)`/g, "<code class='mono'>$1</code>").replace(/^## (.*)$/gm, "<h3>$1</h3>")
    .replace(/^- (.*)$/gm, "<li>$1</li>").replace(/(<li>.*<\/li>\n?)+/g, (m) => `<ul>${m}</ul>`).replace(/\n/g, " ");
}

/* ---------- router ---------- */
let firstRoute = true;
async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  if (window.FX) {
    if (!firstRoute) await FX.leave(main);
    firstRoute = false;
    if (["build", "connectors", "insights", "audit", "ai"].includes(parts[0])) main.innerHTML = FX.skeleton(parts[0]);
    FX.enter(main);
  }
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === (parts[0] === "build" || parts[0] === "insights" ? "connectors" : parts[0] || "new")));
  try {
    if (!parts[0] || parts[0] === "new") return renderNew();
    if (parts[0] === "connectors") return renderConnectors();
    if (parts[0] === "audit") return renderAudit();
    if (parts[0] === "ai") return renderAISetup();
    if (parts[0] === "build") return renderBuild(parts[1], parts[2], parts[3]);
    if (parts[0] === "insights") return renderInsights(parts[1]);
  } catch (e) { main.innerHTML = `<div class="alert bad">${esc(e.message)}</div>`; }
}
window.addEventListener("hashchange", route);

/* ---------- step 1: docs ---------- */
function renderNew() {
  const demoUrl = "http://localhost:8801/api-docs";
  const tile = (icon, title, text, extra = "", span = "span-3") => `<div class="card ${span}" data-tilt><div class="tile-ico">${I(icon)}</div>
    <h3 style="margin-top:14px">${title}</h3><p class="muted" style="margin:0;font-size:13px">${text}</p>${extra}</div>`;
  const HOW = [
    ["file-search", "Read the docs", "Paste a docs URL or OpenAPI spec. The AI extracts auth, pagination, rate limits and endpoints, and quotes the docs for every claim."],
    ["user-check", "You confirm the facts", "Claims that can't be found in the docs are flagged. You confirm plain-language facts, not code."],
    ["key-round", "Sandbox access", "Add a read-only token. It's encrypted, never written into code, and never sent to the AI."],
    ["flask-conical", "Generate &amp; test", "The AI writes the connector; 11 sandbox checks run against the real API; failures are repaired automatically."],
    ["shield-check", "Approve", "A named person approves the exact code (SHA-256). Any change needs a new approval."],
    ["chart-no-axes-combined", "Go live &amp; save", "Production syncs with drift alerts, then insights show which seats to reclaim."],
  ];
  main.innerHTML = `
  <section class="hero">
    <div>
      <span class="eyebrow"><span class="pulse"></span>AI connector studio · sandbox-tested · read-only</span>
      <h1>Turn any API doc into a <span class="grad-anim">tested, read-only connector</span></h1>
      <p class="sub" style="margin-bottom:8px">Point to any app's API documentation. AI reads it with evidence, writes the integration, tests it in a sandbox, fixes its own bugs, and waits for your approval.</p>
      <p class="mono muted" style="min-height:22px;margin:0 0 18px"><span style="color:var(--accent-2)">❯</span> connect <span data-typewriter='["Calendly → users &amp; meeting activity","Slack → members &amp; last active","Zoom → licensed users &amp; usage","GitHub → org members &amp; seats"]'></span></p>
      ${stepper(null, "docs")}
      <div class="card">
        <h2>Where are the API docs?</h2>
        <label>Documentation URL or OpenAPI/Swagger spec URL</label>
        <input type="url" id="srcUrl" placeholder="https://developer.example.com/api-docs" value="${CONFIG.demo ? demoUrl : ""}">
        <div class="hint">Docs sites rendered with JavaScript may not be readable; if so, paste the text or the OpenAPI spec below.</div>
        <details style="margin-top:12px"><summary>…or paste the documentation text / OpenAPI spec</summary><textarea id="srcText" placeholder="Paste docs here"></textarea></details>
        <label>App name (optional)</label><input type="text" id="appName" placeholder="e.g. Calendly">
        ${CONFIG.demo ? `<div class="alert info" style="margin-top:14px"><b>Demo mode.</b> Scripted AI responses are used with the bundled mock Calendly API (${demoUrl}). To analyse real APIs for free, <a href="#/ai">set up a free AI provider →</a></div>` : ""}
        ${CONFIG.ok === false ? `<div class="alert bad" style="margin-top:14px">${esc(CONFIG.error)} <a href="#/ai">Open AI setup →</a></div>` : ""}
        <div class="row" style="margin-top:16px"><button class="primary" id="go">${I("sparkles")} Analyse docs ${I("arrow-right")}</button><span id="prog"></span></div>
        <ul class="timeline" id="tl"></ul>
      </div>
    </div>
    <div class="bento">
      <div class="card span-6" data-tilt>
        <div class="row"><div class="tile-ico">${I("radar")}</div><div><h3 style="margin:0">Every connector is scanned before it runs</h3><div class="hint" style="margin:0">Checks run in an isolated sandbox against the real API</div></div></div>
        <div class="grid g3" style="margin-top:16px;gap:10px">
          <div><b class="display" style="font-size:28px" data-count>11</b><div class="hint" style="margin:0">automated checks</div></div>
          <div><b class="display" style="font-size:28px" data-count>3</b><div class="hint" style="margin:0">self-repair attempts</div></div>
          <div><b class="display" style="font-size:28px" data-count>0</b><div class="hint" style="margin:0">write requests allowed</div></div>
        </div>
      </div>
      ${tile("file-search", "Evidence for every claim", "The AI quotes the docs; we verify each quote really exists.")}
      ${tile("shield-check", "Read-only by design", "GET only, one allowed host, no files or shell, secrets redacted.")}
      ${tile("wand-sparkles", "Fixes its own bugs", "Failing checks and logs go back to the AI, which repairs the code.")}
      ${tile("user-check", "Human approval", "Production runs only code a person approved, bound to its hash.")}
      ${tile("badge-dollar-sign", "Finds unused licenses", "Usage data becomes seats to reclaim and savings at renewal.",
        `<div class="bar" style="margin-top:12px"><i style="width:67%;background:linear-gradient(90deg,var(--ok),var(--accent-2))"></i><i style="width:33%;background:var(--bad)"></i></div><div class="hint">active vs. inactive seats</div>`, "span-6")}
    </div>
  </section>
  <section class="how">
    <div class="sticky-col">
      <span class="eyebrow">How it works</span>
      <h2 class="display" style="font-size:clamp(1.5rem, 1.1rem + 1.4vw, 2.2rem);line-height:1.1;margin:14px 0 10px">From API docs to <span class="grad-anim">dollars saved</span>, in six steps</h2>
      <p class="muted">Safety and correctness come from the platform, not the model, so even free AI models produce connectors that can't write data or leak credentials.</p>
    </div>
    <div style="display:flex;flex-direction:column;gap:14px">
      ${HOW.map(([ic, t, d], i) => `<div class="card how-step" style="margin:0"><div class="num">${String(i + 1).padStart(2, "0")}</div><div><h3 style="margin:2px 0 4px;display:flex;gap:8px;align-items:center"><span style="color:var(--accent)">${I(ic)}</span>${t}</h3><p class="muted" style="margin:0">${d}</p></div></div>`).join("")}
    </div>
  </section>`;
  $("#go").onclick = async () => {
    const btn = $("#go"); btn.disabled = true; $("#prog").innerHTML = '<span class="spin"></span>'; $("#tl").innerHTML = "";
    try {
      const { job_id } = await api("/api/connectors", { method: "POST", body: { source_url: $("#srcUrl").value, docs_text: $("#srcText").value, app_name: $("#appName").value, actor: ACTOR } });
      const res = await pollJob(job_id, (e) => e.msg && ($("#tl").innerHTML += `<li>${esc(e.msg)} <span class="hint">${e.t}s</span></li>`));
      location.hash = `#/build/${res.connector_id}/review`;
    } catch (e) { toast(e.message); $("#tl").innerHTML += `<li style="color:var(--bad)">${esc(e.message)}</li>`; btn.disabled = false; $("#prog").innerHTML = ""; }
  };
}

const STEPS = [["docs", "Docs"], ["review", "Review AI understanding"], ["sandbox", "Sandbox access"], ["generate", "Generate & test"], ["approve", "Approve"], ["live", "Go live"]];
function stepAvail(C) {
  if (!C) return { docs: true };
  const st = C.status, hasSb = !!(C.credentials || {}).sandbox, confirmed = !["draft", "profiled"].includes(st);
  return { docs: true, review: true, sandbox: confirmed, generate: confirmed && hasSb, approve: !!C.latest, live: !!C.approved_version };
}
function defaultStep(C) {
  const hasSb = !!(C.credentials || {}).sandbox;
  return { profiled: "review", confirmed: hasSb ? "generate" : "sandbox", tests_failed: "generate", tests_passed: "approve", approved: "live", live: "live" }[C.status] || "review";
}
function stepper(C, cur) {
  const av = stepAvail(C); const idx = STEPS.findIndex((s) => s[0] === cur);
  return `<div class="stepper">${STEPS.map(([k, label], i) => {
    const cls = k === cur ? "current" : i < idx && av[k] ? "done" : av[k] ? "" : "locked";
    const href = C && av[k] ? `#/build/${C.id}/${k}` : "";
    return `<a class="step ${cls}" ${href ? `href="${href}"` : ""}><span class="n">${cls === "done" ? "✓" : i + 1}</span>${label}</a>`;
  }).join("")}<div class="step-progress"><i style="width:${Math.round((Math.max(idx, 0) / (STEPS.length - 1)) * 100)}%"></i></div></div>`;
}

/* ---------- connector wizard ---------- */
async function renderBuild(cid, step, extra) {
  const C = await api(`/api/connectors/${cid}`);
  step = step || defaultStep(C);
  if (!stepAvail(C)[step]) step = defaultStep(C);
  const head = `<div class="row"><h1 class="grad-text">${esc(C.app_name)}</h1>${statusBadge(C.status)}<span class="spacer"></span>
    <a class="btn" href="#/insights/${C.id}">${I("chart-no-axes-combined")} Insights</a></div>
    <p class="sub">Source: <span class="mono">${esc(C.source_url || "pasted text")}</span> · ${esc(C.docs_kind)} · ${C.docs_chars.toLocaleString()} chars used</p>${stepper(C, step)}`;
  main.innerHTML = head + `<div id="stepBody"></div>`;
  const body = $("#stepBody");
  ({ docs: stepDocsInfo, review: stepReview, sandbox: stepSandbox, generate: stepGenerate, approve: stepApprove, live: stepLive })[step](C, body, extra);
}
function stepDocsInfo(C, el) {
  el.innerHTML = `<div class="card"><h2>Documentation</h2><dl class="kv"><dt>Source</dt><dd>${esc(C.source_url || "pasted text")}</dd><dt>Format</dt><dd>${esc(C.docs_kind)}</dd>
  <dt>Characters used</dt><dd>${C.docs_chars.toLocaleString()}</dd><dt>Analysed by</dt><dd>${esc((C.profile_usage || {}).model || "")}</dd>
  <dt>Tokens</dt><dd>${(C.profile_usage || {}).input_tokens || 0} in / ${(C.profile_usage || {}).output_tokens || 0} out</dd></dl>
  <p class="hint">To analyse different docs, start a <a href="#/new">new integration</a>.</p></div>`;
}

/* ---------- step 2: review profile (human in the loop) ---------- */
function stepReview(C, el) {
  const P = structuredClone(C.profile);
  const sel = { users: true, usage: true, ...(C.selections || {}) };
  const flagged = new Set(P.needs_review || []);
  const confirmBtn = (path, label) => `<button class="small" data-confirm="${path}">Mark “${esc(label)}” as checked</button>`;
  const sectionCard = (title, obj, path, rows) => `<div class="card"><div class="row"><h3 style="margin:0">${title}</h3><span class="spacer"></span>${groundBadge(obj.grounding)}</div>
    ${confBar(obj.confidence)}<dl class="kv" style="margin-top:10px">${rows.filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    ${obj.notes || obj.description ? `<p style="margin:10px 0 0">${esc(obj.notes || obj.description)}</p>` : ""}
    ${obj.evidence ? `<div class="quote">“${esc(obj.evidence)}”</div>` : ""}
    ${["unverified", "missing", "partial"].includes((obj.grounding || {}).status) ? `<div class="alert warn">The AI's quote could not be found word-for-word in the docs. Check this before continuing. ${confirmBtn(path, title)}</div>` : ""}</div>`;
  const a = P.auth || {}, pg = P.pagination || {}, rl = P.rate_limits || {};
  el.innerHTML = `
  <div class="card"><div class="row"><div><h2 style="margin:0">2. Check what the AI understood</h2><p class="hint" style="margin:4px 0 0">Every claim is backed by a quote from the docs, and we check that each quote really exists. Nothing is generated until you confirm.</p></div>
    <span class="spacer"></span><div style="width:200px">${confBar(P.overall_confidence)}</div></div>
    ${flagged.size ? `<div class="alert warn"><b>${flagged.size} item(s) need your review:</b> ${[...flagged].map(esc).join(", ")}</div>` : `<div class="alert ok">All extracted facts were found in the documentation.</div>`}
    ${(P.warnings || []).map((w) => `<div class="alert info">${esc(w)}</div>`).join("")}
    <dl class="kv"><dt>App</dt><dd>${esc(P.app_name)}</dd><dt>Base URL</dt><dd>${esc(P.base_url)}</dd></dl></div>
  <div class="grid g3">
    ${sectionCard("Authentication", a, "auth", [["Type", a.type], ["Header", a.header_name], ["Prefix", a.prefix], ["Query param", a.query_param]])}
    ${sectionCard("Pagination", pg, "pagination", [["Style", pg.style], ["Items field", pg.items_field], ["Page size param", pg.page_size_param], ["Max page size", pg.max_page_size], ["Cursor param", pg.cursor_param], ["Next field", pg.next_field]])}
    ${sectionCard("Rate limits", rl, "rate_limits", [["Retry-After", rl.retry_after_header ? "yes" : "no"]])}
  </div>
  <div class="card"><h3>Endpoints the connector will call (GET only)</h3><table><tr><th>Purpose</th><th>Endpoint</th><th>Required params</th><th>Evidence</th><th></th></tr>
    ${(P.endpoints || []).map((e, i) => `<tr><td><span class="badge b-info">${esc(e.purpose)}</span></td><td class="mono">${esc(e.method)} ${esc(e.path)}<div class="hint" style="font-family:system-ui">${esc(e.description)}</div></td>
      <td class="mono">${esc((e.required_params || []).join(", "))}</td><td style="max-width:320px"><div class="quote" style="margin:0">“${esc(e.evidence)}”</div>${confBar(e.confidence)}</td>
      <td>${groundBadge(e.grounding)}${["unverified", "missing", "partial"].includes((e.grounding || {}).status) ? `<div style="margin-top:6px">${confirmBtn("endpoints." + i, e.path)}</div>` : ""}</td></tr>`).join("")}</table></div>
  <div class="grid g2">
    <div class="card"><h3>Least-privilege access</h3><p class="hint">Ask the customer for a token with only these scopes. Never grant write or admin scopes the connector doesn't need.</p>
      <table>${(P.required_scopes || []).map((s) => `<tr><td class="mono">${esc(s.scope)}</td><td>${esc(s.why)}</td><td>${groundBadge(s.grounding)}</td></tr>`).join("") || "<tr><td class='muted'>No scopes documented</td></tr>"}</table></div>
    <div class="card"><h3>How the AI will map fields → CloudEagle's unified user</h3><table>${Object.entries(P.field_mapping || {}).map(([k, v]) => `<tr><td class="mono">${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table></div>
  </div>
  <div class="card"><h3>Usage strategy (how we'll detect unused seats)</h3><p>${esc(P.usage_strategy || "—")}</p>
    ${(P.open_questions || []).length ? `<h3 style="margin-top:14px">Open questions for you</h3><ul>${P.open_questions.map((q) => `<li>${esc(q)}</li>`).join("")}</ul>` : ""}
    <h3 style="margin-top:14px">Data to collect</h3><div class="pill-choice">
      <label><input type="checkbox" id="selUsers" checked disabled> Users / seats</label>
      <label><input type="checkbox" id="selUsage" ${sel.usage ? "checked" : ""}> Usage &amp; activity (for unused-license detection)</label></div></div>
  <div class="card"><details><summary>Edit the profile as JSON (advanced)</summary><textarea id="pjson" style="min-height:300px;margin-top:10px">${esc(JSON.stringify(P, null, 2))}</textarea>
    <p class="hint">Any edit you make here is treated as human-confirmed input to code generation.</p></details>
    <div class="row" style="margin-top:14px"><button class="primary" id="confirmP">Confirm &amp; continue →</button><span class="hint" id="confirmHint"></span></div></div>`;
  let jsonDirty = false;
  $("#pjson").addEventListener("input", () => (jsonDirty = true));
  el.querySelectorAll("[data-confirm]").forEach((b) => (b.onclick = () => {
    const path = b.dataset.confirm.split("."); let obj = P; path.forEach((k) => (obj = obj[k])); obj.human_confirmed = true;
    C.profile = P; C.profile.needs_review = (P.needs_review || []); stepReviewSave(C, P, false).then(() => renderBuild(C.id, "review"));
  }));
  $("#confirmP").onclick = async () => {
    let prof = P;
    if (jsonDirty) { try { prof = JSON.parse($("#pjson").value); } catch (e) { return toast("JSON is invalid: " + e.message); } }
    const stillFlagged = (prof.needs_review || []).length;
    if (stillFlagged && !confirm(`${stillFlagged} item(s) are not verified against the docs. Continue anyway?`)) return;
    await stepReviewSave(C, prof, true);
    location.hash = `#/build/${C.id}/sandbox`;
  };
}
async function stepReviewSave(C, prof, final) {
  const usage = $("#selUsage") ? $("#selUsage").checked : true;
  const r = await api(`/api/connectors/${C.id}/profile`, { method: "PUT", body: { profile: prof, selections: { users: true, usage }, actor: ACTOR } });
  if (final) toast("Profile confirmed"); return r;
}

/* ---------- step 3: sandbox credentials ---------- */
function credForm(C, env) {
  const P = C.profile || {}; const existing = (C.credentials || {})[env];
  const authLabel = { bearer: "Access token (Bearer)", api_key_header: "API key", api_key_query: "API key", basic: "Credentials (user:password)", oauth2: "OAuth access token" }[(P.auth || {}).type] || "API token";
  const demoTok = env === "sandbox" ? "cal_sandbox_8f2k4m9q1x7w" : "cal_prod_3h7n2v5b8z4c";
  return `<label>Base URL</label><input type="url" id="${env}Base" value="${esc(existing?.base_url || P.base_url || "")}">
    <label>${authLabel}</label><input type="password" id="${env}Tok" placeholder="${existing ? "•••••••• saved (enter a new value to replace)" : "paste token"}" autocomplete="off">
    <div class="hint">Stored encrypted. Never written into code, logs or prompts sent to the AI.${(P.required_scopes || []).length ? ` Minimum scopes: <span class="mono">${esc(P.required_scopes.map((s) => s.scope).join(", "))}</span>.` : ""}</div>
    ${CONFIG.demo ? `<button class="link" style="margin-top:6px" onclick="document.getElementById('${env}Tok').value='${demoTok}'">Use the demo ${env} token</button>` : ""}`;
}
async function saveCred(C, env) {
  const tok = $(`#${env}Tok`).value.trim(); const base = $(`#${env}Base`).value.trim();
  if (!tok && (C.credentials || {})[env]) return true;
  if (!tok) { toast("Enter a token"); return false; }
  await api(`/api/connectors/${C.id}/credentials`, { method: "POST", body: { env, base_url: base, secrets: { api_token: tok }, actor: ACTOR } });
  return true;
}
function stepSandbox(C, el) {
  el.innerHTML = `<div class="grid g2"><div class="card"><h2>3. Sandbox access</h2>
    <p class="hint">Generated code is tested here first. Use the vendor's sandbox/test account if it has one, otherwise a <b>read-only</b> token. Sandbox runs fetch at most 200 records and never store data.</p>
    ${credForm(C, "sandbox")}<div class="row" style="margin-top:16px"><button class="primary" id="saveSb">Save &amp; continue →</button></div></div>
    <div class="card"><h3>What the sandbox enforces</h3><ul class="muted" style="padding-left:18px;margin:0">
      <li>Separate, isolated process with CPU, memory and time limits</li><li><b>GET requests only</b>: writes and deletes are blocked</li>
      <li>Network access only to <span class="mono">${esc((C.profile.base_url || "").replace(/^https?:\/\//, "").split("/")[0])}</span></li>
      <li>No file access, no shell commands, no other imports</li><li>Static code scan before anything runs (secrets, dangerous calls)</li>
      <li>Credentials injected at run time and redacted from all logs</li><li>Capped records and request budget</li></ul></div></div>`;
  $("#saveSb").onclick = async () => { try { if (await saveCred(C, "sandbox")) { toast("Sandbox credentials saved"); location.hash = `#/build/${C.id}/generate`; } } catch (e) { toast(e.message); } };
}

/* ---------- step 4: generate, test, self-heal ---------- */
function attemptCard(a, total) {
  const failed = a.checks.filter((c) => c.status === "fail").length;
  return `<div class="attempt"><header><b>Attempt ${a.n}</b>${a.passed ? '<span class="badge b-ok">All checks passed</span>' : `<span class="badge b-bad">${failed} check(s) failed</span>`}
    <span class="hint">${a.stats.requests || 0} requests · ${a.stats.retries || 0} retries · ${a.stats.duration_s ?? "?"}s in sandbox</span><span class="spacer"></span>
    ${!a.passed && a.n < total ? '<span class="badge b-info">→ AI repaired it</span>' : ""}</header>
    <div class="body">${a.n > 1 && a.notes ? `<div class="alert info">${mdLite(a.notes)}</div>` : ""}
    ${checksView(a.checks)}${a.diff ? `<details style="margin-top:10px"><summary>Show code changes</summary>${diffView(a.diff)}</details>` : ""}</div></div>`;
}
function stepGenerate(C, el) {
  const V = C.latest;
  el.innerHTML = `<div class="card"><div class="row"><div><h2 style="margin:0">4. Generate &amp; test the connector</h2>
    <p class="hint" style="margin:4px 0 0">The AI writes the code, the sandbox runs ${"11"} automated checks against the real API, and on failure the AI reads the errors and fixes its own code (up to 3 attempts).</p></div>
    <span class="spacer"></span><button class="primary" id="gen">${V ? I("refresh-cw") + " Regenerate" : I("wand-sparkles") + " Generate connector"}</button></div>
    <ul class="timeline" id="tl"></ul><div id="live"></div></div><div id="result"></div>`;
  if (V) showVersion(C, V);
  $("#gen").onclick = async () => {
    $("#gen").disabled = true; $("#result").innerHTML = ""; $("#tl").innerHTML = ""; $("#live").innerHTML = "";
    const attempts = [];
    try {
      const { job_id } = await api(`/api/connectors/${C.id}/generate`, { method: "POST", body: { max_attempts: 3, actor: ACTOR } });
      const res = await pollJob(job_id, (e) => {
        if (e.type === "status") $("#tl").innerHTML += `<li>${esc(e.msg)} <span class="hint">${e.t}s</span></li>`;
        if (e.type === "attempt") { attempts.push(e.attempt); $("#live").innerHTML = attempts.map((a) => attemptCard(a, 3)).join(""); }
      });
      toast(res.passed ? `Version ${res.version} passed every check` : `Version ${res.version} still fails some checks`);
      renderBuild(C.id, "generate");
    } catch (e) { toast(e.message); $("#gen").disabled = false; }
  };
}
function showVersion(C, V) {
  const final = V.attempts[V.attempts.length - 1] || {};
  const t = V.tokens || {};
  $("#live").innerHTML = V.attempts.map((a) => attemptCard(a, V.attempts.length)).join("");
  $("#tl").innerHTML = `<li>Version ${V.n} · ${V.attempts.length} attempt(s) · ${t.seconds ?? "?"}s total · ${(t.input_tokens || 0).toLocaleString()} input / ${(t.output_tokens || 0).toLocaleString()} output tokens${t.cost_usd ? ` · ~$${t.cost_usd}` : ""} · sha256 <span class="mono">${V.code_hash.slice(0, 12)}</span></li>`;
  $("#result").innerHTML = `<div class="card"><div class="row"><h2 style="margin:0">Connector v${V.n}</h2>${V.passed ? '<span class="badge b-ok">Ready for review</span>' : '<span class="badge b-bad">Not passing</span>'}
    <span class="spacer"></span><a class="btn" href="/api/connectors/${C.id}/versions/${V.n}/download">${I("download")} Download .py</a>
    ${V.passed ? `<a class="btn primary" href="#/build/${C.id}/approve">Review &amp; approve →</a>` : ""}</div>
    <div class="tabs" style="margin-top:14px"><button class="on" data-t="code">Code</button><button data-t="exp">What it does</button><button data-t="sample">Sample data (${(final.sample || []).length})</button><button data-t="logs">Run logs</button></div>
    <div id="tabBody"></div></div>`;
  const tabs = {
    code: () => highlight(V.code),
    exp: () => `<div>${mdLite(V.explanation)}</div><h3 style="margin-top:16px">Built-in pieces</h3><table>
      <tr><td><b>API client</b></td><td><span class="mono">_get()</span> helper on the platform's safe HTTP client</td></tr><tr><td><b>Auth</b></td><td>credential from the encrypted secret store, verified on connect</td></tr>
      <tr><td><b>Users &amp; usage</b></td><td><span class="mono">list_users()</span>, <span class="mono">get_usage()</span>, then mapped to the unified schema</td></tr><tr><td><b>Error handling</b></td><td>401/403 → AuthError, 429 → RateLimitError, others → ConnectorError; platform retries 429/5xx</td></tr>
      <tr><td><b>Pagination</b></td><td>follows every page; verified by the sandbox check</td></tr><tr><td><b>Logging</b></td><td>per page + summary; secrets redacted automatically</td></tr></table>`,
    sample: () => usersTable(final.sample || []),
    logs: () => logsView(final.logs),
  };
  const set = (k) => { document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === k)); $("#tabBody").innerHTML = tabs[k](); };
  document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => set(b.dataset.t)));
  set("code");
}
function usersTable(users) {
  if (!users.length) return `<div class="empty">No records</div>`;
  return `<div style="overflow:auto"><table><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last active</th><th>Events (30d)</th><th>External ID</th></tr>
    ${users.map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td>${esc(u.role)}</td><td>${esc(u.status)}</td><td>${u.last_active_at ? esc(u.last_active_at.slice(0, 10)) : '<span class="muted">—</span>'}</td><td>${u.usage_events_30d ?? "—"}</td><td class="mono" style="max-width:220px;overflow:hidden;text-overflow:ellipsis">${esc(u.external_id)}</td></tr>`).join("")}</table></div>`;
}

/* ---------- step 5: approve ---------- */
async function stepApprove(C, el, ver) {
  // optional version from the URL (#/build/<id>/approve/<n>) is used for rollbacks
  const V = ver && +ver !== C.latest.n ? await api(`/api/connectors/${C.id}/versions/${+ver}`) : C.latest; const final = V.attempts[V.attempts.length - 1] || {};
  const approvedThis = C.approved_version === V.n;
  el.innerHTML = `<div class="grid g2"><div class="card"><h2>5. Human approval</h2>
    <p class="hint">Production only runs code that a person has approved. Approval is tied to the exact code (SHA-256 hash), so any later change needs a new approval.</p>
    ${V.passed ? "" : '<div class="alert bad">The latest version did not pass every check, so it cannot be approved. Go back and regenerate.</div>'}
    ${approvedThis ? `<div class="alert ok">Version ${V.n} was approved by <b>${esc(C.approved_by)}</b> on ${fmtTime(C.approved_at)}.</div>` : ""}
    <dl class="kv"><dt>Version</dt><dd>v${V.n}</dd><dt>Code hash</dt><dd>${V.code_hash}</dd><dt>Attempts</dt><dd>${V.attempts.length}</dd></dl>
    <label>Your name</label><input type="text" id="approver" value="${esc(ACTOR === "you" ? "" : ACTOR)}" placeholder="e.g. Priya (IT admin)">
    <label>Note (optional)</label><input type="text" id="note" placeholder="e.g. Reviewed endpoints and scopes">
    <label style="display:flex;gap:8px;align-items:center;font-weight:500"><input type="checkbox" id="reviewed"> I have reviewed the code and the sandbox results</label>
    <div class="row" style="margin-top:14px"><button class="primary" id="approveBtn" ${V.passed ? "" : "disabled"}>${I("shield-check")} Approve v${V.n} for production</button>
    <a class="btn" href="#/build/${C.id}/generate">View code</a></div></div>
    <div class="card"><h3>Sandbox results for v${V.n}</h3>${checksView(final.checks)}</div></div>`;
  $("#approveBtn").onclick = async () => {
    const approver = $("#approver").value.trim();
    if (!approver) return toast("Enter your name");
    if (!$("#reviewed").checked) return toast("Confirm that you reviewed the code");
    try {
      await api(`/api/connectors/${C.id}/approve`, { method: "POST", body: { version: V.n, approver, reviewed_code: true, note: $("#note").value } });
      ACTOR = approver; localStorage.setItem("ib_actor", approver); toast("Approved"); location.hash = `#/build/${C.id}/live`;
    } catch (e) { toast(e.message); }
  };
}

/* ---------- step 6: production ---------- */
function stepLive(C, el) {
  const hasProd = !!(C.credentials || {}).production;
  el.innerHTML = `<div class="grid g2"><div class="card"><h2>6. Go live</h2>
    <div class="alert ok">Approved version: <b>v${C.approved_version}</b> by ${esc(C.approved_by)} · hash <span class="mono">${esc((C.approved_hash || "").slice(0, 12))}</span></div>
    ${credForm(C, "production")}<div class="row" style="margin-top:16px"><button class="primary" id="syncBtn">${I("play")} Run production sync</button><span id="syncSpin"></span></div>
    <div class="hint">Each sync re-checks the approved hash, runs in the sandbox with production limits, and keeps the previous data if anything fails.</div><div id="syncOut"></div></div>
    <div class="card"><h3>Sync history &amp; monitoring</h3>${runsTable(C.runs)}</div></div>
    <div class="card"><h3>Versions</h3><table><tr><th>Version</th><th>Created</th><th>Tests</th><th>Hash</th><th></th></tr>
    ${C.versions.map((v) => `<tr><td>v${v.n}${v.n === C.approved_version ? ' <span class="badge b-acc">approved</span>' : ""}</td><td>${fmtTime(v.created_at)}</td><td>${v.passed ? '<span class="badge b-ok">passed</span>' : '<span class="badge b-bad">failed</span>'}</td>
      <td class="mono">${v.code_hash.slice(0, 12)}</td><td>${v.passed && v.n !== C.approved_version ? `<button class="small" data-rb="${v.n}">Roll back to v${v.n}</button>` : ""} <a href="/api/connectors/${C.id}/versions/${v.n}/download">download</a></td></tr>`).join("")}</table></div>`;
  $("#syncBtn").onclick = async () => {
    $("#syncBtn").disabled = true; $("#syncSpin").innerHTML = '<span class="spin"></span>';
    try {
      if (!(await saveCred(C, "production"))) throw new Error("Production credentials needed");
      const { job_id } = await api(`/api/connectors/${C.id}/sync`, { method: "POST", body: { actor: ACTOR } });
      const r = await pollJob(job_id, () => {});
      $("#syncOut").innerHTML = `<div class="alert ${r.ok ? "ok" : "bad"}">${r.ok ? `Synced <b>${r.records}</b> users.` : "Sync failed; previous data kept."} <a href="#/insights/${C.id}">See insights →</a></div>${r.alerts.map((a) => `<div class="alert ${a.level === "critical" ? "bad" : "warn"}">${esc(a.msg)}</div>`).join("")}`;
      setTimeout(() => renderBuild(C.id, "live"), 2500);
    } catch (e) { toast(e.message); } finally { $("#syncBtn").disabled = false; $("#syncSpin").innerHTML = ""; }
  };
  el.querySelectorAll("[data-rb]").forEach((b) => (b.onclick = () => { location.hash = `#/build/${C.id}/approve/${b.dataset.rb}`; toast(`To roll back, approve v${b.dataset.rb} again`); }));
  if (!hasProd && CONFIG.demo) $("#productionBase").value = $("#productionBase").value || "http://localhost:8801";
}
function runsTable(runs) {
  if (!runs.length) return `<div class="empty">No production syncs yet</div>`;
  return `<table><tr><th>When</th><th>Version</th><th>Result</th><th>Users</th><th>Alerts</th></tr>${runs.map((r) => `<tr><td>${fmtTime(r.finished_at)}</td><td>v${r.version_n}</td>
    <td>${r.ok ? '<span class="badge b-ok">OK</span>' : '<span class="badge b-bad">Failed</span>'}</td><td>${r.records}</td><td>${(r.alerts || []).map((a) => `<div class="hint" style="color:${a.level === "critical" ? "var(--bad)" : "var(--warn)"}">${esc(a.msg)}</div>`).join("") || '<span class="muted">none</span>'}</td></tr>`).join("")}</table>`;
}

/* ---------- connectors list ---------- */
async function renderConnectors() {
  const [list, m] = await Promise.all([api("/api/connectors"), api("/api/metrics")]);
  const healed = m.pass_rate_after_self_healing != null ? Math.round(m.pass_rate_after_self_healing * 100) : null;
  main.innerHTML = `<div class="row"><h1 class="grad-text">Connectors</h1><span class="spacer"></span><a class="btn primary" href="#/new">${I("sparkles")} New integration</a></div>
  <p class="sub">Every integration built with AI, its status and health.</p>
  <div class="bento" style="margin-bottom:16px">
    <div class="card span-2 row-2" data-tilt style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center">
      ${ringSVG(healed)}<h3 style="margin:10px 0 2px">Pass rate after self-healing</h3><div class="hint" style="margin:0">connectors passing every sandbox check</div></div>
    <div class="kpi span-2" data-tilt><span class="kpi-ico">${I("boxes")}</span><small>Connectors generated</small><b>${m.generations}</b></div>
    <div class="kpi span-2" data-tilt><span class="kpi-ico">${I("check")}</span><small>Passed on first try</small><b>${pct(m.first_try_pass_rate)}</b></div>
    <div class="kpi span-2" data-tilt><span class="kpi-ico">${I("gauge")}</span><small>Avg. time to working connector</small><b>${m.avg_seconds_to_connector ?? "—"}${m.avg_seconds_to_connector != null ? "s" : ""}</b></div>
    <div class="kpi span-2" data-tilt><span class="kpi-ico">${I("badge-dollar-sign")}</span><small>Avg. AI cost per connector</small><b>${m.avg_llm_cost_usd != null ? "$" + m.avg_llm_cost_usd : "—"}</b></div></div>
  <div class="card" style="padding:0">${list.length ? `<table><tr><th>App</th><th>Status</th><th>AI confidence</th><th>Versions</th><th>Last sync</th><th>Health</th><th></th></tr>
    ${list.map((c) => `<tr><td><b><a href="#/build/${c.id}">${esc(c.app_name)}</a></b><div class="hint mono">${esc(c.source_url || "pasted docs")}</div></td><td>${statusBadge(c.status)}</td>
      <td style="width:130px">${c.overall_confidence != null ? confBar(c.overall_confidence) : "—"}</td><td>${c.versions}</td>
      <td>${c.last_run ? `${fmtTime(c.last_run.finished_at)}<div class="hint">${c.last_run.records} users</div>` : '<span class="muted">never</span>'}</td>
      <td>${!c.last_run ? '<span class="badge b-mute">—</span>' : !c.last_run.ok ? '<span class="badge b-bad">Failing</span>' : (c.last_run.alerts || []).length ? '<span class="badge b-warn">Alert</span>' : '<span class="badge b-ok">Healthy</span>'}</td>
      <td><a class="btn small" href="#/build/${c.id}">Open</a> <a class="btn small" href="#/insights/${c.id}">Insights</a> <button class="small" data-del="${c.id}">Delete</button></td></tr>`).join("")}</table>`
    : `<div class="empty">No connectors yet. <a href="#/new">Build your first one →</a></div>`}</div>`;
  main.querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => { if (confirm("Delete this connector, its versions and synced data?")) { await api(`/api/connectors/${b.dataset.del}?actor=${encodeURIComponent(ACTOR)}`, { method: "DELETE" }); renderConnectors(); } }));
}

/* ---------- insights ---------- */
async function renderInsights(cid, opts = {}) {
  const days = opts.days || 30, cost = opts.cost ?? 12, cur = opts.cur || "$";
  const [C, D] = await Promise.all([api(`/api/connectors/${cid}`), api(`/api/connectors/${cid}/insights?inactive_days=${days}&seat_cost=${cost}`)]);
  const money = (v) => cur + Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 });
  const filter = opts.filter || "inactive";
  const rows = D.users.filter((u) => filter === "all" || u.state === "inactive");
  main.innerHTML = `<div class="row"><h1 class="grad-text">${esc(C.app_name)}: license insights</h1><span class="spacer"></span><a class="btn" href="#/build/${cid}">Open connector</a></div>
  <p class="sub">Unused seats found from the usage data the AI-built connector collected. Source: <b>${esc(D.source)}</b>${D.source !== "production" ? " (only the sandbox sample: run a production sync for full numbers)" : ""}.</p>
  ${!D.has_usage ? '<div class="alert warn">This connector has no usage data, so inactive seats cannot be detected.</div>' : ""}
  <div class="card row"><label style="margin:0">Inactive if no activity for</label><input type="number" id="days" value="${days}" style="width:80px"> days
    <span style="width:16px"></span><label style="margin:0">Cost per seat / month</label><select id="cur" style="width:70px">${["$", "₹", "€"].map((c) => `<option ${c === cur ? "selected" : ""}>${c}</option>`).join("")}</select><input type="number" id="cost" value="${cost}" style="width:100px">
    <button id="apply">Apply</button></div>
  <div class="bento" style="margin-bottom:16px">
    <div class="card span-2 row-2" data-tilt style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center">
      ${ringSVG(D.utilization_pct)}<h3 style="margin:10px 0 2px">Seat utilization</h3><div class="hint" style="margin:0">${D.active} of ${D.total_seats} seats active in the last ${days} days</div></div>
    <div class="kpi accent span-4" data-tilt><span class="kpi-ico">${ICON("badge-dollar-sign")}</span><small>Potential savings / year</small><b>${money(D.annual_savings)}</b><small>${D.reclaimable} seats to reclaim · ${D.needs_review} admin(s) to review</small></div>
    <div class="kpi " data-tilt><small>Total seats</small><b>${D.total_seats}</b></div>
    <div class="kpi" data-tilt><small>Active</small><b style="color:var(--ok)">${D.active}</b></div>
    <div class="kpi span-2" data-tilt><small>Inactive (${days}+ days)</small><b style="color:var(--bad)">${D.inactive}</b></div></div>
  <div class="grid g2"><div class="card"><h3>Inactive seats by role</h3>${D.by_role.map((r) => `<div style="margin:10px 0"><div class="row"><b>${esc(r.role)}</b><span class="spacer"></span><span class="hint">${r.inactive} of ${r.total} inactive</span></div>
      <div class="bar"><i style="width:${(100 * (r.total - r.inactive)) / Math.max(r.total, 1)}%;background:var(--ok)"></i><i style="width:${(100 * r.inactive) / Math.max(r.total, 1)}%;background:var(--bad)"></i></div></div>`).join("")}</div>
    <div class="card"><h3>Recommendations</h3><ul style="padding-left:18px;margin:0">
      <li><b>Reclaim ${D.reclaimable} seats</b> from regular users with no activity: saves ${money(D.monthly_savings)}/month.</li>
      <li><b>Review ${D.needs_review} admin/owner account(s)</b> before removing; they may be needed for administration.</li>
      <li>Right-size the plan at renewal to about <b>${D.active + D.needs_review}</b> seats.</li>
      <li>Email inactive users before removing their seat (offboarding workflow).</li></ul></div></div>
  <div class="card"><div class="row"><h3 style="margin:0">Users</h3><span class="spacer"></span>
    <select id="filter" style="width:180px"><option value="inactive" ${filter === "inactive" ? "selected" : ""}>Inactive only</option><option value="all" ${filter === "all" ? "selected" : ""}>All users</option></select>
    <button id="csv">${ICON("download")} Export CSV</button></div>
    <div style="overflow:auto;margin-top:10px"><table><tr><th>Name</th><th>Email</th><th>Role</th><th>State</th><th>Recommendation</th><th>Last active</th><th>Events (30d)</th></tr>
    ${rows.map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td>${esc(u.role)}</td><td>${u.state === "inactive" ? '<span class="badge b-bad">inactive</span>' : u.state === "active" ? '<span class="badge b-ok">active</span>' : '<span class="badge b-mute">unknown</span>'}</td>
      <td>${u.recommendation === "reclaim" ? '<span class="badge b-warn">Reclaim seat</span>' : u.recommendation === "review" ? '<span class="badge b-info">Review</span>' : '<span class="muted">Keep</span>'}</td>
      <td>${u.last_active_at ? esc(u.last_active_at.slice(0, 10)) : '<span class="muted">none in window</span>'}</td><td>${u.usage_events_30d ?? "—"}</td></tr>`).join("") || '<tr><td colspan="7" class="empty">No users</td></tr>'}</table></div></div>`;
  const reopts = () => ({ days: +$("#days").value || 30, cost: +$("#cost").value || 0, cur: $("#cur").value, filter: $("#filter").value });
  $("#apply").onclick = () => renderInsights(cid, reopts());
  $("#filter").onchange = () => renderInsights(cid, reopts());
  $("#csv").onclick = () => {
    const cols = ["name", "email", "role", "state", "recommendation", "last_active_at", "usage_events_30d", "external_id"];
    const csv = [cols.join(",")].concat(D.users.map((u) => cols.map((c) => `"${String(u[c] ?? "").replace(/"/g, '""')}"`).join(","))).join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = `${C.app_name}_license_insights.csv`; a.click();
  };
}

/* ---------- audit ---------- */
async function renderAudit() {
  const rows = await api("/api/audit");
  main.innerHTML = `<h1 class="grad-text">Audit log</h1><p class="sub">Every action taken: who analysed docs, saved credentials (values never logged), approved code and ran syncs.</p>
  <div class="card" style="padding:0">${rows.length ? `<table><tr><th>When</th><th>Who</th><th>Connector</th><th>Action</th><th>Detail</th></tr>${rows.map((r) => `<tr><td style="white-space:nowrap">${fmtTime(r.ts)}</td><td>${esc(r.actor)}</td><td>${esc(r.app_name || "")}</td><td><span class="badge b-mute">${esc(r.action)}</span></td><td class="hint">${esc(r.detail)}</td></tr>`).join("")}</table>` : '<div class="empty">Nothing yet</div>'}</div>`;
}

/* ---------- AI setup (free providers) ---------- */
const PROVIDER_HELP = {
  gemini: ["Best free option: good quality and long context.", "Open Google AI Studio and sign in with a Google account.", "Click “Create API key” (no credit card needed).", "Paste the key here."],
  groq: ["Very fast, but smaller free limits (prompts are trimmed automatically).", "Sign up at console.groq.com (no credit card).", "Create an API key.", "Paste the key here."],
  openrouter: ["Free “:free” models; about 50 requests a day without credits (one connector uses ~3–5).", "Sign up at openrouter.ai (no credit card).", "Create a key.", "Paste the key here."],
  ollama: ["Runs on your own computer: offline, private, no account. Needs about 8 GB RAM.", "Install Ollama from ollama.com/download.", "In a terminal run: <span class='mono'>ollama pull qwen2.5-coder:7b</span>", "Keep Ollama running, then click Save & test."],
  demo: ["Scripted responses; only works with the bundled mock Calendly API.", "No setup needed."],
  anthropic: ["Paid. Best quality (see docs/MODEL_CHOICE.md)."], openai: ["Any OpenAI-compatible endpoint. Set the base URL below."],
};
async function renderAISetup() {
  const data = await api("/api/llm/providers"); const cur = data.current;
  let sel = cur.provider;
  const order = ["gemini", "groq", "openrouter", "ollama", "demo", "anthropic", "openai"];
  const provs = order.map((id) => data.providers.find((p) => p.id === id)).filter(Boolean);
  main.innerHTML = `<h1 class="grad-text">AI setup</h1><p class="sub">Choose which AI model reads the docs and writes the code. The first four options are <b>free</b>.</p>
  <div class="grid g3" id="provGrid">${provs.map((p) => `<label class="card" style="cursor:pointer;margin:0;${p.id === sel ? "border-color:var(--accent);box-shadow:0 0 0 2px var(--accent-2)" : ""}" data-p="${p.id}">
    <div class="row"><input type="radio" name="prov" value="${p.id}" ${p.id === sel ? "checked" : ""}><b>${esc(p.label)}</b><span class="spacer"></span>${p.free ? '<span class="badge b-ok">FREE</span>' : '<span class="badge b-mute">paid</span>'}</div>
    <p class="hint" style="margin:8px 0 0">${(PROVIDER_HELP[p.id] || [""])[0]}</p></label>`).join("")}</div>
  <div class="card" style="margin-top:16px" id="provForm"></div>`;
  const drawForm = () => {
    const p = data.providers.find((x) => x.id === sel); const steps = (PROVIDER_HELP[sel] || []).slice(1);
    $("#provForm").innerHTML = `<h2>${esc(p.label)}</h2>
      ${steps.length ? `<ol style="margin:0 0 6px;padding-left:20px">${steps.map((t) => `<li>${t}</li>`).join("")}</ol>` : ""}
      ${p.key_url && p.needs_key ? `<a href="${p.key_url}" target="_blank" rel="noopener">Get a free key →</a>` : p.id === "ollama" ? `<a href="${p.key_url}" target="_blank" rel="noopener">Download Ollama →</a>` : ""}
      ${p.needs_key ? `<label>API key</label><input type="password" id="aiKey" autocomplete="off" placeholder="${sel === cur.provider && cur.has_key ? "saved " + esc(cur.key_hint) + " (leave empty to keep)" : "paste key"}">
        <div class="hint">Saved only in the <span class="mono">.env</span> file on this computer.</div>` : ""}
      <details style="margin-top:12px"><summary>Advanced: choose models / endpoint</summary>
        <div class="grid g3"><div><label>Model for reading docs</label><input type="text" id="aiPm" placeholder="auto" value="${sel === cur.provider ? esc(cur.profile_model) : ""}"></div>
        <div><label>Model for writing code</label><input type="text" id="aiCm" placeholder="auto" value="${sel === cur.provider ? esc(cur.codegen_model) : ""}"></div>
        <div><label>Base URL</label><input type="text" id="aiBase" placeholder="${esc(p.base_url || "default")}" value="${sel === cur.provider ? esc(cur.base_url) : ""}"></div></div>
        <div class="hint">Leave models empty: the app asks the provider which models your key can use and picks the best free one.</div></details>
      <div class="row" style="margin-top:16px"><button class="primary" id="aiSave">${I("plug-zap")} Save &amp; test</button><span id="aiSpin"></span></div><div id="aiOut"></div>`;
    $("#aiSave").onclick = async () => {
      $("#aiSave").disabled = true; $("#aiSpin").innerHTML = '<span class="spin"></span> testing…'; $("#aiOut").innerHTML = "";
      try {
        await api("/api/llm/config", { method: "POST", body: { provider: sel, api_key: $("#aiKey") ? $("#aiKey").value : "", profile_model: $("#aiPm").value, codegen_model: $("#aiCm").value, base_url: $("#aiBase").value } });
        const r = await api("/api/llm/check", { method: "POST" });
        $("#aiOut").innerHTML = r.ok ? `<div class="alert ok"><b>Working.</b> Docs model: <span class="mono">${esc(r.profile_model)}</span> · Code model: <span class="mono">${esc(r.codegen_model)}</span> · ${r.latency_s}s response.
          <a href="#/new">Build an integration →</a></div>` : `<div class="alert bad">${esc(r.error)}</div>`;
        CONFIG = await api("/api/config").catch(() => ({})); drawBadge();
      } catch (e) { $("#aiOut").innerHTML = `<div class="alert bad">${esc(e.message)}</div>`; }
      finally { $("#aiSave").disabled = false; $("#aiSpin").innerHTML = ""; }
    };
  };
  main.querySelectorAll("[data-p]").forEach((el) => (el.onclick = () => { sel = el.dataset.p; main.querySelectorAll("[data-p]").forEach((c) => { const on = c.dataset.p === sel; c.style.borderColor = on ? "var(--accent)" : ""; c.style.boxShadow = on ? "0 0 0 2px var(--accent-2)" : ""; c.querySelector("input").checked = on; }); drawForm(); }));
  drawForm();
}
function drawBadge() {
  $("#modelBadge").innerHTML = CONFIG.ok === false ? `<span style="color:#ff8a80">AI not configured</span><br>${esc(CONFIG.error)}<br><a href="#/ai" style="color:#a5b4fc">Set up →</a>`
    : `${CONFIG.demo ? '<span class="demo">DEMO MODE</span><br>' : CONFIG.free ? '<span class="demo" style="background:#22c55e">FREE</span><br>' : ""}${esc(CONFIG.label || CONFIG.provider)}<br>Docs: <b>${esc(CONFIG.profile_model)}</b><br>Code: <b>${esc(CONFIG.codegen_model)}</b><br><a href="#/ai" style="color:#a5b4fc">Change →</a>`;
}

/* ---------- boot ---------- */
(async () => {
  try { if (window.FX) FX.init(); } catch (e) { console.error("visual effects disabled:", e); window.FX = null; }
  CONFIG = await api("/api/config").catch(() => ({}));
  drawBadge();
  route();
})();
