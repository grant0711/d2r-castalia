#!/usr/bin/env python3
"""
unique_sets.py
Step 8: Build runes.txt, uniqueitems.txt, setitems.txt, sets.txt (and item-names.json).

Castalia Unique & Set Philosophy ("No Wikis — Exact Vanilla Baseline + Narrow Global Rules"):
Every Unique and Set item starts from its exact vanilla D2R stats and is modified ONLY by
a short, transparent list of global Castalia boundary rules:
  1. Disable all Runewords in runes.txt (complete = "").
  2. Disable all Unique Charms (Annihilus, Hellfire Torch, Gheed's Fortune, Sunder Charms)
     and all Unique Jewels (Rainbow Facets).
  3. Zero Elemental / Sunder Pierce: convert pierce-* -> extra-* elemental skill damage.
  4. Cannot Be Frozen (nofreeze) -> Half Freeze Duration (half-freeze) wherever present.
  5. Gold Find (gold%) compressed by 0.45x to protect Castalia's grounded economy.
  6. Strip retired / Castalia-reworked incompatible skills (Teleport, Lower Resist,
     retired Sorceress stances/passives, reworked Barbarian/Assassin gated skills)
     from oskill / charged / proc slots.
  7. Curated Knockback: strip knock except on Heavy 2H & Crossbow Uniques.
  8. Preserve system non-spawnable rows (28 Valkyrie/Shadow summon items, reserved
     Summoning Stone *ID 483, Castalia Core I..IV *ID 484..487, Merc Core I..III *ID 488..490).
"""
import os
import shutil
from typing import Dict, List, Tuple

from mod_builder.common import (
    MOD_EXCEL,
    read_excel_tsv,
    update_mod_strings_json,
    write_excel_tsv,
)

LOCKED_TABLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locked_tables")

PIERCE_TO_EXTRA = {
    "pierce-fire": "extra-fire",
    "pierce-cold": "extra-cold",
    "pierce-ltng": "extra-ltng",
    "pierce-pois": "extra-pois",
    "pierce-mag": "extra-mag",
}

RETIRED_TELEPORT_REFS = {"54", "Teleport", "411", "Townportal O Skill"}

REWORKED_BARB_SKILL_REFS = {
    "127", "129", "131", "142", "150", "155",
    "Blade Mastery", "Mace Mastery", "Find Potion", "Find Item", "Grim Ward",
    "Battle Command", "Natural Resistance", "Berserk",
}

REWORKED_SORC_STANCE_OR_PASSIVE_REFS = {
    "37", "40", "43", "46", "50", "52", "54", "58", "60", "61", "63", "65", "91",
    "Warmth", "Frozen Armor", "Telekinesis", "Blaze", "Shiver Armor",
    "Enchant", "Teleport", "Energy Shield", "Chilling Armor",
    "Fire Mastery", "Lightning Mastery", "Cold Mastery", "Lower Resist",
}

