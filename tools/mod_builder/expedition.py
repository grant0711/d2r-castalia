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

    # 3. item-names.json: display name for `tsc`
    if update_strings:
        label = TOTEM_NAME if enabled else "Scroll of Town Portal"
        update_mod_strings_json("item-names.json", [(0, "tsc", label)])

    return {
        "enabled": int(enabled),
        "field_wps_disabled": field_wps_disabled,
        "town_wps_kept": town_wps_kept,
        "totem_configured": totem_configured,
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
        f"town_wps_kept={res['town_wps_kept']}, totem_configured={res['totem_configured']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
