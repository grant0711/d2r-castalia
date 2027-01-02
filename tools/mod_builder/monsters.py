"""
monsters.py
Step 10: Monsters, Zones, Bosses, Mercenaries, Summon Equipment, Experience, Character Stats & Desecrated Zones.
Canonical design contract: docs/engine/MONSTERS_AND_BIOMES.md (enforced by tests/test_monster_invariants.py).

Generates:
  - levels.txt (Curated 5-Act rosters locked identically across N/NM/H, 1.00x/1.05x/1.10x density <= vanilla,
    curated Unique/Champ budgets +1U NM / +2U Hell, 26 Optional Exploration Dungeons)
  - monstats.txt (4 Monster Archetypes, strict ±35%/±70% 2-step 5-Act Biome Matrix, 5 Capstone Bosses,
    Quest Bosses, 5 Baal Waves, Summon buffs, -15%/-25% NM/Hell aidel, moderated Crit & Sk*lvl scaling)
  - monprop.txt (Boss & monster properties)
  - monumod.txt (Curated Champion/Unique HP & modifier constants)
  - superuniques.txt (Solo-tuned Baal Throne waves & Superuniques)
  - monequip.txt (4-Tier Custom Unique Equipment for Valkyrie, Shadow Warrior, Shadow Master)
  - difficultylevels.txt (Merc/Pet boss damage multipliers, Static Field floors, MonsterSkillBonus 0/+7/+14)
  - hireling.txt (4 Distinct Act Mercenary Identities, 9 Act 2 Auras, no curse-overwriting Barb skills)
  - experience.txt (Solo Level 1-99 ExpRatio curve)
  - charstats.txt (2 SkillsPerLevel, 2.5x LifePerLevel, 1.75x ManaPerMagic, tactical Stamina)
  - data/hd/global/excel/desecratedzones.json (Empty DesecratedZonesConfigs disabling Terror Zones & Heralds)
"""
from mod_builder.common import (
    read_excel_tsv as read_tsv,
    read_strings_json,
    upsert_string_entries,
    write_excel_tsv as write_tsv,
    update_mod_strings_json,
    write_strings_json,
)


def parse_int(val: str, default: int = 0) -> int:
    val = str(val).strip()
    if not val:
        return default
    try:
        return int(val)
    except ValueError:
        return default


def scale_int(val: str, mult: float, min_val: int = 1) -> str:
    v = str(val).strip()
    if not v:
        return ""
    try:
        n = int(v)
    except ValueError:
        return v
    if n <= 0:
        return str(n)
    return str(max(min_val, int(round(n * mult))))

# ============================================================================
# 1. LEVELS.TXT — Deterministic 3-Monster Rosters, Density & Boss Packs
# ============================================================================

# Curated rosters for Act 2 Open Desert (Zero Poison, Zero Maggots, Zero Zombies in open desert)
# and Act 5 Bloody Foothills (Classic 1.09 Enslaved + Death Mauler physical siege onslaught)
CURATED_ZONE_ROSTERS = {
    "Act 2 - Desert 1": ["sandleaper1", "pantherwoman1", "scarab1", "vulture1", "slinger1"],  # Rocky Waste
    "Act 2 - Desert 2": ["sandleaper2", "pantherwoman2", "vulture2", "slinger5"],             # Dry Hills
    "Act 2 - Desert 3": ["crownest3", "swarm1", "scarab2", "vulture2"],                       # Far Oasis (no sandmaggot1)
    "Act 2 - Desert 4": ["sandraider2", "sandleaper3", "pantherwoman3", "slinger6"],          # Lost City (no zombie5)
    "Act 2 - Valley of the Kings": ["brute4", "pantherwoman4", "scarab4", "slinger4"],        # Canyon of the Magi (no sandmaggot3)
    "Act 2 - Sewer 1 B": ["skeleton4", "sandraider1", "mummy1", "sk_archer4"],                # Sewers 2 (zombie5 reserved for Ancient Tunnels)
    "Act 5 - Siege 1": ["minion1", "deathmauler1"],                                           # Bloody Foothills (1.09 pair)
}

# Purely Optional Exploration Dungeons (26 levels.txt rows across 22 named dungeons with zero quest objectives):
# Monsters in these zones are +20% more difficult and drop from dedicated '<TC> Opt' (+30% reward probability) tables.
OPTIONAL_DUNGEON_IDS = {
    "9", "13",          # Act 1: Cave Level 1 & 2
    "14",               # Act 1: Underground Passage Level 2
    "11", "15",         # Act 1: Hole Level 1 & 2
    "12", "16",         # Act 1: Pit Level 1 & 2
    "18", "19",         # Act 1: Crypt & Mausoleum
    "55", "59",         # Act 2: Stony Tomb Level 1 & 2
    "65",               # Act 2: Ancient Tunnels
    "84",               # Act 3: Arachnid Lair
    "86", "87", "90",   # Act 3: Swampy Pit Level 1, 2 & 3
    "95", "96",         # Act 3: Disused Fane & Forgotten Reliquary (Kurast Bazaar)
    "97", "98", "99",   # Act 3: Forgotten Temple, Ruined Fane & Disused Reliquary (Upper Kurast / Causeway)
    "116",              # Act 5: Drifter Cavern
    "119",              # Act 5: Icy Cellar
    "125", "126", "127" # Act 5: Abaddon, Pit of Acheron & Infernal Pit
}

# Minor same-family swaps in Non-Optional zones to free 8 monster IDs exclusively for Optional Dungeons
NON_OPT_ZONE_MONSTER_SWAPS = {
    "4":  {"zombie2": "zombie1"},             # Stony Field -> free zombie2 for Cave 1/2, Crypt, Mausoleum
    "17": {"zombie2": "zombie1"},             # Burial Grounds -> free zombie2
    "77": {"zombie4": "zombie3"},             # Great Marsh -> free zombie4 for Swampy Pit 2
    "6":  {"brute2": "brute1"},               # Black Marsh -> free brute2 for Hole 1/2
    "94": {"brute5": "brute4"},               # Ruined Temple -> free brute5 for Disused Fane / Forgotten Reliquary
    "5":  {"corruptrogue2": "corruptrogue1"}, # Dark Wood -> free corruptrogue2 for Underground Passage 2
    "10": {"corruptrogue2": "corruptrogue1"}, # Underground Passage 1 -> free corruptrogue2
    "7":  {"corruptrogue3": "corruptrogue4"}, # Tamoe Highland -> free corruptrogue3 for Pit 1/2
    "26": {"corruptrogue3": "corruptrogue4"}, # Monastery Gate -> free corruptrogue3
    "45": {"mummy3": "mummy2"},               # Valley of Snakes -> free mummy3 for Ancient Tunnels
    "58": {"mummy3": "mummy2"},               # Claw Viper Temple 1 -> free mummy3
    "61": {"mummy3": "mummy2"},               # Claw Viper Temple 2 -> free mummy3
}

# 30 shared zone monsters remapped in OPTIONAL_DUNGEON_IDS to unused same-BaseId vanilla rows in monstats.txt
OPT_MONSTER_REMAP = {
    "arach3": "arach2",
    "arach4": "arach6",
    "arach5": "arach7",
    "batdemon2": "batdemon6",
    "bighead3": "bighead6",
    "bloodlord2": "bloodlord4",
    "bonefetish4": "bonefetish6",
    "bonefetish5": "bonefetish7",
    "corruptrogue5": "corruptrogue6",
    "cr_archer1": "cr_archer6",
    "cr_archer2": "cr_archer7",
    "cr_archer3": "cr_archer8",
    "fallen2": "fallen5",
    "fallen3": "fallen6",
    "imp4": "imp6",
    "mosquito2": "mosquito3",
    "mummy4": "mummy6",
    "overseer3": "overseer5",
    "reanimatedhorde3": "reanimatedhorde6",
    "sandmaggot4": "sandmaggot3",
    "sandraider3": "sandraider5",
    "scarab1": "scarab6",
    "sk_archer1": "sk_archer6",
    "skeleton1": "skeleton6",
    "skmage_ltng4": "skmage_ltng5",
    "skmage_pois3": "skmage_pois5",
    "snowyeti4": "snowyeti3",
    "succubus3": "succubus6",
    "vampire2": "vampire6",
    "willowisp1": "willowisp2",
}

OPT_SUB_MONSTER_REMAP = {
    "minion3": "minion9",
    "minion4": "minion10",
    "maggotegg4": "maggotegg3",
    "maggotbaby4": "maggotbaby3",
    "frozenhorror1": "frozenhorror5",
}

OPT_FULL_MONSTER_REMAP = {**OPT_MONSTER_REMAP, **OPT_SUB_MONSTER_REMAP}
OPT_DST_TO_SRC = {dst: src for src, dst in OPT_FULL_MONSTER_REMAP.items()}

OPTIONAL_DUNGEON_MONSTER_IDS = {
    # 13 already-exclusive Optional Dungeon monster IDs
    "batdemon4", "bloodlord3", "bloodlord6", "clawviper5", "cr_archer5", "imp2", "overseer4",
    "scarab5", "skeleton3", "skeleton5", "skmage_ltng3", "snowyeti1", "succubus2",
    # 8 freed monster IDs made exclusive to Optional Dungeons
    "zombie2", "zombie4", "zombie5", "brute2", "brute5", "corruptrogue2", "corruptrogue3", "mummy3",
    # 35 remapped Optional Dungeon monster/minion/spawn/superunique IDs
    *OPT_FULL_MONSTER_REMAP.values(),
}

# Act 1 Normal Curated Expedition Levels Matrix:
# Curated zone rosters (mon1..N copied to umon1..N for 100% vanilla Unique/Champion behavior),
# zone density multiplier (strictly <= 1.0x vanilla), and (MonUMin, MonUMax) elite count budget.
# Note: Treasure floors (Cave 2, UP 2, Hole 2, Pit 2, Mausoleum) have a .ds1 Sparkly Chest room
# that natively spawns 1 Unique/Champion pack, so MonUMin=0/MonUMax=0 keeps them at 1 pack total.
# zone_id -> (normal_density_mult, [roster_mons], (u_min, u_max))
ACT1_NORMAL_LEVEL_MATRIX = {
    "2":  (0.65, ["zombie1", "fallen1"], (0, 0)),                           # Blood Moor (Breather)
    "8":  (0.75, ["zombie1", "brute1", "fallenshaman1"], (0, 0)),           # Den of Evil (Corpsefire)
    "3":  (0.70, ["corruptrogue1", "quillrat1", "fallenshaman1"], (0, 0)),  # Cold Plains (Bishibosh)
    "17": (0.70, ["skeleton1", "zombie1"], (0, 0)),                         # Burial Grounds (Blood Raven — pure undead)
    "9":  (0.85, ["zombie2", "brute2", "cr_archer6"], (0, 0)),              # Cave 1 (Opt, Coldcrow)
    "13": (0.90, ["zombie2", "brute2", "cr_archer6"], (0, 0)),              # Cave 2 (Opt Vault, .ds1 chest pack)
    "18": (0.95, ["skeleton6", "zombie2"], (0, 0)),                         # Crypt (Opt, Bonebreaker)
    "19": (0.95, ["skeleton6", "zombie2"], (0, 0)),                         # Mausoleum (Opt Vault, .ds1 chest pack)
    "4":  (0.55, ["skeleton1", "foulcrow1", "cr_archer1"], (1, 1)),         # Stony Field (Rakanishu + 1 Elite; 0.55x balances dual swarmers)
    "10": (0.75, ["skeleton1", "goatman1", "cr_archer1"], (1, 1)),          # Underground Passage 1 (1 Elite)
    "14": (0.85, ["skeleton6", "corruptrogue2", "cr_archer6"], (0, 0)),     # Underground Passage 2 (Opt Vault, .ds1 chest pack)
    "5":  (0.80, ["quillrat2", "goatman2", "sk_archer1"], (1, 1)),          # Dark Wood (Treehead + 1 Elite)
    "38": (0.95, ["fallenshaman2", "goatman2", "sk_archer1"], (2, 2)),      # Tristram (Griswold + 2 Elites)
    "6":  (0.60, ["foulcrow2", "goatman3", "brute6"], (1, 1)),              # Black Marsh (1 Elite; brute6 Yeti clone so Treehead WoodFist's brute3 stays vanilla)
    "11": (0.85, ["fallen6", "brute2", "cr_archer7"], (1, 1)),              # Hole 1 (Opt, 1 Elite)
    "15": (0.90, ["fallen6", "brute2", "cr_archer7"], (1, 1)),              # Hole 2 (Opt Vault, 1 roaming + 1 .ds1 chest)
    "21": (0.90, ["fallen3", "goatman3", "wraith1"], (0, 0)),               # Tower Cellar 1 (Immune Wraiths)
    "22": (0.90, ["fallen3", "goatman3", "wraith1"], (0, 0)),               # Tower Cellar 2
    "23": (0.90, ["fallen3", "goatman3", "wraith1"], (1, 1)),               # Tower Cellar 3 (1 Elite)
    "24": (0.90, ["fallen3", "goatman3", "wraith1"], (1, 1)),               # Tower Cellar 4 (1 Elite)
    "25": (0.90, ["fallen3", "goatman3", "wraith1"], (0, 0)),               # Tower Cellar 5 (Countess)
    "7":  (0.80, ["corruptrogue4", "cr_archer1", "skmage_fire1"], (1, 1)),  # Tamoe Highland (1 Elite; restores iconic vanilla Skeleton Mages)
    "12": (0.90, ["fallen6", "corruptrogue3", "cr_archer8"], (1, 1)),       # Pit 1 (Opt, 1 Elite)
    "16": (0.95, ["fallen6", "corruptrogue3", "cr_archer8"], (1, 1)),       # Pit 2 (Opt Vault, 1 roaming + 1 .ds1 chest)
    "26": (0.75, ["goatman5", "sk_archer3", "corruptrogue4"], (0, 0)),      # Monastery Gate (Natural Breather)
    "27": (0.75, ["goatman5", "sk_archer3", "corruptrogue4"], (0, 0)),      # Outer Cloister (Natural Breather)
    "28": (0.90, ["goatman5", "sk_archer3", "skmage_fire2"], (1, 1)),       # Barracks (The Smith + 1 Elite)
    "29": (0.90, ["goatman5", "sk_archer3", "wraith2"], (1, 1)),            # Jail 1 (1 Elite)
    "30": (0.90, ["goatman5", "sk_archer3", "wraith2"], (0, 0)),            # Jail 2 (Pitspawn)
    "31": (0.90, ["goatman5", "sk_archer3", "wraith2"], (1, 1)),            # Jail 3 (1 Elite)
    "32": (0.80, ["zombie3", "bighead1", "wraith2"], (0, 0)),               # Inner Cloister (Natural Breather)
    "33": (0.80, ["zombie3", "bighead1", "wraith2"], (0, 0)),               # Cathedral (Bone Ash)
    "34": (0.95, ["zombie3", "bighead1", "fallenshaman4"], (1, 1)),         # Catacombs 1 (1 Elite)
    "35": (0.95, ["zombie3", "bighead1", "fallenshaman4"], (1, 1)),         # Catacombs 2 (1 Elite)
    "36": (0.95, ["zombie3", "bighead1", "vampire5"], (1, 1)),              # Catacombs 3 (1 Elite)
    "37": (0.95, ["zombie3", "bighead1"], (0, 0)),                          # Catacombs 4 (Andariel — vanilla Ghoul/Dark One anteroom)
}

# Act 2 Normal Curated Expedition Levels Matrix:
# Format: zone_id -> (normal_density_mult, [mon1..monN], (MonUMin, MonUMax), normal_aLv)
# Design goals:
# - Rocky Waste (41) & Dry Hills (42) are the breathable Act 2 desert openers.
# - Sewers (47-49) are a punchier, rewarding "optional-feeling" side quest right out of town.
# - Optional vaults (Stony Tomb 55/59, Ancient Tunnels 65) spike +1..2 aLv above their parent zones.
# - Smooth monotonic aLv ramp (14 -> 22) fixing vanilla's inverted Palace/Arcane/Canyon levels.
ACT2_NORMAL_LEVEL_MATRIX = {
    # Desert Openers (Breathers)
    "41": (0.45, ["sandleaper1", "pantherwoman1"], (1, 1), 14),                               # Rocky Waste (Act 2 Breather)
    "42": (0.50, ["sandleaper2", "pantherwoman2", "slinger5"], (1, 1), 15),                   # Dry Hills (Gentle Ramp)
    # Sewers (Punchier High-Reward Side Quest)
    "47": (0.65, ["skeleton4", "mummy1", "sk_archer4"], (1, 1), 15),                          # Sewers Level 1
    "48": (0.70, ["skeleton4", "sandraider1", "sk_archer4"], (1, 1), 16),                     # Sewers Level 2
    "49": (0.70, ["skeleton4", "mummy1", "skmage_fire3"], (1, 1), 16),                        # Sewers Level 3 (Radament)
    # Optional Vault 1: Stony Tomb
    "55": (0.55, ["skeleton5", "scarab6", "skmage_ltng3"], (1, 1), 16),                       # Stony Tomb Level 1 (OPT)
    "59": (0.60, ["skeleton5", "scarab6", "skmage_pois5"], (1, 2), 17),                       # Stony Tomb Level 2 (OPT + Creeping Feature)
    # Halls of the Dead
    "56": (0.50, ["mummy2", "unraveler1", "batdemon1"], (1, 1), 15),                          # Halls of the Dead Level 1
    "57": (0.52, ["mummy2", "unraveler1", "slinger2"], (1, 1), 16),                           # Halls of the Dead Level 2
    "60": (0.55, ["mummy2", "unraveler1", "slinger2"], (1, 1), 16),                           # Halls of the Dead Level 3 (Bloodwitch)
    # Far Oasis & Maggot Lair (Maggot Lair: non-swarmer, sparse corridors — no Locust swarms clogging 1-tile tunnels)
    "43": (0.65, ["scarab2", "swarm1", "vulture2"], (1, 1), 16),                              # Far Oasis (Beetleburst)
    "62": (0.45, ["scarab2", "sandmaggot1"], (1, 1), 17),                                     # Maggot Lair Level 1 (Sparse, No Swarm)
    "63": (0.48, ["scarab3", "sandmaggot1"], (1, 1), 17),                                     # Maggot Lair Level 2 (Sparse, No Swarm)
    "64": (0.50, ["scarab3", "sandmaggot2"], (1, 1), 18),                                     # Maggot Lair Level 3 (Coldworm)
    # Lost City, Ancient Tunnels (OPT), Valley of Snakes & Claw Viper Temple
    "44": (0.55, ["sandraider2", "sandleaper3", "slinger6"], (1, 1), 17),                     # Lost City (Dark Elder)
    "65": (0.75, ["zombie5", "sandraider5", "skmage_ltng5"], (1, 2), 19),                     # Ancient Tunnels (OPT)
    "45": (0.65, ["clawviper2", "mummy2", "unraveler2"], (1, 1), 18),                         # Valley of Snakes
    "58": (0.60, ["clawviper2", "mummy2", "unraveler2"], (1, 1), 18),                         # Claw Viper Temple Level 1
    "61": (0.62, ["clawviper3", "mummy2", "unraveler2"], (1, 1), 19),                         # Claw Viper Temple Level 2 (Fangskin)
    # Harem, Palace Cellars & Arcane Sanctuary
    "51": (0.50, ["sandraider3", "blunderbore1", "sk_archer5"], (1, 1), 18),                  # Harem Level 2
    "52": (0.55, ["sandraider3", "blunderbore1", "skmage_fire4"], (1, 1), 19),                # Palace Cellar Level 1
    "53": (0.55, ["sandraider3", "blunderbore1", "skmage_pois4"], (1, 1), 19),                # Palace Cellar Level 2
    "54": (0.58, ["sandraider3", "blunderbore1", "skmage_ltng4"], (1, 1), 19),                # Palace Cellar Level 3 (Fire Eye)
    "74": (0.60, ["goatman4", "wraith3", "vampire1"], (1, 1), 20),                            # Arcane Sanctuary (Summoner)
    # Canyon of the Magi, Tal Rasha's Tombs & Duriel's Lair
    "46": (0.65, ["brute4", "scarab4", "slinger4"], (1, 2), 20),                              # Canyon of the Magi
    "66": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 1
    "67": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 2
    "68": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 3
    "69": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 4
    "70": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 5
    "71": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 6
    "72": (0.60, ["scarab4", "blunderbore2", "unraveler3"], (1, 2), 21),                      # Tal Rasha's Tomb 7
    "73": (0.50, ["scarab4", "blunderbore2", "unraveler3"], (0, 0), 22),                      # Duriel's Lair (Duriel)
}

# Act 3 Normal Curated Expedition Levels Matrix:
# Format: zone_id -> (normal_density_mult, [mon1..monN], (MonUMin, MonUMax), normal_aLv)
# Design goals:
# - Spider Forest (76) is the Act 3 breather (NumMon=2, Thorn Hulks deferred to Spider Cavern/Great Marsh).
# - Great Marsh & Swampy Pit use MonChainLightning + 1-2 Gloam packs (spooky without 3x Sorc-buff one-shots).
# - Optional Kurast Temples (95-99) and Spider Cave (84) / Swampy Pit (86-87) spike with +1..2 aLv & 2U elites.
# - Restores 1U-2U elites across all Act 3 dungeons and Travincal.
ACT3_NORMAL_LEVEL_MATRIX = {
    # Jungle Openers & Spider Caves
    "76": (0.50, ["baboon3", "mosquito1"], (1, 1), 21),                                       # Spider Forest (Breather, No Thorn Hulks)
    "84": (0.55, ["arach2", "arach6", "batdemon6"], (1, 2), 22),                              # Spider Cave (OPT)
    "85": (0.55, ["arach3", "arach4", "batdemon2"], (1, 1), 22),                              # Spider Cavern (Sszark — spiders & cave bats only)
    # Great Marsh & Swampy Pit (OPT)
    "77": (0.55, ["frogdemon1", "thornhulk2", "willowisp1"], (1, 1), 22),                     # Great Marsh
    "86": (0.55, ["mummy6", "bonefetish6", "willowisp2"], (1, 1), 23),                        # Swampy Pit Level 1 (OPT)
    "87": (0.60, ["bonefetish6", "batdemon6", "willowisp2"], (1, 2), 23),                     # Swampy Pit Level 2 (OPT)
    # Flayer Jungle & Flayer Dungeon
    "78": (0.70, ["fetish3", "fetishblow3", "fetishshaman3"], (1, 1), 22),                    # Flayer Jungle
    "88": (0.65, ["fetish3", "fetishshaman3", "bonefetish3"], (1, 1), 23),                    # Flayer Dungeon Level 1
    "89": (0.65, ["fetish3", "fetishshaman3", "bonefetish3"], (1, 1), 23),                    # Flayer Dungeon Level 2
    "91": (0.60, ["fetish3", "fetishshaman3", "wraith5"], (1, 1), 24),                        # Flayer Dungeon Level 3 (Endugu)
    # Kurast City & Sewers
    "79": (0.55, ["zealot1", "baboon4", "vulture3"], (1, 1), 23),                             # Lower Kurast
    "80": (0.55, ["zealot2", "thornhulk4", "swarm4"], (1, 1), 23),                            # Kurast Bazaar (uses thornhulk4 so Stormtree's thornhulk3 keeps vanilla minions)
    "92": (0.60, ["mummy4", "mosquito2", "batdemon3"], (1, 1), 24),                           # Kurast Sewers Level 1
    "93": (0.60, ["mummy4", "unraveler4", "mosquito4"], (1, 2), 25),                          # Kurast Sewers Level 2
    # Kurast Temples (94 Required Sarina; 95-99 Optional 2U Vaults)
    "94": (0.55, ["corruptrogue5", "brute4", "arach5"], (1, 1), 24),                          # Ruined Temple (Sarina)
    "95": (0.60, ["corruptrogue6", "brute5", "arach7"], (2, 2), 25),                          # Disused Fane (OPT)
    "96": (0.60, ["corruptrogue6", "brute5", "arach7"], (2, 2), 25),                          # Forgotten Reliquary (OPT)
    "81": (0.60, ["zealot3", "cantor2", "vulture4"], (1, 1), 24),                             # Upper Kurast
    "82": (0.60, ["zealot3", "cantor3", "sandraider4"], (1, 1), 25),                          # Kurast Causeway
    "97": (0.60, ["clawviper5", "scarab5", "vampire6"], (2, 2), 26),                          # Forgotten Temple (OPT)
    "98": (0.60, ["clawviper5", "scarab5", "vampire6"], (2, 2), 26),                          # Ruined Fane (OPT)
    "99": (0.60, ["clawviper5", "scarab5", "vampire6"], (2, 2), 26),                          # Disused Reliquary (OPT)
    # Travincal & Durance of Hate
    "83": (0.60, ["zealot3", "cantor3", "vampire2"], (1, 1), 25),                             # Travincal (Council)
    "100": (0.55, ["bonefetish5", "blunderbore3", "vampire3"], (1, 2), 26),                   # Durance of Hate Level 1
    "101": (0.55, ["bonefetish5", "blunderbore3", "vampire3"], (1, 2), 26),                   # Durance of Hate Level 2
    "102": (0.50, ["vampire4", "blunderbore3"], (1, 1), 27),                                  # Durance of Hate Level 3 (Mephisto)
}