# Hand-curated bespoke Castalia Unique mechanics layered cleanly onto the vanilla baseline.
BESPOKE_UNIQUE_PROPS: Dict[str, List[Tuple[str, str, str, str]]] = {
    # Life Recoup over 4 Seconds (Normal -> NM -> Hell, 50% hard cap in castalia.dll)
    "Bverrit Keep": [("recoup-life", "", "15", "20")],
    "Spiritforge": [("recoup-life", "", "15", "20")],
    "Saracen's Chance": [("recoup-life", "", "15", "20")],
    "Corpsemourn": [("recoup-life", "", "20", "25")],
    "Veil of Steel": [("recoup-life", "", "15", "20")],
    "Templar's Might": [("recoup-life", "", "25", "30")],
    # Missing-Life Linear Enhanced Damage (Normal -> NM -> Hell, uncapped in castalia.dll)
    "Goreshovel": [("missing-hp-dmg%", "", "100", "100")],
    "The Grim Reaper": [("missing-hp-dmg%", "", "150", "150")],
    "Toothrow": [("missing-hp-dmg%", "", "150", "150")],
    "Giantskull": [("missing-hp-dmg%", "", "120", "120")],
    "Hellslayer": [("missing-hp-dmg%", "", "200", "200")],
    # True On-Block Perks (PLRMODE_BLOCK=9 rising-edge in castalia.dll)
    "Steelclash": [("life-block", "", "8", "12")],
    "The Ward": [("life-block", "", "12", "16")],
    "Visceratuant": [("mana-block", "", "12", "18")],
    "Spirit Ward": [("mana-block", "", "20", "30")],
    "Swordback Hold": [("block-dmg%", "", "75", "75")],
    "Spike Thorn": [("block-dmg%", "", "125", "125")],
    "Stormchaser": [("block-ltng%", "", "15", "20")],
    "Tiamat's Rebuke": [("block-elem%", "", "12", "15")],
    "Medusa's Gaze": [("block-cold%", "", "20", "25")],
    "Radimant's Sphere": [("block-fcr", "", "25", "25")],
    "Blackoak Shield": [("block-frw", "", "30", "30")],
    # Stand-Your-Ground (Stationary 1.5s in castalia.dll)
    "Tearhaunch": [("stand-dr%", "", "12", "12")],
    "Steel Carapice": [("stand-dr%", "", "20", "20")],
    "Cliffkiller": [("stand-dmg%", "", "120", "120")],
    "Hellrack": [("stand-dmg%", "", "150", "150")],
    "Steelpillar": [("stand-ias", "", "30", "30")],
    "Black Hades": [("stand-abs", "", "10", "15")],
    # First-Hit Guard (Flat PDR + MDR after 4s untouched in castalia.dll)
    "Blinkbats Form": [("first-hit-dr", "", "12", "12")],
    "Gloomstrap": [("first-hit-dr", "", "20", "20")],
    "Darksight Helm": [("first-hit-dr", "", "25", "25")],
    "Atma's Wail": [("first-hit-dr", "", "30", "30")],
    "Shadowdancer": [("first-hit-dr", "", "35", "35")],
    # Underwhelming Vanilla Unique Revivals (using existing Castalia bespoke mechanics)
    "Victors Silk": [("dmg-to-mana", "", "20", "25")],
    "Flamebellow": [("dmg-to-mana", "", "25", "30")],
    "Halaberd's Reign": [("recoup-life", "", "15", "20")],
    "Demonhorn's Edge": [("missing-hp-dmg%", "", "120", "120")],
    "Viperfork": [("missing-hp-dmg%", "", "160", "160")],
    "Ghostflame": [("first-hit-dr", "", "30", "30")],
    "Steelshade": [("life-block", "", "12", "16")],
    "Hellmouth": [("block-dmg%", "", "90", "90")],
    "Bloodmoon": [("rep-dur", "5", "", "")],
}

# Hand-curated bespoke Castalia mechanics on standalone underwhelming Set items.
BESPOKE_SETITEM_PROPS: Dict[str, List[Tuple[str, str, str, str]]] = {
    "Milabrega's Robe": [("stand-dr%", "", "10", "10")],
    "Haemosu's Adament": [("stand-dr%", "", "15", "15")],
    "Spiritual Custodian": [("first-hit-dr", "", "25", "25")],  # Dark Adherent (Dusk Shroud)
    "Sazabi's Ghost Liberator": [("recoup-life", "", "15", "20")],
    "Dangoon's Teaching": [("missing-hp-dmg%", "", "140", "140")],
    "Ondal's Almighty": [("recoup-life", "", "15", "20")],
    "M'avina's Embrace": [("stand-dmg%", "", "100", "100")],
    "Heaven's Taebaek": [("mana-block", "", "20", "25")],       # Taebaek's Glory (Ward)
}

# Curated Heavy 2H & Crossbow Uniques that retain Knockback
CURATED_KNOCK_UNIQUES = {
    "Langer Briser", "Hellcast", "Buriza-Do Kyanon", "Hellrack",
    "Bonesob", "Steeldriver", "The Minataur", "The Gavel of Pain",
    "Cranium Basher", "Earth Shifter",
}

# 17 retired custom-unique *ID slots (438..454: former 13 custom Javelins + 4 Boss Charms).
# Kept as disabled non-spawnable placeholders so Summoning Stone (*ID 483),
# Castalia Core I..IV (*ID 484..487), and Merc Core I..III (*ID 488..490) never shift in .d2s saves.
RETIRED_PLACEHOLDER_SLOTS = 17


