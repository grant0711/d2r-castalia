#!/usr/bin/env python3
"""
atmosphere.py
Builds the optional Castalia "Heart of Darkness" Atmospheric Lighting & Weather Addon
(adapted from latedozer/Horror-mod "A Darker Atmosphere", MIT License).

Design:
  - Preserves bright, open vanilla daylight in stage 4 (`dusk2`) for outdoor families,
    while stage 5 (`night`) carries grounded tactical darkness + fog + reduced monster
    self-lighting + tighter light radius (80%, pairing with Castalia's Greathelm tradeoff).
  - Stages 0..3 (`dawn1`, `dawn2`, `day`, `dusk1`) carry storm/flash/sandstorm/monsoon/
    ash-storm/blizzard lighting profiles for runtime blending by the D2RLoader plugin.
  - Indoor dungeons (caves, crypts, barracks, catacombs, sewers, tombs, maggot lair,
    temples, durance, ice caves, worldstone) are slightly creepier/darker everywhere.
  - Writes the optional vis pack to `mods/castalia/atmosphere_addon/data/hd/env/vis/`
    so the Castalia Launcher can toggle it cleanly on/off without altering vanilla files.
  - Writes `data/global/excel/d2rloader/horror-night/levels.tsv` with the `dark` column
    encoding Castalia's Act 1..5 "Heart of Darkness" progression.
"""
import copy
import json
import os
from typing import Dict, List, Optional, Set

from mod_builder.common import (
    MOD_EXCEL,
    MOD_ROOT,
    VANILLA_ROOT,
    read_excel_tsv,
)

# 45 vanilla HD lighting families (6 time-of-day stages each)
FAMILIES: List[str] = [
    "act1_barracks", "act1_campfire", "act1_catacombs", "act1_cathedral", "act1_caves",
    "act1_court", "act1_crypt", "act1_outdoors", "act1_tristram",
    "act2_arcane", "act2_bigcliff", "act2_maggot", "act2_outdoors", "act2_palace",
    "act2_palace_cells", "act2_palace_clean", "act2_ruin", "act2_sewer", "act2_tomb", "act2_town",
    "act3_docktown", "act3_jungle", "act3_jungle_dungeon", "act3_kurast", "act3_kurast_stone_tile",
    "act3_sewer", "act3_spider", "act3_temple", "act3_travincal",
    "act4_diab", "act4_fort", "act4_lava", "act4_mesa",
    "expansion_baallair", "expansion_baallair_throneroom", "expansion_icecave",
    "expansion_mountaintop", "expansion_ruins", "expansion_ruins_snow", "expansion_siege",
    "expansion_siege_town", "expansion_town", "expansion_wildtemple",
    "expansion_wildtemple_tempenter", "uberarreatsummit",
]

# One-off vis profiles (terror zones, interiors, quest overrides)
SINGLES: List[str] = [
    "act1_barracks_desecrated", "act1_catacombs_desecrated", "act1_caves_desecrated",
    "act1_court_desecrated", "act1_crypt_desecrated", "act1_outdoors_desecrated",
    "act1_outdoors_interior01_vis", "act2_arcane_desecrated", "act2_maggot_desecrated",
    "act2_palace_cells_desecrated", "act2_palace_desecrated", "act2_sewer_desecrated",
    "act2_tainted_sun", "act2_tomb_desecrated", "act2_town_desecrated", "act2_town_interior_vis",
    "act3_docktown_desecrated", "act3_jungle_dungeon_desecrated", "act3_sewer_desecrated",
    "act3_spider_desecrated", "act3_temple_desecrated", "act3_travincal_desecrated",
    "act4_fort_interior_vis", "act4_lava_desecrated", "act4_mesa_desecrated",
    "denofevil_vis", "diabloappears_vis", "expansion_baallair_throneroom_desecrated",
    "expansion_icecave_desecrated", "expansion_mountaintop_desecrated",
    "expansion_siege_desecrated", "expansion_wildtemple_desecrated",
    "expansion_wildtemple_tempenter_desecrated", "uberarreatsummit_desecrated",
    "visbox_act1_cathedral_vis", "visbox_docktown_interior01_vis", "visbox_harrograth_vis",
    "visbox_kurast_hut_ambient_vis", "visbox_kurast_temple_ambient_vis", "visbox_monastry_vis",
    "visbox_tempenter_darkness_vis", "visbox_tempenter_roof_vis", "visbox_tower_vis",
]

TOWNS: Set[str] = {"act2_town", "act3_docktown", "act4_fort", "expansion_town", "expansion_siege_town"}
INDOOR_FAMILIES: Set[str] = {
    "act1_barracks", "act1_catacombs", "act1_cathedral", "act1_caves", "act1_crypt",
    "act2_arcane", "act2_maggot", "act2_palace", "act2_palace_cells", "act2_palace_clean",
    "act2_sewer", "act2_tomb",
    "act3_jungle_dungeon", "act3_sewer", "act3_spider", "act3_temple",
    "expansion_baallair", "expansion_baallair_throneroom", "expansion_icecave",
    "expansion_wildtemple",
}
RAIN_FAMILIES: Set[str] = {
    "act1_outdoors", "act1_court", "act1_tristram",
    "act3_jungle", "act3_kurast", "act3_kurast_stone_tile", "act3_docktown", "act3_travincal",
}
SNOW_FAMILIES: Set[str] = {
    "expansion_siege", "expansion_siege_town", "expansion_town", "expansion_mountaintop",
    "expansion_ruins", "expansion_ruins_snow", "expansion_wildtemple_tempenter", "uberarreatsummit",
}
SAND_FAMILIES: Set[str] = {"act2_town", "act2_outdoors", "act2_ruin", "act2_bigcliff"}
ASH_FAMILIES: Set[str] = {"act4_mesa", "act4_lava", "act4_diab"}
MONSOON_FAMILIES: Set[str] = {
    "act3_jungle", "act3_kurast", "act3_kurast_stone_tile", "act3_docktown", "act3_travincal",
}
STAGES: List[str] = ["dawn1", "dawn2", "day", "dusk1", "dusk2", "night"]

