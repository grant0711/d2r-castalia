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
    TOTEM_GOLD_COST,
    TOTEM_VENDORS,
    TOWN_LEVEL_IDS,
    apply_expedition_mode,
)


class TestExpeditionMode(unittest.TestCase):
    def test_enable_and_disable_expedition_mode(self):
        tmp = tempfile.mkdtemp(prefix="castalia_exp_")
        try:
            src_excel = os.path.join(VANILLA_ROOT, "data", "global", "excel")
            for fname in ("levels.txt", "misc.txt"):
                shutil.copy2(os.path.join(src_excel, fname), os.path.join(tmp, fname))

            # Enable Expedition Mode
            res_on = apply_expedition_mode(enabled=True, excel_dir=tmp, vanilla_excel_dir=src_excel, update_strings=False)
            self.assertEqual(res_on["field_wps_disabled"], 34)
            self.assertEqual(res_on["town_wps_kept"], 5)
            self.assertEqual(res_on["totem_configured"], 1)
            self.assertEqual(res_on["field_wp_objs_hidden"], 11)
            self.assertGreater(res_on["automap_wps_cleared"], 15)

            with open(os.path.join(tmp, "levels.txt"), "r", encoding="utf-8-sig", newline="") as f:
                active_wps = {
                    int(r["Id"]): r["Waypoint"]
                    for r in csv.DictReader(f, delimiter="\t")
                    if (r.get("Id") or "").isdigit() and (r.get("Waypoint") or "255").strip() != "255"
                }
            self.assertEqual(set(active_wps.keys()), TOWN_LEVEL_IDS)

            with open(os.path.join(tmp, "misc.txt"), "r", encoding="utf-8-sig", newline="") as f:
                by_code = {r["code"]: r for r in csv.DictReader(f, delimiter="\t") if r.get("code")}
            tsc = by_code["tsc"]
            self.assertEqual(tsc["cost"], str(TOTEM_GOLD_COST))
            for v in TOTEM_VENDORS:
                self.assertEqual(tsc[f"{v}Min"], "1")
                self.assertEqual(tsc[f"{v}Max"], "1")
                self.assertEqual(by_code["tbk"][f"{v}Min"], "")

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
            for v in TOTEM_VENDORS:
                self.assertEqual(by_code2["tsc"][f"{v}Min"], "")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
