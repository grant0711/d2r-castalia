"""
Generate plugins/castalia/src/unique_archetype_table.h from Castalia's
63-family Unique Archetype permitted pools and compiled monstats.txt / skills.txt.
"""
from __future__ import annotations

import csv
import os

from .common import MOD_EXCEL, REPO_ROOT

# Canonical archetype IDs (1..10; 0 = None). Bit index = id - 1.
ARCHETYPE_IDS: dict[str, int] = {
    "Cinderborn":   1,
    "Frostbound":   2,
    "Stormcaller":  3,
    "Plaguebearer":     4,
    "Juggernaut":   5,
    "Ravager":      6,
    "Hexweaver":    7,
    "Blooddrinker": 8,
    "Spellbreaker": 9,
    "Berserker":    10,
    "Marksman":     11,
}

# Permitted Unique Archetypes per monster family (BaseId) — exact contract from docs/plans/UNIQUE_ARCHETYPES.md
FAMILY_POOLS: dict[str, list[str]] = {
    # A. Casters & Ranged (19 Families)
    "skmage_fire1":   ["Cinderborn", "Hexweaver", "Spellbreaker", "Marksman"],
    "skmage_ltng1":   ["Stormcaller", "Hexweaver", "Spellbreaker", "Marksman"],
    "skmage_pois1":   ["Plaguebearer", "Hexweaver", "Spellbreaker", "Marksman"],
    "fallenshaman1":  ["Cinderborn", "Hexweaver", "Spellbreaker", "Marksman"],
    "fetishshaman1":  ["Cinderborn", "Hexweaver", "Spellbreaker", "Marksman"],
    "imp1":           ["Cinderborn", "Ravager", "Hexweaver", "Marksman"],
    "vampire1":       ["Cinderborn", "Hexweaver", "Blooddrinker", "Spellbreaker", "Marksman"],
    "willowisp1":     ["Stormcaller", "Hexweaver", "Spellbreaker", "Marksman"],
    "cantor1":        ["Frostbound", "Stormcaller", "Hexweaver", "Spellbreaker", "Marksman"],
    "unraveler1":     ["Plaguebearer", "Hexweaver", "Spellbreaker", "Blooddrinker", "Marksman"],
    "doomknight3":    ["Frostbound", "Hexweaver", "Spellbreaker", "Marksman"],
    "succubus1":      ["Hexweaver", "Blooddrinker", "Cinderborn", "Ravager", "Marksman"],
    "succubuswitch1": ["Hexweaver", "Blooddrinker", "Spellbreaker", "Cinderborn", "Marksman"],
    "fingermage1":    ["Hexweaver", "Stormcaller", "Frostbound", "Marksman"],
    "cr_archer1":     ["Cinderborn", "Frostbound", "Stormcaller", "Ravager", "Blooddrinker", "Berserker", "Spellbreaker", "Marksman"],
    "sk_archer1":     ["Plaguebearer", "Frostbound", "Cinderborn", "Ravager", "Marksman"],
    "slinger1":       ["Cinderborn", "Ravager", "Berserker", "Spellbreaker", "Marksman"],
    "slinger5":       ["Cinderborn", "Ravager", "Berserker", "Spellbreaker", "Marksman"],
    "fetishblow1":    ["Plaguebearer", "Ravager", "Cinderborn", "Marksman"],

    # B. Heavy Brutes, Hulks & Siege (9 Families)
    "brute2":         ["Juggernaut", "Berserker", "Blooddrinker", "Spellbreaker"],
    "snowyeti1":      ["Frostbound", "Juggernaut", "Berserker", "Spellbreaker"],
    "blunderbore1":   ["Juggernaut", "Berserker", "Spellbreaker", "Blooddrinker"],
    "thornhulk1":     ["Juggernaut", "Berserker", "Ravager", "Blooddrinker"],
    "bloodlord1":     ["Juggernaut", "Berserker", "Blooddrinker", "Ravager", "Cinderborn"],
    "frozenhorror1":  ["Frostbound", "Juggernaut", "Spellbreaker"],
    "megademon1":     ["Cinderborn", "Juggernaut", "Berserker", "Blooddrinker"],
    "siegebeast1":    ["Juggernaut", "Berserker", "Spellbreaker"],
    "regurgitator1":  ["Plaguebearer", "Juggernaut", "Blooddrinker", "Berserker"],

    # C. Infantry, Knights & Frontline Fighters (18 Families)
    "zombie1":          ["Plaguebearer", "Juggernaut", "Blooddrinker"],
    "mummy1":           ["Plaguebearer", "Juggernaut", "Frostbound"],
    "skeleton1":        ["Plaguebearer", "Ravager", "Berserker", "Frostbound"],
    "reanimatedhorde1": ["Frostbound", "Ravager", "Berserker", "Juggernaut"],
    "goatman1":         ["Juggernaut", "Ravager", "Berserker", "Blooddrinker", "Spellbreaker"],
    "corruptrogue1":    ["Ravager", "Blooddrinker", "Cinderborn", "Frostbound", "Spellbreaker"],
    "cr_lancer1":       ["Ravager", "Stormcaller", "Spellbreaker", "Berserker"],
    "sandraider1":      ["Cinderborn", "Ravager", "Berserker", "Blooddrinker"],
    "pantherwoman1":    ["Cinderborn", "Ravager", "Berserker", "Blooddrinker"],
    "clawviper1":       ["Frostbound", "Ravager", "Stormcaller", "Berserker"],
    "zealot1":          ["Spellbreaker", "Juggernaut", "Ravager", "Berserker"],
    "doomknight1":      ["Cinderborn", "Juggernaut", "Berserker", "Spellbreaker"],
    "doomknight2":      ["Stormcaller", "Hexweaver", "Spellbreaker", "Juggernaut"],
    "overseer1":        ["Cinderborn", "Juggernaut", "Berserker", "Spellbreaker"],
    "minion1":          ["Frostbound", "Ravager", "Berserker"],
    "deathmauler1":     ["Juggernaut", "Ravager", "Berserker", "Blooddrinker"],
    "bighead1":         ["Stormcaller", "Hexweaver", "Berserker", "Spellbreaker"],
    "vilemother1":      ["Plaguebearer", "Blooddrinker", "Juggernaut"],

    # D. Swarmers, Beasts, Bugs & Spirits (17 Families)
    "fallen1":        ["Ravager", "Cinderborn", "Stormcaller", "Berserker"],
    "quillrat1":      ["Ravager", "Plaguebearer", "Cinderborn", "Marksman"],
    "foulcrow1":      ["Ravager", "Blooddrinker", "Stormcaller"],
    "vulture1":       ["Ravager", "Blooddrinker", "Plaguebearer"],
    "batdemon1":      ["Stormcaller", "Blooddrinker", "Ravager", "Frostbound"],
    "baboon1":        ["Ravager", "Berserker", "Blooddrinker"],
    "sandleaper1":    ["Ravager", "Berserker", "Cinderborn"],
    "scarab1":        ["Stormcaller", "Juggernaut", "Spellbreaker", "Ravager"],
    "sandmaggot1":    ["Plaguebearer", "Juggernaut", "Frostbound"],
    "arach1":         ["Plaguebearer", "Cinderborn", "Ravager", "Blooddrinker"],
    "fetish1":        ["Ravager", "Berserker", "Cinderborn", "Plaguebearer"],
    "bonefetish1":    ["Plaguebearer", "Ravager", "Berserker"],
    "frogdemon1":     ["Plaguebearer", "Ravager", "Blooddrinker"],
    "mosquito1":      ["Blooddrinker", "Plaguebearer", "Ravager"],
    "putriddefiler1": ["Plaguebearer", "Hexweaver", "Blooddrinker"],
    "swarm1":         ["Plaguebearer", "Blooddrinker", "Ravager", "Stormcaller"],
    "wraith1":        ["Hexweaver", "Frostbound", "Stormcaller", "Blooddrinker"],
}