RAIN_VFX = "data/hd/vfx/particles/env/common/weather/Rain.particles"
SNOW_VFX = "data/hd/vfx/particles/env/common/weather/Snow.particles"

# Castalia "Heart of Darkness" per-level (dark_pct, storm_pct) gradient (0..100 each):
#   dark_pct  : 0 = full bright daylight (stage 4), 1..99 = smooth dusk/gloom blend, 100 = full dark night
#   storm_pct : 0 = calm, 1..99 = scaled rain/snow density & progressive storm layers, 100 = full storm
# Any level not listed below (all indoor dungeons, caves, crypts, tombs, temples, Worldstone, etc.)
# defaults to (100, 0) — creepy dark interior with muffled exterior ambience.
HEART_OF_DARKNESS_PROFILES: Dict[int, tuple] = {
    # ── Act 1: Open Meadow -> Creepy Burial Grounds -> Dark Wood -> Howling Monastery ──
    # Act 1 runs continuously on stage 1 (dawn2 <-> day) so every step is monotonically darker
    # and lightning flashes push stage 1 strictly upward toward day (zero stage jumps, zero dark flashes).
    1:   (0,   0),   # Rogue Encampment (bright, safe camp)
    2:   (0,   0),   # Blood Moor (bright open meadow)
    3:   (10,  0),   # Cold Plains (subtle overcast chill)
    17:  (50,  25),  # Burial Grounds (eerie twilight pocket + light mist/drizzle)
    4:   (22,  15),  # Stony Field (gathering clouds, light drizzle)
    5:   (45,  50),  # Dark Wood (encroaching dusk + steady rain; >=45 keeps bright lightning flashes)
    6:   (60,  65),  # Black Marsh (deepening twilight + heavy rain/fog)
    7:   (75,  75),  # Tamoe Highland (heavy dusk highland + building storm)
    26:  (86,  85),  # Monastery Gate (dark storm approach)
    27:  (94,  92),  # Outer Cloister (deep storm courtyard)
    32:  (100, 100), # Inner Cloister (Travincal-grade pitch dark + torrential storm)
    38:  (100, 100), # Tristram
    39:  (0,   0),   # Moo Moo Farm

    # ── Act 2: Glaring Golden Desert Sun -> Lost City Tainted Sun -> Bright Canyon ──
    40:  (0,   0),   # Lut Gholein (glaring bright sun)
    41:  (0,   0),   # Rocky Waste
    42:  (0,   0),   # Dry Hills
    43:  (0,   0),   # Far Oasis
    44:  (0,   60),  # Lost City (vanilla Tainted Sun darkness + moderate sandstorm)
    45:  (0,   60),  # Valley of Snakes
    46:  (100, 100), # Canyon of the Magi (Saharan deep-red sandstorm climax)

    # ── Act 3: Humid Jungle -> Deepening Monsoon into Travincal ──
    75:  (0,   0),   # Kurast Docks
    76:  (15,  20),  # Spider Forest (light tropical drizzle)
    77:  (35,  35),  # Great Marsh (humid misty gloom)
    78:  (75,  55),  # Flayer Jungle (dark canopy + building monsoon)
    79:  (82,  70),  # Lower Kurast
    80:  (88,  80),  # Kurast Bazaar
    81:  (92,  90),  # Upper Kurast
    82:  (96,  95),  # Kurast Causeway
    83:  (100, 100), # Travincal (near-perfect pitch dark + full torrential monsoon)

    # ── Act 4: Dark & Escalating Hellscape (ashstorm density ramped ~20% gentler) ──
    103: (100, 0),   # Pandemonium Fortress (sheltered, muffled ash wind)
    104: (78,  44),  # Outer Steppes (ash haze building)
    105: (85,  56),  # Plains of Despair
    106: (91,  68),  # City of the Damned
    107: (96,  76),  # River of Flame
    108: (100, 80),  # Chaos Sanctuary (oppressive dark + volcanic ash storm, dialed back ~20%)

    # ── Act 5: Crisp Mountain Daylight -> Pitch-Dark Howling Blizzard After Crystalline Passage ──
    109: (0,   15),  # Harrogath (bright crisp alpine air + same light snow flurry as Bloody Foothills)
    110: (0,   15),  # Bloody Foothills (bright crisp air, light flurries)
    111: (15,  25),  # Frigid Highlands (cool mountain flurries)
    112: (30,  35),  # Arreat Plateau (gathering alpine snow)
    117: (100, 90),  # Frozen Tundra (Travincal-grade pitch dark + howling blizzard!)
    120: (100, 100), # Arreat Summit (full pitch-dark mountain blizzard)
    121: (100, 95),  # Nihlathak's Temple
    136: (100, 100), # Uber Tristram
    137: (100, 100), # Colossal Summit
}