# Act 4 Normal Curated Expedition Levels Matrix (Hellfire & Brimstone):
# - Outer Steppes (104) is the Act 4 breather (NumMon=2, no Gloams/Finger Mages).
# - Plains of Despair (105) introduces Gloams (willowisp3) alongside Doom Knights & Regurgitators.
# - City (106) -> River (107) -> Chaos Sanctuary (108) ramp cleanly to 1-2U elites.
ACT4_NORMAL_LEVEL_MATRIX = {
    "104": (0.40, ["vilemother1", "doomknight1"], (1, 1), 26),                                # Outer Steppes (Act 4 Breather)
    "105": (0.45, ["regurgitator1", "doomknight1", "willowisp3"], (1, 1), 27),                # Plains of Despair (Izual)
    "106": (0.50, ["bighead5", "doomknight2", "fingermage2"], (1, 1), 28),                    # City of the Damned
    "107": (0.55, ["vilemother3", "blunderbore4", "doomknight2"], (1, 2), 28),                # River of Flame (Hephasto)
    "108": (0.60, ["fingermage3", "doomknight3", "megademon3"], (1, 2), 29),                  # Chaos Sanctuary (Diablo)
}

# Act 5 Normal Curated Expedition Levels Matrix (Frozen Highlands, Ice Caves & Worldstone):
# - Bloody Foothills (110) is the Act 5 breather (NumMon=2).
# - Restores 1-2U elites across Halls (122-124) and Worldstone Keep / Throne (128-131).
# - Optional side vaults (Drifter Cavern 116, Icy Cellar 119, Abaddon/Acheron/Infernal Pit 125-127)
#   spike with +2 aLv and guaranteed 2U elites.
ACT5_NORMAL_LEVEL_MATRIX = {
    # Siege Foothills & Highlands
    "110": (0.40, ["minion1", "deathmauler1"], (1, 1), 29),                                   # Bloody Foothills (Act 5 Breather)
    "111": (0.50, ["minion1", "imp1", "siegebeast2"], (1, 1), 30),                            # Frigid Highlands (Eldritch)
    "112": (0.50, ["minion2", "siegebeast2", "overseer2"], (1, 1), 31),                       # Arreat Plateau
    # Ice Caves & Optional Vaults
    "113": (0.55, ["reanimatedhorde1", "frozenhorror1", "succubus3"], (1, 1), 32),            # Crystalline Passage
    "114": (0.55, ["reanimatedhorde1", "frozenhorror1", "succubus5"], (1, 2), 33),            # Frozen River (Anya)
    "115": (0.55, ["snowyeti2", "frozenhorror2", "deathmauler3"], (1, 1), 33),                # Glacial Trail
    "116": (0.60, ["snowyeti1", "succubus2", "bloodlord6"], (2, 2), 35),                      # Drifter Cavern (OPT 2U)
    "117": (0.55, ["siegebeast2", "imp4"], (2, 2), 34),                                       # Frozen Tundra (2U N -> 3U NM -> 4U H Crush Beast ambush)
    "118": (0.55, ["frozenhorror3", "deathmauler3", "bloodlord1"], (1, 2), 35),               # Ancients' Way
    "119": (0.60, ["snowyeti3", "succubus6", "reanimatedhorde6"], (2, 2), 37),                # Icy Cellar (OPT 2U)
    # Nihlathak's Halls
    "122": (0.55, ["reanimatedhorde3", "bloodlord2", "putriddefiler1"], (1, 1), 36),          # Halls of Anguish
    "123": (0.55, ["reanimatedhorde4", "bloodlord2", "putriddefiler2"], (1, 2), 37),          # Halls of Pain
    "124": (0.55, ["reanimatedhorde4", "bloodlord2", "succubus4"], (1, 2), 38),               # Halls of Vaught (Nihlathak)
    # Optional Hell Portals
    "125": (0.60, ["bloodlord3", "imp2"], (2, 2), 35),                                        # Abaddon (OPT 2U)
    "126": (0.60, ["bloodlord4", "overseer5"], (2, 2), 36),                                   # Pit of Acheron (OPT 2U)
    "127": (0.60, ["imp6", "overseer4"], (2, 2), 38),                                         # Infernal Pit (OPT 2U)
    # Worldstone Keep & Throne
    "128": (0.60, ["reanimatedhorde5", "bloodlord5", "succubuswitch2"], (1, 2), 39),          # Worldstone Keep Level 1
    "129": (0.60, ["reanimatedhorde5", "bloodlord5", "putriddefiler3"], (1, 2), 40),          # Worldstone Keep Level 2
    "130": (0.60, ["bloodlord7", "succubuswitch2", "putriddefiler4"], (1, 2), 41),            # Worldstone Keep Level 3
    "131": (0.60, ["bloodlord7", "succubuswitch3", "willowisp4"], (1, 2), 42),                # Throne of Destruction
}

# Stationary nest/spawner -> mobile counterpart for umon1..3 (since nests can't spawn as Uniques)
UMON_REPLACEMENTS = {
    "crownest1": "foulcrow1",
    "crownest2": "foulcrow2",
    "crownest3": "foulcrow3",
    "crownest4": "foulcrow4",
    "suckernest1": "mosquito1",
    "suckernest2": "mosquito2",
    "suckernest3": "mosquito3",
    "suckernest4": "mosquito4",
    "sarcophagus": "mummy2",
    "evilhut": "imp1",
    "minionspawner1": "minion1",
    "minionspawner2": "minion2",
    "minionspawner3": "minion3",
    "minionspawner4": "minion4",
    "minionspawner5": "minion5",
    "minionspawner6": "minion6",
    "minionspawner7": "minion7",
    "minionspawner8": "minion8",
}

FIXED_SKIP_ZONE_IDS = {"0", "1", "40", "75", "103", "109", "120", "133", "134", "135", "136"}

# 4-Tier Zone Density Matrix (Strictly <= 1.0x Vanilla MonDen)
# Tier 1 (1.00x Vanilla): High-density swarm jungles, bug tunnels & siege battlefields
ZONE_DENSITY_TIER_1_SWARM = {
    # Act 1
    "Act 1 - Wilderness 3",         # Stony Field
    "Act 1 - Cave 3",               # Underground Passage Level 1
    "Act 1 - Cave 3 Treasure",      # Underground Passage Level 2
    "Act 1 - Cave 5",               # Pit Level 1
    "Act 1 - Cave 5 Treasure",      # Pit Level 2
    # Act 2
    "Act 2 - Desert 3",             # Far Oasis
    # (Maggot Lair 1-3 intentionally excluded from Tier 1 Swarm -> Tier 4 Sparse 0.50x for tight 1-tile corridors)
    # Act 3
    "Act 3 - Jungle 1",             # Spider Forest
    "Act 3 - Jungle 2",             # Great Marsh
    "Act 3 - Jungle 3",             # Flayer Jungle
    "Act 3 - Spider 1",             # Arachnid Lair
    "Act 3 - Spider 2",             # Spider Cavern
    "Act 3 - Dungeon 1 A",          # Swampy Pit Level 1
    "Act 3 - Dungeon 1 B",          # Swampy Pit Level 2
    "Act 3 - Dungeon 1 Treasure",   # Swampy Pit Level 3
    "Act 3 - Dungeon 2 A",          # Flayer Dungeon Level 1
    "Act 3 - Dungeon 2 B",          # Flayer Dungeon Level 2
    "Act 3 - Dungeon 2 Treasure",   # Flayer Dungeon Level 3
    # Act 5
    "Act 5 - Siege 1",              # Bloody Foothills
    "Act 5 - Barricade 1",          # Frigid Highlands
    "Act 5 - Barricade 2",          # Arreat Plateau
}

# Tier 2 (0.75x Vanilla): Standard tactical wilderness, barracks, deserts, Kurast & WSK
ZONE_DENSITY_TIER_2_TACTICAL = {
    # Act 1
    "Act 1 - Wilderness 1",         # Blood Moor
    "Act 1 - Wilderness 4",         # Dark Wood
    "Act 1 - Wilderness 5",         # Black Marsh
    "Act 1 - Wilderness 6",         # Tamoe Highland
    "Act 1 - Barracks",             # Barracks
    "Act 1 - Jail 1",               # Jail Level 1
    "Act 1 - Jail 2",               # Jail Level 2
    "Act 1 - Jail 3",               # Jail Level 3
    "Act 1 - Catacombs 1",          # Catacombs Level 1
    "Act 1 - Catacombs 2",          # Catacombs Level 2
    "Act 1 - Catacombs 3",          # Catacombs Level 3
    "Act 1 - Tristram",             # Tristram
    # Act 2
    "Act 2 - Desert 1",             # Rocky Waste
    "Act 2 - Desert 2",             # Dry Hills
    "Act 2 - Desert 4",             # Lost City
    "Act 2 - Desert 5",             # Valley of Snakes
    "Act 2 - Valley of the Kings",  # Canyon of the Magi
    "Act 2 - Arcane",               # Arcane Sanctuary
    # Act 3
    "Act 3 - Kurast 1",             # Lower Kurast
    "Act 3 - Kurast 2",             # Kurast Bazaar
    "Act 3 - Kurast 3",             # Upper Kurast
    "Act 3 - Kurast 4",             # Kurast Causeway
    "Act 3 - Travincal",            # Travincal
    # Act 4
    "Act 4 - Mesa 1",               # Outer Steppes
    "Act 4 - Mesa 3",               # City of the Damned
    "Act 4 - Lava 1",               # River of Flame
    # Act 5
    "Act 5 - Barricade Snow",       # Frozen Tundra
    "Act 5 - Ice Cave 1",           # Crystalline Passage
    "Act 5 - Ice Cave 1A",          # Frozen River
    "Act 5 - Ice Cave 2",           # Glacial Trail
    "Act 5 - Ice Cave 3",           # The Ancients' Way
    "Act 5 - Baal Temple 1",        # Worldstone Keep Level 1
    "Act 5 - Baal Temple 2",        # Worldstone Keep Level 2
    "Act 5 - Baal Temple 3",        # Worldstone Keep Level 3
    "Act 5 - Throne Room",          # Throne of Destruction
}

# Tier 3 (0.66x Vanilla): Dense tomb chambers, cellars & viper temples
ZONE_DENSITY_TIER_3_TOMB = {
    # Act 1
    "Act 1 - Crypt 3 A",            # Tower Cellar Level 1
    "Act 1 - Crypt 3 B",            # Tower Cellar Level 2
    "Act 1 - Crypt 3 C",            # Tower Cellar Level 3
    "Act 1 - Crypt 3 D",            # Tower Cellar Level 4
    "Act 1 - Crypt 3 E",            # Tower Cellar Level 5
    # Act 2
    "Act 2 - Corrupt Harem 1",      # Harem Level 2
    "Act 2 - Basement 1",           # Palace Cellar Level 1
    "Act 2 - Basement 2",           # Palace Cellar Level 2
    "Act 2 - Basement 3",           # Palace Cellar Level 3
    "Act 2 - Tomb 1 A",             # Stony Tomb Level 1
    "Act 2 - Tomb 1 Treasure",      # Stony Tomb Level 2
    "Act 2 - Tomb 2 A",             # Halls of the Dead Level 1
    "Act 2 - Tomb 2 B",             # Halls of the Dead Level 2
    "Act 2 - Tomb 2 Treasure",      # Halls of the Dead Level 3
    "Act 2 - Tomb 3 A",             # Claw Viper Temple Level 1
    "Act 2 - Tomb 3 Treasure",      # Claw Viper Temple Level 2
    "Act 2 - Tomb Tal 1",           # Tal Rasha's Tomb 1
    "Act 2 - Tomb Tal 2",           # Tal Rasha's Tomb 2
    "Act 2 - Tomb Tal 3",           # Tal Rasha's Tomb 3
    "Act 2 - Tomb Tal 4",           # Tal Rasha's Tomb 4
    "Act 2 - Tomb Tal 5",           # Tal Rasha's Tomb 5
    "Act 2 - Tomb Tal 6",           # Tal Rasha's Tomb 6
    "Act 2 - Tomb Tal 7",           # Tal Rasha's Tomb 7
    # Act 3
    "Act 3 - Sewer 1",              # Kurast Sewers Level 1
    "Act 3 - Sewer 2",              # Kurast Sewers Level 2
}


def get_zone_density_multiplier(zone_name: str) -> float:
    if zone_name in ZONE_DENSITY_TIER_1_SWARM:
        return 1.00
    if zone_name in ZONE_DENSITY_TIER_2_TACTICAL:
        return 0.75
    if zone_name in ZONE_DENSITY_TIER_3_TOMB:
        return 0.66
    # Tier 4 (0.50x Vanilla): Sparse Dread / Juggernaut zones (Mausoleum, Crypt, Cold Plains,
    # Durance of Hate, Kurast Temples, Chaos Sanctuary, Nihlathak Halls, Abaddon/Acheron/Infernal Pit, etc.)
    return 0.50


