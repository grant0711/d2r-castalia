// Protected Castalia Telemetry Analytics & Admin Dashboard (Cloudflare Worker module)
// Auth: TELEMETRY_ADMIN_KEY secret via `Authorization: Bearer <key>` or `HttpOnly; Secure; SameSite=Strict` cookie.

const COOKIE_NAME = "castalia_admin_key";

// Pure calibration helpers — exported for Node unit tests and embedded directly into the dashboard <script>.
export function detectBuildProfile(cls, sk, buildSummary) {
  const c = String(cls || "").toLowerCase();
  const skObj = sk && typeof sk === "object" ? sk : {};
  const skKeys = Object.keys(skObj);
  const text = (skKeys.join(" ") + " " + String(buildSummary || "")).toLowerCase();
  if (c === "sor") {
    return { id: "sor", label: "Sorceress", wHp: 0.55, wMp: 0.35, wSt: 0.10, stMode: "normal", collapseBonus: 0.15, auraCheck: false };
  }
  if (c === "pal") {
    return { id: "pal", label: "Paladin", wHp: 0.60, wMp: 0.30, wSt: 0.10, stMode: "normal", collapseBonus: 0, auraCheck: true };
  }
  if (c === "bar") {
    const isDesp = /bloodlust|frenzy|berserk|double swing/.test(text);
    if (isDesp) {
      return { id: "bar_desp", label: "Barbarian (Desperation)", wHp: 0.78, wMp: 0.02, wSt: 0.20, stMode: "desperation", collapseBonus: 0, auraCheck: false };
    }
    return { id: "bar_def", label: "Barbarian (Martial)", wHp: 0.70, wMp: 0.05, wSt: 0.25, stMode: "normal", collapseBonus: 0, auraCheck: false };
  }
  if (c === "ass") {
    let trapCasts = 0, totalCasts = 0;
    for (const k of skKeys) {
      const cnt = Number(skObj[k] || 0);
      totalCasts += cnt;
      if (/sentry|wake of|blade sentinel|fire blast|shock web/i.test(k)) trapCasts += cnt;
    }
    const isTrap = totalCasts > 0 ? (trapCasts / totalCasts >= 0.5) : /trap|sentry|wake of/.test(text);
    if (isTrap) {
      return { id: "ass_trap", label: "Assassin (Traps)", wHp: 0.60, wMp: 0.32, wSt: 0.08, stMode: "normal", collapseBonus: 0, auraCheck: false };
    }
    return { id: "ass_ma", label: "Assassin (Martial)", wHp: 0.62, wMp: 0.20, wSt: 0.18, stMode: "normal", collapseBonus: 0, auraCheck: false };
  }
  if (c === "ama") {
    return { id: "ama", label: "Amazon", wHp: 0.65, wMp: 0.15, wSt: 0.20, stMode: "normal", collapseBonus: 0, auraCheck: false };
  }
  if (c === "nec" || c === "dru") {
    return { id: c, label: c === "nec" ? "Necromancer" : "Druid", wHp: 0.60, wMp: 0.30, wSt: 0.10, stMode: "normal", collapseBonus: 0, auraCheck: false };
  }
  return { id: "default", label: "Generic", wHp: 0.65, wMp: 0.20, wSt: 0.15, stMode: "normal", collapseBonus: 0, auraCheck: false };
}

export function computeVisitStrain(pt, s) {
  const poolStrain = (arr) => {
    if (!arr || arr.length < 4) return 0;
    return Math.min(1, (0.20 * (Number(arr[1]) || 0) + 0.60 * (Number(arr[2]) || 0) + 1.00 * (Number(arr[3]) || 0)) / 100);
  };
  const cls = (pt && pt.cls) || (s && s.char_class) || "";
  const profile = detectBuildProfile(cls, pt && pt.sk, s && s.build_summary);
  const hpS = poolStrain(pt && pt.hp);
  const mpS = poolStrain(pt && pt.mp);
  const stS = profile.stMode === "desperation"
    ? Math.min(1, (Number((pt && pt.st && pt.st[3]) || 0)) / 100)
    : poolStrain(pt && pt.st);
  const basePool = profile.wHp * hpS + profile.wMp * mpS + profile.wSt * stS;
  const mins = Math.max((Number((pt && pt.sec) || 0)) / 60, 0.25);
  const dips50pm = (Number((pt && pt.hp && pt.hp[4]) || 0)) / mins;
  const dips25pm = (Number((pt && pt.hp && pt.hp[5]) || 0)) / mins;
  const burst = Math.min(1, dips25pm / 3.0 + dips50pm / 8.0);
  const deaths = Number((pt && pt.zdeaths) || 0);
  const deathTerm = deaths > 0 ? Math.min(1, 0.45 * deaths) : 0;
  const collapse = Boolean(profile.collapseBonus && mpS >= 0.45 && stS >= 0.35 && hpS >= 0.30);
  const auraStarved = Boolean(profile.auraCheck && Number((pt && pt.mp && pt.mp[3]) || 0) >= 35);
  const oneShot = Boolean(Number((pt && pt.hp && pt.hp[0]) || 0) >= 85 && deaths > 0);
  const strain = Math.min(1, 0.60 * basePool + 0.25 * burst + 0.15 * deathTerm + (collapse ? profile.collapseBonus : 0));
  return { strain, hpS, mpS, stS, burst, deathTerm, profileId: profile.id, profileLabel: profile.label, collapse, auraStarved, oneShot };
}

export function computeEngagement(es, sw, alvl, diff) {
  if (es == null && sw == null) return null;
  const esTarget = (diff === "n" && Number(alvl || 0) > 0 && Number(alvl || 0) <= 12) ? 2.2 : 3.2;
  const esNorm = Math.min(1, Math.max(0, ((Number(es) || 1) - 1.0) / (esTarget - 1.0)));
  const swNorm = Math.min(1, Math.max(0, (Number(sw) || 0) / 55.0));
  return 0.65 * esNorm + 0.35 * swNorm;
}

export function lookupZoneDiff(diffIndex, latestVer, zoneName, diff, sessionVer, baselineMode) {
  if (!diffIndex || !zoneName) return null;
  const sv = String(sessionVer || "").replace(/^v/i, "");
  const svBase = sv.replace(/-dev$/, "");
  const candidates = baselineMode === "latest"
    ? [latestVer, sv, svBase]
    : [sv, svBase, latestVer];
  const seen = new Set();
  for (const v of candidates) {
    if (!v || seen.has(v)) continue;
    seen.add(v);
    const byZone = diffIndex[v];
    if (byZone && byZone[zoneName] && byZone[zoneName][diff]) {
      return { ...byZone[zoneName][diff], version: v, exactMatch: (v === sv || v === svBase) };
    }
  }
  return null;
}

export function classifyFlowQuadrant(strain, eng, role, flags) {
  const f = flags || {};
  if (f.oneShot) return { label: "One-Shot Risk", cls: "p-warn" };
  if (f.collapse) return { label: "Resource Collapse", cls: "p-bad" };
  if (f.auraStarved) return { label: "Aura Starved", cls: "p-blue" };
  if (strain == null || Number.isNaN(strain)) return { label: "No Data", cls: "" };
  if (role === "Breather" && strain >= 0.45) return { label: "Too Spiky (Breather)", cls: "p-bad" };
  if (strain < 0.25) {
    if (role === "Climax") return { label: "Too Soft (Climax)", cls: "p-warn" };
    return { label: "Breather", cls: "p-ok" };
  }
  if (strain > 0.72) {
    if (role === "Climax") return { label: "Boss Climax", cls: "p-warn" };
    return { label: "Unfair Spike", cls: "p-bad" };
  }
  if (eng == null) return { label: "On Target", cls: "p-ok" };
  if (eng >= 0.45) return { label: "Tactical Flow", cls: "p-ok" };
  if (strain >= 0.45) return { label: "Stat-Check", cls: "p-warn" };
  return { label: "Cruising", cls: "p-blue" };
}

function compareSemverDesc(a, b) {
  const parse = (v) => {
    const s = String(v || "").replace(/^v/i, "");
    const [core, pre = ""] = s.split("-", 2);
    const nums = core.split(".").map((n) => parseInt(n, 10) || 0);
    return { nums: [nums[0] || 0, nums[1] || 0, nums[2] || 0], isDev: Boolean(pre), raw: s };
  };
  const pa = parse(a), pb = parse(b);
  for (let i = 0; i < 3; i++) {
    if (pa.nums[i] !== pb.nums[i]) return pb.nums[i] - pa.nums[i];
  }
  if (pa.isDev !== pb.isDev) return pa.isDev ? 1 : -1;
  return pb.raw.localeCompare(pa.raw);
}

const EMBEDDED_CALIBRATION_JS = [
  detectBuildProfile,
  computeVisitStrain,
  computeEngagement,
  lookupZoneDiff,
  classifyFlowQuadrant,
].map((fn) => fn.toString()).join("\n");

function timingSafeEqualStr(a, b) {
  const sa = String(a || "");
  const sb = String(b || "");
  const enc = new TextEncoder();
  const ba = enc.encode(sa);
  const bb = enc.encode(sb);
  const len = Math.max(ba.length, bb.length);
  let diff = ba.length ^ bb.length;
  for (let i = 0; i < len; i++) {
    diff |= (ba[i] || 0) ^ (bb[i] || 0);
  }
  return diff === 0 && ba.length > 0;
}

function getCookie(req, name) {
  const hdr = req.headers.get("Cookie") || "";
  for (const part of hdr.split(";")) {
    const idx = part.indexOf("=");
    if (idx < 0) continue;
    if (part.slice(0, idx).trim() === name) {
      return decodeURIComponent(part.slice(idx + 1).trim());
    }
  }
  return "";
}

export function isAdminAuthorized(req, env) {
  const secret = String(env.TELEMETRY_ADMIN_KEY || "").trim();
  if (!secret) return false;
  const auth = req.headers.get("Authorization") || "";
  if (auth.toLowerCase().startsWith("bearer ")) {
    const tok = auth.slice(7).trim();
    if (timingSafeEqualStr(tok, secret)) return true;
  }
  const cookieVal = getCookie(req, COOKIE_NAME);
  if (cookieVal && timingSafeEqualStr(cookieVal, secret)) return true;
  return false;
}

