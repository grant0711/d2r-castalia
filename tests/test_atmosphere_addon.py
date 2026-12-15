import json
import os
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

from castalia_hub.core import ATMOSPHERE_DLL_NAME, CastaliaHub  # noqa: E402
from mod_builder.atmosphere import build_atmosphere_addon, is_heart_of_darkness_dark  # noqa: E402


class TestAtmosphereAddon(unittest.TestCase):
    def test_heart_of_darkness_zone_progression_across_all_5_acts(self):
        from mod_builder.atmosphere import get_heart_of_darkness_profile
        # Act 1: Bright Rogue Encampment/Blood Moor -> eerie Burial Grounds -> Dark Wood -> Outer -> Inner Cloister
        for lid in (1, 2, 3, 4, 39):
            self.assertFalse(is_heart_of_darkness_dark(lid), f"Act 1 level {lid} should be bright (<50%)")
        bg_dark, bg_storm = get_heart_of_darkness_profile(17)
        self.assertTrue(50 <= bg_dark <= 100 and bg_storm > 0, "Burial Grounds should be eerie dark with light storm")
        self.assertGreater(get_heart_of_darkness_profile(5)[0], get_heart_of_darkness_profile(4)[0])
        self.assertGreater(get_heart_of_darkness_profile(27)[1], get_heart_of_darkness_profile(5)[1])
        self.assertGreater(get_heart_of_darkness_profile(32)[0], get_heart_of_darkness_profile(27)[0])  # Inner > Outer Cloister
        self.assertGreater(get_heart_of_darkness_profile(32)[1], get_heart_of_darkness_profile(27)[1])  # Inner > Outer storm
        for lid in (6, 7, 8, 17, 26, 27, 28, 32, 33, 34, 37, 38):
            self.assertTrue(is_heart_of_darkness_dark(lid), f"Act 1 level {lid} should be dark (>=50%)")
        self.assertGreaterEqual(get_heart_of_darkness_profile(5)[0], 45, "Dark Wood must stay >=45% for lightning flashes")

        # Act 2: Bright outdoor desert (40..45; Lost City uses vanilla Tainted Sun), Saharan red sandstorm in Canyon (46), & dark indoor dungeons
        for lid in (40, 41, 42, 43, 44, 45):
            self.assertFalse(is_heart_of_darkness_dark(lid), f"Act 2 outdoor level {lid} should be bright")
        self.assertEqual(get_heart_of_darkness_profile(46)[1], 100, "Canyon of the Magi (46) should have 100% Saharan sandstorm")
        for lid in (47, 55, 62, 66, 73, 74):
            self.assertTrue(is_heart_of_darkness_dark(lid), f"Act 2 dungeon level {lid} should be dark")

        # Act 3: Bright Docks/Spider Forest/Great Marsh -> Dark Flayer Jungle through Travincal & dungeons
        for lid in (75, 76, 77):
            self.assertFalse(is_heart_of_darkness_dark(lid), f"Act 3 level {lid} should be bright")
        for lid in (78, 79, 80, 81, 82, 83, 84, 92, 100, 102):
            self.assertTrue(is_heart_of_darkness_dark(lid), f"Act 3 level {lid} should be dark")

        # Act 4: Dark throughout
        for lid in (103, 104, 105, 106, 107, 108):
            self.assertTrue(is_heart_of_darkness_dark(lid), f"Act 4 level {lid} should be dark")

        # Act 5: Bright Harrogath..Arreat Plateau -> Dark Crystalline Passage, Frozen Tundra..Worldstone
        for lid in (109, 110, 111, 112):
            self.assertFalse(is_heart_of_darkness_dark(lid), f"Act 5 level {lid} should be bright")
        for lid in (113, 117, 118, 120, 121, 128, 131, 132):
            self.assertTrue(is_heart_of_darkness_dark(lid), f"Act 5 level {lid} should be dark")

    def test_atmosphere_builder_generates_bright_dusk2_dark_night_and_levels_tsv(self):
        tmp = tempfile.mkdtemp(prefix="castalia_atmo_build_")
        try:
            vis_out = os.path.join(tmp, "vis")
            tsv_out = os.path.join(tmp, "levels.tsv")
            res = build_atmosphere_addon(addon_out_dir=vis_out, levels_tsv_out=tsv_out)
            self.assertGreater(res["level_count"], 130)
            self.assertTrue(os.path.isfile(tsv_out))

            with open(tsv_out, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertIn("heartOfDarkness=1", lines[0])
            self.assertTrue(lines[1].endswith("\tdark\tstorm\taudio"))
            by_id = {}
            for line in lines[2:]:
                cols = line.split("\t")
                by_id[int(cols[0])] = cols
            # Verify all rows have valid 0..100 integer darkness, storm & audio columns and obey Act progression
            for lid, cols in by_id.items():
                d_val, s_val, a_val = int(cols[9]), int(cols[10]), int(cols[11])
                self.assertTrue(0 <= d_val <= 100, f"level {lid} dark={d_val} out of 0..100")
                self.assertTrue(0 <= s_val <= 100, f"level {lid} storm={s_val} out of 0..100")
                self.assertTrue(0 <= a_val <= 100, f"level {lid} audio={a_val} out of 0..100")
            # Depth-based underground audio attenuation: outdoor (100) > ground-floor > Depth 1 > Depth 2 > Depth 3+ (0)
            for chain in (
                (2, 33, 34, 35, 36),   # Blood Moor -> Cathedral -> Catacombs L1 -> L2 -> L3
                (7, 28, 12, 16, 37),   # Tamoe -> Barracks -> Pit L1 -> Pit L2 -> Catacombs L4
                (83, 100, 101, 102),   # Travincal -> Durance L1 -> L2 -> L3
                (120, 128, 129, 130),  # Arreat Summit -> Worldstone Keep L1 -> L2 -> L3
            ):
                vols = [int(by_id[lid][11]) for lid in chain]
                self.assertEqual(vols[0], 100)
                self.assertEqual(vols[-1], 0)
                self.assertTrue(all(a > b for a, b in zip(vols, vols[1:])), f"Depth audio not strictly decreasing for {chain}: {vols}")
            # Act 1 monotonic darkening along the main road: Blood Moor < Cold Plains < Stony Field < Dark Wood < Black Marsh < Tamoe < Monastery Gate < Outer Cloister < Inner Cloister
            a1_dark = [int(by_id[lid][9]) for lid in (2, 3, 4, 5, 6, 7, 26, 27, 32)]
            self.assertEqual(a1_dark[0], 0)
            self.assertTrue(all(a < b for a, b in zip(a1_dark, a1_dark[1:])), f"Act 1 darkness not strictly increasing: {a1_dark}")
            # Act 2 outdoor bright (Far Oasis, Lost City), Lost City retains storm > 0
            self.assertEqual(int(by_id[43][9]), 0)
            self.assertEqual(int(by_id[44][9]), 0)
            self.assertGreater(int(by_id[44][10]), 0)
            # Act 3 Flayer Jungle & Act 5 Frozen Tundra are dark with storm
            self.assertGreaterEqual(int(by_id[78][9]), 50)
            self.assertGreater(int(by_id[78][10]), 0)
            self.assertGreaterEqual(int(by_id[117][9]), 50)
            self.assertGreater(int(by_id[117][10]), 0)

            # If vanilla vis profiles are extracted locally, verify dusk2 (bright) > night (dark)
            if res["vis_written"] > 0:
                with open(os.path.join(vis_out, "act1_outdoors_dusk2.json"), "r", encoding="utf-8") as f:
                    bright = json.load(f)
                with open(os.path.join(vis_out, "act1_outdoors_night.json"), "r", encoding="utf-8") as f:
                    dark = json.load(f)
                b_ibl = next(e for e in bright["entities"] if e["name"] == "vis_data")["components"][0]["iblIntensity"]
                d_ibl = next(e for e in dark["entities"] if e["name"] == "vis_data")["components"][0]["iblIntensity"]
                self.assertGreater(b_ibl, d_ibl)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_launcher_toggle_and_pilgrimage_shared_enforcement(self):
        tmp = tempfile.mkdtemp(prefix="castalia_atmo_hub_")
        try:
            gdir = os.path.join(tmp, "game")
            sdir = os.path.join(tmp, "saves")
            hdir = os.path.join(tmp, "hub")
            os.makedirs(sdir, exist_ok=True)

            # Seed fake plugin DLL in plugins_disabled + fake addon vis & pure-black loadscreen layouts
            mod_dir = os.path.join(gdir, "mods", "castalia")
            disabled_dir = os.path.join(mod_dir, "d2rloader", "plugins_disabled")
            src_vis = os.path.join(mod_dir, "atmosphere_addon", "data", "hd", "env", "vis")
            src_layouts = os.path.join(mod_dir, "atmosphere_addon", "data", "global", "ui", "layouts")
            live_layouts_dir = os.path.join(mod_dir, "castalia.mpq", "data", "global", "ui", "layouts")
            os.makedirs(disabled_dir, exist_ok=True)
            os.makedirs(src_vis, exist_ok=True)
            os.makedirs(src_layouts, exist_ok=True)
            os.makedirs(live_layouts_dir, exist_ok=True)
            with open(os.path.join(disabled_dir, ATMOSPHERE_DLL_NAME), "wb") as f:
                f.write(b"FAKE_DLL")
            with open(os.path.join(src_vis, "act1_outdoors_night.json"), "w", encoding="utf-8") as f:
                f.write('{"test":true}')
            for fn in ("loadscreenpanelhd.json", "loadscreenpanel.json"):
                with open(os.path.join(src_layouts, fn), "w", encoding="utf-8") as f:
                    f.write('{"black":true}')
            unrelated_layout = os.path.join(live_layouts_dir, "bankexpansionlayouthd.json")
            with open(unrelated_layout, "w", encoding="utf-8") as f:
                f.write('{"keep":true}')

            hub = CastaliaHub(data_dir=hdir, d2r_game_dir=gdir, d2r_save_dir=sdir)
            # Default: enabled (opt-out)
            self.assertTrue(hub.get_atmosphere_config()["enabled"])

            active_dll = os.path.join(mod_dir, "d2rloader", "plugins", ATMOSPHERE_DLL_NAME)
            live_vis = os.path.join(mod_dir, "castalia.mpq", "data", "hd", "env", "vis", "act1_outdoors_night.json")
            live_ls_hd = os.path.join(live_layouts_dir, "loadscreenpanelhd.json")
            live_ls_sd = os.path.join(live_layouts_dir, "loadscreenpanel.json")
            toml_path = os.path.join(mod_dir, "d2rloader", "config", "horror-night.toml")

            # Unconfigured player joining a Pilgrimage with atmosphere_addon=1 gets it ON by default
            snap_on = hub.apply_launch_rules(
                {"campaign_mode": "pilgrimage", "atmosphere_addon": 1},
                is_host=False,
                persist_to_active_profile=False,
            )
            self.assertTrue(os.path.isfile(active_dll))
            self.assertTrue(os.path.isfile(live_vis))
            hub.restore_launch_rules(snap_on)

            # Unconfigured player always uses their personal default (ON) regardless of campaign flags
            snap_off = hub.apply_launch_rules(
                {"campaign_mode": "pilgrimage", "atmosphere_addon": 0},
                is_host=False,
                persist_to_active_profile=False,
            )
            self.assertTrue(os.path.isfile(active_dll))
            self.assertTrue(os.path.isfile(live_vis))
            hub.restore_launch_rules(snap_off)

            # Enable via curated settings -> DLL moves to plugins/, vis & black loadscreens copied to castalia.mpq, TOML written
            st = hub.set_atmosphere_config({"enabled": True, "lighting_mode": "heart_of_darkness", "density": "light", "volume": 60})
            self.assertTrue(st["addon_enabled"])
            self.assertTrue(os.path.isfile(active_dll))
            self.assertTrue(os.path.isfile(live_vis))
            self.assertTrue(os.path.isfile(live_ls_hd))
            self.assertTrue(os.path.isfile(live_ls_sd))
            self.assertTrue(os.path.isfile(toml_path))
            with open(toml_path, "r", encoding="utf-8") as f:
                toml_txt = f.read()
            self.assertIn("lighting_mode = 0", toml_txt)
            self.assertIn("field_radius = 2", toml_txt)

            # Explicit player opt-out -> DLL moves back to plugins_disabled/, live vis & black loadscreens removed cleanly
            hub.set_atmosphere_config({"enabled": False})
            self.assertFalse(os.path.isfile(active_dll))
            self.assertTrue(os.path.isfile(os.path.join(disabled_dir, ATMOSPHERE_DLL_NAME)))
            self.assertFalse(os.path.exists(live_vis))
            self.assertFalse(os.path.exists(live_ls_hd))
            self.assertFalse(os.path.exists(live_ls_sd))
            self.assertTrue(os.path.isfile(unrelated_layout))

            # Explicit opt-out is respected even when joining a Pilgrimage with atmosphere_addon=1!
            snap = hub.apply_launch_rules(
                {"campaign_mode": "pilgrimage", "atmosphere_addon": 1},
                is_host=False,
                persist_to_active_profile=False,
            )
            self.assertFalse(os.path.isfile(active_dll))
            self.assertFalse(os.path.exists(live_vis))
            hub.restore_launch_rules(snap)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_vanilla_dungeon_depth_soundenviron_attenuation(self):
        """Depth 2 dungeons get 65% ambient volume & 1.5x sparser events; Depth 3+ get 35% room tone & 2.0x sparser events."""
        from tests.fixture import read_mod_tsv

        _, lvl_rows = read_mod_tsv("levels.txt")
        _, env_rows = read_mod_tsv("soundenviron.txt")
        _, snd_rows = read_mod_tsv("sounds.txt")
        lvl_by_id = {int(r["Id"]): r for r in lvl_rows if (r.get("Id") or "").isdigit()}
        env_by_idx = {r["Index"].strip(): r for r in env_rows if r.get("Index", "").strip()}
        snd_by_name = {r["Sound"]: r for r in snd_rows if r.get("Sound")}

        # Catacombs L1 (34, Depth 1) -> L2 (35, Depth 2) -> L3 (36, Depth 3+)
        e1 = env_by_idx[lvl_by_id[34]["SoundEnv"].strip()]
        e2 = env_by_idx[lvl_by_id[35]["SoundEnv"].strip()]
        e3 = env_by_idx[lvl_by_id[36]["SoundEnv"].strip()]
        self.assertTrue(e2["Handle"].endswith("_CASTALIA_D2"))
        self.assertTrue(e3["Handle"].endswith("_CASTALIA_D3"))
        self.assertEqual(e1["Song"], e2["Song"])
        self.assertEqual(e1["Song"], e3["Song"])
        # Monotonic attenuation: Depth 1 (100%) > Depth 2 (65%) > Depth 3+ (35% quiet room tone > 0)
        v1 = int(snd_by_name[e1["HD Day Ambience"]]["Volume Max"])
        v2 = int(snd_by_name[e2["HD Day Ambience"]]["Volume Max"])
        v3 = int(snd_by_name[e3["HD Day Ambience"]]["Volume Max"])
        self.assertTrue(v1 > v2 > v3 > 0, f"Expected v1 > v2 > v3 > 0, got {(v1, v2, v3)}")
        self.assertGreater(int(e2["HD Event Delay"]), int(e1["HD Event Delay"]))
        self.assertGreater(int(e3["HD Event Delay"]), int(e2["HD Event Delay"]))

        # Every outdoor Act 1/3/5 storm zone with weather in (1, 2) in levels.tsv must have Rain=1 in levels.txt & under=0
        from mod_builder.common import MOD_EXCEL
        tsv_path = os.path.join(MOD_EXCEL, "d2rloader", "horror-night", "levels.tsv")
        if os.path.isfile(tsv_path):
            with open(tsv_path, "r", encoding="utf-8") as f:
                for line in f.read().splitlines()[2:]:
                    cols = line.split("\t")
                    lid = int(cols[0])
                    w_val, u_val = int(cols[3]), int(cols[5])
                    if w_val in (1, 2):
                        self.assertEqual(u_val, 0, f"levels.tsv level {lid}: outdoor weather={w_val} must have under=0")
                        self.assertEqual(
                            lvl_by_id[lid].get("Rain", "").strip(),
                            "1",
                            f"levels.txt level {lid}: Rain must be 1 to match levels.tsv weather={w_val}",
                        )


if __name__ == "__main__":
    unittest.main()
