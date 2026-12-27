"""
TDD test suite for Castalia Launcher UX & Host Toolkit:
  1. Real Castalia skill-name resolution from d2r_game_dir/mods/castalia/castalia.mpq/data
     (even when REPO_ROOT/castalia/data does not exist, e.g. Windows / release-worktree)
  2. list_importable_chars() & import_char_to_campaign() (with & without optional respec)
  3. Launcher-level respec_profile_char() (Solo & Campaign profiles, valid .d2s checksum)
  4. Host reachability probe test_host_reachability() & D2RTcpGuard protocol filter
  5. Local UI server HTTP routes: /local/importable-chars, /local/import-char,
     /local/respec-char, /local/test-host (with X-Castalia-Token auth)
"""
import asyncio
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import unittest
import urllib.request

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (REPO_ROOT, os.path.join(REPO_ROOT, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from castalia_hub import d2s_telemetry as telem_mod
from castalia_hub.core import CastaliaHub
from castalia_hub.ui_server import start_ui_server
from mod_builder import char_manager as cm


class TestLauncherUXAndHostToolkit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = os.path.join(self.tmp.name, "hub")
        self.save_dir = os.path.join(self.tmp.name, "live_saves")
        os.makedirs(self.save_dir, exist_ok=True)
        self.game_dir = os.path.join(REPO_ROOT, "game", "Diablo II Resurrected")
        self.hub = CastaliaHub(
            data_dir=self.data_dir,
            d2r_game_dir=self.game_dir,
            d2r_save_dir=self.save_dir,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _make_sample_char(self, dst_dir: str, name: str, class_id: int = 4, level: int = 15) -> str:
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, f"{name}.d2s")
        shutil.copy2(os.path.join(REPO_ROOT, "tools", "char_templates", "default.d2s"), dst)
        cm.configure_character_d2s(dst, char_name=name, class_id=class_id, level=level, wp_target="a1n", stash_gold=10000)
        # Allocate 5 points into first class skill so build_summary & respec are testable
        with open(dst, "rb") as f:
            raw = bytearray(f.read())
        _, if_, _ = cm.locate_sections(raw)
        raw[if_ + 2] = 5
        raw[if_ + 4] = 3
        struct.pack_into("<I", raw, 8, len(raw))
        struct.pack_into("<I", raw, 12, cm.calc_d2s_checksum(raw))
        with open(dst, "wb") as f:
            f.write(raw)
        return dst

    # ── 1. Real Skill Names from d2r_game_dir (Windows / release-worktree safe) ──

    def test_skill_names_resolve_from_d2r_game_dir_without_repo_symlink(self):
        char_path = self._make_sample_char(self.save_dir, "TestSin", class_id=6, level=15)
        old_repo = telem_mod.REPO_ROOT
        old_cache = telem_mod._SKILL_NAME_CACHE
        try:
            # Simulate Windows / release-worktree where REPO_ROOT/castalia/data does not exist
            telem_mod.REPO_ROOT = self.tmp.name
            telem_mod._SKILL_NAME_CACHE = None
            info = telem_mod.parse_d2s_telemetry(char_path, d2r_game_dir=self.game_dir)
            self.assertNotIn("Skill#", info["build_summary"], f"Expected real skill names, got: {info['build_summary']}")
            self.assertTrue(len(info["build_summary"]) > 0)
        finally:
            telem_mod.REPO_ROOT = old_repo
            telem_mod._SKILL_NAME_CACHE = old_cache

    # ── 2. Import Existing Character (with & without Respec) ────────────────────

    def test_list_importable_and_import_with_respec(self):
        solo_dir = os.path.join(self.hub.profiles_dir, "solo")
        src_solo = self._make_sample_char(solo_dir, "SoloBarb", class_id=4, level=20)
        src_live = self._make_sample_char(self.save_dir, "LivePal", class_id=3, level=18)

        cands = self.hub.list_importable_chars("camp-test-1")
        names = {c["char_name"] for c in cands}
        self.assertIn("SoloBarb", names)
        self.assertIn("LivePal", names)

        # Import SoloBarb WITH respec=True
        imported = self.hub.import_char_to_campaign("camp-test-1", src_solo, respec=True)
        self.assertEqual(imported["char_name"], "SoloBarb")
        dst_path = os.path.join(self.hub.profile_dir_for("camp-test-1"), "SoloBarb.d2s")
        self.assertTrue(os.path.isfile(dst_path))
        with open(dst_path, "rb") as f:
            raw = f.read()
        self.assertEqual(cm.calc_d2s_checksum(raw), struct.unpack_from("<I", raw, 12)[0])
        _, if_, jm = cm.locate_sections(raw)
        self.assertEqual(sum(raw[if_ + 2 : jm]), 0, "Expected all skills refunded on respec=True import")

        # SoloBarb should no longer appear as importable into camp-test-1
        cands_after = self.hub.list_importable_chars("camp-test-1")
        self.assertNotIn("SoloBarb", {c["char_name"] for c in cands_after})
        self.assertIn("LivePal", {c["char_name"] for c in cands_after})

    # ── 3. Launcher-Level Respec on Solo Character ──────────────────────────────

    def test_respec_solo_profile_char(self):
        solo_dir = os.path.join(self.hub.profiles_dir, "solo")
        p = self._make_sample_char(solo_dir, "SoloSorc", class_id=1, level=16)
        res = self.hub.respec_profile_char("solo", "SoloSorc", reset_stats=True)
        self.assertEqual(res["char_name"], "SoloSorc")
        with open(p, "rb") as f:
            raw = f.read()
        self.assertEqual(cm.calc_d2s_checksum(raw), struct.unpack_from("<I", raw, 12)[0])
        _, if_, jm = cm.locate_sections(raw)
        self.assertEqual(sum(raw[if_ + 2 : jm]), 0)

    # ── 4. Host Reachability Test & Reusable D2RTcpGuard ────────────────────────

    def test_host_reachability_probe_and_tcp_guard(self):
        from castalia_hub.tcp_guard import D2RTcpGuard

        # Start a local mock D2R listener that sends the 0xAF 0x00 greeting
        srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv_sock.bind(("127.0.0.1", 0))
        srv_sock.listen(5)
        port = srv_sock.getsockname()[1]

        def _accept_once():
            try:
                conn, _ = srv_sock.accept()
                conn.sendall(b"\xaf\x00")
                conn.close()
            except Exception:
                pass

        t = threading.Thread(target=_accept_once, daemon=True)
        t.start()
        try:
            res = self.hub.test_host_reachability(f"127.0.0.1:{port}")
            self.assertTrue(res["reachable"])
            self.assertTrue(res["d2r_greeting"])
            self.assertIsInstance(res["latency_ms"], int)
        finally:
            srv_sock.close()
            t.join(timeout=2.0)

        # Closed port should report reachable=False cleanly
        res_bad = self.hub.test_host_reachability("127.0.0.1:1")
        self.assertFalse(res_bad["reachable"])

        # Verify D2RTcpGuard is importable from castalia_hub.tcp_guard
        g = D2RTcpGuard("127.0.0.1", 0, "127.0.0.1", 4000)
        self.assertEqual(g.target_port, 4000)

    # ── 5. Local UI Server HTTP Endpoints ───────────────────────────────────────

    def test_ui_server_new_endpoints(self):
        solo_dir = os.path.join(self.hub.profiles_dir, "solo")
        src_solo = self._make_sample_char(solo_dir, "HttpBarb", class_id=4, level=19)

        srv = start_ui_server(self.hub, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        token = srv.auth_token
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        try:
            def _req(method, path, body=None):
                data = json.dumps(body).encode("utf-8") if body is not None else None
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{path}",
                    data=data,
                    method=method,
                    headers={"X-Castalia-Token": token, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            st, cands = _req("GET", "/local/importable-chars?campaign_id=camp-http-1")
            self.assertEqual(st, 200)
            self.assertIn("HttpBarb", {c["char_name"] for c in cands})

            st, imp = _req("POST", "/local/import-char", {
                "campaign_id": "camp-http-1",
                "source_path": src_solo,
                "respec": True,
            })
            self.assertEqual(st, 200)
            self.assertEqual(imp["char_name"], "HttpBarb")

            st, rsp = _req("POST", "/local/respec-char", {
                "target": "solo",
                "char_name": "HttpBarb",
                "reset_stats": True,
            })
            self.assertEqual(st, 200)
            self.assertEqual(rsp["char_name"], "HttpBarb")

            # Clone campaign char -> solo with _Solo rename (campaign save must remain untouched!)
            camp_d2s = os.path.join(self.hub.profile_dir_for("camp-http-1"), "HttpBarb.d2s")
            with open(camp_d2s, "rb") as f:
                camp_bytes_before = f.read()
            st, cloned = _req("POST", "/local/clone-to-solo", {
                "campaign_id": "camp-http-1",
                "char_name": "HttpBarb",
            })
            self.assertEqual(st, 201)
            self.assertEqual(cloned["char_name"], "HttpBarb_Solo")
            with open(camp_d2s, "rb") as f:
                self.assertEqual(f.read(), camp_bytes_before)

            # Delete solo clone without touching campaign save
            st, dres = _req("POST", "/local/delete-solo-char", {"char_name": "HttpBarb_Solo"})
            self.assertEqual(st, 200)
            self.assertEqual(dres["deleted"], "HttpBarb_Solo")
            self.assertFalse(os.path.exists(os.path.join(self.hub.profile_dir_for("solo"), "HttpBarb_Solo.d2s")))
            self.assertTrue(os.path.exists(camp_d2s))

            st, probe = _req("POST", "/local/test-host", {"address": "127.0.0.1:1"})
            self.assertEqual(st, 200)
            self.assertFalse(probe["reachable"])

            st, lres = _req("POST", "/local/launch", {"target": "solo", "dry_run": True})
            self.assertEqual(st, 200)
            self.assertEqual(lres["profile_id"], "solo")

            # Heartbeat updates server timestamp and reports active_session=False
            st, hb = _req("POST", "/local/heartbeat", {})
            self.assertEqual(st, 200)
            self.assertTrue(hb["ok"])
            self.assertFalse(hb["active_session"])
            self.assertTrue(srv.client_connected)
            self.assertGreater(srv.last_heartbeat, 0.0)

            # Static guard: index.html must use SESSION_TOKEN, never undefined TOKEN
            with open(os.path.join(REPO_ROOT, "castalia_hub", "static", "index.html"), "r", encoding="utf-8") as f:
                idx_html = f.read()
            import re
            self.assertNotRegex(idx_html, r"\bTOKEN\b", "index.html must reference SESSION_TOKEN, not undefined TOKEN")
            self.assertIn("/local/heartbeat", idx_html)
            self.assertIn("/local/shutdown", idx_html)
            self.assertIn("/local/update-launcher", idx_html)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_launcher_self_update_detects_verifies_and_applies(self):
        import hashlib
        import zipfile

        # Build a fake installed app_root (no .git directory)
        fake_app = os.path.join(self.tmp.name, "installed_app")
        os.makedirs(os.path.join(fake_app, "bin"), exist_ok=True)
        os.makedirs(os.path.join(fake_app, "castalia_hub", "__pycache__"), exist_ok=True)
        with open(os.path.join(fake_app, "bin", "d2r-launcher"), "w") as f:
            f.write("# old launcher\n")
        with open(os.path.join(fake_app, "castalia_hub", "__pycache__", "stale.pyc"), "wb") as f:
            f.write(b"stale")
        with open(os.path.join(fake_app, "launcher_version.json"), "w") as f:
            json.dump({"version": "0.9.9"}, f)

        # Build a fake castalia-launcher-win64.zip + .sha256
        zip_path = os.path.join(self.tmp.name, "castalia-launcher-win64.zip")
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("app/bin/d2r-launcher", "# new launcher v0.10.0\n")
            zf.writestr("app/launcher_version.json", json.dumps({"version": "0.10.0"}))
        with open(zip_path, "rb") as f:
            good_sha = hashlib.sha256(f.read()).hexdigest()
        sha_path = os.path.join(self.tmp.name, "castalia-launcher-win64.zip.sha256")
        with open(sha_path, "w") as f:
            f.write(f"{good_sha}  castalia-launcher-win64.zip\n")

        # Mock releases cache to return v0.10.0 pointing at our local file:// zip
        self.hub._releases_cache = (
            1e18,
            [{
                "version": "0.10.0",
                "tag": "v0.10.0",
                "published_at": "2026-11-30T00:00:00Z",
                "zip_url": None,
                "sha_url": None,
                "launcher_zip_url": f"file://{zip_path}",
                "launcher_sha_url": f"file://{sha_path}",
                "cached": False,
            }],
        )

        # 1. Semver check: 0.10.0 > 0.9.9
        info = self.hub.get_launcher_update_info(app_root=fake_app)
        self.assertTrue(info["supported"])
        self.assertTrue(info["available"])
        self.assertEqual(info["current_version"], "0.9.9")
        self.assertEqual(info["latest_version"], "0.10.0")

        # 2. Git checkout guard: refuses self-update when .git exists
        git_info = self.hub.get_launcher_update_info(app_root=REPO_ROOT)
        self.assertFalse(git_info["supported"])
        self.assertFalse(git_info["available"])
        with self.assertRaises(RuntimeError):
            self.hub.apply_launcher_update(app_root=REPO_ROOT, zip_url=f"file://{zip_path}")

        # 3. Bad SHA-256 must reject the archive
        bad_sha_path = os.path.join(self.tmp.name, "bad.sha256")
        with open(bad_sha_path, "w") as f:
            f.write("0" * 64 + "  castalia-launcher-win64.zip\n")
        with self.assertRaises(RuntimeError):
            self.hub.apply_launcher_update(
                app_root=fake_app,
                zip_url=f"file://{zip_path}",
                sha_url=f"file://{bad_sha_path}",
                target_version="0.10.0",
            )

        # 4. Valid SHA-256 applies update in place and clears stale __pycache__
        res = self.hub.apply_launcher_update(
            app_root=fake_app,
            zip_url=f"file://{zip_path}",
            sha_url=f"file://{sha_path}",
            target_version="0.10.0",
        )
        self.assertTrue(res["updated"])
        self.assertEqual(res["version"], "0.10.0")
        with open(os.path.join(fake_app, "bin", "d2r-launcher")) as f:
            self.assertIn("new launcher v0.10.0", f.read())
        self.assertFalse(os.path.exists(os.path.join(fake_app, "castalia_hub", "__pycache__")))
        after_info = self.hub.get_launcher_update_info(app_root=fake_app)
        self.assertFalse(after_info["available"])

    def test_global_keybinds_captured_and_inherited_by_new_campaigns(self):
        live_dir = self.hub.config["d2r_save_dir"]
        os.makedirs(live_dir, exist_ok=True)
        # Seed live save dir with a real custom .key, a real .ctl, and a 0-byte stub .ctlo
        key_bytes = b"CASTALIA_CUSTOM_KEYBINDS_1382" + b"\x01" * 100
        ctl_bytes = b"CASTALIA_CUSTOM_CTL_900" + b"\x02" * 50
        with open(os.path.join(live_dir, "MainSorc.key"), "wb") as f:
            f.write(key_bytes)
        with open(os.path.join(live_dir, "MainSorc0.ctlo"), "wb") as f:
            f.write(ctl_bytes)
        with open(os.path.join(live_dir, "EmptyStub0.ctlo"), "wb") as f:
            f.write(b"")  # 0-byte D2R stub must be ignored

        # End-of-session sync captures global keybinds automatically
        self.hub._sync_live_to_profile("solo")
        self.assertTrue(os.path.isfile(self.hub.global_keybinds_key))
        self.assertTrue(os.path.isfile(self.hub.global_keybinds_ctl))
        with open(self.hub.global_keybinds_key, "rb") as f:
            self.assertEqual(f.read(), key_bytes)
        with open(self.hub.global_keybinds_ctl, "rb") as f:
            self.assertEqual(f.read(), ctl_bytes)

        # New drop-in character in a new campaign automatically inherits .key/.keyo/.ctl/.ctlo
        self.hub.create_dropin_char("camp-keybind-test", "NewPaladin", "pal", 25, "a3n")
        camp_dir = self.hub.profile_dir_for("camp-keybind-test")
        for fn, expected in [
            ("NewPaladin.key", key_bytes),
            ("NewPaladin0.keyo", key_bytes),
            ("NewPaladin.ctl", ctl_bytes),
            ("NewPaladin0.ctlo", ctl_bytes),
        ]:
            p = os.path.join(camp_dir, fn)
            self.assertTrue(os.path.isfile(p), f"Missing inherited keybind file: {fn}")
            with open(p, "rb") as f:
                self.assertEqual(f.read(), expected)

        # Existing character's own custom .key must NOT be overwritten on swap_to_profile
        custom_pal_key = b"PALADIN_SPECIFIC_KEYBINDS"
        with open(os.path.join(camp_dir, "NewPaladin.key"), "wb") as f:
            f.write(custom_pal_key)
        self.hub.swap_to_profile("camp-keybind-test")
        with open(os.path.join(live_dir, "NewPaladin.key"), "rb") as f:
            self.assertEqual(f.read(), custom_pal_key)

    def test_steam_library_vdf_parsing(self):
        vdf = os.path.join(self.tmp.name, "libraryfolders.vdf")
        with open(vdf, "w", encoding="utf-8") as f:
            f.write(
                '"libraryfolders"\n{\n'
                '  "0"\n  {\n    "path"\t\t"C:\\\\Program Files (x86)\\\\Steam"\n  }\n'
                '  "1"\n  {\n    "path"\t\t"G:\\\\MyGames\\\\SteamLib"\n  }\n'
                '}\n'
            )
        cands = CastaliaHub._parse_steam_library_vdf(vdf)
        self.assertEqual(len(cands), 2)
        self.assertTrue(cands[1].endswith("Diablo II Resurrected"))
        self.assertIn("G:\\MyGames\\SteamLib", cands[1])

    def test_uninstall_castalia_preserves_other_mods_and_optional_saves(self):
        # Use a completely isolated temp D2R game dir & hub dir (never touches real game_dir!)
        fake_game_dir = os.path.join(self.tmp.name, "fake_d2r")
        fake_hub_dir = os.path.join(self.tmp.name, "fake_hub")
        cast_mod = os.path.join(fake_game_dir, "mods", "castalia", "castalia.mpq")
        other_mod = os.path.join(fake_game_dir, "mods", "othermod", "othermod.mpq")
        os.makedirs(cast_mod, exist_ok=True)
        os.makedirs(other_mod, exist_ok=True)
        with open(os.path.join(cast_mod, "test.txt"), "w") as f:
            f.write("castalia")
        with open(os.path.join(other_mod, "keep.txt"), "w") as f:
            f.write("other")

        cast_save_dir = os.path.join(self.tmp.name, "Saved Games", "Diablo II Resurrected", "mods", "castalia")
        vanilla_save = os.path.join(self.tmp.name, "Saved Games", "Diablo II Resurrected", "VanillaHero.d2s")
        os.makedirs(cast_save_dir, exist_ok=True)
        with open(os.path.join(cast_save_dir, "CastHero.d2s"), "wb") as f:
            f.write(b"CAST")
        with open(vanilla_save, "wb") as f:
            f.write(b"VANILLA")

        unins_hub = CastaliaHub(
            data_dir=fake_hub_dir,
            api_url="http://127.0.0.1:8787",
            d2r_game_dir=fake_game_dir,
            d2r_save_dir=cast_save_dir,
        )

        # 1. Uninstall keeping saves (default)
        res1 = unins_hub.uninstall_castalia(delete_saves=False)
        self.assertTrue(res1["ok"])
        self.assertTrue(res1["kept_saves"])
        self.assertFalse(os.path.exists(os.path.join(fake_game_dir, "mods", "castalia")))
        self.assertTrue(os.path.isfile(os.path.join(other_mod, "keep.txt")))
        self.assertTrue(os.path.isfile(os.path.join(cast_save_dir, "CastHero.d2s")))
        self.assertTrue(os.path.isfile(vanilla_save))

        # 2. Uninstall with delete_saves=True removes mods/castalia saves but NEVER vanilla saves
        res2 = unins_hub.uninstall_castalia(delete_saves=True)
        self.assertTrue(res2["ok"])
        self.assertFalse(res2["kept_saves"])
        self.assertFalse(os.path.exists(cast_save_dir))
        self.assertTrue(os.path.isfile(vanilla_save))

    def test_d2rloader_min_version_enforces_1_4_2(self):
        self.assertEqual(CastaliaHub.MIN_D2RLOADER_VERSION, (1, 4, 2))
        self.assertEqual(CastaliaHub.check_d2rloader_compat("1.4.1-beta"), "too_old")
        self.assertTrue(CastaliaHub.is_d2rloader_outdated("1.4.1-beta"))
        self.assertEqual(CastaliaHub.check_d2rloader_compat("1.4.2-beta"), "ok")
        self.assertFalse(CastaliaHub.is_d2rloader_outdated("1.4.2-beta"))
        self.assertEqual(CastaliaHub.check_d2rloader_compat("1.5.0"), "too_new")
        self.assertIn("1.4.2-beta", CastaliaHub.D2RLOADER_DOWNLOAD_URL)

    def test_release_notes_validator_and_discord_truncation(self):
        from castalia_hub.release_notes import (
            compute_delta_releases,
            truncate_for_discord,
            validate_release_notes,
        )

        good = (
            "### 🐛 Bug Fixes & Polish\n"
            "- **Live Skill Charge Display:** Equipped Self-Repair items update tooltips live.\n"
            "### 🖥️ Launcher & Co-Op\n"
            "- **Delta Release Notes:** Shows only the versions between your old and new install."
        )
        errs, warns = validate_release_notes(good)
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

        # Non-canonical heading rejected
        bad_hdr, _ = validate_release_notes("### Random Stuff\n- **Thing:** Broken.")
        self.assertTrue(any("Non-canonical section heading" in e for e in bad_hdr))

        # Internal jargon rejected unless allow_technical=True
        jargon = "### 🐛 Bug Fixes & Polish\n- Fixed IFLAG_STARTITEM in server_module.cpp (a1b2c3d)."
        bad_jargon, _ = validate_release_notes(jargon)
        self.assertTrue(len(bad_jargon) >= 2)
        ok_override, _ = validate_release_notes(jargon, allow_technical=True)
        self.assertEqual(ok_override, [])

        # Hard length cap (1800 chars) rejected
        too_long = "### ✨ Highlights\n" + ("- **Item:** " + ("x" * 100) + "\n") * 20
        bad_len, _ = validate_release_notes(too_long)
        self.assertTrue(any("1800" in e for e in bad_len))

        # Discord smart truncation preserves line boundaries and adds URL
        big_body = "\n".join(f"- **Bullet {i}:** " + ("a" * 80) for i in range(60))
        clipped = truncate_for_discord(big_body, "https://example.com/v1.2.9", max_chars=3500)
        self.assertLessEqual(len(clipped), 3500)
        self.assertIn("https://example.com/v1.2.9", clipped)
        self.assertNotIn("…", clipped.splitlines()[0])

        # Delta release selector returns strictly (from_ver, to_ver] newest-first
        rels = [
            {"version": "1.2.9", "body": "n9"},
            {"version": "1.2.8", "body": "n8"},
            {"version": "1.2.7", "body": "n7"},
            {"version": "1.2.5", "body": "n5"},
            {"version": "1.2.4", "body": "n4"},
        ]
        delta = compute_delta_releases(rels, from_ver="1.2.4", to_ver="1.2.8")
        self.assertEqual([r["version"] for r in delta], ["1.2.8", "1.2.7", "1.2.5"])
        single = compute_delta_releases(rels, from_ver=None, to_ver="1.2.8")
        self.assertEqual([r["version"] for r in single], ["1.2.8"])

    def test_mark_notes_seen_persists_to_config(self):
        res = self.hub.mark_notes_seen("v1.2.8")
        self.assertEqual(res["last_seen_notes_version"], "1.2.8")
        self.assertEqual(self.hub.get_config().get("last_seen_notes_version"), "1.2.8")


if __name__ == "__main__":
    unittest.main()