function adminJson(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
      ...extraHeaders,
    },
  });
}

function adminHtml(html, status = 200, extraHeaders = {}) {
  return new Response(html, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
      "X-Frame-Options": "DENY",
      ...extraHeaders,
    },
  });
}

function renderLoginHtml(errorMsg = "") {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Castalia Telemetry — Sign In</title>
<style>
  body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0d0b09;color:#e6dcc8;font-family:system-ui,-apple-system,sans-serif;}
  .box{width:340px;background:#161310;border:1px solid #4a3b26;border-radius:10px;padding:24px;box-shadow:0 12px 36px rgba(0,0,0,.6);}
  h1{margin:0 0 6px;font-size:18px;color:#d9b36c;}
  p{margin:0 0 16px;font-size:12.5px;color:#9b8e78;}
  input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:6px;border:1px solid #3c3122;background:#0e0c0a;color:#f2ead8;font-size:14px;margin-bottom:12px;}
  button{width:100%;padding:10px;border-radius:6px;border:1px solid #9c793b;background:#352713;color:#f3d28c;font-weight:700;cursor:pointer;font-size:14px;}
  button:hover{background:#473419;}
  .err{background:#2d1414;border:1px solid #7a2d2d;color:#f5a5a5;padding:8px 10px;border-radius:6px;font-size:12px;margin-bottom:12px;}
</style>
</head>
<body>
<form class="box" method="POST" action="/admin/telemetry/login">
  <h1>Castalia Telemetry</h1>
  <p>Private developer analytics dashboard.</p>
  ${errorMsg ? `<div class="err">${errorMsg}</div>` : ""}
  <input type="password" name="key" placeholder="Admin Key" autocomplete="current-password" required autofocus>
  <button type="submit">Sign In</button>
</form>
</body>
</html>`;
}

function renderDashboardHtml() {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Castalia Telemetry &amp; Balance Dashboard</title>
<style>
  :root{--bg:#0d0b09;--panel:#161310;--panel2:#1d1914;--border:#3a2f21;--gold:#d9b36c;--muted:#9a8e7a;--txt:#ebe3d2;--g:#4caf6e;--y:#d9a93c;--o:#e07b39;--r:#d94c4c;--b:#4a90d9;}
  *{box-sizing:border-box;}
  body{margin:0;background:var(--bg);color:var(--txt);font-family:system-ui,-apple-system,sans-serif;font-size:13px;line-height:1.45;}
  header{display:flex;align-items:center;justify-content:space-between;padding:12px 20px;background:#13100d;border-bottom:1px solid var(--border);position:sticky;top:0;z-index:10;}
  h1{margin:0;font-size:16px;color:var(--gold);letter-spacing:.3px;}
  .wrap{max-width:1380px;margin:0 auto;padding:16px 20px 48px;}
  .filters{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px 14px;margin-bottom:14px;}
  .filters label{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--muted);}
  .seg-toggle{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden;background:#0e0c0a;}
  .seg-toggle button{border:none;border-radius:0;padding:5px 11px;font-size:12px;font-weight:600;background:transparent;color:var(--muted);cursor:pointer;}
  .seg-toggle button.active{background:#3a2c16;color:var(--gold);}
  .seg-toggle button.active.dev-mode{background:#2d2236;color:#d6b4ff;}
  select,button{background:#0e0c0a;color:var(--txt);border:1px solid var(--border);border-radius:5px;padding:5px 9px;font-size:12px;}
  button{cursor:pointer;} button:hover{border-color:var(--gold);color:var(--gold);}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px;margin-bottom:16px;}
  .kpi{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:12px 14px;}
  .kpi .lbl{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;}
  .kpi .val{font-size:22px;font-weight:700;color:var(--gold);margin-top:2px;}
  .kpi .sub{font-size:11px;color:var(--muted);margin-top:2px;}
  .tabs{display:flex;gap:8px;margin-bottom:12px;border-bottom:1px solid var(--border);padding-bottom:8px;}
  .tab{padding:6px 14px;border-radius:6px;border:1px solid transparent;background:transparent;color:var(--muted);font-weight:600;cursor:pointer;}
  .tab.active{background:#261e11;border-color:#7d6233;color:var(--gold);}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px;margin-bottom:14px;}
  .card h2{margin:0 0 8px;font-size:14px;color:var(--gold);}
  table{width:100%;border-collapse:collapse;font-size:12px;}
  th{text-align:left;color:var(--muted);font-weight:600;padding:7px 8px;border-bottom:1px solid var(--border);white-space:nowrap;}
  td{padding:7px 8px;border-bottom:1px solid #241e16;vertical-align:middle;}
  tr:hover td{background:#1b1712;}
  .act-hdr td{background:#1e1810;color:var(--gold);font-weight:700;font-size:12px;letter-spacing:.4px;padding:7px 10px;border-top:1px solid #4a3b26;}
  .bar{display:flex;width:110px;height:12px;border-radius:3px;overflow:hidden;background:#241e16;border:1px solid #332a1e;}
  .b0{background:var(--g);} .b1{background:var(--y);} .b2{background:var(--o);} .b3{background:var(--r);}
  .dips{font-size:10.5px;color:var(--muted);margin-top:2px;}
  .pill{display:inline-block;padding:2px 7px;border-radius:10px;font-size:10.5px;font-weight:600;border:1px solid var(--border);background:#1b1712;white-space:nowrap;}
  .p-ok{border-color:#2e6b44;color:#8ee0a9;background:#112318;}
  .p-warn{border-color:#8a6432;color:#f3cf88;background:#281e10;}
  .p-bad{border-color:#8a3232;color:#f59898;background:#2a1212;}
  .p-blue{border-color:#2f5c8a;color:#93c5f7;background:#101c2a;}
  .role{font-size:10.5px;color:var(--muted);}
  .sess{border:1px solid var(--border);border-radius:7px;background:var(--panel2);margin-bottom:8px;overflow:hidden;}
  .sess-head{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 12px;cursor:pointer;flex-wrap:wrap;}
  .sess-head:hover{background:#231e18;}
  .sess-body{display:none;padding:10px 12px;border-top:1px solid var(--border);background:#13100d;}
  .sess.open .sess-body{display:block;}
  .note-box{background:#1c1711;border-left:3px solid var(--gold);padding:7px 10px;margin:6px 0 10px;font-size:12.5px;color:#f2e7d0;}
  .legend{display:flex;gap:12px;font-size:11px;color:var(--muted);margin-bottom:8px;flex-wrap:wrap;}
  .dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:middle;}
  .empty{color:var(--muted);padding:18px;text-align:center;}
  .scatter-wrap{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap;margin-bottom:14px;}
  .scatter-svg{background:#120f0c;border:1px solid var(--border);border-radius:6px;max-width:100%;height:auto;}
  .scatter-meta{flex:1;min-width:220px;font-size:12px;color:var(--muted);line-height:1.6;}
  .scatter-meta b{color:var(--txt);}
</style>
</head>
<body>
<header>
  <h1>&#128202; Castalia Telemetry &amp; Balance Dashboard</h1>
  <div style="display:flex;gap:8px;align-items:center;">
    <span id="status-txt" style="font-size:11.5px;color:var(--muted);">Loading...</span>
    <button onclick="loadData()">Refresh</button>
    <form method="POST" action="/admin/telemetry/logout" style="margin:0;"><button type="submit">Sign Out</button></form>
  </div>
</header>
<div class="wrap">
  <div class="filters">
    <div class="seg-toggle" role="group" aria-label="Build channel">
      <button type="button" id="seg-release" class="active" onclick="setChannel('release')">Release Only</button>
      <button type="button" id="seg-dev" onclick="setChannel('dev')">--dev Only</button>
    </div>
    <label>Window:
      <select id="f-days" onchange="loadData()">
        <option value="7">Last 7 days</option>
        <option value="30" selected>Last 30 days</option>
        <option value="0">All time</option>
      </select>
    </label>
    <label>Difficulty:
      <select id="f-diff" onchange="renderAll()">
        <option value="all">All</option>
        <option value="n">Normal</option>
        <option value="nm">Nightmare</option>
        <option value="h">Hell</option>
      </select>
    </label>
    <label>Class:
      <select id="f-cls" onchange="renderAll()">
        <option value="all">All</option>
        <option value="sor">Sorceress</option>
        <option value="pal">Paladin</option>
        <option value="ass">Assassin</option>
        <option value="bar">Barbarian</option>
        <option value="ama">Amazon</option>
        <option value="dru">Druid</option>
        <option value="nec">Necromancer</option>
      </select>
    </label>
    <label>Ruleset:
      <select id="f-exp" onchange="renderAll()">
        <option value="all">All</option>
        <option value="1">Expedition</option>
        <option value="0">Standard</option>
      </select>
    </label>
    <label>Min Duration:
      <select id="f-minsec" onchange="renderAll()">
        <option value="0">All</option>
        <option value="60">&ge; 1 min</option>
        <option value="180">&ge; 3 min</option>
      </select>
    </label>
    <label>Level Band:
      <select id="f-lvlband" onchange="renderAll()">
        <option value="within" selected>&plusmn;10 (Within Band)</option>
        <option value="above">&gt;+10 (Above Band)</option>
        <option value="below">&lt;-10 (Below Band)</option>
        <option value="all">All Levels</option>
      </select>
    </label>
    <label>Idx Baseline:
      <select id="f-idxbase" onchange="renderAll()">
        <option value="matched" selected>Matched Version</option>
        <option value="latest">Latest Index (Backtest)</option>
      </select>
    </label>
  </div>

  <div class="kpis" id="kpis"></div>

  <div class="tabs">
    <button class="tab active" id="t-zones" onclick="setTab('zones')">Act &amp; Zone Heatmap</button>
    <button class="tab" id="t-sessions" onclick="setTab('sessions')">Sessions &amp; Feedback</button>
    <button class="tab" id="t-classes" onclick="setTab('classes')">Class Summary</button>
  </div>

  <div id="view-zones"></div>
  <div id="view-sessions" style="display:none;"></div>
  <div id="view-classes" style="display:none;"></div>
</div>

<script>
let RAW_SESSIONS = [];
let DIFF_INDEX = {};
let LATEST_DIFF_VERSION = null;
let CURRENT_TAB = "zones";
let BUILD_CHANNEL = "release"; // "release" | "dev"

${EMBEDDED_CALIBRATION_JS}

function setChannel(ch){
  BUILD_CHANNEL = ch;
  const bRel = document.getElementById("seg-release");
  const bDev = document.getElementById("seg-dev");
  bRel.classList.toggle("active", ch === "release");
  bDev.classList.toggle("active", ch === "dev");
  bDev.classList.toggle("dev-mode", ch === "dev");
  renderAll();
}

// Canonical Act 1-5 progression order + expected difficulty role (Breather / Standard / Climax / Optional)
const ZONE_META = [
  // Act 1
  [1,"Blood Moor","Breather"],[1,"Den of Evil","Standard"],[1,"Cold Plains","Breather"],
  [1,"Cave Level 1","Optional"],[1,"Cave Level 2","Optional"],[1,"Burial Grounds","Standard"],
  [1,"Crypt","Optional"],[1,"Mausoleum","Optional"],[1,"Stony Field","Standard"],
  [1,"Tristram","Climax"],[1,"Underground Passage Level 1","Standard"],[1,"Underground Passage Level 2","Optional"],
  [1,"Dark Wood","Standard"],[1,"Black Marsh","Standard"],[1,"Hole Level 1","Optional"],[1,"Hole Level 2","Optional"],
  [1,"Forgotten Tower","Standard"],[1,"Tower Cellar Level 1","Standard"],[1,"Tower Cellar Level 2","Standard"],
  [1,"Tower Cellar Level 3","Standard"],[1,"Tower Cellar Level 4","Standard"],[1,"Tower Cellar Level 5","Climax"],
  [1,"Tamoe Highland","Standard"],[1,"Pit Level 1","Optional"],[1,"Pit Level 2","Optional"],
  [1,"Monastery Gate","Standard"],[1,"Outer Cloister","Standard"],[1,"Barracks","Standard"],
  [1,"Jail Level 1","Standard"],[1,"Jail Level 2","Standard"],[1,"Jail Level 3","Standard"],
  [1,"Inner Cloister","Breather"],[1,"Cathedral","Standard"],
  [1,"Catacombs Level 1","Standard"],[1,"Catacombs Level 2","Standard"],[1,"Catacombs Level 3","Standard"],[1,"Catacombs Level 4","Climax"],
  // Act 2
  [2,"Sewers Level 1","Standard"],[2,"Sewers Level 2","Standard"],[2,"Sewers Level 3","Climax"],
  [2,"Rocky Waste","Breather"],[2,"Stony Tomb Level 1","Optional"],[2,"Stony Tomb Level 2","Optional"],
  [2,"Dry Hills","Standard"],[2,"Halls of the Dead Level 1","Standard"],[2,"Halls of the Dead Level 2","Standard"],[2,"Halls of the Dead Level 3","Climax"],
  [2,"Far Oasis","Standard"],[2,"Maggot Lair Level 1","Standard"],[2,"Maggot Lair Level 2","Standard"],[2,"Maggot Lair Level 3","Climax"],
  [2,"Lost City","Standard"],[2,"Ancient Tunnels","Optional"],[2,"Valley of Snakes","Standard"],
  [2,"Claw Viper Temple Level 1","Standard"],[2,"Claw Viper Temple Level 2","Climax"],
  [2,"Harem Level 1","Breather"],[2,"Harem Level 2","Standard"],[2,"Palace Cellar Level 1","Standard"],[2,"Palace Cellar Level 2","Standard"],[2,"Palace Cellar Level 3","Standard"],
  [2,"Arcane Sanctuary","Standard"],[2,"Canyon of the Magi","Standard"],[2,"Tal Rasha's Tomb","Climax"],[2,"Tal Rasha's Chamber","Climax"],
  // Act 3
  [3,"Spider Forest","Breather"],[3,"Spider Cavern","Climax"],[3,"Arachnid Lair","Optional"],
  [3,"Great Marsh","Standard"],[3,"Flayer Jungle","Standard"],[3,"Swampy Pit Level 1","Optional"],[3,"Swampy Pit Level 2","Optional"],[3,"Swampy Pit Level 3","Optional"],
  [3,"Flayer Dungeon Level 1","Standard"],[3,"Flayer Dungeon Level 2","Standard"],[3,"Flayer Dungeon Level 3","Climax"],
  [3,"Lower Kurast","Breather"],[3,"Kurast Bazaar","Standard"],[3,"Ruined Temple","Climax"],[3,"Disused Fane","Optional"],[3,"Forgotten Reliquary","Optional"],
  [3,"Upper Kurast","Standard"],[3,"Forgotten Temple","Optional"],[3,"Ruined Fane","Optional"],[3,"Disused Reliquary","Optional"],
  [3,"Kurast Causeway","Standard"],[3,"Travincal","Climax"],
  [3,"Durance of Hate Level 1","Standard"],[3,"Durance of Hate Level 2","Standard"],[3,"Durance of Hate Level 3","Climax"],
  // Act 4
  [4,"Outer Steppes","Breather"],[4,"Plains of Despair","Standard"],[4,"City of the Damned","Standard"],
  [4,"River of Flame","Standard"],[4,"Chaos Sanctuary","Climax"],
  // Act 5
  [5,"Bloody Foothills","Breather"],[5,"Frigid Highlands","Standard"],[5,"Abaddon","Optional"],
  [5,"Arreat Plateau","Standard"],[5,"Pit of Acheron","Optional"],
  [5,"Crystalline Passage","Standard"],[5,"Frozen River","Climax"],[5,"Glacial Trail","Standard"],[5,"Drifter Cavern","Optional"],
  [5,"Frozen Tundra","Standard"],[5,"Infernal Pit","Optional"],
  [5,"Ancients' Way","Standard"],[5,"Icy Cellar","Optional"],[5,"Arreat Summit","Climax"],
  [5,"Nihlathak's Temple","Standard"],[5,"Halls of Anguish","Standard"],[5,"Halls of Pain","Standard"],[5,"Halls of Vaught","Climax"],
  [5,"Worldstone Keep Level 1","Standard"],[5,"Worldstone Keep Level 2","Standard"],[5,"Worldstone Keep Level 3","Standard"],
  [5,"Throne of Destruction","Climax"],[5,"The Worldstone Chamber","Climax"]
];
const ZONE_LOOKUP = {};
ZONE_META.forEach(([act, name, role], idx) => { ZONE_LOOKUP[name] = { act, name, role, idx }; });
const TOWN_SET = new Set(["Rogue Encampment","Lut Gholein","Kurast Docks","The Pandemonium Fortress","Harrogath"]);
const ZONE_ALVL = {"Blood Moor":[1,36,67],"Cold Plains":[2,36,68],"Stony Field":[4,37,68],"Dark Wood":[5,38,68],"Black Marsh":[6,38,69],"Tamoe Highland":[8,39,69],"Den of Evil":[1,36,79],"Cave Level 1":[2,36,77],"Underground Passage Level 1":[4,37,69],"Hole Level 1":[5,38,80],"Pit Level 1":[7,39,85],"Cave Level 2":[2,37,78],"Underground Passage Level 2":[4,38,85],"Hole Level 2":[5,39,81],"Pit Level 2":[7,40,85],"Burial Grounds":[3,36,80],"Crypt":[3,37,83],"Mausoleum":[3,37,85],"Tower Cellar Level 1":[7,38,75],"Tower Cellar Level 2":[7,39,76],"Tower Cellar Level 3":[7,40,77],"Tower Cellar Level 4":[7,41,78],"Tower Cellar Level 5":[7,42,79],"Monastery Gate":[8,40,70],"Outer Cloister":[9,40,70],"Barracks":[9,40,70],"Jail Level 1":[10,41,71],"Jail Level 2":[10,41,71],"Jail Level 3":[10,41,71],"Inner Cloister":[10,41,72],"Cathedral":[11,42,72],"Catacombs Level 1":[11,42,72],"Catacombs Level 2":[11,42,73],"Catacombs Level 3":[12,43,73],"Catacombs Level 4":[12,43,73],"Tristram":[50,75,83],"Moo Moo Farm":[28,64,81],"Rocky Waste":[14,43,75],"Dry Hills":[15,44,76],"Far Oasis":[16,45,76],"Lost City":[17,46,77],"Valley of Snakes":[18,46,77],"Canyon of the Magi":[16,48,79],"Sewers Level 1":[23,52,85],"Sewers Level 2":[24,53,85],"Sewers Level 3":[14,44,75],"Harem Level 2":[13,47,78],"Palace Cellar Level 1":[13,47,78],"Palace Cellar Level 2":[13,47,78],"Palace Cellar Level 3":[13,48,78],"Stony Tomb Level 1":[12,44,85],"Halls of the Dead Level 1":[12,44,79],"Halls of the Dead Level 2":[13,45,81],"Claw Viper Temple Level 1":[14,47,82],"Stony Tomb Level 2":[12,44,85],"Halls of the Dead Level 3":[13,45,82],"Claw Viper Temple Level 2":[14,47,83],"Maggot Lair Level 1":[17,45,84],"Maggot Lair Level 2":[17,45,84],"Maggot Lair Level 3":[17,46,85],"Ancient Tunnels":[17,46,85],"Tal Rasha's Tomb":[17,49,80],"Duriel's Lair":[17,49,80],"Arcane Sanctuary":[14,48,79],"Spider Forest":[21,49,79],"Great Marsh":[21,50,80],"Flayer Jungle":[22,50,80],"Lower Kurast":[22,52,80],"Kurast Bazaar":[22,52,81],"Upper Kurast":[23,52,81],"Kurast Causeway":[24,53,81],"Travincal":[24,54,82],"Spider Cave":[21,50,85],"Spider Cavern":[21,50,79],"Swampy Pit Level 1":[21,51,85],"Swampy Pit Level 2":[21,51,85],"Flayer Dungeon Level 1":[22,51,81],"Flayer Dungeon Level 2":[22,51,82],"Swampy Pit Level 3":[21,51,85],"Flayer Dungeon Level 3":[22,51,83],"Ruined Temple":[23,53,85],"Disused Fane":[23,53,85],"Forgotten Reliquary":[23,53,85],"Forgotten Temple":[24,54,85],"Ruined Fane":[24,54,85],"Disused Reliquary":[24,54,85],"Durance of Hate Level 1":[25,55,83],"Durance of Hate Level 2":[25,55,83],"Durance of Hate Level 3":[25,55,83],"Outer Steppes":[26,56,82],"Plains of Despair":[26,56,83],"City of the Damned":[27,57,84],"River of Flame":[27,57,85],"Chaos Sanctum":[28,58,85],"Bloody Foothills":[24,58,80],"Rigid Highlands":[25,59,81],"Arreat Plateau":[26,60,81],"Crystalized Cavern Level 1":[29,61,82],"Cellar of Pity":[29,61,83],"Crystalized Cavern Level 2":[29,61,83],"Echo Chamber":[29,61,85],"Tundra Wastelands":[27,60,81],"Glacial Caves Level 1":[29,62,82],"Glacial Caves Level 2":[29,62,85],"Rocky Summit":[37,68,87],"Nihlathaks Temple":[32,63,83],"Halls of Anguish":[33,63,83],"Halls of Death's Calling":[34,64,84],"Halls of Vaught":[36,64,84],"Hell1":[39,60,85],"Hell2":[39,61,85],"Hell3":[39,62,85],"The Worldstone Keep Level 1":[39,65,85],"The Worldstone Keep Level 2":[40,65,85],"The Worldstone Keep Level 3":[42,66,85],"Throne of Destruction":[43,66,85],"The Worldstone Chamber":[43,66,85],"Pandemonium Run 1":[50,75,83],"Pandemonium Run 2":[50,75,83],"Pandemonium Run 3":[50,75,83],"ColossalSummit":[37,68,87],"Chaos Sanctuary":[28,58,85],"Frigid Highlands":[25,59,81],"Crystalline Passage":[29,61,82],"Frozen River":[29,61,83],"Glacial Trail":[29,62,82],"Drifter Cavern":[29,62,85],"Frozen Tundra":[27,60,81],"Ancients' Way":[29,61,83],"Icy Cellar":[29,62,85],"Arreat Summit":[37,68,87],"Nihlathak's Temple":[32,63,83],"Halls of Pain":[34,64,84],"Abaddon":[39,60,85],"Pit of Acheron":[39,61,85],"Infernal Pit":[39,62,85],"Worldstone Keep Level 1":[39,65,85],"Worldstone Keep Level 2":[40,65,85],"Worldstone Keep Level 3":[42,66,85],"Tal Rasha's Chamber":[17,49,80],"Arachnid Lair":[21,50,79]};
function zoneAreaLevel(zname, diff){
  const arr = ZONE_ALVL[zname];
  if(!arr) return 0;
  const idx = diff === "h" ? 2 : (diff === "nm" ? 1 : 0);
  return Number(arr[idx]) || 0;
}
const WP_FALLBACK_ALVL = {a1n:1,a2n:13,a3n:21,a4n:26,a5n:30,a1nm:36,a2nm:43,a3nm:49,a4nm:56,a5nm:58,a1h:67,a2h:75,a3h:79,a4h:82,a5h:80};
function visitLevelDelta(pt, s){
  const alvl = zoneAreaLevel(pt.zone, wpDiff(pt.wp || s.end_wp));
  const clvl = Number(pt.lvl || s.end_level || 0);
  if(!alvl || !clvl) return { alvl: 0, clvl, delta: 0, known: false };
  return { alvl, clvl, delta: clvl - alvl, known: true };
}
const LEVEL_BAND_WIDTH = 10;
function matchesLevelBand(ld, band){
  if(band === "all") return true;
  if(!ld.known) return band === "within";
  if(band === "within") return Math.abs(ld.delta) <= LEVEL_BAND_WIDTH;
  if(band === "above") return ld.delta > LEVEL_BAND_WIDTH;
  if(band === "below") return ld.delta < -LEVEL_BAND_WIDTH;
  return true;
}
function sessionMatchesLevelBand(s, band){
  if(band === "all") return true;
  const fieldPts = (s.timeline || []).filter(pt => pt.zone && !TOWN_SET.has(pt.zone));
  if(fieldPts.length){
    return fieldPts.some(pt => matchesLevelBand(visitLevelDelta(pt, s), band));
  }
  const wpKey = String(s.end_wp || "a1n").toLowerCase();
  const alvl = WP_FALLBACK_ALVL[wpKey] || 0;
  const clvl = Number(s.end_level || s.start_level || 0);
  if(!alvl || !clvl) return band === "within";
  return matchesLevelBand({ alvl, clvl, delta: clvl - alvl, known: true }, band);
}

function esc(s){return String(s??"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");}
function fmtDur(sec){sec=Math.round(Number(sec)||0);const h=Math.floor(sec/3600),m=Math.floor((sec%3600)/60),s=sec%60;return h>0?h+"h "+m+"m":(m>0?m+"m "+s+"s":s+"s");}
function wpDiff(wp){wp=String(wp||"").toLowerCase();if(wp.endsWith("nm"))return "nm";if(wp.endsWith("h"))return "h";return "n";}
function median(arr){if(!arr.length)return 0;const a=[...arr].sort((x,y)=>x-y);const m=Math.floor(a.length/2);return a.length%2?a[m]:(a[m-1]+a[m])/2;}
function avg(arr){return arr.length?arr.reduce((a,b)=>a+b,0)/arr.length:0;}
function isTransitVisit(pt){return Boolean(pt && pt.hp && pt.mp && pt.hp[0]===100 && pt.mp[0]===100 && !pt.zdeaths);}
function computeSessionTimeSplit(s){
  const tl = s.timeline || [];
  let combatSec = 0, transitSec = 0, townSec = 0, combatVisits = 0, transitVisits = 0;
  for(let i=0;i<tl.length;i++){
    const pt = tl[i];
    if(pt.hp && pt.zone && !TOWN_SET.has(pt.zone)){
      const sec = Math.max(0, Number(pt.sec)||0);
      if(isTransitVisit(pt)){ transitSec += sec; transitVisits++; }
      else { combatSec += sec; combatVisits++; }
    } else if(pt.zone && TOWN_SET.has(pt.zone) && i + 1 < tl.length){
      const dt = Number(tl[i+1].t) - Number(pt.t);
      if(dt > 0 && dt < 3600) townSec += dt;
    }
  }
  const tracked = combatSec + transitSec + townSec;
  return {
    combatSec, transitSec, townSec, tracked, combatVisits, transitVisits,
    combatPct: tracked ? Math.round(combatSec * 100 / tracked) : 0,
    transitPct: tracked ? Math.round(transitSec * 100 / tracked) : 0,
    townPct: tracked ? Math.round(townSec * 100 / tracked) : 0,
  };
}

function setTab(t){
  CURRENT_TAB=t;
  ["zones","sessions","classes"].forEach(k=>{
    document.getElementById("t-"+k).classList.toggle("active",k===t);
    document.getElementById("view-"+k).style.display=(k===t)?"block":"none";
  });
}

function renderPoolBar(arr, sec){
  if(!arr||arr.length<4) return '<span style="color:var(--muted)">—</span>';
  const [b0,b1,b2,b3,d50=0,d25=0]=arr;
  const mins = Math.max(sec/60, 0.25);
  const r50 = (d50/mins).toFixed(1), r25 = (d25/mins).toFixed(1);
  return \`<div class="bar" title="75-100%: \${b0}% | 50-74%: \${b1}% | 25-49%: \${b2}% | <25%: \${b3}%">
    <div class="b0" style="width:\${b0}%"></div><div class="b1" style="width:\${b1}%"></div>
    <div class="b2" style="width:\${b2}%"></div><div class="b3" style="width:\${b3}%"></div>
  </div><div class="dips">&lt;50: \${r50}/m &middot; &lt;25: \${r25}/m</div>\`;
}

function feedbackPill(r){
  if(r==="challenging_rewarding") return '<span class="pill p-ok">Challenging &amp; Rewarding</span>';
  if(r==="too_brutal") return '<span class="pill p-bad">Too Brutal</span>';
  if(r==="too_easy") return '<span class="pill p-warn">Too Easy</span>';
  return '<span class="pill" style="color:var(--muted)">No Rating</span>';
}

function diagnoseZone(role, hp, mp, dpm25, zdeathsPerVisit){
  const lowHp = (hp[2]||0) + (hp[3]||0);
  const highHp = hp[0]||0;
  const critMp = mp[3]||0;
  if(highHp >= 85 && zdeathsPerVisit >= 0.25) return '<span class="pill p-warn">One-Shot Risk</span>';
  if(role === "Breather" && (lowHp >= 25 || zdeathsPerVisit >= 0.25)) return '<span class="pill p-bad">Too Spiky (Breather)</span>';
  if(zdeathsPerVisit >= 0.5) return '<span class="pill p-bad">High Lethality</span>';
  if(critMp >= 40) return '<span class="pill p-blue">Mana Starved</span>';
  if(role === "Climax" && highHp >= 90 && zdeathsPerVisit === 0) return '<span class="pill p-warn">Too Soft (Climax)</span>';
  return '<span class="pill p-ok">On Target</span>';
}

function renderCalibrationScatter(zoneRows, baselineMode, latestVer){
  const pts = zoneRows.filter(z => z.hasCombat && z.medIdx != null && z.medStrain != null);
  const modeTxt = baselineMode === "latest"
    ? \`Latest Index (\${esc(latestVer || "none")})\`
    : "Matched Session Version";
  if(!pts.length){
    const hint = latestVer
      ? "No combat zone visits match a stored Difficulty Index snapshot under the current filters."
      : "No Difficulty Index snapshots uploaded yet. Run <code>./bin/d2r-zone-difficulty --upload --version 1.1.0-dev</code> (or publish a release) to populate.";
    return \`<div class="card"><h2>Difficulty Index Calibration (Predicted Idx vs. Observed Strain S)</h2>
      <div style="font-size:12px;color:var(--muted);">Baseline: <b>\${modeTxt}</b> &middot; \${hint}</div></div>\`;
  }
  const W = 520, H = 260, padL = 42, padR = 16, padT = 14, padB = 30;
  const pw = W - padL - padR, ph = H - padT - padB;
  const sx = (v) => padL + Math.max(0, Math.min(1, v)) * pw;
  const sy = (v) => padT + (1 - Math.max(0, Math.min(1, v))) * ph;
  // Shaded calibration corridor: 0.75 * x <= y <= 1.25 * x (clamped to [0,1])
  const polyPts = [
    [0,0],[0.8,1],[1,1],[1,0.75],[0,0]
  ].map(([x,y]) => \`\${sx(x).toFixed(1)},\${sy(y).toFixed(1)}\`).join(" ");
  let grid = "";
  for(const t of [0.25, 0.5, 0.75, 1.0]){
    const gx = sx(t).toFixed(1), gy = sy(t).toFixed(1);
    grid += \`<line x1="\${gx}" y1="\${padT}" x2="\${gx}" y2="\${padT+ph}" stroke="#272017" stroke-width="1"/>\`;
    grid += \`<line x1="\${padL}" y1="\${gy}" x2="\${padL+pw}" y2="\${gy}" stroke="#272017" stroke-width="1"/>\`;
    grid += \`<text x="\${gx}" y="\${H-10}" fill="#9a8e7a" font-size="10" text-anchor="middle">\${t.toFixed(2)}</text>\`;
    grid += \`<text x="\${padL-6}" y="\${Number(gy)+3}" fill="#9a8e7a" font-size="10" text-anchor="end">\${t.toFixed(2)}</text>\`;
  }
  const dots = pts.map(z => {
    const cx = sx(z.medIdx).toFixed(1), cy = sy(z.medStrain).toFixed(1);
    const r = Math.min(8, 3.8 + Math.sqrt(z.players));
    const fill = z.medEng == null ? "#9a8e7a" : (z.medEng >= 0.45 ? "#4caf6e" : (z.medEng >= 0.25 ? "#d9a93c" : "#4a90d9"));
    const stroke = (z.anyOneShot || z.anyCollapse) ? "#d94c4c" : "#120f0c";
    const sw = (z.anyOneShot || z.anyCollapse) ? 2 : 1;
    const ratioStr = z.calibR != null ? z.calibR.toFixed(2) : "—";
    const tip = \`\${z.name} | Idx=\${z.medIdx.toFixed(2)} | Strain=\${z.medStrain.toFixed(2)} | R=\${ratioStr} | \${z.flow.label}\${z.idxVer ? " (v"+z.idxVer+")" : ""}\`;
    return \`<circle cx="\${cx}" cy="\${cy}" r="\${r.toFixed(1)}" fill="\${fill}" stroke="\${stroke}" stroke-width="\${sw}" opacity="0.9"><title>\${esc(tip)}</title></circle>\`;
  }).join("");
  const ratios = pts.filter(z => z.calibR != null).map(z => z.calibR);
  const medR = ratios.length ? median(ratios) : null;
  const inBand = ratios.filter(r => r >= 0.75 && r <= 1.25).length;
  const hotZones = pts.filter(z => z.calibR != null && z.calibR > 1.25).sort((a,b)=>b.calibR - a.calibR).slice(0,3);
  const coldZones = pts.filter(z => z.calibR != null && z.calibR < 0.75).sort((a,b)=>a.calibR - b.calibR).slice(0,3);
  return \`<div class="card">
    <h2>Difficulty Index Calibration &mdash; Predicted Idx vs. Observed Strain (S)</h2>
    <div class="scatter-wrap">
      <svg class="scatter-svg" viewBox="0 0 \${W} \${H}" width="\${W}" height="\${H}" role="img" aria-label="Predicted Difficulty Index vs Observed Strain">
        \${grid}
        <polygon points="\${polyPts}" fill="rgba(76,175,110,0.12)" />
        <line x1="\${sx(0)}" y1="\${sy(0)}" x2="\${sx(1)}" y2="\${sy(1)}" stroke="#4caf6e" stroke-dasharray="4,4" stroke-width="1" opacity="0.65"/>
        <line x1="\${padL}" y1="\${sy(0.25)}" x2="\${padL+pw}" y2="\${sy(0.25)}" stroke="#3a2f21" stroke-dasharray="2,3" stroke-width="1"/>
        <line x1="\${padL}" y1="\${sy(0.72)}" x2="\${padL+pw}" y2="\${sy(0.72)}" stroke="#6b2d2d" stroke-dasharray="2,3" stroke-width="1"/>
        <text x="\${padL+pw/2}" y="\${H-1}" fill="#9a8e7a" font-size="10" text-anchor="middle">Predicted Difficulty Index (0–1)</text>
        <text x="11" y="\${padT+ph/2}" fill="#9a8e7a" font-size="10" text-anchor="middle" transform="rotate(-90 11 \${padT+ph/2})">Observed Strain S (0–1)</text>
        \${dots}
      </svg>
      <div class="scatter-meta">
        <div><b>Baseline:</b> \${modeTxt} &middot; <b>\${pts.length}</b> calibrated zones</div>
        <div><b>Corridor (0.75&le;R&le;1.25):</b> \${inBand}/\${ratios.length} zones &middot; Median R = <b>\${medR != null ? medR.toFixed(2) : "—"}</b></div>
        <div style="margin-top:6px;">
          <span style="color:var(--g)">&#9679;</span> High Engagement (&ge;0.45) &nbsp;
          <span style="color:var(--y)">&#9679;</span> Mid Engagement &nbsp;
          <span style="color:var(--b)">&#9679;</span> Low Engagement &nbsp;
          <span style="color:var(--r)">&#9675;</span> Collapse / One-Shot
        </div>
        \${hotZones.length ? \`<div style="margin-top:6px;"><b style="color:var(--r)">Harder than predicted (R&gt;1.25):</b> \${hotZones.map(z=>\`\${esc(z.name)} (\${z.calibR.toFixed(2)})\`).join(", ")}</div>\` : ""}
        \${coldZones.length ? \`<div><b style="color:var(--b)">Softer than predicted (R&lt;0.75):</b> \${coldZones.map(z=>\`\${esc(z.name)} (\${z.calibR.toFixed(2)})\`).join(", ")}</div>\` : ""}
      </div>
    </div>
  </div>\`;
}

function getFilteredSessions(){
  const diff = document.getElementById("f-diff").value;
  const cls = document.getElementById("f-cls").value;
  const exp = document.getElementById("f-exp").value;
  const minSec = Number(document.getElementById("f-minsec").value || 0);
  const band = document.getElementById("f-lvlband").value || "within";
  return RAW_SESSIONS.filter(s => {
    const isDev = String(s.mod_version||"").endsWith("-dev");
    if(BUILD_CHANNEL === "release" && isDev) return false;
    if(BUILD_CHANNEL === "dev" && !isDev) return false;
    if(exp !== "all" && (s.expedition_mode ? "1" : "0") !== exp) return false;
    if(s.session_seconds < minSec) return false;
    if(cls !== "all"){
      const hasCls = s.char_class === cls || (s.timeline||[]).some(pt => pt.cls === cls);
      if(!hasCls) return false;
    }
    if(diff !== "all"){
      const hasDiff = wpDiff(s.end_wp) === diff || (s.timeline||[]).some(pt => wpDiff(pt.wp) === diff);
      if(!hasDiff) return false;
    }
    if(!sessionMatchesLevelBand(s, band)) return false;
    return true;
  });
}

function renderAll(){
  const sessions = getFilteredSessions();
  const diffFilter = document.getElementById("f-diff").value;
  const clsFilter = document.getElementById("f-cls").value;

  // 1. KPIs
  const installs = new Set(sessions.map(s => s.install_tag));
  const totSec = sessions.reduce((a,s)=>a+(s.session_seconds||0), 0);
  const totDeaths = sessions.reduce((a,s)=>a+(s.session_deaths||0), 0);
  const dph = totSec > 60 ? (totDeaths / (totSec/3600)).toFixed(1) : "0.0";
  const fb = { easy:0, good:0, brutal:0 };
  let aggCombat = 0, aggTransit = 0, aggTown = 0;
  sessions.forEach(s => {
    if(s.feedback_rating==="too_easy") fb.easy++;
    else if(s.feedback_rating==="challenging_rewarding") fb.good++;
    else if(s.feedback_rating==="too_brutal") fb.brutal++;
    const sp = computeSessionTimeSplit(s);
    aggCombat += sp.combatSec;
    aggTransit += sp.transitSec;
    aggTown += sp.townSec;
  });
  const aggTracked = aggCombat + aggTransit + aggTown;
  const pctC = aggTracked ? Math.round(aggCombat * 100 / aggTracked) : 0;
  const pctTr = aggTracked ? Math.round(aggTransit * 100 / aggTracked) : 0;
  const pctTw = aggTracked ? Math.max(0, 100 - pctC - pctTr) : 0;
  document.getElementById("kpis").innerHTML = \`
    <div class="kpi"><div class="lbl">Unique Players</div><div class="val">\${installs.size}</div><div class="sub">\${sessions.length} sessions</div></div>
    <div class="kpi"><div class="lbl">Total Playtime</div><div class="val">\${fmtDur(totSec)}</div><div class="sub">Avg \${fmtDur(sessions.length?totSec/sessions.length:0)}/sess</div></div>
    <div class="kpi"><div class="lbl">Field vs Transit vs Town</div>
      <div class="val" style="font-size:14px;margin-top:4px;">
        <span style="color:var(--g)">\${pctC}% Combat</span> &middot;
        <span style="color:var(--y)">\${pctTr}% Transit</span> &middot;
        <span style="color:#9eb3c8">\${pctTw}% Town</span>
      </div>
      <div class="bar" style="width:100%;height:8px;margin-top:6px;">
        <div style="background:var(--g);width:\${pctC}%"></div>
        <div style="background:var(--y);width:\${pctTr}%"></div>
        <div style="background:#5a7086;width:\${pctTw}%"></div>
      </div>
      <div class="sub" style="margin-top:4px;">\${fmtDur(aggCombat)} &middot; \${fmtDur(aggTransit)} &middot; \${fmtDur(aggTown)}</div>
    </div>
    <div class="kpi"><div class="lbl">Deaths</div><div class="val">\${totDeaths}</div><div class="sub">\${dph} deaths / hr</div></div>
    <div class="kpi"><div class="lbl">Feedback Split</div><div class="val" style="font-size:15px;margin-top:6px;">
      <span style="color:var(--y)">\${fb.easy} Easy</span> &middot;
      <span style="color:var(--g)">\${fb.good} Great</span> &middot;
      <span style="color:var(--r)">\${fb.brutal} Brutal</span>
    </div><div class="sub">\${fb.easy+fb.good+fb.brutal} rated sessions</div></div>\`;

  // 2. Zone Heatmap (per-install median aggregation; combat stats kept clean, transit & level band tracked explicitly)
  const lvlBand = document.getElementById("f-lvlband").value || "within";
  const idxBase = document.getElementById("f-idxbase").value || "matched";
  const bandLabel = lvlBand === "within" ? "&plusmn;10 (Within Band)" : (lvlBand === "above" ? "&gt;+10 (Above Band)" : (lvlBand === "below" ? "&lt;-10 (Below Band)" : "All Levels"));
  let totalOutOfBand = 0;
  const zoneBuckets = {}; // zoneName -> { combatByInst: {}, transitVisits: 0, transitSec: 0, allInsts: Set }
  for(const s of sessions){
    for(const pt of (s.timeline || [])){
      if(!pt.zone || TOWN_SET.has(pt.zone) || !pt.hp) continue;
      const ptCls = pt.cls || s.char_class || "unknown";
      const ptDiff = wpDiff(pt.wp || s.end_wp);
      if(clsFilter !== "all" && ptCls !== clsFilter) continue;
      if(diffFilter !== "all" && ptDiff !== diffFilter) continue;
      const ld = visitLevelDelta(pt, s);
      if(!matchesLevelBand(ld, lvlBand)){
        totalOutOfBand += 1;
        continue;
      }
      if(!zoneBuckets[pt.zone]) zoneBuckets[pt.zone] = { combatByInst: {}, transitVisits: 0, transitSec: 0, allInsts: new Set() };
      zoneBuckets[pt.zone].allInsts.add(s.install_tag);
      if(isTransitVisit(pt)){
        zoneBuckets[pt.zone].transitVisits += 1;
        zoneBuckets[pt.zone].transitSec += Math.max(0, Number(pt.sec)||0);
      } else {
        if(!zoneBuckets[pt.zone].combatByInst[s.install_tag]) zoneBuckets[pt.zone].combatByInst[s.install_tag] = [];
        const stInfo = computeVisitStrain(pt, s);
        const engVal = computeEngagement(pt.es, pt.sw, ld.alvl, ptDiff);
        const idxInfo = lookupZoneDiff(DIFF_INDEX, LATEST_DIFF_VERSION, pt.zone, ptDiff, s.mod_version, idxBase);
        zoneBuckets[pt.zone].combatByInst[s.install_tag].push({ pt, stInfo, engVal, idxInfo });
      }
    }
  }
  const zoneRows = Object.keys(zoneBuckets).map(zname => {
    const meta = ZONE_LOOKUP[zname] || { act: 9, name: zname, role: "Standard", idx: 999 };
    const bkt = zoneBuckets[zname];
    const byInst = bkt.combatByInst;
    const instTags = Object.keys(byInst);
    let combatVisits = 0;
    const perInstSec = [], perInstDeaths = [], perInstEs = [], perInstSw = [];
    const perInstStrain = [], perInstEng = [], perInstIdx = [];
    const perInstHp = [[],[],[],[],[],[]], perInstMp = [[],[],[],[],[],[]], perInstSt = [[],[],[],[],[],[]];
    let anyCollapse = false, anyAuraStarved = false, anyOneShot = false;
    let sampleIdxInfo = null;
    for(const tag of instTags){
      const vs = byInst[tag];
      combatVisits += vs.length;
      perInstSec.push(avg(vs.map(x => Number(x.pt.sec)||0)));
      perInstDeaths.push(avg(vs.map(x => Number(x.pt.zdeaths)||0)));
      perInstStrain.push(avg(vs.map(x => x.stInfo.strain)));
      if(vs.some(x => x.stInfo.collapse)) anyCollapse = true;
      if(vs.some(x => x.stInfo.auraStarved)) anyAuraStarved = true;
      if(vs.some(x => x.stInfo.oneShot)) anyOneShot = true;
      const esVs = vs.filter(x => x.pt.es != null);
      if(esVs.length){
        perInstEs.push(avg(esVs.map(x => Number(x.pt.es)||0)));
        perInstSw.push(avg(esVs.map(x => Number(x.pt.sw)||0)));
      }
      const engVs = vs.filter(x => x.engVal != null);
      if(engVs.length) perInstEng.push(avg(engVs.map(x => x.engVal)));
      const idxVs = vs.filter(x => x.idxInfo != null);
      if(idxVs.length){
        perInstIdx.push(avg(idxVs.map(x => Number(x.idxInfo.idx)||0)));
        if(!sampleIdxInfo) sampleIdxInfo = idxVs[0].idxInfo;
      }
      for(let i=0;i<6;i++){
        perInstHp[i].push(avg(vs.map(x => Number((x.pt.hp||[])[i])||0)));
        perInstMp[i].push(avg(vs.map(x => Number((x.pt.mp||[])[i])||0)));
        perInstSt[i].push(avg(vs.map(x => Number((x.pt.st||[])[i])||0)));
      }
    }
    const hasCombat = combatVisits > 0;
    const medSec = hasCombat ? Math.round(median(perInstSec)) : 0;
    const medDeaths = hasCombat ? median(perInstDeaths) : 0;
    const medHp = hasCombat ? perInstHp.map(a => Math.round(median(a))) : null;
    const medMp = hasCombat ? perInstMp.map(a => Math.round(median(a))) : null;
    const medSt = hasCombat ? perInstSt.map(a => Math.round(median(a))) : null;
    const medEs = perInstEs.length ? median(perInstEs) : null;
    const medSw = perInstSw.length ? Math.round(median(perInstSw)) : null;
    const medStrain = perInstStrain.length ? median(perInstStrain) : null;
    const medEng = perInstEng.length ? median(perInstEng) : null;
    const medIdx = perInstIdx.length ? median(perInstIdx) : null;
    const calibR = (medStrain != null && medIdx != null && medIdx >= 0.05) ? (medStrain / medIdx) : null;
    const flow = hasCombat
      ? classifyFlowQuadrant(medStrain, medEng, meta.role, { oneShot: anyOneShot, collapse: anyCollapse, auraStarved: anyAuraStarved })
      : { label: "Transit Only", cls: "" };
    return {
      ...meta,
      players: bkt.allInsts.size,
      combatVisits,
      transitVisits: bkt.transitVisits,
      transitSec: bkt.transitSec,
      hasCombat, medSec, medDeaths, medHp, medMp, medSt, medEs, medSw,
      medStrain, medEng, medIdx, calibR, flow,
      anyCollapse, anyAuraStarved, anyOneShot,
      idxVer: sampleIdxInfo ? sampleIdxInfo.version : null,
      idxPillars: sampleIdxInfo || null,
    };
  }).sort((a,b) => a.act - b.act || a.idx - b.idx);

  // Append 6th KPI card: Model Calibration (median R = S / Idx + % Tactical Flow)
  const calRatios = zoneRows.filter(z => z.calibR != null).map(z => z.calibR);
  const medCalR = calRatios.length ? median(calRatios) : null;
  const combatZones = zoneRows.filter(z => z.hasCombat);
  const flowZones = combatZones.filter(z => z.flow && (z.flow.label === "Tactical Flow" || z.flow.label === "Breather" || z.flow.label === "On Target")).length;
  const pctFlow = combatZones.length ? Math.round(flowZones * 100 / combatZones.length) : 0;
  const calColor = medCalR == null ? "var(--muted)" : ((medCalR >= 0.75 && medCalR <= 1.25) ? "var(--g)" : ((medCalR >= 0.50 && medCalR <= 1.60) ? "var(--y)" : "var(--r)"));
  document.getElementById("kpis").insertAdjacentHTML("beforeend", \`
    <div class="kpi"><div class="lbl">Model Calibration (S/Idx)</div>
      <div class="val" style="color:\${calColor}">\${medCalR != null ? medCalR.toFixed(2) : "—"}</div>
      <div class="sub">\${calRatios.length ? \`\${pctFlow}% in flow &middot; \${calRatios.length} zones\` : (LATEST_DIFF_VERSION ? \`Snapshot v\${esc(LATEST_DIFF_VERSION)}\` : "No index snapshot")}</div>
    </div>\`);

  let zHtml = renderCalibrationScatter(zoneRows, idxBase, LATEST_DIFF_VERSION);
  zHtml += \`<div class="card">
    <div class="legend">
      <span><span class="dot b0"></span>75–100%</span>
      <span><span class="dot b1"></span>50–74%</span>
      <span><span class="dot b2"></span>25–49%</span>
      <span><span class="dot b3"></span>&lt;25% (Critical)</span>
      <span style="margin-left:auto;">Band: \${bandLabel}\${totalOutOfBand ? \` (\${totalOutOfBand} other visits hidden)\` : ""} &middot; Excludes zero-combat Transit</span>
    </div>\`;
  if(!zoneRows.length){
    zHtml += '<div class="empty">No field zone-visit resource telemetry matches the current filters yet. (Try switching to <b>--dev Only</b> to preview your own dev sessions!)</div>';
  } else {
    zHtml += '<table><thead><tr><th>Zone</th><th>Role</th><th>Combat</th><th>Transit</th><th>Med Combat</th><th>Deaths/V</th><th>Health</th><th>Mana</th><th>Stamina</th><th>Pred Idx</th><th>Strain (S)</th><th>Calib (R)</th><th>Flow (2<sup>H</sup>)</th><th>Flow / Signal</th></tr></thead><tbody>';
    let curAct = -1;
    for(const z of zoneRows){
      if(z.act !== curAct){
        curAct = z.act;
        zHtml += \`<tr class="act-hdr"><td colspan="14">\${curAct <= 5 ? "Act " + curAct : "Other Zones"}</td></tr>\`;
      }
      const trCell = z.transitVisits
        ? \`<span style="color:var(--y)">\${z.transitVisits}v</span> <span style="color:var(--muted)">(\${fmtDur(z.transitSec)})</span>\`
        : '<span style="color:var(--muted)">—</span>';
      const sigCell = z.hasCombat
        ? \`<span class="pill \${z.flow.cls}">\${esc(z.flow.label)}</span>\`
        : '<span class="pill" style="color:var(--y)">Transit Only</span>';
      const idxTip = z.idxPillars
        ? \`v\${z.idxVer} | HP:\${Number(z.idxPillars.hp||0).toFixed(2)} Dmg:\${Number(z.idxPillars.dmg||0).toFixed(2)} Pres:\${Number(z.idxPillars.pres||0).toFixed(2)} Dens:\${Number(z.idxPillars.dens||0).toFixed(2)}\${z.idxPillars.tags ? " | " + z.idxPillars.tags : ""}\`
        : "";
      const idxCell = z.medIdx != null
        ? \`<span title="\${esc(idxTip)}" style="font-weight:600;color:var(--gold)">\${z.medIdx.toFixed(2)}</span>\`
        : '<span style="color:var(--muted)">—</span>';
      const strainColor = z.medStrain == null ? "var(--muted)" : (z.medStrain > 0.72 ? "var(--r)" : (z.medStrain >= 0.45 ? "var(--y)" : "var(--g)"));
      const strainCell = z.medStrain != null
        ? \`<span style="font-weight:600;color:\${strainColor}">\${z.medStrain.toFixed(2)}</span>\`
        : '<span style="color:var(--muted)">—</span>';
      const rColor = z.calibR == null ? "var(--muted)" : ((z.calibR >= 0.75 && z.calibR <= 1.25) ? "var(--g)" : ((z.calibR >= 0.50 && z.calibR <= 1.60) ? "var(--y)" : "var(--r)"));
      const rCell = z.calibR != null
        ? \`<span style="font-weight:700;color:\${rColor}">\${z.calibR.toFixed(2)}</span>\`
        : '<span style="color:var(--muted)">—</span>';
      zHtml += \`<tr>
        <td><b>\${esc(z.name)}</b></td>
        <td class="role">\${esc(z.role)}</td>
        <td><b>\${z.players}</b>p / \${z.combatVisits}v</td>
        <td>\${trCell}</td>
        <td>\${z.hasCombat ? fmtDur(z.medSec) : "—"}</td>
        <td style="color:\${z.medDeaths>0?'var(--r)':'var(--muted)'}">\${z.hasCombat ? z.medDeaths.toFixed(2) : "—"}</td>
        <td>\${z.hasCombat ? renderPoolBar(z.medHp, z.medSec) : '<span style="color:var(--muted)">—</span>'}</td>
        <td>\${z.hasCombat ? renderPoolBar(z.medMp, z.medSec) : '<span style="color:var(--muted)">—</span>'}</td>
        <td>\${z.hasCombat ? renderPoolBar(z.medSt, z.medSec) : '<span style="color:var(--muted)">—</span>'}</td>
        <td>\${idxCell}</td>
        <td>\${strainCell}</td>
        <td>\${rCell}</td>
        <td>\${z.medEs != null ? \`<span style="color:\${z.medEs>=2.2?'var(--g)':(z.medEs>=1.5?'var(--y)':'var(--r)')};font-weight:600">\${z.medEs.toFixed(2)}</span> <span style="color:var(--muted);font-size:10.5px;">(\${z.medSw}%)</span>\` : '<span style="color:var(--muted)">—</span>'}</td>
        <td>\${sigCell}</td>
      </tr>\`;
    }
    zHtml += '</tbody></table>';
  }
  zHtml += '</div>';
  document.getElementById("view-zones").innerHTML = zHtml;

  // 3. Sessions & Feedback Feed
  let sHtml = '<div class="card"><h2>Recent Sessions &amp; Player Feedback (Click to Expand Timeline)</h2>';
  if(!sessions.length){
    sHtml += '<div class="empty">No sessions match current filters.</div>';
  } else {
    sessions.slice(0, 80).forEach((s, i) => {
      const zstats = (s.timeline||[]).filter(pt => pt.hp);
      const sp = computeSessionTimeSplit(s);
      const tlRows = (s.timeline||[]).map(pt => {
        if(pt.hp){
          const trTag = isTransitVisit(pt) ? ' <span class="pill" style="color:var(--y)">Transit</span>' : '';
          const ld = visitLevelDelta(pt, s);
          const oobTag = (ld.known && !matchesLevelBand(ld, "within"))
            ? \` <span class="pill" style="color:var(--muted)" title="Char Lvl \${ld.clvl} vs Zone alvl \${ld.alvl}">Lvl \${ld.clvl} vs \${ld.alvl} (\${ld.delta>0?'+':''}\${ld.delta})</span>\`
            : '';
          let skCell = '<span style="color:var(--muted)">—</span>';
          if(pt.sk && Object.keys(pt.sk).length){
            const pairs = Object.entries(pt.sk).sort((a,b)=>b[1]-a[1]).slice(0,4).map(([k,v])=>\`\${esc(k)}:\${v}\`).join(", ");
            const esVal = pt.es != null ? Number(pt.es).toFixed(2) : "?";
            const swVal = pt.sw != null ? \`\${pt.sw}%\` : "?";
            const esColor = Number(pt.es||0) >= 2.2 ? 'var(--g)' : (Number(pt.es||0) >= 1.5 ? 'var(--y)' : 'var(--r)');
            skCell = \`<span style="color:\${esColor};font-weight:600">2<sup>H</sup>=\${esVal}</span> <span style="color:var(--muted)">sw=\${swVal}</span><div style="font-size:10.5px;color:var(--muted)">\${pairs}</div>\`;
          }
          return \`<tr>
            <td>\${pt.t}s</td><td><b>\${esc(pt.cls||s.char_class||"")}</b></td>
            <td><b>\${esc(pt.zone)}</b> (\${pt.sec}s)\${trTag}\${oobTag}</td><td>\${esc(pt.wp||"")}</td>
            <td style="color:\${pt.zdeaths?'var(--r)':'var(--muted)'}">\${pt.zdeaths||0}</td>
            <td>\${renderPoolBar(pt.hp, pt.sec||1)}</td>
            <td>\${renderPoolBar(pt.mp, pt.sec||1)}</td>
            <td>\${renderPoolBar(pt.st, pt.sec||1)}</td>
            <td>\${skCell}</td>
          </tr>\`;
        }
        return \`<tr style="color:var(--muted)">
          <td>\${pt.t}s</td><td>\${esc(pt.cls||s.char_class||"")}</td>
          <td>\${esc(pt.zone||"(lobby)")}</td><td>\${esc(pt.wp||"")} &middot; Lvl \${pt.lvl} &middot; \${pt.gold}g</td>
          <td>\${pt.deaths||0}</td><td colspan="4" style="font-size:11px;">\${esc(pt.q||"")}</td>
        </tr>\`;
      }).join("");
      const splitBadge = sp.tracked > 0
        ? \`<span class="pill" title="Combat \${fmtDur(sp.combatSec)} | Transit \${fmtDur(sp.transitSec)} | Town \${fmtDur(sp.townSec)}"><span style="color:var(--g)">\${sp.combatPct}%</span> / <span style="color:var(--y)">\${sp.transitPct}%</span> / <span style="color:#9eb3c8">\${sp.townPct}%</span></span>\`
        : "";
      const skZones = zstats.filter(z => z.es != null);
      const avgEs = skZones.length ? (skZones.reduce((a,z)=>a+Number(z.es||0),0)/skZones.length).toFixed(2) : null;
      const avgSw = skZones.length ? Math.round(skZones.reduce((a,z)=>a+Number(z.sw||0),0)/skZones.length) : null;
      const skBadge = avgEs !== null
        ? \`<span class="pill" title="Avg Effective Skills (2^H) &amp; Skill Switch Rate across \${skZones.length} zones">2<sup>H</sup>=\${avgEs} &middot; sw=\${avgSw}%</span>\`
        : "";
      sHtml += \`<div class="sess" id="sess-\${i}">
        <div class="sess-head" onclick="document.getElementById('sess-\${i}').classList.toggle('open')">
          <div>
            <span class="pill" style="color:var(--gold)">#\${esc(s.install_tag)}</span>
            <b>\${esc((s.char_class||"?").toUpperCase())}</b> Lvl \${s.start_level??"?"}&rarr;\${s.end_level??"?"}
            <span class="pill">\${esc(s.mod_version||"?")}</span>
            <span class="pill">\${s.expedition_mode?"Expedition":"Standard"}</span>
            <span style="color:var(--muted);font-size:11.5px;margin-left:4px;">\${esc(s.build_summary||"")}</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <span>\${fmtDur(s.session_seconds)}</span>
            \${splitBadge}
            \${skBadge}
            <span style="color:\${s.session_deaths?'var(--r)':'var(--muted)'}">\${s.session_deaths} deaths</span>
            <span>\${zstats.length} zones</span>
            \${feedbackPill(s.feedback_rating)}
            <span style="color:var(--muted);font-size:11px;">\${esc((s.created_at||"").slice(0,16).replace("T"," "))}</span>
          </div>
        </div>
        <div class="sess-body">
          \${s.feedback_note ? \`<div class="note-box"><b>Player Note:</b> \${esc(s.feedback_note)}</div>\` : ""}
          \${tlRows ? \`<table><thead><tr><th>t</th><th>Cls</th><th>Zone</th><th>State</th><th>Deaths</th><th>HP</th><th>MP</th><th>Stam</th><th>Skills / Flow</th></tr></thead><tbody>\${tlRows}</tbody></table>\` : '<div style="color:var(--muted)">No timeline checkpoints recorded.</div>'}
        </div>
      </div>\`;
    });
  }
  sHtml += '</div>';
  document.getElementById("view-sessions").innerHTML = sHtml;

  // 4. Class Summary
  const byCls = {};
  for(const s of sessions){
    const c = s.char_class || "unknown";
    if(!byCls[c]) byCls[c] = { players:new Set(), sess:0, sec:0, deaths:0, maxLvl:0, easy:0, good:0, brutal:0 };
    const b = byCls[c];
    b.players.add(s.install_tag); b.sess++; b.sec += (s.session_seconds||0);
    b.deaths += (s.session_deaths||0); b.maxLvl = Math.max(b.maxLvl, Number(s.end_level)||0);
    if(s.feedback_rating==="too_easy") b.easy++;
    else if(s.feedback_rating==="challenging_rewarding") b.good++;
    else if(s.feedback_rating==="too_brutal") b.brutal++;
  }
  const cKeys = Object.keys(byCls).sort((a,b)=>byCls[b].sec - byCls[a].sec);
  let cHtml = '<div class="card"><h2>Class Overview</h2>';
  if(!cKeys.length){
    cHtml += '<div class="empty">No class data for current filters.</div>';
  } else {
    cHtml += '<table><thead><tr><th>Class</th><th>Players</th><th>Sessions</th><th>Playtime</th><th>Max Lvl</th><th>Deaths / hr</th><th>Feedback (Easy / Great / Brutal)</th></tr></thead><tbody>';
    for(const c of cKeys){
      const b = byCls[c];
      const cdph = b.sec > 60 ? (b.deaths / (b.sec/3600)).toFixed(1) : "0.0";
      cHtml += \`<tr><td><b>\${esc(c.toUpperCase())}</b></td><td>\${b.players.size}</td><td>\${b.sess}</td><td>\${fmtDur(b.sec)}</td><td>\${b.maxLvl}</td><td>\${cdph}</td><td>\${b.easy} / \${b.good} / \${b.brutal}</td></tr>\`;
    }
    cHtml += '</tbody></table>';
  }
  cHtml += '</div>';
  document.getElementById("view-classes").innerHTML = cHtml;
}

async function loadData(){
  const days = document.getElementById("f-days").value;
  document.getElementById("status-txt").textContent = "Loading...";
  try{
    const r = await fetch("/api/telemetry/analytics" + (days !== "0" ? ("?days=" + days) : ""));
    if(r.status === 401){ location.reload(); return; }
    const d = await r.json();
    RAW_SESSIONS = d.sessions || [];
    DIFF_INDEX = d.difficulty_index || {};
    LATEST_DIFF_VERSION = d.latest_diff_version || null;
    const snapTxt = LATEST_DIFF_VERSION ? (" · idx v" + LATEST_DIFF_VERSION) : "";
    document.getElementById("status-txt").textContent = RAW_SESSIONS.length + " sessions loaded" + snapTxt;
    renderAll();
  } catch(e){
    document.getElementById("status-txt").textContent = "Error: " + e;
  }
}
loadData();
</script>
</body>
</html>`;
}

export async function handleTelemetryAdmin(req, env, url, parts) {
  // POST /admin/telemetry/login
  if (parts.length === 3 && parts[0] === "admin" && parts[1] === "telemetry" && parts[2] === "login" && req.method === "POST") {
    const secret = String(env.TELEMETRY_ADMIN_KEY || "").trim();
    const form = await req.formData().catch(() => null);
    const key = form ? String(form.get("key") || "").trim() : "";
    if (!secret || !timingSafeEqualStr(key, secret)) {
      return adminHtml(renderLoginHtml("Invalid admin key."), 401);
    }
    return new Response(null, {
      status: 303,
      headers: {
        Location: "/admin/telemetry",
        "Set-Cookie": `${COOKIE_NAME}=${encodeURIComponent(key)}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=2592000`,
        "Cache-Control": "no-store",
      },
    });
  }

  // POST /admin/telemetry/logout
  if (parts.length === 3 && parts[0] === "admin" && parts[1] === "telemetry" && parts[2] === "logout" && req.method === "POST") {
    return new Response(null, {
      status: 303,
      headers: {
        Location: "/admin/telemetry",
        "Set-Cookie": `${COOKIE_NAME}=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0`,
        "Cache-Control": "no-store",
      },
    });
  }

  // GET /admin/telemetry
  if (parts.length === 2 && parts[0] === "admin" && parts[1] === "telemetry" && req.method === "GET") {
    if (!isAdminAuthorized(req, env)) {
      return adminHtml(renderLoginHtml(), 200);
    }
    return adminHtml(renderDashboardHtml(), 200);
  }

  // POST /api/telemetry/difficulty-index (protected — CI release upload or manual --upload)
  if (parts.length === 3 && parts[0] === "api" && parts[1] === "telemetry" && parts[2] === "difficulty-index" && req.method === "POST") {
    if (!isAdminAuthorized(req, env)) {
      return adminJson({ error: "unauthorized" }, 401);
    }
    const body = await req.json().catch(() => null);
    if (!body || typeof body !== "object") {
      return adminJson({ error: "invalid_json" }, 400);
    }
    const modVer = String(body.mod_version || "").trim().replace(/^v/i, "").slice(0, 32);
    const zones = Array.isArray(body.zones) ? body.zones : [];
    if (!modVer || !zones.length) {
      return adminJson({ error: "mod_version and non-empty zones[] required" }, 400);
    }
    const nowIso = new Date().toISOString().replace(/\.\d+Z$/, "Z");
    const genAt = String(body.generated_at || nowIso).slice(0, 40);
    const stmt = env.DB.prepare(
      `INSERT OR REPLACE INTO difficulty_index_snapshots (
        mod_version, diff, zone_name, act, alvl, idx,
        hp_score, dmg_score, pressure_score, density_score,
        pack_count, archetype_tags, generated_at, uploaded_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
    );
    const binds = [];
    for (const z of zones) {
      if (!z || !z.zone_name || !z.diff) continue;
      const diff = String(z.diff).toLowerCase();
      if (diff !== "n" && diff !== "nm" && diff !== "h") continue;
      binds.push(
        stmt.bind(
          modVer,
          diff,
          String(z.zone_name).slice(0, 80),
          Number(z.act || 0),
          Number(z.alvl || 0),
          Number(z.idx || 0),
          Number(z.hp_score || 0),
          Number(z.dmg_score || 0),
          Number(z.pressure_score || 0),
          Number(z.density_score || 0),
          Number(z.pack_count || 0),
          String(z.archetype_tags || "").slice(0, 120),
          genAt,
          nowIso
        )
      );
    }
    const CHUNK = 100;
    for (let i = 0; i < binds.length; i += CHUNK) {
      await env.DB.batch(binds.slice(i, i + CHUNK));
    }
    return adminJson({ ok: true, mod_version: modVer, count: binds.length });
  }

  // GET /api/telemetry/analytics (protected)
  if (parts.length === 3 && parts[0] === "api" && parts[1] === "telemetry" && parts[2] === "analytics" && req.method === "GET") {
    if (!isAdminAuthorized(req, env)) {
      return adminJson({ error: "unauthorized" }, 401);
    }
    const daysParam = parseInt(url.searchParams.get("days") || "", 10);
    let res;
    if (!Number.isNaN(daysParam) && daysParam > 0) {
      const cutoff = new Date(Date.now() - daysParam * 86400 * 1000).toISOString().replace(/\.\d+Z$/, "+00:00");
      res = await env.DB.prepare("SELECT * FROM telemetry_sessions WHERE created_at >= ? ORDER BY created_at DESC LIMIT 500").bind(cutoff).all();
    } else {
      res = await env.DB.prepare("SELECT * FROM telemetry_sessions ORDER BY created_at DESC LIMIT 500").all();
    }
    const sessions = (res.results || []).map((r) => {
      let tl = [];
      if (r.timeline_json) {
        try { tl = JSON.parse(r.timeline_json); } catch {}
      }
      return {
        id: r.id,
        install_tag: String(r.install_id || "").slice(0, 8),
        mode: r.mode,
        mod_version: r.mod_version,
        expedition_mode: Boolean(r.expedition_mode),
        atmosphere_addon: Boolean(r.atmosphere_addon),
        char_class: r.char_class,
        is_hardcore: Boolean(r.is_hardcore),
        start_level: r.start_level,
        end_level: r.end_level,
        start_gold: r.start_gold,
        end_gold: r.end_gold,
        start_wp: r.start_wp,
        end_wp: r.end_wp,
        quest_position: r.quest_position,
        quests_completed: r.quests_completed,
        has_died: Boolean(r.has_died),
        session_deaths: Number(r.session_deaths || 0),
        build_summary: r.build_summary,
        session_seconds: Number(r.session_seconds || 0),
        timeline: tl,
        feedback_rating: r.feedback_rating || null,
        feedback_note: r.feedback_note || null,
        created_at: r.created_at,
      };
    });

    // Load stored Difficulty Index snapshots (gracefully degrade if table not migrated yet)
    const difficulty_index = {};
    const verSet = new Set();
    try {
      const snapRes = await env.DB.prepare(
        `SELECT mod_version, diff, zone_name, act, alvl, idx,
                hp_score, dmg_score, pressure_score, density_score,
                pack_count, archetype_tags
         FROM difficulty_index_snapshots`
      ).all();
      for (const row of (snapRes.results || [])) {
        const ver = String(row.mod_version || "").trim();
        if (!ver || !row.zone_name || !row.diff) continue;
        verSet.add(ver);
        if (!difficulty_index[ver]) difficulty_index[ver] = {};
        if (!difficulty_index[ver][row.zone_name]) difficulty_index[ver][row.zone_name] = {};
        difficulty_index[ver][row.zone_name][row.diff] = {
          idx: Number(row.idx || 0),
          hp: Number(row.hp_score || 0),
          dmg: Number(row.dmg_score || 0),
          pres: Number(row.pressure_score || 0),
          dens: Number(row.density_score || 0),
          alvl: Number(row.alvl || 0),
          tags: row.archetype_tags || "",
        };
      }
    } catch {
      // Table may not exist yet before D1 migration
    }
    const diff_versions = [...verSet].sort(compareSemverDesc);
    const latest_diff_version = diff_versions.find((v) => !v.includes("-dev")) || diff_versions[0] || null;
    return adminJson({ sessions, difficulty_index, diff_versions, latest_diff_version });
  }

  return null;
}