DEFAULT_FALLBACK_POOL = ["Juggernaut", "Ravager", "Berserker", "Spellbreaker"]

# Curated Dual-Archetype assignments for all 66 superuniques.txt entries (keyed by Superunique name).
# Matches docs/plans/UNIQUE_ARCHETYPES.md (with Blighted -> Plaguebearer & Marksman on iconic ranged SuperUniques).
SUPERUNIQUE_ARCHETYPES: dict[str, tuple[str, str]] = {
    # Act 1
    "Bishibosh":               ("Cinderborn",   "Hexweaver"),
    "Bonebreak":               ("Plaguebearer", "Ravager"),
    "Coldcrow":                ("Frostbound",   "Marksman"),
    "Rakanishu":               ("Stormcaller",  "Berserker"),
    "Treehead WoodFist":       ("Juggernaut",   "Berserker"),
    "Griswold":                ("Juggernaut",   "Blooddrinker"),
    "The Countess":            ("Cinderborn",   "Blooddrinker"),
    "Pitspawn Fouldog":        ("Stormcaller",  "Ravager"),
    "Flamespike the Crawler":  ("Cinderborn",   "Marksman"),
    "Boneash":                 ("Plaguebearer", "Marksman"),
    "Corpsefire":              ("Plaguebearer", "Juggernaut"),
    "The Smith":               ("Cinderborn",   "Berserker"),
    # Act 2
    "Radament":                ("Plaguebearer", "Hexweaver"),
    "Bloodwitch the Wild":     ("Blooddrinker", "Berserker"),
    "Fangskin":                ("Stormcaller",  "Ravager"),
    "Beetleburst":             ("Stormcaller",  "Spellbreaker"),
    "Leatherarm":              ("Frostbound",   "Juggernaut"),   # Creeping Feature
    "Coldworm the Burrower":   ("Frostbound",   "Plaguebearer"),
    "Fire Eye":                ("Cinderborn",   "Ravager"),
    "Dark Elder":              ("Stormcaller",  "Plaguebearer"),
    "The Summoner":            ("Frostbound",   "Hexweaver"),
    "Ancient Kaa the Soulless":("Ravager",      "Hexweaver"),
    # Act 3
    "Web Mage the Burning":    ("Cinderborn",   "Plaguebearer"), # Sszark the Burning
    "Witch Doctor Endugu":     ("Cinderborn",   "Spellbreaker"),
    "Stormtree":               ("Stormcaller",  "Berserker"),
    "Sarina the Battlemaid":   ("Ravager",      "Blooddrinker"),
    "Icehawk Riftwing":        ("Frostbound",   "Stormcaller"),
    "Ismail Vilehand":         ("Ravager",      "Hexweaver"),
    "Geleb Flamefinger":       ("Cinderborn",   "Stormcaller"),
    "Bremm Sparkfist":         ("Stormcaller",  "Hexweaver"),
    "Toorc Icefist":           ("Frostbound",   "Spellbreaker"),
    "Wyand Voidfinger":        ("Ravager",      "Spellbreaker"),
    "Maffer Dragonhand":       ("Hexweaver",    "Berserker"),
    # Act 4
    "Winged Death":            ("Cinderborn",   "Plaguebearer"),
    "The Tormentor":           ("Stormcaller",  "Marksman"),
    "Taintbreeder":            ("Plaguebearer", "Blooddrinker"),
    "Riftwraith the Cannibal": ("Hexweaver",    "Blooddrinker"),
    "Infector of Souls":       ("Cinderborn",   "Ravager"),
    "Lord De Seis":            ("Hexweaver",    "Spellbreaker"),
    "Grand Vizier of Chaos":   ("Hexweaver",    "Marksman"),
    "The Cow King":            ("Stormcaller",  "Juggernaut"),
    "The Feature Creep":       ("Cinderborn",   "Juggernaut"),   # Hephasto the Armorer
    # Act 5
    "Siege Boss":              ("Juggernaut",   "Berserker"),    # Shenk the Overseer
    "Ancient Barbarian 1":     ("Cinderborn",   "Juggernaut"),   # Talic
    "Ancient Barbarian 2":     ("Frostbound",   "Marksman"),     # Madawc
    "Ancient Barbarian 3":     ("Stormcaller",  "Berserker"),    # Korlic
    "Axe Dweller":             ("Cinderborn",   "Berserker"),
    "Bonesaw Breaker":         ("Spellbreaker", "Berserker"),
    "Dac Farren":              ("Cinderborn",   "Frostbound"),
    "Megaflow Rectifier":      ("Ravager",      "Spellbreaker"), # Eldritch the Rectifier
    "Eyeback Unleashed":       ("Ravager",      "Berserker"),
    "Threash Socket":          ("Frostbound",   "Ravager"),
    "Pindleskin":              ("Juggernaut",   "Ravager"),
    "Snapchip Shatter":        ("Frostbound",   "Blooddrinker"),
    "Anodized Elite":          ("Blooddrinker", "Marksman"),
    "Vinvear Molech":          ("Spellbreaker", "Marksman"),
    "Sharp Tooth Sayer":       ("Blooddrinker", "Spellbreaker"),
    "Magma Torquer":           ("Cinderborn",   "Stormcaller"),
    "Blaze Ripper":            ("Stormcaller",  "Blooddrinker"),
    "Frozenstein":             ("Frostbound",   "Juggernaut"),
    "Nihlathak Boss":          ("Hexweaver",    "Spellbreaker"),
    "Baal Subject 1":          ("Cinderborn",   "Ravager"),      # Colenzo
    "Baal Subject 2":          ("Plaguebearer", "Hexweaver"),    # Achmel
    "Baal Subject 3":          ("Cinderborn",   "Berserker"),    # Bartuc
    "Baal Subject 4":          ("Plaguebearer", "Spellbreaker"), # Ventar
    "Baal Subject 5":          ("Juggernaut",   "Berserker"),    # Lister
}