def build_levels(cfg: dict) -> str:
    headers, rows = read_tsv("levels.txt")
    for row in rows:
        name = row.get("Name", "")
        zid = row.get("Id", "")
        if not name or name == "Expansion" or zid in FIXED_SKIP_ZONE_IDS:
            continue

        van_md_n = parse_int(row.get("MonDen", ""))
        van_md_nm = parse_int(row.get("MonDen(N)", ""))
        van_md_h = parse_int(row.get("MonDen(H)", ""))

        # Strictly 1 Random Unique Boss Pack per combat zone (including preset floors & Bloody Foothills)
        for u_col in ("MonUMin", "MonUMax", "MonUMin(N)", "MonUMax(N)", "MonUMin(H)", "MonUMax(H)"):
            if parse_int(row.get(u_col, "")) > 0 or name == "Act 5 - Siege 1":
                row[u_col] = "1"

        monden_n = parse_int(row.get("MonDen(N)", ""))
        if monden_n <= 0 and not row.get("mon1", "").strip():
            continue

        tier_mult = get_zone_density_multiplier(name)

        # Special handling for Moo Moo Farm (keep 1 monster: hellbovine, Tier 4 0.50x density)
        if name == "Act 1 - Moo Moo Farm":
            row["NumMon"] = "1"
            for d_col in ("MonDen", "MonDen(N)", "MonDen(H)"):
                val = parse_int(row.get(d_col, ""))
                if val > 0:
                    row[d_col] = str(max(1, int(round(val * tier_mult))))
            for u_col in ("MonUMin", "MonUMax", "MonUMin(N)", "MonUMax(N)", "MonUMin(H)", "MonUMax(H)"):
                if parse_int(row.get(u_col, "")) > 0:
                    row[u_col] = "1"
            continue

        # 1. Zone Monster Rosters:
        #    - Act 2 Open Desert: Curated zero-poison / zero-maggot / zero-zombie desert rosters
        #    - Act 5: Remove all Nightmare/Hell "Guest" monsters so Act 5 spawns the exact same
        #      native Act 5 monsters across Normal, Nightmare, and Hell
        #    - All other Act 1-4 zones: Preserve full vanilla monster rosters (mon, nmon, umon, NumMon)
        if name in CURATED_ZONE_ROSTERS:
            roster = list(CURATED_ZONE_ROSTERS[name])
            orig_num = parse_int(row.get("NumMon", "3"), 3)
            row["NumMon"] = str(min(orig_num, len(roster)))
            for i in range(1, 26):
                if i <= len(roster):
                    m = roster[i - 1]
                    row[f"mon{i}"] = m
                    row[f"nmon{i}"] = m
                    row[f"umon{i}"] = UMON_REPLACEMENTS.get(m, m)
                else:
                    row[f"mon{i}"] = ""
                    row[f"nmon{i}"] = ""
                    row[f"umon{i}"] = ""
        elif name.startswith("Act 5 -"):
            # Strip Act 1 guest monsters from Bloody Foothills (Act 5 - Siege 1) and sync mon -> nmon/umon
            act5_guest_exclude = {"sk_archer6", "quillrat6", "bighead6"}
            seen = []
            for i in range(1, 26):
                m = row.get(f"mon{i}", "").strip()
                if m and m not in act5_guest_exclude and m not in seen:
                    seen.append(m)
            if seen:
                orig_num = parse_int(row.get("NumMon", "3"), 3)
                row["NumMon"] = str(min(orig_num, len(seen)))
                for i in range(1, 26):
                    if i <= len(seen):
                        m = seen[i - 1]
                        row[f"mon{i}"] = m
                        row[f"nmon{i}"] = m
                        row[f"umon{i}"] = UMON_REPLACEMENTS.get(m, m)
                    else:
                        row[f"mon{i}"] = ""
                        row[f"nmon{i}"] = ""
                        row[f"umon{i}"] = ""

        # 2. Scale Monster Density by 4-Tier Matrix (1.00x / 0.75x / 0.66x / 0.50x, never exceeding vanilla)
        #    For Bloody Foothills (Act 5 - Siege 1), also enable its 650 Tier 1 Swarm density in Normal
        for d_col in ("MonDen", "MonDen(N)", "MonDen(H)"):
            val = parse_int(row.get(d_col, ""))
            if val > 0:
                row[d_col] = str(max(1, int(round(val * tier_mult))))
            elif d_col == "MonDen" and name == "Act 5 - Siege 1":
                row[d_col] = "650"

        # 3. Strictly 1 Random Unique Boss Pack per combat zone
        for u_col in ("MonUMin", "MonUMax", "MonUMin(N)", "MonUMax(N)", "MonUMin(H)", "MonUMax(H)"):
            if parse_int(row.get(u_col, "")) > 0:
                row[u_col] = "1"

        # 4. Disambiguate Non-Optional vs Optional Exploration Dungeon monster rosters:
        #    - In NON_OPT_ZONE_MONSTER_SWAPS zones, swap the 8 shared monster IDs to same-family peers
        #    - In OPTIONAL_DUNGEON_IDS (26 purely optional dungeon rows), remap shared monsters via OPT_MONSTER_REMAP
        if zid in NON_OPT_ZONE_MONSTER_SWAPS:
            swap_map = NON_OPT_ZONE_MONSTER_SWAPS[zid]
            for i in range(1, 26):
                for m_prefix in ("mon", "nmon", "umon"):
                    col = f"{m_prefix}{i}"
                    cur_m = row.get(col, "").strip()
                    if cur_m in swap_map:
                        row[col] = swap_map[cur_m]
        elif zid in OPTIONAL_DUNGEON_IDS:
            for i in range(1, 26):
                for m_prefix in ("mon", "nmon", "umon"):
                    col = f"{m_prefix}{i}"
                    cur_m = row.get(col, "").strip()
                    if cur_m in OPT_MONSTER_REMAP:
                        row[col] = OPT_MONSTER_REMAP[cur_m]

        # 4b. Act 1 Curated Expedition Levels Matrix (synced across Normal, Nightmare & Hell):
        #     - 100% identical monster composition (mon1..N copied to nmon1..N & umon1..N)
        #     - Density anchored to curated Normal MonDen: 1.00x N -> 1.05x NM -> 1.10x H (capped <= vanilla)
        #     - Unique/Champ pack budget: Normal (u_min..u_max) -> NM +1U (cap 4) -> Hell +2U (cap 5)
        if zid in ACT1_NORMAL_LEVEL_MATRIX:
            n_dens_mult, n_roster, (u_min, u_max) = ACT1_NORMAL_LEVEL_MATRIX[zid]
            row["NumMon"] = str(len(n_roster))
            for i in range(1, 26):
                m_val = n_roster[i - 1] if i <= len(n_roster) else ""
                row[f"mon{i}"] = m_val
                row[f"nmon{i}"] = m_val
                row[f"umon{i}"] = m_val
            row["MonUMin"] = str(u_min)
            row["MonUMax"] = str(u_max)
            if u_max == 0:
                row["MonUMin(N)"], row["MonUMax(N)"] = "1", "1"
                row["MonUMin(H)"], row["MonUMax(H)"] = "1", "2"
            else:
                row["MonUMin(N)"] = str(min(4, u_min + 1))
                row["MonUMax(N)"] = str(min(4, u_max + 1))
                row["MonUMin(H)"] = str(min(5, u_min + 2))
                row["MonUMax(H)"] = str(min(5, u_max + 2))
            if van_md_n > 0:
                cur_md = max(1, int(round(van_md_n * n_dens_mult)))
                row["MonDen"] = str(cur_md)
                if van_md_nm > 0:
                    row["MonDen(N)"] = str(min(van_md_nm, max(1, int(round(cur_md * 1.05)))))
                if van_md_h > 0:
                    row["MonDen(H)"] = str(min(van_md_h, max(1, int(round(cur_md * 1.10)))))
            # Optional dungeons Hole (11,15) and Pit (12,16) sit +1 aLv above their parent overland zones
            # (Black Marsh aLv 6 -> Hole aLv 7; Tamoe Highland aLv 8 -> Pit aLv 9).
            if zid in ("11", "15"):
                row["MonLvl"] = "7"
                if "MonLvlEx" in row:
                    row["MonLvlEx"] = "7"
            elif zid in ("12", "16"):
                row["MonLvl"] = "9"
                if "MonLvlEx" in row:
                    row["MonLvlEx"] = "9"

        # 4c. Act 2, Act 3, Act 4 & Act 5 Curated Expedition Levels Matrix (synced across N/NM/H):
        _curated_act_map = (
            ACT2_NORMAL_LEVEL_MATRIX.get(zid)
            or ACT3_NORMAL_LEVEL_MATRIX.get(zid)
            or ACT4_NORMAL_LEVEL_MATRIX.get(zid)
            or ACT5_NORMAL_LEVEL_MATRIX.get(zid)
        )
        if _curated_act_map is not None:
            n_dens_mult, n_roster, (u_min, u_max), n_alvl = _curated_act_map
            row["NumMon"] = str(len(n_roster))
            for i in range(1, 26):
                m_val = n_roster[i - 1] if i <= len(n_roster) else ""
                row[f"mon{i}"] = m_val
                row[f"nmon{i}"] = m_val
                row[f"umon{i}"] = m_val
            row["MonUMin"] = str(u_min)
            row["MonUMax"] = str(u_max)
            if u_max == 0:
                row["MonUMin(N)"], row["MonUMax(N)"] = "1", "1"
                row["MonUMin(H)"], row["MonUMax(H)"] = "1", "2"
            else:
                row["MonUMin(N)"] = str(min(4, u_min + 1))
                row["MonUMax(N)"] = str(min(4, u_max + 1))
                row["MonUMin(H)"] = str(min(5, u_min + 2))
                row["MonUMax(H)"] = str(min(5, u_max + 2))
            base_md = van_md_n if van_md_n > 0 else (van_md_nm if name == "Act 5 - Siege 1" else 0)
            if base_md > 0:
                cur_md = max(1, int(round(base_md * n_dens_mult)))
                row["MonDen"] = str(cur_md)
                if van_md_nm > 0:
                    row["MonDen(N)"] = str(min(van_md_nm, max(1, int(round(cur_md * 1.05)))))
                if van_md_h > 0:
                    row["MonDen(H)"] = str(min(van_md_h, max(1, int(round(cur_md * 1.10)))))
            row["MonLvl"] = str(n_alvl)
            if "MonLvlEx" in row:
                row["MonLvlEx"] = str(n_alvl)

    # 5. Subterranean depth-based vanilla dungeon ambience attenuation (sounds.txt + soundenviron.txt + levels.txt):
    #    - Depth 1: untouched vanilla ambience (100%, 1.0x events)
    #    - Depth 2: 65% ambient bed volume + 1.5x sparser random ambient events
    #    - Depth 3+: 35% quiet subterranean room tone + 2.0x sparser random ambient events (music & EAX reverb preserved)
    from mod_builder.atmosphere import INDOOR_DEPTH_2_IDS, INDOOR_DEPTH_3_PLUS_IDS

    snd_headers, snd_rows = read_tsv("sounds.txt")
    env_headers, env_rows = read_tsv("soundenviron.txt")
    snd_by_name = {r.get("Sound", ""): r for r in snd_rows if r.get("Sound")}
    env_by_idx = {r.get("Index", "").strip(): r for r in env_rows if r.get("Index", "").strip()}
    next_snd_idx = max((parse_int(r.get("*Index", "0")) for r in snd_rows), default=0) + 1
    next_env_idx = max((parse_int(r.get("Index", "0")) for r in env_rows), default=0) + 1

    amb_cols = ("Day Ambience", "HD Day Ambience", "Night Ambience", "HD Night Ambience")
    depth_vol_scale = {2: 0.65, 3: 0.35}
    depth_delay_mult = {2: 1.5, 3: 2.0}
    cloned_sounds: Dict[Tuple[str, int], str] = {}
    cloned_env_map: Dict[Tuple[str, int], str] = {}

    def _get_or_clone_depth_sound(orig_name: str, depth_tier: int) -> str:
        nonlocal next_snd_idx
        if not orig_name or orig_name not in snd_by_name:
            return orig_name
        skey = (orig_name, depth_tier)
        if skey in cloned_sounds:
            return cloned_sounds[skey]
        new_name = f"castalia_d{depth_tier}_{orig_name}"
        src = snd_by_name[orig_name]
        nr = dict(src)
        nr["Sound"] = new_name
        nr["*Index"] = str(next_snd_idx)
        next_snd_idx += 1
        scale = depth_vol_scale[depth_tier]
        for vcol in ("Volume Min", "Volume Max"):
            vv = parse_int(src.get(vcol, "0"))
            if vv > 0:
                nr[vcol] = str(max(1, int(round(vv * scale))))
        snd_rows.append(nr)
        snd_by_name[new_name] = nr
        cloned_sounds[skey] = new_name
        return new_name

    def _get_or_clone_env(orig_idx: str, depth_tier: int) -> str:
        nonlocal next_env_idx
        if not orig_idx or orig_idx not in env_by_idx:
            return orig_idx
        key = (orig_idx, depth_tier)
        if key in cloned_env_map:
            return cloned_env_map[key]
        src = env_by_idx[orig_idx]
        nr = dict(src)
        new_idx = str(next_env_idx)
        next_env_idx += 1
        nr["Handle"] = f"{src.get('Handle', 'ESOUNDENVIRON')}_CASTALIA_D{depth_tier}"
        nr["Index"] = new_idx
        for acol in amb_cols:
            val = (src.get(acol) or "").strip()
            if val:
                nr[acol] = _get_or_clone_depth_sound(val, depth_tier)
        mult = depth_delay_mult[depth_tier]
        for dcol in ("Event Delay", "HD Event Delay"):
            dv = parse_int(src.get(dcol, "0"))
            if dv > 0:
                nr[dcol] = str(int(round(dv * mult)))
        env_rows.append(nr)
        env_by_idx[new_idx] = nr
        cloned_env_map[key] = new_idx
        return new_idx

    for row in rows:
        lid = parse_int(row.get("Id", ""))
        # Ensure outdoor Act 1/3/5 storm zones (and Harrogath's light snow flurry) have Rain=1 in levels.txt
        if lid in (26, 27, 32, 109):
            row["Rain"] = "1"
        # Disable vanilla random rain/dark-cloud cycles on calm towns & starter meadows
        # where Heart of Darkness sets storm_pct = 0 (Rogue Encampment, Blood Moor,
        # Cold Plains, Moo Moo Farm, Kurast Docks).
        elif lid in (1, 2, 3, 39, 75):
            row["Rain"] = "0"
        cur_env = (row.get("SoundEnv") or "").strip()
        if lid in INDOOR_DEPTH_2_IDS:
            row["SoundEnv"] = _get_or_clone_env(cur_env, 2)
        elif lid in INDOOR_DEPTH_3_PLUS_IDS:
            row["SoundEnv"] = _get_or_clone_env(cur_env, 3)

    # 6. Crowd / Screen-Load Safety Clamp (Hard Castalia Rule):
    #    Ensure Effective Bodies (MonDen * AvgPackSize) NEVER exceeds 1.10x Vanilla for any zone
    #    across Normal, Nightmare, and Hell — preventing swarmer pack-size bumps from flooding screens.
    import csv as _csv
    import os as _os
    from mod_builder.common import MOD_EXCEL

    mod_ms_path = _os.path.join(MOD_EXCEL, "monstats.txt")
    if _os.path.exists(mod_ms_path):
        _, van_lvls = read_tsv("levels.txt")
        van_lvl_by_id = {r.get("Id", "").strip(): r for r in van_lvls if r.get("Id", "").strip()}
        _, van_ms = read_tsv("monstats.txt")
        van_ms_by_id = {r.get("Id", "").strip(): r for r in van_ms if r.get("Id", "").strip()}
        with open(mod_ms_path, "r", encoding="utf-8", errors="replace") as _mf:
            mod_ms_by_id = {r["Id"]: r for r in _csv.DictReader(_mf, delimiter="\t") if r.get("Id")}

        def _avg_pack(lrow: dict, ms_map: dict, mon_pfx: str) -> float:
            nm = max(1, parse_int(lrow.get("NumMon", "3"), 3))
            roster = [
                (lrow.get(f"{mon_pfx}{i}") or "").strip()
                for i in range(1, 26)
                if (lrow.get(f"{mon_pfx}{i}") or "").strip() in ms_map
            ][:nm]
            if not roster:
                return 0.0
            packs = [
                (parse_int(ms_map[m].get("MinGrp", "1"), 1) + parse_int(ms_map[m].get("MaxGrp", "1"), 1)) / 2.0
                + (parse_int(ms_map[m].get("PartyMin", "0")) + parse_int(ms_map[m].get("PartyMax", "0"))) / 2.0
                for m in roster
            ]
            return sum(packs) / len(packs)

        for row in rows:
            zid = (row.get("Id") or "").strip()
            vrow = van_lvl_by_id.get(zid)
            if not vrow:
                continue
            for md_col, mon_pfx in (("MonDen", "mon"), ("MonDen(N)", "nmon"), ("MonDen(H)", "nmon")):
                v_md = parse_int(vrow.get(md_col, "0"))
                m_md = parse_int(row.get(md_col, "0"))
                if v_md <= 0 or m_md <= 0:
                    continue
                v_pk = _avg_pack(vrow, van_ms_by_id, mon_pfx)
                m_pk = _avg_pack(row, mod_ms_by_id, mon_pfx)
                if v_pk <= 0 or m_pk <= 0:
                    continue
                max_allowed_md = int((v_md * v_pk * 1.10) / m_pk)
                if m_md > max_allowed_md and max_allowed_md > 0:
                    row[md_col] = str(max_allowed_md)

    # Append Castalia's custom Wither Armor & pure Armor Break sounds (SD + HD redirect) & copy FLAC assets
    _snd_by_name = {r.get("Sound", ""): r for r in snd_rows if r.get("Sound")}
    _max_sidx = max(int(r["*Index"]) for r in snd_rows if (r.get("*Index") or "").isdigit())
    _custom_sfx_specs = [
        ("castalia_wither_armor", "castalia_wither_armor_hd", "castalia_wither_armor_hd.flac"),
        ("castalia_armor_break",  "castalia_armor_break_hd",  "castalia_armor_break_hd.flac"),
        ("castalia_soul_totem",   "castalia_soul_totem_hd",   "castalia_soul_totem_hd.flac"),
    ]
    import os as _os_sfx
    import shutil as _shutil_sfx
    from mod_builder.common import MOD_ROOT as _MOD_ROOT_SFX
    _assets_sfx_dir = _os_sfx.path.join(
        _os_sfx.path.dirname(_os_sfx.path.dirname(_os_sfx.path.dirname(_os_sfx.path.abspath(__file__)))),
        "assets", "sfx",
    )
    for _sd_name, _hd_name, _asset_fn in _custom_sfx_specs:
        if _sd_name not in _snd_by_name and "necromancer_amplifydamage" in _snd_by_name:
            _max_sidx += 1
            _sd = dict(_snd_by_name["necromancer_amplifydamage"])
            _sd["Sound"] = _sd_name
            _sd["*Index"] = str(_max_sidx)
            _sd["Redirect"] = _hd_name
            _sd["FileName"] = f"skill\\necromancer\\{_sd_name}.flac"
            snd_rows.append(_sd)
            _snd_by_name[_sd_name] = _sd
            if "necromancer_amplifydamage_hd" in _snd_by_name:
                _max_sidx += 1
                _hd = dict(_snd_by_name["necromancer_amplifydamage_hd"])
                _hd["Sound"] = _hd_name
                _hd["*Index"] = str(_max_sidx)
                _hd["Redirect"] = ""
                _hd["FileName"] = f"skill\\necromancer\\{_hd_name}.flac"
                _hd["Volume Min"] = "255"
                _hd["Volume Max"] = "255"
                snd_rows.append(_hd)
                _snd_by_name[_hd_name] = _hd
        _src_flac = _os_sfx.path.join(_assets_sfx_dir, _asset_fn)
        if _os_sfx.path.isfile(_src_flac):
            for _rel_sfx in (
                _os_sfx.path.join("data", "hd", "global", "sfx", "skill", "necromancer", f"{_hd_name}.flac"),
                _os_sfx.path.join("data", "global", "sfx", "skill", "necromancer", f"{_sd_name}.flac"),
            ):
                _dst_sfx = _os_sfx.path.join(_MOD_ROOT_SFX, _rel_sfx)
                _os_sfx.makedirs(_os_sfx.path.dirname(_dst_sfx), exist_ok=True)
                _shutil_sfx.copy2(_src_flac, _dst_sfx)

    write_tsv("sounds.txt", snd_headers, snd_rows)
    write_tsv("soundenviron.txt", env_headers, env_rows)
    return write_tsv("levels.txt", headers, rows)


# ============================================================================
# 2. MONSTATS.TXT, MONPROP.TXT & SUPERUNIQUES.TXT
# ============================================================================

HEAVY_BRUTE_BASES = {
    "brute2", "arach1", "blunderbore1", "thornhulk1",
    "regurgitator1", "megademon1", "siegebeast1",
    "snowyeti1", "frozenhorror1", "bloodlord1", "hellbovine",
}

SWARMER_BASES = {
    "fallen1", "quillrat1", "foulcrow1", "sandleaper1", "swarm1",
    "mosquito1", "fetish1", "fetishblow1",
    "bonefetish1", "vilechild1", "painworm1", "imp1",
}

ARCANE_CASTER_BASES = {
    "fallenshaman1", "wraith1", "unraveler1", "willowisp1", "vampire1",
    "cantor1", "fetishshaman1", "skmage_pois1", "skmage_cold1",
    "skmage_fire1", "skmage_ltng1", "fingermage1", "vilemother1",
    "succubus1", "succubuswitch1", "putriddefiler1", "doomknight3",
}

RES_COLOR_LABELS = {
    "Dm": "ÿc4Physÿc0",
    "Ma": "ÿc8Magÿc0",
    "Fi": "ÿc1Fireÿc0",
    "Li": "ÿc9Ltngÿc0",
    "Co": "ÿc3Coldÿc0",
    "Po": "ÿc2Poisÿc0",
}

NEUTRAL_FAMILIES = {
    "quillrat1",      # Quill Rat -> Bush Barb (5)
    "foulcrow1",      # Foul Crow -> Cloud Stalker (4)
    "sandraider1",    # Sand Raider -> Assailant (5)
    "baboon1",        # Dune Beast -> Temple Guard (5)
    "vulture1",       # Carrion Bird -> Winged Nightmare (4)
    "sandleaper1",    # Sand Leaper -> Cliff Lurker (5)
    "fetish1",        # Rat Man -> Soul Killer (5) — wet jungle tribesmen (Neutral)
    "fetishblow1",    # Rat Man / Fetish / Flayer Blowdart (5) — wet jungle tribesmen (Neutral)
    "imp1",           # Demon Imps (8) — neutral nuisance skirmishers
    "vilemother1",    # Flesh Spawner -> Grotesque (3) — Act 4 Hell brood-mothers (Neutral)
    "regurgitator1",  # Corpse Spitter -> Maw Fiend (3) — Act 4 scavenger beasts (Neutral)
    "painworm1",      # Pain Worm -> Anguish Worm (5)
    "vilechild1",     # Flesh Beast -> Grotesque Wyrm (3)
    "maggotbaby1",    # Sand Maggot Young -> World Killer Young (hatched children)
}

NEUTRAL_MONSTER_IDS = {
    "suicideminion1",
    "suicideminion2",
    "arach1",
    "arach2",
    "slinger2",       # Spear Cat (chilled javelins — Neutral)
    "slinger5",       # Spear Cat (Act 2 — Neutral)
}


def _parse_monster_tier(mon_id: str, base_id: str) -> int:
    if base_id == "slinger5":
        return 1 if mon_id == "slinger5" else 2
    i = len(mon_id) - 1
    while i >= 0 and mon_id[i].isdigit():
        i -= 1
    num_str = mon_id[i + 1 :]
    return int(num_str) if num_str else 1


def _get_monster_affinity(
    mon_id: str, base_id: str, tier_idx: int
) -> tuple[str | None, int, str | None, int]:
    """
    Return (vuln_elem, vuln_steps, res_elem, res_steps) for a monster:
      - Difficulty baselines: Normal = 10%, Nightmare = 20%, Hell = 30%
      - Step interval = 35% (1 step = ±35%, 2 steps = ±70%, capped at 99% in Hell)
      - Distribution across the 301 native progression monsters:
          * ~1/2 (49.8%, 150/301): Both ("Vulnerable: X | Resists: Y")
          * ~1/3 (33.6%, 101/301): Single-Affinity ("Vulnerable: X" OR "Resists: Y")
          * ~1/6 (16.6%,  50/301): Neither / Neutral (10% / 20% / 30%, no subtitle)
    """
    t_weak = 1 if tier_idx <= 2 else 2
    t_res = 1 if tier_idx <= 2 else 2

    # 1. NEITHER / NEUTRAL (~1/6 = 16.6%, 50/301 progression monsters)
    if base_id in NEUTRAL_FAMILIES or mon_id in NEUTRAL_MONSTER_IDS:
        return (None, 0, None, 0)

    # 2. SINGLE-AFFINITY (~1/3 = 33.6%, 101/301 progression monsters)
    # A) Only Resists ("Res: <Element>")
    # Diegetic Act 1 cleanup: physical Corrupt Rogues, Lancers, Archers, Goatmen, and Fallen/Carvers stay Neutral
    # (only elemental shamans/casters carry elemental resists matching what they cast).
    if base_id in {"corruptrogue1", "cr_lancer1", "cr_archer1", "goatman1", "fallen1"}:
        return (None, 0, None, 0)
    if base_id in {"brute2", "hellbovine", "blunderbore1"}:
        return (None, 0, "Dm", t_res if base_id != "blunderbore1" else 2)
    if base_id in {"pantherwoman1", "slinger1", "slinger5"}:
        return ("Co", 1, "Fi", 1)
    if base_id == "zealot1":
        return ("Li", t_weak, "Ma", t_res)
    if base_id in {"overseer1", "fallenshaman1"}:
        return (None, 0, "Fi", 2 if base_id == "fallenshaman1" else t_res)
    if base_id in {"wraith1", "swarm1"}:
        return (None, 0, "Dm", 2)
    if base_id == "thornhulk1":
        return ("Li", 1, "Dm", 1)
    if base_id == "willowisp1":
        return (None, 0, "Li", 2)

    # B) Only Vulnerable ("Vulnerable: <Element>")
    if base_id == "vampire1":
        return ("Ma", 2, None, 0)
    if base_id == "batdemon1":  # All batdemons (Fiends/Gloombats/Blood Divers) deal Lightning (El1=ltng)
        return ("Dm", 1, "Li", 1)
    if base_id == "mosquito1":
        return ("Li", t_weak, None, 0)
    if base_id == "deathmauler1":
        return ("Po", 1, None, 0)
    if base_id == "minion1":
        return ("Po", 1, "Co", 1)
    if base_id == "succubus1":
        return ("Dm", t_weak, None, 0)
    if base_id == "succubuswitch1":
        return ("Dm", 1, "Ma", 1)

    # 3. BOTH ("Vulnerable: <Element> | Resists: <Element>") (~1/2 = 49.8%, 150/301 progression monsters)
    # Aquatic / swamp bog creatures (frogdemon1..3, tentacle1..3): double weak to Lightning, resistant to Poison
    if base_id in {"frogdemon1", "tentacle1", "tentaclehead1"}:
        return ("Li", 2, "Po", 2)
    # Skeletons & Skeleton Mages: brittle bone is universally Weak: Physical and Resistant to Poison
    # (elemental Skeleton Mages also resist their own element via dual-resistance in build_monstats).
    if base_id in {"skeleton1", "sk_archer1", "skmage_pois1"}:
        return ("Dm", 2 if base_id == "skmage_pois1" else t_weak, "Po", 2)
    if base_id == "skmage_fire1":
        return ("Dm", 2, "Fi", 2)
    if base_id == "skmage_cold1":
        return ("Dm", 2, "Co", 2)
    if base_id == "skmage_ltng1":
        return ("Dm", 2, "Li", 2)
    if base_id in {"zombie1", "mummy1", "putriddefiler1"}:
        return ("Fi", 1, "Po", 2)
    if base_id == "sandmaggot1":
        return (None, 0, "Po", 1)
    if base_id == "arach1":
        if mon_id == "arach4":  # Flame Spider
            return ("Co", 2, "Fi", 2)
        return ("Fi", t_weak, "Po", 2)
    if base_id in {"fetishshaman1", "councilmember1", "megademon1", "baalhighpriest", "venomlord"}:
        return ("Co", 2, "Fi", 2)
    if base_id == "bighead1":
        if mon_id == "bighead5":
            return ("Co", 1, "Li", 1)
        return ("Co", t_weak, "Li", 2)
    if base_id == "scarab1":
        return ("Co", 1, "Li", 2)
    if base_id == "bloodlord1":
        return ("Ma", 2, "Dm", 2)
    if base_id == "siegebeast1":
        return ("Ma", 2, "Dm", 1)
    if base_id == "clawviper1":
        return (None, 0, "Co", 2)
    if base_id in {"reanimatedhorde1", "snowyeti1", "frozenhorror1"}:
        return ("Fi", 2, "Co", 2)
    if base_id == "unraveler1":
        return (None, 0, "Ma", 2)
    if base_id == "bonefetish1":
        return ("Dm", 2, "Po", 2)
    if base_id == "cantor1":
        return ("Li", 1, "Ma", 1)
    if base_id == "fingermage1":
        return ("Ma", 1, "Dm", 1)
    if base_id == "doomknight1":
        return ("Ma", 1, "Fi", 1)
    if base_id == "baalminion1":
        return ("Ma", 2, "Fi", 2)
    if base_id == "doomknight2":
        return ("Co", 1, "Li", 1)
    if base_id == "doomknight3":
        return ("Dm", 1, "Co", 2)
    if base_id in {"minion1", "suicideminion1"}:
        if any(mon_id.endswith(s) for s in ("3", "6", "8")):
            return ("Fi", 2, "Co", 2)
        return ("Co", 2, "Fi", 2)

    return (None, 0, None, 0)


def _apply_affinity_resists(
    row: dict,
    vuln_elem: str | None,
    vuln_steps: int,
    res_elem: str | None,
    res_steps: int,
) -> None:
    """
    Set Normal (5%), Nightmare (15%), and Hell (25%) baseline resistances across all 6 damage types,
    shifted by -35% * vuln_steps for vuln_elem and +35% * res_steps for res_elem (max 95% in Hell,
    matching player +Max Res parity with zero clamping distortion).
    """
    for rtype in ("Dm", "Ma", "Fi", "Li", "Co", "Po"):
        if rtype == vuln_elem and vuln_steps > 0:
            delta = -35 * vuln_steps
        elif rtype == res_elem and res_steps > 0:
            delta = 35 * res_steps
        else:
            delta = 0
        row[f"Res{rtype}"] = str(min(95, 5 + delta))
        row[f"Res{rtype}(N)"] = str(min(95, 15 + delta))
        row[f"Res{rtype}(H)"] = str(min(95, 25 + delta))

    # Align monster coldeffect (chill/freeze susceptibility) with deterministic Cold affinity:
    #   Cold-Vulnerable (-35/-70): -40 / -30 / -25
    #   Neutral (0):               -35 / -25 / -20
    #   Cold-Resistant +1/+2 (+35/+70): 0 / 0 / 0 (unchillable & unfreezable; only feels subtle sorc_tempo)
    if vuln_elem == "Co" and vuln_steps > 0:
        ce_caps = (-40, -30, -25)
    elif res_elem == "Co" and res_steps >= 1:
        ce_caps = (0, 0, 0)
    else:
        ce_caps = (-35, -25, -20)
    for col, cap in zip(("coldeffect", "coldeffect(N)", "coldeffect(H)"), ce_caps):
        raw = row.get(col, "").strip()
        if cap == 0:
            row[col] = "0"
        elif raw != "":
            cur = parse_int(raw, 0)
            if cur < 0:
                row[col] = str(max(cur, cap))


def _apply_monster_resistances(
    row: dict, base_id: str, mon_id: str = ""
) -> tuple[str | None, int, str | None, int]:
    tier_idx = _parse_monster_tier(mon_id, base_id)
    v_el, v_st, r_el, r_st = _get_monster_affinity(mon_id, base_id, tier_idx)
    _apply_affinity_resists(row, v_el, v_st, r_el, r_st)
    return v_el, v_st, r_el, r_st


