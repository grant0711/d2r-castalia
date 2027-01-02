#!/usr/bin/env python3
"""
skills.py
Step 11: Unified Class Skill, Synergy, Passive & Sprite Orchestrator.

Delegates class-specific skill, missile, string, sprite, and animation builders to:
  - mod_builder.classes.common     (shared formulas, states.txt, animdata.d2, pettype.txt, env/boss missiles)
  - mod_builder.classes.paladin    (Paladin 30-skill overhaul & Dismiss Aura submenu icon)
  - mod_builder.classes.barbarian  (Barbarian 30-skill Stamina Pendulum overhaul, icons, tree & state machine)
  - mod_builder.classes.assassin   (Assassin 30-skill Charge-Up/Sentry/Blade overhaul, icons, tree & state machine)
  - mod_builder.classes.sorceress  (Sorceress 30-skill Elemental Stance overhaul, icons, tree & state machine)
"""
from typing import Dict, Tuple

from mod_builder.classes.assassin import (
    _build_assassin_state_machine,
    _build_asskillicon_pair,
    _build_asskilltree_pair,
    _build_chargeboltsentry_hd,
    engine as ass_engine,
)
from mod_builder.classes.barbarian import (
    _build_barbarian_state_machine,
    _build_baskillicon_pair,
    _build_baskilltree_pair,
    engine as bar_engine,
)
from mod_builder.classes.common import (
    CUSTOM_MERC_SKILL_ICONS,
    RAMP12,
    RAMP34,
    RAMP56,
    _build_animdata,
    _clear_dsc3_synergies,
    _curve_lev_brackets,
    _set_dsc_line,
    apply_env_and_boss_missiles,
    build_pettype,
    build_states,
    parse_int,
    scale_int,
)
from mod_builder.classes.paladin import (
    _build_submenu_skillicon_pair,
    engine as pal_engine,
)
from mod_builder.classes.sorceress import (
    engine as sorc_engine,
    icons as sorc_icons,
    statemachine as sorc_sm,
    tree as sorc_tree,
)
from mod_builder.common import (
    read_excel_tsv,
    read_strings_json,
    update_mod_hd_missiles_json,
    upsert_string_entries,
    write_excel_tsv,
    write_strings_json,
)

CLASS_ENGINES = (pal_engine, bar_engine, ass_engine, sorc_engine)

# Hostile monster vanilla skill clones (decoupled from reworked Pal/Bar/Ass/Sor player skills)
MONSTER_SKILL_CLONES = [
    ("MonBlizzard", "Blizzard"),
    ("MonChainLightning", "Chain Lightning"),
    ("MonFireBall", "Fire Ball"),
    ("MonFrostNova", "Frost Nova"),
    ("MonGlacialSpike", "Glacial Spike"),
    ("MonHydra", "Hydra"),
    ("MonLightning", "Lightning"),
    ("MonChillingArmor", "Chilling Armor"),
    ("MonEnchant", "Enchant"),
    ("MonCharge", "Charge"),
    ("MonSmite", "Smite"),
    ("MonWhirlwind", "Whirlwind"),
    ("MonShout", "Shout"),
    ("MonBash", "Bash"),
]

# Vanilla missile clones paired with Mon* Sorceress spells (so missiles.txt Skill & Range stay 100% vanilla)
MONSTER_MISSILE_CLONES = [
    ("mon_blizzardcenter", "blizzardcenter", "MonBlizzard"),
    ("mon_chainlightning", "chainlightning", "MonChainLightning"),
    ("mon_fireball", "fireball", "MonFireBall"),
    ("mon_frostnova", "frostnova", "MonFrostNova"),
    ("mon_glacialspike", "glacialspike", "MonGlacialSpike"),
    ("mon_lightningbolt", "lightningbolt", "MonLightning"),
    ("mon_chillingarmorbolt", "chillingarmorbolt", "MonChillingArmor"),
    ("mon_slinger_gascloud", "rancidgascloud", ""),
    ("mon_frozenhorror_blast", "frozenhorror arcticblast1", "Horror Arctic Blast"),
    ("mon_magic_melee_hit", "unholybolt1", ""),
]