def _get_props(row: Dict[str, str], max_slots: int = 12) -> List[Tuple[str, str, str, str]]:
    out = []
    for i in range(1, max_slots + 1):
        p = row.get(f"prop{i}", "").strip()
        if p:
            out.append((p, row.get(f"par{i}", ""), row.get(f"min{i}", ""), row.get(f"max{i}", "")))
    return out


def _set_props(row: Dict[str, str], props: List[Tuple[str, str, str, str]], max_slots: int = 12) -> None:
    for i in range(1, max_slots + 1):
        if i - 1 < len(props):
            p, par, mn, mx = props[i - 1]
            row[f"prop{i}"] = p
            row[f"par{i}"] = par
            row[f"min{i}"] = mn
            row[f"max{i}"] = mx
        else:
            row[f"prop{i}"] = ""
            row[f"par{i}"] = ""
            row[f"min{i}"] = ""
            row[f"max{i}"] = ""


def _compress_gold_pair(mn: str, mx: str) -> Tuple[str, str]:
    if not (mn and mx):
        return mn, mx
    try:
        g_min = max(10, int(round(int(mn) * 0.45)))
        g_max = max(g_min, int(round(int(mx) * 0.45)))
        return str(g_min), str(g_max)
    except ValueError:
        return mn, mx


def build_runes(cfg: dict) -> str:
    headers, rows = read_excel_tsv("runes.txt")
    for r in rows:
        if r.get("Name"):
            r["complete"] = ""
    return write_excel_tsv("runes.txt", headers, rows)