def _configure_capstone_bosses(row: dict, mon_id: str) -> bool:
    if mon_id == "andariel":
        row["Level"], row["Level(N)"], row["Level(H)"] = "14", "49", "76"
        row["Velocity"], row["Run"] = "9", "9"
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "45", "50", "55"
        row["Crit"] = "15"
        row["Sk1lvl"], row["Sk2lvl"] = "4", "4"
        row["MonProp"] = "andariel"
        row["ToBlock"], row["ToBlock(N)"], row["ToBlock(H)"] = "10", "15", "20"
        # Strict 5-level grid (5/15/25% ± 35/70%): Weak: Fire (-1), Res: Pois++ (+2), Res: Phys (+1)
        row["ResDm"], row["ResDm(N)"], row["ResDm(H)"] = "40", "50", "60"
        row["ResMa"], row["ResMa(N)"], row["ResMa(H)"] = "5", "15", "25"
        row["ResFi"], row["ResFi(N)"], row["ResFi(H)"] = "-30", "-20", "-10"
        row["ResLi"], row["ResLi(N)"], row["ResLi(H)"] = "5", "15", "25"
        row["ResCo"], row["ResCo(N)"], row["ResCo(H)"] = "5", "15", "25"
        row["ResPo"], row["ResPo(N)"], row["ResPo(H)"] = "75", "85", "95"
        for col, mult in (("minHP", 2.85), ("maxHP", 2.85), ("MinHP(N)", 3.15), ("MaxHP(N)", 3.15), ("MinHP(H)", 3.45), ("MaxHP(H)", 3.45)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1MinD", 1.75), ("A1MaxD", 1.75), ("A1MinD(N)", 1.90), ("A1MaxD(N)", 1.90), ("A1MinD(H)", 2.10), ("A1MaxD(H)", 2.10)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("El1MinD", 2.00), ("El1MaxD", 2.00), ("El1MinD(N)", 2.25), ("El1MaxD(N)", 2.25), ("El1MinD(H)", 2.50), ("El1MaxD(H)", 2.50)):
            if row.get(col, ""):
                row[col] = scale_int(row[col], mult)
        for col, mult in (("AC", 1.35), ("AC(N)", 1.45), ("AC(H)", 1.55)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1TH", 1.45), ("A1TH(N)", 1.60), ("A1TH(H)", 1.75)):
            row[col] = scale_int(row[col], mult)
        # Signed 16-bit safe (<= 32767) Exp % ratios of monlvl.txt L-XP:
        # Normal: ~33.8k XP (~77% of lvl 14->15), NM: ~1.73M XP (~37% of lvl 49->50), Hell: ~10.9M XP (~23% of lvl 76->77)
        row["Exp"], row["Exp(N)"], row["Exp(H)"] = "20000", "28000", "28000"
        return True

    if mon_id == "duriel":
        row["Level"], row["Level(N)"], row["Level(H)"] = "22", "55", "85"
        # Relentless arena pursuit (Velocity 9 / Run 13) + higher Charge/Jab/Smite/HolyFreeze levels
        row["Velocity"], row["Run"] = "9", "13"
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "45", "50", "55"
        row["Crit"] = "15"
        row["Sk1lvl"], row["Sk2lvl"], row["Sk3lvl"], row["Sk4lvl"] = "7", "18", "10", "5"
        row["MonProp"] = "duriel"
        row["ToBlock"], row["ToBlock(N)"], row["ToBlock(H)"] = "0", "0", "0"
        # Strict 5-level grid (5/15/25% ± 35/70%): Res: Cold++ (+2), Res: Phys (+1)
        row["ResDm"], row["ResDm(N)"], row["ResDm(H)"] = "40", "50", "60"
        row["ResMa"], row["ResMa(N)"], row["ResMa(H)"] = "5", "15", "25"
        row["ResFi"], row["ResFi(N)"], row["ResFi(H)"] = "5", "15", "25"
        row["ResLi"], row["ResLi(N)"], row["ResLi(H)"] = "5", "15", "25"
        row["ResCo"], row["ResCo(N)"], row["ResCo(H)"] = "75", "85", "95"
        row["ResPo"], row["ResPo(N)"], row["ResPo(H)"] = "5", "15", "25"
        for col, mult in (("minHP", 2.75), ("maxHP", 2.75), ("MinHP(N)", 3.05), ("MaxHP(N)", 3.05), ("MinHP(H)", 3.35), ("MaxHP(H)", 3.35)):
            row[col] = scale_int(row[col], mult)
        for col in ("A1MinD", "A1MaxD", "A2MinD", "A2MaxD"):
            row[col] = scale_int(row[col], 1.75)
        for col in ("A1MinD(N)", "A1MaxD(N)", "A2MinD(N)", "A2MaxD(N)"):
            row[col] = scale_int(row[col], 1.90)
        for col in ("A1MinD(H)", "A1MaxD(H)", "A2MinD(H)", "A2MaxD(H)"):
            row[col] = scale_int(row[col], 2.10)
        for col, mult in (("AC", 1.40), ("AC(N)", 1.50), ("AC(H)", 1.60)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1TH", 1.50), ("A2TH", 1.50), ("A1TH(N)", 1.65), ("A2TH(N)", 1.65), ("A1TH(H)", 1.80), ("A2TH(H)", 1.80)):
            if row.get(col, ""):
                row[col] = scale_int(row[col], mult)
        # Signed 16-bit safe (<= 32767) Exp % ratios of monlvl.txt L-XP:
        # Normal: ~90.8k XP (~35% of lvl 22->23), NM: ~2.59M XP (~33% of lvl 55->56), Hell: ~14.8M XP
        row["Exp"], row["Exp(N)"], row["Exp(H)"] = "25000", "29000", "29000"
        return True

    if mon_id == "mephisto":
        row["Level"], row["Level(N)"], row["Level(H)"] = "26", "59", "87"
        row["Velocity"], row["Run"] = "9", "10"
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "45", "50", "55"
        row["Crit"] = "16"
        row["Sk1lvl"], row["Sk2lvl"], row["Sk3lvl"], row["Sk4lvl"], row["Sk5lvl"], row["Sk6lvl"] = "8", "8", "9", "8", "4", "8"
        row["MonProp"] = "mephisto"
        row["ToBlock"], row["ToBlock(N)"], row["ToBlock(H)"] = "0", "0", "0"
        # Strict 5-level grid (5/15/25% ± 35/70%): Res: Cold++ (+2), Res: Ltng/Pois (+1)
        row["ResDm"], row["ResDm(N)"], row["ResDm(H)"] = "5", "15", "25"
        row["ResMa"], row["ResMa(N)"], row["ResMa(H)"] = "5", "15", "25"
        row["ResFi"], row["ResFi(N)"], row["ResFi(H)"] = "5", "15", "25"
        row["ResLi"], row["ResLi(N)"], row["ResLi(H)"] = "40", "50", "60"
        row["ResCo"], row["ResCo(N)"], row["ResCo(H)"] = "75", "85", "95"
        row["ResPo"], row["ResPo(N)"], row["ResPo(H)"] = "40", "50", "60"
        for col, mult in (("minHP", 2.85), ("maxHP", 2.85), ("MinHP(N)", 3.15), ("MaxHP(N)", 3.15), ("MinHP(H)", 3.50), ("MaxHP(H)", 3.50)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1MinD", 1.70), ("A1MaxD", 1.70), ("A1MinD(N)", 1.85), ("A1MaxD(N)", 1.85), ("A1MinD(H)", 2.05), ("A1MaxD(H)", 2.05)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("AC", 1.35), ("AC(N)", 1.45), ("AC(H)", 1.55)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1TH", 1.45), ("A1TH(N)", 1.60), ("A1TH(H)", 1.75)):
            row[col] = scale_int(row[col], mult)
        # Signed 16-bit safe (<= 32767) Exp % ratios of monlvl.txt L-XP:
        # Normal: ~140.8k XP (~22% of lvl 26->27), NM: ~3.39M XP (~31% of lvl 59->60), Hell: ~16.2M XP
        row["Exp"], row["Exp(N)"], row["Exp(H)"] = "28000", "30000", "30000"
        return True

    if mon_id == "diablo":
        row["Level"], row["Level(N)"], row["Level(H)"] = "32", "63", "92"
        row["Velocity"], row["Run"] = "9", "12"
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "45", "50", "55"
        row["Crit"] = "17"
        row["Sk1lvl"], row["Sk2lvl"], row["Sk3lvl"], row["Sk4lvl"], row["Sk5lvl"], row["Sk6lvl"] = "6", "6", "7", "5", "7", "10"
        row["MonProp"] = "diablo"
        row["ToBlock"], row["ToBlock(N)"], row["ToBlock(H)"] = "10", "15", "20"
        # Strict 5-level grid (5/15/25% ± 35/70%): Res: Fire++ (+2), Res: Ltng++ (+2), Res: Phys (+1)
        row["ResDm"], row["ResDm(N)"], row["ResDm(H)"] = "40", "50", "60"
        row["ResMa"], row["ResMa(N)"], row["ResMa(H)"] = "5", "15", "25"
        row["ResFi"], row["ResFi(N)"], row["ResFi(H)"] = "75", "85", "95"
        row["ResLi"], row["ResLi(N)"], row["ResLi(H)"] = "75", "85", "95"
        row["ResCo"], row["ResCo(N)"], row["ResCo(H)"] = "5", "15", "25"
        row["ResPo"], row["ResPo(N)"], row["ResPo(H)"] = "5", "15", "25"
        for col, mult in (("minHP", 2.95), ("maxHP", 2.95), ("MinHP(N)", 3.25), ("MaxHP(N)", 3.25), ("MinHP(H)", 3.60), ("MaxHP(H)", 3.60)):
            row[col] = scale_int(row[col], mult)
        for col in ("A1MinD", "A1MaxD", "A2MinD", "A2MaxD"):
            row[col] = scale_int(row[col], 1.75)
        for col in ("A1MinD(N)", "A1MaxD(N)", "A2MinD(N)", "A2MaxD(N)"):
            row[col] = scale_int(row[col], 1.90)
        for col in ("A1MinD(H)", "A1MaxD(H)", "A2MinD(H)", "A2MaxD(H)"):
            row[col] = scale_int(row[col], 2.10)
        for col, mult in (("AC", 1.40), ("AC(N)", 1.50), ("AC(H)", 1.60)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1TH", 1.50), ("A2TH", 1.50), ("A1TH(N)", 1.65), ("A2TH(N)", 1.65), ("A1TH(H)", 1.80), ("A2TH(H)", 1.80)):
            if row.get(col, ""):
                row[col] = scale_int(row[col], mult)
        # Signed 16-bit safe (<= 32767) Exp % ratios of monlvl.txt L-XP:
        # Normal: ~234.1k XP (~22% of lvl 32->33), NM: ~4.42M XP (~28% of lvl 63->64), Hell: ~18.8M XP
        row["Exp"], row["Exp(N)"], row["Exp(H)"] = "31000", "31000", "31000"
        return True

    if mon_id == "baalcrab":
        row["Level"], row["Level(N)"], row["Level(H)"] = "42", "75", "99"
        row["Velocity"], row["Run"] = "8", "10"
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "45", "50", "55"
        row["Crit"] = "18"
        row["Sk1lvl"], row["Sk2lvl"], row["Sk3lvl"], row["Sk4lvl"], row["Sk6lvl"], row["Sk7lvl"] = "4", "4", "4", "4", "5", "5"
        row["MonProp"] = "baalcrab"
        row["ToBlock"], row["ToBlock(N)"], row["ToBlock(H)"] = "10", "15", "20"
        # Strict 5-level grid (5/15/25% ± 35/70%): Res: Fire/Cold/Mag (+1)
        row["ResDm"], row["ResDm(N)"], row["ResDm(H)"] = "5", "15", "25"
        row["ResMa"], row["ResMa(N)"], row["ResMa(H)"] = "40", "50", "60"
        row["ResFi"], row["ResFi(N)"], row["ResFi(H)"] = "40", "50", "60"
        row["ResLi"], row["ResLi(N)"], row["ResLi(H)"] = "5", "15", "25"
        row["ResCo"], row["ResCo(N)"], row["ResCo(H)"] = "40", "50", "60"
        row["ResPo"], row["ResPo(N)"], row["ResPo(H)"] = "5", "15", "25"
        for col, mult in (("minHP", 3.00), ("maxHP", 3.00), ("MinHP(N)", 3.35), ("MaxHP(N)", 3.35), ("MinHP(H)", 3.75), ("MaxHP(H)", 3.75)):
            row[col] = scale_int(row[col], mult)
        for col in ("A1MinD", "A1MaxD", "A2MinD", "A2MaxD"):
            row[col] = scale_int(row[col], 1.75)
        for col in ("A1MinD(N)", "A1MaxD(N)", "A2MinD(N)", "A2MaxD(N)"):
            row[col] = scale_int(row[col], 1.90)
        for col in ("A1MinD(H)", "A1MaxD(H)", "A2MinD(H)", "A2MaxD(H)"):
            row[col] = scale_int(row[col], 2.10)
        for col, mult in (("AC", 1.40), ("AC(N)", 1.50), ("AC(H)", 1.60)):
            row[col] = scale_int(row[col], mult)
        for col, mult in (("A1TH", 1.50), ("A2TH", 1.50), ("A1TH(N)", 1.65), ("A2TH(N)", 1.65), ("A1TH(H)", 1.80), ("A2TH(H)", 1.80)):
            if row.get(col, ""):
                row[col] = scale_int(row[col], mult)
        # Signed 16-bit safe (<= 32767) Exp % ratios of monlvl.txt L-XP:
        # Normal: ~475.2k XP (~19% of lvl 42->43), NM: ~8.02M XP (~18% of lvl 75->76), Hell: ~22.5M XP
        row["Exp"], row["Exp(N)"], row["Exp(H)"] = "32000", "32000", "32000"
        return True

    return False


def _configure_baal_wave_monsters(
    row: dict, mon_id: str
) -> tuple[bool, str | None, str | None]:
    if mon_id not in ("unraveler5", "baalhighpriest", "venomlord", "baalminion1", "baalminion2", "baalminion3"):
        return False, None, None

    row["aidist"], row["aidist(N)"], row["aidist(H)"] = "42", "46", "50"
    row["Crit"] = "14"
    for col, mult in (("minHP", 2.40), ("maxHP", 2.40), ("MinHP(N)", 2.75), ("MaxHP(N)", 2.75), ("MinHP(H)", 3.10), ("MaxHP(H)", 3.10)):
        row[col] = scale_int(row[col], mult)
    for col in (
        "A1MinD", "A1MaxD", "A2MinD", "A2MaxD", "S1MinD", "S1MaxD",
        "El1MinD", "El1MaxD", "El2MinD", "El2MaxD", "El3MinD", "El3MaxD",
        "A1MinD(N)", "A1MaxD(N)", "A2MinD(N)", "A2MaxD(N)", "S1MinD(N)", "S1MaxD(N)",
        "El1MinD(N)", "El1MaxD(N)", "El2MinD(N)", "El2MaxD(N)", "El3MinD(N)", "El3MaxD(N)",
        "A1MinD(H)", "A1MaxD(H)", "A2MinD(H)", "A2MaxD(H)", "S1MinD(H)", "S1MaxD(H)",
        "El1MinD(H)", "El1MaxD(H)", "El2MinD(H)", "El2MaxD(H)", "El3MinD(H)", "El3MaxD(H)",
    ):
        if row.get(col, ""):
            row[col] = scale_int(row[col], 1.60)
    for i in range(1, 9):
        sk_lvl = parse_int(row.get(f"Sk{i}lvl", "0"))
        if sk_lvl > 0:
            row[f"Sk{i}lvl"] = str(sk_lvl + 6)
    for col in ("AC", "AC(N)", "AC(H)"):
        if row.get(col, ""):
            row[col] = scale_int(row[col], 1.35)
    for col in ("A1TH", "A2TH", "A1TH(N)", "A2TH(N)", "A1TH(H)", "A2TH(H)"):
        if row.get(col, ""):
            row[col] = scale_int(row[col], 1.45)
    for col in ("Exp", "Exp(N)", "Exp(H)"):
        row[col] = scale_int(row[col], 4.8)

    # Apply the 10%/20%/30% difficulty baseline with ±70% (2x35%) steps and 99% cap
    if mon_id == "unraveler5":
        v_el, r_el = "Fi", "Ma"
    elif mon_id in ("baalhighpriest", "venomlord"):
        v_el, r_el = "Co", "Fi"
    else:  # baalminion1..3
        v_el, r_el = "Ma", "Fi"

    _apply_affinity_resists(row, v_el, 2, r_el, 2)
    return True, v_el, r_el


def _configure_quest_superuniques(row: dict, mon_id: str) -> bool:
    """
    Configure dedicated Quest & Act Sub-Boss SuperUniques (Blood Raven, Griswold, The Smith,
    Radament, Summoner, Izual, Hephasto, Nihlathak, The Ancients, Cow King, Dark Elder, Coldworm)
    so their HP, damage, velocity, defense, AR, critical strike chance, skill levels, and AI
    aggro distance scale progressively across Normal -> Nightmare -> Hell while exaggerating
    each boss's distinct combat character.
    """
    quest_boss_ids = {
        "bloodraven", "griswold", "smith", "radament", "summoner",
        "maggotqueen1", "maggotqueen2", "maggotqueen3", "maggotqueen4", "maggotqueen5",
        "darkelder", "izual", "hephasto",
        "nihlathakboss", "ancientbarb1", "ancientbarb2", "ancientbarb3",
        "cowking",
    }
    if mon_id not in quest_boss_ids:
        return False

    row["aidist"], row["aidist(N)"], row["aidist(H)"] = "42", "46", "50"
    row["Crit"] = "15"

    # Snap ALL Quest Bosses onto the strict 5-level resistance grid (5/15/25% ± 35/70%).
    # Only grant a 1-tier weakness when the monster family they resemble is weak to that element
    # (e.g., zombies Griswold & Dark Elder -> -1 Fire).
    quest_boss_grid: dict[str, dict[str, int]] = {
        "bloodraven":    {"Fi": 1, "Po": 1},
        "griswold":      {"Po": 1, "Fi": -1},
        "smith":         {"Fi": 1},
        "radament":      {"Dm": 1, "Po": 1, "Ma": 1},
        "summoner":      {"Co": 1, "Ma": 1},
        "maggotqueen1":  {"Po": 1},
        "maggotqueen2":  {"Po": 1},
        "maggotqueen3":  {"Po": 1},
        "maggotqueen4":  {"Po": 1},
        "maggotqueen5":  {"Po": 1},
        "darkelder":     {"Ma": 1, "Po": 1, "Fi": -1},
        "izual":         {"Co": 2, "Dm": 1},
        "hephasto":      {"Fi": 1},
        "nihlathakboss": {"Dm": 1, "Co": 1, "Po": 1},
        "ancientbarb1":  {"Dm": 1, "Fi": 1},
        "ancientbarb2":  {"Dm": 1, "Co": 1},
        "ancientbarb3":  {},
        "cowking":       {},
    }
    shifts = quest_boss_grid.get(mon_id, {})
    for sfx, base_val in (("", 5), ("(N)", 15), ("(H)", 25)):
        for rtype in ("Dm", "Ma", "Fi", "Li", "Co", "Po"):
            st = shifts.get(rtype, 0)
            row[f"Res{rtype}{sfx}"] = str(max(base_val - 70, min(base_val + 70, base_val + 35 * st)))

    # Progressive HP multipliers (Normal 2.8x -> Nightmare 3.2x -> Hell 3.6x)
    # Summoner & Nihlathak start with very low vanilla glass-cannon HP (129 / 191), so give them a 4.0x..5.0x pool
    if mon_id in ("summoner", "nihlathakboss"):
        hp_n, hp_nm, hp_h = 3.80, 4.40, 5.00
    elif mon_id in ("ancientbarb1", "ancientbarb2", "ancientbarb3"):
        hp_n, hp_nm, hp_h = 2.40, 2.75, 3.10
    else:
        hp_n, hp_nm, hp_h = 2.85, 3.25, 3.65

    for col, mult in (
        ("minHP", hp_n), ("maxHP", hp_n),
        ("MinHP(N)", hp_nm), ("MaxHP(N)", hp_nm),
        ("MinHP(H)", hp_h), ("MaxHP(H)", hp_h),
    ):
        if row.get(col, ""):
            row[col] = scale_int(row[col], mult)

    # Progressive Physical & Elemental Damage (Normal 1.65x -> Nightmare 1.85x -> Hell 2.05x)
    for col, mult in (
        ("A1MinD", 1.65), ("A1MaxD", 1.65), ("A2MinD", 1.65), ("A2MaxD", 1.65), ("S1MinD", 1.65), ("S1MaxD", 1.65),
        ("El1MinD", 1.65), ("El1MaxD", 1.65), ("El2MinD", 1.65), ("El2MaxD", 1.65),
        ("A1MinD(N)", 1.85), ("A1MaxD(N)", 1.85), ("A2MinD(N)", 1.85), ("A2MaxD(N)", 1.85), ("S1MinD(N)", 1.85), ("S1MaxD(N)", 1.85),
        ("El1MinD(N)", 1.85), ("El1MaxD(N)", 1.85), ("El2MinD(N)", 1.85), ("El2MaxD(N)", 1.85),
        ("A1MinD(H)", 2.05), ("A1MaxD(H)", 2.05), ("A2MinD(H)", 2.05), ("A2MaxD(H)", 2.05), ("S1MinD(H)", 2.05), ("S1MaxD(H)", 2.05),
        ("El1MinD(H)", 2.05), ("El1MaxD(H)", 2.05), ("El2MinD(H)", 2.05), ("El2MaxD(H)", 2.05),
    ):
        if row.get(col, ""):
            row[col] = scale_int(row[col], mult)

    # Progressive Defense (1.35x -> 1.45x -> 1.55x) & Attack Rating (1.45x -> 1.60x -> 1.75x)
    for col, mult in (("AC", 1.35), ("AC(N)", 1.45), ("AC(H)", 1.55)):
        if row.get(col, ""):
            row[col] = scale_int(row[col], mult)
    for col, mult in (
        ("A1TH", 1.45), ("A2TH", 1.45), ("S1TH", 1.45),
        ("A1TH(N)", 1.60), ("A2TH(N)", 1.60), ("S1TH(N)", 1.60),
        ("A1TH(H)", 1.75), ("A2TH(H)", 1.75), ("S1TH(H)", 1.75),
    ):
        if row.get(col, ""):
            row[col] = scale_int(row[col], mult)

    # Velocity & Character-Specific Exaggeration
    vel = parse_int(row.get("Velocity", "0"))
    run_v = parse_int(row.get("Run", "0"))
    if vel > 0:
        row["Velocity"] = str(min(14, vel + 2))
    if run_v > 0:
        row["Run"] = str(min(18, run_v + 2))

    # Boost all active quest boss skills by +6 levels
    for i in range(1, 9):
        sk_lvl = parse_int(row.get(f"Sk{i}lvl", "0"))
        if sk_lvl > 0:
            row[f"Sk{i}lvl"] = str(sk_lvl + 6)

    if mon_id in (
        "bloodraven", "griswold", "smith", "radament", "maggotqueen1",
        "summoner", "izual", "hephasto", "nihlathakboss",
    ):
        row["MonProp"] = mon_id

    for col in ("Exp", "Exp(N)", "Exp(H)"):
        if row.get(col, ""):
            row[col] = scale_int(row[col], 4.8)

    return True


def _configure_player_summons(row: dict, mon_id: str) -> bool:
    if mon_id in ("spiritwolf", "fenris", "druidbear"):
        row["Velocity"] = str(parse_int(row.get("Velocity", "9")) + 2)
        row["Run"] = str(parse_int(row.get("Run", "13")) + 2)
        for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            row[col] = scale_int(row[col], 1.35)
        for col in ("A1TH", "A1TH(N)", "A1TH(H)"):
            if row.get(col, ""):
                row[col] = scale_int(row[col], 1.40)
        for suffix in ("", "(N)", "(H)"):
            row[f"ResFi{suffix}"] = "50"
            row[f"ResLi{suffix}"] = "50"
            row[f"ResCo{suffix}"] = "50"
            row[f"ResPo{suffix}"] = "50"
        return True

    if mon_id in ("spiritofbarbs", "heartofwolverine", "oaksage"):
        row["Velocity"] = "10"
        row["Run"] = "14"
        for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            row[col] = scale_int(row[col], 2.50)
        for suffix in ("", "(N)", "(H)"):
            row[f"ResDm{suffix}"] = "75"
            row[f"ResMa{suffix}"] = "75"
            row[f"ResFi{suffix}"] = "75"
            row[f"ResLi{suffix}"] = "75"
            row[f"ResCo{suffix}"] = "75"
            row[f"ResPo{suffix}"] = "100"
        return True

    if mon_id in ("plaguepoppy", "cycleoflife", "vinecreature"):
        row["Velocity"] = "10"
        row["Run"] = "14"
        for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            row[col] = scale_int(row[col], 3.00)
        for suffix in ("", "(N)", "(H)"):
            row[f"ResDm{suffix}"] = "75"
            row[f"ResMa{suffix}"] = "75"
            row[f"ResFi{suffix}"] = "75"
            row[f"ResLi{suffix}"] = "75"
            row[f"ResCo{suffix}"] = "75"
            row[f"ResPo{suffix}"] = "100"
        return True

    if mon_id == "necromage":
        for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            row[col] = scale_int(row[col], 2.00)
        for suffix in ("", "(N)", "(H)"):
            row[f"ResFi{suffix}"] = "50"
            row[f"ResLi{suffix}"] = "50"
            row[f"ResCo{suffix}"] = "50"
            row[f"ResPo{suffix}"] = "75"
        return True

    if mon_id in ("valkyrie", "shadowwarrior", "shadowmaster"):
        row["Velocity"] = "11"
        row["Run"] = "15"
        for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            row[col] = scale_int(row[col], 1.35)
        return True

    if mon_id == "wakeofdestruction":
        row["aidist"] = "25"
        for sfx in ("", "(N)", "(H)"):
            row[f"aidel{sfx}"] = "11"
            row[f"aip2{sfx}"] = "14"
            row[f"aip3{sfx}"] = "18"
            row[f"aip4{sfx}"] = "15"
        row["SendSkills"] = "31"
        row["Skill2"] = "Wake of Fire Sentry"
        row["Skill3"] = "Fists of Fire"
        row["Skill4"] = "Ass Trap Charge Consume"
        row["Skill5"] = "Fire Trauma"
        return True

    if mon_id == "infernosentry":
        row["aidist"] = "25"
        for sfx in ("", "(N)", "(H)"):
            row[f"aidel{sfx}"] = "4"
            row[f"aip2{sfx}"] = "4"
            row[f"aip3{sfx}"] = "5"
            row[f"aip4{sfx}"] = "25"
        row["Level"] = "30"
        row["Level(N)"] = "60"
        row["Level(H)"] = "85"
        row["A1TH"] = "9999"
        row["A1TH(N)"] = "9999"
        row["A1TH(H)"] = "9999"
        row["MonProp"] = "infernosentry"
        row["SendSkills"] = "31"
        row["Skill1"] = "mon inferno sentry"
        row["Sk1mode"] = "S2"
        row["Sk1lvl"] = "1"
        row["Skill2"] = "Fire Trauma"
        row["Sk2mode"] = "S1"
        row["Sk2lvl"] = "0"
        row["Skill3"] = "Tiger Strike"
        row["Skill4"] = "Ass Trap Charge Consume"
        row["Skill5"] = "Shock Field"
        return True

    if mon_id == "chargeboltsentry":
        row["Code"] = "e9"
        row["MonStatsEx"] = "wakeofdestruction"
        row["aidist"] = "25"
        for sfx in ("", "(N)", "(H)"):
            row[f"aidel{sfx}"] = "5"
            row[f"aip2{sfx}"] = "5"
            row[f"aip3{sfx}"] = "6"
            row[f"aip4{sfx}"] = "25"
        row["SendSkills"] = "31"
        row["Skill1"] = "BoltSentry"
        row["Sk1mode"] = "S2"
        row["Sk1lvl"] = "1"
        row["Skill2"] = "Charged Bolt Sentry"
        row["Sk2mode"] = "S1"
        row["Sk2lvl"] = "0"
        row["Skill3"] = "Cobra Strike"
        row["Skill4"] = "Ass Trap Charge Consume"
        row["Skill5"] = "Fire Trauma"
        return True

    if mon_id == "lightningsentry":
        row["Code"] = "e9"
        row["MonStatsEx"] = "wakeofdestruction"
        row["AI"] = "AssassinSentry"
        row["aidist"] = "25"
        for sfx in ("", "(N)", "(H)"):
            row[f"aidel{sfx}"] = "7"
            row[f"aip1{sfx}"] = "100"
            row[f"aip2{sfx}"] = "8"
            row[f"aip3{sfx}"] = "9"
            row[f"aip4{sfx}"] = "25"
        row["SendSkills"] = "31"
        row["Skill1"] = "sentry lightning"
        row["Sk1mode"] = "S2"
        row["Sk1lvl"] = "1"
        row["Skill2"] = "Lightning Sentry"
        row["Sk2mode"] = "S1"
        row["Sk2lvl"] = "0"
        row["Skill3"] = "Claws of Thunder"
        row["Skill4"] = "Ass Trap Charge Consume"
        row["Skill5"] = "Wake of Fire Sentry"
        return True

    if mon_id == "deathsentry":
        row["Code"] = "e9"
        row["MonStatsEx"] = "wakeofdestruction"
        row["AI"] = "AssassinSentry"
        row["aidist"] = "25"
        for sfx in ("", "(N)", "(H)"):
            row[f"aidel{sfx}"] = "1"
            row[f"aip1{sfx}"] = "100"
            row[f"aip2{sfx}"] = "1"
            row[f"aip3{sfx}"] = "1"
            row[f"aip4{sfx}"] = "25"
        row["SendSkills"] = "31"
        row["Skill1"] = "mon death sentry"
        row["Sk1mode"] = "S2"
        row["Sk1lvl"] = "1"
        row["Skill2"] = "Death Sentry"
        row["Sk2mode"] = "S1"
        row["Sk2lvl"] = "0"
        row["Skill3"] = "Blades of Ice"
        row["Skill4"] = "Ass Trap Charge Consume"
        row["Skill5"] = "Wake of Fire Sentry"
        return True

    return False


def _configure_trap_entities(row: dict, mon_id: str) -> bool:
    """
    Configure stationary chest/environmental trap entities ('a trap' in monstats.txt)
    so their Level, attack damage, and skill scaling progress across Normal, Nightmare, and Hell
    with high min-max roll variance (hitting ~50% of expected character Life at 50% resistance).
    """
    if mon_id not in (
        "trap-firebolt",
        "trap-horzmissile",
        "trap-vertmissile",
        "trap-poisoncloud",
        "trap-lightning",
        "trap-melee",
        "trap-nova",
    ):
        return False

    row["Level"], row["Level(N)"], row["Level(H)"] = "18", "48", "78"
    if row.get("Skill1"):
        row["Sk1lvl"] = "4"
    if row.get("Skill2"):
        row["Sk2lvl"] = "4"

    if mon_id in ("trap-horzmissile", "trap-vertmissile", "trap-melee"):
        row["A1MinD"], row["A1MaxD"] = "95", "300"
        row["A1MinD(N)"], row["A1MaxD(N)"] = "360", "980"
        row["A1MinD(H)"], row["A1MaxD(H)"] = "680", "1750"
        row["A1TH"], row["A1TH(N)"], row["A1TH(H)"] = "3500", "6500", "9500"

    if mon_id in ("trap-horzmissile", "trap-vertmissile") and row.get("El1Type") == "pois":
        row["El1MinD"], row["El1MaxD"], row["El1Dur"] = "60", "140", "150"
        row["El1MinD(N)"], row["El1MaxD(N)"], row["El1Dur(N)"] = "180", "380", "150"
        row["El1MinD(H)"], row["El1MaxD(H)"], row["El1Dur(H)"] = "340", "680", "150"

    return True


def _get_descstr_pool() -> list[tuple[int, str, str]]:
    """
    Return a deterministic list of (id, Key, source_file)
    for .tbl-backed string keys (id < 23000) safe to use in monstats.txt DescStr.
    Strictly uses the 108 legacy unused D2bnetHelp* keys from bnet.json so that zero
    existing vanilla keys in monsters.json (which also holds rare item affixes like GhoulRI
    and interactive object names like TrappDoor) are ever overwritten.
    """
    b_str = read_strings_json("bnet.json")

    pool: list[tuple[int, str, str]] = []
    for e in b_str:
        if e["Key"].startswith("D2bnetHelp") and e["id"] < 23000:
            pool.append((e["id"], e["Key"], "bnet.json"))

    return pool


TACTICAL_DESCSTR_MAP = {
    "drains mana": "Drains Mana",
    "homing missiles": "Drains Mana",
    "drains mana and stamina": "Drains Mana & Stamina",
    "drains stamina": "Drains Stamina",
    "stun attack": "Stun Attack",
    "steals life": "Steals Life",
}


def _format_elem_label(elem: str, steps: int = 1) -> str:
    label = RES_COLOR_LABELS[elem]
    if steps >= 2:
        return label.replace("ÿc0", "++ÿc0")
    return label


def _format_monster_affinity_desc(
    vuln_elem: str | None,
    res_elem: str | None,
    orig_desc_key: str = "",
    vuln_steps: int = 1,
    res_steps: int = 1,
    res_elem2: str | None = None,
    res_steps2: int = 1,
    extra_tag: str = "",
    vuln_elem2: str | None = None,
    vuln_steps2: int = 1,
) -> str:
    parts: list[str] = []
    vuln_labels: list[str] = []
    if vuln_elem:
        vuln_labels.append(_format_elem_label(vuln_elem, vuln_steps))
    if vuln_elem2:
        vuln_labels.append(_format_elem_label(vuln_elem2, vuln_steps2))
    if vuln_labels:
        parts.append(f"Weak: {', '.join(vuln_labels)}")
    res_labels: list[str] = []
    if res_elem:
        res_labels.append(_format_elem_label(res_elem, res_steps))
    if res_elem2:
        res_labels.append(_format_elem_label(res_elem2, res_steps2))
    if res_labels:
        parts.append(f"Res: {', '.join(res_labels)}")
    tactical_tag = TACTICAL_DESCSTR_MAP.get(orig_desc_key)
    if tactical_tag:
        parts.append(tactical_tag)
    if extra_tag:
        parts.append(extra_tag)
    return " | ".join(parts)


def build_monstats(cfg: dict) -> str:
    import os
    from mod_builder.common import MOD_EXCEL

    headers, rows = read_tsv("monstats.txt")
    # Load valid TreasureClass names from built treasureclassex.txt so archetype suffixes (Brute/Cast/Swarm)
    # are only assigned when the exact target TC exists.
    valid_tcs: set[str] = set()
    tc_path = os.path.join(MOD_EXCEL, "treasureclassex.txt")
    if os.path.isfile(tc_path):
        with open(tc_path, "r", encoding="utf-8", errors="replace") as tcf:
            next(tcf, None)
            for line in tcf:
                tname = line.split("\t", 1)[0].strip()
                if tname:
                    valid_tcs.add(tname)
    desc_pool = _get_descstr_pool()
    text_to_key: dict[str, str] = {}
    pool_idx = 0

    def assign_desc_str(
        r: dict,
        vuln_elem: str | None,
        res_elem: str | None,
        orig_d: str = "",
        vuln_steps: int = 1,
        res_steps: int = 1,
        res_elem2: str | None = None,
        res_steps2: int = 1,
        extra_tag: str = "",
        vuln_elem2: str | None = None,
        vuln_steps2: int = 1,
    ) -> None:
        nonlocal pool_idx
        desc_text = _format_monster_affinity_desc(
            vuln_elem, res_elem, orig_d, vuln_steps, res_steps, res_elem2, res_steps2, extra_tag, vuln_elem2, vuln_steps2
        )
        if not desc_text:
            r["DescStr"] = ""
            return
        if desc_text not in text_to_key:
            if pool_idx >= len(desc_pool):
                raise RuntimeError(f"Exhausted .tbl DescStr pool ({len(desc_pool)} keys)")
            _, k_name, _ = desc_pool[pool_idx]
            pool_idx += 1
            text_to_key[desc_text] = k_name
        r["DescStr"] = text_to_key[desc_text]

    for row in rows:
        mon_id = row.get("Id", "").strip()
        if not mon_id or mon_id == "Expansion":
            continue
        orig_desc = row.get("DescStr", "").strip()

        # 0. Act 1 Rogue Mercenary: Enable equipping Arrows (bowq) in off-hand (slot_left_arm)
        if mon_id == "roguehire":
            row["leftArmItemType"] = "bowq"

        # 0b. Decouple all hostile monsters from reworked Pal/Bar/Ass/Sor player skills
        #     (pointing Skill1..8 at 100% vanilla Mon* skill clones so player reworks never distort monsters).
        if row.get("killable", "") == "1" and row.get("Align", "") == "":
            from mod_builder.skills import MONSTER_SKILL_CLONES
            _mon_sk_remap = {van_s: mon_s for mon_s, van_s in MONSTER_SKILL_CLONES}
            for _si in range(1, 9):
                _scol = f"Skill{_si}"
                _sv = (row.get(_scol) or "").strip()
                if _sv in _mon_sk_remap:
                    row[_scol] = _mon_sk_remap[_sv]

        # 1. Capstone Bosses
        if _configure_capstone_bosses(row, mon_id):
            continue

        # 2. Solo-Tuned Baal Throne Room Wave Monsters
        is_wave, wave_v_el, wave_r_el = _configure_baal_wave_monsters(row, mon_id)
        if is_wave:
            assign_desc_str(row, wave_v_el, wave_r_el, orig_desc)
            continue

        # 2b. Quest SuperUniques & Act Minibosses (Blood Raven, Griswold, The Smith, Radament,
        #     The Summoner, Izual, Hephasto, Nihlathak, Coldworm, The Ancients, Cow King)
        if _configure_quest_superuniques(row, mon_id):
            continue

        # 3. Player Summons
        if _configure_player_summons(row, mon_id):
            continue

        # 3b. Stationary Chest & Environmental Trap Entities
        if _configure_trap_entities(row, mon_id):
            continue

        base_id = row.get("BaseId", "").strip()

        # Cap any >= 100% resistance at 99% on killable enemy structures/spawners/sub-entities
        # (excluding Bone Prison and Turret wall objects which use Poison res >= 200 to prevent poison states)
        if (
            row.get("killable", "") == "1"
            and row.get("Align", "") == ""
            and not base_id.startswith("boneprison")
            and base_id != "turret1"
        ):
            for rtype in ("Dm", "Ma", "Fi", "Li", "Co", "Po"):
                for sfx in ("", "(N)", "(H)"):
                    col = f"Res{rtype}{sfx}"
                    if parse_int(row.get(col, "0")) >= 100:
                        row[col] = "99"

        # 4. Regular Spawnable Enemy Monsters (plus maggotbaby1..6 hatched children, tentacle1..3 river tentacles & putriddefiler1..5)
        if (
            (row.get("isSpawn", "") != "1" and base_id not in {"maggotbaby1", "tentacle1"})
            or row.get("killable", "") != "1"
            or row.get("Align", "") != ""
            or (row.get("boss", "") == "1" and base_id != "putriddefiler1")
            or row.get("primeevil", "") == "1"
        ):
            continue

        vel = parse_int(row.get("Velocity", "0"))
        if vel <= 0:
            # Stationary nests/spawners: scale HP by 1.5x, XP by 2.4x, and off-screen aggro radius
            row["aidist"], row["aidist(N)"], row["aidist(H)"] = "38", "42", "46"
            for col in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
                row[col] = scale_int(row[col], 1.50)
            for col in ("Exp", "Exp(N)", "Exp(H)"):
                row[col] = scale_int(row[col], 2.40)
            if base_id in {"tentacle1", "tentaclehead1"}:
                _apply_affinity_resists(row, "Li", 2, "Po", 2)
                assign_desc_str(row, "Li", "Po", orig_desc, 2, 2)
            continue

        # Progressive Off-Screen AI Aggro Distance (1.1x Normal -> 1.2x Nightmare -> 1.3x Hell
        # over D2R's default 35-subtile AI radius: 38 / 42 / 46 subtiles)
        row["aidist"], row["aidist(N)"], row["aidist(H)"] = "38", "42", "46"
        # Sharper Nightmare (-15%) & Hell (-25%) AI decision cadence (floor 5 frames; zero extra screen clutter)
        for col, mult in (("aidel(N)", 0.85), ("aidel(H)", 0.75)):
            av = parse_int(row.get(col, "0"))
            if av > 5:
                row[col] = str(max(5, int(round(av * mult))))
        ai_type = row.get("AI", "").strip()
        ai_dist_col = {
            "Zombie": "aip2",
            "Mummy": "aip1",
            "QuillRat": "aip1",
            "Vampire": "aip3",
            "ElementalBeast": "aip2",
            "FrogDemon": "aip8",
            "Tentacle": "aip6",
            "TentacleHead": "aip6",
        }.get(ai_type)
        if ai_dist_col:
            for sfx, mult, floor_v in (("", 1.15, 35), ("(N)", 1.25, 38), ("(H)", 1.35, 42)):
                col_name = f"{ai_dist_col}{sfx}"
                if parse_int(row.get(col_name, "0")) > 0:
                    row[col_name] = scale_int(row[col_name], mult, min_val=floor_v)

        # Remove Open Desert Poison from Sand Leapers (sandleaper1..3)
        if mon_id in ("sandleaper1", "sandleaper2", "sandleaper3") and row.get("El1Type", "") == "pois":
            for c in (
                "El1Mode", "El1Type", "El1Pct", "El1MinD", "El1MaxD", "El1Dur",
                "El1Pct(N)", "El1MinD(N)", "El1MaxD(N)", "El1Dur(N)",
                "El1Pct(H)", "El1MinD(H)", "El1MaxD(H)", "El1Dur(H)",
            ):
                row[c] = ""

        # Align zombie3 (Catacombs 3-4) and mummy4 (Tal Rasha's Tombs) base TCs with their earliest Act
        # so they never drop next-Act TCs early (while still auto-upgrading via group/level when spawned in Act 3 NM/H)
        if mon_id == "zombie3":
            for tcol in (
                "TreasureClass", "TreasureClassChamp", "TreasureClassUnique",
                "TreasureClassDesecratedChamp", "TreasureClassDesecratedUnique",
                "TreasureClass(N)", "TreasureClassChamp(N)", "TreasureClassUnique(N)",
                "TreasureClassDesecratedChamp(N)", "TreasureClassDesecratedUnique(N)",
                "TreasureClass(H)", "TreasureClassChamp(H)", "TreasureClassUnique(H)",
                "TreasureClassDesecratedChamp(H)", "TreasureClassDesecratedUnique(H)",
            ):
                if row.get(tcol, "").startswith("Act 2"):
                    row[tcol] = "Act 1" + row[tcol][5:]
        elif mon_id == "mummy4":
            for tcol in (
                "TreasureClass", "TreasureClassChamp", "TreasureClassUnique",
                "TreasureClassDesecratedChamp", "TreasureClassDesecratedUnique",
                "TreasureClass(N)", "TreasureClassChamp(N)", "TreasureClassUnique(N)",
                "TreasureClassDesecratedChamp(N)", "TreasureClassDesecratedUnique(N)",
                "TreasureClass(H)", "TreasureClassChamp(H)", "TreasureClassUnique(H)",
                "TreasureClassDesecratedChamp(H)", "TreasureClassDesecratedUnique(H)",
            ):
                if row.get(tcol, "").startswith("Act 3"):
                    row[tcol] = "Act 2" + row[tcol][5:].replace(" B", " C")

        # Assign Skeleton monster families ('<TC> Skel') so they have a subtle ~2.5x-3.1x higher probability
        # of dropping Skulls over other Gems while preserving 75% regular Gem drops
        if base_id in (
            "skeleton1",
            "sk_archer1",
            "skmage_pois1",
            "skmage_cold1",
            "skmage_fire1",
            "skmage_ltng1",
            "bonefetish1",
            "doomknight1",
            "doomknight2",
            "doomknight3",
        ):
            for tcol in (
                "TreasureClass", "TreasureClassChamp", "TreasureClassUnique",
                "TreasureClassDesecratedChamp", "TreasureClassDesecratedUnique",
                "TreasureClass(N)", "TreasureClassChamp(N)", "TreasureClassUnique(N)",
                "TreasureClassDesecratedChamp(N)", "TreasureClassDesecratedUnique(N)",
                "TreasureClass(H)", "TreasureClassChamp(H)", "TreasureClassUnique(H)",
                "TreasureClassDesecratedChamp(H)", "TreasureClassDesecratedUnique(H)",
            ):
                tval = row.get(tcol, "").strip()
                if tval and not tval.endswith(" Skel"):
                    row[tcol] = f"{tval} Skel"

        # Assign Diegetic Archetype Equipment Bias TCs ('<TC> Brute', '<TC> Cast', '<TC> Swarm', '<TC> Infan')
        # across Regular, Champion, and Unique rolls (50% Standard Equip + 50% Archetype Gear; 0% consumable change)
        arch_tc_sfx = (
            " Brute" if base_id in HEAVY_BRUTE_BASES
            else (" Cast" if base_id in ARCANE_CASTER_BASES
                  else (" Swarm" if base_id in SWARMER_BASES else " Infan"))
        )
        if arch_tc_sfx and valid_tcs:
            for tcol in (
                "TreasureClass", "TreasureClassChamp", "TreasureClassUnique",
                "TreasureClass(N)", "TreasureClassChamp(N)", "TreasureClassUnique(N)",
                "TreasureClass(H)", "TreasureClassChamp(H)", "TreasureClassUnique(H)",
            ):
                tval = row.get(tcol, "").strip()
                cand = f"{tval}{arch_tc_sfx}"
                if tval and not tval.endswith(arch_tc_sfx) and cand in valid_tcs:
                    row[tcol] = cand

        # Classify into 4 Archetypes (strictly clamping group/party sizes to never exceed vanilla)
        van_min_grp = parse_int(row.get("MinGrp", ""), 1)
        van_max_grp = parse_int(row.get("MaxGrp", ""), 1)
        van_p_min = parse_int(row.get("PartyMin", ""), 0)
        van_p_max = parse_int(row.get("PartyMax", ""), 0)

        if base_id in HEAVY_BRUTE_BASES:
            if row.get("MinGrp", ""):
                row["MinGrp"] = str(min(van_min_grp, 1))
            if row.get("MaxGrp", ""):
                row["MaxGrp"] = str(min(van_max_grp, 2))
            if van_p_min > 0:
                row["PartyMin"] = str(min(van_p_min, 1))
                row["PartyMax"] = str(min(van_p_max, 1))
            # Never increase a Heavy Brute's walk speed above vanilla (keep zombie1..5 at Velocity=1, Run=2)
            row["Velocity"] = str(min(vel, max(1, vel - 1)))
            if base_id == "zombie1" and parse_int(row.get("Run", "0")) > 0:
                row["Run"] = str(min(parse_int(row["Run"]), 2))
            row["Crit"] = "10"
            hp_mult, dmg_mult, ar_mult = 3.40, 1.70, 1.50
            sk_base, sk_slope = 1.0, 0.075  # +1 at Lvl 1 -> +4 at Lvl 40
        elif base_id in SWARMER_BASES:
            # Modestly larger Swarmer packs (+1 over vanilla, capped at 4-5) so lowered zone density
            # creates localized overwhelming pockets without wall-to-wall screen chaos.
            if van_p_min == 0 and row.get("MinGrp", "") and row.get("MaxGrp", ""):
                row["MinGrp"] = str(min(4, van_min_grp + 1))
                row["MaxGrp"] = str(min(5, van_max_grp + 1))
            row["Velocity"] = str(min(15, vel + 2))
            if parse_int(row.get("Run", "")) > 0:
                row["Run"] = str(min(18, parse_int(row["Run"]) + 2))
            row["Crit"] = "7"
            hp_mult, dmg_mult, ar_mult = 1.30, 1.20, 1.25
            sk_base, sk_slope = 0.0, 0.05   # +0 at Lvl 1 -> +2 at Lvl 40
        elif base_id in ARCANE_CASTER_BASES:
            # Preserve full vanilla Shaman minion retinues on Fallen/Fetish Shamans; cap other casters
            if base_id not in ("fallenshaman1", "fetishshaman1"):
                if row.get("MinGrp", ""):
                    row["MinGrp"] = str(min(van_min_grp, 2))
                if row.get("MaxGrp", ""):
                    row["MaxGrp"] = str(min(van_max_grp, 3))
                if van_p_min > 0:
                    row["PartyMin"] = str(min(van_p_min, 2))
                    row["PartyMax"] = str(min(van_p_max, 3))
            row["Crit"] = "8"
            hp_mult, dmg_mult, ar_mult = 2.15, 1.50, 1.35
            sk_base, sk_slope = 2.0, 0.075  # +2 at Lvl 1 -> +5 at Lvl 40
        else:
            # Elite Infantry (Scarabs get slightly livelier desert packs: 3-4 + 2-3p vs 2-4 + 1-2p)
            grp_min_cap = 3 if base_id == "scarab1" else 2
            party_min_cap = 2 if base_id == "scarab1" else 1
            party_max_cap = 3 if base_id == "scarab1" else 2
            if row.get("MinGrp", ""):
                row["MinGrp"] = str(min(van_min_grp, grp_min_cap))
            if row.get("MaxGrp", ""):
                row["MaxGrp"] = str(min(van_max_grp, 4))
            if van_p_min > 0:
                row["PartyMin"] = str(min(van_p_min, party_min_cap))
                row["PartyMax"] = str(min(van_p_max, party_max_cap))
            row["Crit"] = "8"
            hp_mult, dmg_mult, ar_mult = 2.50, 1.45, 1.40
            sk_base, sk_slope = 1.0, 0.075  # +1 at Lvl 1 -> +4 at Lvl 40

        # Scale monster skill levels smoothly by Normal Level (1..40) & archetype
        # (Swarmers +0..+2, Brutes/Infantry +1..+4, Arcane Casters +2..+5);
        # difficultylevels.txt adds +0 N / +7 NM / +14 H on top.
        n_lvl = max(1, min(40, parse_int(row.get("Level", "1"), 1)))
        sk_bonus = int(round(sk_base + n_lvl * sk_slope))
        for i in range(1, 9):
            sk_lvl = parse_int(row.get(f"Sk{i}lvl", "0"))
            if sk_lvl > 0:
                row[f"Sk{i}lvl"] = str(sk_lvl + sk_bonus)

        # Venom-tipped Flayer Blowguns (fetishblow1..8): vanilla left Normal El1 poison blank
        # and gave tiny A1 (15-33) in 2-2 packs. Restore thematic poison darts, sharper Crit (20%),
        # +1.75x dart base damage, and 3-5 dart-volley packs so Flayer Jungle & Dungeon bite.
        if mon_id.startswith("fetishblow"):
            row["Crit"] = "12"
            row["MinGrp"] = "3"
            row["MaxGrp"] = "5"
            for col in ("A1MinD", "A1MaxD", "A1MinD(N)", "A1MaxD(N)", "A1MinD(H)", "A1MaxD(H)"):
                if row.get(col, "").strip():
                    row[col] = scale_int(row[col], 1.75)
            row["El1Mode"] = "A1"
            row["El1Type"] = "pois"
            row["El1Pct"], row["El1MinD"], row["El1MaxD"], row["El1Dur"] = "40", "25", "35", "75"
            row["El1Pct(N)"], row["El1MinD(N)"], row["El1MaxD(N)"], row["El1Dur(N)"] = "55", "35", "50", "100"
            row["El1Pct(H)"], row["El1MinD(H)"], row["El1MaxD(H)"], row["El1Dur(H)"] = "70", "45", "65", "125"

        # Dedicated SuperUnique monster classes (Council Members, Infector/Seis/Vizier,
        # Shenk, Pindleskin, Frozenstein, etc.) get heightened Crit, off-screen aggro, and +2 extra skill levels
        if mon_id in (
            "corruptrogue4", "councilmember1", "councilmember2", "councilmember3",
            "unraveler3", "megademon3", "doomknight3", "fingermage3", "fetishshaman4",
            "clawviper3", "thornhulk3", "reanimatedhorde5", "snowyeti4", "siegebeast3",
            "overseer1", "minionspawner1",
        ):
            row["Crit"] = "12"
            row["aidist"], row["aidist(N)"], row["aidist(H)"] = "42", "46", "50"
            for i in range(1, 9):
                sk_lvl = parse_int(row.get(f"Sk{i}lvl", "0"))
                if sk_lvl > 0:
                    row[f"Sk{i}lvl"] = str(sk_lvl + 1)

        # Scale HP progressively across Normal, Nightmare (+10%), and Hell (+20%)
        for sfx, prog in (("", 1.00), ("(N)", 1.10), ("(H)", 1.20)):
            min_c = "minHP" if sfx == "" else f"MinHP{sfx}"
            max_c = "maxHP" if sfx == "" else f"MaxHP{sfx}"
            row[min_c] = scale_int(row[min_c], hp_mult * prog)
            row[max_c] = scale_int(row[max_c], hp_mult * prog)

        # Scale Defense progressively across Normal, Nightmare, and Hell
        for sfx, ac_mult in (("", 1.15), ("(N)", 1.25), ("(H)", 1.35)):
            ac_col = f"AC{sfx}"
            if row.get(ac_col, ""):
                row[ac_col] = scale_int(row[ac_col], ac_mult)

        # Scale Physical, Skill & Elemental Damage (El1..El3) progressively across Normal, Nightmare (+8%), and Hell (+18%)
        for sfx, prog in (("", 1.00), ("(N)", 1.08), ("(H)", 1.18)):
            for prefix in (
                "A1MinD", "A1MaxD", "A2MinD", "A2MaxD", "S1MinD", "S1MaxD",
                "El1MinD", "El1MaxD", "El2MinD", "El2MaxD", "El3MinD", "El3MaxD",
            ):
                col = f"{prefix}{sfx}"
                if row.get(col, ""):
                    row[col] = scale_int(row[col], dmg_mult * prog)

        # Calibrate Stamina-drain attacks (Swarms & Mosquitoes) to Castalia's ~110-160 Max Stamina pool
        # (prevents vanilla 100-600 * dmg_mult from wiping 100% of a player's bar in a single bite)
        for el_idx in (1, 2, 3):
            if row.get(f"El{el_idx}Type", "").strip().lower() == "stam":
                if base_id == "mosquito1":
                    stam_tiers = (("", "20", "35"), ("(N)", "30", "45"), ("(H)", "35", "55"))
                else:  # swarm1..5
                    stam_tiers = (("", "15", "25"), ("(N)", "20", "35"), ("(H)", "25", "40"))
                for sfx, smin, smax in stam_tiers:
                    row[f"El{el_idx}MinD{sfx}"] = smin
                    row[f"El{el_idx}MaxD{sfx}"] = smax

        # Scale Attack Rating progressively across Normal, Nightmare (+8%), and Hell (+15%)
        for sfx, prog in (("", 1.00), ("(N)", 1.08), ("(H)", 1.15)):
            for prefix in ("A1TH", "A2TH", "S1TH"):
                col = f"{prefix}{sfx}"
                if row.get(col, ""):
                    row[col] = scale_int(row[col], ar_mult * prog)

        # Scale Experience (3.84x — reduced 20% from 4.80x; Heavy Brutes get +25% to reward their 3.40x HP)
        xp_mult = float(cfg.get("pacing", {}).get("normal_monster_xp_multiplier", 3.84))
        if base_id in HEAVY_BRUTE_BASES:
            xp_mult *= 1.25
        for col in ("Exp", "Exp(N)", "Exp(H)"):
            row[col] = scale_int(row[col], xp_mult)

        # Apply 10%/20%/30% difficulty baseline with ±35%/±70% steps and 99% cap
        v_el, v_st, r_el, r_st = _apply_monster_resistances(row, base_id, mon_id)

        # Incorporeal Spirits & Insect Swarms Exception (wraith1..9, swarm1..5):
        # True diegetic Physical Immunity (ResDm=150% across N/NM/H), unbreakable by peak -43% co-op strip;
        # suppress custom `Res: Phys++` tag to avoid duplicating D2R's native "Immune to Physical" label.
        desc_r_el = r_el
        if base_id in {"wraith1", "swarm1"}:
            row["ResDm"] = "150"
            row["ResDm(N)"] = "150"
            row["ResDm(H)"] = "150"
            if desc_r_el == "Dm":
                desc_r_el = None

        # Elemental Skeleton Mages (fire/cold/ltng): also resist Poison (75/85/95%) alongside their element
        # Willowisps / Gloams (willowisp1..8): ethereal lightning spirits — Res: Ltng++ (75/85/95%), Phys (40/50/60%)
        res_el2, res_st2 = None, 0
        if base_id in {"skmage_fire1", "skmage_cold1", "skmage_ltng1"}:
            row["ResPo"] = "75"
            row["ResPo(N)"] = "85"
            row["ResPo(H)"] = "95"
            res_el2, res_st2 = "Po", 2
        elif base_id == "willowisp1":
            row["ResDm"] = "40"
            row["ResDm(N)"] = "50"
            row["ResDm(H)"] = "60"
            res_el2, res_st2 = "Dm", 1
            # Decouple Gloams from Sorceress's buffed Chain Lightning (use vanilla-scaled MonChainLightning)
            # and keep pack size to 1-2 eerie marsh lights instead of 2-3 overlapping beams.
            if row.get("Skill1") == "Chain Lightning":
                row["Skill1"] = "MonChainLightning"
            row["MinGrp"] = "1"
            row["MaxGrp"] = "2"

        # Giant Mosquitoes (mosquito1..4): fragile winged insects — also Weak: Physical (-30/-20/-10%) alongside Ltng
        vuln_el2, vuln_st2 = None, 0
        if base_id == "mosquito1":
            row["ResDm"] = "-30"
            row["ResDm(N)"] = "-20"
            row["ResDm(H)"] = "-10"
            vuln_el2, vuln_st2 = "Dm", 1

        # Populate concise custom affinity + tactical subtitle via DescStr (or clear DescStr if Neutral)
        assign_desc_str(row, v_el, desc_r_el, orig_desc, v_st, r_st, res_el2, res_st2, "", vuln_el2, vuln_st2)

        # Arcane Caster El1 Damage Floor (Normal/NM): Skeleton Mages & Tainted scale off tiny
        # Normal monlvl L-DM values; bring them into the ~9-11% Player HP/hit sweet spot without
        # altering Hell (except Poison Skeleton Mages, which were under-tuned across all 3 diffs).
        # Also raise SkeletonMage cast frequency (aip1: 35/65/85 -> 70/80/90) and tighten NM/Hell
        # aidel on Act 1-4 mages (15/15/15 -> 15/14/13; Act 5 mages keep their 15/13/12).
        if base_id in ("skmage_fire1", "skmage_cold1", "skmage_ltng1", "skmage_pois1"):
            row["aip1"] = "70"
            row["aip1(N)"] = "80"
            row["aip1(H)"] = "90"
            for _col, _cap in (("aidel(N)", 14), ("aidel(H)", 13)):
                if (row.get(_col) or "").isdigit() and int(row[_col]) > _cap:
                    row[_col] = str(_cap)
        if base_id == "skmage_fire1":
            row["El1MinD"], row["El1MaxD"] = "220", "360"
            row["El1MinD(N)"], row["El1MaxD(N)"] = "150", "340"
        elif base_id == "skmage_cold1":
            row["El1MinD"], row["El1MaxD"] = "190", "320"
            row["El1MinD(N)"], row["El1MaxD(N)"] = "130", "300"
        elif base_id == "skmage_ltng1":
            row["El1MinD"], row["El1MaxD"] = "130", "480"
            row["El1MinD(N)"], row["El1MaxD(N)"] = "90", "460"
        elif base_id == "skmage_pois1":
            row["El1MinD"], row["El1MaxD"] = "180", "220"
            row["El1MinD(N)"], row["El1MaxD(N)"] = "180", "220"
            row["El1MinD(H)"], row["El1MaxD(H)"] = "160", "200"
        elif base_id == "bighead1":
            row["El1MinD"], row["El1MaxD"] = "220", "320"
        elif base_id in ("succubus1", "succubuswitch1"):
            # Replace invisible A2 melee El1Type=mag with diegetic monprop `hit-skill` MonMagicMelee
            # (single bonespiritexplode + paladin_holybolt_impact_1 chime) at 1.33x total DPS (50/50 Phys/Mag).
            row["El1Mode"] = ""
            row["El1Type"] = ""
            for _sfx in ("", "(N)", "(H)"):
                row[f"El1Pct{_sfx}"] = ""
                row[f"El1MinD{_sfx}"] = ""
                row[f"El1MaxD{_sfx}"] = ""
                for _col in (f"A1MinD{_sfx}", f"A1MaxD{_sfx}"):
                    if (row.get(_col) or "").isdigit():
                        row[_col] = str(max(1, round(int(row[_col]) * 2 / 3)))
            if not (row.get("MonProp") or "").strip():
                row["MonProp"] = "succubus_magic_melee"
        elif base_id == "zealot1":
            # Stop Zakarum Zealots from fleeing when player is higher level / post-Orb:
            # swap AI=ZakarumZealot -> fearless melee CorruptRogue + 1.33x total DPS (50/50 Phys/Mag).
            row["AI"] = "CorruptRogue"
            for _sfx in ("", "(N)", "(H)"):
                row[f"aip1{_sfx}"] = "75"
                row[f"aip2{_sfx}"] = "12"
                row[f"aip3{_sfx}"] = "80"
                row[f"aip4{_sfx}"] = "90"
                for _col in (f"A1MinD{_sfx}", f"A1MaxD{_sfx}", f"A2MinD{_sfx}", f"A2MaxD{_sfx}"):
                    if (row.get(_col) or "").isdigit():
                        row[_col] = str(max(1, round(int(row[_col]) * 2 / 3)))
            if not (row.get("MonProp") or "").strip():
                row["MonProp"] = "zakarum_magic_melee"
        elif base_id == "wraith1":
            # Incorporeal ghosts: pure Magic melee (1% A1 physical floor so hit-skill fires cleanly
            # with ~0-1 physical HP loss; MonMagicMelee carries 100% of their HP damage).
            for _sfx in ("", "(N)", "(H)"):
                row[f"A1MinD{_sfx}"] = "1"
                row[f"A1MaxD{_sfx}"] = "1"
            if not (row.get("MonProp") or "").strip():
                row["MonProp"] = "wraith_magic_melee"
        elif base_id in ("doomknight1", "doomknight2"):
            for _sfx in ("", "(N)", "(H)"):
                for _col in (f"A1MinD{_sfx}", f"A1MaxD{_sfx}"):
                    if (row.get(_col) or "").isdigit():
                        row[_col] = str(max(1, round(int(row[_col]) * 2 / 3)))
            if not (row.get("MonProp") or "").strip():
                row["MonProp"] = "doomknight_magic_melee"

    # 5. Optional Exploration Dungeon Monsters:
    #    a) Clone the 34 remapped shared monsters/minions/spawns (src_id -> dst_id) preserving dst_id's Id and *hcIdx
    by_id = {r.get("Id", "").strip(): r for r in rows if r.get("Id", "").strip()}
    for src_id, dst_id in OPT_FULL_MONSTER_REMAP.items():
        src_r = by_id[src_id]
        dst_r = by_id[dst_id]
        keep_id = dst_r["Id"]
        keep_hc = dst_r.get("*hcIdx", "")
        for k, v in src_r.items():
            dst_r[k] = v
        dst_r["Id"] = keep_id
        dst_r["*hcIdx"] = keep_hc

    #    b) Scale all 55 Optional Dungeon monsters by +20% difficulty (1.20x HP, Damage, AR, Defense, XP),
    #       remap their minion1/minion2/spawn references, and assign '<TC> Opt' (+30% reward probability) TCs
    opt_tc_cols = (
        "TreasureClass", "TreasureClassChamp", "TreasureClassUnique",
        "TreasureClassDesecratedChamp", "TreasureClassDesecratedUnique",
        "TreasureClass(N)", "TreasureClassChamp(N)", "TreasureClassUnique(N)",
        "TreasureClassDesecratedChamp(N)", "TreasureClassDesecratedUnique(N)",
        "TreasureClass(H)", "TreasureClassChamp(H)", "TreasureClassUnique(H)",
        "TreasureClassDesecratedChamp(H)", "TreasureClassDesecratedUnique(H)",
    )
    opt_normal_level_overrides = {
        "cr_archer7": "7",     # Hole 1-2 exclusive (matches Hole aLv 7)
        "corruptrogue3": "9",  # Pit 1-2 exclusive (matches Pit aLv 9)
        "cr_archer8": "9",     # Pit 1-2 exclusive (matches Pit aLv 9)
    }
    for opt_id in OPTIONAL_DUNGEON_MONSTER_IDS:
        orow = by_id[opt_id]
        if opt_id in opt_normal_level_overrides:
            orow["Level"] = opt_normal_level_overrides[opt_id]
        for hcol in ("minHP", "maxHP", "MinHP(N)", "MaxHP(N)", "MinHP(H)", "MaxHP(H)"):
            if orow.get(hcol, ""):
                orow[hcol] = scale_int(orow[hcol], 1.20)
        for scol in (
            "AC", "AC(N)", "AC(H)",
            "Exp", "Exp(N)", "Exp(H)",
            "A1TH", "A2TH", "S1TH",
            "A1TH(N)", "A2TH(N)", "S1TH(N)",
            "A1TH(H)", "A2TH(H)", "S1TH(H)",
            "A1MinD", "A1MaxD", "A2MinD", "A2MaxD", "S1MinD", "S1MaxD",
            "El1MinD", "El1MaxD", "El2MinD", "El2MaxD", "El3MinD", "El3MaxD",
            "A1MinD(N)", "A1MaxD(N)", "A2MinD(N)", "A2MaxD(N)", "S1MinD(N)", "S1MaxD(N)",
            "El1MinD(N)", "El1MaxD(N)", "El2MinD(N)", "El2MaxD(N)", "El3MinD(N)", "El3MaxD(N)",
            "A1MinD(H)", "A1MaxD(H)", "A2MinD(H)", "A2MaxD(H)", "S1MinD(H)", "S1MaxD(H)",
            "El1MinD(H)", "El1MaxD(H)", "El2MinD(H)", "El2MaxD(H)", "El3MinD(H)", "El3MaxD(H)",
        ):
            if orow.get(scol, ""):
                orow[scol] = scale_int(orow[scol], 1.20)
        for mref_col in ("minion1", "minion2", "spawn"):
            mref_val = orow.get(mref_col, "").strip()
            if mref_val in OPT_FULL_MONSTER_REMAP:
                orow[mref_col] = OPT_FULL_MONSTER_REMAP[mref_val]
        for tcol in opt_tc_cols:
            tval = orow.get(tcol, "").strip()
            if tval and not tval.endswith(" Opt"):
                orow[tcol] = f"{tval} Opt"

    #    b2) Clone brute3 -> brute6 for Black Marsh so SuperUnique Treehead WoodFist (Class=brute3)
    #        in Dark Wood keeps his vanilla 2-3 Yeti minions while Black Marsh Unique Yetis lead goatman3.
    if "brute3" in by_id and "brute6" not in by_id:
        max_hcidx = max(
            (int(r["*hcIdx"]) for r in rows if (r.get("*hcIdx") or "").strip().isdigit()),
            default=0,
        )
        b6 = dict(by_id["brute3"])
        b6["Id"] = "brute6"
        b6["*hcIdx"] = str(max_hcidx + 1)
        b6["NextInClass"] = ""
        rows.append(b6)
        by_id["brute6"] = b6

    # Ensure Den of Evil's Gargantuan Beast (brute1) matches zombie1/fallenshaman1 Rarity=2
    # so tiny Den maps reliably spawn Brutes instead of rolling 0 Brute packs ~20% of the time.
    if "brute1" in by_id:
        by_id["brute1"]["Rarity"] = "2"

    #    c) Unique Heavy Brute Biome Retinues: leave PartyMin/PartyMax blank so normal spawns remain
    #       1-2 solo brutes, while Unique packs spawn 1 Hulk captain + in-zone co-spawner minions
    #       instead of 6-8 hulks. Frozen Horrors, Venom Lords, Giant Spiders, and cross-act brute4
    #       stay untouched as self-cloning packs.
    brute_unique_minions = {
        # Act 1-3 Yetis / Gargantuan Beasts (brute3 kept vanilla for Treehead WoodFist in Dark Wood)
        "brute1": "zombie1",              # 8 Den of Evil
        "brute2": "cr_archer6",           # 9/13 Cave 1-2 & 11/15 Hole 1-2 (Opt)
        "brute6": "goatman3",             # 6 Black Marsh (cloned from brute3)
        "brute5": "corruptrogue6",        # 95-96 Disused Fane & Forgotten Reliquary (Opt)
        # Act 2-4 Blunderbores / Urdars
        "blunderbore1": "sandraider3",    # 51-54 Harem 2 & Palace Cellar 1-3
        "blunderbore2": "scarab4",        # 66-73 Tal Rasha's Tombs & Duriel's Lair
        "blunderbore3": "vampire3",       # 100-102 Durance of Hate 1-3
        "blunderbore4": "doomknight2",    # 107 River of Flame
        # Act 3 Thorn Hulks (thornhulk3 kept vanilla for SuperUnique Stormtree)
        "thornhulk2": "frogdemon1",       # 77 Great Marsh
        "thornhulk4": "zealot2",          # 80 Kurast Bazaar
        # Act 4 Corpse Spitters
        "regurgitator1": "doomknight1",   # 105 Plains of Despair
        # Act 5 Snow Yetis / Abominables
        "snowyeti1": "succubus2",         # 116 Drifter Cavern (Opt)
        "snowyeti2": "deathmauler3",      # 115 Glacial Trail
        "snowyeti3": "reanimatedhorde6",  # 119 Icy Cellar (Opt)
        # Act 5 Blood Lords
        "bloodlord1": "deathmauler3",     # 118 Ancients' Way
        "bloodlord2": "reanimatedhorde3", # 122-124 Halls of Anguish / Pain / Vaught
        "bloodlord3": "imp2",             # 125 Abaddon (Opt)
        "bloodlord4": "minion9",          # 126 Pit of Acheron (Opt — Overseer's Enslaved)
        "bloodlord5": "reanimatedhorde5", # 128-129 Worldstone Keep 1 & 2
        "bloodlord6": "succubus2",        # 116 Drifter Cavern (Opt)
        "bloodlord7": "succubuswitch2",   # 130-131 Worldstone Keep 3 & Throne of Destruction
    }
    for b_id, m_id in brute_unique_minions.items():
        if b_id in by_id:
            by_id[b_id]["minion1"] = m_id
            by_id[b_id]["PartyMin"] = ""
            by_id[b_id]["PartyMax"] = ""
    if "bloodlord7" in by_id:
        by_id["bloodlord7"]["Level"] = "43"

    # Write allocated .tbl-backed DescStr entries to monsters.json and bnet.json
    pool_by_key = {k_name: (eid, src) for eid, k_name, src in desc_pool}
    m_updates: list[tuple[int, str, str]] = []
    b_updates: list[tuple[int, str, str]] = []
    for desc_text, k_name in text_to_key.items():
        eid, src = pool_by_key[k_name]
        m_updates.append((eid, k_name, desc_text))
        if src == "bnet.json":
            b_updates.append((eid, k_name, desc_text))

    # Blank "Aura Enchanted" (id=3218, monsteruniqueprop9), "Undead" (id=10077, UndeadDescriptX),
    # and "Demon" (id=10078, DemonID), and clear monstats DescStr so Castalia's native
    # UniqueSublinePanel renders ONE unified single line below every monster's health bar.
    for _r in rows:
        _r["DescStr"] = ""
    m_updates.append((3207, "uniquecursed", ""))
    m_updates.append((3216, "monsteruniqueprop7", ""))
    m_updates.append((3218, "monsteruniqueprop9", ""))
    m_updates.append((3221, "minion", ""))
    m_updates.append((10077, "UndeadDescriptX", ""))
    m_updates.append((10078, "DemonID", ""))

    m_entries = upsert_string_entries(read_strings_json("monsters.json"), m_updates)
    write_strings_json("monsters.json", m_entries)
    # Blank "Immune to Physical" (id=10085, strScaryMonDesc5) so Wraiths render "Immune: Phys"
    # cleanly on our unified single-line subline without overlapping vanilla text.
    update_mod_strings_json("ui.json", [(10085, "strScaryMonDesc5", "")])
    if b_updates:
        b_entries = upsert_string_entries(read_strings_json("bnet.json"), b_updates)
        write_strings_json("bnet.json", b_entries)

    return write_tsv("monstats.txt", headers, rows)


def build_monprop(cfg: dict) -> str:
    headers, rows = read_tsv("monprop.txt")
    by_id = {r.get("Id", ""): r for r in rows}

    def ensure_row(mid: str) -> dict:
        if mid not in by_id:
            nr = {h: "" for h in headers}
            nr["Id"] = mid
            nr["*eol"] = "0"
            rows.append(nr)
            by_id[mid] = nr
        return by_id[mid]

    def set_progressive_props(mid: str, prop_specs: list[tuple[str, str, str, str]]) -> None:
        r = ensure_row(mid)
        for idx, (prop_code, val_n, val_nm, val_h) in enumerate(prop_specs, start=1):
            for sfx, val in (("", val_n), (" (N)", val_nm), (" (H)", val_h)):
                r[f"prop{idx}{sfx}"] = prop_code
                r[f"min{idx}{sfx}"] = val
                r[f"max{idx}{sfx}"] = val

    # Act Capstone Bosses — Progressive Signature Properties across Normal -> Nightmare -> Hell
    set_progressive_props("andariel", [
        ("swing2",      "35", "45", "55"),  # +35%/45%/55% IAS
        ("move2",       "25", "35", "45"),  # +25%/35%/45% FRW
        ("pierce-pois", "15", "25", "35"),  # -15%/-25%/-35% Enemy Poison Resist
    ])
    set_progressive_props("duriel", [
        ("crush",       "50", "60", "70"),  # 50%/60%/70% Crushing Blow
        ("swing2",      "25", "35", "45"),  # +25%/35%/45% IAS
        ("deadly",      "25", "35", "45"),  # 25%/35%/45% Deadly Strike
    ])
    set_progressive_props("mephisto", [
        ("cast2",       "40", "50", "60"),  # +40%/50%/60% FCR
        ("swing2",      "40", "50", "60"),  # +40%/50%/60% IAS
        ("pierce-ltng", "15", "25", "35"),  # -15%/-25%/-35% Enemy Lightning Resist
        ("pierce-cold", "15", "25", "35"),  # -15%/-25%/-35% Enemy Cold Resist
    ])
    set_progressive_props("diablo", [
        ("deadly",      "40", "50", "60"),  # 40%/50%/60% Deadly Strike
        ("cast2",       "30", "40", "50"),  # +30%/40%/50% FCR
        ("pierce-fire", "15", "25", "35"),  # -15%/-25%/-35% Enemy Fire Resist
        ("pierce-ltng", "15", "25", "35"),  # -15%/-25%/-35% Enemy Lightning Resist
    ])
    set_progressive_props("baalcrab", [
        ("openwounds",  "45", "55", "65"),  # 45%/55%/65% Open Wounds
        ("crush",       "35", "45", "55"),  # 35%/45%/55% Crushing Blow
        ("cast2",       "30", "40", "50"),  # +30%/40%/50% FCR
    ])

    # Quest SuperUniques — Exaggerated Character-Specific Properties across Normal -> Nightmare -> Hell
    set_progressive_props("bloodraven", [
        ("swing2",      "30", "40", "50"),
        ("move2",       "25", "35", "45"),
        ("deadly",      "20", "30", "40"),
    ])
    set_progressive_props("griswold", [
        ("crush",       "35", "45", "55"),
        ("swing2",      "20", "30", "40"),
    ])
    set_progressive_props("smith", [
        ("crush",       "45", "55", "65"),
        ("swing2",      "30", "40", "50"),
        ("move2",       "20", "30", "40"),
    ])
    set_progressive_props("radament", [
        ("cast2",       "35", "45", "55"),
        ("pierce-pois", "15", "25", "35"),
    ])
    set_progressive_props("maggotqueen1", [
        ("pierce-pois", "20", "30", "40"),
        ("openwounds",  "35", "45", "55"),
    ])
    set_progressive_props("summoner", [
        ("cast2",       "40", "50", "60"),
        ("pierce-cold", "15", "25", "35"),
        ("pierce-fire", "15", "25", "35"),
    ])
    set_progressive_props("izual", [
        ("crush",       "40", "50", "60"),
        ("swing2",      "30", "40", "50"),
        ("pierce-cold", "20", "30", "40"),
    ])
    set_progressive_props("hephasto", [
        ("crush",       "45", "55", "65"),
        ("deadly",      "30", "40", "50"),
        ("swing2",      "25", "35", "45"),
    ])
    set_progressive_props("nihlathakboss", [
        ("cast2",       "35", "45", "55"),
        ("pierce-fire", "15", "25", "35"),
    ])

    r_trap = ensure_row("ass_trap")
    for sfx in ("", " (N)", " (H)"):
        r_trap[f"prop1{sfx}"] = "aura"
        r_trap[f"par1{sfx}"] = "Ass Trap Charge Consume"
        r_trap[f"min1{sfx}"] = "1"
        r_trap[f"max1{sfx}"] = "1"

    # Register the item_openwounds event callback on infernosentry with baseline -1 (<= 0%, matching vanilla druidhawk stupidity -1 -1)
    # so Fire Trauma's passivestat3 (+51 at 3 charges) activates 50% Open Wounds only when deployed with 3 Tiger Strike charges.
    r_inf = ensure_row("infernosentry")
    for sfx in ("", " (N)", " (H)"):
        r_inf[f"prop1{sfx}"] = "openwounds"
        r_inf[f"min1{sfx}"] = "-1"
        r_inf[f"max1{sfx}"] = "-1"

    # Diegetic melee Magic-damage proc for Succubi & Sirens (100% hit-skill MonMagicMelee:
    # L1 Normal = 32-48 Mag, L5 NM = 80-120 Mag, L10 Hell = 148-222 Mag + bonespiritexplode + chime).
    import csv as _csv
    import os as _os
    from mod_builder.common import MOD_EXCEL as _MOD_EXCEL

    mon_magic_sid = "461"
    mod_skills_p = _os.path.join(_MOD_EXCEL, "skills.txt")
    if _os.path.isfile(mod_skills_p):
        with open(mod_skills_p, newline="", encoding="utf-8", errors="replace") as _sf:
            for _sr in _csv.DictReader(_sf, delimiter="\t"):
                if (_sr.get("skill") or "").strip() == "MonMagicMelee" and (_sr.get("*Id") or "").strip().isdigit():
                    mon_magic_sid = _sr["*Id"].strip()
                    break
    # Diegetic melee Magic-damage procs (100% hit-skill MonMagicMelee -> bonespiritexplode + chime)
    # Wraiths: pure Magic melee (~0-1 Phys); Zealot/DoomKnight/Succubus: 0.67x Phys + 0.67x Mag = 1.33x vanilla (50/50 split).
    for mp_id, lv_n, lv_nm, lv_h in (
        ("wraith_magic_melee",     "2", "7", "12"),  # Pure Magic: 14-22 / 44-72 / 98-154 Mag
        ("zakarum_magic_melee",    "1", "4", "9"),   # 50/50:      8-12  / 26-42 / 62-100 Mag
        ("doomknight_magic_melee", "2", "6", "11"),  # 50/50:      14-22 / 38-62 / 86-136 Mag
        ("succubus_magic_melee",   "1", "4", "9"),   # 50/50:      8-12  / 26-42 / 62-100 Mag
    ):
        sr_mag = ensure_row(mp_id)
        for sfx, slvl in (("", lv_n), (" (N)", lv_nm), (" (H)", lv_h)):
            sr_mag[f"prop1{sfx}"] = "hit-skill"
            sr_mag[f"chance1{sfx}"] = "100"
            sr_mag[f"par1{sfx}"] = mon_magic_sid
            sr_mag[f"min1{sfx}"] = "100"
            sr_mag[f"max1{sfx}"] = slvl

    return write_tsv("monprop.txt", headers, rows)


def build_monumod(cfg: dict) -> str:
    """
    Configure Unique, Champion, and Minion global stat multipliers in monumod.txt (`constants` column)
    so elite packs scale UP progressively across Normal -> Nightmare -> Hell instead of shrinking
    as in vanilla (where Unique HP % drops 300 -> 200 -> 100 and Champion HP % drops 200 -> 150 -> 100).
    All Unique/Champion mod weights (`upick`/`cpick`) and exclusions remain 100% vanilla.
    """
    headers, rows = read_tsv("monumod.txt")
    progressive_constants = {
        "1":  "60",   # Minion HitPoints % Bonus (Normal)      [Vanilla: 100]
        "2":  "70",   # Minion HitPoints % Bonus (Nightmare)   [Vanilla: 75]
        "3":  "80",   # Minion HitPoints % Bonus (Hell)        [Vanilla: 50]
        "4":  "110",  # Champion HitPoints % Bonus (Normal)    [Vanilla: 200]
        "5":  "130",  # Champion HitPoints % Bonus (Nightmare) [Vanilla: 150]
        "6":  "150",  # Champion HitPoints % Bonus (Hell)      [Vanilla: 100]
        "7":  "160",  # Unique HitPoints % Bonus (Normal)      [Vanilla: 300]
        "8":  "190",  # Unique HitPoints % Bonus (Nightmare)   [Vanilla: 200]
        "9":  "220",  # Unique HitPoints % Bonus (Hell)        [Vanilla: 100]
        "10": "110",  # Champion Attack Rating % Bonus         [Vanilla: 75]
        "11": "135",  # Champion Damage % Bonus                [Vanilla: 100]
        "12": "85",   # Minion Attack Rating % Bonus           [Vanilla: 50]
        "13": "150",  # Unique Attack Rating % Bonus           [Vanilla: 100]
        "14": "100",  # Minion Strong % Bonus                  [Vanilla: 75]
        "15": "185",  # Unique Strong % Bonus                  [Vanilla: 150]
    }
    for row in rows:
        uid = row.get("id", "").strip()
        if uid in progressive_constants:
            row["constants"] = progressive_constants[uid]
        # Castalia v1.2.0 Unique Archetype Director:
        # Restrict random Unique affix rolls strictly to Aura Enchanted (id=30, blanked HUD string)
        # so 100% of random Uniques invoke EncounterService::decideAura (which suppresses the visible
        # aura and assigns 1 of 10 canonical Castalia archetypes). Champion weights remain vanilla.
        if uid == "30":
            row["upick"] = "6"
            row["upick (N)"] = "6"
            row["upick (H)"] = "6"
        else:
            if row.get("upick", "").strip():
                row["upick"] = ""
            if row.get("upick (N)", "").strip():
                row["upick (N)"] = ""
            if row.get("upick (H)", "").strip():
                row["upick (H)"] = ""
    return write_tsv("monumod.txt", headers, rows)


def build_superuniques(cfg: dict) -> str:
    headers, rows = read_tsv("superuniques.txt")
    baal_waves = {
        "Baal Subject 1": ("4", "4", "9",  "8"),   # Colenzo: 4 Warped Shamans, Fire Enchanted + Magic Resistant
        "Baal Subject 2": ("2", "2", "23", "8"),   # Achmel: 2 Greater Mummies, Poison Enchanted + Magic Resistant
        "Baal Subject 3": ("3", "3", "17", "6"),   # Bartuc: 3 Council High Priests, Lightning Enchanted + Extra Fast
        "Baal Subject 4": ("3", "3", "6",  "27"),  # Ventar: 3 Venom Lords, Extra Fast + Spectral Hit
        "Baal Subject 5": ("3", "3", "5",  "27"),  # Lister: 3 Minions of Destruction, Extra Strong + Spectral Hit
    }
    # Give single-mod SuperUniques a thematic second modifier so every SuperUnique
    # has at least 2 baseline elite modifiers (plus Nightmare/Hell random bonuses)
    thematic_second_mod = {
        "Corpsefire":         "5",   # Spectral Hit + Extra Strong
        "Coldcrow":           "26",  # Cold Enchanted + Multiple Shot
        "The Countess":       "6",   # Fire Enchanted + Extra Fast
        "Griswold":           "5",   # Cursed + Extra Strong
        "The Smith":          "6",   # Extra Strong + Extra Fast
        "Radament":           "8",   # Extra Fast + Magic Resistant
        "The Summoner":       "9",   # Extra Strong + Fire Enchanted
        "Taintbreeder":       "6",   # Magic Resistant + Extra Fast
        "Grand Vizier of Chaos": "8",  # Extra Strong + Fire Enchanted + Magic Resistant (via Mod2 if open)
        "Siege Boss":         "28",  # Extra Strong + Stone Skin
        "Ancient Barbarian 1": "5",  # Talic: Extra Fast + Extra Strong
        "Ancient Barbarian 2": "28", # Madawc: Shout + Stone Skin
        "Ancient Barbarian 3": "27", # Korlic: Leap Attack + Spectral Hit
        "Bonesaw Breaker":    "6",   # Extra Strong + Magic Resistant + Extra Fast
        "Dac Farren":         "5",   # Cold Enchanted + Extra Strong
        "Megaflow Rectifier": "27",  # Eldritch: Extra Fast + Spectral Hit
        "Eyeback Unleashed":  "27",  # Extra Strong + Extra Fast + Spectral Hit
        "Threash Socket":     "5",   # Cursed + Extra Strong
        "Pindleskin":         "6",   # Fire Enchanted + Extra Fast
        "Snapchip Shatter":   "5",   # Cursed + Cold Enchanted + Extra Strong
        "Sharp Tooth Sayer":  "5",   # Extra Fast + Extra Strong
        "Frozenstein":        "5",   # Cold Enchanted + Mana Burn + Extra Strong
    }
    for row in rows:
        su = row.get("Superunique", "").strip()
        if su in baal_waves:
            mn, mx, mod1, mod2 = baal_waves[su]
            row["MinGrp"] = mn
            row["MaxGrp"] = mx
            row["Mod1"] = mod1
            row["Mod2"] = mod2
        else:
            # Cap oversized Superunique minion packs (e.g. 8-9 minions -> 3-4) for solo play
            mn = parse_int(row.get("MinGrp", ""))
            mx = parse_int(row.get("MaxGrp", ""))
            if mn > 3:
                row["MinGrp"] = str(max(2, (mn + 1) // 2))
            if mx > 4:
                row["MaxGrp"] = str(max(3, (mx + 1) // 2))

            if su in thematic_second_mod:
                new_mod = thematic_second_mod[su]
                if not row.get("Mod2") or row.get("Mod2") == "0":
                    row["Mod2"] = new_mod
                elif (not row.get("Mod3") or row.get("Mod3") == "0") and row.get("Mod1") != new_mod and row.get("Mod2") != new_mod:
                    row["Mod3"] = new_mod

            if su == "Corpsefire":
                row["TC"] = "Corpsefire"

            # Disambiguate Non-Optional vs Optional Dungeon SuperUnique Classes & TCs:
            if su == "Treehead WoodFist":
                row["Class"] = "brute3"
            elif su == "The Countess":
                row["Class"] = "corruptrogue4"
            elif su in ("Coldcrow", "Bonebreak", "Snapchip Shatter"):
                cur_cls = row.get("Class", "").strip()
                if cur_cls in OPT_FULL_MONSTER_REMAP:
                    row["Class"] = OPT_FULL_MONSTER_REMAP[cur_cls]
                for tc_col in ("TC", "TC Desecrated", "TC(N)", "TC(N) Desecrated", "TC(H)", "TC(H) Desecrated"):
                    tval = row.get(tc_col, "").strip()
                    if tval and not tval.endswith(" Opt"):
                        row[tc_col] = f"{tval} Opt"

        if row.get("Class", "").strip():
            # Castalia v1.2 SuperUnique Dual-Archetype Director:
            # Route 100% of SuperUniques through EncounterService::decideAura (monumod 30)
            # and strip vanilla Mod1..3 so zero vanilla affix strings overlap the unified HUD.
            row["Mod1"] = "30"
            row["Mod2"] = "0"
            row["Mod3"] = "0"

    return write_tsv("superuniques.txt", headers, rows)


# ============================================================================
# 3. MONEQUIP.TXT — 4-Tier Custom Unique Equipment for Valkyrie & Shadows
# ============================================================================

def build_monequip(cfg: dict) -> str:
    headers, rows = read_tsv("monequip.txt")
    kept_rows = [
        r for r in rows
        if r.get("monster", "").strip() not in ("valkyrie", "shadowwarrior", "shadowmaster")
    ]

    def make_eq(mon: str, lvl: str, loc1: str, item1: str, loc2: str = "", item2: str = "") -> dict:
        r = {h: "" for h in headers}
        r["monster"] = mon
        r["oninit"] = "1"
        r["level"] = lvl
        r["item1"], r["loc1"], r["mod1"] = item1, loc1, "7"
        if item2:
            r["item2"], r["loc2"], r["mod2"] = item2, loc2, "7"
        r["*eol"] = "0"
        return r

    # Descending level order per monster & slot (27 -> 16 -> 8 -> 1) as required by D2R monequip evaluation
    summon_rows = [
        # Valkyrie: Weapon (rarm: vk4..vk1), Body Armor (tors: va4..va1), Helm (head: vh4..vh1)
        make_eq("valkyrie", "27", "rarm", "vk4", "tors", "va4"),
        make_eq("valkyrie", "16", "rarm", "vk3", "tors", "va3"),
        make_eq("valkyrie", "8",  "rarm", "vk2", "tors", "va2"),
        make_eq("valkyrie", "1",  "rarm", "vk1", "tors", "va1"),
        make_eq("valkyrie", "27", "head", "vh4"),
        make_eq("valkyrie", "16", "head", "vh3"),
        make_eq("valkyrie", "8",  "head", "vh2"),
        make_eq("valkyrie", "1",  "head", "vh1"),
        # Shadow Warrior: Main Claw (rarm: sw4..sw1), Off Claw (larm: so4..so1), Armor (tors: sa4..sa1), Helm (head: sh4..sh1)
        make_eq("shadowwarrior", "27", "rarm", "sw4", "larm", "so4"),
        make_eq("shadowwarrior", "16", "rarm", "sw3", "larm", "so3"),
        make_eq("shadowwarrior", "8",  "rarm", "sw2", "larm", "so2"),
        make_eq("shadowwarrior", "1",  "rarm", "sw1", "larm", "so1"),
        make_eq("shadowwarrior", "27", "tors", "sa4", "head", "sh4"),
        make_eq("shadowwarrior", "16", "tors", "sa3", "head", "sh3"),
        make_eq("shadowwarrior", "8",  "tors", "sa2", "head", "sh2"),
        make_eq("shadowwarrior", "1",  "tors", "sa1", "head", "sh1"),
        # Shadow Master: Main Claw (rarm: sw4..sw1), Off Claw (larm: so4..so1), Armor (tors: sa4..sa1), Helm (head: sh4..sh1)
        make_eq("shadowmaster", "27", "rarm", "sw4", "larm", "so4"),
        make_eq("shadowmaster", "16", "rarm", "sw3", "larm", "so3"),
        make_eq("shadowmaster", "8",  "rarm", "sw2", "larm", "so2"),
        make_eq("shadowmaster", "1",  "rarm", "sw1", "larm", "so1"),
        make_eq("shadowmaster", "27", "tors", "sa4", "head", "sh4"),
        make_eq("shadowmaster", "16", "tors", "sa3", "head", "sh3"),
        make_eq("shadowmaster", "8",  "tors", "sa2", "head", "sh2"),
        make_eq("shadowmaster", "1",  "tors", "sa1", "head", "sh1"),
    ]

    return write_tsv("monequip.txt", headers, kept_rows + summon_rows)


# ============================================================================
# 4. DIFFICULTYLEVELS.TXT — Boss vs Merc/Pet Multipliers & Static Field
# ============================================================================

def build_difficultylevels(cfg: dict) -> str:
    headers, rows = read_tsv("difficultylevels.txt")
    static_mins = {"Normal": "25", "Nightmare": "33", "Hell": "50"}
    elite_dmg_bonus = {"Normal": "100", "Nightmare": "110", "Hell": "120"}
    monster_skill_bonus = {"Normal": "0", "Nightmare": "7", "Hell": "14"}
    for row in rows:
        name = row.get("Name", "").strip()
        if name not in static_mins:
            continue
        row["PrimeEvilDamagePercentVSMercenary"] = "125"
        row["PrimeEvilDamagePercentVSPet"] = "175"
        row["MercenaryDamagePercentVSBoss"] = "50"
        row["StaticFieldMin"] = static_mins[name]
        row["UniqueDamageBonus"] = elite_dmg_bonus[name]
        row["ChampionDamageBonus"] = elite_dmg_bonus[name]
        row["MonsterSkillBonus"] = monster_skill_bonus[name]
        # Ensure Blacksmith's Malus (bml) in the co-opted Gambling UI always spawns as Magic (0% Rare/Set/Unique)
        row["GambleRare"] = "0"
        row["GambleSet"] = "0"
        row["GambleUnique"] = "0"
        row["GambleUber"] = "0"
        row["GambleUltra"] = "0"

    return write_tsv("difficultylevels.txt", headers, rows)


# ============================================================================
# 5. HIRELING.TXT — 4 Distinct Mercenary Act Identities
# ============================================================================

def build_hireling(cfg: dict) -> str:
    headers, rows = read_tsv("hireling.txt")

    def set_skill(row: dict, idx: int, skill: str, mode: str, chance: str, par: str, lvl: str, lvlperlvl: str) -> None:
        row[f"Skill{idx}"] = skill
        row[f"Mode{idx}"] = mode
        row[f"Chance{idx}"] = chance
        row[f"ChancePerLvl{idx}"] = par
        row[f"Level{idx}"] = lvl
        row[f"LvlPerLvl{idx}"] = lvlperlvl

    def clear_skill(row: dict, idx: int) -> None:
        set_skill(row, idx, "", "", "", "", "", "")

    # Act 2 9-Aura Matrix mapped by Hireling Id:
    #   Normal (Diff 1):    Id 6 = Prayer,     Id 7 = Defiance,    Id 8 = Blessed Aim
    #   Nightmare (Diff 2): Id 9/30 = Cleansing, Id 10/31 = Holy Freeze, Id 11/32 = Vigor
    #   Hell (Diff 3):      Id 12/33 = Thorns,   Id 13/34 = Salvation, Id 14/35 = Redemption
    act2_by_id = {
        "6":  ("Prayer",      "skillname99",  "Prayer-Normal"),
        "7":  ("Defiance",    "skillname104", "Defiance-Normal"),
        "8":  ("Blessed Aim", "skillname108", "BlessedAim-Normal"),
        "9":  ("Cleansing",   "skillname109", "Cleansing-Nightmare"),
        "30": ("Cleansing",   "skillname109", "Cleansing-Nightmare"),
        "10": ("Holy Freeze", "skillname114", "HolyFreeze-Nightmare"),
        "31": ("Holy Freeze", "skillname114", "HolyFreeze-Nightmare"),
        "11": ("Vigor",       "skillname115", "Vigor-Nightmare"),
        "32": ("Vigor",       "skillname115", "Vigor-Nightmare"),
        "12": ("Thorns",      "skillname103", "Thorns-Hell"),
        "33": ("Thorns",      "skillname103", "Thorns-Hell"),
        "13": ("Salvation",   "skillname125", "Salvation-Hell"),
        "34": ("Salvation",   "skillname125", "Salvation-Hell"),
        "14": ("Redemption",  "skillname124", "Redemption-Hell"),
        "35": ("Redemption",  "skillname124", "Redemption-Hell"),
    }

    phys_rogue_templates = []

    for row in rows:
        hid = row.get("Id", "").strip()
        ver = row.get("Version", "").strip()
        act = row.get("Act", "").strip()
        diff = row.get("Difficulty", "").strip()
        sub = row.get("*SubType", "").strip()

        # Global Mercenary Survivability Buff (+25% HP, +25% Def) + Rescaled Resistance Curve (+0.75%/lvl = 3/4% per lvl for 10-slot gear balance)
        row["HP"] = scale_int(row["HP"], 1.25)
        row["HP/Lvl"] = scale_int(row["HP/Lvl"], 1.25)
        row["Defense"] = scale_int(row["Defense"], 1.25)
        row["Def/Lvl"] = scale_int(row["Def/Lvl"], 1.25)
        lvl_base = parse_int(row.get("Level", "1"), 1)
        base_res = str((lvl_base * 3) // 4)
        for res_col in ("ResistFire", "ResistCold", "ResistLightning", "ResistPoison"):
            row[res_col] = base_res
            row[f"{res_col}/Lvl"] = "3"

        # 1. Act 1 Rogue Scouts: Clean, curse-free Amazon kits
        #    - Fire (Id 0/2/4): Inner Sight + Fire Arrow + Exploding Arrow
        #    - Ice  (Id 1/3/5): Slow Missiles + Cold Arrow + Freezing Arrow (smooth monotonic curve)
        if act == "1":
            s1_lvl = "4" if lvl_base < 30 else ("12" if lvl_base < 60 else "22")
            s3_lvl = "4" if lvl_base < 30 else ("7" if lvl_base < 60 else "12")
            if hid in ("0", "2", "4") or "Fire" in sub:
                if ver == "100":
                    phys_rogue_templates.append(dict(row))
                set_skill(row, 1, "Inner Sight", "4", "15", "0", s1_lvl, "10")
                set_skill(row, 2, "Fire Arrow", "4", "55", "0", s1_lvl, "10")
                set_skill(row, 3, "Exploding Arrow", "4", "30", "0", s3_lvl, "5")
            elif hid in ("1", "3", "5") or "Ice" in sub or "Cold" in sub:
                set_skill(row, 1, "Slow Missiles", "4", "15", "0", s1_lvl, "10")
                set_skill(row, 2, "Cold Arrow", "4", "55", "0", s1_lvl, "10")
                set_skill(row, 3, "Freezing Arrow", "4", "30", "0", s3_lvl, "5")
            clear_skill(row, 4)
            clear_skill(row, 5)

        # 2. Act 2 Desert Mercenaries: 9 Distinct Utility/Defensive Auras (3 per Difficulty) + Dodge Passive
        #    Uniform Jab, Aura & Dodge skill-level curves across all duplicate NM/Hell ID pairs.
        elif act == "2":
            aura, hdesc, new_sub = act2_by_id.get(hid, ("Prayer", "skillname99", sub))
            jab_lvl = "4" if lvl_base < 35 else ("14" if lvl_base < 65 else "24")
            aura_lvl = "4" if lvl_base < 35 else ("11" if lvl_base < 65 else "18")
            aura_lpl = "7" if lvl_base < 65 else "0"
            dodge_lvl = "4" if lvl_base < 35 else ("8" if lvl_base < 65 else "12")
            dodge_lpl = "4" if lvl_base < 65 else "0"
            set_skill(row, 1, "Jab", "14", "70", "4", jab_lvl, "10")
            row["*SubType"] = new_sub
            row["HireDesc"] = hdesc
            set_skill(row, 2, aura, "1", "100", "0", aura_lvl, aura_lpl)
            set_skill(row, 3, "Dodge", "5", "0", "0", dodge_lvl, dodge_lpl)
            clear_skill(row, 4)
            clear_skill(row, 5)

        # 3. Act 3 Iron Wolves: Mutually-synergizing 3-spell triangles (50 / 33 / 17 weights, zero hidden mastery)
        #    Sorceress specs read .lvl synergies automatically when maxstamina == 0 (mercenaries).
        elif act == "3":
            row["HP"] = scale_int(row["HP"], 1.15)
            row["Defense"] = scale_int(row["Defense"], 1.20)
            row["DefaultChance"] = "1"
            s1_lvl = "5" if lvl_base < 40 else ("15" if lvl_base < 68 else "24")
            s2_lvl = "4" if lvl_base < 40 else ("13" if lvl_base < 68 else "22")
            s3_lvl = "4" if lvl_base < 40 else ("12" if lvl_base < 68 else "20")
            if hid in ("15", "18", "21") or "Fire" in sub:
                set_skill(row, 1, "Fire Bolt", "7", "50", "0", s1_lvl, "9")
                set_skill(row, 2, "Fire Ball", "7", "33", "0", s2_lvl, "8")
                set_skill(row, 3, "Inferno", "7", "17", "0", s3_lvl, "8")
            elif hid in ("16", "19", "22") or "Cold" in sub:
                set_skill(row, 1, "Ice Bolt", "7", "50", "0", s1_lvl, "9")
                set_skill(row, 2, "Frost Nova", "7", "33", "0", s2_lvl, "8")
                set_skill(row, 3, "Glacial Spike", "7", "17", "0", s3_lvl, "8")
            elif hid in ("17", "20", "23") or "Ltng" in sub:
                set_skill(row, 1, "Lightning", "7", "50", "0", s1_lvl, "9")
                set_skill(row, 2, "Nova", "7", "33", "0", s2_lvl, "8")
                set_skill(row, 3, "Chain Lightning", "7", "17", "0", s3_lvl, "8")
            clear_skill(row, 4)
            clear_skill(row, 5)

        # 4. Act 5 Barbarian Warriors: Heavy melee bruisers (no Battle Orders; uniform 2H & 1H curves)
        elif act == "5":
            atk_lvl = "6" if lvl_base < 45 else ("12" if lvl_base < 68 else "18")
            atk_lpl = "8" if lvl_base < 68 else "0"
            aura_lvl = "5" if lvl_base < 45 else ("10" if lvl_base < 68 else "15")
            aura_lpl = "6" if lvl_base < 68 else "0"
            if hid in ("24", "25", "26", "27", "28", "29"):
                # 2H Barbarian: Strike (S1) + Concentrate (S2) + Might (N) / Concentration (NM/H) (S3)
                aura, hdesc = ("Might", "skillname98") if diff == "1" else ("Concentration", "skillname113")
                row["HireDesc"] = hdesc
                set_skill(row, 1, "Bash", "4", "55", "0", atk_lvl, atk_lpl)
                set_skill(row, 2, "Concentrate", "4", "45", "0", atk_lvl, atk_lpl)
                set_skill(row, 3, aura, "1", "100", "0", aura_lvl, aura_lpl)
                clear_skill(row, 4)
                clear_skill(row, 5)
            elif hid in ("36", "37", "38"):
                # 1H Frenzy Barbarian: Frenzy (S1) + Flurry (S2) + Might (N) / Fanaticism (NM/H) (S3)
                aura, hdesc = ("Might", "skillname98") if diff == "1" else ("Fanaticism", "skillname122")
                row["HireDesc"] = hdesc
                set_skill(row, 1, "Frenzy", "4", "55", "0", atk_lvl, atk_lpl)
                set_skill(row, 2, "Double Swing", "4", "45", "0", atk_lvl, atk_lpl)
                set_skill(row, 3, aura, "1", "100", "0", aura_lvl, aura_lpl)
                clear_skill(row, 4)
                clear_skill(row, 5)

    # Append Physical Bowazon Act 1 Rogue Scout rows (Id 39, 40, 41 for N, NM, H — pure physical DPS, zero curses)
    diff_info = {
        "1": ("39", "Normal"),
        "2": ("40", "Nightmare"),
        "3": ("41", "Hell"),
    }
    for tmpl in phys_rogue_templates:
        diff = tmpl["Difficulty"].strip()
        new_id, diff_name = diff_info.get(diff, ("39", "Normal"))
        nr = dict(tmpl)
        nr["Id"] = new_id
        nr["*SubType"] = f"PhysBow - {diff_name}"
        nr["HireDesc"] = "skillname12"
        lvl_base = parse_int(tmpl.get("Level", "1"), 1)
        s1_lvl = "4" if lvl_base < 30 else ("12" if lvl_base < 60 else "22")
        s2_lvl = "4" if lvl_base < 30 else ("7" if lvl_base < 60 else "12")
        set_skill(nr, 1, "Multiple Shot", "4", "55", "0", s1_lvl, "10")
        set_skill(nr, 2, "Strafe", "4", "45", "0", s2_lvl, "5")
        set_skill(nr, 3, "Critical Strike", "5", "0", "0", s2_lvl, "5")
        clear_skill(nr, 4)
        clear_skill(nr, 5)
        rows.append(nr)

    return write_tsv("hireling.txt", headers, rows)


# ============================================================================
# 6. EXPERIENCE.TXT & CHARSTATS.TXT — Solo Level 1-99 Curve & Class Stats
# ============================================================================

def build_experience(cfg: dict) -> str:
    headers, rows = read_tsv("experience.txt")
    for row in rows:
        lvl_str = row.get("Level", "").strip()
        if not lvl_str.isdigit():
            continue
        lvl = int(lvl_str)
        cur_ratio = parse_int(row.get("ExpRatio", "1024"))
        # Early Normal XP taper (Levels 1-14) so parties clearing Act 1 side dungeons arrive at
        # Stony Field ~Lvl 5-6 and Andariel ~Lvl 13-14 (matching Act 2 Normal MonLvl 13-14).
        if 1 <= lvl <= 5:
            row["ExpRatio"] = "512"
        elif 6 <= lvl <= 10:
            row["ExpRatio"] = "640"
        elif 11 <= lvl <= 14:
            row["ExpRatio"] = "768"
        elif 68 <= lvl <= 75:
            row["ExpRatio"] = str(max(cur_ratio, 768))
        elif 76 <= lvl <= 80:
            row["ExpRatio"] = str(max(cur_ratio, 576))
        elif 81 <= lvl <= 85:
            row["ExpRatio"] = str(max(cur_ratio, 448))
        elif 86 <= lvl <= 90:
            row["ExpRatio"] = str(max(cur_ratio, 320))
        elif 91 <= lvl <= 95:
            row["ExpRatio"] = str(max(cur_ratio, 192))
        elif 96 <= lvl <= 98:
            row["ExpRatio"] = str(max(cur_ratio, 112))

    return write_tsv("experience.txt", headers, rows)


def build_charstats(cfg: dict) -> str:
    headers, rows = read_tsv("charstats.txt")
    playable = {"Amazon", "Sorceress", "Necromancer", "Paladin", "Barbarian", "Druid", "Assassin", "Warlock"}
    for row in rows:
        cls = row.get("class", "").strip()
        if not cls or cls == "Expansion":
            continue

        if cls == "Sorceress":
            # Sorceress skill tabs reordered left-to-right: Fire (Page 3) -> Cold (Page 2) -> Lightning (Page 1)
            row["StrSkillTab1"] = "StrSklTabItem14"  # Page 1 = Lightning Skills
            row["StrSkillTab2"] = "StrSklTabItem13"  # Page 2 = Cold Skills
            row["StrSkillTab3"] = "StrSklTabItem15"  # Page 3 = Fire Skills

        # Starter Equipment Only in charstats.txt:
        # Keep each class's equipped starter weapon/shield (`rarm`/`larm`) and 4x Belt hp1,
        # while castalia.dll (ItemService) spawns the unified grid (cc1..cc4, extra hp/mp/vps,
        # 4x isc, cwg Letter, and Expedition est) identically for in-game & Launcher characters.
        if cls in playable:
            preserved = []
            for i in range(1, 11):
                c = row.get(f"item{i}", "").strip()
                loc = row.get(f"item{i}loc", "").strip()
                if not c or c == "0":
                    continue
                if loc in ("rarm", "larm"):
                    preserved.append((c, loc, row.get(f"item{i}count", "1") or "1", row.get(f"item{i}quality", "2") or "2"))
                elif c == "hp1":
                    preserved.append(("hp1", loc, "4", row.get(f"item{i}quality", "2") or "2"))
            for i in range(1, 11):
                if i <= len(preserved):
                    c, loc, cnt, qual = preserved[i - 1]
                    row[f"item{i}"] = c
                    row[f"item{i}loc"] = loc
                    row[f"item{i}count"] = cnt
                    if f"item{i}quality" in row:
                        row[f"item{i}quality"] = qual
                else:
                    row[f"item{i}"] = ""
                    row[f"item{i}loc"] = ""
                    row[f"item{i}count"] = ""
                    if f"item{i}quality" in row:
                        row[f"item{i}quality"] = ""

        if cls not in playable:
            continue

        # 1. 2 Skill Points per Level-Up
        row["SkillsPerLevel"] = "2"

        # 2. Double previous mod LifePerLevel (2 * 1.75x = 3.5x vanilla -> +7.00 HP/lvl for Barb/Pal/Ama/Ass/War,
        #    +5.00 HP/lvl for Nec/Dru, +3.50 HP/lvl for Sorc) & restore vanilla LifePerVitality (1.0x)
        row["LifePerLevel"] = str(int(scale_int(row["LifePerLevel"], 1.75)) * 2)

        # 3. Double previous mod ManaPerLevel (2 * 0.75x = 1.5x vanilla -> +1.50 Mana/lvl for Barb,
        #    +2.00 Mana/lvl for Pal/Ama/Ass/War, +3.00 Mana/lvl for Sorc/Nec/Dru), restore vanilla ManaPerMagic (1.0x),
        #    and keep slower base ManaRegen (160s for full bar)
        row["ManaPerLevel"] = str(int(scale_int(row["ManaPerLevel"], 0.75)) * 2)
        row["ManaRegen"] = "160"

        # 4. Tactical Stamina Curve & +11% Base Run Velocity (9 -> 10 sub-tiles/sec, keeping WalkVelocity at 6)
        row["RunVelocity"] = "10"
        row["StaminaPerLevel"] = "2"
        row["StaminaPerVitality"] = "3"
        row["RunDrain"] = "15" if cls == "Assassin" else "20"

        # 5. Standardized 100% Potion Scaling so hp1..hp5 / mp1..mp5 restore their exact stated cap over 3 seconds
        row["HealthPotionPercent"] = "100"
        row["ManaPotionPercent"] = "100"

        # 6. Lower Base LightRadius (13 -> 8) so stacking +Light Radius gear has +10 headroom (up to 18)
        #    and -Light Radius tradeoffs (Greathelms) carry real tactical weight.
        row["LightRadius"] = "8"


    return write_tsv("charstats.txt", headers, rows)


def print_monster_summary(cfg: dict) -> None:
    _, v_rows = read_tsv("monstats.txt")
    build_monsters_all(cfg)
    import os
    from mod_builder.common import MOD_EXCEL
    with open(os.path.join(MOD_EXCEL, "monstats.txt"), "r", encoding="utf-8", newline="") as f:
        lines = [ln for ln in f.read().split("\r\n") if ln]
    m_headers = lines[0].split("\t")
    m_rows = [dict(zip(m_headers, ln.split("\t"))) for ln in lines[1:]]

    all_res = ("Dm", "Ma", "Fi", "Li", "Co", "Po")
    print("=== MONSTER IMMUNITY (>= 100%) & WEAKNESS (< 0%) COUNTS: VANILLA vs MOD ===")
    for diff_label, sfx in [("Normal", ""), ("Nightmare", "(N)"), ("Hell", "(H)")]:
        v_imm = {r: 0 for r in all_res}
        m_imm = {r: 0 for r in all_res}
        m_weak = {r: 0 for r in all_res}
        total = 0
        for vr, mr in zip(v_rows, m_rows):
            if (
                vr.get("isSpawn", "") != "1"
                or vr.get("killable", "") != "1"
                or vr.get("Align", "") != ""
                or vr.get("boss", "") == "1"
                or vr.get("primeevil", "") == "1"
                or parse_int(vr.get("Velocity", "0")) <= 0
            ):
                continue
            total += 1
            for r in all_res:
                col = f"Res{r}{sfx}"
                if parse_int(vr.get(col, "")) >= 100:
                    v_imm[r] += 1
                if parse_int(mr.get(col, "")) >= 100:
                    m_imm[r] += 1
                if parse_int(mr.get(col, "")) < 0:
                    m_weak[r] += 1
        print(f"\n[{diff_label}] ({total} spawnable enemy variants):")
        for r in all_res:
            b_neg = sum(1 for mr, vr in zip(m_rows, v_rows) if vr.get("isSpawn")=="1" and vr.get("killable")=="1" and vr.get("Align")=="" and vr.get("boss")!="1" and vr.get("primeevil")!="1" and parse_int(vr.get("Velocity","0"))>0 and parse_int(mr.get(f"Res{r}{sfx}","")) < 0)
            b_low = sum(1 for mr, vr in zip(m_rows, v_rows) if vr.get("isSpawn")=="1" and vr.get("killable")=="1" and vr.get("Align")=="" and vr.get("boss")!="1" and vr.get("primeevil")!="1" and parse_int(vr.get("Velocity","0"))>0 and 0 <= parse_int(mr.get(f"Res{r}{sfx}","")) < 50)
            b_med = sum(1 for mr, vr in zip(m_rows, v_rows) if vr.get("isSpawn")=="1" and vr.get("killable")=="1" and vr.get("Align")=="" and vr.get("boss")!="1" and vr.get("primeevil")!="1" and parse_int(vr.get("Velocity","0"))>0 and 50 <= parse_int(mr.get(f"Res{r}{sfx}","")) < 75)
            b_hi  = sum(1 for mr, vr in zip(m_rows, v_rows) if vr.get("isSpawn")=="1" and vr.get("killable")=="1" and vr.get("Align")=="" and vr.get("boss")!="1" and vr.get("primeevil")!="1" and parse_int(vr.get("Velocity","0"))>0 and 75 <= parse_int(mr.get(f"Res{r}{sfx}","")) < 100)
            print(f"  Res{r:2s}: Vanilla Imm={v_imm[r]:3d} -> Mod Imm={m_imm[r]:3d} | 75-99%={b_hi:3d} | 50-74%={b_med:3d} | 0-49%={b_low:3d} | Weak(<0%)={b_neg:3d}")

    print("\n=== SAMPLE PROGRESSION (Normal -> Nightmare -> Hell) ===")
    samples = ["zombie1", "skeleton4", "wraith2", "mummy3", "willowisp2", "cantor2", "megademon2", "snowyeti2"]
    m_by_id = {r["Id"]: r for r in m_rows}
    for sid in samples:
        r = m_by_id.get(sid)
        if not r:
            continue
        n_str = "/".join(f"{ x }:{r.get('Res'+x, '0')}" for x in all_res)
        nm_str = "/".join(f"{ x }:{r.get('Res'+x+'(N)', '0')}" for x in all_res)
        h_str = "/".join(f"{ x }:{r.get('Res'+x+'(H)', '0')}" for x in all_res)
        print(f"  {sid:14s} | N: [{n_str}] | NM: [{nm_str}] | H: [{h_str}]")


def build_desecratedzones(cfg: dict) -> str:
    """
    Ship an empty DesecratedZonesConfigs JSON in data/hd/global/excel/desecratedzones.json.
    In D2R, this single file drives both Terror Zones and Heralds; setting desecrated_zones=[]
    guarantees neither can activate even if a player toggles Terror Zones in D2R's UI.
    """
    import json
    import os
    from mod_builder.common import MOD_ROOT

    out_path = os.path.join(MOD_ROOT, "data", "hd", "global", "excel", "desecratedzones.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    payload = {
        "dependencies": {
            "particles": [],
            "models": [],
            "skeletons": [],
            "animations": [],
            "textures": [],
            "physics": [],
            "json": [],
            "variantdata": [],
            "objecteffects": [],
            "other": [],
        },
        "type": "DesecratedZonesConfigs",
        "name": "desecratedzones",
        "desecrated_zones": [],
    }
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, separators=(",", ":"))
    return out_path


def build_hd_monsters_json() -> str:
    """
    Map cloned Castalia monster IDs (e.g. brute6 -> brute2) in data/hd/character/monsters.json
    so D2R's HD renderer displays their proper 3D model.
    """
    import json
    import os
    from mod_builder.common import MOD_ROOT, VANILLA_ROOT

    src_path = os.path.join(VANILLA_ROOT, "data", "hd", "character", "monsters.json")
    out_path = os.path.join(MOD_ROOT, "data", "hd", "character", "monsters.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(src_path, "r", encoding="utf-8-sig") as f:
        mapping = json.load(f)
    mapping["brute6"] = "brute2"
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(mapping, f, indent=2)
        f.write("\n")
    return out_path


def build_monsters_all(cfg: dict) -> list[str]:
    from .unique_archetypes import generate_unique_archetype_header
    return [
        build_monstats(cfg),
        build_levels(cfg),
        build_monprop(cfg),
        build_monumod(cfg),
        build_superuniques(cfg),
        build_monequip(cfg),
        build_difficultylevels(cfg),
        build_hireling(cfg),
        build_experience(cfg),
        build_charstats(cfg),
        build_desecratedzones(cfg),
        build_hd_monsters_json(),
        generate_unique_archetype_header(),
    ]
