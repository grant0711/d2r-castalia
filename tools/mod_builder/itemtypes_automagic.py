#!/usr/bin/env python3
"""
itemtypes_automagic.py
Step 5: Build itemtypes.txt and automagic.txt:
- Enable sockets on Javelins (jave, ajav) and Throwing Weapons (tkni, taxe):
  MaxSockets1 = 2, MaxSockets2 = 3, MaxSockets3 = 3
- Enable Magic & Rare Quivers on bowq (Arrows) and xboq (Bolts):
  Magic = "", Rare = "1", Normal = "0", AutoStack = "0"
- Add group 307 (Self-Replenishing, rep-quant = 10) to automagic.txt and also add
  mod2code = rep-quant (10) to group 302 rows so Amazon Javelins (am5, ama, amf)
  and all generic Throwing Weapons (group 307) automatically replenish stack quantity!
"""
import os
from typing import Dict, List

from mod_builder.common import MOD_ROOT, VANILLA_ROOT, read_excel_tsv, write_excel_tsv

# Vendor-vs-Field hidden item split:
# Every vendor-stocked weapon/armor gets a hidden clone whose primary itemtype is
# VENDOR_TYPE_MAP[orig_type] (Equiv1 = orig_type, Equiv2 = "vshp").
# All 4-char codes are guaranteed collision-free with vanilla & Castalia itemtypes.txt.
VENDOR_TAG_CODE = "vshp"
# Core martial weapons (including scepters) & generic armor split between Vendor ('vshp') and Field drops.
# Pure caster/class-offhand/helm types (staf, orb, wand, ashd, grim, head, pelt, phlm)
# are intentionally unsplit to stay safely under D2R's ~915 spawnable=1 weapon+armor ceiling.
VENDOR_TYPE_MAP: Dict[str, str] = {
    # Weapons (19 types)
    "abow": "vabw",
    "ajav": "vajv",
    "aspe": "vasp",
    "axe": "vaxe",
    "bow": "vbow",
    "club": "vclb",
    "h2h": "vh2h",
    "h2h2": "vh22",
    "hamm": "vham",
    "jave": "vjav",
    "knif": "vknf",
    "mace": "vmac",
    "pole": "vpol",
    "scep": "vscp",
    "spea": "vspe",
    "swor": "vswo",
    "taxe": "vtax",
    "tkni": "vtkn",
    "xbow": "vxbw",
    # Generic Armor (7 types)
    "belt": "vblt",
    "boot": "vbot",
    "circ": "vcir",
    "glov": "vglv",
    "helm": "vhlm",
    "shie": "vshi",
    "tors": "vtor",
}

# D2R Character Select screen checks armor.txt primary `type == "shie"` directly (without walking Equiv1)
# to orient 3D shield models in the off-hand; a custom primary type like `vshi` renders shields flipped/backwards.
# Vendor shields therefore KEEP primary `type = "shie"` and carry `vshp` via `type2` using these thin subtypes.
VENDOR_SHIELD_TYPE2_MAP: Dict[str, str] = {
    "lshi": "vlsh",
    "mshi": "vmsh",
    "hshi": "vhsh",
    "bshd": "vbsh",
}