def build_uniqueitems(cfg: dict) -> Tuple[str, List[Tuple[int, str, str]]]:
    headers, rows = read_excel_tsv("uniqueitems.txt")

    nofreeze_replaced = 0
    disabled_charms_jewels = 0

    for r in rows:
        idx_name = r.get("index", "").strip()
        code = r.get("code", "").strip()
        if not idx_name or not code or r.get("disabled") == "1":
            continue

        # 1. Disable ALL Unique Charms (Annihilus, Hellfire Torch, Gheed's Fortune, Sunder Charms)
        #    and ALL Unique Jewels (Rainbow Facets).
        if code in ("cm1", "cm2", "cm3", "jew", "cjw"):
            r["disabled"] = "1"
            r["spawnable"] = "0"
            disabled_charms_jewels += 1
            continue

        lvl_req = int(r.get("lvl req") or "0")
        # Do not touch Quest items (lvl req == 0)
        if lvl_req == 0:
            continue

        props = _get_props(r, 12)
        already_has_half_freeze = any(p == "half-freeze" for p, _, _, _ in props)
        new_props: List[Tuple[str, str, str, str]] = []

        for p, par, mn, mx in props:
            ps = par.strip()
            # Curated Knockback: strip knock except on Heavy 2H & Crossbow Uniques
            if p == "knock" and idx_name not in CURATED_KNOCK_UNIQUES:
                continue
            # Zero Elemental / Sunder Pierce
            if p in PIERCE_TO_EXTRA:
                p = PIERCE_TO_EXTRA[p]
            # Strip Teleport completely
            if p in ("charged", "oskill", "skill", "gethit-skill", "hit-skill", "att-skill", "levelup-skill", "kill-skill", "death-skill") and ps in RETIRED_TELEPORT_REFS:
                continue
            # Strip reworked Barbarian & Sorceress stance/passive skills from charged/oskill/skill
            if p in ("charged", "oskill", "skill") and (
                ps in REWORKED_BARB_SKILL_REFS
                or (p in ("charged", "oskill") and ps in REWORKED_SORC_STANCE_OR_PASSIVE_REFS)
                or (p in ("charged", "oskill") and ps.isdigit() and 126 <= int(ps) <= 155)
            ):
                continue
            # Replace proc references to Sorceress stance skills, Lower Resist, & mismatched Charged Bolt (now Thunder Storm)
            if p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill", "kill-skill", "death-skill"):
                if ps in ("38", "Charged Bolt") and idx_name != "Stormspire":
                    par = "49"  # Static Lance (Lightning) instead of Thunder Storm (Stormspire keeps Thunder Storm)
                elif ps in ("42", "Static Field") and mn.isdigit() and int(mn) > 10:
                    mn = "10"  # Keep Sunderbolt proc at a balanced low chance (<=10%)
                elif ps in ("46", "Blaze"):
                    par = "51"  # Backdraft (Fire Wall)
                elif ps in ("52", "Enchant"):
                    par = "47"  # Pyroclasm (Fire Ball)
                elif ps in ("91", "Lower Resist"):
                    par = "87"  # Decrepify
                elif ps in REWORKED_SORC_STANCE_OR_PASSIVE_REFS:
                    continue
            # Replace Cannot Be Frozen with Half Freeze Duration (avoiding duplicates)
            if p == "nofreeze":
                nofreeze_replaced += 1
                if not already_has_half_freeze:
                    new_props.append(("half-freeze", "", "1", "1"))
                    already_has_half_freeze = True
            elif p == "gold%":
                g_min, g_max = _compress_gold_pair(mn, mx)
                new_props.append((p, par, g_min, g_max))
            else:
                new_props.append((p, par, mn, mx))

        if idx_name in CURATED_KNOCK_UNIQUES and not any(p == "knock" for p, _, _, _ in new_props):
            if len(new_props) < 12:
                new_props.append(("knock", "", "1", "1"))

        if idx_name in BESPOKE_UNIQUE_PROPS:
            for bp in BESPOKE_UNIQUE_PROPS[idx_name]:
                if len(new_props) < 12:
                    new_props.append(bp)

        _set_props(r, new_props[:12], 12)

    next_id = max(int(r["*ID"]) for r in rows if r.get("*ID", "").isdigit()) + 1

    # Reserve 17 disabled placeholder slots (*ID 438..454) so existing save IDs (483..490) never shift
    for i in range(RETIRED_PLACEHOLDER_SLOTS):
        pr = {h: "" for h in headers}
        pr["index"] = f"Castalia Retired Slot {i + 1}"
        pr["*ID"] = str(next_id)
        next_id += 1
        pr["version"] = "100"
        pr["disabled"] = "1"
        pr["spawnable"] = "0"
        pr["rarity"] = "0"
        pr["lvl"] = "1"
        pr["lvl req"] = "1"
        pr["code"] = "jav"
        pr["*ItemName"] = pr["index"]
        pr["cost mult"] = "1"
        pr["cost add"] = "0"
        pr["*eol"] = "0"
        rows.append(pr)

    # 28 Non-Spawnable (spawnable=0, nolimit=1) 4-Tier Valkyrie & Shadow Uniques for monequip.txt (*ID 455..482)
    summon_uniques = [
        # Valkyrie Weapons (vk1..vk4)
        ("Valkyrie Spear I", "vk1", [("dmg%", "", "60", "60"), ("swing2", "", "20", "20"), ("att", "", "100", "100")]),
        ("Valkyrie Spear II", "vk2", [("dmg%", "", "110", "110"), ("swing2", "", "25", "25"), ("crush", "", "20", "20"), ("lifesteal", "", "8", "8")]),
        ("Valkyrie Spear III", "vk3", [("dmg%", "", "160", "160"), ("swing2", "", "30", "30"), ("crush", "", "25", "25"), ("att-skill", "66", "15", "3")]),
        ("Valkyrie Spear IV", "vk4", [("dmg%", "", "220", "220"), ("swing2", "", "40", "40"), ("crush", "", "35", "35"), ("aura", "98", "3", "3"), ("att-skill", "87", "20", "5")]),
        # Valkyrie Armors (va1..va4)
        ("Valkyrie Armor I", "va1", [("ac%", "", "60", "60"), ("res-all", "", "20", "20"), ("hp", "", "40", "40")]),
        ("Valkyrie Armor II", "va2", [("ac%", "", "100", "100"), ("res-all", "", "35", "35"), ("damageresist", "", "10", "10")]),
        ("Valkyrie Armor III", "va3", [("ac%", "", "150", "150"), ("res-all", "", "50", "50"), ("damageresist", "", "15", "15"), ("aura", "104", "2", "2")]),
        ("Valkyrie Armor IV", "va4", [("ac%", "", "200", "200"), ("res-all", "", "65", "65"), ("damageresist", "", "25", "25"), ("aura", "104", "4", "4")]),
        # Valkyrie Helms (vh1..vh4)
        ("Valkyrie Helm I", "vh1", [("res-all", "", "15", "15"), ("hp", "", "30", "30")]),
        ("Valkyrie Helm II", "vh2", [("res-all", "", "25", "25"), ("lifesteal", "", "6", "6"), ("balance2", "", "20", "20")]),
        ("Valkyrie Helm III", "vh3", [("res-all", "", "35", "35"), ("lifesteal", "", "10", "10"), ("deadly", "", "25", "25")]),
        ("Valkyrie Helm IV", "vh4", [("res-all", "", "50", "50"), ("lifesteal", "", "12", "12"), ("deadly", "", "35", "35"), ("absorb-fire%", "", "15", "15")]),
        # Shadow Primary Claws (sw1..sw4)
        ("Shadow Claw I", "sw1", [("dmg%", "", "60", "60"), ("swing2", "", "20", "20"), ("openwounds", "", "25", "25")]),
        ("Shadow Claw II", "sw2", [("dmg%", "", "110", "110"), ("swing2", "", "25", "25"), ("crush", "", "20", "20"), ("openwounds", "", "35", "35")]),
        ("Shadow Claw III", "sw3", [("dmg%", "", "160", "160"), ("swing2", "", "30", "30"), ("crush", "", "25", "25"), ("att-skill", "91", "15", "3")]),
        ("Shadow Claw IV", "sw4", [("dmg%", "", "220", "220"), ("swing2", "", "40", "40"), ("crush", "", "35", "35"), ("deadly", "", "35", "35"), ("att-skill", "66", "20", "5")]),
        # Shadow Off-Hand Claws (so1..so4)
        ("Shadow Off-Claw I", "so1", [("dmg%", "", "50", "50"), ("lifesteal", "", "8", "8"), ("res-all", "", "15", "15")]),
        ("Shadow Off-Claw II", "so2", [("dmg%", "", "100", "100"), ("lifesteal", "", "10", "10"), ("ltng-min", "", "1", "1"), ("ltng-max", "", "120", "120")]),
        ("Shadow Off-Claw III", "so3", [("dmg%", "", "150", "150"), ("lifesteal", "", "12", "12"), ("cold-min", "", "50", "50"), ("cold-max", "", "120", "120")]),
        ("Shadow Off-Claw IV", "so4", [("dmg%", "", "200", "200"), ("lifesteal", "", "15", "15"), ("aura", "113", "3", "3"), ("res-all", "", "30", "30")]),
        # Shadow Armors (sa1..sa4)
        ("Shadow Armor I", "sa1", [("ac%", "", "60", "60"), ("move2", "", "20", "20"), ("res-all", "", "20", "20")]),
        ("Shadow Armor II", "sa2", [("ac%", "", "100", "100"), ("move2", "", "25", "25"), ("res-all", "", "35", "35"), ("damageresist", "", "10", "10")]),
        ("Shadow Armor III", "sa3", [("ac%", "", "150", "150"), ("move2", "", "30", "30"), ("res-all", "", "50", "50"), ("damageresist", "", "15", "15")]),
        ("Shadow Armor IV", "sa4", [("ac%", "", "200", "200"), ("move2", "", "35", "35"), ("res-all", "", "65", "65"), ("damageresist", "", "25", "25")]),
        # Shadow Helms (sh1..sh4)
        ("Shadow Helm I", "sh1", [("res-all", "", "15", "15"), ("balance2", "", "20", "20")]),
        ("Shadow Helm II", "sh2", [("res-all", "", "25", "25"), ("lifesteal", "", "8", "8")]),
        ("Shadow Helm III", "sh3", [("res-all", "", "35", "35"), ("lifesteal", "", "10", "10"), ("deadly", "", "25", "25")]),
        ("Shadow Helm IV", "sh4", [("res-all", "", "50", "50"), ("lifesteal", "", "12", "12"), ("deadly", "", "35", "35")]),
    ]
    for sname, scode, sprops in summon_uniques:
        ur = {h: "" for h in headers}
        ur["index"] = sname
        ur["*ID"] = str(next_id)
        next_id += 1
        ur["version"] = "100"
        ur["spawnable"] = "0"
        ur["nolimit"] = "1"
        ur["rarity"] = "1"
        ur["lvl"] = "1"
        ur["lvl req"] = "1"
        ur["code"] = scode
        ur["*ItemName"] = sname
        ur["cost mult"] = "1"
        ur["cost add"] = "1"
        ur["*eol"] = "0"
        _set_props(ur, sprops, 12)
        rows.append(ur)

    # ── Reserved Slot *ID = 483: Summoning Stone (updated in-place by expedition.py) ──
    stone_placeholder = {h: "" for h in headers}
    stone_placeholder["index"] = "Summoning Stone"
    stone_placeholder["*ID"] = str(next_id)
    next_id += 1
    stone_placeholder["version"] = "100"
    stone_placeholder["disabled"] = "1"
    stone_placeholder["spawnable"] = "0"
    stone_placeholder["rarity"] = "1"
    stone_placeholder["nolimit"] = "1"
    stone_placeholder["lvl"] = "1"
    stone_placeholder["lvl req"] = "1"
    stone_placeholder["code"] = "cm2"
    stone_placeholder["*ItemName"] = "Summoning Stone"
    stone_placeholder["carry1"] = "1099"
    stone_placeholder["cost mult"] = "1"
    stone_placeholder["cost add"] = "0"
    stone_placeholder["*eol"] = "0"
    rows.append(stone_placeholder)

    # ── Castalia Core I..IV (cc1..cc4, *ID 484..487) & Merc Core I..III (mc1..mc3, *ID 488..490) ──
    core_uniques = [
        ("Castalia Core I", "cc1", [
            ("aura", "Pal Corpse Reap", "1", "1"),
            ("stun-fatigue", "Stun Fatigue", "100", "1"),
            ("stun-reset", "Stun Reset", "100", "1"),
        ]),
        ("Castalia Core II", "cc2", []),
        ("Castalia Core III", "cc3", []),
        ("Castalia Core IV", "cc4", []),
        ("Merc Core I", "mc1", []),
        ("Merc Core II", "mc2", []),
        ("Merc Core III", "mc3", []),
    ]
    for cname, ccode, cprops in core_uniques:
        ur = {h: "" for h in headers}
        ur["index"] = cname
        ur["*ID"] = str(next_id)
        next_id += 1
        ur["version"] = "100"
        ur["spawnable"] = "1"
        ur["nolimit"] = "1"
        ur["rarity"] = "1"
        ur["lvl"] = "1"
        ur["lvl req"] = "1"
        ur["code"] = ccode
        ur["*ItemName"] = cname
        ur["cost mult"] = "1"
        ur["cost add"] = "1"
        ur["*eol"] = "0"
        _set_props(ur, cprops, 12)
        rows.append(ur)

    print(
        f"[unique_sets] Uniques (vanilla baseline + boundary rules): "
        f"disabled_charms_jewels={disabled_charms_jewels}, nofreeze_to_half_freeze={nofreeze_replaced}"
    )
    out_path = write_excel_tsv("uniqueitems.txt", headers, rows)
    return out_path, _custom_unique_string_updates()