# Depth-based relative background storm/wind/thunder audio scaling (0..100%) for indoor zones:
#   - Outdoor zones & towns default to 100% (baseline)
#   - Depth 0 (surface/ground-floor interiors: Barracks, Cathedral, Harem L1, Tower entry): 85%
#   - Depth 1 (1 level underground: Den of Evil, Cave L1, Pit L1, Catacombs L1, Durance L1, WSK L1...): 65%
#   - Depth 2 (2 levels underground: Cave L2, Pit L2, Catacombs L2, Durance L2, WSK L2...): 25%
#   - Depth 3+ (3+ levels deep / Abyssal / Otherworldly: Catacombs L3-4, Durance L3, WSK L3/Throne...): 0% (silence)
INDOOR_DEPTH_0_IDS: Set[int] = {20, 28, 33, 50}
INDOOR_DEPTH_1_IDS: Set[int] = {
    8, 9, 10, 11, 12, 18, 19, 21, 29, 34,
    47, 51, 55, 56, 58, 62, 65, 66, 67, 68, 69, 70, 71, 72,
    84, 85, 86, 88, 92, 94, 95, 96, 97, 98, 99, 100,
    113, 115, 118, 122, 128,
}
INDOOR_DEPTH_2_IDS: Set[int] = {
    13, 14, 15, 16, 22, 30, 35,
    48, 52, 57, 59, 61, 63,
    87, 89, 93, 101,
    114, 116, 119, 123, 129,
}
INDOOR_DEPTH_3_PLUS_IDS: Set[int] = {
    23, 24, 25, 31, 36, 37,
    49, 53, 54, 60, 64, 73, 74,
    90, 91, 102,
    124, 125, 126, 127, 130, 131, 132, 133, 134, 135,
}


def get_level_audio_pct(level_id: int) -> int:
    """Return relative atmospheric audio volume (0..100%) for a level based on subterranean depth."""
    if level_id in HEART_OF_DARKNESS_PROFILES:
        return 100
    if level_id in INDOOR_DEPTH_0_IDS:
        return 85
    if level_id in INDOOR_DEPTH_1_IDS:
        return 65
    if level_id in INDOOR_DEPTH_2_IDS:
        return 25
    if level_id in INDOOR_DEPTH_3_PLUS_IDS:
        return 0
    return 65


def get_heart_of_darkness_profile(level_id: int) -> tuple:
    """Return (dark_pct, storm_pct) in 0..100 for `level_id` under Heart of Darkness."""
    return HEART_OF_DARKNESS_PROFILES.get(int(level_id), (100, 0))


def is_heart_of_darkness_dark(level_id: int) -> bool:
    """Return True if `level_id` has >= 50% darkness under Heart of Darkness."""
    return get_heart_of_darkness_profile(level_id)[0] >= 50


def is_heart_of_darkness_stormy(level_id: int) -> bool:
    """Return True if `level_id` has > 0% outdoor storm density under Heart of Darkness."""
    return get_heart_of_darkness_profile(level_id)[1] > 0


def _entity(defn: dict, name: str) -> Optional[dict]:
    for e in defn.get("entities") or []:
        if e.get("name") == name:
            return e
    return None


def _light(defn: dict, name: str) -> Optional[dict]:
    e = _entity(defn, name)
    if not e:
        return None
    for c in e.get("components") or []:
        if c.get("type") == "DirectionalLightDefinitionComponent":
            return c
    return None


def _vis_data(defn: dict) -> Optional[dict]:
    e = _entity(defn, "vis_data")
    if not e or not e.get("components"):
        return None
    return e["components"][0]


def _darken(defn: dict, keep: float, key_cap: float, monster_keep: float, radius_scale: float, ibl_cap: Optional[float] = None) -> None:
    data = _vis_data(defn)
    if data:
        if isinstance(data.get("iblIntensity"), (int, float)):
            val = data["iblIntensity"] * keep
            if ibl_cap is not None:
                val = min(val, ibl_cap)
            data["iblIntensity"] = round(val, 5)
        if isinstance(data.get("playerUnitLightDistanceScaler"), (int, float)):
            data["playerUnitLightDistanceScaler"] = round(data["playerUnitLightDistanceScaler"] * radius_scale, 5)
    key = _light(defn, "global_key_light")
    if key and isinstance(key.get("power"), (int, float)):
        key["power"] = round(min(key["power"] * keep, key_cap), 5)
    for lname in ("global_fill_light", "global_back_light"):
        lcomp = _light(defn, lname)
        if lcomp and isinstance(lcomp.get("power"), (int, float)):
            lcomp["power"] = round(min(lcomp["power"] * keep, key_cap), 5)
    for lname in ("monster_fill_light", "monster_back_light"):
        lcomp = _light(defn, lname)
        if lcomp and isinstance(lcomp.get("power"), (int, float)):
            lcomp["power"] = round(lcomp["power"] * monster_keep, 5)


def _add_fog(defn: dict, amount: float) -> None:
    data = _vis_data(defn)
    if not data or amount <= 0:
        return
    dark = {"x": 0.16, "y": 0.19, "z": 0.25}
    if isinstance(data.get("depthFogDensity"), (int, float)):
        if data["depthFogDensity"] <= 0:
            data["depthFogColor"] = dict(dark)
        data["depthFogDensity"] = round(max(data["depthFogDensity"], 0.9 * amount), 5)
    if isinstance(data.get("heightFogDensity"), (int, float)):
        if data["heightFogDensity"] <= 0:
            data["heightFogColor"] = dict(dark)
            if not (isinstance(data.get("heightFogPlane"), (int, float)) and data["heightFogPlane"] > 0):
                data["heightFogPlane"] = 5
        data["heightFogDensity"] = round(max(data["heightFogDensity"], 1.0 * amount), 5)