def apply_skill_missile_updates(rows_by_name: Dict[str, Dict[str, str]], rows: list = None, headers: list = None) -> None:
    """Apply all class and environmental skill-related missile updates (called by weapons_armor.build_missiles)."""
    pal_engine.apply_table_patches("missiles.txt", headers, rows)
    apply_env_and_boss_missiles(rows_by_name)
    bar_engine.apply_table_patches("missiles.txt", headers, rows)
    ass_engine.apply_table_patches("missiles.txt", headers, rows)
    sorc_engine.apply_table_patches("missiles.txt", headers, rows)
    # Append 100% vanilla missile clones for monster-cast Mon* Sorceress spells
    if rows is not None and headers is not None:
        _, van_m_rows = read_excel_tsv("missiles.txt")
        van_m_by_name = {r.get("Missile", ""): r for r in van_m_rows if r.get("Missile")}
        next_mid = max((int(r["*ID"]) for r in rows if (r.get("*ID") or "").isdigit()), default=900) + 1
        for new_m, van_m, mon_sk in MONSTER_MISSILE_CLONES:
            if new_m in rows_by_name or van_m not in van_m_by_name:
                continue
            mr = {h: van_m_by_name[van_m].get(h, "") for h in headers}
            mr["Missile"] = new_m
            mr["*ID"] = str(next_mid)
            next_mid += 1
            if mr.get("Skill"):
                mr["Skill"] = mon_sk
            mr["*eol"] = "0"
            rows.append(mr)
            rows_by_name[new_m] = mr
        # Isolate Act 2 Slinger gas potion (pantherpotgreen) from Castalia's reworked player Miasma
        # cloud (rancidgascloud) so Lost City Slingers throw a vanilla green poison cloud with no knockback.
        if "pantherpotgreen" in rows_by_name and "mon_slinger_gascloud" in rows_by_name:
            rows_by_name["pantherpotgreen"]["HitSubMissile1"] = "mon_slinger_gascloud"
            rows_by_name["pantherpotgreen"]["CltHitSubMissile1"] = "mon_slinger_gascloud"
        if "mon_frozenhorror_blast" in rows_by_name:
            ab = rows_by_name["mon_frozenhorror_blast"]
            ab["MinELev2"], ab["MaxELev2"] = "3", "5"
            ab["MinELev3"], ab["MaxELev3"] = "5", "7"
            ab["MinELev4"], ab["MaxELev4"] = "5", "7"
        # Diegetic Magic-damage hit feedback: apply vanilla `bonespiritexplode` burst +
        # `paladin_holybolt_impact_1` chime to all Magic-damage monster missiles.
        for mag_m in ("unholybolt1", "unholybolt2", "unholybolt3", "unholybolt4", "monbonespirit", "baal inferno", "succubusmiss", "undeadmissile4"):
            if mag_m in rows_by_name:
                rows_by_name[mag_m]["ExplosionMissile"] = "bonespiritexplode"
                rows_by_name[mag_m]["HitSound"] = "paladin_holybolt_impact_1"
        if "undeadmissile2" in rows_by_name:
            rows_by_name["undeadmissile2"]["ExplosionMissile"] = "fireexplode"
        if "undeadmissile3" in rows_by_name:
            rows_by_name["undeadmissile3"]["ExplosionMissile"] = "iceexplode"
        if "undeadmissile4" in rows_by_name:
            # Convert Abyss/Oblivion Knight `SkullUnholy` from silent Physical to pure Magic
            # and dial L1 down (-15 dmg at slvl 6) so Normal Abyss Knights land right at ~57-61 in-game.
            um4 = rows_by_name["undeadmissile4"]
            um4["EType"] = "mag"
            um4["EMin"] = "7"
            um4["EMax"] = "11"
            um4["MinDamage"] = ""
            um4["MaxDamage"] = ""
            for _lv, _step in ((1, "7"), (2, "9"), (3, "10"), (4, "10"), (5, "10")):
                um4[f"MinELev{_lv}"] = _step
                um4[f"MaxELev{_lv}"] = _step
                um4[f"MinLevDam{_lv}"] = ""
                um4[f"MaxLevDam{_lv}"] = ""
        if "succubusmiss" in rows_by_name:
            # Convert Succubus/Siren Blood Stars from unintended Physical SrcDamage=128 to pure Magic
            rows_by_name["succubusmiss"]["SrcDamage"] = ""
            rows_by_name["succubusmiss"]["EType"] = "mag"
        if "mon_magic_melee_hit" in rows_by_name:
            mm = rows_by_name["mon_magic_melee_hit"]
            mm["Vel"] = "48"
            mm["MaxVel"] = "48"
            mm["Range"] = "5"
            mm["Size"] = "3"
            mm["CelFile"] = "null"
            mm["AlwaysExplode"] = ""
            mm["CollideKill"] = "1"
            mm["ExplosionMissile"] = "bonespiritexplode"
            mm["HitSound"] = "paladin_holybolt_impact_1"
            mm["TravelSound"] = ""
            mm["EType"] = "mag"
            # Shared melee Magic proc curve (0% Magic Res):
            # Lv 1: 8-12 | Lv 2: 14-22 | Lv 4: 26-42 | Lv 6: 38-62 | Lv 7: 44-72
            # Lv 9: 62-100 | Lv 11: 86-136 | Lv 12: 98-154
            mm["EMin"] = "8"
            mm["EMax"] = "12"
            mm["MinELev1"], mm["MaxELev1"] = "6", "10"
            mm["MinELev2"], mm["MaxELev2"] = "12", "18"
            mm["MinELev3"], mm["MaxELev3"] = "16", "24"
            mm["MinELev4"], mm["MaxELev4"] = "16", "24"