def build_setitems(cfg: dict) -> str:
    headers, rows = read_excel_tsv("setitems.txt")
    nofreeze_replaced = 0

    for r in rows:
        if not r.get("item") or r.get("disabled") == "1":
            continue
        props = _get_props(r, 9)
        already_has_half_freeze = any(p == "half-freeze" for p, _, _, _ in props)
        new_props: List[Tuple[str, str, str, str]] = []

        for p, par, mn, mx in props:
            ps = par.strip()
            if p == "knock":
                continue
            if p in PIERCE_TO_EXTRA:
                p = PIERCE_TO_EXTRA[p]
            if p in ("charged", "oskill", "skill", "gethit-skill", "hit-skill", "att-skill", "levelup-skill", "kill-skill", "death-skill"):
                if ps in RETIRED_TELEPORT_REFS or (p in ("charged", "oskill") and ps in REWORKED_SORC_STANCE_OR_PASSIVE_REFS):
                    continue
                if p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill") and ps in ("38", "Charged Bolt"):
                    par = "49"  # Static Lance (Lightning) instead of Thunder Storm
                elif p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill") and ps in ("42", "Static Field") and mn.isdigit() and int(mn) > 10:
                    mn = "10"  # Keep Sunderbolt proc at a balanced low chance (<=10%)
                elif p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill") and ps in ("52", "Enchant"):
                    par = "47"  # Pyroclasm (Fire Ball)
                elif p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill") and ps in ("91", "Lower Resist"):
                    par = "87"  # Decrepify
                elif p in ("gethit-skill", "hit-skill", "att-skill", "levelup-skill") and ps in REWORKED_SORC_STANCE_OR_PASSIVE_REFS:
                    continue
            if p == "nofreeze":
                nofreeze_replaced += 1
                if not already_has_half_freeze:
                    new_props.append(("half-freeze", "", "1", "1"))
                    already_has_half_freeze = True
            elif p == "gold%":
                g_min, g_max = _compress_gold_pair(mn, mx)
                new_props.append((p, par, g_min, g_max))
            else:
                new_props.append((p, par, mn, mx))
        idx_name = r.get("index", "").strip()
        if idx_name in BESPOKE_SETITEM_PROPS:
            for bp in BESPOKE_SETITEM_PROPS[idx_name]:
                if len(new_props) < 9:
                    new_props.append(bp)
        _set_props(r, new_props[:9], 9)

        # Apply the same narrow boundary rules to partial set bonuses (aprop1a..5b)
        for i in range(1, 6):
            for ab in ("a", "b"):
                ap = r.get(f"aprop{i}{ab}", "").strip()
                apar = r.get(f"apar{i}{ab}", "").strip()
                if ap in PIERCE_TO_EXTRA:
                    r[f"aprop{i}{ab}"] = PIERCE_TO_EXTRA[ap]
                    ap = PIERCE_TO_EXTRA[ap]
                if ap == "knock":
                    r[f"aprop{i}{ab}"] = r[f"apar{i}{ab}"] = r[f"amin{i}{ab}"] = r[f"amax{i}{ab}"] = ""
                elif ap == "nofreeze":
                    nofreeze_replaced += 1
                    r[f"aprop{i}{ab}"] = "half-freeze"
                    r[f"apar{i}{ab}"] = ""
                    r[f"amin{i}{ab}"] = "1"
                    r[f"amax{i}{ab}"] = "1"
                elif ap == "gold%":
                    g_min, g_max = _compress_gold_pair(r.get(f"amin{i}{ab}", ""), r.get(f"amax{i}{ab}", ""))
                    r[f"amin{i}{ab}"] = g_min
                    r[f"amax{i}{ab}"] = g_max
                elif ap in ("charged", "oskill", "gethit-skill", "hit-skill", "att-skill") and apar in REWORKED_SORC_STANCE_OR_PASSIVE_REFS:
                    if ap in ("gethit-skill", "hit-skill", "att-skill") and apar in ("52", "Enchant"):
                        r[f"apar{i}{ab}"] = "47"
                    elif ap in ("gethit-skill", "hit-skill", "att-skill") and apar in ("91", "Lower Resist"):
                        r[f"apar{i}{ab}"] = "87"
                    else:
                        r[f"aprop{i}{ab}"] = r[f"apar{i}{ab}"] = r[f"amin{i}{ab}"] = r[f"amax{i}{ab}"] = ""

    print(f"[unique_sets] SetItems (vanilla baseline + boundary rules): nofreeze_to_half_freeze={nofreeze_replaced}")
    return write_excel_tsv("setitems.txt", headers, rows)


