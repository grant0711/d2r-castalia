import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from castalia_hub.core import CastaliaHub
from castalia_hub.d2s_telemetry import generate_dropin_character, parse_d2s_telemetry
from castalia_hub.local_server import start_local_api_server


class TestCampaignHub(unittest.TestCase):
    def setUp(self):
        self._prev_api_quiet = os.environ.get("CASTALIA_API_QUIET")
        os.environ["CASTALIA_API_QUIET"] = "1"
        self.tmp = tempfile.mkdtemp(prefix="castalia_hub_test_")
        self.db_path = os.path.join(self.tmp, "campaigns.db")
        self.game_dir = os.path.join(self.tmp, "game")
        self.save_dir = os.path.join(self.tmp, "live_saves")
        self.hub_dir = os.path.join(self.tmp, "hub_data")
        os.makedirs(os.path.join(self.game_dir, "mods", "castalia", "castalia.mpq"), exist_ok=True)
        os.makedirs(self.save_dir, exist_ok=True)
        with open(os.path.join(self.game_dir, "mods", "castalia", "castalia.mpq", "castalia_version.json"), "w") as f:
            json.dump({"version": "0.3.0"}, f)
        with open(os.path.join(self.save_dir, "Settings.json"), "w") as f:
            f.write('{"volume": 100}\n')

        self.srv, self.db = start_local_api_server(self.db_path, host="127.0.0.1", port=0)
        self.port = self.srv.server_address[1]
        self.api_url = f"http://127.0.0.1:{self.port}"
        self.srv_thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.srv_thread.start()

        self.hub = CastaliaHub(
            data_dir=self.hub_dir,
            api_url=self.api_url,
            d2r_game_dir=self.game_dir,
            d2r_save_dir=self.save_dir,
        )
        # Never allow unit tests to make live external HTTP calls to GitHub Releases.
        self.hub.fetch_github_releases = lambda *a, **k: []

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self._prev_api_quiet is None:
            os.environ.pop("CASTALIA_API_QUIET", None)
        else:
            os.environ["CASTALIA_API_QUIET"] = self._prev_api_quiet

    def test_dropin_generation_and_d2s_telemetry_parsing(self):
        pdir = self.hub.profile_dir_for("test-camp")
        telem = generate_dropin_character(pdir, "Lyra", "sor", 48, "a3nm")
        self.assertEqual(telem["char_name"], "Lyra")
        self.assertEqual(telem["char_class"], "sor")
        self.assertEqual(telem["char_level"], 48)
        self.assertEqual(telem["char_wp"], "a3nm")
        self.assertFalse(telem["hell_baal_cleared"])
        self.assertTrue(os.path.isfile(os.path.join(pdir, "Lyra.d2s")))

        # Verify Level 1 fresh starting character generation (ready for Multiplayer immediately + 3,500 starter gold)
        lvl1_telem = generate_dropin_character(pdir, "FreshPal", "pal", 1, "a1n")
        self.assertEqual(lvl1_telem["char_level"], 1)
        self.assertEqual(lvl1_telem["char_wp"], "a1n")
        self.assertEqual(lvl1_telem["starter_gold"], 3500)
        self.assertFalse(lvl1_telem["hell_baal_cleared"])
        self.assertTrue(os.path.isfile(os.path.join(pdir, "FreshPal.d2s")))
        from mod_builder.char_manager import inspect_character_d2s
        inspected = inspect_character_d2s(os.path.join(pdir, "FreshPal.d2s"))
        self.assertEqual(inspected["inv_gold"], 3500)

        # Verify Hell Baal completion detection on an 'all' character
        baal_telem = generate_dropin_character(pdir, "Champion", "pal", 75, "all")
        self.assertTrue(baal_telem["hell_baal_cleared"])

        # Re-parse via parse_d2s_telemetry directly
        reparsed = parse_d2s_telemetry(os.path.join(pdir, "Lyra.d2s"))
        self.assertEqual(reparsed["char_level"], 48)
        self.assertEqual(reparsed["char_wp"], "a3nm")

    def test_crash_safe_per_campaign_save_swapper(self):
        # Seed a pre-existing solo save in live_saves
        with open(os.path.join(self.save_dir, "SoloHero.d2s"), "wb") as f:
            f.write(b"SOLO_DATA")

        # Seed a character in campaign-A profile
        camp_a = self.hub.profile_dir_for("camp-a")
        with open(os.path.join(camp_a, "CampAHero.d2s"), "wb") as f:
            f.write(b"CAMPA_V1")

        # Swap to camp-a -> SoloHero migrated to profiles/solo, Settings.json preserved
        self.hub.swap_to_profile("camp-a")
        self.assertTrue(os.path.isfile(os.path.join(self.save_dir, "Settings.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.save_dir, "CampAHero.d2s")))
        self.assertFalse(os.path.isfile(os.path.join(self.save_dir, "SoloHero.d2s")))
        self.assertTrue(os.path.isfile(os.path.join(self.hub.profile_dir_for("solo"), "SoloHero.d2s")))

        # Simulate in-game progress & sudden PC crash (active_profile.json stays on disk!)
        with open(os.path.join(self.save_dir, "CampAHero.d2s"), "wb") as f:
            f.write(b"CAMPA_V2_AFTER_PLAY")

        # Next swap to solo must first recover CAMPA_V2_AFTER_PLAY back to profiles/campaign-camp-a/
        self.hub.swap_to_profile("solo")
        with open(os.path.join(camp_a, "CampAHero.d2s"), "rb") as f:
            self.assertEqual(f.read(), b"CAMPA_V2_AFTER_PLAY")
        self.assertTrue(os.path.isfile(os.path.join(self.save_dir, "SoloHero.d2s")))
        self.assertFalse(os.path.isfile(os.path.join(self.save_dir, "CampAHero.d2s")))
        self.hub.sync_back_active_profile()
        self.assertFalse(os.path.isfile(self.hub.active_profile_path))

    def test_full_campaign_api_lifecycle_and_auth_gating(self):
        # 1. Host creates a 2-seat campaign pinned to v0.3.0
        created = self.hub.create_campaign({
            "title": "Thursday Pilgrimage",
            "description": "Grounded co-op run",
            "ruleset": "standard",
            "campaign_mode": "pilgrimage",
            "castalia_version": "0.3.0",
            "current_level": 1,
            "current_wp": "a1n",
            "max_seats": 2,
            "schedule_text": "Thu 8 PM EST",
            "next_session_utc": "2026-11-26T20:00:00Z",
            "recurrence_days": 7,
        })
        cid = created["campaign"]["id"]
        self.assertEqual(created["campaign"]["castalia_version"], "0.3.0")
        self.hub.end_session(cid, current_level=48, current_wp="a3nm", next_session_utc="2026-11-26T20:00:00Z")

        # 2. Go live with Game ID -> public GET must NOT leak live_join_info
        self.hub.go_live(cid, "CST-4821")
        intent_path = self.hub.write_launch_intent(self.hub.get_campaign(cid), is_host=True)
        with open(intent_path, "r", encoding="utf-8") as f:
            intent = json.load(f)
        self.assertEqual(intent["mode"], "host")
        self.assertTrue(intent["game_name"].startswith("Cas-A3NM-"))
        self.assertLessEqual(len(intent["game_name"]), 15)
        self.assertLessEqual(len(intent["description"]), 31)
        self.assertIn("d2r-castalia", intent["description"])
        self.assertEqual(intent["difficulty"], 1)  # a3nm -> Nightmare (1)
        self.assertEqual(intent["max_players"], 2)
        self.assertFalse(intent["unlisted"])
        self.assertFalse(intent["lan_only"])
        self.hub.write_launch_intent(None, False)
        self.assertFalse(os.path.exists(intent_path))

        pub_list = self.hub.list_campaigns()
        self.assertEqual(len(pub_list), 1)
        self.assertIsNone(pub_list[0]["live_join_info"])

        # Host sees live_join_info
        host_view = self.hub.get_campaign(cid)
        self.assertEqual(host_view["live_join_info"], "CST-4821")

        # 3. Second hub (different player) cannot see live_join_info until RSVPed
        p2_hub = CastaliaHub(
            data_dir=os.path.join(self.tmp, "p2_hub"),
            api_url=self.api_url,
            d2r_game_dir=self.game_dir,
            d2r_save_dir=os.path.join(self.tmp, "p2_saves"),
        )
        self.assertIsNone(p2_hub.get_campaign(cid)["live_join_info"])

        telem = p2_hub.create_dropin_char(cid, "Lyra", "sor", 48, "a3nm")
        p2_rsvp = p2_hub.rsvp_campaign(
            cid,
            char_name=telem["char_name"],
            char_class=telem["char_class"],
            join_mode="drop_in",
            char_level=telem["char_level"],
            char_wp=telem["char_wp"],
            build_summary="Lightning / Conduction",
            player_name="Alex",
        )
        self.assertEqual(p2_rsvp["rsvp"]["status"], "confirmed")
        self.assertEqual(p2_hub.get_campaign(cid)["live_join_info"], "CST-4821")

        # 4. Telemetry update & end-session rollover (+7 days)
        p2_hub.send_telemetry(cid, {
            "char_name": "Lyra",
            "char_class": "sor",
            "char_level": 52,
            "char_wp": "a4nm",
            "build_summary": "Spearbolt / Conduction",
        })
        ended = self.hub.end_session(cid, current_level=52, current_wp="a4nm")
        self.assertEqual(ended["current_level"], 52)
        self.assertEqual(ended["current_wp"], "a4nm")
        self.assertIsNone(ended["next_session_utc"])
        self.assertIsNone(ended["live_join_info"])
        self.assertEqual(ended["rsvps"][0]["char_level"], 52)
        self.assertEqual(ended["rsvps"][0]["build_summary"], "Spearbolt / Conduction")

        # 5. Complete campaign -> appears in Hall of Heroes
        self.hub.complete_campaign(cid, summary="Hell Baal fell in 8 sessions!", death_count=9, sessions_played=8)
        ch = self.hub.list_chronicles()
        self.assertEqual(len(ch), 1)
        self.assertEqual(ch[0]["death_count"], 9)
        self.assertEqual(len(ch[0]["party_roster"]), 1)

        # 6. Host delete campaign (non-host rejected; host succeeds)
        with self.assertRaises(RuntimeError):
            p2_hub.delete_campaign(cid)
        del_res = self.hub.delete_campaign(cid)
        self.assertEqual(del_res["deleted"], cid)
        self.assertEqual(len(self.hub.list_campaigns()), 0)
        self.assertIsNone(self.hub.get_token(cid, "host_token"))

    def test_playit_host_port_parsing_and_d2rloader_toml_port_sync(self):
        self.assertEqual(CastaliaHub.parse_host_port("147.185.221.21:14322"), ("147.185.221.21", 14322))
        self.assertEqual(CastaliaHub.parse_host_port("my-tunnel.gl.at.ply.gg:25565"), ("my-tunnel.gl.at.ply.gg", 25565))
        self.assertEqual(CastaliaHub.parse_host_port("99.184.66.94"), ("99.184.66.94", 4000))

        toml_dir = os.path.join(self.game_dir, "d2rloader", "config")
        os.makedirs(toml_dir, exist_ok=True)
        toml_path = os.path.join(toml_dir, "d2rloader.toml")
        with open(toml_path, "w", encoding="utf-8") as f:
            f.write("[d2rloader.advanced]\ngame_port = 4000\nautomatic_port_mapping = false\n")

        prev = self.hub.set_d2rloader_game_port(14322)
        self.assertEqual(prev, 4000)
        with open(toml_path, "r", encoding="utf-8") as f:
            self.assertIn("game_port = 14322", f.read())

        self.hub.set_d2rloader_game_port(prev)
        with open(toml_path, "r", encoding="utf-8") as f:
            self.assertIn("game_port = 4000", f.read())

    def test_cli_json_smoke(self):
        cli = os.path.join(REPO_ROOT, "bin", "d2r-campaign")
        res = subprocess.run(
            [
                sys.executable, cli,
                "--api", self.api_url,
                "--data-dir", self.hub_dir,
                "--json",
                "create",
                "--title", "CLI One Shot",
                "--ruleset", "oneshot",
                "--version", "0.3.0",
                "--level", "60",
                "--wp", "a1h",
            ],
            capture_output=True, text=True, check=True,
        )
        created = json.loads(res.stdout)
        cid = created["campaign"]["id"]
        self.assertEqual(created["campaign"]["current_level"], 60)

        res2 = subprocess.run(
            [sys.executable, cli, "--api", self.api_url, "--data-dir", self.hub_dir, "--json", "list"],
            capture_output=True, text=True, check=True,
        )
        items = json.loads(res2.stdout)
        self.assertTrue(any(x["id"] == cid for x in items))

    def test_unique_char_name_per_campaign(self):
        c1 = self.hub.create_campaign({"title": "Unique Name Test 1", "castalia_version": "0.3.0"})["campaign"]["id"]
        c2 = self.hub.create_campaign({"title": "Unique Name Test 2", "castalia_version": "0.3.0"})["campaign"]["id"]

        r1 = self.hub.rsvp_campaign(c1, char_name="Thor", char_class="bar")
        self.assertEqual(r1["rsvp"]["char_name"], "Thor")

        # Duplicate name (case-insensitive) in the same campaign must fail with 409
        with self.assertRaises(RuntimeError) as ctx:
            self.hub.rsvp_campaign(c1, char_name="thor", char_class="pal")
        self.assertIn("409", str(ctx.exception))
        self.assertIn("already taken", str(ctx.exception))

        # Same name in a different campaign is allowed
        r2 = self.hub.rsvp_campaign(c2, char_name="Thor", char_class="bar")
        self.assertEqual(r2["rsvp"]["char_name"], "Thor")

        # Cancelling frees the name in c1
        self.hub.cancel_rsvp(c1)
        r3 = self.hub.rsvp_campaign(c1, char_name="thor", char_class="pal")
        self.assertEqual(r3["rsvp"]["char_name"], "thor")

        # Host kicking an earlier RSVP after overwriting local rsvp_token must use host_token (not 403)
        r4 = self.hub.rsvp_campaign(c1, char_name="Odin", char_class="pal")
        self.assertEqual(r4["rsvp"]["char_name"], "Odin")
        kicked = self.hub.cancel_rsvp(c1, rsvp_id=r3["rsvp"]["id"])
        self.assertEqual(kicked["cancelled"], r3["rsvp"]["id"])

    def test_security_guards_path_sanitization_and_ui_csrf(self):
        import re as _re
        import urllib.error
        import urllib.request
        from castalia_hub.ui_server import start_ui_server

        # Path traversal neutralization in profile_id_for
        self.assertEqual(self.hub.profile_id_for("../../etc/passwd"), "campaign-etcpasswd")
        self.assertEqual(self.hub.profile_id_for("solo"), "solo")

        # UI server requires per-session X-Castalia-Token & blocks bad Origin
        ui_srv = start_ui_server(self.hub, host="127.0.0.1", port=0)
        port = ui_srv.server_address[1]
        t = threading.Thread(target=ui_srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"
            # Missing token -> 403
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"{base}/local/state")
            self.assertEqual(ctx.exception.code, 403)

            # Fetch HTML to get injected session token
            html_body = urllib.request.urlopen(f"{base}/").read().decode("utf-8")
            m = _re.search(r'name="castalia-token"\s+content="([0-9a-f]+)"', html_body)
            self.assertIsNotNone(m)
            tok = m.group(1)

            # Valid token -> 200
            req = urllib.request.Request(f"{base}/local/state", headers={"X-Castalia-Token": tok})
            st = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
            self.assertIn("config", st)

            # Bad Origin -> 403 even with token
            bad_req = urllib.request.Request(
                f"{base}/local/state",
                headers={"X-Castalia-Token": tok, "Origin": "https://evil.example"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx2:
                urllib.request.urlopen(bad_req)
            self.assertEqual(ctx2.exception.code, 403)
        finally:
            ui_srv.shutdown()
            ui_srv.server_close()

    def test_live_state_lobby_and_in_game_transitions(self):
        import time
        c = self.hub.create_campaign({"title": "Presence Test", "castalia_version": "0.5.0"})["campaign"]
        cid = c["id"]
        self.hub.config["host_connect_address"] = "playit.example:12345"

        # 1. Host launches D2R -> LIVE IN LOBBY
        live_lobby = self.hub.go_live(cid, "playit.example:12345", live_state="lobby")
        self.assertEqual(live_lobby["status"], "live")
        self.assertEqual(live_lobby["live_state"], "lobby")

        # 2. Log tailer transitions lobby -> in_game -> lobby -> in_game across multiple games
        log_dir = os.path.join(self.game_dir, "d2rloader", "logs")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "d2rloader.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("[INFO] D2RLoader started\n")

        stop_evt = threading.Event()
        ready_evt = threading.Event()
        tail_t = threading.Thread(
            target=self.hub._tail_d2rloader_log_for_game_id,
            args=(cid, stop_evt, [], "lobby", "playit.example:12345"),
            kwargs={"ready_event": ready_evt, "poll_interval": 0.05},
            daemon=True,
        )
        tail_t.start()
        self.assertTrue(ready_evt.wait(timeout=3.0), "Log tailer did not initialize offset in time")
        try:
            def _wait_state(expected: str, timeout: float = 5.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    cur = self.hub.get_campaign(cid)
                    if cur.get("live_state") == expected:
                        return cur
                    time.sleep(0.02)
                return self.hub.get_campaign(cid)

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[HOST TRACE] attempt=1 +1457ms Starting TCP/IP listener: native_port=4000 effective_port=4000 tcp_ip_host=true\n")
            cur = _wait_state("in_game")
            self.assertEqual(cur["live_state"], "in_game")
            self.assertEqual(cur["live_join_info"], "playit.example:12345")

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[HOST TRACE] attempt=1 +1597746ms Active game shutdown requested.\n")
                f.write("[HOST TRACE] attempt=1 +1598029ms Host state stopped and cleared.\n")
            cur = _wait_state("lobby")
            self.assertEqual(cur["live_state"], "lobby")

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[HOST TRACE] attempt=2 +853ms Starting TCP/IP listener: native_port=4000 effective_port=4000 tcp_ip_host=true\n")
            cur = _wait_state("in_game")
            self.assertEqual(cur["live_state"], "in_game")

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[INFO] System leave suppressed: reason=local unitId=1\n")
            cur = _wait_state("lobby")
            self.assertEqual(cur["live_state"], "lobby")

            # Local single-player join (no TCP/IP listener) -> local_game (NOT hosting!)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[INFO] System join suppressed: reason=local unitId=1\n")
            cur = _wait_state("local_game")
            self.assertEqual(cur["live_state"], "local_game")

            # Leave local game -> back to lobby, then TCP/IP host + local join stays in_game
            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[INFO] System leave suppressed: reason=local unitId=1\n")
            cur = _wait_state("lobby")
            self.assertEqual(cur["live_state"], "lobby")

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("[HOST TRACE] attempt=3 +500ms Starting TCP/IP listener: native_port=4000 effective_port=4000 tcp_ip_host=true\n")
                f.write("[INFO] System join suppressed: reason=local unitId=1\n")
            cur = _wait_state("in_game")
            self.assertEqual(cur["live_state"], "in_game")

            # 2b. Live 30s .d2s save event refreshes current_level & current_wp in-place
            from castalia_hub.d2s_telemetry import generate_dropin_character
            generate_dropin_character(self.save_dir, "LiveSorc", "sor", 62, "a3nm")
            with open(log_path, "a", encoding="utf-8") as f:
                f.write('[INFO] Character save environment: name="LiveSorc" size=1919 checksum=0x12345678\n')
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                cur = self.hub.get_campaign(cid)
                if cur.get("current_level") == 62 and cur.get("current_wp") == "a3nm":
                    break
                time.sleep(0.02)
            self.assertEqual(cur["current_level"], 62)
            self.assertEqual(cur["current_wp"], "a3nm")
        finally:
            stop_evt.set()
            tail_t.join(timeout=3)

        # 3. End session clears live_state back to None and status to active
        ended = self.hub.end_session(cid)
        self.assertEqual(ended["status"], "active")
        self.assertIsNone(ended.get("live_state"))

    def test_create_dropin_char_enforces_d2r_no_digits_name_rules(self):
        """D2R refuses to load .d2s files whose character names contain digits, spaces, or >1 separator."""
        for bad_name in ("TESTEXP2", "Hero 1", "A", "TooLongCharacterName", "A-B_C", "1234", "-BadStart", "BadEnd_"):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for invalid D2R name {bad_name!r}"):
                self.hub.create_dropin_char("solo", bad_name, "pal", 1, "a1n")

        ok = self.hub.create_dropin_char("solo", "Valen_K", "pal", 1, "a1n")
        self.assertEqual(ok["char_name"], "Valen_K")
        self.assertTrue(os.path.isfile(os.path.join(self.hub.profile_dir_for("solo"), "Valen_K.d2s")))

    def test_solo_expedition_isolates_profile_and_stash(self):
        """Solo Expedition Mode isolates characters & shared stash into profiles/solo_expedition/."""
        # Standard solo (Expedition OFF)
        self.hub.set_solo_expedition_enabled(False)
        self.hub.create_dropin_char("solo", "StdHero", "pal", 1, "a1n")
        std_names = {c["char_name"] for c in self.hub.list_profile_chars("solo")}
        self.assertIn("StdHero", std_names)

        # Toggle Expedition ON -> isolated profiles/solo_expedition/
        self.hub.set_solo_expedition_enabled(True)
        self.assertEqual(self.hub.list_profile_chars("solo"), [])
        self.hub.create_dropin_char("solo", "ExpHero", "sor", 1, "a1n")
        exp_names = {c["char_name"] for c in self.hub.list_profile_chars("solo")}
        self.assertEqual(exp_names, {"ExpHero"})
        self.assertTrue(os.path.isfile(os.path.join(self.hub.profile_dir_for("solo_expedition"), "ExpHero.d2s")))
        self.assertFalse(os.path.isfile(os.path.join(self.hub.profile_dir_for("solo"), "ExpHero.d2s")))

        # Dry-run launch in Solo Expedition uses solo_expedition profile & isolated stash
        launch_exp = self.hub.launch_session("solo", dry_run=True)
        self.assertEqual(launch_exp["profile_id"], "solo_expedition")
        ap = self.hub._load_json(self.hub.active_profile_path, {})
        self.assertEqual(ap.get("stash_source"), "solo_expedition")
        self.assertTrue(os.path.isfile(os.path.join(self.save_dir, "ExpHero.d2s")))
        self.assertFalse(os.path.isfile(os.path.join(self.save_dir, "StdHero.d2s")))
        self.hub.sync_back_active_profile()
        self.hub._restore_solo_to_live()

        # Delete operates only on active solo profile (solo_expedition), leaving StdHero intact
        self.hub.delete_solo_char("ExpHero")
        self.assertEqual(self.hub.list_profile_chars("solo"), [])
        self.hub.set_solo_expedition_enabled(False)
        std_after = {c["char_name"] for c in self.hub.list_profile_chars("solo")}
        self.assertIn("StdHero", std_after)
        self.assertNotIn("ExpHero", std_after)

    def test_live_solo_progress_never_wiped_and_backup_recovery_works(self):
        """
        Regression test for the Lvl 16 -> Lvl 1 reset bug:
        1. Playing outside the Launcher (newer .d2s in live_dir) is merged into profiles/solo/ before swap.
        2. Deleting a character snapshots it into profiles/_backups/ so 1-click restore recovers it.
        """
        import time
        from castalia_hub.d2s_telemetry import generate_dropin_character, parse_d2s_telemetry

        self.hub.set_solo_expedition_enabled(False)
        self.hub.create_dropin_char("solo", "HammerPal", "pal", 1, "a1n")

        # Simulate playing directly via D2RLoader.exe outside the Launcher -> Level 16 in live_dir
        generate_dropin_character(self.save_dir, "HammerPal", "pal", 16, "a2n")
        live_d2s = os.path.join(self.save_dir, "HammerPal.d2s")
        future_ts = time.time() + 10.0
        os.utime(live_d2s, (future_ts, future_ts))

        # Launching via Launcher (swap_to_profile) MUST preserve Level 16, never revert to Level 1
        self.hub.swap_to_profile("solo", shared_stash=True)
        self.assertEqual(parse_d2s_telemetry(live_d2s)["char_level"], 16)
        self.hub.sync_back_active_profile()

        # Accidental delete -> automatically backed up and recoverable via restore_save_backup()
        self.hub.delete_solo_char("HammerPal")
        self.assertNotIn("HammerPal", {c["char_name"] for c in self.hub.list_profile_chars("solo")})

        baks = [b for b in self.hub.list_save_backups() if b.get("char_name") == "HammerPal" and b.get("char_level") == 16]
        self.assertTrue(baks, "Expected Level 16 HammerPal backup in profiles/_backups/")

        restored = self.hub.restore_save_backup(baks[0]["filename"], target="solo")
        self.assertEqual(restored["char_name"], "HammerPal")
        self.assertEqual(restored["char_level"], 16)
        self.assertEqual(parse_d2s_telemetry(live_d2s)["char_level"], 16)

    def test_open_party_uses_solo_profile_by_expedition_and_pilgrimage_is_always_isolated(self):
        """Open Party uses Solo/Solo-Expedition directly; Pilgrimage is always isolated."""
        self.hub.set_solo_expedition_enabled(False)
        self.hub.create_dropin_char("solo", "MySoloPal", "pal", 10, "a1n")

        # 1. Open Party (Standard) -> sees & launches profiles/solo/ + _global_stash
        open_std = self.hub.create_campaign({
            "title": "Open Standard Run",
            "campaign_mode": "open",
            "shared_stash": True,
            "expedition_mode": False,
            "castalia_version": "0.3.0",
        })
        cid_std = open_std["campaign"]["id"]
        self.assertIn("MySoloPal", {c["char_name"] for c in self.hub.list_profile_chars(cid_std)})
        res_std = self.hub.launch_session(cid_std, dry_run=True)
        self.assertEqual(res_std["profile_id"], "solo")
        self.assertEqual(self.hub._load_json(self.hub.active_profile_path, {}).get("stash_source"), "_global_stash")
        self.hub.sync_back_active_profile()

        # 2. Open Party (Expedition) -> sees & launches profiles/solo_expedition/ + isolated stash
        open_exp = self.hub.create_campaign({
            "title": "Open Expedition Run",
            "campaign_mode": "open",
            "shared_stash": True,
            "expedition_mode": True,
            "castalia_version": "0.3.0",
        })
        cid_exp = open_exp["campaign"]["id"]
        self.assertEqual(self.hub.list_profile_chars(cid_exp), [])
        self.hub.create_dropin_char(cid_exp, "MyExpSorc", "sor", 1, "a1n")
        self.assertIn("MyExpSorc", {c["char_name"] for c in self.hub.list_profile_chars(cid_exp)})
        res_exp = self.hub.launch_session(cid_exp, dry_run=True)
        self.assertEqual(res_exp["profile_id"], "solo_expedition")
        self.assertEqual(self.hub._load_json(self.hub.active_profile_path, {}).get("stash_source"), "solo_expedition")
        self.hub.sync_back_active_profile()

        # 3. Pilgrimage -> always isolated campaign-<id> profile & isolated stash
        pilg = self.hub.create_campaign({
            "title": "Pure Pilgrimage Run",
            "campaign_mode": "pilgrimage",
            "shared_stash": False,
            "expedition_mode": False,
            "castalia_version": "0.3.0",
        })
        cid_pilg = pilg["campaign"]["id"]
        self.assertEqual(self.hub.list_profile_chars(cid_pilg), [])
        res_pilg = self.hub.launch_session(cid_pilg, dry_run=True)
        self.assertEqual(res_pilg["profile_id"], f"campaign-{cid_pilg}")
        self.assertEqual(self.hub._load_json(self.hub.active_profile_path, {}).get("stash_source"), f"campaign-{cid_pilg}")
        self.hub.sync_back_active_profile()

    def test_anonymous_session_telemetry_and_summary(self):
        # 1. Verify .d2s parser exposes gold, quest progress, hardcore, and has_died
        pdir = os.path.join(self.tmp, "telem_chars")
        pre = generate_dropin_character(pdir, "TelSorc", "sor", 1, "a1n")
        self.assertEqual(pre["total_gold"], 3500)
        self.assertIn("quest_position", pre)
        self.assertIsInstance(pre["quests_completed"], int)
        self.assertFalse(pre["has_died"])

        post = generate_dropin_character(pdir, "TelSorcEnd", "sor", 4, "a1n")
        post["has_died"] = True
        post["quest_position"] = "N A1Q1 Den of Evil"
        post["quests_completed"] = 1

        # 2. Submit Solo session with incremental timeline & 2 deaths (>= 5 min non-town time -> shows feedback banner)
        sample_tl = [
            {"t": 30, "lvl": 1, "wp": "a1n", "q": "Start", "gold": 3500, "deaths": 0},
            {"t": 210, "zone": "Blood Moor", "sec": 180, "lvl": 3, "wp": "a1n", "q": "Start", "gold": 2100, "deaths": 1},
            {"t": 540, "zone": "Den of Evil", "sec": 160, "lvl": 4, "wp": "a1n", "q": "N A1Q1 Den of Evil", "gold": 2800, "deaths": 2},
        ]
        r1 = self.hub.report_anonymous_session(
            mode="solo",
            session_seconds=540,
            pre_char=pre,
            post_char=post,
            session_deaths=2,
            expedition_mode=True,
            atmosphere_addon=True,
            mod_version="1.0.8",
            timeline=sample_tl,
        )
        self.assertTrue(r1 and r1.get("ok"))
        # Pending feedback should be queued and attachable to the exact session
        pf = self.hub.get_pending_feedback()
        self.assertIsNotNone(pf)
        self.assertEqual(pf["id"], r1["id"])
        fb_res = self.hub.submit_session_feedback(
            r1["id"],
            rating="challenging_rewarding",
            note="Den of Evil felt tense at lvl 3!",
        )
        self.assertTrue(fb_res.get("ok"))
        self.assertIsNone(self.hub.get_pending_feedback())

        # Opt-out must skip submission cleanly AND toggle d2rloader.toml chat_messages = false/true
        toml_path = os.path.join(self.hub.config["d2r_game_dir"], "d2rloader", "config", "d2rloader.toml")
        os.makedirs(os.path.dirname(toml_path), exist_ok=True)
        with open(toml_path, "w", encoding="utf-8") as tf:
            tf.write("[d2rloader.developer.logs]\nenabled = true\nchat_messages = true\n")
        self.hub.update_config({"telemetry_enabled": False})
        with open(toml_path, "r", encoding="utf-8") as tf:
            self.assertIn("chat_messages = false", tf.read())
        self.assertIsNone(
            self.hub.report_anonymous_session(mode="solo", session_seconds=60, post_char=post)
        )
        self.hub.update_config({"telemetry_enabled": True})
        with open(toml_path, "r", encoding="utf-8") as tf:
            self.assertIn("chat_messages = true", tf.read())

        # 3. Verify Hub summary endpoint aggregates metrics cleanly with zero PII
        summary = self.hub.get_telemetry_summary(days=7)
        self.assertEqual(summary["unique_installs"], 1)
        self.assertEqual(summary["total_sessions"], 1)
        self.assertEqual(summary["total_play_seconds"], 540)
        self.assertEqual(summary["total_recorded_deaths"], 2)
        self.assertEqual(summary["sessions_with_death"], 1)
        self.assertEqual(summary["expedition_sessions"], 1)
        self.assertEqual(summary["by_mode"].get("solo"), 1)
        self.assertEqual(summary["by_class"].get("sor"), 1)
        self.assertEqual(summary["by_level_bucket"].get("1-5"), 1)
        self.assertEqual(summary["by_quest_position"].get("N A1Q1 Den of Evil"), 1)
        self.assertEqual(summary["by_feedback_rating"].get("challenging_rewarding"), 1)
        rec = summary["recent_sessions"][0]
        self.assertNotIn("char_name", rec)
        self.assertEqual(rec["start_level"], 1)
        self.assertEqual(rec["end_level"], 4)
        self.assertEqual(rec["start_gold"], 3500)

        # 4. A session with < 5 min non-town time (even if long in town) must NOT queue feedback banner
        r_short = self.hub.report_anonymous_session(
            mode="solo",
            session_seconds=400,
            pre_char=pre,
            post_char=post,
            timeline=[{"t": 400, "zone": "Rogue Encampment", "sec": 350}, {"t": 400, "zone": "Blood Moor", "sec": 45}],
        )
        self.assertTrue(r_short and r_short.get("ok"))
        self.assertIsNone(self.hub.get_pending_feedback())
        self.assertEqual(rec["session_deaths"], 2)
        self.assertEqual(len(rec["timeline"]), 3)
        self.assertEqual(rec["timeline"][1]["deaths"], 1)
        self.assertEqual(rec["feedback_rating"], "challenging_rewarding")
        self.assertIn("Den of Evil", rec["feedback_note"])

    def test_pilgrimage_pending_sync_recovers_from_offline_exit_and_still_catches_tampering(self):
        from castalia_hub.core import _sha256_file

        pilg = self.hub.create_campaign({
            "title": "Offline Glitch Pilgrimage",
            "campaign_mode": "pilgrimage",
            "castalia_version": "1.0.9",
        })
        cid = pilg["campaign"]["id"]
        pdir = self.hub.profile_dir_for(cid)

        # Session 1: initial character created and cleanly synced to server
        char_v1 = generate_dropin_character(pdir, "GTank", "bar", 30, "a5n")
        hash_v1 = _sha256_file(char_v1["path"])
        self.hub.end_session(
            cid,
            current_level=30,
            current_wp="a5n",
            has_cube=True,
            session_seconds=600,
            host_char_name="GTank",
            host_char_hash=hash_v1,
        )
        self.assertTrue(self.hub.verify_pilgrimage_integrity(cid)["ok"])

        # Session 2: character progresses to level 32, but exit happens during a network outage
        # so end_session fails and .pending_sync.json is recorded instead.
        os.remove(char_v1["path"])
        char_v2 = generate_dropin_character(pdir, "GTank", "bar", 32, "a5n")
        hash_v2 = _sha256_file(char_v2["path"])
        self.assertNotEqual(hash_v1, hash_v2)
        self.hub._save_json(
            self.hub._pending_sync_path(cid),
            {
                "char_name": "GTank",
                "char_hash": hash_v2,
                "telemetry_pending": False,
                "telemetry_char": None,
                "end_session_pending": True,
                "end_session_kwargs": {
                    "current_level": 32,
                    "current_wp": "a5n",
                    "has_cube": True,
                    "session_seconds": 900,
                    "host_char_name": "GTank",
                    "host_char_hash": hash_v2,
                    "pilgrimage_invalidated_reason": None,
                },
                "saved_at": "2026-12-05T15:10:45+00:00",
            },
        )

        # Network is back! verify_pilgrimage_integrity must flush .pending_sync.json cleanly
        # and pass WITHOUT invalidating Hall of Heroes.
        chk = self.hub.verify_pilgrimage_integrity(cid)
        self.assertTrue(chk["ok"], chk)
        self.assertFalse(os.path.exists(self.hub._pending_sync_path(cid)))
        camp_after = self.hub.get_campaign(cid)
        self.assertEqual(camp_after["host_char_hash"], hash_v2)
        self.assertEqual(camp_after["current_level"], 32)
        self.assertIsNone(camp_after.get("pilgrimage_invalidated_reason"))

        # Tamper resistance: if .d2s is modified *after* the offline exit, pending sync MUST NOT
        # be flushed and verify_pilgrimage_integrity must flag the tampering!
        os.remove(char_v2["path"])
        char_v3 = generate_dropin_character(pdir, "GTank", "bar", 33, "a5n")
        hash_v3 = _sha256_file(char_v3["path"])
        self.hub._save_json(
            self.hub._pending_sync_path(cid),
            {
                "char_name": "GTank",
                "char_hash": hash_v3,
                "telemetry_pending": False,
                "telemetry_char": None,
                "end_session_pending": True,
                "end_session_kwargs": {
                    "current_level": 33,
                    "current_wp": "a5n",
                    "host_char_name": "GTank",
                    "host_char_hash": hash_v3,
                },
                "saved_at": "2026-12-05T15:12:00+00:00",
            },
        )
        # Simulate offline tampering after exit
        with open(char_v3["path"], "ab") as f:
            f.write(b"\x00")
        chk_tampered = self.hub.verify_pilgrimage_integrity(cid)
        self.assertFalse(chk_tampered["ok"])
        self.assertIn("modified outside of a campaign session", chk_tampered["reason"])
        # Server must still have hash_v2 (never overwritten with tampered save)
        self.assertEqual(self.hub.get_campaign(cid)["host_char_hash"], hash_v2)

    def test_coop_selected_char_isolated_mount_and_crash_recovery(self):
        """
        Co-Op launches require a selected character, mount ONLY that character + shared stash
        into live_dir (guaranteeing D2R selects it), and preserve all other characters on both
        normal exit sync-back and dirty crash recovery.
        """
        camp = self.hub.create_campaign(
            {
                "title": "Open Party Char Lock",
                "castalia_version": "1.0.12",
                "campaign_mode": "open",
                "expedition_mode": False,
            }
        )
        cid = camp["campaign"]["id"]
        solo_dir = self.hub.profile_dir_for("solo")
        live_dir = self.hub.config["d2r_save_dir"]

        # Create 2 characters in Solo profile + a shared stash file
        ch_a = generate_dropin_character(solo_dir, "HeroA", "pal", 25, "a3n")
        ch_b = generate_dropin_character(solo_dir, "HeroB", "sor", 40, "a1nm")
        stash_path = os.path.join(self.hub.global_stash_dir, "SharedStashSoftCoreV2.d2i")
        with open(stash_path, "wb") as sf:
            sf.write(b"STASH_V1")

        # With 2 characters and no selection yet, resolve_launch_char returns None and real launch refuses
        self.assertIsNone(self.hub.resolve_launch_char(cid))
        with self.assertRaises(ValueError):
            self.hub.launch_session(cid, dry_run=False)

        # Selecting HeroA persists and mounts ONLY HeroA + Shared Stash into live_dir
        self.hub.set_selected_char(cid, "HeroA")
        self.assertEqual(self.hub.resolve_launch_char(cid), "HeroA")
        self.hub.swap_to_profile("solo", shared_stash=True, selected_char="HeroA")
        live_d2s = sorted(f for f in os.listdir(live_dir) if f.lower().endswith(".d2s"))
        self.assertEqual(live_d2s, ["HeroA.d2s"])
        self.assertTrue(os.path.isfile(os.path.join(live_dir, "SharedStashSoftCoreV2.d2i")))

        # Simulate playing HeroA (updating .d2s & stash) and syncing back cleanly
        with open(os.path.join(live_dir, "HeroA.d2s"), "ab") as af:
            af.write(b"PLAYED")
        with open(os.path.join(live_dir, "SharedStashSoftCoreV2.d2i"), "wb") as sf:
            sf.write(b"STASH_V2")
        self.hub.sync_back_active_profile()

        # HeroA is updated AND HeroB is still completely intact in profiles/solo/!
        self.assertTrue(os.path.isfile(ch_a["path"]))
        self.assertTrue(os.path.isfile(ch_b["path"]))
        with open(ch_a["path"], "rb") as af:
            self.assertTrue(af.read().endswith(b"PLAYED"))
        with open(stash_path, "rb") as sf:
            self.assertEqual(sf.read(), b"STASH_V2")

        # Now simulate a crash (active_profile.json still present) and verify recover_if_dirty preserves HeroB
        # AND restores d2rloader/data/state.json!
        d2rl_data_dir = os.path.join(self.game_dir, "d2rloader", "data")
        os.makedirs(d2rl_data_dir, exist_ok=True)
        state_path = os.path.join(d2rl_data_dir, "state.json")
        orig_state = {"version": 1, "multiplayer": {"gameName": "OtherModGame", "directJoinAddress": "1.2.3.4"}}
        with open(state_path, "w", encoding="utf-8") as sf:
            json.dump(orig_state, sf)

        self.hub.swap_to_profile("solo", shared_stash=True, selected_char="HeroA")
        self.hub.write_launch_intent(
            camp["campaign"],
            is_host=True,
            selected_char_telem={"normal_baal_cleared": True, "nm_baal_cleared": True},
        )
        with open(state_path, "r", encoding="utf-8") as sf:
            cur_st = json.load(sf)
        self.assertTrue(cur_st["multiplayer"]["gameName"].startswith("Cas-H-"))
        self.assertFalse(cur_st["multiplayer"]["unlisted"])
        self.assertEqual(cur_st["multiplayer"]["password"], "")
        self.assertEqual(cur_st["multiplayer"]["difficulty"], 2)  # NM Baal cleared -> Hell!
        self.assertLessEqual(len(cur_st["multiplayer"]["description"]), 31)
        self.assertIn("d2r-castalia", cur_st["multiplayer"]["description"])
        self.assertTrue(os.path.isfile(self.hub.active_profile_path))
        recovered = self.hub.recover_if_dirty()
        self.assertEqual(recovered, "solo")
        self.assertTrue(os.path.isfile(ch_a["path"]))
        self.assertTrue(os.path.isfile(ch_b["path"]))
        # Full Solo roster restored to live_dir and state.json restored to original other-mod values!
        live_after = sorted(f for f in os.listdir(live_dir) if f.lower().endswith(".d2s"))
        self.assertEqual(live_after, ["HeroA.d2s", "HeroB.d2s"])
        with open(state_path, "r", encoding="utf-8") as sf:
            restored_st = json.load(sf)
        self.assertEqual(restored_st["multiplayer"], orig_state["multiplayer"])

    def test_stale_campaign_cleanup_rules(self):
        """
        Verify all 4 stale-campaign lifecycle rules:
          1. Ghost LIVE (>20m idle) -> demoted to active, live_join_info/live_password cleared
          2. Open Party & unplayed Pilgrimage: 24h -> archived (Host-only), 7d -> hard deleted
          3. In-progress Pilgrimage (total_play_seconds > 0): 30d -> archived (Host-only indefinitely, never hard deleted)
          4. Host reviving an archived campaign makes it visible to everyone again
        """
        import datetime

        now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)

        c_live = self.hub.create_campaign({"title": "Ghost Live", "castalia_version": "1.0.12", "campaign_mode": "open"})["campaign"]["id"]
        c_open = self.hub.create_campaign({"title": "Stale Open", "castalia_version": "1.0.12", "campaign_mode": "open"})["campaign"]["id"]
        c_dead_p = self.hub.create_campaign({"title": "Dead Pilg", "castalia_version": "1.0.12", "campaign_mode": "pilgrimage"})["campaign"]["id"]
        c_dormant = self.hub.create_campaign({"title": "Dormant Pilg", "castalia_version": "1.0.12", "campaign_mode": "pilgrimage"})["campaign"]["id"]

        self.hub.go_live(c_live, "1.2.3.4:11887", live_state="in_game", live_password="secret")

        # Backdate timestamps directly in SQLite
        with self.db._conn() as conn:
            conn.execute("UPDATE campaigns SET updated_at = ? WHERE id = ?", ((now - datetime.timedelta(minutes=25)).isoformat(), c_live))
            conn.execute("UPDATE campaigns SET updated_at = ?, next_session_utc = NULL WHERE id = ?", ((now - datetime.timedelta(hours=30)).isoformat(), c_open))
            conn.execute("UPDATE campaigns SET updated_at = ?, next_session_utc = NULL WHERE id = ?", ((now - datetime.timedelta(hours=30)).isoformat(), c_dead_p))
            conn.execute(
                "UPDATE campaigns SET updated_at = ?, next_session_utc = NULL, total_play_seconds = 3600 WHERE id = ?",
                ((now - datetime.timedelta(days=45)).isoformat(), c_dormant),
            )

        res1 = self.db.cleanup_stale_campaigns(now_dt=now)
        self.assertEqual(res1["demoted"], 1)
        self.assertEqual(res1["archived"], 3)
        self.assertEqual(res1["deleted"], 0)

        # Ghost LIVE is demoted and join info / password cleared
        live_after = self.hub.get_campaign(c_live)
        self.assertEqual(live_after["status"], "active")
        self.assertIsNone(live_after["live_join_info"])
        self.assertIsNone(live_after["live_password"])

        # Archived campaigns are hidden from a non-host player, but STILL visible to the Host!
        p2 = CastaliaHub(data_dir=os.path.join(self.tmp, "p2_stale"), api_url=self.api_url, d2r_game_dir=self.game_dir, d2r_save_dir=self.save_dir)
        p2_ids = {c["id"] for c in p2.list_campaigns()}
        host_ids = {c["id"] for c in self.hub.list_campaigns()}
        self.assertNotIn(c_open, p2_ids)
        self.assertNotIn(c_dead_p, p2_ids)
        self.assertNotIn(c_dormant, p2_ids)
        self.assertIn(c_open, host_ids)
        self.assertIn(c_dead_p, host_ids)
        self.assertIn(c_dormant, host_ids)

        # Host reviving c_open via schedule update makes it visible to p2 again!
        self.hub.update_campaign(c_open, {"next_session_utc": (now + datetime.timedelta(hours=2)).isoformat()})
        self.assertIn(c_open, {c["id"] for c in p2.list_campaigns()})

        # After 8 days idle: dead unplayed Pilgrimage is hard-deleted, but 60-day dormant in-progress Pilgrimage is KEPT!
        with self.db._conn() as conn:
            conn.execute("UPDATE campaigns SET updated_at = ? WHERE id = ?", ((now - datetime.timedelta(days=8)).isoformat(), c_dead_p))
            conn.execute("UPDATE campaigns SET updated_at = ? WHERE id = ?", ((now - datetime.timedelta(days=60)).isoformat(), c_dormant))
        res2 = self.db.cleanup_stale_campaigns(now_dt=now)
        self.assertEqual(res2["deleted"], 1)
        self.assertIsNone(self.db.get_campaign(c_dead_p))
        self.assertEqual(self.hub.get_campaign(c_dormant)["status"], "archived")

    def test_open_party_joiner_live_difficulty_guard(self):
        """Open Party Joiner must wait for Host in_game and have unlocked Host's live_difficulty."""
        cid = self.hub.create_campaign({"title": "NM Open Guard", "castalia_version": "1.0.12", "campaign_mode": "open"})["campaign"]["id"]
        p2 = CastaliaHub(data_dir=os.path.join(self.tmp, "p2_diff"), api_url=self.api_url, d2r_game_dir=self.game_dir, d2r_save_dir=self.save_dir)

        # 1. Host still in lobby -> Joiner blocked
        self.hub.go_live(cid, "1.2.3.4:11887", live_state="lobby")
        chk_lobby = p2.check_join_difficulty_eligibility(cid, char_name="NormChar", char_telem={"normal_baal_cleared": False, "nm_baal_cleared": False})
        self.assertFalse(chk_lobby["ok"])
        self.assertIn("Waiting for Host", chk_lobby["reason"])

        # 2. Host creates Nightmare game (live_difficulty=1) -> Normal char rejected, Nightmare char allowed
        self.hub.go_live(cid, "1.2.3.4:11887", live_state="in_game", live_difficulty=1)
        chk_norm = p2.check_join_difficulty_eligibility(cid, char_name="NormChar", char_telem={"normal_baal_cleared": False, "nm_baal_cleared": False})
        self.assertFalse(chk_norm["ok"])
        self.assertIn("Nightmare", chk_norm["reason"])

        chk_nm = p2.check_join_difficulty_eligibility(cid, char_name="NmChar", char_telem={"normal_baal_cleared": True, "nm_baal_cleared": False})
        self.assertTrue(chk_nm["ok"])


if __name__ == "__main__":
    unittest.main()
