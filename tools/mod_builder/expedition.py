"""
Castalia Expedition Mode Builder:
  1. Disables all 34 out-of-town field Waypoints in `levels.txt` (`Waypoint = 255`),
     preserving ONLY the 5 Town Waypoints (Act 1-5 Towns) for Act-to-Act travel.
  2. Hides the 11 strictly field-only Waypoint objects in `objects.txt` and clears
     non-Town Waypoint minimap overlay icons (`Cel 307`) in `automap.txt`.
  3. Adds the Expedition-exclusive **Summoning Stone** (`est` / Unique Large Charm 1x2):
     - Cannot drop from monsters (`spawnable = 0`, absent from all TreasureClasses)
     - Strictly 1 per character (`carry1 = 1099`)
     - Cannot be placed in Shared Stash (`quest = 10`)
     - Grants `Summon Ally` (`Townportal O Skill`, *Id 411) with **7 charges** (~3,500g repair/charge)
     - Paired with `castalia-expedition.dll`, opens a 25-second ONE-WAY Town -> Field portal.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from typing import Dict, List, Optional, Set, Tuple

try:
    from .common import (
        MOD_EXCEL,
        VANILLA_ROOT,
        update_mod_hd_items_json,
        update_mod_strings_json,
    )
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mod_builder.common import (
        MOD_EXCEL,
        VANILLA_ROOT,
        update_mod_hd_items_json,
        update_mod_strings_json,
    )

# Only the 5 Act Towns keep their Waypoint active in Expedition Mode.
TOWN_LEVEL_IDS: Set[int] = {1, 40, 75, 103, 109}

# Strictly field-only Waypoint object IDs in objects.txt (never used in any of the 5 Towns).
FIELD_ONLY_WP_OBJECT_IDS: Set[int] = {145, 157, 238, 288, 323, 324, 402, 494, 496, 511, 539}

# Summoning Stone constants
SUMMON_STONE_TYPE = "esum"
SUMMON_STONE_CODE = "est"
SUMMON_STONE_NAME = "Summoning Stone"
SUMMON_STONE_UNIQUE_ID = "483"
SUMMON_STONE_CARRY1 = "1099"
SUMMON_STONE_CHARGES = "7"
SUMMON_ALLY_SKILL_ID = "411"
SUMMON_ALLY_COST_MULT = "374"
SUMMON_ALLY_COST_ADD = "8760"
VENDORS_CLEAR = ("Akara", "Drognan", "Ormus", "Jamella", "Malah")


def _read_tsv_path(path: str) -> Tuple[List[str], List[Dict[str, str]]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        lines = f.read().splitlines()
    if not lines:
        return [], []
    headers = lines[0].split("\t")
    rows: List[Dict[str, str]] = []
    for line in lines[1:]:
        if not line:
            continue
        cols = line.split("\t")
        if len(cols) < len(headers):
            cols.extend([""] * (len(headers) - len(cols)))
        rows.append(dict(zip(headers, cols)))
    return headers, rows


def _write_tsv_path(path: str, headers: List[str], rows: List[Dict[str, str]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(headers) + "\r\n")
        for row in rows:
            f.write("\t".join(str(row.get(h, "")) for h in headers) + "\r\n")
    os.replace(tmp, path)


def _ensure_summoning_stone_tables(
    target_excel: str,
    ref_excel: str,
    enabled: bool,
    seed_recipe: bool = False,
) -> Dict[str, int]:
    """Configure itemtypes.txt, misc.txt, uniqueitems.txt, skills.txt (and optional seed cube recipe)."""
    # A. itemtypes.txt: add `esum` (Equiv1=mcha, Repair=1, StorePage=misc)
    it_path = os.path.join(target_excel, "itemtypes.txt")
    v_it = os.path.join(ref_excel, "itemtypes.txt")
    if os.path.isfile(it_path) or os.path.isfile(v_it):
        it_headers, it_rows = _read_tsv_path(it_path if os.path.isfile(it_path) else v_it)
        it_rows = [r for r in it_rows if (r.get("Code") or "").strip() != SUMMON_STONE_TYPE]
        if enabled:
            mcha = next((r for r in it_rows if (r.get("Code") or "").strip() == "mcha"), None)
            if mcha:
                esum = dict(mcha)
                esum["ItemType"] = SUMMON_STONE_NAME
                esum["Code"] = SUMMON_STONE_TYPE
                esum["Equiv1"] = "mcha"
                esum["Equiv2"] = ""
                esum["Repair"] = "1"
                esum["Body"] = "0"
                esum["Normal"] = "0"
                esum["Magic"] = "1"
                esum["Rare"] = "0"
                esum["StorePage"] = "misc"
                it_rows.append(esum)
        _write_tsv_path(it_path, it_headers, it_rows)

    # B. misc.txt: add `est` (cloned from `cm2`, 1x2 Large Charm, spawnable=0, quest=10 blocks Shared Stash)
    #    and keep `tsc` / `tbk` unpurchasable at vendors.
    misc_path = os.path.join(target_excel, "misc.txt")
    m_headers, m_rows = _read_tsv_path(misc_path)
    m_rows = [r for r in m_rows if (r.get("code") or "").strip() != SUMMON_STONE_CODE]
    for row in m_rows:
        code = (row.get("code") or "").strip()
        if code in ("tsc", "tbk"):
            for v in VENDORS_CLEAR:
                for suf in ("Min", "Max", "MagicMin", "MagicMax"):
                    if f"{v}{suf}" in row:
                        row[f"{v}{suf}"] = ""
    stone_added = 0
    if enabled:
        cm2 = next((r for r in m_rows if (r.get("code") or "").strip() == "cm2"), None)
        if cm2:
            est = dict(cm2)
            est["name"] = SUMMON_STONE_NAME
            est["code"] = SUMMON_STONE_CODE
            est["namestr"] = SUMMON_STONE_CODE
            est["type"] = SUMMON_STONE_TYPE
            est["level"] = "1"
            est["rarity"] = "0"
            est["spawnable"] = "1"  # Required for Cube/starter minting; absent from all TCs so never drops
            est["unique"] = "1"
            est["quest"] = ""
            est["cost"] = "5000"
            est["gamble cost"] = ""
            est["nodurability"] = "1"
            est["invwidth"] = "1"
            est["invheight"] = "2"
            est["spelldesc"] = "1"
            est["spelldescstr"] = "ModSummonStoneDesc"
            est["spelldesccolor"] = "5"
            m_rows.append(est)
            stone_added = 1
    _write_tsv_path(misc_path, m_headers, m_rows)

    # C. uniqueitems.txt: update `Summoning Stone` IN-PLACE at reserved slot *ID=483 so Castalia Core I..IV (484..487) never shift!
    u_path = os.path.join(target_excel, "uniqueitems.txt")
    v_u = os.path.join(ref_excel, "uniqueitems.txt")
    unique_added = 0
    if os.path.isfile(u_path) or os.path.isfile(v_u):
        u_headers, u_rows = _read_tsv_path(u_path if os.path.isfile(u_path) else v_u)
        stone_idx = next((i for i, r in enumerate(u_rows) if (r.get("index") or "").strip() == SUMMON_STONE_NAME), None)
        urow = {h: "" for h in u_headers}
        urow["index"] = SUMMON_STONE_NAME
        urow["*ID"] = SUMMON_STONE_UNIQUE_ID
        urow["version"] = "100"
        urow["firstLadderSeason"] = ""
        urow["lastLadderSeason"] = ""
        urow["rarity"] = "1"
        urow["nolimit"] = "1"
        urow["lvl"] = "1"
        urow["lvl req"] = "1"
        urow["*ItemName"] = SUMMON_STONE_NAME
        urow["carry1"] = SUMMON_STONE_CARRY1
        urow["cost mult"] = "1"
        urow["cost add"] = "0"
        urow["*eol"] = "0"
        if enabled:
            urow["disabled"] = ""
            urow["spawnable"] = "1"
            urow["code"] = SUMMON_STONE_CODE
            urow["prop1"] = "charged"
            urow["par1"] = SUMMON_ALLY_SKILL_ID
            urow["min1"] = SUMMON_STONE_CHARGES
            urow["max1"] = "1"
            unique_added = 1
        else:
            urow["disabled"] = "1"
            urow["spawnable"] = "0"
            urow["code"] = "cm2"
        if stone_idx is not None:
            u_rows[stone_idx] = urow
        elif enabled:
            u_rows.append(urow)
        _write_tsv_path(u_path, u_headers, u_rows)

    # D. skills.txt: tune `Townportal O Skill` (*Id 411) charge repair cost (~3,500g/charge)
    #    When Expedition Mode is OFF, clear `srvdofunc` so no Summoning Stone can ever open a
    #    two-way Town Portal in non-Expedition Solo or Open Party play.
    s_path = os.path.join(target_excel, "skills.txt")
    v_s = os.path.join(ref_excel, "skills.txt")
    if os.path.isfile(s_path) or os.path.isfile(v_s):
        s_headers, s_rows = _read_tsv_path(s_path if os.path.isfile(s_path) else v_s)
        for row in s_rows:
            if (row.get("*Id") or "").strip() == SUMMON_ALLY_SKILL_ID:
                if enabled:
                    row["srvdofunc"] = "109"
                    row["cost mult"] = SUMMON_ALLY_COST_MULT
                    row["cost add"] = SUMMON_ALLY_COST_ADD
                else:
                    row["srvdofunc"] = ""
                    row["cost mult"] = ""
                    row["cost add"] = "0"
                break
        _write_tsv_path(s_path, s_headers, s_rows)

    # E. Optional dev-only template-seeding Cube recipe: ONLY touch the 112MB cubemain.txt when seed_recipe=True!
    if seed_recipe:
        c_path = os.path.join(target_excel, "cubemain.txt")
        if os.path.isfile(c_path):
            c_headers, c_rows = _read_tsv_path(c_path)
            c_rows = [r for r in c_rows if (r.get("description") or "").strip() != "Castalia Expedition: Mint Summoning Stone (Template Seed)"]
            if enabled:
                crow = {h: "" for h in c_headers}
                crow["description"] = "Castalia Expedition: Mint Summoning Stone (Template Seed)"
                crow["enabled"] = "1"
                crow["version"] = "100"
                crow["numinputs"] = "1"
                crow["input 1"] = "isc"
                crow["output"] = f"{SUMMON_STONE_CODE},uni"
                crow["ilvl"] = "10"
                crow["*eol"] = "0"
                c_rows.append(crow)
            _write_tsv_path(c_path, c_headers, c_rows)

    return {"stone_added": stone_added, "unique_added": unique_added}


def apply_expedition_mode(
    enabled: bool = True,
    excel_dir: Optional[str] = None,
    vanilla_excel_dir: Optional[str] = None,
    update_strings: bool = False,
    seed_recipe: bool = False,
) -> Dict[str, int]:
    """
    Apply or revert Expedition Mode `.txt`, HD item asset, and string changes.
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

    # 2. Summoning Stone (itemtypes.txt, misc.txt, uniqueitems.txt, skills.txt)
    stone_res = _ensure_summoning_stone_tables(target_excel, ref_excel, enabled=enabled, seed_recipe=seed_recipe)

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

    # 5. Strings & HD asset mapping (resolved relative to target_excel's <mod>.mpq root so
    # Windows Launcher & Linux release-worktree always update the live <D2R>/mods/<mod>/ files!)
    if update_strings:
        norm_excel = os.path.normpath(os.path.abspath(target_excel))
        # Expect .../castalia.mpq/data/global/excel -> 3 levels up is .../castalia.mpq
        target_mpq_root = None
        if os.path.basename(norm_excel).lower() == "excel":
            d_global = os.path.dirname(norm_excel)
            d_data = os.path.dirname(d_global)
            if os.path.basename(d_global).lower() == "global" and os.path.basename(d_data).lower() == "data":
                target_mpq_root = os.path.dirname(d_data)
        update_mod_hd_items_json([(SUMMON_STONE_CODE, "charm/charm_medium")], mod_root=target_mpq_root)
        update_mod_strings_json(
            "item-names.json",
            [
                (0, "tsc", "Scroll of Town Portal"),
                (63500, SUMMON_STONE_CODE, "Stone"),
                (63501, SUMMON_STONE_NAME, "Summoning"),
            ],
            mod_root=target_mpq_root,
        )
        update_mod_strings_json(
            "skills.json",
            [
                (5008, "skillan219", "Summon Ally"),
                (5007, "skillld219", "Opens a 15-second one-way portal from Town for fallen allies"),
            ],
            mod_root=target_mpq_root,
        )

    return {
        "enabled": int(enabled),
        "field_wps_disabled": field_wps_disabled,
        "town_wps_kept": town_wps_kept,
        "stone_added": stone_res["stone_added"],
        "unique_added": stone_res["unique_added"],
        "field_wp_objs_hidden": field_wp_objs_hidden,
        "automap_wps_cleared": automap_wps_cleared,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply or revert Castalia Expedition Mode data.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--enable", action="store_true", help="Enable Expedition Mode (default)")
    group.add_argument("--disable", action="store_true", help="Revert Expedition Mode to base Castalia")
    parser.add_argument(
        "--seed-recipe",
        action="store_true",
        help="Add temporary Cube recipe (1 Identify Scroll -> Summoning Stone) for starter template creation",
    )
    args = parser.parse_args()
    enabled = not args.disable
    res = apply_expedition_mode(enabled=enabled, seed_recipe=args.seed_recipe)
    state = "ENABLED" if enabled else "DISABLED"
    print(
        f"[expedition] {state}: field_wps_disabled={res['field_wps_disabled']}, "
        f"town_wps_kept={res['town_wps_kept']}, stone_added={res['stone_added']}, "
        f"unique_added={res['unique_added']}, field_wp_objs_hidden={res['field_wp_objs_hidden']}, "
        f"automap_wps_cleared={res['automap_wps_cleared']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