def _add_weather_vfx(defn: dict, family: str) -> None:
    vfx = RAIN_VFX if family in RAIN_FAMILIES else (SNOW_VFX if family in SNOW_FAMILIES else None)
    data = _vis_data(defn)
    if not vfx or not data or data.get("screenspaceVfx"):
        return
    data["screenspaceVfx"] = vfx
    deps = defn.get("dependencies")
    if isinstance(deps, dict) and isinstance(deps.get("particles"), list):
        if not any(p.get("path") == vfx for p in deps["particles"] if isinstance(p, dict)):
            deps["particles"].append({"path": vfx})


def _make_flash(defn: dict, night: dict, flash_ambient: float = 0.95, flash_brightness: float = 14.0) -> None:
    data = _vis_data(defn)
    if data:
        data["iblIntensity"] = flash_ambient
    key = _light(defn, "global_key_light")
    if key:
        key["power"] = flash_brightness
        key["color"] = {"x": 0.78, "y": 0.86, "z": 1.0}
    for lname in ("monster_fill_light", "monster_back_light"):
        lcomp = _light(defn, lname)
        orig = _light(night, lname)
        if lcomp and orig and "power" in orig:
            lcomp["power"] = orig["power"]


def _make_storm_vis(
    defn: dict,
    far_color: Dict[str, float],
    low_color: Dict[str, float],
    key_color: Dict[str, float],
    thick: float = 0.55,
) -> None:
    data = _vis_data(defn)
    if not data:
        return
    if isinstance(data.get("depthFogDensity"), (int, float)):
        data["depthFogColor"] = dict(far_color)
        data["depthFogDensity"] = round(max(data["depthFogDensity"], 1.0 + 2.5 * thick), 5)
    if isinstance(data.get("heightFogDensity"), (int, float)):
        data["heightFogColor"] = dict(low_color)
        data["heightFogDensity"] = round(max(data["heightFogDensity"], 0.5 + 1.5 * thick), 5)
        if not (isinstance(data.get("heightFogPlane"), (int, float)) and data["heightFogPlane"] > 0):
            data["heightFogPlane"] = 5
    if isinstance(data.get("windScale"), (int, float)):
        data["windScale"] = 1.5
    if isinstance(data.get("playerUnitLightDistanceScaler"), (int, float)):
        data["playerUnitLightDistanceScaler"] = round(data["playerUnitLightDistanceScaler"] * (1.0 - 0.25 * thick), 5)
    key = _light(defn, "global_key_light")
    if key:
        key["color"] = dict(key_color)


def _preserve_entity_ids(out: dict, original: dict) -> None:
    orig_ents = original.get("entities") or []
    out_ents = out.get("entities") or []
    for i, e in enumerate(orig_ents):
        if i < len(out_ents) and out_ents[i].get("name") == e.get("name"):
            out_ents[i]["id"] = e.get("id")
    if original.get("name"):
        out["name"] = original["name"]