def build_sets(cfg: dict) -> str:
    headers, rows = read_excel_tsv("sets.txt")
    for r in rows:
        if not r.get("index"):
            continue
        for col in headers:
            if not (col.startswith("PCode") or col.startswith("FCode")):
                continue
            val = r.get(col, "").strip()
            suffix = col[5:]  # e.g. "2a", "5", "7"
            pcol = ("PParam" if col.startswith("PCode") else "FParam") + suffix
            mncol = ("PMin" if col.startswith("PCode") else "FMin") + suffix
            mxcol = ("PMax" if col.startswith("PCode") else "FMax") + suffix
            pval = r.get(pcol, "").strip()
            if val in PIERCE_TO_EXTRA:
                r[col] = PIERCE_TO_EXTRA[val]
            elif val == "nofreeze":
                r[col] = "half-freeze"
                r[pcol] = ""
                r[mncol] = "1"
                r[mxcol] = "1"
            elif val == "gold%":
                g_min, g_max = _compress_gold_pair(r.get(mncol, ""), r.get(mxcol, ""))
                r[mncol] = g_min
                r[mxcol] = g_max
            elif val in ("gethit-skill", "hit-skill", "att-skill") and pval in ("42", "Static Field") and r.get(mncol, "").isdigit() and int(r[mncol]) > 10:
                r[mncol] = "10"
            elif val == "oskill" and pval in ("Enchant", "52"):
                r[pcol] = "Ring of Fire"
            elif val == "oskill" and pval in ("Fire Mastery", "61"):
                r[col] = "extra-fire"
                r[pcol] = ""
                r[mncol] = "15"
                r[mxcol] = "15"
    return write_excel_tsv("sets.txt", headers, rows)