def build_skills_and_desc(cfg: dict) -> Tuple[str, str]:
    s_headers, s_rows = read_excel_tsv("skills.txt")
    by_name = {r["skill"]: r for r in s_rows if r.get("skill")}

    # Stretch the 6 skill tier unlock requirements across the 1-40 Normal difficulty curve:
    # Vanilla: 1 / 6 / 12 / 18 / 24 / 30  ->  Mod: 1 / 8 / 16 / 24 / 32 / 40
    tier_reqlevel_map = {"1": "1", "6": "8", "12": "16", "18": "24", "24": "32", "30": "40"}
    for r in s_rows:
        if r.get("charclass"):
            rl = r.get("reqlevel", "")
            if rl in tier_reqlevel_map:
                r["reqlevel"] = tier_reqlevel_map[rl]
            # Linear charge-repair cost progression by skill reqlevel (with Castalia's rep_mult=768):
            # skReq 1 (~63g/chg, ~3.2k full) -> skReq 40 (~335g/chg, ~40k full at 120 charges).
            req_i = int(r.get("reqlevel") or "1")
            if r.get("cost mult"):
                r["cost mult"] = str(max(1, 4 + int(round(req_i * 0.35))))
            if r.get("cost add"):
                r["cost add"] = str(max(1, 75 + int(round(req_i * 7.5))))
        else:
            if r.get("cost mult"):
                r["cost mult"] = scale_int(r["cost mult"], 0.06, min_val=1)
            if r.get("cost add"):
                r["cost add"] = scale_int(r["cost add"], 0.06, min_val=1)

    d_headers, d_rows = read_excel_tsv("skilldesc.txt")
    by_desc = {r["skilldesc"]: r for r in d_rows if r.get("skilldesc")}

    # 1. Paladin & Barbarian declarative layout + per-skill JSON specs
    pal_engine.apply_layout(by_name, by_desc)
    pal_engine.apply_table_patches("skills.txt", s_headers, s_rows)
    pal_engine.apply_table_patches("skilldesc.txt", d_headers, d_rows)

    bar_engine.apply_layout(by_name, by_desc)
    bar_engine.apply_table_patches("skills.txt", s_headers, s_rows)
    bar_engine.apply_table_patches("skilldesc.txt", d_headers, d_rows)

    # 2. Environmental Trap Skills & Act Boss Signature Spells
    for t_skill in ("PoisonBallTrap", "CursedBallTrapRight", "CursedBallTrapLeft"):
        if t_skill in by_name:
            ts = by_name[t_skill]
            ts["HitShift"] = "8"
            ts["MinDam"], ts["MaxDam"] = "70", "200"
            for idx, (mn, mx) in enumerate(zip(("55", "105", "155", "175", "195"), ("170", "320", "470", "530", "590")), 1):
                ts[f"MinLevDam{idx}"], ts[f"MaxLevDam{idx}"] = mn, mx

    for boss_skill in (
        "PrimeLightning", "PrimeBolt", "MephistoMissile", "MephFrostNova",
        "DiabLight", "DiabCold", "DiabFire",
        "Baal Nova", "Baal Inferno", "Baal Cold Missiles",
    ):
        if boss_skill in by_name:
            bs = by_name[boss_skill]
            for dcol in (
                "MinDam", "MaxDam", "MinLevDam1", "MinLevDam2", "MinLevDam3", "MinLevDam4", "MinLevDam5",
                "MaxLevDam1", "MaxLevDam2", "MaxLevDam3", "MaxLevDam4", "MaxLevDam5",
                "EMin", "EMax", "EMinLev1", "EMinLev2", "EMinLev3", "EMinLev4", "EMinLev5",
                "EMaxLev1", "EMaxLev2", "EMaxLev3", "EMaxLev4", "EMaxLev5",
            ):
                if bs.get(dcol):
                    bs[dcol] = scale_int(bs[dcol], 1.40)

    for frame_idx, sdesc_key, _cls_dir, _spr_prefix, _icon_cel in CUSTOM_MERC_SKILL_ICONS:
        if sdesc_key in by_desc:
            by_desc[sdesc_key]["HireableIconCel"] = str(frame_idx)

    # 3. Assassin & Sorceress declarative layout + per-skill JSON specs
    ass_engine.apply_layout(by_name, by_desc)
    ass_engine.apply_table_patches("skills.txt", s_headers, s_rows)
    ass_engine.apply_table_patches("skilldesc.txt", d_headers, d_rows)

    sorc_engine.apply_layout(by_name, by_desc)
    sorc_engine.apply_table_patches("skills.txt", s_headers, s_rows)
    sorc_engine.apply_table_patches("skilldesc.txt", d_headers, d_rows)

    # 4b. Append hidden QA Conduction self-aura skill (always present to keep skill IDs stable;
    #     lvl 1 = Fire, lvl 2 = Lightning, lvl 3 = Cold; crafted via qa_conduction_test Cube recipes).
    if "QA Conduction" not in by_name and "Might" in by_name:
        qa_id = max(int(r.get("*Id") or 0) for r in s_rows) + 1
        qa_row = {h: "" for h in s_headers}
        qa_row["skill"] = "QA Conduction"
        qa_row["*Id"] = str(qa_id)
        qa_row["skilldesc"] = "lightning mastery"
        qa_row["srvdofunc"] = "65"
        qa_row["cltdofunc"] = ""
        qa_row["range"] = "none"
        qa_row["aura"] = "1"
        qa_row["InGame"] = "1"
        qa_row["InTown"] = "1"
        qa_row["immediate"] = "1"
        qa_row["HitShift"] = "8"
        qa_row["aurafilter"] = "73731"
        qa_row["aurastate"] = "sorc_conduction"
        qa_row["auratargetstate"] = "sorc_conduction"
        qa_row["aurarangecalc"] = "2"
        qa_row["perdelay"] = "10"
        qa_row["aurastat1"] = "target0"
        qa_row["aurastatcalc1"] = "lvl * 1000 + 50"
        qa_row["aurastat2"] = "passive_fire_mastery"
        qa_row["aurastatcalc2"] = "(lvl == 1) ? 30 : 0"
        qa_row["aurastat3"] = "passive_ltng_mastery"
        qa_row["aurastatcalc3"] = "(lvl == 2) ? 30 : 0"
        qa_row["aurastat4"] = "passive_cold_mastery"
        qa_row["aurastatcalc4"] = "(lvl == 3) ? 30 : 0"
        qa_row["aurastat5"] = "target1"
        qa_row["aurastatcalc5"] = "101"
        qa_row["aurastat6"] = "item_slash_damage_percent"
        qa_row["aurastatcalc6"] = "76"
        qa_row["*eol"] = "0"
        s_rows.append(qa_row)
        by_name["QA Conduction"] = qa_row

    # 5. Globally scrub all player-side elemental resistance pierce (passive_*_pierce)
    #    and Sunder Charm immunity pierce (item_pierce_*_immunity) stats/calcs across skills.txt
    if "Apocalypse" in by_name:
        by_name["Apocalypse"]["aurastat1"] = ""
        by_name["Apocalypse"]["aurastatcalc1"] = ""
    _forbidden_pierce_tokens = (
        "passive_fire_pierce", "passive_ltng_pierce", "passive_cold_pierce",
        "passive_pois_pierce", "passive_mag_pierce", "passive_dmg_pierce",
        "item_pierce_fire_immunity", "item_pierce_light_immunity", "item_pierce_ltng_immunity",
        "item_pierce_cold_immunity", "item_pierce_poison_immunity",
        "item_pierce_damage_immunity", "item_pierce_magic_immunity",
    )
    for _r in s_rows:
        for _pi in range(1, 15):
            _scol, _ccol = f"passivestat{_pi}", f"passivecalc{_pi}"
            if _scol in _r or _ccol in _r:
                _sval = _r.get(_scol, "")
                _cval = _r.get(_ccol, "")
                if any(tok in _sval or tok in _cval for tok in _forbidden_pierce_tokens):
                    if _scol in _r:
                        _r[_scol] = ""
                    if _ccol in _r:
                        _r[_ccol] = ""
        for _ai in range(1, 7):
            _scol, _ccol = f"aurastat{_ai}", f"aurastatcalc{_ai}"
            _sval = _r.get(_scol, "")
            _cval = _r.get(_ccol, "")
            if any(tok in _sval or tok in _cval for tok in _forbidden_pierce_tokens):
                _r[_scol] = ""
                _r[_ccol] = ""

    # Append hidden global Stamina Fatigue proc skill (cast via combat events on Boots/Armor/Gloves/Belts):
    # Inverse severity-vs-duration curve for Stamina % (clc1):
    #   >=65%: 0% (1 frame -> clears prior fatigue)
    #   50%:  -5% for 29.7s | 25%: -16% for 8.9s | 10%: -33% for 3.1s | 0-5%: -45% for 2.0-2.3s
    # Exempt: Barbarian Bloodlust (stat('skill_chillingarmor'.accr) > 0) and Mercenaries/Monsters (maxstamina < 256).
    if not any(r.get("skill") == "Stamina Fatigue" for r in s_rows):
        max_sid = max((int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").isdigit()), default=428)
        sf = {h: "" for h in s_headers}
        sf["skill"] = "Stamina Fatigue"
        sf["*Id"] = str(max_sid + 1)
        sf["srvdofunc"] = "18"
        sf["aurastate"] = "stamina_fatigue"
        sf["auralencalc"] = "(stat('skill_chillingarmor'.accr)>0)?1:((clc1<50)?min(750,50+(clc1*clc1*5)/18):1)"
        sf["calc1"] = "(stat('stamina'.accr)*100)/max(256,stat('maxstamina'.accr))"
        sf["*calc1 desc"] = "Current Stamina %"
        sf["calc2"] = "((clc1<50)?min(45,max(0,1000/(clc1+13)-15)):0)*((stat('skill_chillingarmor'.accr)>0)?0:1)*((stat('maxstamina'.accr)<256)?0:1)"
        sf["*calc2 desc"] = "Base stamina exhaustion scalar P (0..45, Bloodlust & Merc exempt)"
        # Normalized per-stat D2R frame weights so FRW/IAS/FCR/FHR/FBR suffer uniform real-frame slowdown:
        # FRW 0.89x (-40% max, avoids moonwalk), IAS 0.75x (-33% max), FCR 0.80x (-36% max), FHR/FBR 0.40x (-18% max, base speed 50)
        sf["aurastat1"] = "item_fastermovevelocity"
        sf["aurastatcalc1"] = "0-(clc2*8)/9"
        sf["aurastat2"] = "item_fasterattackrate"
        sf["aurastatcalc2"] = "0-(clc2*3)/4"
        sf["aurastat3"] = "item_fastercastrate"
        sf["aurastatcalc3"] = "0-(clc2*4)/5"
        sf["aurastat4"] = "item_fastergethitrate"
        sf["aurastatcalc4"] = "0-(clc2*2)/5"
        sf["aurastat5"] = "item_fasterblockrate"
        sf["aurastatcalc5"] = "0-(clc2*2)/5"
        # Non-zero inert marker stat ensures srvdofunc=18 always overwrites & wipes any prior fatigue state
        # in 1 frame (0.04s) when Bloodlust is active or Stamina recovers >= 65%
        sf["aurastat6"] = "create_season"
        sf["aurastatcalc6"] = "1"
        sf["enhanceable"] = "1"
        sf["attackrank"] = "0"
        sf["range"] = "none"
        sf["anim"] = "SC"
        sf["seqtrans"] = "SC"
        sf["monanim"] = "SC"
        sf["ItemEffect"] = "1"
        sf["maxlvl"] = "20"
        sf["minmana"] = "0"
        sf["manashift"] = "8"
        sf["mana"] = "0"
        sf["lvlmana"] = "0"
        sf["InTown"] = "1"
        sf["InGame"] = "1"
        sf["HitShift"] = "8"
        sf["*eol"] = "0"
        s_rows.append(sf)

    # Neutralize `Townportal O Skill` (*Id 411) in the default non-Expedition build so a leaked
    # Summoning Stone can never open a two-way Town Portal in standard Solo / Open Party play.
    # (`expedition.py` restores `srvdofunc = 109` only when Expedition Mode is toggled ON.)
    for _r in s_rows:
        if (_r.get("*Id") or "").strip() == "411":
            _r["srvdofunc"] = ""
            break

    # Append hidden Stun Fatigue (domeleeattack) & Stun Reset (attackedinmelee / kill) helper skills:
    # Consecutive uninterrupted melee swings increment shortparam1 (1 -> 2 -> 3 -> 4, 5.0s window),
    # scaling Smite stun 100% -> 75% -> 50% -> 25% -> 0% on Hit 5+. Getting attacked in melee or scoring
    # a kill immediately fires Stun Reset (1-frame wipe via create_season=1), restoring 100% stun in brawls/hallways.
    if not any(r.get("skill") == "Stun Fatigue" for r in s_rows):
        max_sid = max((int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").isdigit()), default=428)
        stf = {h: "" for h in s_headers}
        stf["skill"] = "Stun Fatigue"
        stf["*Id"] = str(max_sid + 1)
        stf["srvdofunc"] = "18"
        stf["aurastate"] = "stun_fatigue"
        stf["auralencalc"] = "125"
        stf["aurastat1"] = "shortparam1"
        stf["aurastatcalc1"] = "min(4,stat('shortparam1'.accr)+1)"
        stf["enhanceable"] = "1"
        stf["attackrank"] = "0"
        stf["range"] = "none"
        stf["anim"] = "SC"
        stf["seqtrans"] = "SC"
        stf["monanim"] = "SC"
        stf["ItemEffect"] = "1"
        stf["maxlvl"] = "20"
        stf["minmana"] = "0"
        stf["manashift"] = "8"
        stf["mana"] = "0"
        stf["lvlmana"] = "0"
        stf["InTown"] = "1"
        stf["InGame"] = "1"
        stf["HitShift"] = "8"
        stf["*eol"] = "0"
        s_rows.append(stf)

    if not any(r.get("skill") == "Stun Reset" for r in s_rows):
        max_sid = max((int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").isdigit()), default=428)
        strst = {h: "" for h in s_headers}
        strst["skill"] = "Stun Reset"
        strst["*Id"] = str(max_sid + 1)
        strst["srvdofunc"] = "18"
        strst["aurastate"] = "stun_fatigue"
        strst["auralencalc"] = "1"
        strst["aurastat1"] = "create_season"
        strst["aurastatcalc1"] = "1"
        strst["enhanceable"] = "1"
        strst["attackrank"] = "0"
        strst["range"] = "none"
        strst["anim"] = "SC"
        strst["seqtrans"] = "SC"
        strst["monanim"] = "SC"
        strst["ItemEffect"] = "1"
        strst["maxlvl"] = "20"
        strst["minmana"] = "0"
        strst["manashift"] = "8"
        strst["mana"] = "0"
        strst["lvlmana"] = "0"
        strst["InTown"] = "1"
        strst["InGame"] = "1"
        strst["HitShift"] = "8"
        strst["*eol"] = "0"
        s_rows.append(strst)

    # Append Paladin gated item-aura corpse-reap helper (*Id 439) for 1-variable dual-aura test:
    if not any(r.get("skill") == "Pal Corpse Reap" for r in s_rows):
        max_sid = max((int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").isdigit()), default=438)
        pcr = {h: "" for h in s_headers}
        pcr["skill"] = "Pal Corpse Reap"
        pcr["*Id"] = str(max_sid + 1)
        pcr["aura"] = "1"
        pcr["srvdofunc"] = "82"
        pcr["srvmissilea"] = "redemption"
        pcr["cltmissilea"] = "redemption"
        pcr["aurafilter"] = "4354"
        pcr["aurastate"] = "pal_corpse_reap"
        pcr["aurarangecalc"] = "(stat('source_unit_id'.accr) > 0) ? (((16 + max(0, skill('Redemption'.lvl) - 1)) * (100 + ((stat('target0'.accr) - (stat('target0'.accr) / 1000) * 1000) * 2) / 3)) / 100) : 0"
        pcr["perdelay"] = "max(20, 50 - ((min(75, max(0, stat('item_slash_damage_percent'.accr) - 1)) * 15) / 75))"
        pcr["Param1"] = "16"
        pcr["Param2"] = "0"
        pcr["Param3"] = ""
        pcr["Param4"] = ""
        pcr["calc1"] = "(stat('source_unit_id'.accr) > 0) ? min(90, 35 + skill('Redemption'.blvl) * 3) : 0"
        pcr["calc2"] = "(stat('source_unit_id'.accr) > 0) ? (((6 + skill('Redemption'.lvl) * 3 / 2) * (100 + skill('Prayer'.blvl) * 7)) / 100) : 0"
        pcr["calc3"] = "(stat('source_unit_id'.accr) > 0) ? (((6 + skill('Redemption'.lvl) * 3 / 2) * (100 + skill('Meditation'.blvl) * 7)) / 200) : 0"
        pcr["enhanceable"] = "1"
        pcr["attackrank"] = "0"
        pcr["range"] = "none"
        pcr["anim"] = "SC"
        pcr["seqtrans"] = "SC"
        pcr["monanim"] = "SC"
        pcr["maxlvl"] = "20"
        pcr["minmana"] = "0"
        pcr["manashift"] = "8"
        pcr["mana"] = "0"
        pcr["lvlmana"] = "0"
        pcr["InTown"] = "1"
        pcr["InGame"] = "1"
        pcr["HitShift"] = "8"
        pcr["*eol"] = "0"
        s_rows.append(pcr)

    # All dynamic Conduction Boons/Busts and Stamina Fatigue speed penalties are computed natively
    # via D2RL::StatService (RulePlayers | RuleMonsters) in plugins/castalia/src/server_module.cpp,
    # leaving Castalia Core charms (cc1..cc4), Merc Core slots (mc1..mc3), and Summon sumskill slots
    # 100% free for parallel srvdofunc auras (e.g. Pal Corpse Reap on cc1) and combat itemevents.

    # Physical resistance strip alignment:
    # - Skill 66 (`Amplify Damage`): Monster Cursed/Ravager curse — keeps vanilla `amplifydamage`
    #   red overhead visual and strips exact -50% Physical Resist on players.
    # - Dedicated `Wither Armor` skill (ID 460, appended below): Player/item 2-tier Armor Break
    #   (-70% PDR) with distinct `witherarmor` state, `defense_curse` overlay, `curseweaken` silver
    #   ring, and custom shatter audio.
    # - Decrepify = 1-tier Armor Break (-35% PDR/Slow/Dmg).
    amp_tpl = None
    for _r in s_rows:
        sk_name = (_r.get("skill") or "").strip()
        if sk_name == "Amplify Damage":
            amp_tpl = dict(_r)
            _r["Param5"] = "50"
            _r["auratargetstate"] = "amplifydamage"
        elif sk_name == "Decrepify":
            _r["Param5"] = "-35"
    for _dr in d_rows:
        sd_name = (_dr.get("skilldesc") or "").strip()
        if sd_name == "amplify damage":
            _dr["descline3"] = "74"
            _dr["desctexta3"] = "ModArmorBreakTiers"
            _dr["desctextb3"] = ""
            _dr["desccalca3"] = "2"
            _dr["desccalcb3"] = ""
        elif sd_name == "decrepify":
            _dr["descline3"] = "74"
            _dr["desctexta3"] = "ModBarWarCryPhysMagBreak"
            _dr["desctextb3"] = ""
            _dr["desccalca3"] = "1"
            _dr["desccalcb3"] = ""

    # Append 8 dedicated monster-only aura clones (decoupled from Paladin Aura Mana Devotion clc6
    # and Resist Fire/Cold/Lightning synergies) for Curated Captains via monprop.txt `aura`.
    _, _van_s_rows = read_excel_tsv("skills.txt")
    _van_by_skill = {r.get("skill", ""): r for r in _van_s_rows if r.get("skill")}
    _mon_aura_clones = [
        ("MonBlessedAim", "Blessed Aim"),
        ("MonHolyFire", "Holy Fire"),
        ("MonHolyShock", "Holy Shock"),
        ("MonMight", "Might"),
        ("MonConcentration", "Concentration"),
        ("MonHolyFreeze", "Holy Freeze"),
        ("MonFanaticism", "Fanaticism"),
        ("MonConviction", "Conviction"),
    ] + MONSTER_SKILL_CLONES + [
        ("MonLowerResist", "Lower Resist"),
        ("MonHexweaverAura", "Conviction"),
        ("MonMagicMelee", "Bone Spirit"),
    ]
    _van_to_mon_missile = {van_m: new_m for new_m, van_m, _ in MONSTER_MISSILE_CLONES}
    _existing_skills = {r.get("skill", "") for r in s_rows}
    for mon_name, van_name in _mon_aura_clones:
        if mon_name in _existing_skills or van_name not in _van_by_skill:
            continue
        max_sid = max((int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").isdigit()), default=430)
        mr = {h: _van_by_skill[van_name].get(h, "") for h in s_headers}
        mr["skill"] = mon_name
        mr["*Id"] = str(max_sid + 1)
        mr["charclass"] = ""
        mr["skilldesc"] = ""
        mr["reqlevel"] = ""
        mr["reqskill1"] = ""
        mr["reqskill2"] = ""
        mr["reqskill3"] = ""
        for _pi in range(1, 7):
            if f"passivestat{_pi}" in mr:
                mr[f"passivestat{_pi}"] = ""
            if f"passivecalc{_pi}" in mr:
                mr[f"passivecalc{_pi}"] = ""
        for _mcol in ("srvmissile", "srvmissilea", "srvmissileb", "srvmissilec", "cltmissile", "cltmissilea", "cltmissileb", "cltmissilec"):
            _mv = (mr.get(_mcol) or "").strip()
            if _mv in _van_to_mon_missile:
                mr[_mcol] = _van_to_mon_missile[_mv]
        if mon_name == "MonConviction":
            # Castalia-tuned monster Conviction: -22%..-50% Fire/Cold/Ltng Res (never vanilla -125%)
            mr["aurastatcalc1"] = "0 - min(50, 20 + lvl * 2)"
            mr["aurastatcalc2"] = "0 - min(50, 20 + lvl * 2)"
            mr["aurastatcalc3"] = "0 - min(50, 20 + lvl * 2)"
        elif mon_name == "MonChainLightning":
            # Castalia-tuned Gloam Chain Lightning: ~11-13% Player HP/hit across N/NM/Hell @ 30% Res
            # (threatening lightning chains without vanilla off-screen instant-kill spikes).
            mr["EMin"] = "8"
            mr["EMax"] = "48"
            mr["EMinLev1"] = "4"
            mr["EMaxLev1"] = "18"
            mr["EMinLev2"] = "10"
            mr["EMaxLev2"] = "36"
            mr["EMinLev3"] = "14"
            mr["EMaxLev3"] = "48"
            mr["EMinLev4"] = "14"
            mr["EMaxLev4"] = "48"
        elif mon_name == "MonMagicMelee":
            # Point-blank melee Magic-damage proc (used via monprop.txt hit-skill)
            # fires invisible fast `mon_magic_melee_hit` -> single `bonespiritexplode` + chime.
            mr["srvmissile"] = ""
            mr["cltmissile"] = ""
            mr["srvmissilea"] = "mon_magic_melee_hit"
            mr["cltmissilea"] = "mon_magic_melee_hit"
            mr["srvmissileb"] = ""
            mr["cltmissileb"] = ""
            mr["stsound"] = ""
            mr["dosound"] = ""
            mr["EType"] = ""
            mr["EMin"] = ""
            mr["EMax"] = ""
            for _lv in range(1, 6):
                mr[f"EMinLev{_lv}"] = ""
                mr[f"EMaxLev{_lv}"] = ""
            mr["EDmgSymPerCalc"] = ""
        elif mon_name == "MonLowerResist":
            # Castalia Hexweaver monster-only Lower Resist curse (zero player access):
            # Debuffs all 5 elemental/magic resistances (-20% @ lvl1 N, -25% @ lvl2 NM, -35% @ lvl4 H)
            # for exact 8.0s (200 frames) in a compact 4-subtile radius.
            mr["aurastat1"] = "fireresist"
            mr["aurastat2"] = "lightresist"
            mr["aurastat3"] = "coldresist"
            mr["aurastat4"] = "poisonresist"
            mr["aurastat5"] = "magicresist"
            for _ai in range(1, 6):
                mr[f"aurastatcalc{_ai}"] = "0 - (15 + lvl * 5)"
            mr["Param1"] = "4"
            mr["Param2"] = "0"
            mr["Param3"] = "200"
            mr["Param4"] = "0"
        elif mon_name == "MonHexweaverAura":
            # Castalia Hexweaver debuff aura (cloned from Conviction, zero player access):
            # Invisible caster ring (mon_onhit_trigger), applies Lower Resist curse visual + audio on players
            # within ~16 yards (aurarangecalc=24): -30% @ lvl1 N, -40% @ lvl2 NM, -50% @ lvl4 H across all 5 resists.
            mr["aurastate"] = "mon_onhit_trigger"
            mr["auratargetstate"] = "mon_hexweaver_debuff"
            mr["aurarangecalc"] = "24"
            mr["aurastat1"] = "fireresist"
            mr["aurastat2"] = "lightresist"
            mr["aurastat3"] = "coldresist"
            mr["aurastat4"] = "poisonresist"
            mr["aurastat5"] = "magicresist"
            for _ai in range(1, 6):
                mr[f"aurastatcalc{_ai}"] = "0 - (20 + min(3, lvl) * 10)"
            mr["aurastat6"] = ""
            mr["aurastatcalc6"] = ""
            mr["stsound"] = ""
            mr["stsoundclass"] = ""
            mr["dosound"] = ""
            mr["castoverlay"] = ""
        mr["*eol"] = "0"
        s_rows.append(mr)
        _existing_skills.add(mon_name)

    if amp_tpl is not None and "Wither Armor" not in _existing_skills:
        max_sid = max(int(r["*Id"]) for r in s_rows if (r.get("*Id") or "").strip().isdigit())
        wa = dict(amp_tpl)
        wa["skill"] = "Wither Armor"
        wa["*Id"] = str(max_sid + 1)
        wa["charclass"] = ""
        wa["reqlevel"] = ""
        wa["reqskill1"] = ""
        wa["reqskill2"] = ""
        wa["reqskill3"] = ""
        wa["skilldesc"] = "amplify damage"
        wa["Param5"] = "70"
        wa["auratargetstate"] = "witherarmor"
        wa["cltmissilea"] = "curseweaken"
        wa["ItemCastSound"] = ""
        wa["*eol"] = "0"
        s_rows.append(wa)
        _existing_skills.add("Wither Armor")

    # Isolate Act 5 Frozen Horror's Arctic Blast from Assassin Ice Sentry (which co-opted frozenhorror arcticblast1)
    if "Horror Arctic Blast" in by_name:
        by_name["Horror Arctic Blast"]["srvmissile"] = "mon_frozenhorror_blast"
        by_name["Horror Arctic Blast"]["cltmissile"] = "mon_frozenhorror_blast"
    if "DiabCold" in by_name:
        by_name["DiabCold"]["dosound"] = "paladin_holybolt_impact_1"
    if "SuccubusBolt" in by_name:
        # Pure Magic Blood Star scaling (0% Magic Res): ~9.5% HP Normal, ~9.5% NM, ~10.8% Hell
        sb = by_name["SuccubusBolt"]
        sb["EType"] = "mag"
        sb["EMin"], sb["EMax"] = "24", "36"
        sb["EMinLev1"], sb["EMaxLev1"] = "7", "10"
        sb["EMinLev2"], sb["EMaxLev2"] = "18", "24"
        sb["EMinLev3"], sb["EMaxLev3"] = "26", "34"
        sb["EMinLev4"], sb["EMaxLev4"] = "26", "34"

    p_skills = write_excel_tsv("skills.txt", s_headers, s_rows)
    p_desc = write_excel_tsv("skilldesc.txt", d_headers, d_rows)
    return p_skills, p_desc


def build_skill_strings(cfg: dict) -> str:
    entries = read_strings_json("skills.json")
    updates = [
        # Castalia has no Town Portals in Standard Mode; Townportal O Skill (*Id 411) is exclusively
        # the Expedition Summoning Stone's `Summon Ally` skill, so bake its name & tooltip statically.
        (5008, "skillan219", "Summon Ally"),
        (5007, "skillld219", "Opens a 15-second one-way portal from Town for fallen allies"),
        # Castalia Armor Break tooltips (Wither Armor = 2 tiers, Decrepify = 1 tier)
        (61190, "ModArmorBreakTiers", "Armor Break: %d Tiers"),
        (0, "skillname66", "Wither Armor"),
        (0, "skillsd66", "curse - breaks enemy physical armor"),
        (0, "skillld66", "curses enemies, breaking up to 2 tiers of armor"),
        (0, "skillan66", "Wither Armor"),
        (0, "skillld87", "curses enemies, slowing, weakening, and breaking armor"),
    ]
    for eng in CLASS_ENGINES:
        updates.extend(eng.string_updates())
    entries = upsert_string_entries(entries, updates)
    return write_strings_json("skills.json", entries)


def _build_wither_armor_overlay() -> str:
    """Register Castalia's dedicated curdled-blood `wither_armor` overlay in overlay.txt + HD VFX."""
    import json as _json
    import os
    import shutil as _shutil
    from mod_builder.common import MOD_ROOT

    ov_headers, ov_rows = read_excel_tsv("overlay.txt")
    by_ov = {r.get("overlay", ""): r for r in ov_rows if r.get("overlay")}
    if "wither_armor" not in by_ov and "defense_curse" in by_ov:
        max_id = max(int(r["*ID"]) for r in ov_rows if (r.get("*ID") or "").isdigit())
        w = dict(by_ov["defense_curse"])
        w["overlay"] = "wither_armor"
        w["*ID"] = str(max_id + 1)
        w["Red"] = "90"
        w["Green"] = "8"
        w["Blue"] = "12"
        ov_rows.append(w)
    ov_txt_path = write_excel_tsv("overlay.txt", ov_headers, ov_rows)

    src_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "assets", "vfx", "wither_armor",
    )
    grad_dst = os.path.join(MOD_ROOT, "data", "hd", "vfx", "textures", "gradient")
    vfx_dst = os.path.join(MOD_ROOT, "data", "hd", "vfx", "particles", "overlays", "common", "wither_armor")
    ov_json_dst = os.path.join(MOD_ROOT, "data", "hd", "overlays", "common", "wither_armor.json")
    os.makedirs(grad_dst, exist_ok=True)
    os.makedirs(vfx_dst, exist_ok=True)
    os.makedirs(os.path.dirname(ov_json_dst), exist_ok=True)

    tex_files = (
        "t_fx_wither_grd1_castal.texture",
        "t_fx_wither_grd2_castalia.texture",
        "t_fx_wither_grd3_castali.texture",
    )
    for fn in tex_files:
        sp = os.path.join(src_dir, fn)
        if os.path.isfile(sp):
            _shutil.copy2(sp, os.path.join(grad_dst, fn))
    p_src = os.path.join(src_dir, "vfx_wither_armor.particles")
    if os.path.isfile(p_src):
        _shutil.copy2(p_src, os.path.join(vfx_dst, "vfx_wither_armor.particles"))

    ov_def = {
        "dependencies": {
            "particles": [{"path": "data/hd/vfx/particles/overlays/common/wither_armor/vfx_wither_armor.particles"}],
            "models": [],
            "skeletons": [],
            "animations": [],
            "textures": [
                {"path": "data/hd/vfx/textures/light/T_FX_light_basic_glow.texture"},
                {"path": "data/hd/vfx/textures/gradient/t_fx_wither_grd1_castal.texture"},
                {"path": "data/hd/vfx/textures/gradient/t_fx_wither_grd2_castalia.texture"},
                {"path": "data/hd/vfx/textures/gradient/t_fx_wither_grd3_castali.texture"},
            ],
            "physics": [],
            "json": [],
            "variantdata": [],
            "objecteffects": [],
            "other": [],
        },
        "type": "OverlayDefinition",
        "name": "wither_armor",
        "entities": [
            {
                "type": "Entity",
                "name": "entity_root",
                "id": 3263132523,
                "components": [
                    {
                        "type": "VfxDefinitionComponent",
                        "name": "entity_root_VfxDefinition",
                        "filename": "data/hd/vfx/particles/overlays/common/wither_armor/vfx_wither_armor.particles",
                        "hardKillOnDestroy": False,
                    }
                ],
            }
        ],
    }
    with open(ov_json_dst, "w", encoding="utf-8") as f:
        _json.dump(ov_def, f, separators=(",", ":"))
    return f"{ov_txt_path}, {ov_json_dst}"


def build_skills_all(cfg: dict) -> str:
    import time

    from mod_builder import skill_order
    from mod_builder.affixes import build_itemstatcost
    from mod_builder.weapons_armor import build_missiles

    run_started_at = time.time() - 1.0
    p0 = build_itemstatcost(cfg)
    p1 = build_states(cfg)
    p2, p3 = build_skills_and_desc(cfg)
    p4 = build_skill_strings(cfg)
    p5 = build_missiles(cfg)
    p6 = _build_submenu_skillicon_pair(".sprite", 132, 130)
    p7 = _build_submenu_skillicon_pair(".lowend.sprite", 67, 65)
    p8 = _build_baskillicon_pair(".sprite", 132, 130)
    p9 = _build_baskillicon_pair(".lowend.sprite", 67, 65)
    p10 = _build_baskilltree_pair()
    p11 = _build_barbarian_state_machine()
    p12 = build_pettype(cfg)
    p13 = _build_assassin_state_machine()
    p14 = _build_animdata()
    hd_pairs = []
    for eng in CLASS_ENGINES:
        hd_pairs.extend(eng.hd_missile_pairs())
    for new_m, van_m, _ in MONSTER_MISSILE_CLONES:
        if van_m == "rancidgascloud":
            hd_target = "poison_sparks"
        elif van_m == "frozenhorror arcticblast1":
            hd_target = "expansion_arctic_blast_ice"
        elif new_m == "mon_magic_melee_hit":
            hd_target = "null"
        else:
            hd_target = van_m
        hd_pairs.append((new_m, hd_target))
    p15 = update_mod_hd_missiles_json(hd_pairs)
    p16 = _build_chargeboltsentry_hd()
    p17 = _build_asskilltree_pair()
    p18 = _build_asskillicon_pair()
    p19 = f"{sorc_tree.build_soskilltree_pair()}, {sorc_icons.build_soskillicon_pair()}"
    p20 = sorc_sm.build_sorceress_state_machine()
    # Must run LAST: every state machine above was generated from vanilla in the source skill-id space.
    p21 = f"{len(skill_order.remap_state_machines(run_started_at))} state machines skill-id remapped"
    from mod_builder.classes.doc_gen import sync_class_docs
    p22 = f"{len(sync_class_docs())} class docs synced"
    p23 = _build_wither_armor_overlay()
    return f"{p0}, {p1}, {p2}, {p3}, {p4}, {p5}, {p6}, {p7}, {p8}, {p9}, {p10}, {p11}, {p12}, {p13}, {p14}, {p15}, {p16}, {p17}, {p18}, {p19}, {p20}, {p21}, {p22}, {p23}"
