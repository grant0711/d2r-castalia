import csv
import os
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

from mod_builder.common import VANILLA_ROOT  # noqa: E402
from mod_builder.expedition import (  # noqa: E402
    SUMMON_ALLY_SKILL_ID,
    SUMMON_STONE_CARRY1,
    SUMMON_STONE_CHARGES,
    SUMMON_STONE_CODE,
    SUMMON_STONE_NAME,
    SUMMON_STONE_TYPE,
    TOWN_LEVEL_IDS,
    apply_expedition_mode,
)


class TestExpeditionMode(unittest.TestCase):
    def test_enable_and_disable_expedition_mode(self):
        tmp = tempfile.mkdtemp(prefix="castalia_exp_")
        try:
            src_excel = os.path.join(VANILLA_ROOT, "data", "global", "excel")
            for fname in ("levels.txt", "misc.txt", "itemtypes.txt", "uniqueitems.txt", "skills.txt"):
                shutil.copy2(os.path.join(src_excel, fname), os.path.join(tmp, fname))
            # Seed a sentinel cubemain.txt to prove seed_recipe=False never touches/rewrites the ~112 MB file
            sentinel_cube = os.path.join(tmp, "cubemain.txt")
            sentinel_content = "description\tenabled\r\nSENTINEL_UNTOUCHED\t1\r\n"
            with open(sentinel_cube, "w", encoding="utf-8", newline="") as f:
                f.write(sentinel_content)
            sentinel_mtime_ns = os.stat(sentinel_cube).st_mtime_ns

            # Enable Expedition Mode
            res_on = apply_expedition_mode(enabled=True, excel_dir=tmp, vanilla_excel_dir=src_excel, update_strings=False)
            self.assertEqual(os.stat(sentinel_cube).st_mtime_ns, sentinel_mtime_ns, "cubemain.txt mtime changed when seed_recipe=False")
            with open(sentinel_cube, "r", encoding="utf-8", newline="") as f:
                self.assertEqual(f.read(), sentinel_content)
            self.assertEqual(res_on["field_wps_disabled"], 34)
            self.assertEqual(res_on["town_wps_kept"], 5)
            self.assertEqual(res_on["stone_added"], 1)
            self.assertEqual(res_on["unique_added"], 1)
            self.assertEqual(res_on["field_wp_objs_hidden"], 11)
            self.assertGreater(res_on["automap_wps_cleared"], 15)

            # Verify levels.txt keeps only 5 Town WPs
            with open(os.path.join(tmp, "levels.txt"), "r", encoding="utf-8-sig", newline="") as f:
                active_wps = {
                    int(r["Id"]): r["Waypoint"]
                    for r in csv.DictReader(f, delimiter="\t")
                    if (r.get("Id") or "").isdigit() and (r.get("Waypoint") or "255").strip() != "255"
                }
            self.assertEqual(set(active_wps.keys()), TOWN_LEVEL_IDS)

            # Verify Summoning Stone base item (1x2 Large Charm, non-spawnable, quest=10 blocks Shared Stash)
            with open(os.path.join(tmp, "misc.txt"), "r", encoding="utf-8-sig", newline="") as f:
                by_code = {r["code"]: r for r in csv.DictReader(f, delimiter="\t") if r.get("code")}
            est = by_code[SUMMON_STONE_CODE]
            self.assertEqual(est["type"], SUMMON_STONE_TYPE)
            self.assertEqual((est["invwidth"], est["invheight"]), ("1", "2"))
            self.assertEqual(est["rarity"], "0")
            self.assertEqual(est["spawnable"], "1")

            # Verify Summoning Stone unique (carry1=1099, 7 charges of Townportal O Skill 411)
            with open(os.path.join(tmp, "uniqueitems.txt"), "r", encoding="utf-8-sig", newline="") as f:
                u_by_name = {r["index"]: r for r in csv.DictReader(f, delimiter="\t") if r.get("index")}
            stone = u_by_name[SUMMON_STONE_NAME]
            self.assertEqual(stone["code"], SUMMON_STONE_CODE)
            self.assertEqual(stone["carry1"], SUMMON_STONE_CARRY1)
            self.assertEqual(stone["prop1"], "charged")
            self.assertEqual(stone["par1"], SUMMON_ALLY_SKILL_ID)
            self.assertEqual(stone["min1"], SUMMON_STONE_CHARGES)
            with open(os.path.join(tmp, "skills.txt"), "r", encoding="utf-8-sig", newline="") as f:
                s_by_id = {(r.get("*Id") or "").strip(): r for r in csv.DictReader(f, delimiter="\t")}
            self.assertEqual(s_by_id[SUMMON_ALLY_SKILL_ID]["srvdofunc"], "109")

            # Disable Expedition Mode -> clean revert + neutralize Townportal O Skill
            apply_expedition_mode(enabled=False, excel_dir=tmp, vanilla_excel_dir=src_excel, update_strings=False)
            with open(os.path.join(tmp, "skills.txt"), "r", encoding="utf-8-sig", newline="") as f:
                s_by_id2 = {(r.get("*Id") or "").strip(): r for r in csv.DictReader(f, delimiter="\t")}
            self.assertEqual(s_by_id2[SUMMON_ALLY_SKILL_ID]["srvdofunc"], "")
            with open(os.path.join(tmp, "levels.txt"), "r", encoding="utf-8-sig", newline="") as f:
                restored_wps = [
                    int(r["Id"])
                    for r in csv.DictReader(f, delimiter="\t")
                    if (r.get("Id") or "").isdigit() and (r.get("Waypoint") or "255").strip() != "255"
                ]
            self.assertEqual(len(restored_wps), 39)
            with open(os.path.join(tmp, "misc.txt"), "r", encoding="utf-8-sig", newline="") as f:
                by_code2 = {r["code"]: r for r in csv.DictReader(f, delimiter="\t") if r.get("code")}
            self.assertNotIn(SUMMON_STONE_CODE, by_code2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_grant_completed_act_waypoints_for_act2_nm_clone(self):
        from mod_builder.char_manager import (
            TEMPLATE_DIR,
            apply_waypoints_and_quests,
            grant_completed_act_waypoints,
        )

        tmpl = os.path.join(TEMPLATE_DIR, "default.d2s")
        with open(tmpl, "rb") as f:
            raw = bytearray(f.read())
        # Simulate an Expedition char that completed Act 2 NM (quests done through Act 2 NM)
        apply_waypoints_and_quests(raw, "a2nm-done")
        # Strip all field WPs from WS (leaving only Town WPs, as in Expedition Mode)
        woo = raw.find(b"Woo!")
        ws = raw.find(b"WS", woo)
        town_only_mask = (1 << 0) | (1 << 9) | (1 << 18) | (1 << 27) | (1 << 30)
        for diff in range(3):
            off = ws + 8 + diff * 24
            raw[off : off + 7] = b"\x02\x01" + town_only_mask.to_bytes(5, byteorder="little")

        granted = grant_completed_act_waypoints(raw)
        self.assertGreater(granted, 40)
        # Normal (diff=0): all 39 WPs unlocked
        norm_mask = int.from_bytes(raw[ws + 8 + 2 : ws + 8 + 7], byteorder="little")
        self.assertEqual(norm_mask, (1 << 39) - 1)
        # Nightmare (diff=1): Act 1 (0..8) + Act 2 (9..17) + Act 3 Town (18) unlocked; Act 3 field (19..26) NOT unlocked!
        nm_mask = int.from_bytes(raw[ws + 8 + 24 + 2 : ws + 8 + 24 + 7], byteorder="little")
        for bit in range(0, 19):
            self.assertTrue(bool(nm_mask & (1 << bit)), f"NM WP bit {bit} should be unlocked")
        for bit in range(19, 27):
            self.assertFalse(bool(nm_mask & (1 << bit)), f"NM Act 3 field WP bit {bit} should stay locked")

    def test_campaign_enforces_expedition_mode_and_restores_solo(self):
        sys.path.insert(0, REPO_ROOT)
        from castalia_hub.core import EXPEDITION_DLL_NAME, CastaliaHub

        tmp = tempfile.mkdtemp(prefix="castalia_exp_hub_")
        try:
            gdir = os.path.join(tmp, "game")
            sdir = os.path.join(tmp, "saves")
            hdir = os.path.join(tmp, "hub")
            os.makedirs(sdir, exist_ok=True)
            disabled_dir = os.path.join(gdir, "mods", "castalia", "d2rloader", "plugins_disabled")
            os.makedirs(disabled_dir, exist_ok=True)
            with open(os.path.join(disabled_dir, EXPEDITION_DLL_NAME), "wb") as f:
                f.write(b"FAKE_EXP_DLL")

            hub = CastaliaHub(data_dir=hdir, d2r_game_dir=gdir, d2r_save_dir=sdir)
            self.assertFalse(hub.get_solo_expedition_enabled())
            active_dll = os.path.join(gdir, "mods", "castalia", "d2rloader", "plugins", EXPEDITION_DLL_NAME)

            # Expedition campaign sets castalia_plugin.json expedition_mode=true (and legacy DLL fallback), then restores false on exit
            plugin_cfg = os.path.join(gdir, "mods", "castalia", "d2rloader", "config", "castalia_plugin.json")
            snap = hub.apply_launch_rules(
                {"campaign_mode": "pilgrimage", "expedition_mode": 1},
                is_host=False,
                persist_to_active_profile=False,
            )
            self.assertTrue(os.path.isfile(active_dll))
            self.assertEqual(hub._load_json(plugin_cfg, {}).get("expedition_mode"), True)
            hub.restore_launch_rules(snap)
            self.assertFalse(os.path.isfile(active_dll))
            self.assertTrue(os.path.isfile(os.path.join(disabled_dir, EXPEDITION_DLL_NAME)))
            self.assertEqual(hub._load_json(plugin_cfg, {}).get("expedition_mode"), False)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_inject_summoning_stone_into_level1_and_nightmare_templates(self):
        import struct
        from mod_builder.char_manager import (
            TEMPLATE_DIR,
            calc_d2s_checksum,
            inject_summoning_stone,
            strip_summoning_stone,
        )

        for tmpl_name in ("default.d2s", "tier3_normal.d2s"):
            with open(os.path.join(TEMPLATE_DIR, tmpl_name), "rb") as f:
                raw = bytearray(f.read())
            orig_len = len(raw)
            jm = raw.find(b"JM")
            orig_cnt = struct.unpack_from("<H", raw, jm + 2)[0]

            self.assertTrue(inject_summoning_stone(raw), f"Should inject into {tmpl_name}")
            self.assertEqual(len(raw), orig_len + 40)
            self.assertEqual(struct.unpack_from("<I", raw, 8)[0], len(raw))
            self.assertEqual(struct.unpack_from("<I", raw, 12)[0], calc_d2s_checksum(raw))
            self.assertEqual(struct.unpack_from("<H", raw, jm + 2)[0], orig_cnt + 1)
            # Idempotent: calling again does not duplicate
            self.assertFalse(inject_summoning_stone(raw))
            # Strip cleanly removes the injected stone and restores original size/count/checksum
            self.assertTrue(strip_summoning_stone(raw), f"Should strip from {tmpl_name}")
            self.assertEqual(len(raw), orig_len)
            self.assertEqual(struct.unpack_from("<I", raw, 8)[0], orig_len)
            self.assertEqual(struct.unpack_from("<I", raw, 12)[0], calc_d2s_checksum(raw))
            self.assertEqual(struct.unpack_from("<H", raw, jm + 2)[0], orig_cnt)
            self.assertFalse(strip_summoning_stone(raw))

    def test_save_schema_breaking_migration_archives_old_saves(self):
        import json
        from castalia_hub.core import CastaliaHub

        tmp = tempfile.mkdtemp(prefix="castalia_schema_test_")
        try:
            game_dir = os.path.join(tmp, "game")
            save_dir = os.path.join(tmp, "live_saves")
            data_dir = os.path.join(tmp, "hub_data")
            mod_mpq = os.path.join(game_dir, "mods", "castalia", "castalia.mpq")
            os.makedirs(mod_mpq, exist_ok=True)
            os.makedirs(save_dir, exist_ok=True)

            # Seed v0.5.1 (schema 1) and old solo + global stash + live saves
            with open(os.path.join(mod_mpq, "castalia_version.json"), "w", encoding="utf-8") as f:
                json.dump({"version": "0.5.1", "save_schema": 1}, f)
            hub = CastaliaHub(data_dir=data_dir, d2r_game_dir=game_dir, d2r_save_dir=save_dir)
            with open(os.path.join(hub.profiles_dir, "solo", "OldHero.d2s"), "wb") as f:
                f.write(b"OLD_SOLO")
            with open(os.path.join(hub.global_stash_dir, "ModernSharedStashSoftCoreV2.d2i"), "wb") as f:
                f.write(b"OLD_STASH")
            with open(os.path.join(save_dir, "OldLive.d2s"), "wb") as f:
                f.write(b"OLD_LIVE")
            with open(os.path.join(save_dir, "Settings.json"), "w", encoding="utf-8") as f:
                f.write("{}")

            # Same schema: no migration
            self.assertIsNone(hub.check_save_schema_migration())
            self.assertTrue(os.path.isfile(os.path.join(hub.profiles_dir, "solo", "OldHero.d2s")))

            # Upgrade mod to v1.0.0 (schema 2): archives all saves, preserves Settings.json
            with open(os.path.join(mod_mpq, "castalia_version.json"), "w", encoding="utf-8") as f:
                json.dump({"version": "1.0.0", "save_schema": 2, "save_compat": "breaking"}, f)
            env = hub.detect_d2r_env()
            self.assertEqual(env["installed_save_schema"], 2)
            notice = hub.get_config().get("pending_schema_notice")
            self.assertIsNotNone(notice)
            self.assertEqual(notice["from_schema"], 1)
            self.assertEqual(notice["to_schema"], 2)
            self.assertEqual(notice["archived_count"], 3)
            self.assertTrue(os.path.isfile(os.path.join(notice["archive_dir"], "solo", "OldHero.d2s")))
            self.assertTrue(os.path.isfile(os.path.join(notice["archive_dir"], "_global_stash", "ModernSharedStashSoftCoreV2.d2i")))
            self.assertTrue(os.path.isfile(os.path.join(notice["archive_dir"], "_live_d2r_saves", "OldLive.d2s")))
            self.assertFalse(os.path.isfile(os.path.join(hub.profiles_dir, "solo", "OldHero.d2s")))
            self.assertFalse(os.path.isfile(os.path.join(save_dir, "OldLive.d2s")))
            self.assertTrue(os.path.isfile(os.path.join(save_dir, "Settings.json")))

            # Dismiss clears notice and second check is a no-op
            hub.dismiss_schema_notice()
            self.assertIsNone(hub.get_config().get("pending_schema_notice"))
            self.assertIsNone(hub.check_save_schema_migration())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_expedition_updates_strings_in_target_mpq_not_global_mod_root(self):
        """Regression for T-006: toggling Expedition Mode must update skills.json inside target excel_dir's mpq root."""
        import json
        from mod_builder.common import MOD_EXCEL, VANILLA_EXCEL

        tmp = tempfile.mkdtemp(prefix="castalia_exp_str_test_")
        try:
            mpq = os.path.join(tmp, "mods", "castalia", "castalia.mpq")
            excel = os.path.join(mpq, "data", "global", "excel")
            strings = os.path.join(mpq, "data", "local", "lng", "strings")
            hd_items = os.path.join(mpq, "data", "hd", "items")
            os.makedirs(excel, exist_ok=True)
            os.makedirs(strings, exist_ok=True)
            os.makedirs(hd_items, exist_ok=True)

            # Seed minimal required excel/string/hd files in isolated target mpq
            for fn in ("levels.txt", "itemtypes.txt", "misc.txt", "uniqueitems.txt", "skills.txt", "objects.txt", "automap.txt"):
                src = os.path.join(MOD_EXCEL, fn)
                if not os.path.isfile(src):
                    src = os.path.join(VANILLA_EXCEL, fn)
                shutil.copy2(src, os.path.join(excel, fn))
            with open(os.path.join(strings, "skills.json"), "w", encoding="utf-8-sig") as f:
                json.dump([{"id": 5008, "Key": "skillan219", "enUS": "Town Portal"}], f)
            with open(os.path.join(strings, "item-names.json"), "w", encoding="utf-8-sig") as f:
                json.dump([{"id": 0, "Key": "tsc", "enUS": "Scroll of Town Portal"}], f)
            with open(os.path.join(hd_items, "items.json"), "w", encoding="utf-8") as f:
                json.dump([], f)

            apply_expedition_mode(enabled=True, excel_dir=excel, update_strings=True)
            with open(os.path.join(strings, "skills.json"), "r", encoding="utf-8-sig") as f:
                entries = {e["Key"]: e["enUS"] for e in json.load(f)}
            self.assertEqual(entries.get("skillan219"), "Summon Ally")

            apply_expedition_mode(enabled=False, excel_dir=excel, update_strings=True)
            with open(os.path.join(strings, "skills.json"), "r", encoding="utf-8-sig") as f:
                entries = {e["Key"]: e["enUS"] for e in json.load(f)}
            self.assertEqual(entries.get("skillan219"), "Town Portal")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