def _custom_unique_string_updates() -> List[Tuple[int, str, str]]:
    # Preserve exact string IDs (60117..60151) for Valkyrie/Shadow & Core Uniques
    names = [
        # 28 Non-Spawnable 4-Tier Valkyrie & Shadow Uniques (60117..60144)
        "Valkyrie Spear I",
        "Valkyrie Spear II",
        "Valkyrie Spear III",
        "Valkyrie Spear IV",
        "Valkyrie Armor I",
        "Valkyrie Armor II",
        "Valkyrie Armor III",
        "Valkyrie Armor IV",
        "Valkyrie Helm I",
        "Valkyrie Helm II",
        "Valkyrie Helm III",
        "Valkyrie Helm IV",
        "Shadow Claw I",
        "Shadow Claw II",
        "Shadow Claw III",
        "Shadow Claw IV",
        "Shadow Off-Claw I",
        "Shadow Off-Claw II",
        "Shadow Off-Claw III",
        "Shadow Off-Claw IV",
        "Shadow Armor I",
        "Shadow Armor II",
        "Shadow Armor III",
        "Shadow Armor IV",
        "Shadow Helm I",
        "Shadow Helm II",
        "Shadow Helm III",
        "Shadow Helm IV",
        # 4 Hidden Player Core Charms (cc1..cc4) & 3 Hidden Mercenary Core Jewelry (mc1..mc3) (60145..60151)
        "Castalia Core I",
        "Castalia Core II",
        "Castalia Core III",
        "Castalia Core IV",
        "Merc Core I",
        "Merc Core II",
        "Merc Core III",
    ]
    base_id = 60100 + RETIRED_PLACEHOLDER_SLOTS  # 60117
    return [(base_id + i, n, n) for i, n in enumerate(names)]