def build_itemtypes(cfg: dict) -> str:
    headers, rows = read_excel_tsv("itemtypes.txt")
    by_code = {r["Code"]: r for r in rows if r.get("Code")}

    # 1. Enable sockets on Javelins (jave, ajav) and Throwing Knives/Axes (tkni, taxe)
    for tcode in ("tkni", "taxe", "jave", "ajav"):
        if tcode in by_code:
            row = by_code[tcode]
            row["MaxSockets1"] = "2"
            row["MaxSocketsLevelThreshold1"] = "25"
            row["MaxSockets2"] = "3"
            row["MaxSocketsLevelThreshold2"] = "40"
            row["MaxSockets3"] = "3"

    # 2. Enable Magic-only Quivers on bowq and xboq (Normal=0, Magic="", Rare="":
    # vendors still sell Normal white quivers via CharsiMin/Max, while monster drops roll Magic-only)
    for qcode in ("bowq", "xboq"):
        if qcode in by_code:
            row = by_code[qcode]
            row["Magic"] = ""
            row["Rare"] = ""
            row["Normal"] = "0"
            row["AutoStack"] = "0"

    # 3. Add dedicated 'malu' item type for Blacksmith's Malus (bml) so it can be gambled in gamble.txt
    # without inheriting from 'weap' (preventing monsters from ever dropping it in Weap TCs),
    # and 'umal' for Untempered Malus (um1), which inherits from 'blun' (-> 'mele' -> 'weap') so Charsi's
    # "Temper Malus" (Imbue) window accepts it and transforms it into a Rare Tempered Malus (um1,rar)!
    if "malu" not in by_code and "hamm" in by_code:
        malu = dict(by_code["hamm"])
        malu["ItemType"] = "Malus"
        malu["Code"] = "malu"
        malu["Equiv1"] = ""
        malu["Equiv2"] = ""
        malu["Body"] = "0"
        malu["BodyLoc1"] = ""
        malu["BodyLoc2"] = ""
        malu["Magic"] = "1"
        malu["Rare"] = ""
        malu["Normal"] = "0"
        malu["MaxSockets1"] = "0"
        malu["MaxSockets2"] = "0"
        malu["MaxSockets3"] = "0"
        rows.append(malu)

    if "umal" not in by_code and "hamm" in by_code:
        umal = dict(by_code["hamm"])
        umal["ItemType"] = "Untempered Malus"
        umal["Code"] = "umal"
        umal["Equiv1"] = "blun"
        umal["Equiv2"] = ""
        umal["Body"] = "1"
        umal["BodyLoc1"] = "rarm"
        umal["BodyLoc2"] = "larm"
        umal["Magic"] = ""
        umal["Rare"] = "1"
        umal["Normal"] = "0"
        umal["TreasureClass"] = "0"
        umal["Rarity"] = "0"
        umal["MaxSockets1"] = "0"
        umal["MaxSockets2"] = "0"
        umal["MaxSockets3"] = "0"
        rows.append(umal)

    # 4. Add Crafting Slot Umbrella ItemTypes ('jwly' for Ring/Amulet and 'btbl' for Boots/Belt)
    # so cubemain.txt can evaluate each disjoint slot group cleanly, AND wire up the Row 37 ('hlm1')
    # Mercenary Equipment inheritance trick so Hirelings can equip Gloves, Boots, Belts, Rings, and Amulets
    # without leaking Helm affixes or Helm cube recipes onto those item types!
    if rows[37].get("Code") == "helm" and rows[14].get("ItemType") == "Not Used":
        orig_helm = dict(rows[37])
        orig_unused = dict(rows[14])
        orig_helm["Equiv1"] = "armo"
        orig_helm["Equiv2"] = "hlm1"
        rows[14] = orig_helm
        by_code["helm"] = rows[14]

        hlm1 = dict(orig_unused)
        hlm1["ItemType"] = "Merc Equip"
        hlm1["Code"] = "hlm1"
        hlm1["Equiv1"] = ""
        hlm1["Equiv2"] = ""
        hlm1["Body"] = "0"
        hlm1["BodyLoc1"] = ""
        hlm1["BodyLoc2"] = ""
        rows[37] = hlm1
        by_code["hlm1"] = rows[37]

    if "jwly" not in by_code and "misc" in by_code:
        jwly = dict(by_code["misc"])
        jwly["ItemType"] = "Jewelry"
        jwly["Code"] = "jwly"
        jwly["Equiv1"] = "hlm1"
        jwly["Equiv2"] = ""
        rows.append(jwly)
    for c in ("ring", "amul"):
        if c in by_code:
            by_code[c]["Equiv2"] = "jwly"
    if "glov" in by_code:
        by_code["glov"]["Equiv2"] = "hlm1"

    if "btbl" not in by_code and "armo" in by_code:
        btbl = dict(by_code["armo"])
        btbl["ItemType"] = "Boots or Belt"
        btbl["Code"] = "btbl"
        btbl["Equiv1"] = "armo"
        btbl["Equiv2"] = "hlm1"
        rows.append(btbl)
    for c in ("boot", "belt"):
        if c in by_code:
            by_code[c]["Equiv2"] = "btbl"

    # 5. Configure 'herb' and 'ques' (used for 2x2 Lockboxes) with Normal = 1 so Lockboxes always drop
    # as normal items, and set AutoStack = 0 on 'key' so Lockbox Keys are individual 1x1 items.
    for ltype in ("herb", "ques"):
        if ltype in by_code:
            by_code[ltype]["Normal"] = "1"
            by_code[ltype]["Magic"] = ""
            by_code[ltype]["Rare"] = ""
    if "key" in by_code:
        by_code["key"]["AutoStack"] = "0"

    # 5b. Add '1hml' (One-Handed Melee) and '2hml' (Two-Handed Melee) item type tags so skills and masteries
    # (e.g., One-Handed Mastery, Two-Handed Mastery, Desperate Berserk) cleanly partition 1H vs. 2H melee weapons!
    if "1hml" not in by_code and "mele" in by_code:
        ohml = dict(by_code["mele"])
        ohml["ItemType"] = "One-Handed Melee"
        ohml["Code"] = "1hml"
        ohml["Equiv1"] = ""
        ohml["Equiv2"] = ""
        ohml["Body"] = "0"
        ohml["BodyLoc1"] = ""
        ohml["BodyLoc2"] = ""
        rows.append(ohml)
    if "2hml" not in by_code and "mele" in by_code:
        thml = dict(by_code["mele"])
        thml["ItemType"] = "Two-Handed Melee"
        thml["Code"] = "2hml"
        thml["Equiv1"] = ""
        thml["Equiv2"] = ""
        thml["Body"] = "0"
        thml["BodyLoc1"] = ""
        thml["BodyLoc2"] = ""
        rows.append(thml)
        by_code["2hml"] = thml

    # 5b2. Elemental Conduit Staff secondary tags ('sfir' Fire, 'scld' Cold, 'sltn' Lightning),
    #      assigned via weapons.txt type2 while keeping primary type='staf' (and inheriting '2hml').
    for c_code, c_name in (
        ("sfir", "Fire Conduit Staff"),
        ("scld", "Cold Conduit Staff"),
        ("sltn", "Lightning Conduit Staff"),
    ):
        if c_code not in by_code and "2hml" in by_code:
            cr = dict(by_code["2hml"])
            cr["ItemType"] = c_name
            cr["Code"] = c_code
            cr["Equiv1"] = "2hml"
            cr["Equiv2"] = ""
            cr["TreasureClass"] = "0"
            cr["Rarity"] = "0"
            rows.append(cr)
            by_code[c_code] = cr

    # 5b3. Remove hardcoded '+50% Damage to Undead' (blun ancestor) from Staves & Wands (pure caster noise),
    #      while keeping it on Paladin Scepters (scep) and keeping all 'rod' caster affixes (Mana/Res/FCR) intact!
    if "rod" in by_code:
        by_code["rod"]["Equiv1"] = "mele"
    if "scep" in by_code:
        by_code["scep"]["Equiv2"] = "blun"

    # 5c. Add 'bcas' (Bone Caster Armor umbrella), 'bhlm' (Bone Helm & Mask secondary type tag inheriting from 'bcas'),
    # and 'bshd' (Bone Shield secondary type tag inheriting from 'bcas') assigned via armor.txt 'type2' (keeping primary
    # 'type' as 'helm' / 'shie' so hardcoded 3D shield/helm attachment orientations remain 100% intact)!
    if "bcas" not in by_code and "armo" in by_code:
        bcas = dict(by_code["armo"])
        bcas["ItemType"] = "Bone Caster Armor"
        bcas["Code"] = "bcas"
        bcas["Equiv1"] = ""
        bcas["Equiv2"] = ""
        bcas["Body"] = "0"
        bcas["BodyLoc1"] = ""
        bcas["BodyLoc2"] = ""
        bcas["TreasureClass"] = "0"
        bcas["Rarity"] = "0"
        rows.append(bcas)
        by_code["bcas"] = bcas
    if "bhlm" not in by_code and "helm" in by_code:
        bhlm = dict(by_code["helm"])
        bhlm["ItemType"] = "Bone Helm"
        bhlm["Code"] = "bhlm"
        bhlm["Equiv1"] = "bcas"
        bhlm["Equiv2"] = ""
        bhlm["Body"] = "0"
        bhlm["BodyLoc1"] = ""
        bhlm["BodyLoc2"] = ""
        bhlm["TreasureClass"] = "0"
        bhlm["Rarity"] = "0"
        rows.append(bhlm)
        by_code["bhlm"] = bhlm
    if "bshd" not in by_code and "shie" in by_code:
        bshd = dict(by_code["shie"])
        bshd["ItemType"] = "Bone Shield"
        bshd["Code"] = "bshd"
        bshd["Equiv1"] = "bcas"
        bshd["Equiv2"] = ""
        bshd["Body"] = "0"
        bshd["BodyLoc1"] = ""
        bshd["BodyLoc2"] = ""
        bshd["TreasureClass"] = "0"
        bshd["Rarity"] = "0"
        rows.append(bshd)
        by_code["bshd"] = bshd

    # 5d. Add Light / Medium / Heavy secondary type2 tags for Body Armor, Standard Shields,
    # Paladin Shields, Gloves, and Boots (leaving primary 'type' untouched for 3D rendering/UI!).
    weight_subtypes = [
        ("ltor", "Light Body Armor", "tors"),
        ("mtor", "Medium Body Armor", "tors"),
        ("htor", "Heavy Body Armor", "tors"),
        ("ctor", "Caster Body Armor", "tors"),
        ("lshi", "Light Shield", "shie"),
        ("mshi", "Medium Shield", "shie"),
        ("hshi", "Heavy Shield", "shie"),
        ("lash", "Light Paladin Shield", "ashd"),
        ("mash", "Medium Paladin Shield", "ashd"),
        ("hash", "Heavy Paladin Shield", "ashd"),
        ("lglv", "Light Gloves", "glov"),
        ("mglv", "Medium Gloves", "glov"),
        ("hglv", "Heavy Gloves", "glov"),
        ("lbot", "Light Boots", "boot"),
        ("mbot", "Medium Boots", "boot"),
        ("hbot", "Heavy Boots", "boot"),
    ]
    for wcode, wname, parent_code in weight_subtypes:
        if wcode not in by_code and parent_code in by_code:
            wr = dict(by_code[parent_code])
            wr["ItemType"] = wname
            wr["Code"] = wcode
            wr["Equiv1"] = ""
            wr["Equiv2"] = ""
            wr["Body"] = "0"
            wr["BodyLoc1"] = ""
            wr["BodyLoc2"] = ""
            wr["TreasureClass"] = "0"
            wr["Rarity"] = "0"
            rows.append(wr)
            by_code[wcode] = wr

    # 5e. Add 'vshp' (Vendor Shop Item) tag + thin 4-char vendor subtypes (Equiv1=orig_type, Equiv2=vshp)
    # so vendor-shopped weapons & armor inherit 100% of crafting/equip/skill rules while field-only
    # affix boost twin rows exclude 'vshp' via etype.
    if VENDOR_TAG_CODE not in by_code and "armo" in by_code:
        vshp = dict(by_code["armo"])
        vshp["ItemType"] = "Vendor Shop Item"
        vshp["Code"] = VENDOR_TAG_CODE
        vshp["Equiv1"] = ""
        vshp["Equiv2"] = ""
        vshp["Body"] = "0"
        vshp["BodyLoc1"] = ""
        vshp["BodyLoc2"] = ""
        vshp["TreasureClass"] = "0"
        vshp["Rarity"] = "0"
        rows.append(vshp)
        by_code[VENDOR_TAG_CODE] = vshp
    for orig_code, vcode in VENDOR_TYPE_MAP.items():
        if vcode not in by_code and orig_code in by_code:
            vr = dict(by_code[orig_code])
            vr["ItemType"] = f"Vendor {by_code[orig_code]['ItemType']}"
            vr["Code"] = vcode
            vr["Equiv1"] = orig_code
            vr["Equiv2"] = VENDOR_TAG_CODE
            vr["TreasureClass"] = "0"
            vr["Rarity"] = "0"
            rows.append(vr)
            by_code[vcode] = vr
    for orig_t2, vt2 in VENDOR_SHIELD_TYPE2_MAP.items():
        if vt2 not in by_code and orig_t2 in by_code:
            vr = dict(by_code[orig_t2])
            vr["ItemType"] = f"Vendor {by_code[orig_t2]['ItemType']}"
            vr["Code"] = vt2
            vr["Equiv1"] = orig_t2
            vr["Equiv2"] = VENDOR_TAG_CODE
            vr["Body"] = "0"
            vr["BodyLoc1"] = ""
            vr["BodyLoc2"] = ""
            vr["TreasureClass"] = "0"
            vr["Rarity"] = "0"
            rows.append(vr)
            by_code[vt2] = vr

    # 6. Clear hardcoded StaffMods in itemtypes.txt so our automagic.txt 'skill-rand' groups (303, 305, 310..315)
    # control 100% of class skill rolls across all 6 progression tiers (reqlevel 1/8/16/24/32/40)!
    for row in rows:
        if row.get("StaffMods"):
            row["StaffMods"] = ""

    return write_excel_tsv("itemtypes.txt", headers, rows)


