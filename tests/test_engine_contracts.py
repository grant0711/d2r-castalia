"""
test_engine_contracts.py
Engine Crash, Referential Integrity, and Function-to-Column Coupling Contracts.
Encodes universal D2R C++ engine rules across all rows without hardcoding single-skill balance numbers.
"""
import json
import os
import unittest
from typing import Dict

from tests.fixture import (
    get_indexed_tables,
    load_all_string_keys,
    read_mod_hd_items_json,
    read_mod_tsv,
    read_vanilla_tsv,
)
from mod_builder.common import MOD_EXCEL, MOD_ROOT, MOD_STRINGS, load_config, read_strings_json


class TestEngineContracts(unittest.TestCase):
    """Universal D2R engine referential, binary-bound, and function-coupling contracts."""

    def test_zero_elemental_or_sunder_pierce_in_player_skills(self):
        """
        Foundational Mod Boundary: Player skills and summons in skills.txt must NEVER
        grant or inherit elemental resistance pierce (passive_*_pierce) or Sunder Charm
        immunity pierce (item_pierce_*_immunity).
        """
        _, skill_rows = read_mod_tsv("skills.txt")
        forbidden_pierce_tokens = (
            "passive_fire_pierce",
            "passive_ltng_pierce",
            "passive_cold_pierce",
            "passive_pois_pierce",
            "passive_mag_pierce",
            "passive_dmg_pierce",
            "item_pierce_fire_immunity",
            "item_pierce_light_immunity",
            "item_pierce_ltng_immunity",
            "item_pierce_cold_immunity",
            "item_pierce_poison_immunity",
            "item_pierce_damage_immunity",
            "item_pierce_magic_immunity",
        )
        for r in skill_rows:
            sname = r.get("skill", "")
            for col, val in r.items():
                if not val or col.startswith("*"):
                    continue
                for tok in forbidden_pierce_tokens:
                    self.assertNotIn(
                        tok,
                        val,
                        f"skills.txt ({sname}.{col}): forbidden elemental/sunder pierce stat {tok!r} in {val!r}",
                    )

    def test_states_and_overlay_referential_integrity(self):
        _, state_rows = read_mod_tsv("states.txt")
        _, ov_rows = read_mod_tsv("overlay.txt") if os.path.isfile(os.path.join(MOD_EXCEL, "overlay.txt")) else read_vanilla_tsv("overlay.txt")
        valid_overlays = {r["overlay"] for r in ov_rows if r.get("overlay")}
        states_by_name = {r["state"]: r for r in state_rows if r.get("state")}

        self.assertEqual(
            states_by_name.get("staminapot", {}).get("stambarblue", ""),
            "",
            "states.txt: staminapot.stambarblue must be cleared",
        )
        for r in state_rows:
            st_name = r.get("state", "")
            for ocol in (
                "overlay1",
                "overlay2",
                "overlay3",
                "overlay4",
                "pgsvoverlay",
                "castoverlay",
                "removerlay",
            ):
                oval = r.get(ocol, "").strip()
                if oval:
                    self.assertIn(
                        oval,
                        valid_overlays,
                        f"states.txt ({st_name}): {ocol}={oval!r} not found in overlay.txt",
                    )

    def test_skills_and_missiles_referential_integrity(self):
        idx = get_indexed_tables()
        states_by_name = idx["states_by_name"]
        missiles_by_name = idx["missiles_by_name"]
        _, skill_rows = read_mod_tsv("skills.txt")
        _, missile_rows = read_mod_tsv("missiles.txt")

        for r in skill_rows:
            sname = r.get("skill", "")
            if not sname:
                continue
            for scol in ("aurastate", "auratargetstate", "passivestate"):
                st = r.get(scol, "").strip()
                if st:
                    self.assertIn(
                        st,
                        states_by_name,
                        f"skills.txt ({sname}): {scol}={st!r} missing from states.txt",
                    )
            for mcol in (
                "srvmissile",
                "srvmissilea",
                "srvmissileb",
                "srvmissilec",
                "cltmissile",
                "cltmissilea",
                "cltmissileb",
                "cltmissilec",
            ):
                ms = r.get(mcol, "").strip()
                if ms:
                    self.assertIn(
                        ms,
                        missiles_by_name,
                        f"skills.txt ({sname}): {mcol}={ms!r} missing from missiles.txt",
                    )

        for mr in missile_rows:
            mname = mr.get("Missile", "")
            if not mname:
                continue
            for sm_col in (
                "ExplosionMissile",
                "SubMissile1",
                "SubMissile2",
                "SubMissile3",
                "HitSubMissile1",
                "HitSubMissile2",
                "HitSubMissile3",
                "HitSubMissile4",
                "CltSubMissile1",
                "CltSubMissile2",
                "CltSubMissile3",
                "CltHitSubMissile1",
                "CltHitSubMissile2",
                "CltHitSubMissile3",
                "CltHitSubMissile4",
            ):
                sm_val = mr.get(sm_col, "").strip()
                if sm_val:
                    self.assertIn(
                        sm_val,
                        missiles_by_name,
                        f"missiles.txt ({mname}): {sm_col}={sm_val!r} missing from missiles.txt",
                    )

    def test_skill_and_missile_function_column_coupling_rules(self):
        """
        Verify engine function-to-column contracts across ALL skills and missiles:
        - Rollback skills (cltdofunc=37 or srvdofunc=13) must have 0 < Param2 <= 100
        - Blade Shield periodic aura pulse (srvdofunc=28) requires aurastate, perdelay, and srvmissile
        - Ground AoE spawner (srvdofunc=99) requires srvmissilea & cltmissilea
        - Charge consumer (srvstfunc=39 with progressive_ aurastate) requires calc2='' and auralencalc='12'
        - Charge-Up attacks (srvstfunc=23, srvdofunc=34) require anim='A1', seqtrans='A1', seqnum='', weapsel='', itypea1='mele'
        - Ground AoE visual spawner missiles (pCltDoFunc=48) require CltSubMissile1
        """
        idx = get_indexed_tables()
        missiles_by_name = idx["missiles_by_name"]
        _, skill_rows = read_mod_tsv("skills.txt")

        for r in skill_rows:
            sname = r.get("skill", "")
            if not sname:
                continue

            # Rule 1: Animation rollback bounds (Zeal / Fury / Fend)
            if r.get("cltdofunc") == "37" or r.get("srvdofunc") == "13":
                p2 = r.get("Param2", "").strip()
                if p2:
                    val = int(p2)
                    self.assertTrue(
                        0 < val <= 100,
                        f"skills.txt ({sname}): rollback Param2={val} out of safe (0..100] bounds",
                    )

            # Rule 2a: srvdofunc=28 + aura=1 (Blade Shield periodic pulse) must use srvmissile + aurastate + perdelay
            if r.get("srvdofunc") == "28" and r.get("aura") == "1":
                self.assertTrue(
                    bool(r.get("aurastate", "").strip()),
                    f"skills.txt ({sname}): srvdofunc=28 (aura=1) requires aurastate",
                )
                self.assertTrue(
                    bool(r.get("perdelay", "").strip()),
                    f"skills.txt ({sname}): srvdofunc=28 (aura=1) requires perdelay",
                )
                self.assertTrue(
                    bool(r.get("srvmissile", "").strip()),
                    f"skills.txt ({sname}): srvdofunc=28 (aura=1) reads srvmissile (not srvmissilea)",
                )

            # Rule 2b: srvstfunc=14 + srvdofunc=28 (Fire Wall line spawner) requires srvmissilea
            if r.get("srvstfunc") == "14" and r.get("srvdofunc") == "28":
                self.assertTrue(
                    bool(r.get("srvmissilea", "").strip()),
                    f"skills.txt ({sname}): Fire Wall spawner (srvstfunc=14, srvdofunc=28) requires srvmissilea",
                )

            # Rule 3: srvdofunc=99 (Shock Web ground AoE throw) requires srvmissilea & cltmissilea
            if r.get("srvdofunc") == "99" and r.get("charclass") in ("sor", "ass"):
                sma = r.get("srvmissilea", "").strip()
                cma = r.get("cltmissilea", "").strip()
                self.assertTrue(
                    bool(sma and cma),
                    f"skills.txt ({sname}): srvdofunc=99 requires both srvmissilea and cltmissilea",
                )
                ms_row = missiles_by_name.get(cma, {})
                if ms_row.get("pCltDoFunc") == "48":
                    self.assertTrue(
                        bool(ms_row.get("CltSubMissile1", "").strip()),
                        f"missiles.txt ({cma}): pCltDoFunc=48 requires CltSubMissile1",
                    )

            # Rule 4: srvstfunc=39 charge consumer contract (must evaluate to 12 frames in solo play)
            if r.get("srvstfunc") == "39" and r.get("aurastate", "").startswith("progressive_"):
                from tests.calc_eval import eval_d2_expr

                self.assertEqual(
                    r.get("calc2", "").strip(),
                    "",
                    f"skills.txt ({sname}): srvstfunc=39 charge consumer must have calc2=''",
                )
                al_expr = r.get("auralencalc", "").strip()
                self.assertEqual(
                    eval_d2_expr(al_expr, r, slvl=10, stats={"skill_enchant": 0}, skills_by_name=idx["skills_by_name"]),
                    12,
                    f"skills.txt ({sname}): srvstfunc=39 charge consumer must evaluate auralencalc to 12 in solo play, got {al_expr!r}",
                )

            # Rule 5: Assassin Charge-Up attacks (srvstfunc=23, srvdofunc=34)
            if r.get("charclass") == "ass" and r.get("srvstfunc") == "23" and r.get("srvdofunc") == "34":
                self.assertEqual(r.get("weapsel"), "", f"{sname}: Charge-Up must have weapsel=''")
                self.assertEqual(r.get("itypea1"), "mele", f"{sname}: Charge-Up must have itypea1='mele'")
                self.assertEqual(r.get("anim"), "A1", f"{sname}: Charge-Up must use anim='A1'")
                self.assertEqual(r.get("seqtrans"), "A1", f"{sname}: Charge-Up must use seqtrans='A1'")
                self.assertEqual(r.get("seqnum"), "", f"{sname}: Charge-Up must have seqnum=''")

            # Rule 6: Player skills using Ancients Escalation Hooks (srvdofunc=170 Korlic Leap / srvdofunc=168 Talic Whirlwind)
            # must reference an existing skill *Id in calc5 (for 170) or calc6 (for 168), and match the class helper contract.
            if r.get("charclass") and r.get("srvdofunc") == "170":
                esc_id = r.get("calc5", "").strip()
                esc_lvl = int(r.get("calc6") or "0")
                self.assertIn(
                    esc_id,
                    idx["skills_by_id"],
                    f"skills.txt ({sname}): srvdofunc=170 calc5={esc_id!r} does not match any *Id in skills.txt",
                )
                self.assertGreaterEqual(esc_lvl, 1, f"skills.txt ({sname}): srvdofunc=170 calc6 (level) must be >= 1")
                target_sk = idx["skills_by_id"][esc_id]
                if r.get("charclass") == "bar":
                    self.assertEqual(
                        target_sk.get("skill"),
                        "Bar Stamina Reflex",
                        f"skills.txt ({sname}): Barbarian srvdofunc=170 calc5={esc_id} resolved to {target_sk.get('skill')!r} instead of 'Bar Stamina Reflex'",
                    )
                    self.assertEqual(target_sk.get("EType"), "stam")
                    self.assertEqual((target_sk.get("auraevent1"), target_sk.get("auraeventfunc1")), ("install", "3"))

            if r.get("charclass") and r.get("srvdofunc") == "168":
                esc_id = r.get("calc6", "").strip()
                esc_lvl = int(r.get("calc2") or "0")
                esc_pct = int(r.get("calc3") or "0")
                self.assertIn(
                    esc_id,
                    idx["skills_by_id"],
                    f"skills.txt ({sname}): srvdofunc=168 calc6={esc_id!r} does not match any *Id in skills.txt",
                )
                self.assertGreaterEqual(esc_lvl, 1, f"skills.txt ({sname}): srvdofunc=168 calc2 (level) must be >= 1")
                self.assertTrue(1 <= esc_pct <= 100, f"skills.txt ({sname}): srvdofunc=168 calc3 (chance %) must be 1..100")
                target_sk = idx["skills_by_id"][esc_id]
                if r.get("charclass") == "bar":
                    self.assertEqual(
                        target_sk.get("skill"),
                        "Bar Stamina Reflex",
                        f"skills.txt ({sname}): Barbarian srvdofunc=168 calc6={esc_id} resolved to {target_sk.get('skill')!r} instead of 'Bar Stamina Reflex'",
                    )
                    self.assertEqual(target_sk.get("EType"), "stam")
                    self.assertEqual((target_sk.get("auraevent1"), target_sk.get("auraeventfunc1")), ("install", "3"))
                elif r.get("charclass") == "ass":
                    self.assertEqual(
                        target_sk.get("skill"),
                        "Ass Whirl Shred",
                        f"skills.txt ({sname}): Assassin srvdofunc=168 calc6={esc_id} resolved to {target_sk.get('skill')!r} instead of 'Ass Whirl Shred'",
                    )

    def test_skilldesc_string_keys_and_format_guards(self):
        all_str_keys = load_all_string_keys()
        _, desc_rows = read_mod_tsv("skilldesc.txt")
        forbidden_warlock_keys = {"ModStr2u"}
        forbidden_line19_fmt_keys = {"StrSkillRadiusSingular", "StrSkill29", "StrSkill18", "StrSkill62"}

        for r in desc_rows:
            dname = r.get("skilldesc", "")
            if not dname:
                continue
            for col, val in r.items():
                if col.startswith(("desctext", "dsc2text", "dsc3text")) and val:
                    self.assertNotIn(
                        val,
                        forbidden_warlock_keys,
                        f"skilldesc.txt ({dname}): {col}={val!r} uses forbidden Warlock string key",
                    )
                    self.assertFalse(
                        dname == "sanctuary" and val == "Skillname224",
                        "skilldesc.txt (sanctuary): forbidden Skillname224 reference",
                    )
                    self.assertIn(
                        val,
                        all_str_keys,
                        f"skilldesc.txt ({dname}): {col}={val!r} not found in any string JSON table",
                    )

            for pfx in ("descline", "dsc2line", "dsc3line"):
                t_pfx = pfx.replace("line", "text")
                for idx_n in range(1, 8):
                    if r.get(f"{pfx}{idx_n}", "").strip() == "19":
                        for ab in ("a", "b"):
                            tk = r.get(f"{t_pfx}{ab}{idx_n}", "").strip()
                            self.assertNotIn(
                                tk,
                                forbidden_line19_fmt_keys,
                                f"skilldesc.txt ({dname}): {pfx}{idx_n}=19 uses %d format string {tk!r} (use descline=36)",
                            )

    def test_custom_string_ids_and_shared_json_completeness(self):
        # 1. Shared items.json and item-names.json cross-module keys
        hd_map = read_mod_hd_items_json()
        for req_code in ("wm2", "yp2", "vp2", "bml", "um1", "vk1", "sw1", "va1", "ky2", "ky3", "z00"):
            self.assertIn(req_code, hd_map, f"data/hd/items/items.json: missing {req_code!r}")
        self.assertEqual(hd_map.get("um1"), "hammer/horadric_malus")
        self.assertEqual(hd_map.get("bml"), "hammer/horadric_malus")

        mod_item_names_path = os.path.join(MOD_STRINGS, "item-names.json")
        with open(mod_item_names_path, "r", encoding="utf-8-sig") as f:
            mod_item_names = {e.get("Key") for e in json.load(f) if isinstance(e, dict)}
        for req_key in ("wm2", "bml", "um1", "opl", "vk1", "ky2", "ky3", "z00"):
            self.assertIn(req_key, mod_item_names, f"item-names.json: missing {req_key!r}")

        # 2. Vanilla monsters.json keys must never be overwritten (except explicitly intentional overrides)
        allowed_mon_overrides = {
            "uniquecursed": "",        # Blanked "Cursed" — rendered via Ravager archetype on unified subline
            "monsteruniqueprop7": "",  # Blanked "Multiple Shots" — rendered via Marksman archetype on unified subline
            "monsteruniqueprop9": "",  # Blanked "Aura Enchanted" for Castalia v1.2 Unique Archetype Director
            "minion": "",              # Blanked "Minion" — rendered as "<Archetype> Minion" on unified subline
            "UndeadDescriptX": "",     # Blanked "Undead" — rendered on unified Castalia native subline
            "DemonID": "",             # Blanked "Demon" — rendered on unified Castalia native subline
        }
        van_mon_strings = {
            e["Key"]: e["enUS"]
            for e in read_strings_json("monsters.json")
            if isinstance(e, dict) and "Key" in e
        }
        with open(os.path.join(MOD_STRINGS, "monsters.json"), "r", encoding="utf-8-sig") as f:
            for e in json.load(f):
                if isinstance(e, dict) and "Key" in e:
                    mk = e["Key"]
                    if mk in allowed_mon_overrides:
                        self.assertEqual(
                            e.get("enUS"),
                            allowed_mon_overrides[mk],
                            f"monsters.json: intentional override {mk!r} had unexpected value",
                        )
                    elif mk in van_mon_strings:
                        self.assertEqual(
                            e.get("enUS"),
                            van_mon_strings[mk],
                            f"monsters.json: existing vanilla key {mk!r} was overwritten",
                        )

        # 3. Zero custom string ID (>= 60000) collisions across all JSON tables
        seen_custom_ids: Dict[int, str] = {}
        for sfn in (
            "item-names.json",
            "item-modifiers.json",
            "item-nameaffixes.json",
            "skills.json",
            "ui.json",
            "quests.json",
        ):
            sp = os.path.join(MOD_STRINGS, sfn)
            with open(sp, "r", encoding="utf-8-sig") as f:
                for e in json.load(f):
                    if isinstance(e, dict):
                        sid = int(e.get("id") or 0)
                        skey = str(e.get("Key") or "")
                        if sid >= 60000:
                            self.assertNotIn(
                                sid,
                                seen_custom_ids,
                                f"Duplicate custom string id={sid}: {sfn}:{skey} collides with {seen_custom_ids.get(sid)}",
                            )
                            seen_custom_ids[sid] = f"{sfn}:{skey}"

        # 4. Compiled HD sprites & Barbarian 3D state machine completeness
        for rel_sp in (
            "herb/herb.sprite",
            "torch/torch.sprite",
            "body_part/tail.sprite",
            "key/skeleton_key.sprite",
            "body_part/jawbone.sprite",
            "body_part/horn.sprite",
            "potion/elixir.sprite",
            "potion/healing_potion.sprite",
            "potion/full_healing_potion.sprite",
            "potion/mana_potion.sprite",
            "potion/full_mana_potion.sprite",
            "potion/rejuv_potion.sprite",
        ):
            sp_path = os.path.join(MOD_ROOT, "data/hd/global/ui/items/misc", rel_sp)
            self.assertTrue(os.path.exists(sp_path), f"Missing compiled HD sprite: {sp_path}")

        barb_sm_path = os.path.join(
            MOD_ROOT, "data/hd/character/player/barbarian/barbarian_state_machine.json"
        )
        self.assertTrue(os.path.exists(barb_sm_path), f"Missing Barbarian 3D state machine: {barb_sm_path}")
        with open(barb_sm_path, "r", encoding="utf-8") as f:
            barb_sm = json.load(f)
        barb_seq_states = {
            (s.get("modeId"), s.get("skillIndex"), s.get("stepIndex")): s
            for s in barb_sm.get("states", [])
        }
        from mod_builder.skill_order import remap_id

        shield_charge = remap_id(139)  # 'Stun' row (Shield Charge) after the tier-contiguous id permutation
        for req_key in ((18, shield_charge, 0), (18, shield_charge, 1), (18, 107, 0), (18, 107, 1)):
            self.assertIn(
                req_key,
                barb_seq_states,
                f"barbarian_state_machine.json missing sequence state {req_key}",
            )

    def test_calc_formula_character_length_limits(self):
        """Every calc/formula cell in skills.txt, skilldesc.txt, and missiles.txt must stay
        strictly under D2R's 255-byte TSV formula buffer (enforced ceiling: 248 chars), and
        must never contain D2R's unspaced ternary unary-minus hazard ('?-')."""
        max_chars = 248
        violations = []
        for fn, id_col in (("skills.txt", "skill"), ("skilldesc.txt", "skilldesc"), ("missiles.txt", "Missile")):
            _, rows = read_mod_tsv(fn)
            for r in rows:
                name = r.get(id_col, "")
                if not name:
                    continue
                for col, val in r.items():
                    if not val:
                        continue
                    cl = col.lower()
                    if any(tok in cl for tok in ("calc", "sym", "len", "range", "petmax")):
                        if len(val) > max_chars:
                            violations.append(
                                f"{fn} ({name}) {col}: {len(val)} chars > {max_chars} limit ({val[:80]}...)"
                            )
                        if "?-" in val:
                            violations.append(
                                f"{fn} ({name}) {col}: unspaced '?-' unary minus hazard ({val})"
                            )
        self.assertEqual(violations, [], "D2R calc formula limits violated:\n" + "\n".join(violations))

    def test_itemstatcost_and_engine_pitfall_contracts(self):
        """Enforce verified D2R C++ engine pitfalls documented in docs/engine/STATS_AND_PITFALLS.md."""
        # 1. itemstatcost.txt: never append rows past vanilla ID 367 (heraldtier),
        #    never corrupt lastexp (29) or armor_override_percent (182), and never mix op + Encode=2 itemevents.
        _, isc_rows = read_mod_tsv("itemstatcost.txt")
        _, van_isc_rows = read_vanilla_tsv("itemstatcost.txt")
        van_isc_by_stat = {r["Stat"]: r for r in van_isc_rows if r.get("Stat")}

        max_id = max(int(r["*ID"]) for r in isc_rows if (r.get("*ID") or "").isdigit())
        self.assertLessEqual(max_id, 367, f"itemstatcost.txt max *ID={max_id} exceeds vanilla 367 ceiling")

        for protected_stat in ("lastexp", "armor_override_percent"):
            mod_r = next((r for r in isc_rows if r.get("Stat") == protected_stat), None)
            van_r = van_isc_by_stat.get(protected_stat)
            self.assertIsNotNone(mod_r, f"itemstatcost.txt missing protected stat {protected_stat!r}")
            for col in ("Encode", "itemevent1", "itemeventfunc1", "itemevent2", "itemeventfunc2"):
                self.assertEqual(
                    mod_r.get(col, ""),
                    van_r.get(col, ""),
                    f"itemstatcost.txt ({protected_stat}.{col}) mutated from vanilla {van_r.get(col, '')!r}",
                )

        for r in isc_rows:
            if r.get("Encode", "").strip() == "2" and r.get("itemevent1", "").strip():
                self.assertEqual(
                    r.get("op", "").strip(),
                    "",
                    f"itemstatcost.txt ({r.get('Stat')}): Encode=2 itemevent row must have empty op",
                )

        # 2. skills.txt: srvdofunc=23 (Blaze) and srvdofunc=29 / periodic=1 aura/delay hazards
        #    (scoped to the 7 Castalia playable classes; untouched vanilla Warlock skills have their own C++ paths)
        _, skill_rows = read_mod_tsv("skills.txt")
        castalia_classes = {"ama", "sor", "nec", "pal", "bar", "dru", "ass"}
        for r in skill_rows:
            sname = r.get("skill", "")
            if not sname or r.get("charclass") not in castalia_classes:
                continue
            if r.get("srvdofunc") == "23":
                for col in ("aurafilter", "auratargetstate") + tuple(f"aurastat{i}" for i in range(1, 7)):
                    self.assertEqual(
                        r.get(col, "").strip(),
                        "",
                        f"skills.txt ({sname}): srvdofunc=23 (Blaze) must leave {col} empty",
                    )
            if r.get("periodic") == "1":
                for col in ("localdelay", "globaldelay"):
                    self.assertEqual(
                        r.get(col, "").strip(),
                        "",
                        f"skills.txt ({sname}): periodic=1 re-arms {col} on every tick; leave empty",
                    )
            if r.get("srvdofunc") == "29":
                for col in ("localdelay", "globaldelay", "aurafilter", "auratargetstate") + tuple(
                    f"aurastat{i}" for i in range(1, 7)
                ):
                    self.assertEqual(
                        r.get(col, "").strip(),
                        "",
                        f"skills.txt ({sname}): srvdofunc=29 must leave {col} empty",
                    )

        # 3. itemtypes.txt: EVERY Code must fit D2R's 4-byte FourCC limit
        _, it_rows = read_mod_tsv("itemtypes.txt")
        for r in it_rows:
            code = r.get("Code", "").strip()
            if code:
                self.assertLessEqual(
                    len(code),
                    4,
                    f"itemtypes.txt: Code {code!r} exceeds D2R's 4-char FourCC limit",
                )

        # 4. properties.txt: never use func2=11 (causes C++ crash / silent drop on dual-proc properties)
        _, prop_rows = read_mod_tsv("properties.txt")
        for r in prop_rows:
            self.assertNotEqual(
                r.get("func2", "").strip(),
                "11",
                f"properties.txt ({r.get('code')}): func2=11 is forbidden",
            )

        # 5. states.txt: self-incrementing stun_fatigue state must have empty group
        _, state_rows = read_mod_tsv("states.txt")
        states_by_name = {r["state"]: r for r in state_rows if r.get("state")}
        if "stun_fatigue" in states_by_name:
            self.assertEqual(
                states_by_name["stun_fatigue"].get("group", "").strip(),
                "",
                "states.txt: stun_fatigue must have empty group",
            )

        # 6. mod_config.json: production builds must never ship with economy.qa_* enabled
        cfg = load_config()
        econ = cfg.get("economy", {})
        for k, v in econ.items():
            if k.startswith("qa_"):
                self.assertFalse(v, f"mod_config.json: economy.{k} must be False in production config")

    def test_upstream_plugin_pins_and_provenance(self):
        """Every plugins/*/UPSTREAM_PIN.json must match schema v2, patch SHA-256, LICENSE, and local DLL SHA-256."""
        import importlib.machinery
        import importlib.util
        from mod_builder.common import REPO_ROOT

        cli_path = os.path.join(REPO_ROOT, "bin", "d2r-upstream")
        loader = importlib.machinery.SourceFileLoader("d2r_upstream_cli", cli_path)
        spec = importlib.util.spec_from_loader(loader.name, loader)
        up_mod = importlib.util.module_from_spec(spec)
        loader.exec_module(up_mod)

        pins = up_mod.discover_pins()
        self.assertGreaterEqual(len(pins), 2, "Expected at least 2 pinned upstream plugins")
        all_errors = []
        for name, pin_path, pin in pins:
            all_errors.extend(up_mod.verify_pin(name, pin_path, pin, require_dll=False))
        self.assertEqual(all_errors, [], "Upstream plugin pin provenance errors:\n" + "\n".join(all_errors))


if __name__ == "__main__":
    unittest.main()
