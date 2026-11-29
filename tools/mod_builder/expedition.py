"""
Castalia Expedition Mode Builder (Prototype):
  1. Disables all 34 out-of-town field Waypoints in `levels.txt` (`Waypoint = 255`),
     preserving ONLY the 5 Town Waypoints (Act 1-5 Towns) for Act-to-Act travel.
  2. Repurposes `tsc` in `misc.txt` + `item-names.json` as the purchasable
     `Totem of Resurrection` (sold by Town magic vendors, single-use, never dropped in TCs).
     Paired with the Host-side `castalia-expedition.dll` server plugin, casting a Totem
     in the field opens a 25-second ONE-WAY Town -> Field portal for fallen allies.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from typing import Dict, List, Optional, Set, Tuple

try:
    from .common import MOD_EXCEL, VANILLA_ROOT, update_mod_strings_json
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mod_builder.common import MOD_EXCEL, VANILLA_ROOT, update_mod_strings_json

# Only the 5 Act Towns keep their Waypoint active in Expedition Mode.
TOWN_LEVEL_IDS: Set[int] = {1, 40, 75, 103, 109}

# Strictly field-only Waypoint object IDs in objects.txt (never used in any of the 5 Towns).
# Hiding these erases their stone graphic, collision, hover text, and minimap icon cleanly.
# (The 3 shared Town/Field IDs 119, 237, 429 are erased at runtime on non-Town levels by castalia-expedition.dll.)
FIELD_ONLY_WP_OBJECT_IDS: Set[int] = {145, 157, 238, 288, 323, 324, 402, 494, 496, 511, 539}

# Town magic vendors who sell the Totem of Resurrection.
TOTEM_VENDORS: Tuple[str, ...] = ("Akara", "Drognan", "Ormus", "Jamella", "Malah")
TOTEM_GOLD_COST: int = 3500
TOTEM_NAME: str = "Totem of Resurrection"


def _read_tsv_path(path: str) -> Tuple[List[str], List[Dict[str, str]]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        headers = list(reader.fieldnames or [])
        rows = list(reader)
    return headers, rows


def _write_tsv_path(path: str, headers: List[str], rows: List[Dict[str, str]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=headers,
            delimiter="\t",
            lineterminator="\r\n",
            extrasaction="ignore",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({h: row.get(h, "") for h in headers})


def apply_expedition_mode(
    enabled: bool = True,
    excel_dir: Optional[str] = None,
    vanilla_excel_dir: Optional[str] = None,
    update_strings: bool = True,
) -> Dict[str, int]:
    """
    Apply or revert Expedition Mode `.txt` changes in `excel_dir` (defaults to `MOD_EXCEL`).
    """
    target_excel = excel_dir or MOD_EXCEL
    ref_excel = vanilla_excel_dir or os.path.join(VANILLA_ROOT, "data/global/excel")

    # 1. levels.txt: disable all 34 field Waypoints (keep 5 Town Waypoints)
    levels_path = os.path.join(target_excel, "levels.txt")
    l_headers, l_rows = _read_tsv_path(levels_path)

    vanilla_wp_by_id: Dict[int, str] = {}
    if not enabled:
        v_levels = os.path.join(ref_excel, "levels.txt")
        if os.path.isfile(v_levels):
            _, v_rows = _read_tsv_path(v_levels)
            for vr in v_rows:
                raw_id = (vr.get("Id") or "").strip()
                if raw_id.isdigit():
                    vanilla_wp_by_id[int(raw_id)] = (vr.get("Waypoint") or "255").strip()

    field_wps_disabled = 0
    town_wps_kept = 0
    for row in l_rows:
        raw_id = (row.get("Id") or "").strip()
        if not raw_id.isdigit():
            continue
        lid = int(raw_id)
        wp = (row.get("Waypoint") or "255").strip()
        if enabled:
            if lid in TOWN_LEVEL_IDS:
                if wp != "255":
                    town_wps_kept += 1
            else:
                if wp != "255":
                    row["Waypoint"] = "255"
                    field_wps_disabled += 1
        else:
            if lid in vanilla_wp_by_id:
                row["Waypoint"] = vanilla_wp_by_id[lid]
                if vanilla_wp_by_id[lid] != "255" and lid in TOWN_LEVEL_IDS:
                    town_wps_kept += 1

    _write_tsv_path(levels_path, l_headers, l_rows)

    # 2. misc.txt: configure `tsc` as purchasable Totem of Resurrection (when enabled)
    misc_path = os.path.join(target_excel, "misc.txt")
    m_headers, m_rows = _read_tsv_path(misc_path)
    totem_configured = 0
    for row in m_rows:
        code = (row.get("code") or "").strip()
        if code == "tsc":
            if enabled:
                row["cost"] = str(TOTEM_GOLD_COST)
                row["gamble cost"] = ""
                for v in TOTEM_VENDORS:
                    if f"{v}Min" in row:
                        row[f"{v}Min"] = "1"
                    if f"{v}Max" in row:
                        row[f"{v}Max"] = "1"
                    if f"{v}MagicMin" in row:
                        row[f"{v}MagicMin"] = ""
                    if f"{v}MagicMax" in row:
                        row[f"{v}MagicMax"] = ""
                totem_configured = 1
            else:
                row["cost"] = "400"
                for v in TOTEM_VENDORS:
                    for suf in ("Min", "Max", "MagicMin", "MagicMax"):
                        if f"{v}{suf}" in row:
                            row[f"{v}{suf}"] = ""
        elif code == "tbk":
            # Tome of Town Portal remains completely unpurchasable in both modes
            for v in TOTEM_VENDORS:
                for suf in ("Min", "Max", "MagicMin", "MagicMax"):
                    if f"{v}{suf}" in row:
                        row[f"{v}{suf}"] = ""

    _write_tsv_path(misc_path, m_headers, m_rows)

    # 3. objects.txt: hide strictly field-only Waypoint objects (keep Town WPs untouched)
    objects_path = os.path.join(target_excel, "objects.txt")
    v_objects_path = os.path.join(ref_excel, "objects.txt")
    field_wp_objs_hidden = 0
    if os.path.isfile(v_objects_path):
        src_obj = objects_path if os.path.isfile(objects_path) else v_objects_path
        o_headers, o_rows = _read_tsv_path(src_obj)
        v_obj_by_id: Dict[int, Dict[str, str]] = {}
        if not enabled:
            _, vo_rows = _read_tsv_path(v_objects_path)
            for vr in vo_rows:
                rid = (vr.get("*ID") or "").strip()
                if rid.isdigit():
                    v_obj_by_id[int(rid)] = vr
        for row in o_rows:
            rid = (row.get("*ID") or "").strip()
            if not rid.isdigit():
                continue
            oid = int(rid)
            if oid not in FIELD_ONLY_WP_OBJECT_IDS:
                continue
            if enabled:
                for col in ("Draw", "Selectable0", "Selectable1", "Selectable2", "HasCollision0", "OperateFn", "AutoMap"):
                    if col in row:
                        row[col] = "0"
                field_wp_objs_hidden += 1
            elif oid in v_obj_by_id:
                for col in ("Draw", "Selectable0", "Selectable1", "Selectable2", "HasCollision0", "OperateFn", "AutoMap"):
                    if col in row and col in v_obj_by_id[oid]:
                        row[col] = v_obj_by_id[oid][col]
        _write_tsv_path(objects_path, o_headers, o_rows)

    # 4. automap.txt: remove Waypoint minimap overlay icon (Cel 307) from all non-Town levels
    automap_path = os.path.join(target_excel, "automap.txt")
    v_automap_path = os.path.join(ref_excel, "automap.txt")
    automap_wps_cleared = 0
    if os.path.isfile(v_automap_path):
        src_am = automap_path if (enabled and os.path.isfile(automap_path)) else v_automap_path
        a_headers, a_rows = _read_tsv_path(src_am)
        if enabled:
            for row in a_rows:
                lname = (row.get("LevelName") or "").strip()
                if lname.endswith("Town"):
                    continue
                for ccol in ("Cel1", "Cel2", "Cel3", "Cel4"):
                    if (row.get(ccol) or "").strip() == "307":
                        row[ccol] = "-1"
                        automap_wps_cleared += 1
        _write_tsv_path(automap_path, a_headers, a_rows)

    # 5. item-names.json: display name for `tsc`
    if update_strings:
        label = TOTEM_NAME if enabled else "Scroll of Town Portal"
        update_mod_strings_json("item-names.json", [(0, "tsc", label)])

    return {
        "enabled": int(enabled),
        "field_wps_disabled": field_wps_disabled,
        "town_wps_kept": town_wps_kept,
        "totem_configured": totem_configured,
        "field_wp_objs_hidden": field_wp_objs_hidden,
        "automap_wps_cleared": automap_wps_cleared,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply or revert Castalia Expedition Mode data.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--enable", action="store_true", help="Enable Expedition Mode (default)")
    group.add_argument("--disable", action="store_true", help="Revert Expedition Mode to base Castalia")
    args = parser.parse_args()
    enabled = not args.disable
    res = apply_expedition_mode(enabled=enabled)
    state = "ENABLED" if enabled else "DISABLED"
    print(
        f"[expedition] {state}: field_wps_disabled={res['field_wps_disabled']}, "
        f"town_wps_kept={res['town_wps_kept']}, totem_configured={res['totem_configured']}, "
        f"field_wp_objs_hidden={res['field_wp_objs_hidden']}, automap_wps_cleared={res['automap_wps_cleared']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
