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

            # Enable Expedition Mode
            res_on = apply_expedition_mode(enabled=True, excel_dir=tmp, vanilla_excel_dir=src_excel, update_strings=False)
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
            self.assertEqual(est["spawnable"], "0")
            self.assertEqual(est["quest"], "10")

            # Verify Summoning Stone unique (carry1=1099, 7 charges of Townportal O Skill 411)
            with open(os.path.join(tmp, "uniqueitems.txt"), "r", encoding="utf-8-sig", newline="") as f:
                u_by_name = {r["index"]: r for r in csv.DictReader(f, delimiter="\t") if r.get("index")}
            stone = u_by_name[SUMMON_STONE_NAME]
            self.assertEqual(stone["code"], SUMMON_STONE_CODE)
            self.assertEqual(stone["carry1"], SUMMON_STONE_CARRY1)
            self.assertEqual(stone["prop1"], "charged")
            self.assertEqual(stone["par1"], SUMMON_ALLY_SKILL_ID)
            self.assertEqual(stone["min1"], SUMMON_STONE_CHARGES)

            # Disable Expedition Mode -> clean revert
            apply_expedition_mode(enabled=False, excel_dir=tmp, vanilla_excel_dir=src_excel, update_strings=False)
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


if __name__ == "__main__":
    unittest.main()