def _names_to_mask(names: list[str]) -> int:
    mask = 0
    for n in names:
        aid = ARCHETYPE_IDS[n]
        mask |= 1 << (aid - 1)
    return mask


def generate_unique_archetype_header() -> str:
    monstats_path = os.path.join(MOD_EXCEL, "monstats.txt")
    skills_path = os.path.join(MOD_EXCEL, "skills.txt")
    states_path = os.path.join(MOD_EXCEL, "states.txt")
    levels_path = os.path.join(MOD_EXCEL, "levels.txt")

    # Resolve MonLowerResist & MonHexweaverAura skill IDs from built skills.txt
    mon_lr_id = 458
    mon_hw_id = 459
    wither_state_id = 237
    warcry_debuff_state_id = 242
    if os.path.isfile(skills_path):
        with open(skills_path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                sk = (row.get("skill") or "").strip()
                if sk == "MonLowerResist":
                    mon_lr_id = int(row["*Id"])
                elif sk == "MonHexweaverAura":
                    mon_hw_id = int(row["*Id"])
    if os.path.isfile(states_path):
        with open(states_path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                st_nm = (row.get("state") or "").strip()
                if st_nm == "witherarmor":
                    wither_state_id = int(row["*ID"])
                elif st_nm == "bar_warcry_debuff":
                    warcry_debuff_state_id = int(row["*ID"])

    # Build per-level (normalMaxMlvl, nmMaxMlvl) cutoffs from levels.txt for 100% exact difficulty resolution
    level_cutoffs: dict[int, tuple[int, int, str]] = {}
    max_level_id = 0
    if os.path.isfile(levels_path):
        with open(levels_path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                lid_s = (row.get("Id") or "").strip()
                if not lid_s.isdigit():
                    continue
                lid = int(lid_s)
                if lid > max_level_id:
                    max_level_id = lid
                n_s = (row.get("MonLvlEx") or "").strip()
                nm_s = (row.get("MonLvlEx(N)") or "").strip()
                h_s = (row.get("MonLvlEx(H)") or "").strip()
                if n_s.isdigit() and nm_s.isdigit() and h_s.isdigit():
                    n_lvl = int(n_s) + 3
                    nm_lvl = int(nm_s) + 3
                    h_lvl = int(h_s) + 3
                    if n_lvl > 3 and nm_lvl > n_lvl and h_lvl > nm_lvl:
                        cut_n = (n_lvl + nm_lvl) // 2
                        cut_nm = (nm_lvl + h_lvl) // 2
                        level_cutoffs[lid] = (cut_n, cut_nm, (row.get("Name") or "").strip())

    # Map every hcIdx (classId) -> 11-bit permitted archetype mask + base HUD metadata (Demon/Undead + ±35% res steps)
    class_masks: dict[int, tuple[int, str]] = {}
    class_meta: dict[int, tuple[int, list[int], str]] = {}
    id_to_hcidx: dict[str, int] = {}
    max_hcidx = 0
    with open(monstats_path, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            hc_s = (row.get("*hcIdx") or "").strip()
            if not hc_s.isdigit():
                continue
            hc = int(hc_s)
            mon_id_key = (row.get("Id") or "").strip()
            if mon_id_key:
                id_to_hcidx[mon_id_key] = hc
            if hc > max_hcidx:
                max_hcidx = hc
            base_id = (row.get("BaseId") or "").strip()
            mon_id = (row.get("Id") or "").strip()
            pool = FAMILY_POOLS.get(base_id) or FAMILY_POOLS.get(mon_id)
            if pool:
                class_masks[hc] = (_names_to_mask(pool), f"{mon_id} ({base_id})")

            flags = 0
            if (row.get("demon") or "").strip() == "1":
                flags |= 1
            if (row.get("lUndead") or "").strip() == "1" or (row.get("hUndead") or "").strip() == "1":
                flags |= 2
            if (
                (row.get("npc") or "").strip() == "1"
                or (row.get("interact") or "").strip() == "1"
                or (row.get("killable") or "").strip() != "1"
                or (row.get("Align") or "").strip() == "1"
            ):
                flags |= 8  # Non-combatant (Town/Quest NPC, Hireling, Player Summon, Prop)

            steps: list[int] = []
            for col in ("ResDm", "ResMa", "ResFi", "ResLi", "ResCo", "ResPo"):
                raw_s = (row.get(col) or "").strip()
                try:
                    rv = int(raw_s) if raw_s else 5
                except ValueError:
                    rv = 5
                if col == "ResDm" and rv >= 100:
                    flags |= 4  # Incorporeal Physical Immune
                    steps.append(0)
                else:
                    # Normal baseline is 5%; every ±35% shift is ±1 step (clamped -2..+2)
                    st = round((rv - 5) / 35.0)
                    st = max(-2, min(2, st))
                    steps.append(st)
            class_meta[hc] = (flags, steps, mon_id)

    # Build SuperUnique Dual-Archetype table indexed by superuniques.txt hcIdx (0..65)
    superuniques_path = os.path.join(MOD_EXCEL, "superuniques.txt")
    su_specs: dict[int, tuple[int, int, int, str]] = {}
    max_su_idx = 0
    if os.path.isfile(superuniques_path):
        with open(superuniques_path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                hcs = (row.get("hcIdx") or "").strip()
                su_name = (row.get("Superunique") or "").strip()
                su_cls = (row.get("Class") or "").strip()
                if not hcs.isdigit() or not su_cls:
                    continue
                idx = int(hcs)
                if idx > max_su_idx:
                    max_su_idx = idx
                a1_name, a2_name = SUPERUNIQUE_ARCHETYPES.get(su_name, ("Juggernaut", "Ravager"))
                a1 = ARCHETYPE_IDS[a1_name]
                a2 = ARCHETYPE_IDS[a2_name]
                cid = id_to_hcidx.get(su_cls, 0xFFFF)
                su_specs[idx] = (a1, a2, cid, su_name)

    fallback_mask = _names_to_mask(DEFAULT_FALLBACK_POOL)

    out_path = os.path.join(REPO_ROOT, "plugins", "castalia", "src", "unique_archetype_table.h")
    lines: list[str] = [
        "#pragma once",
        "// AUTO-GENERATED by tools/mod_builder/unique_archetypes.py — DO NOT EDIT BY HAND.",
        "#include <cstdint>",
        "#include <cstddef>",
        "",
        "namespace CastaliaUnique {",
        "",
        "enum class Archetype : uint8_t {",
        "    None         = 0,",
        "    Cinderborn   = 1,",
        "    Frostbound   = 2,",
        "    Stormcaller  = 3,",
        "    Plaguebearer     = 4,",
        "    Juggernaut   = 5,",
        "    Ravager      = 6,",
        "    Hexweaver    = 7,",
        "    Blooddrinker = 8,",
        "    Spellbreaker = 9,",
        "    Berserker    = 10,",
        "    Marksman     = 11,",
        "};",
        "",
        "inline constexpr uint8_t  kArchetypeCount          = 11u;",
        "inline constexpr uint32_t kAmplifyDamageSkillId    = 66u;",
        "inline constexpr uint32_t kWitherArmorSkillId      = 460u;",
        f"inline constexpr uint32_t kWitherArmorStateId      = {wither_state_id}u;",
        f"inline constexpr uint32_t kBarWarCryDebuffStateId  = {warcry_debuff_state_id}u;",
        f"inline constexpr uint32_t kMonLowerResistSkillId   = {mon_lr_id}u;",
        f"inline constexpr uint32_t kMonHexweaverAuraSkillId = {mon_hw_id}u;",
        f"inline constexpr uint16_t kDefaultArchetypeMask    = 0x{fallback_mask:03X}u;",
        "",
        "inline const char* ArchetypeName(Archetype a) noexcept {",
        "    switch (a) {",
        '        case Archetype::Cinderborn:   return "Cinderborn";',
        '        case Archetype::Frostbound:   return "Frostbound";',
        '        case Archetype::Stormcaller:  return "Stormcaller";',
        '        case Archetype::Plaguebearer:     return "Plaguebearer";',
        '        case Archetype::Juggernaut:   return "Juggernaut";',
        '        case Archetype::Ravager:      return "Ravager";',
        '        case Archetype::Hexweaver:    return "Hexweaver";',
        '        case Archetype::Blooddrinker: return "Blooddrinker";',
        '        case Archetype::Spellbreaker: return "Spellbreaker";',
        '        case Archetype::Berserker:    return "Berserker";',
        '        case Archetype::Marksman:     return "Marksman";',
        '        default:                      return "";',
        "    }",
        "}",
        "",
        f"inline constexpr size_t kClassArchetypePoolCount = {max_hcidx + 1}u;",
        "// 10-bit permitted archetype bitmask indexed by MonStats *hcIdx (classId).",
        "// 0 means fallback to kDefaultArchetypeMask.",
        "inline constexpr uint16_t kClassArchetypePool[kClassArchetypePoolCount] = {",
    ]

    for hc in range(max_hcidx + 1):
        if hc in class_masks:
            m, label = class_masks[hc]
            lines.append(f"    0x{m:03X}u, // [{hc}] {label}")
        else:
            lines.append(f"    0x000u, // [{hc}]")

    lines.extend([
        "};",
        "",
        "struct MonsterHudMeta {",
        "    uint8_t flags;      // bit0=Demon, bit1=Undead, bit2=IncorporealPhysImmune",
        "    int8_t  resSteps[6]; // { Phys, Mag, Fire, Ltng, Cold, Pois } in -2..+2 (±35% grid)",
        "};",
        "",
        "inline constexpr MonsterHudMeta kMonsterHudMeta[kClassArchetypePoolCount] = {",
    ])
    for hc in range(max_hcidx + 1):
        if hc in class_meta:
            fl, st, mid = class_meta[hc]
            lines.append(f"    {{ {fl}u, {{ {st[0]}, {st[1]}, {st[2]}, {st[3]}, {st[4]}, {st[5]} }} }}, // [{hc}] {mid}")
        else:
            lines.append(f"    {{ 0u, {{ 0, 0, 0, 0, 0, 0 }} }}, // [{hc}]")

    lines.extend([
        "};",
        "",
        f"inline constexpr size_t kLevelDiffCutoffCount = {max_level_id + 1}u;",
        "// Per-level midpoint cutoffs { normalMaxMlvl, nmMaxMlvl } derived from levels.txt.",
        "inline constexpr uint8_t kLevelDiffCutoffs[kLevelDiffCutoffCount][2] = {",
    ])
    for lid in range(max_level_id + 1):
        if lid in level_cutoffs:
            cn, cnm, lname = level_cutoffs[lid]
            lines.append(f"    {{ {cn}u, {cnm}u }}, // [{lid}] {lname}")
        else:
            lines.append(f"    {{ 0u, 0u }}, // [{lid}]")
    lines.extend([
        "};",
        "",
        "inline uint8_t ResolveDifficulty(int32_t levelId, int32_t mlvl) noexcept {",
        "    if (levelId >= 0 && static_cast<size_t>(levelId) < kLevelDiffCutoffCount) {",
        "        const uint8_t cutN  = kLevelDiffCutoffs[levelId][0];",
        "        const uint8_t cutNm = kLevelDiffCutoffs[levelId][1];",
        "        if (cutN > 0 && cutNm > cutN) {",
        "            if (mlvl <= static_cast<int32_t>(cutN)) return 0u;",
        "            if (mlvl <= static_cast<int32_t>(cutNm)) return 1u;",
        "            return 2u;",
        "        }",
        "    }",
        "    if (mlvl <= 38) return 0u;",
        "    if (mlvl <= 68) return 1u;",
        "    return 2u;",
        "}",
        "",
        "inline uint16_t GetArchetypePoolMask(uint32_t classId) noexcept {",
        "    if (classId < kClassArchetypePoolCount && kClassArchetypePool[classId] != 0u) {",
        "        return kClassArchetypePool[classId];",
        "    }",
        "    return kDefaultArchetypeMask;",
        "}",
        "",
        "inline Archetype RollArchetypeFromSeed(uint32_t classId, uint32_t seed) noexcept {",
        "    const uint16_t mask = GetArchetypePoolMask(classId);",
        "    uint8_t choices[kArchetypeCount];",
        "    uint8_t count = 0;",
        "    for (uint8_t i = 0; i < kArchetypeCount; ++i) {",
        "        if (mask & static_cast<uint16_t>(1u << i)) {",
        "            choices[count++] = static_cast<uint8_t>(i + 1u);",
        "        }",
        "    }",
        "    if (count == 0) return Archetype::Juggernaut;",
        "    // Murmur3-style avalanche mix for uniform distribution across name seeds",
        "    uint32_t h = seed ^ (classId * 0x9E3779B9u);",
        "    h ^= h >> 16;",
        "    h *= 0x85EBCA6Bu;",
        "    h ^= h >> 13;",
        "    h *= 0xC2B2AE35u;",
        "    h ^= h >> 16;",
        "    return static_cast<Archetype>(choices[h % count]);",
        "}",
        "",
        "struct SuperUniqueSpec {",
        "    Archetype a1;",
        "    Archetype a2;",
        "    uint16_t  classId;",
        "};",
        "",
        f"inline constexpr size_t kSuperUniqueTableCount = {max_su_idx + 1}u;",
        f"inline constexpr SuperUniqueSpec kSuperUniqueTable[{max_su_idx + 1}] = {{",
    ])
    for idx in range(max_su_idx + 1):
        if idx in su_specs:
            a1, a2, cid, su_name = su_specs[idx]
            if a1 > 0 and a2 > 0 and a1 > a2:
                a1, a2 = a2, a1
            lines.append(
                f"    {{ static_cast<Archetype>({a1}u), static_cast<Archetype>({a2}u), {cid}u }}, // [{idx}] {su_name}"
            )
        else:
            lines.append(f"    {{ Archetype::None, Archetype::None, 0xFFFFu }}, // [{idx}]")
    lines.extend([
        "};",
        "",
        "} // namespace CastaliaUnique",
        "",
    ])

    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))

    # Sync archetype_balance.json -> mods/<active_mod>/d2rloader/config/castalia-archetypes.json
    import shutil
    from .common import MOD_ROOT
    src_bal = os.path.join(REPO_ROOT, "tools", "mod_builder", "archetype_balance.json")
    if os.path.isfile(src_bal):
        mod_dir = os.path.dirname(MOD_ROOT)  # .../mods/castalia-dev
        cfg_dir = os.path.join(mod_dir, "d2rloader", "config")
        os.makedirs(cfg_dir, exist_ok=True)
        shutil.copy2(src_bal, os.path.join(cfg_dir, "castalia-archetypes.json"))

    return out_path