# Exact Skill IDs per class and tier (Tiers 1..6 corresponding to reqlevel 1 / 8 / 16 / 24 / 32 / 40 in skills.txt).
# Vanilla classes are tier-ordered by id. The reworked Sorceress, Barbarian and Assassin moved skills between tiers,
# so mod_builder/skill_order.py permutes their skills.txt rows at write time to make every tier a contiguous id
# block again; automagic 'skill-rand' ranges are emitted directly in that FINAL id space (one interval per pool).
from mod_builder import skill_order as _skill_order  # noqa: E402

CLASS_SKILL_TIERS: Dict[str, List[tuple]] = {
    "nec": [(66, 70), (71, 75), (76, 80), (81, 85), (86, 90), (91, 95)],
    "pal": [(96, 100), (101, 105), (106, 110), (111, 115), (116, 120), (121, 125)],
    "dru": [(221, 225), (226, 230), (231, 235), (236, 240), (241, 245), (246, 250)],
}
for _cls in _skill_order.PERMUTED_CLASSES:
    CLASS_SKILL_TIERS[_cls] = _skill_order.final_tier_ranges(_cls)

CLASS_SKILL_ID_SETS: Dict[str, List[List[int]]] = {
    cls: [list(range(a, b + 1)) for a, b in tiers] for cls, tiers in CLASS_SKILL_TIERS.items()
}

# .d2s saves store an item's automagic (auto prefix) row index in 11 bits: rows >= 2048 cannot be saved and the
# item is DELETED on Save & Exit. Keep a safety margin below the hard limit.
AUTOMAGIC_SAVE_LIMIT = 2048
AUTOMAGIC_MAX_ROWS = 2000


def _to_intervals(skill_ids: List[int]) -> List[tuple]:
    s = sorted(set(skill_ids))
    if not s:
        return []
    out: List[tuple] = []
    lo = hi = s[0]
    for x in s[1:]:
        if x == hi + 1:
            hi = x
        else:
            out.append((lo, hi))
            lo = hi = x
    out.append((lo, hi))
    return out

# Progression brackets (K = 1..6): (bracket_idx_1based, min_alvl, max_alvl, levelreq)
# Aligned with Castalia's 6 reworked skill reqlevel tiers: [1, 8, 16, 24, 32, 40].
STAFFMOD_BRACKETS = [
    (1, "1", "7", "1"),     # Act 1 Early Normal -> Tier 1 (req 1)
    (2, "8", "15", "8"),    # Act 1 Late / Act 2 -> Tiers 1..2 (req 8)
    (3, "16", "23", "16"),  # Act 2 / Act 3 Normal -> Tiers 1..3 (req 16)
    (4, "24", "31", "24"),  # Act 3 / Act 4 Normal -> Tiers 1..4 (req 24)
    (5, "32", "39", "32"),  # Act 5 Normal -> Tiers 1..5 (req 32)
    (6, "40", "", "40"),    # Nightmare Act 1 -> Hell Act 5 -> Tiers 1..6 (all 30 class skills, req 40!)
]


def _make_auto_row(
    headers: List[str],
    group: str,
    lvl: str,
    maxlvl: str,
    lvlreq: str,
    freq: str,
    mods: List[tuple],
    itype1: str = "weap",
    itype2: str = "armo",
) -> Dict[str, str]:
    r = {k: "" for k in headers}
    r["Name"] = "Fletcher's"
    r["version"] = "100"
    r["spawnable"] = "1"
    r["rare"] = "1"
    r["level"] = lvl
    r["maxlevel"] = maxlvl
    r["levelreq"] = lvlreq
    r["frequency"] = freq
    r["group"] = group
    for idx, (mcode, mparam, mmin, mmax) in enumerate(mods[:3], start=1):
        r[f"mod{idx}code"] = mcode
        r[f"mod{idx}param"] = str(mparam) if mparam != "" else ""
        r[f"mod{idx}min"] = str(mmin) if mmin != "" else ""
        r[f"mod{idx}max"] = str(mmax) if mmax != "" else ""
    r["itype1"] = itype1
    r["itype2"] = itype2
    r["multiply"] = "0"
    r["add"] = "0"
    return r