def build_atmosphere_addon(
    vanilla_vis_dir: Optional[str] = None,
    addon_out_dir: Optional[str] = None,
    levels_tsv_out: Optional[str] = None,
) -> Dict[str, object]:
    """
    Generate:
      1. Optional HD lighting vis pack under `mods/castalia/atmosphere_addon/data/hd/env/vis/`
      2. Optional pure-black loading screen layouts under `mods/castalia/atmosphere_addon/data/global/ui/layouts/`
      3. Plugin level table at `castalia.mpq/data/global/excel/d2rloader/horror-night/levels.tsv`
    """
    src_vis = vanilla_vis_dir or os.path.join(VANILLA_ROOT, "data/hd/env/vis")
    if addon_out_dir is None:
        mod_parent = os.path.dirname(MOD_ROOT)
        addon_root = os.path.join(mod_parent, "atmosphere_addon")
        addon_vis = os.path.join(addon_root, "data/hd/env/vis")
    else:
        addon_vis = addon_out_dir
        addon_root = os.path.dirname(addon_out_dir)
    tsv_path = levels_tsv_out or os.path.join(MOD_EXCEL, "d2rloader/horror-night/levels.tsv")

    os.makedirs(addon_vis, exist_ok=True)
    os.makedirs(os.path.dirname(tsv_path), exist_ok=True)

    # Deep Heart of Darkness tuning:
    # - Outdoor dark zones (stage 5 `night` = 100%): 85% darker (keep=0.15), 58% light radius, 18% monster self-light
    # - Indoor dungeons: 65% darker (keep=0.35), 68% light radius, 25% monster self-light, subtle fog (0.35)
    # - Towns in dark areas (Act 4): moody (keep=0.65)
    # - Bright outdoor zones (stage 4 `dusk2` = 0%): lifted bright daylight (glaring golden sun in Act 2)
    vis_written = 0
    if os.path.isdir(src_vis):
        def _load_vis(stem: str) -> Optional[dict]:
            p = os.path.join(src_vis, f"{stem}.json")
            if not os.path.isfile(p):
                return None
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)

        for family in FAMILIES:
            night = _load_vis(f"{family}_night")
            day_vanilla = _load_vis(f"{family}_day")
            if not night or not night.get("entities"):
                continue
            is_town = family in TOWNS
            is_indoor = family in INDOOR_FAMILIES

            if is_indoor:
                keep, key_cap, monster_keep, radius_scale, fog_amt, ibl_cap = 0.35, 1.0, 0.25, 1.10, 0.35, None
            elif is_town:
                keep, key_cap, monster_keep, radius_scale, fog_amt, ibl_cap = 0.65, 1.8, 0.45, 1.38, 0.20, None
            elif family == "act1_court":
                # Outer/Inner Cloister: closely aligned with act1_outdoors night darkness so crossing
                # from Monastery Gate into Outer Cloister is a smooth diegetic step (no 2x darkness cliff).
                keep, key_cap, monster_keep, radius_scale, fog_amt, ibl_cap = 0.13, 0.07, 0.17, 0.92, 0.50, 0.06
            else:
                keep, key_cap, monster_keep, radius_scale, fog_amt, ibl_cap = 0.15, 0.08, 0.18, 0.94, 0.48, 0.07

            for stage in STAGES:
                original = _load_vis(f"{family}_{stage}") or night

                # Stage 4 (`dusk2`) on outdoor families = BRIGHT, CRISP DAYLIGHT
                # Used by Acts 2/3/5 whenever `dark == 0` in Heart of Darkness mode.
                # For Act 1 outdoor families (act1_outdoors, act1_court, act1_tristram), stage 1 blends
                # dawn2 (dark) <-> day (bright), so we also put the bright Act 1 daylight profile on `day`
                # (serving seamlessly as both Act 1 daylight at dark=0 and bright lightning flashes in storms).
                is_act1_outdoor = family in ("act1_outdoors", "act1_court", "act1_tristram")
                if (stage == "dusk2" or (stage == "day" and is_act1_outdoor)) and not is_indoor:
                    out = copy.deepcopy(day_vanilla if day_vanilla and day_vanilla.get("entities") else original)
                    _preserve_entity_ids(out, original)
                    # Lift overcast vanilla daylight slightly and clear heavy distance fog so bright
                    # zones feel genuinely open and contrast starkly with Heart of Darkness zones.
                    bdata = _vis_data(out)
                    is_act2_desert = family in ("act2_town", "act2_outdoors", "act2_ruin", "act2_bigcliff")
                    is_act1_frontier = family == "act1_outdoors"
                    is_act5_alpine = family in (
                        "expansion_town", "expansion_siege_town", "expansion_siege",
                        "expansion_ruins", "expansion_ruins_snow",
                    )
                    if bdata:
                        if isinstance(bdata.get("iblIntensity"), (int, float)):
                            if is_act2_desert:
                                bdata["iblIntensity"] = round(max(0.75, bdata["iblIntensity"] * 2.0), 5)
                            elif is_act5_alpine:
                                # Match Bloody Foothills crisp alpine sky ambient (1.05) across Harrogath town too
                                # (vanilla expansion_siege_town has ibl=0.0, which made Harrogath shadows harsh).
                                bdata["iblIntensity"] = round(max(1.05, bdata["iblIntensity"] * 1.4), 5)
                            else:
                                bdata["iblIntensity"] = round(bdata["iblIntensity"] * 1.4, 5)
                        if isinstance(bdata.get("depthFogDensity"), (int, float)):
                            fog_cap = 0.08 if is_act2_desert else (0.10 if is_act5_alpine else 0.16)
                            bdata["depthFogDensity"] = round(min(bdata["depthFogDensity"], fog_cap), 5)
                        if isinstance(bdata.get("heightFogDensity"), (int, float)):
                            bdata["heightFogDensity"] = round(min(bdata["heightFogDensity"], 0.05 if is_act2_desert else 0.12), 5)
                        if isinstance(bdata.get("playerUnitLightDistanceScaler"), (int, float)):
                            bdata["playerUnitLightDistanceScaler"] = round(max(bdata["playerUnitLightDistanceScaler"], 1.45), 5)
                        if is_act2_desert:
                            # HDR highlight bloom: lower threshold + warm soft glare on sunlit sand/stone/steel
                            # while keeping shaded walls and midtones crisp and high-contrast.
                            bdata["bloomCutoff"] = 0.72
                            bdata["bloomIntensity"] = 1.55
                            bdata["bloomSoftness"] = 0.25
                        elif is_act5_alpine:
                            # Act 5 crisp alpine snow glare (Harrogath -> Arreat Plateau; Frozen Tundra/Summit
                            # stay 100% dark blizzard via stage 5 / storm blend).
                            bdata["bloomCutoff"] = 0.78
                            bdata["bloomIntensity"] = 1.35
                            bdata["bloomSoftness"] = 0.18
                        elif is_act1_frontier:
                            # Act 1 chilly autumn morning frontier: subtle cool slate ground mist + matte non-glaring finish
                            # contrasting sharply against Act 2's scorching golden desert glare.
                            bdata["depthFogColor"] = {"x": 0.72, "y": 0.78, "z": 0.85}
                            bdata["heightFogColor"] = {"x": 0.62, "y": 0.70, "z": 0.78}
                            bdata["heightFogDensity"] = 0.09
                            if not (isinstance(bdata.get("heightFogPlane"), (int, float)) and bdata["heightFogPlane"] > 0):
                                bdata["heightFogPlane"] = 12.0
                            bdata["bloomCutoff"] = 1.15
                            bdata["bloomIntensity"] = 0.85
                    bkey = _light(out, "global_key_light")
                    if bkey and isinstance(bkey.get("power"), (int, float)):
                        if is_act2_desert:
                            bkey["power"] = round(max(120.0, bkey["power"] * 2.0), 5)
                            bkey["color"] = {"x": 1.0, "y": 0.95, "z": 0.76}
                            bkey["specularContribution"] = 1.35
                        elif is_act5_alpine:
                            bkey["power"] = round(max(55.0, bkey["power"] * 1.6), 5)
                            bkey["color"] = {"x": 1.0, "y": 0.99, "z": 0.97}
                            bkey["specularContribution"] = 1.35
                        elif is_act1_frontier:
                            bkey["power"] = 22.0
                            bkey["color"] = {"x": 0.96, "y": 0.94, "z": 0.88}
                        else:
                            bkey["power"] = round(bkey["power"] * 1.25, 5)
                    if is_act2_desert:
                        bfill = _light(out, "global_fill_light")
                        if bfill and isinstance(bfill.get("power"), (int, float)):
                            bfill["power"] = round(max(6.0, bfill["power"]), 5)
                            bfill["color"] = {"x": 0.95, "y": 0.85, "z": 0.65}
                    elif is_act5_alpine:
                        bfill = _light(out, "global_fill_light")
                        if bfill and isinstance(bfill.get("power"), (int, float)):
                            bfill["power"] = round(max(3.0, bfill["power"]), 5)
                            bfill["color"] = {"x": 0.88, "y": 0.92, "z": 0.98}
                    elif is_act1_frontier:
                        bfill = _light(out, "global_fill_light")
                        if bfill and isinstance(bfill.get("power"), (int, float)):
                            bfill["power"] = 3.5
                            bfill["color"] = {"x": 0.68, "y": 0.78, "z": 0.92}
                else:
                    out = copy.deepcopy(night)
                    if stage != "night":
                        _preserve_entity_ids(out, original)
                    _darken(out, keep=keep, key_cap=key_cap, monster_keep=monster_keep, radius_scale=radius_scale, ibl_cap=ibl_cap)
                    _add_fog(out, fog_amt)
                    if not is_indoor:
                        _add_weather_vfx(out, family)

                    if family in MONSOON_FAMILIES:
                        if stage in ("day", "dusk1"):
                            _make_storm_vis(
                                out,
                                far_color={"x": 0.10, "y": 0.15, "z": 0.13},
                                low_color={"x": 0.20, "y": 0.28, "z": 0.24},
                                key_color={"x": 0.55, "y": 0.75, "z": 0.68},
                                thick=0.55,
                            )
                        if stage in ("dawn1", "dusk1"):
                            _make_flash(out, night)
                    elif stage == "day" and family in RAIN_FAMILIES:
                        _make_flash(out, night)
                    elif stage == "day" and family in SNOW_FAMILIES:
                        _make_storm_vis(
                            out,
                            far_color={"x": 0.30, "y": 0.33, "z": 0.38},
                            low_color={"x": 0.44, "y": 0.48, "z": 0.55},
                            key_color={"x": 0.62, "y": 0.74, "z": 1.00},
                            thick=0.55,
                        )
                    elif stage == "day" and family in SAND_FAMILIES:
                        # Saharan deep-red sandstorm: rich terracotta/crimson-rust volumetric fog & filtered
                        # amber-red sun, slightly darkened for moody storm readability without going pitch black.
                        _make_storm_vis(
                            out,
                            far_color={"x": 0.34, "y": 0.10, "z": 0.05},
                            low_color={"x": 0.42, "y": 0.14, "z": 0.07},
                            key_color={"x": 0.95, "y": 0.42, "z": 0.19},
                            thick=0.72,
                        )
                        sdata = _vis_data(out)
                        if sdata:
                            if isinstance(sdata.get("iblIntensity"), (int, float)):
                                sdata["iblIntensity"] = 0.24
                            if isinstance(sdata.get("playerUnitLightDistanceScaler"), (int, float)):
                                sdata["playerUnitLightDistanceScaler"] = 0.90
                        skey = _light(out, "global_key_light")
                        if skey and isinstance(skey.get("power"), (int, float)):
                            skey["power"] = 14.0
                        sfill = _light(out, "global_fill_light")
                        if sfill and isinstance(sfill.get("power"), (int, float)):
                            sfill["power"] = 3.0
                            sfill["color"] = {"x": 0.82, "y": 0.28, "z": 0.14}
                    elif stage == "day" and family in ASH_FAMILIES:
                        _make_storm_vis(
                            out,
                            far_color={"x": 0.20, "y": 0.12, "z": 0.09},
                            low_color={"x": 0.42, "y": 0.20, "z": 0.10},
                            key_color={"x": 1.00, "y": 0.50, "z": 0.25},
                            thick=0.55,
                        )
                    if family in ("act4_lava", "act4_diab", "act4_fort"):
                        # Tame blinding HDR bloom halo off emissive lava pools while keeping lava rich orange-red.
                        ldata = _vis_data(out)
                        if ldata:
                            ldata["bloomCutoff"] = 1.65
                            ldata["bloomIntensity"] = 0.55

                with open(os.path.join(addon_vis, f"{family}_{stage}.json"), "w", encoding="utf-8") as f:
                    json.dump(out, f, separators=(",", ":"))
                vis_written += 1

        for name in SINGLES:
            defn = _load_vis(name)
            if not defn or not defn.get("entities"):
                continue
            out = copy.deepcopy(defn)
            # Keep vanilla Tainted Sun dramatic without over-crushing it
            if name == "act2_tainted_sun":
                _darken(out, keep=0.72, key_cap=1.6, monster_keep=0.45, radius_scale=1.33)
            elif name == "visbox_harrograth_vis":
                # Keep Harrogath town bright & crisp (matching Bloody Foothills alpine daylight, not darkened!)
                hdata = _vis_data(out)
                if hdata and isinstance(hdata.get("iblIntensity"), (int, float)):
                    hdata["iblIntensity"] = round(max(1.05, hdata["iblIntensity"]), 5)
            elif name == "visbox_monastry_vis":
                # Match act1_court_night so Outer/Inner Cloister stays seamless & lightning yields flash bright
                _darken(out, keep=0.13, key_cap=0.07, monster_keep=0.17, radius_scale=0.92, ibl_cap=0.06)
                _add_fog(out, 0.50)
            elif name == "denofevil_vis":
                # Clone built act1_caves_night verbatim (preserving entity IDs) so Den of Evil has zero
                # lighting/fog discrepancy vs. Cave 1-2 or cleared Den of Evil.
                caves_night_path = os.path.join(addon_vis, "act1_caves_night.json")
                if os.path.isfile(caves_night_path):
                    with open(caves_night_path, "r", encoding="utf-8") as cf:
                        out = json.load(cf)
                    _preserve_entity_ids(out, defn)
                else:
                    _darken(out, keep=0.35, key_cap=0.0, monster_keep=0.25, radius_scale=1.10)
                    _add_fog(out, 0.35)
            else:
                _darken(out, keep=0.52, key_cap=1.6, monster_keep=0.35, radius_scale=1.33)
                _add_fog(out, 0.25)
            with open(os.path.join(addon_vis, f"{name}.json"), "w", encoding="utf-8") as f:
                json.dump(out, f, separators=(",", ":"))
            vis_written += 1

    # Build levels.tsv for the Castalia Atmosphere plugin (compatible with horror-night.dll + new `dark` column)
    _, level_rows = read_excel_tsv("levels.txt")
    _, type_rows = read_excel_tsv("lvltypes.txt")
    type_act: Dict[str, int] = {}
    type_name: Dict[str, str] = {}
    for t in type_rows:
        tid = (t.get("Id") or "").strip()
        if tid.isdigit():
            act_str = (t.get("Act") or "").strip()
            if act_str.isdigit():
                type_act[tid] = int(act_str)
            type_name[tid] = (t.get("Name") or "").strip()

    town_names = {"Act 1 - Town", "Act 2 - Town", "Act 3 - Town", "Act 4 - Town", "Act 5 - Town"}
    tsv_lines: List[str] = []
    for lv in level_rows:
        lid_str = (lv.get("Id") or "").strip()
        if not lid_str.isdigit() or lid_str == "0":
            continue
        lid = int(lid_str)
        ltype = (lv.get("LevelType") or "").strip()
        act = type_act.get(ltype, int(lv.get("Act") or 0) + 1)
        tname = type_name.get(ltype, "")
        lname = (lv.get("Name") or "").strip()
        is_town = lname in town_names

        weather = 0
        under = 0
        if (lv.get("Rain") or "").strip() == "1":
            weather = 2 if act == 5 else 1
        elif tname == "Act 2 - Desert" and not is_town:
            weather = 3
        elif act in (1, 3):
            under = 1
        elif act == 5:
            under = 2
        elif act == 2 and tname != "Act 2 - Arcane":
            under = 3

        ash = 0
        if tname == "Act 4 - Mesa":
            ash = 1
        elif tname == "Act 4 - Lava":
            ash = 1
        elif is_town and act == 4:
            ash = 2

        blizzard = 0
        if act == 5:
            if weather == 2 and not is_town:
                blizzard = 1
            elif is_town or under == 2:
                blizzard = 2

        monsoon = 0
        if act == 3:
            if weather == 1 and not is_town:
                monsoon = 1
            elif is_town or under == 1:
                monsoon = 2

        dark_pct, storm_pct = get_heart_of_darkness_profile(lid)
        # Per-level storm consistency: levels with storm_pct == 0 stay completely calm;
        # levels with storm_pct > 0 scale rain/snow density & storm layers smoothly 1..100%.
        if storm_pct == 0:
            if not is_town:
                weather = 0
            elif weather in (1, 2):
                weather = 0
            if ash == 1:
                ash = 0
            if monsoon == 1:
                monsoon = 0
            if blizzard == 1:
                blizzard = 0
        elif act == 1 and weather == 0 and not is_town:
            # Monastery Gate (26), Outer Cloister (27), Inner Cloister (32) have Rain=0 in vanilla levels.txt
            # but are open outdoor storm zones in Heart of Darkness.
            weather = 1
            under = 0
        audio_pct = get_level_audio_pct(lid)
        tsv_lines.append(
            "\t".join([
                str(lid), "", "", str(weather), "1" if is_town else "0", str(under),
                str(ash), str(blizzard), str(monsoon), str(dark_pct), str(storm_pct), str(audio_pct),
            ])
        )

    mod_header = "\t".join([
        "#mod",
        "alwaysNight=1",
        "skyFlash=1",
        "sandstorm=1",
        "ashstorm=1",
        "blizzard=1",
        "monsoon=1",
        "heartOfDarkness=1",
    ])
    col_header = "level\tnormal\tnightmare_hell\tweather\ttown\tunder\tash\tblizzard\tmonsoon\tdark\tstorm\taudio"
    with open(tsv_path, "w", encoding="utf-8", newline="") as f:
        f.write(mod_header + "\r\n" + col_header + "\r\n" + "\r\n".join(tsv_lines) + "\r\n")

    # Bundle pure-black loading screens inside atmosphere_addon so the single Atmosphere toggle
    # cleanly enables/disables Atmosphere HDR lighting, pure-black loading screens, and cave pupil adaptation together.
    write_pure_black_loading_screen(addon_root)

    return {
        "vis_written": vis_written,
        "addon_vis_dir": addon_vis,
        "addon_layouts_dir": os.path.join(addon_root, "data", "global", "ui", "layouts"),
        "levels_tsv": tsv_path,
        "level_count": len(tsv_lines),
    }


