/**
 * Castalia Campaign Hub — Cloudflare Workers + D1 REST API
 * Mirrors castalia_hub/local_server.py (docs/systems/LAUNCHER_SPEC.md).
 */

import { handleTelemetryAdmin, isAdminAuthorized } from "./telemetry_admin.js";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
};

function jsonResp(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

async function sha256Hex(str) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(str));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function randHex(bytes = 16) {
  const arr = new Uint8Array(bytes);
  crypto.getRandomValues(arr);
  return [...arr].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function slugify(title) {
  const base = (title || "campaign").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || "campaign";
  return `${base}-${randHex(2)}`;
}

function bearerToken(req) {
  const h = req.headers.get("Authorization") || "";
  return h.startsWith("Bearer ") ? h.slice(7).trim() : null;
}

function sanitizeCampaign(row, includeLive, rsvps) {
  const { host_token_hash, ...rest } = row;
  if (!includeLive || rest.status !== "live") {
    rest.live_join_info = null;
    rest.live_password = null;
  }
  if (rest.status !== "live") {
    rest.live_difficulty = null;
  }
  if (rsvps) {
    rest.rsvps = rsvps;
    rest.confirmed_seats = rsvps.filter((r) => r.status === "confirmed").length;
  }
  return rest;
}

function sanitizeRsvp(row) {
  const { rsvp_token_hash, ...rest } = row;
  return rest;
}

function formatLiveLabel(camp, confirmed = 0) {
  if (camp.status === "live") {
    if (camp.live_state === "in_game") return "🟢 LIVE — IN GAME";
    if (camp.live_state === "local_game") return "🟠 LIVE — LOCAL GAME (NOT HOSTING)";
    return "🟢 LIVE — IN LOBBY";
  }
  if (camp.status === "completed") return "🏆 Completed";
  return Number(confirmed || 0) >= Number(camp.max_seats || 5) ? "🔒 Full" : "🟡 Recruiting";
}

async function syncDiscord(env, camp, confirmed, bumpToBottom = false) {
  const webhook = env.DISCORD_CAMPAIGN_WEBHOOK_URL;
  if (!webhook) return camp.discord_msg_id || null;
  const label = formatLiveLabel(camp, confirmed);
  const startDt = camp.next_session_utc ? new Date(camp.next_session_utc) : null;
  const epoch = startDt && !Number.isNaN(startDt.getTime()) ? Math.floor(startDt.getTime() / 1000) : null;
  let nextField = camp.schedule_text || "TBD";
  if (epoch) {
    const endDt = new Date(startDt.getTime() + 2 * 3600 * 1000);
    const gcalFmt = (d) => d.toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
    const gcalUrl =
      "https://calendar.google.com/calendar/render?action=TEMPLATE" +
      `&text=${encodeURIComponent(`Castalia Co-Op: ${camp.title}`)}` +
      `&dates=${gcalFmt(startDt)}/${gcalFmt(endDt)}` +
      `&details=${encodeURIComponent(`${camp.description || ""}\n\nJoin via Castalia Launcher (v${camp.castalia_version})\nDiscord: https://discord.gg/3mMNCnaze4`)}`;
    const utcStr = startDt.toISOString().slice(0, 16).replace("T", " ") + " UTC";
    nextField =
      `<t:${epoch}:F> (<t:${epoch}:R>)\n` +
      `*(Shown in your local timezone · ${utcStr})*\n` +
      (camp.schedule_text ? `${camp.schedule_text}\n` : "") +
      `[📅 Add to Google Calendar](${gcalUrl})`;
  }
  const isPilgrimage = (camp.campaign_mode || "pilgrimage") === "pilgrimage";
  const modeLabel = isPilgrimage ? "🏆 Pilgrimage" : "⚔️ Open Party";
  const stashLabel = camp.shared_stash ? "📦 Global Shared Stash" : "🔒 Isolated Stash";
  const isExpedition = Boolean(camp.expedition_mode);
  const isAscendant = isPilgrimage && (camp.pilgrimage_scope || "full") === "full" && isExpedition && !camp.shared_stash;
  const expLabel = isAscendant ? " · 👑 Ascendant Expedition" : (isExpedition ? " · 🧭 Expedition Mode" : "");
  const playSec = Number(camp.total_play_seconds || 0);
  const playStr = isPilgrimage && playSec >= 60 ? ` · ⏱ ${Math.floor(playSec / 3600)}h ${Math.floor((playSec % 3600) / 60)}m` : "";
  const embedColor =
    camp.status !== "live"
      ? 0xc89b3c
      : camp.live_state === "local_game"
        ? 0xfaa61a
        : 0x43b581;
  const fields = [
    { name: "Host", value: camp.host_name, inline: true },
    { name: "Seats", value: `${confirmed}/${camp.max_seats}`, inline: true },
    { name: "Progress", value: `Lvl ${camp.current_level} · \`${camp.current_wp}\`${playStr}`, inline: true },
    { name: "Ruleset", value: `${modeLabel} · ${camp.ruleset} · ${stashLabel}${expLabel}`, inline: false },
    { name: "Next Session", value: nextField, inline: false },
  ];
  if (camp.status === "live" && camp.live_state === "local_game") {
    fields.unshift({
      name: "⚠️ Local Single-Player Game",
      value: "Host entered a **local** game (not TCP/IP) — players cannot join yet. Host: exit to character select and use **TCP/IP → Host Game**.",
      inline: false,
    });
  }
  const embed = {
    title: `${label} — ${camp.title} (v${camp.castalia_version})`,
    description: (camp.description || "").slice(0, 1500),
    color: embedColor,
    fields,
  };

  if (bumpToBottom && camp.discord_msg_id) {
    await fetch(`${webhook}/messages/${camp.discord_msg_id}`, { method: "DELETE" }).catch(() => {});
  }
  const usePatch = Boolean(camp.discord_msg_id) && !bumpToBottom;
  const url = usePatch ? `${webhook}/messages/${camp.discord_msg_id}` : `${webhook}?wait=true`;
  const resp = await fetch(url, {
    method: usePatch ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ embeds: [embed], allowed_mentions: { parse: [] } }),
  });
  if (!resp.ok) return camp.discord_msg_id || null;
  const data = await resp.json().catch(() => ({}));
  return data.id || camp.discord_msg_id || null;
}