def _build_class_staffmod_rows(
    headers: List[str],
    group: str,
    cls: str,
    extra_mod: tuple = None,
) -> List[Dict[str, str]]:
    """
    Build progressive 1-skill, 2-skill, and 3-skill 'skill-rand' rows for a class across the 6 brackets.
    When extra_mod is provided (e.g. block2 +15/-15 or light -2), emits 1-skill and 2-skill rows with
    extra_mod in the trailing mod slot so all 3 slots stay cleanly populated.
    """
    tier_sets = CLASS_SKILL_ID_SETS[cls]
    out: List[Dict[str, str]] = []

    def union_ids(t_lo: int, t_hi: int) -> List[int]:
        res: List[int] = []
        for t_idx in range(t_lo - 1, t_hi):
            res.extend(tier_sets[t_idx])
        return sorted(set(res))

    def emit_1skill(min_lvl: str, max_lvl: str, lreq: str, base_freq: int, id_list: List[int]) -> None:
        ivs = _to_intervals(id_list)
        for lo, hi in ivs:
            f = str(max(1, (base_freq * (hi - lo + 1) + 2) // 5)) if len(ivs) > 1 else str(base_freq)
            mods = [("skill-rand", slvl, lo, hi)]
            if extra_mod is not None:
                mods.append(extra_mod)
            out.append(_make_auto_row(headers, group, min_lvl, max_lvl, lreq, f, mods))

    def emit_2skill(min_lvl: str, max_lvl: str, lreq: str, freq: str, s1: str, s2: str, ids1: List[int], ids2: List[int]) -> None:
        ivs1 = _to_intervals(ids1)
        ivs2 = _to_intervals(ids2)
        n = max(len(ivs1), len(ivs2))
        for i in range(n):
            a_lo, a_hi = ivs1[i % len(ivs1)]
            b_lo, b_hi = ivs2[i % len(ivs2)]
            mods = [("skill-rand", s1, a_lo, a_hi), ("skill-rand", s2, b_lo, b_hi)]
            if extra_mod is not None:
                mods.append(extra_mod)
            out.append(_make_auto_row(headers, group, min_lvl, max_lvl, lreq, freq, mods))

    def emit_3skill(min_lvl: str, max_lvl: str, lreq: str, freq: str, s1: str, s2: str, s3: str, ids1: List[int], ids2: List[int], ids3: List[int]) -> None:
        if extra_mod is not None:
            return
        ivs1 = _to_intervals(ids1)
        ivs2 = _to_intervals(ids2)
        ivs3 = _to_intervals(ids3)
        n = max(len(ivs1), len(ivs2), len(ivs3))
        for i in range(n):
            a_lo, a_hi = ivs1[i % len(ivs1)]
            b_lo, b_hi = ivs2[i % len(ivs2)]
            c_lo, c_hi = ivs3[i % len(ivs3)]
            out.append(
                _make_auto_row(
                    headers, group, min_lvl, max_lvl, lreq, freq,
                    [
                        ("skill-rand", s1, a_lo, a_hi),
                        ("skill-rand", s2, b_lo, b_hi),
                        ("skill-rand", s3, c_lo, c_hi),
                    ],
                )
            )

    for k, min_lvl, max_lvl, lreq in STAFFMOD_BRACKETS:
        full_ids = union_ids(1, k)
        top_ids = union_ids(max(1, k - 1), k)

        # 1. Single-skill rolls: half from full Tiers 1..k pool, half weighted to top Tiers (k-1..k)
        for slvl, freq in (("1", 4), ("2", 3), ("3", 1)):
            emit_1skill(min_lvl, max_lvl, lreq, freq, full_ids)
            if k >= 2:
                emit_1skill(min_lvl, max_lvl, lreq, freq, top_ids)

        # 2. Two-skill & Three-skill rolls (strictly disjoint skill ID sets!)
        if k == 1:
            t1_ids = union_ids(1, 1)
            mid_idx = max(1, len(t1_ids) // 2)
            t1a, t1b = t1_ids[:mid_idx], t1_ids[mid_idx:]
            for s1, s2, freq in (("1", "1", "4"), ("2", "1", "2"), ("2", "2", "1"), ("3", "2", "1")):
                emit_2skill(min_lvl, max_lvl, lreq, freq, s1, s2, t1a, t1b)
        elif k == 2:
            t2_ids = union_ids(2, 2)
            t1_ids = union_ids(1, 1)
            for s1, s2, freq in (("1", "1", "3"), ("2", "1", "2"), ("2", "2", "2"), ("3", "2", "1"), ("3", "3", "1")):
                emit_2skill(min_lvl, max_lvl, lreq, freq, s1, s2, t2_ids, t1_ids)
        else:
            tk_ids = union_ids(k, k)
            low_a_ids = union_ids(1, k - 1)
            hi_b_ids = union_ids(k - 1, k)
            low_b_ids = union_ids(1, k - 2)
            for s1, s2, freq in (("1", "1", "2"), ("2", "1", "2"), ("2", "2", "2"), ("3", "2", "1"), ("3", "3", "1")):
                emit_2skill(min_lvl, max_lvl, lreq, freq, s1, s2, tk_ids, low_a_ids)
                emit_2skill(min_lvl, max_lvl, lreq, freq, s1, s2, hi_b_ids, low_b_ids)
    return out



def _merge_duplicate_rows(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Collapse rows identical in every column except `frequency` into one row with the summed frequency.
    Lossless: the engine picks a row within a group with probability frequency / sum(frequency)."""
    out: List[Dict[str, str]] = []
    seen: Dict[tuple, Dict[str, str]] = {}
    for r in rows:
        key = tuple(sorted((k, v) for k, v in r.items() if k != "frequency"))
        if key in seen and r.get("frequency", "").isdigit() and seen[key].get("frequency", "").isdigit():
            seen[key]["frequency"] = str(int(seen[key]["frequency"]) + int(r["frequency"]))
            continue
        r = dict(r)
        seen[key] = r
        out.append(r)
    return out


def _check_automagic_save_limit(rows: List[Dict[str, str]]) -> None:
    if len(rows) > AUTOMAGIC_MAX_ROWS:
        groups: Dict[str, int] = {}
        for r in rows:
            groups[r.get("group", "")] = groups.get(r.get("group", ""), 0) + 1
        raise RuntimeError(
            f"automagic.txt has {len(rows)} rows (budget {AUTOMAGIC_MAX_ROWS}, hard save limit "
            f"{AUTOMAGIC_SAVE_LIMIT}). Items whose auto-affix row index is >= {AUTOMAGIC_SAVE_LIMIT} are DELETED "
            f"on Save & Exit. Rows per group: {groups}")


def build_automagic(cfg: dict) -> str:
    headers, rows = read_excel_tsv("automagic.txt")

    # Filter out vanilla groups 303 (Orb hp/mana) and 305 (Head poison) so we can rebuild them
    # with both their innate mod1 stat AND 1-2 'skill-rand' staffmods in mod2/mod3!
    # Also clone group 302 into group 308 (with mod2code = rep-quant) exclusivamente for Amazon Javelins (ajav),
    # while leaving group 302 untouched for Amazon Spears (aspe) so Maiden/Ceremonial/Matriarchal Spears
    # NEVER roll 'Replenishes Quantity'!
    kept_rows: List[Dict[str, str]] = []
    ajav_rows: List[Dict[str, str]] = []
    for r in rows:
        grp = r.get("group", "")
        if grp in ("303", "304", "305"):
            continue
        kept_rows.append(r)
        if grp == "302":
            ajav_r = dict(r)
            ajav_r["group"] = "308"
            ajav_r["mod2code"] = "rep-quant"
            ajav_r["mod2param"] = "10"
            ajav_r["mod2min"] = ""
            ajav_r["mod2max"] = ""
            ajav_rows.append(ajav_r)

    rows = kept_rows + ajav_rows

    # 2. Add group 307 row for generic Throwing Weapons (jave, tkni, taxe)
    rows.append(
        _make_auto_row(
            headers, "307", "1", "", "1", "1",
            [("rep-quant", "10", "", "")],
            itype1="thro", itype2="misl",
        )
    )
    # Everything appended so far is a small fixed group; the class staffmod groups below are large.
    head_count = len(rows)

    # 3. Rebuild group 303 (Sorceress Orbs) and group 310 (2H Staves):
    #    Pure same-tree 'skill-rand' staffmods ONLY (no innate hp/mana/fcr/elem clutter so blue items stay crisp).
    #    Sorceress final IDs are ordered by (Tree, Tier): Fire 36..45, Lightning 46..55, Cold 56..65.
    sor_tree_tiers = _skill_order.final_sorc_tree_tier_ranges()

    def _emit_sorc_tree_bundle(
        grp: str,
        k: int,
        min_lvl: str,
        max_lvl: str,
        lreq: str,
        tree: str,
        itype1: str,
        itype2: str,
        badge_mod: tuple = None,
    ) -> None:
        trs = sor_tree_tiers[tree]
        tree_lo = trs[0][0]
        tk_lo, tk_hi = trs[k - 1]
        for slvl, freq in (("1", "3"), ("2", "2"), ("3", "1")):
            mods = [("skill-rand", slvl, tree_lo, tk_hi)]
            if badge_mod is not None:
                mods.append(badge_mod)
            rows.append(
                _make_auto_row(
                    headers, grp, min_lvl, max_lvl, lreq, freq, mods,
                    itype1=itype1, itype2=itype2,
                )
            )
        if k >= 2:
            prev_hi = trs[k - 2][1]
            for s1, s2, freq in (("2", "1", "2"), ("2", "2", "1"), ("3", "2", "1"), ("3", "3", "1")):
                mods = [("skill-rand", s1, tk_lo, tk_hi), ("skill-rand", s2, tree_lo, prev_hi)]
                if badge_mod is not None:
                    mods.append(badge_mod)
                rows.append(
                    _make_auto_row(
                        headers, grp, min_lvl, max_lvl, lreq, freq, mods,
                        itype1=itype1, itype2=itype2,
                    )
                )
        elif tk_hi > tk_lo:
            mods = [("skill-rand", "2", tk_lo, tk_lo), ("skill-rand", "1", tk_hi, tk_hi)]
            if badge_mod is not None:
                mods.append(badge_mod)
            rows.append(
                _make_auto_row(
                    headers, grp, min_lvl, max_lvl, lreq, "2", mods,
                    itype1=itype1, itype2=itype2,
                )
            )

    sorc_auto_tiers = [
        # (k, min_lvl, max_lvl, lreq) — aligned with Castalia skill tiers [1, 8, 16, 24, 32, 40]
        (1, "1", "7", "1"),
        (2, "8", "15", "8"),
        (3, "16", "23", "16"),
        (4, "24", "31", "24"),
        (5, "32", "39", "32"),
        (6, "40", "", "40"),
    ]
    for k, min_lvl, max_lvl, lreq in sorc_auto_tiers:
        for tree in _skill_order.SORC_TREE_ORDER:
            _emit_sorc_tree_bundle("303", k, min_lvl, max_lvl, lreq, tree, itype1="orb", itype2="")
            _emit_sorc_tree_bundle("310", k, min_lvl, max_lvl, lreq, tree, itype1="staf", itype2="")
        # Dedicated Elemental Conduit Staff groups (Fire -> Cold -> Lightning), each carrying its colored tooltip badge:
        # 324 = Fire (Long/Quarterstaff/Stalagmite), 325 = Cold (Gnarled/Cedar/Elder), 326 = Lightning (Battle/Gothic/Shillelagh)
        _emit_sorc_tree_bundle("324", k, min_lvl, max_lvl, lreq, "fire", itype1="sfir", itype2="", badge_mod=("conduit-fire", "", "1", "1"))
        _emit_sorc_tree_bundle("325", k, min_lvl, max_lvl, lreq, "cold", itype1="scld", itype2="", badge_mod=("conduit-cold", "", "1", "1"))
        _emit_sorc_tree_bundle("326", k, min_lvl, max_lvl, lreq, "lightning", itype1="sltn", itype2="", badge_mod=("conduit-ltng", "", "1", "1"))

    # 4. Rebuild group 305 (Necromancer Shrunken Heads: innate dmg-pois in mod1 + 1-2 Necromancer skill-rand in mod2/mod3)
    nec_tiers = CLASS_SKILL_TIERS["nec"]
    head_stat_tiers = [
        (1, "1", "7", "1", "75", "8", "24"),
        (2, "8", "15", "8", "75", "16", "48"),
        (3, "16", "23", "16", "100", "24", "60"),
        (4, "24", "31", "24", "100", "32", "72"),
        (5, "32", "39", "32", "100", "48", "96"),
        (6, "40", "", "40", "100", "64", "128"),
    ]
    for k, min_lvl, max_lvl, lreq, plen, p_lo, p_hi in head_stat_tiers:
        full_lo, full_hi = nec_tiers[0][0], nec_tiers[k - 1][1]
        for slvl, freq in (("1", "3"), ("2", "2"), ("3", "1")):
            rows.append(
                _make_auto_row(
                    headers, "305", min_lvl, max_lvl, lreq, freq,
                    [("dmg-pois", plen, p_lo, p_hi), ("skill-rand", slvl, full_lo, full_hi)],
                )
            )
        if k >= 2:
            tk_lo, tk_hi = nec_tiers[k - 1][0], nec_tiers[k - 1][1]
            low_lo, low_hi = nec_tiers[0][0], nec_tiers[k - 2][1]
            for s1, s2, freq in (("2", "1", "2"), ("2", "2", "1"), ("3", "2", "1"), ("3", "3", "1")):
                rows.append(
                    _make_auto_row(
                        headers, "305", min_lvl, max_lvl, lreq, freq,
                        [
                            ("dmg-pois", plen, p_lo, p_hi),
                            ("skill-rand", s1, tk_lo, tk_hi),
                            ("skill-rand", s2, low_lo, low_hi),
                        ],
                    )
                )
        else:
            mid = full_lo + 2
            rows.append(
                _make_auto_row(
                    headers, "305", min_lvl, max_lvl, lreq, "2",
                    [
                        ("dmg-pois", plen, p_lo, p_hi),
                        ("skill-rand", "2", full_lo, mid),
                        ("skill-rand", "1", mid + 1, full_hi),
                    ],
                )
            )

    # 5. Build dedicated skill-rand groups:
    # - 304 (Medium Paladin Shields), 318 (Light Paladin Shields +15% FBR), 319 (Heavy Paladin Shields -15% FBR)
    # - 311 (Wands), 312 (Scepters), 313 (Open Barb Helms), 314 (Open Druid Pelts), 315 (Assassin Claws)
    # - 322 (Enclosed Barb Helms -2 Light Radius), 323 (Enclosed Druid Pelts -2 Light Radius)
    staffmod_groups = [
        ("304", "pal", None),
        ("318", "pal", ("block2", "", "15", "15")),
        ("319", "pal", ("block2", "", "-15", "-15")),
        ("311", "nec", None),
        ("312", "pal", None),
        ("313", "bar", None),
        ("314", "dru", None),
        ("315", "ass", None),
        ("322", "bar", ("light", "", "-4", "-4")),
        ("323", "dru", ("light", "", "-4", "-4")),
    ]
    for grp_id, cls_code, extra_mod in staffmod_groups:
        rows.extend(_build_class_staffmod_rows(headers, grp_id, cls_code, extra_mod=extra_mod))

    # 5b. Curated 2-Skill Synergy Pairs across the Full Campaign (Early ilvl 8-23, Mid ilvl 24-39, Endgame ilvl 40+):
    #     Universal 2-skill cap keeps tooltips crisp & leaves mod3 free for Conduit badges / FBR / Light Radius.
    #     Pal/Bar/Ass endgame pairs use freq=3 (~50% curated / ~4.2-4.6% per exact pair);
    #     Sorc Orbs/Omni Staves use freq=2 (~46% curated / ~3.3% per exact pair);
    #     Conduit Staves use freq=2 (~27% curated / ~13.3% per pure pair) + colored Conduit badge in mod3.
    early_pairs: Dict[str, List[Tuple[str, str]]] = {
        # ilvl 8-23, lvlreq 8 (Tier 1-2 skills: Act 1 Late -> Act 3 Normal)
        "sor": [
            ("Fire Ball", "Fire Bolt"),
            ("Fire Wall", "Fire Ball"),
            ("Frost Nova", "Ice Bolt"),
            ("Nova", "Lightning"),
            ("Telekinesis", "Lightning"),
        ],
        "pal": [
            ("Sacrifice", "Might"),
            ("Smite", "Defiance"),
            ("Holy Bolt", "Prayer"),
            ("Holy Fire", "Might"),
            ("Thorns", "Defiance"),
        ],
        "bar": [
            ("Double Swing", "Taunt"),
            ("Bash", "Shout"),
            ("Leap", "Shout"),
            ("Double Swing", "Throwing Mastery"),
            ("Taunt", "Find Item"),
        ],
        "ass": [
            ("Tiger Strike", "Dragon Talon"),
            ("Fists of Fire", "Dragon Talon"),
            ("Fire Trauma", "Shock Field"),
            ("Blade Sentinel", "Claw Mastery"),
            ("Cloak of Shadows", "Weapon Block"),
        ],
    }
    mid_pairs: Dict[str, List[Tuple[str, str]]] = {
        # ilvl 24-39, lvlreq 24 (Tier 1-4 skills: Act 3 Late -> Act 5 Normal)
        "sor": [
            ("Meteor", "Fire Ball"),
            ("Enchant", "Fire Wall"),
            ("Frozen Armor", "Ice Blast"),
            ("Chilling Armor", "Ice Blast"),
            ("Chain Lightning", "Static Field"),
            ("Thunder Storm", "Nova"),
            ("Enchant", "Frozen Armor"),
            ("Meteor", "Ice Blast"),
        ],
        "pal": [
            ("Blessed Hammer", "Concentration"),
            ("Zeal", "Holy Fire"),
            ("Zeal", "Holy Freeze"),
            ("Charge", "Vigor"),
            ("Vengeance", "Holy Freeze"),
            ("Holy Bolt", "Cleansing"),
            ("Smite", "Vigor"),
        ],
        "bar": [
            ("Leap Attack", "Battle Cry"),
            ("Concentrate", "Iron Skin"),
            ("Double Throw", "Double Swing"),
            ("Double Throw", "Increased Speed"),
            ("Bash", "Battle Cry"),
            ("Taunt", "Find Potion"),
        ],
        "ass": [
            ("Wake of Fire Sentry", "Death Sentry"),
            ("Fists of Fire", "Dragon Claw"),
            ("Blades of Ice", "Dragon Claw"),
            ("Claws of Thunder", "Dragon Talon"),
            ("Blade Fury", "Claw Mastery"),
            ("Shadow Warrior", "Mind Blast"),
        ],
    }
    endgame_pairs: Dict[str, List[Tuple[str, str]]] = {
        # ilvl 40+, lvlreq 40 (All Tiers 1-6 incl. lvl-40 capstones: Nightmare Act 1 -> Hell Baal)
        "sor": [
            # Pure-Tree Focus (6)
            ("Hydra", "Inferno"),               # Pyre Summoner (Hydra + Brimstone Lance)
            ("Meteor", "Fire Ball"),            # Cataclysm Fire (Meteor + Pyroclasm)
            ("Frozen Orb", "Glacial Spike"),    # Singularity Cold (Frozen Orb + Icicle Spear)
            ("Blizzard", "Ice Blast"),          # Whiteout Cold (Blizzard + Permafrost)
            ("Charged Bolt", "Chain Lightning"),# Tempest Ltng (Thunder Storm + Spearbolt)
            ("Thunder Storm", "Nova"),          # Stormcall Nova (Stormcall + Nova)
            # Cross-Tree Dual-Stance & Conduction (8)
            ("Enchant", "Frozen Armor"),        # Universal Fire/Cold Dual-Stance
            ("Frozen Armor", "Energy Shield"),  # Universal Cold/Ltng Dual-Stance
            ("Enchant", "Energy Shield"),       # Universal Fire/Ltng Dual-Stance
            ("Enchant", "Blizzard"),            # Fire/Cold Stance + Capstone
            ("Frozen Armor", "Meteor"),         # Cold/Fire Stance + Capstone
            ("Hydra", "Frozen Orb"),            # Dual-Capstone Fire/Cold
            ("Blizzard", "Thunder Storm"),      # Dual-Capstone Cold/Ltng
            ("Lightning Mastery", "Energy Shield"), # Conduction + Overcharge Anchor
        ],
        "pal": [
            # Offensive & Hybrids (9)
            ("Blessed Hammer", "Sanctuary"),
            ("Fist of the Heavens", "Holy Bolt"),
            ("Blessed Hammer", "Fist of the Heavens"),
            ("Vengeance", "Conviction"),
            ("Zeal", "Fanaticism"),
            ("Zeal", "Vengeance"),
            ("Charge", "Vigor"),
            ("Holy Fire", "Holy Shock"),
            ("Holy Freeze", "Charge"),
            # Defensive & Party Support (4)
            ("Holy Shield", "Defiance"),
            ("Holy Shield", "Salvation"),
            ("Prayer", "Meditation"),
            ("Redemption", "Thorns"),
        ],
        "bar": [
            ("Whirlwind", "Battle Orders"),
            ("Whirlwind", "Berserk"),
            ("Frenzy", "Grim Ward"),            # Frenzy + Bloodlust
            ("Frenzy", "Berserk"),
            ("Berserk", "War Cry"),
            ("Stun", "Iron Skin"),              # Shield Slam + Iron Skin
            ("Double Throw", "Double Swing"),   # Barrage + Flurry
            ("Double Throw", "Throwing Mastery"),
            ("Leap Attack", "War Cry"),
            ("War Cry", "Battle Orders"),
            ("Taunt", "Find Item"),             # Taunt + Enduring Cry
        ],
        "ass": [
            ("Lightning Sentry", "Death Sentry"),
            ("Lightning Sentry", "Wake of Fire Sentry"),
            ("Fists of Fire", "Dragon Claw"),
            ("Blades of Ice", "Dragon Claw"),
            ("Claws of Thunder", "Dragon Talon"),
            ("Fists of Fire", "Blades of Ice"),
            ("Inferno Sentry", "Blade Fury"),   # Blade Sentinel + Blade Fury
            ("Venom", "Shadow Master"),
            ("Royal Strike", "Dragon Claw"),    # Omnislash + Dragon Claw
            ("Royal Strike", "Fade"),           # Omnislash + Fade
            ("Charged Bolt Sentry", "Cobra Strike"), # Soul Siphon + Cobra Strike
        ],
    }
    ensemble_group_specs = [
        ("303", "sor", None, "orb", "", "2"),
        ("310", "sor", None, "staf", "", "2"),
        ("304", "pal", None, "weap", "armo", "3"),
        ("312", "pal", None, "weap", "armo", "3"),
        ("318", "pal", ("block2", "", "15", "15"), "weap", "armo", "3"),
        ("319", "pal", ("block2", "", "-15", "-15"), "weap", "armo", "3"),
        ("313", "bar", None, "weap", "armo", "3"),
        ("322", "bar", ("light", "", "-4", "-4"), "weap", "armo", "3"),
        ("315", "ass", None, "weap", "armo", "3"),
    ]
    for grp_id, cls_code, extra_mod, it1, it2, end_freq in ensemble_group_specs:
        for min_l, max_l, lreq, pair_dict, freq_str in (
            ("8", "23", "8", early_pairs, "3" if cls_code != "sor" else "2"),
            ("24", "39", "24", mid_pairs, "3" if cls_code != "sor" else "2"),
            ("40", "", "40", endgame_pairs, end_freq),
        ):
            for s1, s2 in pair_dict[cls_code]:
                mods = [("skill", s1, "1", "3"), ("skill", s2, "1", "3")]
                if extra_mod is not None:
                    mods.insert(0, extra_mod)
                rows.append(_make_auto_row(headers, grp_id, min_l, max_l, lreq, freq_str, mods, itype1=it1, itype2=it2))

    # Pure-tree curated 2-skill pairs for Elemental Conduit Staves (Early, Mid, Endgame) + colored Conduit badge in mod3
    conduit_specs = [
        ("324", "sfir", ("conduit-fire", "", "1", "1"), early_pairs["sor"][0:2], mid_pairs["sor"][0:2], endgame_pairs["sor"][0:2]),
        ("325", "scld", ("conduit-cold", "", "1", "1"), early_pairs["sor"][2:3], mid_pairs["sor"][2:4], endgame_pairs["sor"][2:4]),
        ("326", "sltn", ("conduit-ltng", "", "1", "1"), early_pairs["sor"][3:5], mid_pairs["sor"][4:6], endgame_pairs["sor"][4:6]),
    ]
    for grp_id, it1, badge_mod, e_list, m_list, g_list in conduit_specs:
        for min_l, max_l, lreq, p_list in (("8", "23", "8", e_list), ("24", "39", "24", m_list), ("40", "", "40", g_list)):
            for s1, s2 in p_list:
                mods = [("skill", s1, "1", "3"), ("skill", s2, "1", "3"), badge_mod]
                rows.append(_make_auto_row(headers, grp_id, min_l, max_l, lreq, "2", mods, itype1=it1, itype2=""))

    # 6. Add Shield Block Rate & Helm Light Radius implicit automagic groups (316, 317, 320, 321):
    # - 316: Light Standard Shields (+15% Faster Block Rate)
    # - 317: Heavy Standard Shields (-15% Faster Block Rate)
    # - 320: Enclosed Visor Helms (Mask & Full Helm lines: -2 Light Radius)
    # - 321: Fully Enclosed Greathelms (Great/Winged/Spired Helm line: -3 Light Radius)
    # These are inserted BEFORE the large class staffmod groups so common shields/helms always get low row ids.
    fixed_rows: List[Dict[str, str]] = []
    fixed_rows.append(
        _make_auto_row(
            headers, "316", "1", "", "1", "1",
            [("block2", "", "15", "15")],
            itype1="shie", itype2="",
        )
    )
    fixed_rows.append(
        _make_auto_row(
            headers, "317", "1", "", "1", "1",
            [("block2", "", "-15", "-15")],
            itype1="shie", itype2="",
        )
    )
    fixed_rows.append(
        _make_auto_row(
            headers, "320", "1", "", "1", "1",
            [("light", "", "-4", "-4")],
            itype1="helm", itype2="",
        )
    )
    fixed_rows.append(
        _make_auto_row(
            headers, "321", "1", "", "1", "1",
            [("light", "", "-6", "-6")],
            itype1="helm", itype2="",
        )
    )

    rows = rows[:head_count] + fixed_rows + rows[head_count:]
    rows = _merge_duplicate_rows(rows)
    _check_automagic_save_limit(rows)

    return write_excel_tsv("automagic.txt", headers, rows)


def build_inventory(cfg: dict) -> str:
    """
    1. Populate neck, rHand, lHand, belt, feet, and gloves slot coordinates on Hireling & Hireling2
       (neck/rHand/lHand are co-opted as hidden Merc Core slots; belt/feet/gloves stay player-usable).
    2. Expand all player inventories from gridX=10 -> gridX=11 so hidden column 10 holds Castalia Core I-IV.
    """
    headers, rows = read_excel_tsv("inventory.txt")
    by_cls = {r.get("class", ""): r for r in rows}
    slot_prefixes = ("neck", "rHand", "lHand", "belt", "feet", "gloves")
    for src_cls, dst_cls in (("Amazon", "Hireling"), ("Amazon2", "Hireling2")):
        if src_cls in by_cls and dst_cls in by_cls:
            src = by_cls[src_cls]
            dst = by_cls[dst_cls]
            for pfx in slot_prefixes:
                dst[f"{pfx}Left"] = str(int(src[f"{pfx}Left"]) - 320)
                dst[f"{pfx}Right"] = str(int(src[f"{pfx}Right"]) - 320)
                dst[f"{pfx}Top"] = src[f"{pfx}Top"]
                dst[f"{pfx}Bottom"] = src[f"{pfx}Bottom"]
                dst[f"{pfx}Width"] = src[f"{pfx}Width"]
                dst[f"{pfx}Height"] = src[f"{pfx}Height"]

    player_classes = {
        "Amazon", "Sorceress", "Necromancer", "Paladin", "Barbarian", "Druid", "Assassin", "Warlock",
        "Amazon2", "Sorceress2", "Necromancer2", "Paladin2", "Barbarian2", "Druid2", "Assassin2", "Warlock2",
    }
    for row in rows:
        if row.get("class", "") in player_classes and row.get("gridX", "") == "10":
            row["gridX"] = "11"
    return write_excel_tsv("inventory.txt", headers, rows)


def _patch_hireling_sprite(hp_src: str, cb_src: str, dst_path: str, scale: int) -> None:
    """
    Composite all 10 equipment slot frames from classic_background.sprite onto hirelingpanel.sprite
    (scale=1 for full 1162x1507 HD, scale=2 for 581x753 lowend).
    """
    with open(hp_src, "rb") as f:
        hp_bytes = bytearray(f.read())
    with open(cb_src, "rb") as f:
        cb_bytes = bytearray(f.read())

    W = 1162 // scale
    H = 1507 // scale
    hp_px = hp_bytes[40:]
    cb_px = cb_bytes[40:]
    out_px = bytearray(hp_px)

    # Erase the entire interior paperdoll stone region (x=86..1076, y=148..758) using mirror-tiled
    # unmarked stone from x=326..458 so 100% of the old 4 slot frames are removed with zero seams!
    strip_x0 = 326 // scale
    strip_w = 132 // scale
    y_start = 148 // scale
    y_end = 758 // scale
    x_start = 86 // scale
    x_end = 1076 // scale
    for y in range(y_start, min(H, y_end)):
        sy = min((745 // scale), max((150 // scale), y))
        for x in range(x_start, min(W, x_end)):
            if y < (195 // scale) and (x < (120 // scale) or x > (1042 // scale)):
                continue
            rel = x - x_start
            cycle = rel // strip_w
            offset = rel % strip_w
            if cycle % 2 == 1:
                offset = strip_w - 1 - offset
            sx = strip_x0 + offset
            sidx = (sy * W + sx) * 4
            didx = (y * W + x) * 4
            out_px[didx:didx + 4] = hp_px[sidx:sidx + 4]

    # Composite the 7 player-equippable Mercenary slots (head, torso, belt, rarm, larm, gloves, boots);
    # neck/rrin/lrin are intentionally omitted because they are co-opted as hidden Merc Core slots.
    slots = (
        (482 // scale, 185 // scale, 196 // scale, 196 // scale, 481 // scale, 148 // scale),
        (482 // scale, 428 // scale, 196 // scale, 294 // scale, 481 // scale, 355 // scale),
        (483 // scale, 769 // scale, 196 // scale,  98 // scale, 481 // scale, 660 // scale),
        (108 // scale, 232 // scale, 196 // scale, 392 // scale, 108 // scale, 150 // scale),
        (860 // scale, 232 // scale, 196 // scale, 392 // scale, 861 // scale, 150 // scale),
        (107 // scale, 672 // scale, 196 // scale, 196 // scale, 108 // scale, 562 // scale),
        (859 // scale, 672 // scale, 196 // scale, 196 // scale, 861 // scale, 562 // scale),
    )
    pad = max(6, 12 // scale)
    for sx, sy, w, h, dx, dy in slots:
        for ry in range(-pad, h + pad):
            for rx in range(-pad, w + pad):
                sidx = ((sy + ry) * W + (sx + rx)) * 4
                didx = ((dy + ry) * W + (dx + rx)) * 4
                out_px[didx:didx + 4] = cb_px[sidx:sidx + 4]

    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    with open(dst_path, "wb") as f:
        f.write(hp_bytes[:40] + out_px)


def build_hireling_ui(cfg: dict) -> str:
    """
    Build expanded 10-slot HirelingInventoryPanel HD layout JSON and HD/lowend background sprites
    so mercenaries can equip Helm, Amulet, Torso, Right Arm, Left Arm (including Arrows on Act 1 Rogue),
    Gloves, Boots, Belt, and 2 Rings!
    """
    src_json = os.path.join(VANILLA_ROOT, "data/global/ui/layouts/hirelinginventorypanelhd.json")
    with open(src_json, "r", encoding="utf-8") as f:
        content = f.read()

    old_slots_block = """        {
            "type": "InventorySlotWidget", "name": "slot_head",
            "fields": {
                "rect": { "x": 481, "y": 193, "width": 196, "height": 196 },
                "cellSize": "$ItemCellSize",
                "location": "head",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_HeadArmor",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_torso",
            "fields": {
                "rect": { "x": 481, "y": 433, "width": 196, "height": 294 },
                "cellSize": "$ItemCellSize",
                "location": "torso",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_ChestArmor",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_right_arm",
            "fields": {
                "rect": { "x": 108, "y": 336, "width": 196, "height": 392 },
                "cellSize": "$ItemCellSize",
                "location": "right_arm",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Weapon",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_left_arm",
            "fields": {
                "rect": { "x": 861, "y": 336, "width": 196, "height": 392 },
                "cellSize": "$ItemCellSize",
                "location": "left_arm",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Weapon",
                "isHireable": true,
            }
        },"""

    new_slots_block = """        {
            "type": "InventorySlotWidget", "name": "slot_head",
            "fields": {
                "rect": { "x": 481, "y": 148, "width": 196, "height": 196 },
                "cellSize": "$ItemCellSize",
                "location": "head",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_HeadArmor",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_torso",
            "fields": {
                "rect": { "x": 481, "y": 355, "width": 196, "height": 294 },
                "cellSize": "$ItemCellSize",
                "location": "torso",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_ChestArmor",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_right_arm",
            "fields": {
                "rect": { "x": 108, "y": 150, "width": 196, "height": 392 },
                "cellSize": "$ItemCellSize",
                "location": "right_arm",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Weapon",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_left_arm",
            "fields": {
                "rect": { "x": 861, "y": 150, "width": 196, "height": 392 },
                "cellSize": "$ItemCellSize",
                "location": "left_arm",
                "gemSocketFilename": "PANEL\\\\gemsocket",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Weapon",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_belt",
            "fields": {
                "rect": { "x": 481, "y": 660, "width": 196, "height": 98 },
                "cellSize": "$ItemCellSize",
                "location": "belt",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Belt",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_feet",
            "fields": {
                "rect": { "x": 861, "y": 562, "width": 196, "height": 196 },
                "cellSize": "$ItemCellSize",
                "location": "feet",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Boots",
                "isHireable": true,
            }
        },
        {
            "type": "InventorySlotWidget", "name": "slot_gloves",
            "fields": {
                "rect": { "x": 108, "y": 562, "width": 196, "height": 196 },
                "cellSize": "$ItemCellSize",
                "location": "gloves",
                "backgroundFilename": "PANEL\\\\Inventory\\\\Inventory_Paperdoll_Glove",
                "isHireable": true,
            }
        },"""

    norm_content = content.replace("\r\n", "\n")
    norm_content = norm_content.replace('"\\\\PANEL\\\\Hireling\\\\HirelingPanel"', '"panel\\\\hireling\\\\hirelingpanel"')
    norm_content = norm_content.replace('"Spells/Hireables/HrSkillIcon"', '"spells/hireables/hrskillicon"')
    assert old_slots_block in norm_content, "Failed to locate slot block in hirelinginventorypanelhd.json"
    norm_content = norm_content.replace(old_slots_block, new_slots_block, 1)

    dst_json = os.path.join(MOD_ROOT, "data/global/ui/layouts/hirelinginventorypanelhd.json")
    os.makedirs(os.path.dirname(dst_json), exist_ok=True)
    with open(dst_json, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(norm_content)

    # Also normalize skillIconFilename in hiremenupanelhd.json so the Hire Menu loads our expanded hrskillicon.sprite
    src_menu_json = os.path.join(VANILLA_ROOT, "data/global/ui/layouts/hiremenupanelhd.json")
    dst_menu_json = os.path.join(MOD_ROOT, "data/global/ui/layouts/hiremenupanelhd.json")
    with open(src_menu_json, "r", encoding="utf-8", newline="") as f:
        menu_content = f.read().replace("\r\n", "\n")
    menu_content = menu_content.replace('"Spells/Hireables/HrSkillIcon"', '"spells/hireables/hrskillicon"')
    with open(dst_menu_json, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(menu_content)

    # Generate HD and lowend hirelingpanel sprites
    _patch_hireling_sprite(
        os.path.join(VANILLA_ROOT, "data/hd/global/ui/panel/hireling/hirelingpanel.sprite"),
        os.path.join(VANILLA_ROOT, "data/hd/global/ui/panel/inventory/classic_background.sprite"),
        os.path.join(MOD_ROOT, "data/hd/global/ui/panel/hireling/hirelingpanel.sprite"),
        scale=1,
    )
    _patch_hireling_sprite(
        os.path.join(VANILLA_ROOT, "data/hd/global/ui/panel/hireling/hirelingpanel.lowend.sprite"),
        os.path.join(VANILLA_ROOT, "data/hd/global/ui/panel/inventory/classic_background.lowend.sprite"),
        os.path.join(MOD_ROOT, "data/hd/global/ui/panel/hireling/hirelingpanel.lowend.sprite"),
        scale=2,
    )

    # Generate expanded HD and lowend HrSkillIcon sprites (frames 0..28 vanilla + 29..54 custom class skill icons)
    _build_hireling_skill_icons(suffix=".sprite", frame_w=132, frame_h=130)
    _build_hireling_skill_icons(suffix=".lowend.sprite", frame_w=67, frame_h=65)
    return dst_json


def _build_hireling_skill_icons(suffix: str, frame_w: int, frame_h: int) -> None:
    """
    Append authentic class skill icon frames (29..54) from each class's native skillicon.sprite
    onto Spells/Hireables/HrSkillIcon (.sprite and .lowend.sprite).
    """
    import struct
    from mod_builder.skills import CUSTOM_MERC_SKILL_ICONS

    hr_src = os.path.join(VANILLA_ROOT, f"data/hd/global/ui/spells/hireables/hrskillicon{suffix}")
    with open(hr_src, "rb") as f:
        hr_data = f.read()
    hr_hdr = bytearray(hr_data[:40])
    hr_px = hr_data[40:]
    base_frames = 29
    base_row_bytes = base_frames * frame_w * 4

    # Cache class sprite pixel payloads
    cls_px_cache: Dict[Tuple[str, str], bytes] = {}
    for _fidx, _sdesc, cls_dir, spr_prefix, _icel in CUSTOM_MERC_SKILL_ICONS:
        key = (cls_dir, spr_prefix)
        if key not in cls_px_cache:
            cpath = os.path.join(VANILLA_ROOT, f"data/hd/global/ui/spells/{cls_dir}/{spr_prefix}{suffix}")
            with open(cpath, "rb") as f:
                cls_px_cache[key] = f.read()[40:]

    cls_row_bytes = 60 * frame_w * 4
    total_frames = base_frames + len(CUSTOM_MERC_SKILL_ICONS)
    total_w = total_frames * frame_w
    out_px = bytearray(total_w * frame_h * 4)
    out_row_bytes = total_w * 4

    for y in range(frame_h):
        dst_row_off = y * out_row_bytes
        src_hr_off = y * base_row_bytes
        out_px[dst_row_off : dst_row_off + base_row_bytes] = hr_px[src_hr_off : src_hr_off + base_row_bytes]
        for frame_idx, _sdesc, cls_dir, spr_prefix, icon_cel in CUSTOM_MERC_SKILL_ICONS:
            c_px = cls_px_cache[(cls_dir, spr_prefix)]
            c_off = y * cls_row_bytes + icon_cel * frame_w * 4
            f_off = dst_row_off + frame_idx * frame_w * 4
            out_px[f_off : f_off + frame_w * 4] = c_px[c_off : c_off + frame_w * 4]
            # Clamp rightmost separator column (frame_w - 1) to match column (frame_w - 2)
            out_px[f_off + (frame_w - 1) * 4 : f_off + frame_w * 4] = out_px[
                f_off + (frame_w - 2) * 4 : f_off + (frame_w - 1) * 4
            ]

    # Update SpA1 header: w (offset 8), h (offset 12), frames (offset 20), byte_len (offset 32)
    struct.pack_into("<I", hr_hdr, 8, total_w)
    struct.pack_into("<I", hr_hdr, 12, frame_h)
    struct.pack_into("<I", hr_hdr, 20, total_frames)
    struct.pack_into("<I", hr_hdr, 32, len(out_px))

    dst_path = os.path.join(MOD_ROOT, f"data/hd/global/ui/spells/hireables/hrskillicon{suffix}")
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    with open(dst_path, "wb") as f:
        f.write(hr_hdr + out_px)


def build_castalia_core_ui(cfg: dict) -> str:
    """
    Build the HD sprites and layout mask for the hidden 11th inventory column (x=10, y=0..3):
      1. Transparent 98x98 (and 49x49 lowend) SpA1 sprite for cc1..cc4 (`castalia_hidden.sprite`).
      2. Cropped right-border mask (`castalia_col10_mask.sprite` + `.lowend.sprite`) from vanilla
         `PANEL/Inventory/Background.sprite` at (x=1071, y=897, w=91, h=392).
      3. Appends `castalia_col10_mask` ImageWidget to `playerinventoryexpansionlayouthd.json`.
    """
    import struct

    def _write_spa1(dst_path: str, w: int, h: int, rgba: bytes) -> None:
        hdr = bytearray(40)
        hdr[0:4] = b"SpA1"
        struct.pack_into("<H", hdr, 4, 31)
        struct.pack_into("<H", hdr, 6, w)
        struct.pack_into("<I", hdr, 8, w)
        struct.pack_into("<I", hdr, 12, h)
        struct.pack_into("<I", hdr, 20, 1)
        struct.pack_into("<I", hdr, 32, len(rgba))
        struct.pack_into("<I", hdr, 36, 4)
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        with open(dst_path, "wb") as f:
            f.write(hdr + rgba)

    # 1. Transparent item sprite for Castalia Core I..IV
    for suf, sz in ((".sprite", 98), (".lowend.sprite", 49)):
        _write_spa1(
            os.path.join(MOD_ROOT, f"data/hd/items/misc/castalia_hidden{suf}"),
            sz,
            sz,
            bytes(sz * sz * 4),
        )

    # 2. Crop right-border mask from vanilla Background.sprite
    for suf, scale in ((".sprite", 1), (".lowend.sprite", 2)):
        src_bg = os.path.join(VANILLA_ROOT, f"data/hd/global/ui/panel/inventory/background{suf}")
        with open(src_bg, "rb") as f:
            bg = f.read()
        bg_w = struct.unpack_from("<I", bg, 8)[0]
        bg_h = struct.unpack_from("<I", bg, 12)[0]
        px = bg[40:]
        x0 = 1071 // scale
        y0 = 897 // scale
        cw = min(91 // scale, bg_w - x0)
        ch = min(392 // scale, bg_h - y0)
        out = bytearray(cw * ch * 4)
        for row_y in range(ch):
            src_off = ((y0 + row_y) * bg_w + x0) * 4
            dst_off = row_y * cw * 4
            out[dst_off : dst_off + cw * 4] = px[src_off : src_off + cw * 4]
        _write_spa1(
            os.path.join(MOD_ROOT, f"data/hd/global/ui/panel/inventory/castalia_col10_mask{suf}"),
            cw,
            ch,
            bytes(out),
        )

    # 2b. Install 4-frame 68x68 square Inventory Sort button sprite (normal / pressed / disabled / hovered)
    import shutil
    assets_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
    for suf in (".sprite", ".lowend.sprite"):
        src_sp = os.path.join(assets_dir, f"castalia_sort_btn{suf}")
        if os.path.exists(src_sp):
            dst_sp = os.path.join(MOD_ROOT, f"data/hd/global/ui/panel/inventory/castalia_sort_btn{suf}")
            os.makedirs(os.path.dirname(dst_sp), exist_ok=True)
            shutil.copy2(src_sp, dst_sp)

    # 3. Append castalia_col10_mask ImageWidget to playerinventoryexpansionlayouthd.json
    src_ui = os.path.join(VANILLA_ROOT, "data/global/ui/layouts/playerinventoryexpansionlayouthd.json")
    with open(src_ui, "r", encoding="utf-8") as f:
        ui_txt = f.read().replace("\r\n", "\n")

    mask_widget = """        {
            "type": "ImageWidget", "name": "castalia_col10_mask",
            "fields": {
                "rect": { "x": 1071, "y": 897, "width": 91, "height": 392 },
                "filename": "PANEL\\\\Inventory\\\\castalia_col10_mask"
            }
        },
        {
            "type": "ButtonWidget", "name": "castalia_sort_btn",
            "fields": {
                "rect": { "x": 190, "y": 1321, "width": 100, "height": 100 },
                "filename": "PANEL\\\\Inventory\\\\castalia_sort_btn",
                "hoveredFrame": 3,
                "pressedFrame": 1,
                "sound": "item_lightarmor",
                "tooltipString": "Sort Inventory"
            }
        }
    ]
}"""
    idx = ui_txt.rfind("]")
    assert idx != -1, "Failed to locate children array end in playerinventoryexpansionlayouthd.json"
    prefix = ui_txt[:idx].rstrip()
    if not prefix.endswith(","):
        prefix += ","
    patched_ui = prefix + "\n" + mask_widget + "\n"

    dst_ui = os.path.join(MOD_ROOT, "data/global/ui/layouts/playerinventoryexpansionlayouthd.json")
    os.makedirs(os.path.dirname(dst_ui), exist_ok=True)
    with open(dst_ui, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(patched_ui)
    return dst_ui


def build_itemtypes_automagic(cfg: dict) -> str:
    p1 = build_itemtypes(cfg)
    p2 = build_automagic(cfg)
    p3 = build_inventory(cfg)
    p4 = build_hireling_ui(cfg)
    p5 = build_castalia_core_ui(cfg)
    return f"{p1}, {p2}, {p3}, {p4}, {p5}"
