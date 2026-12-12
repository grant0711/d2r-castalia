"""Unit tests for Option C: Dual-Mod Split (castalia vs. castalia-dev) & Content-Hash Manifest Auto-Heal."""
import json
import os
import shutil
import tempfile
import unittest

from castalia_hub.core import CastaliaHub
from castalia_hub.mod_manifest import (
    MANIFEST_FILENAME,
    build_mod_manifest,
    verify_mod_against_manifest,
    verify_mod_directory,
)


def _seed_fake_mod(mod_dir: str, mod_name: str = "castalia", version: str = "1.0.16") -> None:
    mpq = os.path.join(mod_dir, f"{mod_name}.mpq")
    excel = os.path.join(mpq, "data", "global", "excel")
    plugins = os.path.join(mod_dir, "d2rloader", "plugins")
    os.makedirs(excel, exist_ok=True)
    os.makedirs(plugins, exist_ok=True)

    with open(os.path.join(mpq, "modinfo.json"), "w", encoding="utf-8") as f:
        json.dump({"name": mod_name, "savepath": f"{mod_name}/"}, f)
    with open(os.path.join(mpq, "castalia_version.json"), "w", encoding="utf-8") as f:
        json.dump({"mod_name": mod_name, "version": version, "save_schema": 2}, f)
    with open(os.path.join(excel, "skills.txt"), "w", encoding="utf-8") as f:
        f.write("skill\tId\r\nAttack\t0\r\n")
    with open(os.path.join(excel, "levels.txt"), "w", encoding="utf-8") as f:
        f.write("Name\tId\tWaypoint\r\nBlood Moor\t2\t255\r\n")
    with open(os.path.join(plugins, "castalia.dll"), "wb") as f:
        f.write(b"CASTALIA_DLL_V1")
    with open(os.path.join(plugins, "d2rl-horror-night.dll"), "wb") as f:
        f.write(b"HORROR_DLL_V1")


class TestModManifestAndIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="castalia_iso_test_")
        self.game_dir = os.path.join(self.tmp, "D2R")
        self.data_dir = os.path.join(self.tmp, "hub_data")
        self.save_dir = os.path.join(self.tmp, "Saved Games", "Diablo II Resurrected", "mods", "castalia")
        os.makedirs(self.game_dir, exist_ok=True)
        os.makedirs(self.save_dir, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_manifest_detects_modified_extra_and_dll_and_allows_toggled_plugin(self):
        mod_dir = os.path.join(self.game_dir, "mods", "castalia")
        _seed_fake_mod(mod_dir, version="1.0.17")
        manifest = build_mod_manifest(mod_dir, version="1.0.17", include_expedition_hashes=False)

        ok, mismatches = verify_mod_against_manifest(mod_dir, manifest)
        self.assertTrue(ok, f"Clean mod failed verification: {mismatches}")

        # Moving d2rl-horror-night.dll to plugins_disabled/ (user toggled Atmosphere OFF) must still pass
        disabled_dir = os.path.join(mod_dir, "d2rloader", "plugins_disabled")
        os.makedirs(disabled_dir, exist_ok=True)
        shutil.move(
            os.path.join(mod_dir, "d2rloader", "plugins", "d2rl-horror-night.dll"),
            os.path.join(disabled_dir, "d2rl-horror-night.dll"),
        )
        ok, mismatches = verify_mod_against_manifest(mod_dir, manifest)
        self.assertTrue(ok, f"Toggled Atmosphere DLL caused false mismatch: {mismatches}")

        # Modifying skills.txt must fail
        skills_path = os.path.join(mod_dir, "castalia.mpq", "data", "global", "excel", "skills.txt")
        with open(skills_path, "a", encoding="utf-8") as f:
            f.write("DirtySkill\t999\r\n")
        ok, mismatches = verify_mod_against_manifest(mod_dir, manifest)
        self.assertFalse(ok)
        self.assertIn("modified:castalia.mpq/data/global/excel/skills.txt", mismatches)

        # Dropping an extra prototype .txt file must fail
        extra_path = os.path.join(mod_dir, "castalia.mpq", "data", "global", "excel", "prototype.txt")
        with open(extra_path, "w", encoding="utf-8") as f:
            f.write("test\r\n")
        ok, mismatches = verify_mod_against_manifest(mod_dir, manifest)
        self.assertFalse(ok)
        self.assertIn("extra:castalia.mpq/data/global/excel/prototype.txt", mismatches)

        # Swapping castalia.dll with a debug build must fail
        with open(os.path.join(mod_dir, "d2rloader", "plugins", "castalia.dll"), "wb") as f:
            f.write(b"DEBUG_DLL_PROTOTYPE")
        ok, mismatches = verify_mod_against_manifest(mod_dir, manifest)
        self.assertFalse(ok)
        self.assertIn("modified:d2rloader/plugins/castalia.dll", mismatches)

    def test_ensure_version_installed_auto_heals_dirty_release_mod(self):
        hub = CastaliaHub(
            data_dir=self.data_dir,
            d2r_game_dir=self.game_dir,
            d2r_save_dir=self.save_dir,
            dev_mode=False,
        )
        # Seed official cached v1.0.17 + manifest
        cache_mod = os.path.join(hub.versions_dir, "v1.0.17", "mods", "castalia")
        _seed_fake_mod(cache_mod, version="1.0.17")
        manifest = build_mod_manifest(cache_mod, version="1.0.17", include_expedition_hashes=False)
        with open(os.path.join(cache_mod, "castalia.mpq", MANIFEST_FILENAME), "w", encoding="utf-8") as f:
            json.dump(manifest, f)

        # First install -> swapped:1.0.17
        res1 = hub.ensure_version_installed("1.0.17")
        self.assertEqual(res1, "swapped:1.0.17")

        # Second call while clean -> already_installed:1.0.17
        res2 = hub.ensure_version_installed("1.0.17")
        self.assertEqual(res2, "already_installed:1.0.17")

        # Simulate dirty local edit to live mods/castalia/ (same version in castalia_version.json!)
        live_skills = os.path.join(self.game_dir, "mods", "castalia", "castalia.mpq", "data", "global", "excel", "skills.txt")
        with open(live_skills, "a", encoding="utf-8") as f:
            f.write("MercEffigyHack\t777\r\n")

        # ensure_version_installed must catch the hash mismatch and auto-heal from cache!
        res3 = hub.ensure_version_installed("1.0.17")
        self.assertEqual(res3, "healed:1.0.17")

        # Verify file is restored to pristine release contents
        with open(live_skills, "r", encoding="utf-8") as f:
            self.assertNotIn("MercEffigyHack", f.read())

    def test_dev_mode_isolates_mod_config_profiles_and_saves(self):
        # First initialize release hub so config.json exists
        rel_hub = CastaliaHub(
            data_dir=self.data_dir,
            d2r_game_dir=self.game_dir,
            d2r_save_dir=self.save_dir,
            dev_mode=False,
        )
        self.assertEqual(rel_hub.mod_name, "castalia")
        self.assertFalse(rel_hub.is_dev_mode)

        # Now initialize dev hub against the same data_dir
        dev_hub = CastaliaHub(
            data_dir=self.data_dir,
            d2r_game_dir=self.game_dir,
            dev_mode=True,
        )
        self.assertTrue(dev_hub.is_dev_mode)
        self.assertEqual(dev_hub.mod_name, "castalia-dev")
        self.assertTrue(dev_hub.config_path.endswith("config_dev.json"))
        self.assertTrue(dev_hub.profiles_dir.endswith("profiles_dev"))
        self.assertTrue(dev_hub.active_profile_path.endswith("active_profile_dev.json"))
        self.assertEqual(os.path.basename(dev_hub.config["d2r_save_dir"]), "castalia-dev")
        self.assertEqual(dev_hub._mod_dir(), os.path.join(self.game_dir, "mods", "castalia-dev"))
        self.assertEqual(dev_hub._mod_mpq_dir(), os.path.join(self.game_dir, "mods", "castalia-dev", "castalia-dev.mpq"))

        # Dev hub never overwrites castalia-dev in ensure_version_installed
        self.assertEqual(dev_hub.ensure_version_installed("1.0.17"), "dev_local")

        # Release config.json must remain untouched
        with open(rel_hub.config_path, "r", encoding="utf-8") as f:
            rel_cfg = json.load(f)
        self.assertEqual(os.path.basename(rel_cfg["d2r_save_dir"]), "castalia")


if __name__ == "__main__":
    unittest.main()