def write_pure_black_loading_screen(mod_root: str) -> None:
    """Emit minimalist pure-black LoadScreenPanel overrides (HD + SD) into mod_root.

    Keeps every expected C++ widget node intact while hiding the Wanderer door sprite,
    loading bar, and LOADING text so zone transitions fade seamlessly from black.
    """
    layouts_dir = os.path.join(mod_root, "data", "global", "ui", "layouts")
    os.makedirs(layouts_dir, exist_ok=True)
    hidden_rect = {"x": -99999, "y": -99999, "width": 0, "height": 0}
    transparent = {"r": 0, "g": 0, "b": 0, "a": 0}
    opaque_black = {"r": 0, "g": 0, "b": 0, "a": 255}

    hd_panel = {
        "type": "LoadScreenPanel",
        "name": "LoadScreenPanel",
        "fields": {
            "fitToParent": True,
            "englishFilename": "Loading/loadingscreen_blank",
            "nonEnglishFilename": "Loading/loadingscreen_blank",
        },
        "children": [
            {
                "type": "RectangleWidget",
                "name": "LoadBackground",
                "fields": {"fitToScreen": True, "color": opaque_black},
            },
            {
                "type": "ImageWidget",
                "name": "LoadingScreenImage",
                "fields": {"rect": hidden_rect, "anchor": {"x": 0.5, "y": 0.5}, "color": transparent},
            },
            {
                "type": "RectangleWidget",
                "name": "LoadingBarBorder",
                "fields": {"rect": hidden_rect, "anchor": {"x": 0.5, "y": 1.0}, "color": transparent},
                "children": [
                    {
                        "type": "ImageWidget",
                        "name": "LoadingBarBorder",
                        "fields": {
                            "rect": hidden_rect,
                            "filename": "\\Loading\\loadingBar_border",
                            "anchor": {"x": 0, "y": 0},
                            "color": transparent,
                        },
                    }
                ],
            },
            {
                "type": "ProgressBarWidget",
                "name": "LoadingBar",
                "fields": {
                    "rect": hidden_rect,
                    "anchor": {"x": 0.5, "y": 1.0},
                    "filename": "\\Loading\\loadingBar",
                    "color": transparent,
                },
            },
            {
                "type": "TextBoxWidget",
                "name": "Loading",
                "fields": {
                    "rect": hidden_rect,
                    "anchor": {"x": 0.5, "y": 0.5},
                    "text": "",
                    "style": {
                        "alignment": {"h": "center", "v": "center"},
                        "fontColor": transparent,
                        "pointSize": "$ExtraLargeFontSize",
                        "spacing": "$MinimumSpacing",
                    },
                },
            },
        ],
    }

    sd_panel = {
        "type": "LoadScreenPanel",
        "name": "LoadScreenPanel",
        "fields": {
            "fitToParent": True,
            "englishFilename": "Loading/loadingscreen_eng",
            "nonEnglishFilename": "Loading/loadingscreen_blank",
        },
        "children": [
            {
                "type": "RectangleWidget",
                "name": "LoadBackground",
                "fields": {"fitToScreen": True, "color": opaque_black},
            },
            {
                "type": "ImageWidget",
                "name": "LoadingScreenImage",
                "fields": {"rect": hidden_rect, "anchor": {"x": 0.5, "y": 0.5}, "color": transparent},
            },
            {
                "type": "RectangleWidget",
                "name": "LoadingBarBorder",
                "fields": {"rect": hidden_rect, "anchor": {"x": 0.5, "y": 1.0}, "borderColor": transparent},
            },
            {
                "type": "ProgressBarWidget",
                "name": "LoadingBar",
                "fields": {"rect": hidden_rect, "anchor": {"x": 0.5, "y": 1}, "color": transparent},
            },
        ],
    }

    with open(os.path.join(layouts_dir, "loadscreenpanelhd.json"), "w", encoding="utf-8") as f:
        json.dump(hd_panel, f, indent=4)
        f.write("\n")
    with open(os.path.join(layouts_dir, "loadscreenpanel.json"), "w", encoding="utf-8") as f:
        json.dump(sd_panel, f, indent=4)
        f.write("\n")


if __name__ == "__main__":
    res = build_atmosphere_addon()
    print(f"[atmosphere] Built {res['vis_written']} HD vis profiles -> {res['addon_vis_dir']}")
    print(f"[atmosphere] Built {res['level_count']} levels -> {res['levels_tsv']}")