def build_unique_sets_all(cfg: dict) -> str:
    p1 = build_runes(cfg)
    locked_files = ("uniqueitems.txt", "setitems.txt", "sets.txt")
    if not cfg.get("regenerate_unique_sets", False) and all(
        os.path.exists(os.path.join(LOCKED_TABLES_DIR, fn)) for fn in locked_files
    ):
        os.makedirs(MOD_EXCEL, exist_ok=True)
        out_paths = []
        for fn in locked_files:
            src = os.path.join(LOCKED_TABLES_DIR, fn)
            dst = os.path.join(MOD_EXCEL, fn)
            shutil.copyfile(src, dst)
            out_paths.append(dst)
        p5 = update_mod_strings_json("item-names.json", _custom_unique_string_updates())
        print("[unique_sets] Copied locked uniqueitems.txt, setitems.txt, and sets.txt from locked_tables/")
        return f"{p1}, {', '.join(out_paths)}, {p5}"

    p2, str_updates = build_uniqueitems(cfg)
    p3 = build_setitems(cfg)
    p4 = build_sets(cfg)
    os.makedirs(LOCKED_TABLES_DIR, exist_ok=True)
    for fn in locked_files:
        shutil.copyfile(os.path.join(MOD_EXCEL, fn), os.path.join(LOCKED_TABLES_DIR, fn))
    p5 = update_mod_strings_json("item-names.json", str_updates)
    return f"{p1}, {p2}, {p3}, {p4}, {p5}"