async function syncDiscordWithCount(env, camp, cid, bumpToBottom = false) {
  const cntRow = await env.DB.prepare(
    "SELECT COUNT(*) AS cnt FROM rsvps WHERE campaign_id = ? AND status = 'confirmed'"
  ).bind(cid).first();
  const newMsgId = await syncDiscord(env, camp, cntRow ? cntRow.cnt : 0, bumpToBottom);
  if (newMsgId && newMsgId !== camp.discord_msg_id) {
    await env.DB.prepare("UPDATE campaigns SET discord_msg_id = ? WHERE id = ?").bind(newMsgId, cid).run();
    camp.discord_msg_id = newMsgId;
  }
  return newMsgId;
}

async function deleteDiscordMessage(env, msgId) {
  const url = env.DISCORD_CAMPAIGN_WEBHOOK_URL;
  if (!url || !msgId) return;
  try {
    await fetch(`${url}/messages/${msgId}`, { method: "DELETE" });
  } catch { /* non-fatal */ }
}

async function cleanupStaleCampaigns(env, nowMs = Date.now()) {
  const nowIso = new Date(nowMs).toISOString().replace(/\.\d{3}Z$/, "Z");
  const { results } = await env.DB.prepare(
    "SELECT * FROM campaigns WHERE status IN ('recruiting','active','live','archived')"
  ).all();

  const GHOST_LIVE_MS = 20 * 60 * 1000;            // 20 min without Host heartbeat
  const ARCHIVE_SHORT_MS = 24 * 60 * 60 * 1000;    // 24h idle -> hide from joiners (Open & unplayed Pilgrimage)
  const HARD_DELETE_MS = 7 * 24 * 60 * 60 * 1000;  // 7d idle -> hard delete (Open & unplayed Pilgrimage)
  const DORMANT_PILG_MS = 30 * 24 * 60 * 60 * 1000;// 30d idle -> hide from joiners indefinitely (in-progress Pilgrimage)

  let demoted = 0, archived = 0, deleted = 0;
  for (const row of results) {
    const updMs = Date.parse(row.updated_at || row.created_at || "") || nowMs;
    const schedMs = row.next_session_utc ? (Date.parse(row.next_session_utc) || 0) : 0;
    const refMs = Math.max(updMs, schedMs);
    const idleMs = nowMs - refMs;
    const mode = String(row.campaign_mode || "pilgrimage").toLowerCase();
    const playedSec = Number(row.total_play_seconds || 0);
    const isEphemeral = (mode === "open") || (mode === "pilgrimage" && playedSec <= 0);

    if (row.status === "live") {
      if (nowMs - updMs > GHOST_LIVE_MS) {
        await env.DB.prepare(
          "UPDATE campaigns SET status = 'active', live_join_info = NULL, live_state = NULL, live_password = NULL, live_difficulty = NULL, updated_at = ? WHERE id = ?"
        ).bind(nowIso, row.id).run();
        const updated = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(row.id).first();
        if (updated) await syncDiscordWithCount(env, sanitizeCampaign(updated, false), row.id, false);
        demoted++;
      }
      continue;
    }

    if (isEphemeral && idleMs > HARD_DELETE_MS) {
      if (row.discord_msg_id) await deleteDiscordMessage(env, row.discord_msg_id);
      await env.DB.prepare("DELETE FROM chronicles WHERE campaign_id = ?").bind(row.id).run();
      await env.DB.prepare("DELETE FROM campaigns WHERE id = ?").bind(row.id).run();
      deleted++;
      continue;
    }

    if (row.status !== "archived") {
      const shouldArchive = isEphemeral ? (idleMs > ARCHIVE_SHORT_MS) : (idleMs > DORMANT_PILG_MS);
      if (shouldArchive) {
        if (row.discord_msg_id) await deleteDiscordMessage(env, row.discord_msg_id);
        await env.DB.prepare(
          "UPDATE campaigns SET status = 'archived', live_join_info = NULL, live_state = NULL, live_password = NULL, live_difficulty = NULL, discord_msg_id = NULL WHERE id = ?"
        ).bind(row.id).run();
        archived++;
      }
    }
  }
  return { demoted, archived, deleted };
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(cleanupStaleCampaigns(env));
  },
  async fetch(req, env) {
    if (req.method === "OPTIONS") return jsonResp({ ok: true });
    const url = new URL(req.url);
    const parts = url.pathname.replace(/^\/|\/$/g, "").split("/").filter(Boolean);
    const bearer = bearerToken(req);
    const now = new Date().toISOString().replace(/\.\d+Z$/, "Z");

    try {
      // Protected admin telemetry dashboard & analytics (/admin/telemetry*, /api/telemetry/analytics)
      const adminRes = await handleTelemetryAdmin(req, env, url, parts);
      if (adminRes) return adminRes;

      // GET /api/my-ip — 1-click public IP detection for Castalia Launcher Settings
      if (parts.length === 2 && parts[0] === "api" && parts[1] === "my-ip" && req.method === "GET") {
        const ip = (req.headers.get("CF-Connecting-IP") || "").trim();
        return jsonResp({ ip });
      }

      // GET /api/campaigns
      if (parts.length === 2 && parts[0] === "api" && parts[1] === "campaigns" && req.method === "GET") {
        const ruleset = url.searchParams.get("ruleset");
        const openOnly = url.searchParams.get("open_seats") === "true";
        const { results } = await env.DB.prepare(
          "SELECT * FROM campaigns WHERE status IN ('recruiting','active','live') ORDER BY updated_at DESC LIMIT 50"
        ).all();
        const filtered = ruleset ? results.filter((r) => r.ruleset === ruleset) : results;
        const rsvpsByCamp = new Map();
        if (filtered.length > 0) {
          const placeholders = filtered.map(() => "?").join(",");
          const allRsvps = (
            await env.DB.prepare(
              `SELECT * FROM rsvps WHERE status != 'cancelled' AND campaign_id IN (${placeholders}) ORDER BY created_at ASC`
            ).bind(...filtered.map((r) => r.id)).all()
          ).results;
          for (const rv of allRsvps) {
            if (!rsvpsByCamp.has(rv.campaign_id)) rsvpsByCamp.set(rv.campaign_id, []);
            rsvpsByCamp.get(rv.campaign_id).push(sanitizeRsvp(rv));
          }
        }
        const out = [];
        for (const r of filtered) {
          const item = sanitizeCampaign(r, false, rsvpsByCamp.get(r.id) || []);
          if (openOnly && item.confirmed_seats >= item.max_seats) continue;
          out.push(item);
        }
        return jsonResp(out);
      }

      // POST /api/campaigns
      if (parts.length === 2 && parts[0] === "api" && parts[1] === "campaigns" && req.method === "POST") {
        const activeCount = await env.DB.prepare(
          "SELECT COUNT(*) AS cnt FROM campaigns WHERE status IN ('recruiting','active','live')"
        ).first();
        if (activeCount && activeCount.cnt >= 50) {
          return jsonResp({ error: "Active campaign limit reached (50). Please wait for an existing campaign to complete." }, 429);
        }
        const body = await req.json();
        const cid = slugify(body.title);
        const hostToken = randHex(24);
        const tokenHash = await sha256Hex(hostToken);
        const rawMode = String(body.campaign_mode || "").trim().toLowerCase();
        const reqLvl = Math.max(1, Math.min(99, Number(body.current_level || 1)));
        const reqWp = String(body.current_wp || "a1n").trim().slice(0, 12);
        const mode = (rawMode === "pilgrimage" || rawMode === "open")
          ? rawMode
          : ((reqLvl > 1 || reqWp.toLowerCase() !== "a1n") ? "open" : "pilgrimage");
        const rawScope = String(body.pilgrimage_scope || "full").trim().toLowerCase();
        const scope = ["full", "normal", "nightmare", "hell"].includes(rawScope) ? rawScope : "full";
        const scopeStarts = { full: [1, "a1n"], normal: [1, "a1n"], nightmare: [44, "a1nm"], hell: [65, "a1h"] };
        const [startLvl, startWp] = mode === "pilgrimage" ? scopeStarts[scope] : [reqLvl, reqWp];
        await env.DB.prepare(
          `INSERT INTO campaigns (
            id, host_name, host_token_hash, title, description, ruleset,
            castalia_version, current_level, current_wp, shared_stash, atmosphere_addon, expedition_mode, campaign_mode, pilgrimage_scope, max_seats,
            schedule_text, recurrence_days, next_session_utc, status, created_at, updated_at
          ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'recruiting', ?, ?)`
        ).bind(
          cid,
          String(body.host_name || "Host").trim().slice(0, 32),
          tokenHash,
          String(body.title || "Untitled Campaign").trim().slice(0, 80),
          String(body.description || "").trim().slice(0, 400),
          String(body.ruleset || "standard").trim().slice(0, 24),
          String(body.castalia_version || "0.3.0").replace(/^v/, "").slice(0, 16),
          startLvl,
          startWp,
          body.shared_stash ? 1 : 0,
          body.atmosphere_addon === undefined ? 1 : (body.atmosphere_addon ? 1 : 0),
          body.expedition_mode ? 1 : 0,
          mode,
          scope,
          Math.max(2, Math.min(8, Number(body.max_seats || 5))),
          String(body.schedule_text || "Weekly").trim().slice(0, 60),
          Math.max(0, Math.min(365, Number(body.recurrence_days ?? 7))),
          body.next_session_utc ? String(body.next_session_utc).slice(0, 40) : null,
          now,
          now
        ).run();
        const row = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
        const camp = sanitizeCampaign(row, false, []);
        const msgId = await syncDiscord(env, camp, 0);
        if (msgId) {
          await env.DB.prepare("UPDATE campaigns SET discord_msg_id = ? WHERE id = ?").bind(msgId, cid).run();
          camp.discord_msg_id = msgId;
        }
        return jsonResp({ campaign: camp, host_token: hostToken }, 201);
      }

      // GET /api/chronicles
      if (parts.length === 2 && parts[0] === "api" && parts[1] === "chronicles" && req.method === "GET") {
        const { results } = await env.DB.prepare(
          `SELECT ch.*, c.title, c.host_name, c.ruleset, c.castalia_version, c.shared_stash
           FROM chronicles ch JOIN campaigns c ON c.id = ch.campaign_id
           ORDER BY ch.completed_at DESC`
        ).all();
        return jsonResp(results.map((r) => ({ ...r, party_roster: JSON.parse(r.party_roster_json || "[]") })));
      }

      // /api/campaigns/:id/...
      if (parts.length >= 3 && parts[0] === "api" && parts[1] === "campaigns") {
        const cid = parts[2];
        const row = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
        if (!row) return jsonResp({ error: "not_found" }, 404);
        const bearerHash = bearer ? await sha256Hex(bearer) : null;
        const isHost = bearerHash && bearerHash === row.host_token_hash;

        if (parts.length === 3 && req.method === "GET") {
          if (row.status === "archived" && !isHost) {
            return jsonResp({ error: "not_found" }, 404);
          }
          const rsvpRows = (
            await env.DB.prepare("SELECT * FROM rsvps WHERE campaign_id = ? AND status != 'cancelled' ORDER BY created_at ASC")
              .bind(cid).all()
          ).results;
          const isOpenParty = String(row.campaign_mode || "pilgrimage").toLowerCase() === "open";
          const canSeeLive = isHost || isOpenParty || (bearerHash && rsvpRows.some((x) => x.rsvp_token_hash === bearerHash && x.status === "confirmed"));
          return jsonResp(sanitizeCampaign(row, canSeeLive, rsvpRows.map(sanitizeRsvp)));
        }

        if (parts.length === 4 && parts[3] === "rsvp" && req.method === "POST") {
          const body = await req.json();
          const charName = (body.char_name || "Hero").trim().slice(0, 15);
          const dup = await env.DB.prepare(
            "SELECT id FROM rsvps WHERE campaign_id = ? AND status != 'cancelled' AND LOWER(char_name) = LOWER(?)"
          ).bind(cid, charName).first();
          if (dup) {
            return jsonResp({
              error: `Character name '${charName}' is already taken in this campaign (D2RLoader rejects duplicate names in TCP/IP games). Pick a different name.`,
            }, 409);
          }
          const rid = `rsvp-${randHex(4)}`;
          const rsvpToken = randHex(24);
          const countRow = await env.DB.prepare(
            "SELECT COUNT(*) AS cnt FROM rsvps WHERE campaign_id = ? AND status = 'confirmed'"
          ).bind(cid).first();
          const status = countRow.cnt < row.max_seats ? "confirmed" : "waitlist";
          await env.DB.prepare(
            `INSERT INTO rsvps (
              id, campaign_id, session_utc, player_name, rsvp_token_hash,
              join_mode, char_name, char_class, char_level, char_wp, build_summary, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
          ).bind(
            rid, cid, row.next_session_utc || now,
            String(body.player_name || "Player").trim().slice(0, 32), await sha256Hex(rsvpToken),
            String(body.join_mode || "returning").slice(0, 16), charName,
            String(body.char_class || "pal").toLowerCase().slice(0, 8),
            Math.max(1, Math.min(99, Number(body.char_level || row.current_level))),
            String(body.char_wp || row.current_wp).slice(0, 12),
            String(body.build_summary || "").slice(0, 80), status, now
          ).run();
          const rrow = await env.DB.prepare("SELECT * FROM rsvps WHERE id = ?").bind(rid).first();
          await syncDiscordWithCount(env, sanitizeCampaign(row, false), cid);
          return jsonResp({ rsvp: sanitizeRsvp(rrow), rsvp_token: rsvpToken }, 201);
        }

        if (parts.length === 6 && parts[3] === "rsvp" && parts[5] === "telemetry" && req.method === "PATCH") {
          const rid = parts[4];
          const rrow = await env.DB.prepare("SELECT * FROM rsvps WHERE id = ? AND campaign_id = ?").bind(rid, cid).first();
          if (!rrow) return jsonResp({ error: "not_found" }, 404);
          if (!isHost && bearerHash !== rrow.rsvp_token_hash) return jsonResp({ error: "forbidden" }, 403);
          const body = await req.json();
          const newName = (body.char_name || rrow.char_name).trim().slice(0, 15);
          const dup = await env.DB.prepare(
            "SELECT id FROM rsvps WHERE campaign_id = ? AND status != 'cancelled' AND id != ? AND LOWER(char_name) = LOWER(?)"
          ).bind(cid, rid, newName).first();
          if (dup) {
            return jsonResp({
              error: `Character name '${newName}' is already taken in this campaign (D2RLoader rejects duplicate names in TCP/IP games).`,
            }, 409);
          }
          const newHash = body.char_hash ? String(body.char_hash).trim().slice(0, 64) : (rrow.char_hash || null);
          await env.DB.prepare(
            "UPDATE rsvps SET char_name = ?, char_class = ?, char_level = ?, char_wp = ?, build_summary = ?, char_hash = ? WHERE id = ?"
          ).bind(
            newName,
            (body.char_class || rrow.char_class).toLowerCase(),
            Number(body.char_level ?? rrow.char_level),
            body.char_wp || rrow.char_wp,
            body.build_summary ?? rrow.build_summary,
            newHash,
            rid
          ).run();
          const updated = await env.DB.prepare("SELECT * FROM rsvps WHERE id = ?").bind(rid).first();
          return jsonResp(sanitizeRsvp(updated));
        }

        if (parts.length === 5 && parts[3] === "rsvp" && req.method === "DELETE") {
          const rid = parts[4];
          const rrow = await env.DB.prepare("SELECT * FROM rsvps WHERE id = ? AND campaign_id = ?").bind(rid, cid).first();
          if (!rrow) return jsonResp({ error: "not_found" }, 404);
          if (!isHost && bearerHash !== rrow.rsvp_token_hash) return jsonResp({ error: "forbidden" }, 403);
          await env.DB.prepare("UPDATE rsvps SET status = 'cancelled' WHERE id = ?").bind(rid).run();
          await syncDiscordWithCount(env, sanitizeCampaign(row, false), cid);
          return jsonResp({ cancelled: rid });
        }

        // Host-only routes below
        if (!isHost) return jsonResp({ error: "host_token_required" }, 403);

        if (parts.length === 4 && parts[3] === "go-live" && req.method === "POST") {
          const body = await req.json();
          const hasJoinInfo = body.live_join_info !== undefined && body.live_join_info !== null;
          const joinInfo = hasJoinInfo ? String(body.live_join_info).trim() : (row.live_join_info || "");
          const hasPw = body.live_password !== undefined;
          const livePw = hasPw ? (body.live_password ? String(body.live_password).trim().slice(0, 15) : null) : (row.live_password || null);
          const rawState = String(body.live_state || "").trim().toLowerCase();
          const liveState = ["lobby", "in_game", "local_game"].includes(rawState)
            ? rawState
            : (joinInfo ? "in_game" : "lobby");
          let liveDiff = row.live_difficulty ?? null;
          if (body.live_difficulty !== undefined && body.live_difficulty !== null) {
            const dNum = Number(body.live_difficulty);
            if (dNum === 0 || dNum === 1 || dNum === 2) liveDiff = dNum;
          }
          if (liveState === "lobby") liveDiff = null;
          const changed = row.status !== "live" || (row.live_state || null) !== liveState || (row.live_join_info || "") !== joinInfo || (row.live_difficulty ?? null) !== liveDiff;
          const nextUtc = row.status !== "live" ? now : row.next_session_utc;
          await env.DB.prepare("UPDATE campaigns SET status = 'live', live_join_info = ?, live_state = ?, live_password = ?, live_difficulty = ?, next_session_utc = ?, updated_at = ? WHERE id = ?")
            .bind(joinInfo, liveState, livePw, liveDiff, nextUtc, now, cid).run();
          const updated = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
          const camp = sanitizeCampaign(updated, true);
          if (changed) {
            await syncDiscordWithCount(env, camp, cid, row.status !== "live");
          }
          return jsonResp(camp);
        }

        if (parts.length === 4 && parts[3] === "end-session" && req.method === "POST") {
          const body = await req.json();
          // Default next_session_utc to null on session end so expired timestamps clear;
          // if the Host explicitly sets a new next_session_utc, bump the Discord card to bottom.
          const explicitNext = body.next_session_utc ? String(body.next_session_utc).trim() : null;
          const nextUtc = explicitNext || null;
          const nextWp = String(body.current_wp || row.current_wp || "a1n").trim();
          const hasCube = body.has_cube !== undefined
            ? (body.has_cube ? 1 : 0)
            : (["start", "a1n", "a2n"].includes(nextWp.toLowerCase()) ? Number(row.has_cube || 0) : 1);
          const hostProg = body.host_progress_b64 ? String(body.host_progress_b64).slice(0, 600) : (row.host_progress_b64 || null);
          const isPilgrimage = (row.campaign_mode || "pilgrimage") === "pilgrimage";
          const addSec = isPilgrimage ? Math.max(0, Math.min(86400, Math.floor(Number(body.session_seconds || 0)))) : 0;
          const totalSec = Number(row.total_play_seconds || 0) + addSec;
          const hostCharName = row.host_char_name || (body.host_char_name ? String(body.host_char_name).trim().slice(0, 15) : null);
          const hostCharHash = body.host_char_hash ? String(body.host_char_hash).trim().slice(0, 64) : (row.host_char_hash || null);
          const invalReason = row.pilgrimage_invalidated_reason || (body.pilgrimage_invalidated_reason ? String(body.pilgrimage_invalidated_reason).trim().slice(0, 200) : null);
          await env.DB.prepare(
            "UPDATE campaigns SET status = 'active', live_join_info = NULL, live_state = NULL, live_password = NULL, live_difficulty = NULL, current_level = ?, current_wp = ?, has_cube = ?, host_progress_b64 = ?, total_play_seconds = ?, host_char_name = ?, host_char_hash = ?, pilgrimage_invalidated_reason = ?, next_session_utc = ?, updated_at = ? WHERE id = ?"
          ).bind(Number(body.current_level ?? row.current_level), nextWp, hasCube, hostProg, totalSec, hostCharName, hostCharHash, invalReason, nextUtc, now, cid).run();
          const updated = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
          const camp = sanitizeCampaign(updated, false);
          await syncDiscordWithCount(env, camp, cid, Boolean(explicitNext && explicitNext !== row.next_session_utc));
          return jsonResp(camp);
        }

        if (parts.length === 3 && req.method === "PATCH") {
          const body = await req.json();
          const fields = ["title", "description", "ruleset", "castalia_version", "current_level", "current_wp", "max_seats", "schedule_text", "recurrence_days", "next_session_utc", "status", "host_char_name", "host_char_hash", "pilgrimage_invalidated_reason"];
          const sets = [];
          const vals = [];
          for (const f of fields) {
            if (f === "host_char_name" && row.host_char_name) continue;
            if (f === "next_session_utc" && body[f] !== undefined) {
              sets.push(`${f} = ?`);
              vals.push(body[f] ? String(body[f]).trim() : null);
            } else if (body[f] !== undefined && body[f] !== null) {
              sets.push(`${f} = ?`);
              vals.push(f === "castalia_version" ? String(body[f]).replace(/^v/, "") : body[f]);
            }
          }
          if (row.status === "archived" && body.status === undefined) {
            sets.push("status = ?");
            vals.push("active");
          }
          sets.push("updated_at = ?");
          vals.push(now, cid);
          await env.DB.prepare(`UPDATE campaigns SET ${sets.join(", ")} WHERE id = ?`).bind(...vals).run();
          const updated = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
          const camp = sanitizeCampaign(updated, true);
          const nextScheduledChanged = Boolean(
            body.next_session_utc && String(body.next_session_utc).trim() !== (row.next_session_utc || "")
          );
          await syncDiscordWithCount(env, camp, cid, nextScheduledChanged);
          return jsonResp(camp);
        }

        if (parts.length === 3 && req.method === "DELETE") {
          if (env.DISCORD_CAMPAIGN_WEBHOOK_URL && row.discord_msg_id) {
            await fetch(`${env.DISCORD_CAMPAIGN_WEBHOOK_URL}/messages/${row.discord_msg_id}`, { method: "DELETE" }).catch(() => {});
          }
          await env.DB.prepare("DELETE FROM chronicles WHERE campaign_id = ?").bind(cid).run();
          await env.DB.prepare("DELETE FROM campaigns WHERE id = ?").bind(cid).run();
          return jsonResp({ deleted: cid });
        }

        if (parts.length === 4 && parts[3] === "complete" && req.method === "POST") {
          if ((row.campaign_mode || "pilgrimage") !== "pilgrimage") {
            return jsonResp({ error: "Only Pilgrimage campaigns are eligible for Hall of Heroes." }, 400);
          }
          if (row.pilgrimage_invalidated_reason) {
            return jsonResp({ error: `Pilgrimage integrity was voided: ${row.pilgrimage_invalidated_reason}` }, 400);
          }
          const body = await req.json();
          const rsvps = (
            await env.DB.prepare("SELECT * FROM rsvps WHERE campaign_id = ? AND status = 'confirmed'").bind(cid).all()
          ).results.map(sanitizeRsvp);
          const chid = `chron-${randHex(4)}`;
          await env.DB.prepare("UPDATE campaigns SET status = 'completed', live_join_info = NULL, live_state = NULL, live_password = NULL, live_difficulty = NULL, updated_at = ? WHERE id = ?")
            .bind(now, cid).run();
          await env.DB.prepare(
            "INSERT INTO chronicles (id, campaign_id, completed_at, sessions_played, death_count, total_play_seconds, pilgrimage_scope, party_roster_json, summary, screenshot_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
          ).bind(chid, cid, now, Number(body.sessions_played || 1), Number(body.death_count || 0), Number(row.total_play_seconds || 0), String(row.pilgrimage_scope || "full"), JSON.stringify(rsvps), body.summary || "", body.screenshot_url || null).run();
          const completedRow = await env.DB.prepare("SELECT * FROM campaigns WHERE id = ?").bind(cid).first();
          await syncDiscordWithCount(env, sanitizeCampaign(completedRow, false), cid);
          return jsonResp({ id: chid, campaign_id: cid, party_roster: rsvps });
        }
      }

      // ── Anonymous Launcher Telemetry ────────────────────────────────────────
      if (parts.length === 3 && parts[0] === "api" && parts[1] === "telemetry" && parts[2] === "session" && req.method === "POST") {
        const body = await req.json();
        const installId = String(body.install_id || "").trim().slice(0, 64);
        if (!installId) return jsonResp({ error: "install_id is required" }, 400);
        const evId = `tel-${randHex(6)}`;
        const mode = String(body.mode || "solo").trim().toLowerCase() === "campaign" ? "campaign" : "solo";
        const eventType = String(body.event_type || "session_end").trim().toLowerCase().slice(0, 24);
        const optInt = (v, lo = 0, hi = 50000000) => {
          if (v === undefined || v === null || v === "") return null;
          const n = parseInt(v, 10);
          return Number.isNaN(n) ? null : Math.max(lo, Math.min(hi, n));
        };
        let timelineJson = null;
        if (Array.isArray(body.timeline) && body.timeline.length > 0) {
          try {
            const s = JSON.stringify(body.timeline.slice(0, 250));
            if (s.length <= 32768) timelineJson = s;
          } catch {}
        }
        await env.DB.prepare(
          `INSERT INTO telemetry_sessions (
            id, install_id, event_type, mode, campaign_id, mod_version,
            expedition_mode, atmosphere_addon, os_platform,
            char_class, is_hardcore, start_level, end_level,
            start_gold, end_gold, start_wp, end_wp,
            quest_position, quests_completed, has_died, session_deaths,
            build_summary, session_seconds, timeline_json, created_at
          ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`
        ).bind(
          evId,
          installId,
          eventType,
          mode,
          body.campaign_id ? String(body.campaign_id).trim().slice(0, 64) : null,
          String(body.mod_version || "").trim().slice(0, 32),
          body.expedition_mode ? 1 : 0,
          body.atmosphere_addon ? 1 : 0,
          String(body.os_platform || "").trim().slice(0, 32),
          body.char_class ? String(body.char_class).trim().toLowerCase().slice(0, 16) : null,
          body.is_hardcore ? 1 : 0,
          optInt(body.start_level, 1, 99),
          optInt(body.end_level, 1, 99),
          optInt(body.start_gold, 0, 50000000),
          optInt(body.end_gold, 0, 50000000),
          body.start_wp ? String(body.start_wp).trim().slice(0, 16) : null,
          body.end_wp ? String(body.end_wp).trim().slice(0, 16) : null,
          body.quest_position ? String(body.quest_position).trim().slice(0, 64) : null,
          optInt(body.quests_completed, 0, 100),
          body.has_died ? 1 : 0,
          optInt(body.session_deaths, 0, 9999) || 0,
          body.build_summary ? String(body.build_summary).trim().slice(0, 120) : null,
          optInt(body.session_seconds, 0, 86400 * 7) || 0,
          timelineJson,
          now
        ).run();
        return jsonResp({ ok: true, id: evId, created_at: now }, 201);
      }

      if (parts.length === 5 && parts[0] === "api" && parts[1] === "telemetry" && parts[2] === "session" && parts[4] === "feedback" && req.method === "PATCH") {
        const evId = parts[3];
        const body = await req.json();
        const installId = String(body.install_id || "").trim().slice(0, 64);
        if (!installId) return jsonResp({ error: "install_id is required" }, 400);
        const rating = String(body.rating || "").trim().toLowerCase().slice(0, 32);
        const validRatings = new Set(["", "too_easy", "challenging_rewarding", "too_brutal"]);
        if (!validRatings.has(rating)) return jsonResp({ error: "invalid rating" }, 400);
        const note = String(body.note || "").trim().slice(0, 2000);
        if (!rating && !note) return jsonResp({ error: "rating or note is required" }, 400);
        const row = await env.DB.prepare("SELECT install_id FROM telemetry_sessions WHERE id = ?").bind(evId).first();
        if (!row) return jsonResp({ error: "not_found" }, 404);
        if (row.install_id !== installId) return jsonResp({ error: "install_id mismatch" }, 403);
        await env.DB.prepare("UPDATE telemetry_sessions SET feedback_rating = ?, feedback_note = ? WHERE id = ?")
          .bind(rating || null, note || null, evId).run();
        return jsonResp({ ok: true, id: evId, feedback_rating: rating || null, feedback_note: note || null });
      }

      if (parts.length === 3 && parts[0] === "api" && parts[1] === "telemetry" && parts[2] === "summary" && req.method === "GET") {
        if (!isAdminAuthorized(req, env)) {
          return new Response(JSON.stringify({ error: "unauthorized" }), {
            status: 401,
            headers: {
              "Content-Type": "application/json",
              "Cache-Control": "no-store",
              "X-Robots-Tag": "noindex, nofollow",
            },
          });
        }
        const daysParam = parseInt(url.searchParams.get("days") || "", 10);
        let res;
        if (!Number.isNaN(daysParam) && daysParam > 0) {
          const cutoff = new Date(Date.now() - daysParam * 86400 * 1000).toISOString().replace(/\.\d+Z$/, "+00:00");
          res = await env.DB.prepare("SELECT * FROM telemetry_sessions WHERE created_at >= ? ORDER BY created_at DESC").bind(cutoff).all();
        } else {
          res = await env.DB.prepare("SELECT * FROM telemetry_sessions ORDER BY created_at DESC").all();
        }
        const rows = res.results || [];
        const uniqueInstalls = new Set();
        const byMode = {}, byClass = {}, byLevelBucket = {}, byQuest = {}, byFeedback = {};
        let totalSeconds = 0, totalDeaths = 0, diedSessions = 0, expSessions = 0, atmSessions = 0;
        for (const r of rows) {
          uniqueInstalls.add(r.install_id);
          const m = r.mode || "solo";
          byMode[m] = (byMode[m] || 0) + 1;
          const cls = r.char_class || "unknown";
          byClass[cls] = (byClass[cls] || 0) + 1;
          const qp = r.quest_position || "Start";
          byQuest[qp] = (byQuest[qp] || 0) + 1;
          if (r.end_level !== null && r.end_level !== undefined) {
            const el = Number(r.end_level);
            const bkt = el <= 5 ? "1-5" : el <= 15 ? "6-15" : el <= 30 ? "16-30" : el <= 55 ? "31-55" : "56-99";
            byLevelBucket[bkt] = (byLevelBucket[bkt] || 0) + 1;
          }
          totalSeconds += Number(r.session_seconds || 0);
          totalDeaths += Number(r.session_deaths || 0);
          if (r.has_died || Number(r.session_deaths || 0) > 0) diedSessions += 1;
          if (r.expedition_mode) expSessions += 1;
          if (r.atmosphere_addon) atmSessions += 1;
          if (r.feedback_rating) byFeedback[r.feedback_rating] = (byFeedback[r.feedback_rating] || 0) + 1;
        }
        const recent = rows.slice(0, 50).map((r) => {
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
        const n = rows.length;
        return jsonResp({
          unique_installs: uniqueInstalls.size,
          total_sessions: n,
          total_play_seconds: totalSeconds,
          avg_session_seconds: n ? Math.round(totalSeconds / n) : 0,
          total_recorded_deaths: totalDeaths,
          sessions_with_death: diedSessions,
          expedition_sessions: expSessions,
          atmosphere_sessions: atmSessions,
          by_mode: byMode,
          by_class: byClass,
          by_level_bucket: byLevelBucket,
          by_quest_position: byQuest,
          by_feedback_rating: byFeedback,
          recent_sessions: recent,
        });
      }

      return jsonResp({ error: "not_found" }, 404);
    } catch (e) {
      return jsonResp({ error: String(e) }, 400);
    }
  },
};
