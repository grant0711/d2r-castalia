"""
castalia_hub/ui_server.py — Local HTTP bridge serving the Castalia Launcher desktop UI
and exposing castalia_hub.core methods as clean /local/* JSON endpoints.
"""
import hmac
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

from castalia_hub.core import CastaliaHub

STATIC_DIR = os.path.join(
    getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))),
    "castalia_hub",
    "static",
)


def make_ui_handler(hub: CastaliaHub):
    # Heal any crashed/power-lost Co-Op session on Launcher startup (saves, mod-local TOML, state.json)
    try:
        hub.recover_if_dirty(check_pid_alive=True)
    except Exception:
        pass
    session_token = secrets.token_hex(24)

    class UIHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if os.environ.get("CASTALIA_UI_QUIET") != "1":
                super().log_message(fmt, *args)

        def _send_security_headers(self):
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'",
            )

        def _check_local_auth(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            if host not in ("127.0.0.1", "localhost"):
                self._send_json(403, {"error": "forbidden_host"})
                return False
            origin = self.headers.get("Origin") or ""
            if origin and not (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
                self._send_json(403, {"error": "forbidden_origin"})
                return False
            tok = self.headers.get("X-Castalia-Token") or ""
            if not hmac.compare_digest(tok, session_token):
                self._send_json(403, {"error": "invalid_session_token"})
                return False
            return True

        def _send_json(self, code: int, payload: Any):
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, path: str):
            with open(path, "r", encoding="utf-8") as f:
                html = f.read().replace("__CASTALIA_TOKEN__", session_token)
            raw = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            p = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                if p in ("/", "/index.html"):
                    host = (self.headers.get("Host") or "").split(":")[0].lower()
                    if host not in ("127.0.0.1", "localhost"):
                        return self._send_json(403, {"error": "forbidden_host"})
                    self.server.client_connected = True
                    self.server.last_heartbeat = time.monotonic()
                    return self._send_html(os.path.join(STATIC_DIR, "index.html"))
                if not self._check_local_auth():
                    return
                if p == "/local/state":
                    return self._send_json(200, {
                        "config": hub.get_config(),
                        "atmosphere": hub.get_atmosphere_config(),
                        "solo_expedition": hub.get_solo_expedition_enabled(),
                        "env": hub.detect_d2r_env(),
                        "tokens": list(hub.load_tokens().keys()),
                        "launcher_update": hub.get_launcher_update_info(),
                        "pending_feedback": hub.get_pending_feedback(),
                        "dev_mode": bool(getattr(hub, "is_dev_mode", False)),
                    })
                if p == "/local/versions":
                    return self._send_json(200, hub.list_github_releases())
                if p == "/local/release-notes":
                    from_v = qs.get("from", [None])[0]
                    to_v = qs.get("to", [None])[0]
                    return self._send_json(200, hub.get_release_notes_delta(from_ver=from_v, to_ver=to_v))
                if p == "/local/campaigns":
                    ruleset = qs.get("ruleset", [None])[0]
                    open_only = qs.get("open_seats", ["false"])[0].lower() == "true"
                    return self._send_json(200, hub.list_campaigns(ruleset=ruleset, open_only=open_only))
                if p.startswith("/local/campaigns/"):
                    cid = p.split("/")[3]
                    return self._send_json(200, hub.get_campaign(cid))
                if p.startswith("/local/chars/"):
                    target = p.split("/")[3]
                    return self._send_json(200, hub.list_profile_chars(target))
                if p == "/local/importable-chars":
                    cid = qs.get("campaign_id", [""])[0]
                    return self._send_json(200, hub.list_importable_chars(cid))
                if p == "/local/chronicles":
                    return self._send_json(200, hub.list_chronicles())
                if p == "/local/my-ip":
                    ip = hub.detect_public_ip()
                    return self._send_json(200, {"ip": ip, "address": f"{ip}:4000"})
                if p == "/local/backups":
                    return self._send_json(200, hub.list_save_backups())
                if p == "/local/tokens/export":
                    return self._send_json(200, {"tokens_json": hub.export_tokens_json()})
                self._send_json(404, {"error": "not_found"})
            except Exception as e:
                self._send_json(400, {"error": str(e)})

        def do_POST(self):
            if not self._check_local_auth():
                return
            parsed = urllib.parse.urlparse(self.path)
            p = parsed.path
            try:
                body = self._read_json()
                if p == "/local/config":
                    return self._send_json(200, hub.update_config(body))
                if p == "/local/restore-backup":
                    res = hub.restore_save_backup(
                        filename=str(body.get("filename") or ""),
                        target=str(body.get("target") or "solo"),
                    )
                    return self._send_json(200, res)
                if p == "/local/tokens/import":
                    cnt = hub.import_tokens_json(body.get("tokens_json", "{}"))
                    return self._send_json(200, {"imported": cnt})
                if p == "/local/campaigns":
                    return self._send_json(201, hub.create_campaign(body))
                if p == "/local/dropin":
                    target = body["target"]
                    telem = hub.create_dropin_char(
                        target,
                        body["char_name"],
                        body["char_class"],
                        int(body["level"]),
                        body["wp_code"],
                        has_cube=body.get("has_cube"),
                        host_progress_b64=body.get("host_progress_b64"),
                    )
                    return self._send_json(201, telem)
                if p == "/local/rsvp":
                    return self._send_json(201, hub.rsvp_campaign(
                        body["campaign_id"],
                        char_name=body["char_name"],
                        char_class=body["char_class"],
                        join_mode=body.get("join_mode", "returning"),
                        char_level=int(body.get("char_level", 1)),
                        char_wp=body.get("char_wp", "a1n"),
                        build_summary=body.get("build_summary", ""),
                    ))
                if p == "/local/rsvp/cancel":
                    return self._send_json(200, hub.cancel_rsvp(body["campaign_id"], body.get("rsvp_id")))
                if p == "/local/live":
                    return self._send_json(200, hub.go_live(body["campaign_id"], body["game_id"]))
                if p == "/local/end-session":
                    return self._send_json(200, hub.end_session(
                        body["campaign_id"],
                        current_level=body.get("current_level"),
                        current_wp=body.get("current_wp"),
                        next_session_utc=body.get("next_session_utc"),
                    ))
                if p == "/local/upgrade":
                    return self._send_json(200, hub.update_campaign(body["campaign_id"], {"castalia_version": body["version"]}))
                if p == "/local/schedule":
                    updates: Dict[str, Any] = {}
                    if body.get("schedule_text") is not None:
                        updates["schedule_text"] = str(body["schedule_text"]).strip()[:60]
                    if body.get("next_session_utc") is not None:
                        updates["next_session_utc"] = str(body["next_session_utc"]).strip()[:40]
                    return self._send_json(200, hub.update_campaign(body["campaign_id"], updates))
                if p == "/local/delete":
                    return self._send_json(200, hub.delete_campaign(body["campaign_id"]))
                if p == "/local/complete":
                    return self._send_json(200, hub.complete_campaign(
                        body["campaign_id"],
                        summary=body.get("summary", ""),
                        death_count=int(body.get("death_count", 0)),
                        sessions_played=int(body.get("sessions_played", 1)),
                    ))
                if p == "/local/clipboard":
                    ok = hub.copy_to_clipboard(body.get("text", ""))
                    return self._send_json(200, {"copied": ok})
                if p == "/local/version/delete":
                    ok = hub.delete_cached_version(body["version"])
                    return self._send_json(200, {"deleted": ok})
                if p == "/local/import-char":
                    telem = hub.import_char_to_campaign(
                        body["campaign_id"],
                        body["source_path"],
                        respec=bool(body.get("respec", False)),
                    )
                    return self._send_json(200, telem)
                if p == "/local/respec-char":
                    telem = hub.respec_profile_char(
                        body["target"],
                        body["char_name"],
                        reset_stats=bool(body.get("reset_stats", True)),
                    )
                    return self._send_json(200, telem)
                if p == "/local/clone-to-solo":
                    telem = hub.clone_campaign_char_to_solo(
                        body["campaign_id"],
                        body["char_name"],
                        new_name=body.get("new_name"),
                        overwrite=bool(body.get("overwrite", False)),
                    )
                    return self._send_json(201, telem)
                if p == "/local/delete-solo-char":
                    res = hub.delete_solo_char(body["char_name"])
                    return self._send_json(200, res)
                if p == "/local/atmosphere":
                    res = hub.set_atmosphere_config(body)
                    return self._send_json(200, res)
                if p == "/local/expedition":
                    res = hub.set_solo_expedition_enabled(bool(body.get("enabled", False)))
                    return self._send_json(200, res)
                if p == "/local/dismiss-schema-notice":
                    res = hub.dismiss_schema_notice()
                    return self._send_json(200, res)
                if p == "/local/notes-seen":
                    res = hub.mark_notes_seen(str(body.get("version") or ""))
                    return self._send_json(200, res)
                if p == "/local/heartbeat":
                    self.server.client_connected = True
                    self.server.last_heartbeat = time.monotonic()
                    return self._send_json(200, {
                        "ok": True,
                        "active_session": hub.has_active_session(),
                        "pending_feedback": hub.get_pending_feedback(),
                    })
                if p == "/local/telemetry-feedback":
                    if body.get("dismiss"):
                        return self._send_json(200, hub.dismiss_session_feedback())
                    sid = str(body.get("session_id") or "").strip()
                    if not sid:
                        return self._send_json(400, {"error": "session_id is required"})
                    return self._send_json(200, hub.submit_session_feedback(
                        sid,
                        rating=str(body.get("rating") or ""),
                        note=str(body.get("note") or ""),
                    ))
                if p == "/local/shutdown":
                    if hub.has_active_session():
                        return self._send_json(
                            409,
                            {"error": "Diablo II: Resurrected is currently running. Close the game first so your saves and Pilgrimage progress sync cleanly."},
                        )
                    def _do_shutdown():
                        time.sleep(0.15)
                        self.server.shutdown()
                    threading.Thread(target=_do_shutdown, daemon=True).start()
                    return self._send_json(200, {"shutting_down": True})
                if p == "/local/uninstall":
                    delete_saves = bool(body.get("delete_saves", False))
                    res = hub.uninstall_castalia(delete_saves=delete_saves)
                    if res.get("launched_uninstaller"):
                        def _do_shutdown_after_unins():
                            time.sleep(0.3)
                            self.server.shutdown()
                        threading.Thread(target=_do_shutdown_after_unins, daemon=True).start()
                    return self._send_json(200, res)
                if p == "/local/update-launcher":
                    res = hub.apply_launcher_update()
                    if res.get("updated") and callable(getattr(self.server, "on_restart", None)):
                        def _do_restart():
                            time.sleep(0.3)
                            self.server.on_restart()
                        threading.Thread(target=_do_restart, daemon=True).start()
                        res["restarting"] = True
                    return self._send_json(200, res)
                if p == "/local/install-version":
                    ver = str(body.get("version") or "").strip()
                    if not ver:
                        return self._send_json(400, {"error": "version is required"})
                    status = hub.ensure_version_installed(ver)
                    return self._send_json(200, {"status": status, "version": ver})
                if p == "/local/browse-dir":
                    if not hub.has_directory_picker():
                        return self._send_json(
                            200,
                            {
                                "path": None,
                                "cancelled": False,
                                "unavailable": True,
                                "message": "No folder picker installed on this system (install zenity or kdialog, or paste the path directly).",
                            },
                        )
                    chosen = hub.browse_directory(
                        title=str(body.get("title") or "Select Folder"),
                        initial_dir=body.get("initial_dir"),
                    )
                    return self._send_json(200, {"path": chosen, "cancelled": not bool(chosen)})
                if p == "/local/test-host":
                    return self._send_json(200, hub.test_host_reachability(body.get("address")))
                if p == "/local/select-char":
                    cid = str(body.get("campaign_id") or "").strip()
                    char_name = str(body.get("char_name") or "").strip()
                    if not cid:
                        return self._send_json(400, {"error": "campaign_id is required"})
                    saved = hub.set_selected_char(cid, char_name)
                    return self._send_json(200, {"campaign_id": cid, "char_name": saved})
                if p == "/local/launch":
                    target = body["target"]
                    dry = bool(body.get("dry_run", False))
                    allow_inval = bool(body.get("allow_invalidate", False))
                    selected_char = body.get("selected_char")
                    if dry:
                        return self._send_json(200, hub.launch_session(target, dry_run=True, selected_char=selected_char))
                    if hub.has_active_session():
                        return self._send_json(409, {"error": "Diablo II: Resurrected is already running."})
                    chosen_char = None
                    if target != "solo":
                        chosen_char = hub.resolve_launch_char(target, selected_char=selected_char)
                        if not chosen_char:
                            return self._send_json(400, {"error": "Please select or create a character before launching Co-Op."})
                        elig = hub.check_join_difficulty_eligibility(target, char_name=chosen_char)
                        if not elig.get("ok"):
                            return self._send_json(400, {"error": elig.get("reason") or "Character cannot join this difficulty."})
                        chk = hub.verify_pilgrimage_integrity(target, selected_char=chosen_char)
                        if not chk.get("ok"):
                            if chk.get("blocked"):
                                return self._send_json(400, {"error": chk.get("reason") or "Pilgrimage launch blocked.", "blocked": True})
                            if not allow_inval:
                                return self._send_json(409, {"error": chk.get("reason") or "Pilgrimage integrity warning.", "can_invalidate": True})
                        try:
                            hub.preflight_host_ports(target)
                        except RuntimeError as exc:
                            return self._send_json(400, {"error": str(exc)})
                    # Run D2RLoader in background thread so UI stays responsive
                    t = threading.Thread(
                        target=hub.launch_session,
                        args=(target, False, allow_inval, chosen_char),
                        daemon=True,
                    )
                    t.start()
                    return self._send_json(200, {"launched": True, "target": target, "selected_char": chosen_char})
                self._send_json(404, {"error": "not_found"})
            except Exception as e:
                self._send_json(400, {"error": str(e)})

    UIHandler.auth_token = session_token
    return UIHandler


def start_ui_server(hub: CastaliaHub, host: str = "127.0.0.1", port: int = 8788) -> ThreadingHTTPServer:
    handler_cls = make_ui_handler(hub)
    srv = ThreadingHTTPServer((host, port), handler_cls)
    srv.auth_token = handler_cls.auth_token
    srv.client_connected = False
    srv.last_heartbeat = 0.0
    srv.on_restart = None
    return srv
