"""
test_item_invariants.py
Property-based invariants for weapons.txt, armor.txt, automagic.txt staffmods,
magicprefix/magicsuffix levelreq curves, locked unique/set parity, and oskill compatibility.
"""
import os
import unittest
from typing import Dict, Tuple

from tests.fixture import (
    get_indexed_tables,
    get_type_ancestors,
    read_mod_hd_items_json,
    read_mod_tsv,
    read_vanilla_tsv,
)
from mod_builder.common import MOD_EXCEL


class TestItemInvariants(unittest.TestCase):
    """Equipment, staffmod, affix, and unique/set compatibility contracts."""

    VENDOR_NAMES = (
        "Charsi", "Gheed", "Akara", "Fara", "Lysander", "Drognan",
        "Hratli", "Alkor", "Ormus", "Elzix", "Asheara", "Cain",
        "Halbu", "Malah", "Larzuk", "Anya", "Jamella",
    )

    @staticmethod
    def _vendor_types():
        from mod_builder.itemtypes_automagic import VENDOR_TYPE_MAP
        return VENDOR_TYPE_MAP.values()

    def test_weapons_armor_and_vendor_progression_invariants(self):
        _, van_weap_rows = read_vanilla_tsv("weapons.txt")
        van_weap_by_code = {r["code"]: r for r in van_weap_rows if r.get("code")}
        _, weap_rows = read_mod_tsv("weapons.txt")
        _, arm_rows = read_mod_tsv("armor.txt")
        _, npc_rows = read_mod_tsv("npc.txt")
        for nr in npc_rows:
            self.assertEqual(nr.get("rep mult"), "768")

        _, mod_isc_rows = read_mod_tsv("itemstatcost.txt")
        isc_by_stat = {r.get("Stat", ""): r for r in mod_isc_rows if r.get("Stat")}
        self.assertEqual(
            (isc_by_stat["item_charged_skill"].get("Multiply"), isc_by_stat["item_charged_skill"].get("Add")),
            ("1", "10"),
        )
        self.assertEqual(
            (isc_by_stat["item_damagetargetac"].get("Save Bits"), isc_by_stat["item_damagetargetac"].get("Save Add")),
            ("10", "512"),
        )
        for zero_st in (
            "armorclass", "mindamage", "maxdamage", "secondary_mindamage",
            "secondary_maxdamage", "item_throw_mindamage", "item_throw_maxdamage", "maxdurability",
        ):
            zr = isc_by_stat[zero_st]
            self.assertEqual((zr.get("Multiply"), zr.get("Add")), ("0", "0"))

        ranged_only_types = {"bow", "abow", "xbow", "tpot"}
        expected_weap_ap = {
            "staf": "310", "wand": "311", "scep": "312", "orb": "303",
            "h2h": "315", "h2h2": "315", "aspe": "302", "ajav": "308",
        }
        for r in weap_rows:
            code = r.get("code", "")
            wtype = r.get("type", "")
            if not code or not wtype or code == "um1":
                continue
            if wtype != "tpot":
                for vn in self.VENDOR_NAMES:
                    self.assertFalse(r.get(f"{vn}Min") or r.get(f"{vn}Max"))
            if r.get("spawnable") != "1" or wtype == "tpot" or code in ("bml", "um1"):
                continue
            if wtype in set(self._vendor_types()):
                continue
            vw = van_weap_by_code.get(code)
            if vw and r.get("nodurability") != "1" and int(vw.get("durability") or "0") > 0:
                exp_dur = min(255, int(vw["durability"]) * 2)
                self.assertEqual(int(r.get("durability") or "0"), exp_dur)
            self.assertTrue(2 <= int(r.get("cost") or "0") <= 50000)

            if code == r.get("normcode"):
                exp_nm = r.get("ubercode") if r.get("ubercode") != code else "xxx"
                exp_hell = r.get("ultracode") if r.get("ultracode") != code else "xxx"
                self.assertEqual((r.get("NightmareUpgrade"), r.get("HellUpgrade")), (exp_nm, exp_hell))
            # Split field-dropped weapons (type in VENDOR_TYPE_MAP) must NOT be stocked by vendors
            from mod_builder.itemtypes_automagic import VENDOR_TYPE_MAP
            if wtype in VENDOR_TYPE_MAP:
                for vn in self.VENDOR_NAMES:
                    self.assertFalse(r.get(f"{vn}MagicMin") or r.get(f"{vn}MagicMax"))
            elif code == r.get("normcode"):
                stocked_vendors = [vn for vn in self.VENDOR_NAMES if int(r.get(f"{vn}MagicMax") or "0") >= 1]
                self.assertEqual(len(stocked_vendors), 1)
                self.assertEqual(r.get(f"{stocked_vendors[0]}MagicLvl"), "1")

            if wtype not in ranged_only_types:
                self.assertGreaterEqual(int(r.get("rangeadder") or "0"), 1)
            if wtype in ("jave", "ajav"):
                expected_min = 3 if code in ("glv", "9gl", "7gl", "tsp", "9ts", "7ts") else 2
                self.assertGreaterEqual(int(r.get("rangeadder") or "0"), expected_min)
            if wtype in ("jave", "ajav", "tkni", "taxe"):
                self.assertEqual((r.get("nodurability"), r.get("hasinv")), ("1", "1"))
            for dcol in ("mindam", "maxdam", "2handmindam", "2handmaxdam", "minmisdam", "maxmisdam"):
                dval = r.get(dcol, "")
                if dval:
                    self.assertLessEqual(int(dval), 255, f"weapons.txt ({code}): {dcol}={dval} overflows uint8_t (255)")
            if wtype in expected_weap_ap:
                if wtype == "staf":
                    conduit_ap = {
                        "lst": "324", "8ls": "324", "6ls": "324",
                        "cst": "325", "8cs": "325", "6cs": "325",
                        "bst": "326", "8bs": "326", "6bs": "326",
                    }
                    self.assertEqual(r.get("auto prefix"), conduit_ap.get(code, "310"))
                else:
                    self.assertEqual(r.get("auto prefix"), expected_weap_ap[wtype])

        expected_arm_ap = {
            "phlm": {"313", "322"},
            "pelt": {"314", "323"},
            "head": {"305"},
            "ashd": {"304", "318", "319"},
        }
        for r in arm_rows:
            code = r.get("code", "")
            if not code:
                continue
            for vn in self.VENDOR_NAMES:
                self.assertFalse(r.get(f"{vn}Min") or r.get(f"{vn}Max"))
            if r.get("spawnable") != "1":
                continue
            atype = r.get("type", "")
            if atype in expected_arm_ap:
                self.assertIn(r.get("auto prefix"), expected_arm_ap[atype])
            self.assertTrue(50 <= int(r.get("cost") or "0") <= 50000)

    def test_automagic_staffmod_brackets_match_skill_reqlevel_gates(self):
        _, auto_rows = read_mod_tsv("automagic.txt")
        _, sk_rows = read_mod_tsv("skills.txt")
        sk_req_by_id = {
            int(r["*Id"]): (r.get("charclass", ""), int(r.get("reqlevel") or "0"), r["skill"])
            for r in sk_rows
            if r.get("*Id")
        }
        grp_to_cls = {
            "303": "sor", "304": "pal", "305": "nec", "310": "sor", "311": "nec",
            "312": "pal", "313": "bar", "314": "dru", "315": "ass",
            "318": "pal", "319": "pal", "322": "bar", "323": "dru",
        }
        bracket_to_reqcap = {
            ("1", "7"): 1, ("8", "15"): 8, ("16", "23"): 16,
            ("24", "31"): 24, ("32", "39"): 32, ("40", ""): 40,
        }
        curated_band_reqcap = {
            ("8", "23"): 8, ("24", "39"): 24, ("40", ""): 40,
        }
        seen_by_grp_bracket = {
            (g, b): set()
            for g in grp_to_cls
            for b in bracket_to_reqcap
        }

        for r in auto_rows:
            grp = r.get("group", "")
            if grp not in grp_to_cls:
                continue
            cls_code = grp_to_cls[grp]
            bkey = (r.get("level", ""), r.get("maxlevel", ""))
            has_sr = any(r.get(f"mod{idx}code") == "skill-rand" for idx in (1, 2, 3))
            if not has_sr:
                self.assertIn(bkey, curated_band_reqcap, f"Unexpected curated band {bkey} in group {grp}")
                continue
            self.assertIn(bkey, bracket_to_reqcap)
            req_cap = bracket_to_reqcap[bkey]
            row_ranges = []
            for idx in (1, 2, 3):
                if r.get(f"mod{idx}code") == "skill-rand":
                    lo = int(r[f"mod{idx}min"])
                    hi = int(r[f"mod{idx}max"])
                    self.assertLessEqual(lo, hi)
                    for prev_lo, prev_hi in row_ranges:
                        self.assertTrue(hi < prev_lo or lo > prev_hi)
                    row_ranges.append((lo, hi))
                    for sid in range(lo, hi + 1):
                        s_cls, s_req, s_name = sk_req_by_id.get(sid, ("", 999, "?"))
                        self.assertEqual(s_cls, cls_code)
                        self.assertLessEqual(s_req, req_cap, f"Leaked skill {sid} ({s_name})")
                        seen_by_grp_bracket[(grp, bkey)].add(sid)

        for (grp, bkey), seen_ids in seen_by_grp_bracket.items():
            cls_code = grp_to_cls[grp]
            req_cap = bracket_to_reqcap[bkey]
            expected_ids = {sid for sid, (c, rq, _) in sk_req_by_id.items() if c == cls_code and rq <= req_cap}
            self.assertEqual(seen_ids, expected_ids)

    def test_affixes_and_locked_unique_set_oskill_compatibility(self):
        # Numeric refs are written in SOURCE skill ids (pre tier-contiguous permutation) and mapped to final ids,
        # because this test inspects built tables (see mod_builder/skill_order.py).
        from mod_builder.skill_order import remap_id

        def _final(*refs):
            return {str(remap_id(int(x))) if x.isdigit() else x for x in refs}

        teleport_refs = _final("54", "Teleport")
        forbidden_skill_refs = _final(
            "37", "40", "43", "46", "50", "52", "54", "58", "60", "61", "63", "65", "91",
            "Warmth", "Frozen Armor", "Telekinesis", "Blaze", "Shiver Armor",
            "Enchant", "Teleport", "Energy Shield", "Chilling Armor",
            "Fire Mastery", "Lightning Mastery", "Cold Mastery", "Lower Resist",
        )
        forbidden_pierce_props = {"pierce-fire", "pierce-cold", "pierce-ltng", "pierce-pois", "pierce-mag"}

        for afx_fn in ("magicprefix.txt", "magicsuffix.txt"):
            _, afx_rows = read_mod_tsv(afx_fn)
            for r in afx_rows:
                if r.get("spawnable") != "1":
                    continue
                if "jewl" in {r.get(f"itype{i}", "").strip() for i in range(1, 8)}:
                    self.assertGreaterEqual(int(r.get("level") or "1"), 2)
                m1c = r.get("mod1code", "").strip()
                m1p = r.get("mod1param", "").strip()
                self.assertNotIn(m1c, forbidden_pierce_props | {"pierce-dmg"})
                if m1c in ("charged", "oskill", "skill", "att-skill", "hit-skill", "gethit-skill"):
                    self.assertNotIn(m1p, forbidden_skill_refs)
                if r.get("version") != "0":
                    name = r.get("Name", "")
                    alvl = int(r.get("level") or "1")
                    lreq = int(r.get("levelreq") or "0")
                    self.assertLessEqual(lreq, 74, f"{afx_fn} {name} levelreq={lreq} exceeds 74 cap")
                    # Iconic high-tier Rare affixes must retain authentic Vanilla levelreq
                    # (Crafted penalty is softened directly via -5 item_levelreq in cubemain.txt)
                    if r.get("rare") == "1":
                        if name == "Cruel" and alvl == 56:
                            self.assertGreaterEqual(lreq, 48)
                        elif name == "Ferocious" and alvl == 41:
                            self.assertGreaterEqual(lreq, 33)
                        elif name == "Godly" and alvl == 50:
                            self.assertGreaterEqual(lreq, 43)

        # Verify item_levelreq is signed 8-bit (Save Add = 32) so negative Crafted offsets save cleanly
        _, isc_rows = read_mod_tsv("itemstatcost.txt")
        lreq_stat = next((r for r in isc_rows if r.get("Stat") == "item_levelreq"), None)
        self.assertIsNotNone(lreq_stat)
        self.assertEqual(lreq_stat.get("Signed"), "1")
        self.assertEqual(lreq_stat.get("Save Bits"), "8")
        self.assertEqual(lreq_stat.get("Save Add"), "32")

        # Verify locked unique/set table parity & oskill compatibility
        locked_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "tools", "mod_builder", "locked_tables")
        )
        for lfn in ("uniqueitems.txt", "setitems.txt", "sets.txt"):
            lpath = os.path.join(locked_dir, lfn)
            mpath = os.path.join(MOD_EXCEL, lfn)
            self.assertTrue(os.path.exists(lpath), f"locked_tables/{lfn} is missing")
            with open(lpath, "rb") as f1, open(mpath, "rb") as f2:
                self.assertEqual(f1.read(), f2.read(), f"MOD_EXCEL/{lfn} diverges from locked_tables/{lfn}")

        idx = get_indexed_tables()
        skill_by_name = idx["skills_by_lower"]
        skill_by_id = idx["skills_by_id"]
        _, weap_rows = read_mod_tsv("weapons.txt")
        _, arm_rows = read_mod_tsv("armor.txt")
        _, it_rows = read_mod_tsv("itemtypes.txt")
        weap_type_by_code = {r["code"]: r.get("type", "") for r in weap_rows if r.get("code")}
        arm_type_by_code = {r["code"]: r.get("type", "") for r in arm_rows if r.get("code")}

        def _validate_oskill(table_label: str, item_code: str, sk_ref: str, item_oskills: set):
            srow = skill_by_name.get(sk_ref.lower()) or skill_by_id.get(sk_ref)
            self.assertIsNotNone(srow, f"{table_label}: invalid oskill {sk_ref!r}")
            self.assertNotEqual(srow.get("aura"), "1", f"{table_label}: oskill {sk_ref!r} is a Paladin aura")
            st1 = srow.get("State1", "").strip()
            if st1 and srow.get("restrict", "").strip() == "2":
                has_wolf = bool({"Wearwolf", "Werewolf", "223"} & item_oskills)
                has_bear = bool({"Wearbear", "Werebear", "228"} & item_oskills)
                self.assertTrue((st1 == "wolf" and has_wolf) or (st1 == "bear" and has_bear))
            self.assertNotIn(sk_ref, teleport_refs | {"380", "Blood Boil"})
            if item_code in weap_type_by_code:
                wtype = weap_type_by_code[item_code]
                anc = get_type_ancestors(wtype)
                req_itypes = [srow.get(f"itypea{k}", "").strip() for k in (1, 2, 3) if srow.get(f"itypea{k}", "").strip()]
                if req_itypes:
                    self.assertTrue(any(rt in anc for rt in req_itypes), f"{table_label}: weapon {item_code} incompatible with {sk_ref}")

        _, van_u_rows = read_vanilla_tsv("uniqueitems.txt")
        van_u_by_idx = {r["index"]: r for r in van_u_rows if r.get("index")}
        _, mod_u_rows = read_mod_tsv("uniqueitems.txt")
        seen_added_oskills: Dict[str, str] = {}
        seen_added_auras_by_slot: Dict[Tuple[str, str], str] = {}

        # Hard Castalia boundary: NO Unique Charms (cm1/cm2/cm3) or Unique Jewels (jew/cjw) may be spawnable
        for r in mod_u_rows:
            if r.get("spawnable") != "1" or r.get("disabled") == "1":
                continue
            code = r.get("code", "").strip()
            self.assertNotIn(code, ("cm1", "cm2", "cm3", "jew", "cjw"), f"uniqueitems.txt ({r.get('index')}): Unique Charms & Jewels are disabled")

        for r in mod_u_rows:
            if r.get("spawnable") != "1" or r.get("disabled") == "1":
                continue
            u_idx = r.get("index", "")
            code = r.get("code", "")
            sb = "weapon" if code in weap_type_by_code else arm_type_by_code.get(code, code)
            van_r = van_u_by_idx.get(u_idx)
            van_props = {van_r.get(f"prop{i}", "").strip() for i in range(1, 13)} if van_r else set()
            item_oskills = {r.get(f"par{i}", "").strip() for i in range(1, 13) if r.get(f"prop{i}", "").strip() == "oskill"}
            for i in range(1, 13):
                p = r.get(f"prop{i}", "").strip()
                par = r.get(f"par{i}", "").strip()
                self.assertNotEqual(p, "nofreeze")
                self.assertNotIn(p, forbidden_pierce_props)
                if p in ("charged", "oskill", "skill", "gethit-skill", "hit-skill", "att-skill", "levelup-skill", "kill-skill", "death-skill"):
                    self.assertNotIn(par, teleport_refs)
                    if p in ("charged", "oskill", "gethit-skill", "hit-skill", "att-skill", "levelup-skill"):
                        self.assertNotIn(par, forbidden_skill_refs)
                if p == "oskill":
                    _validate_oskill(f"uniqueitems.txt ({u_idx})", code, par, item_oskills)
                    if "oskill" not in van_props:
                        self.assertNotIn(par, seen_added_oskills)
                        seen_added_oskills[par] = u_idx
                elif p == "aura" and "aura" not in van_props:
                    arow = skill_by_id.get(par) or skill_by_name.get(par.lower())
                    self.assertIsNotNone(arow)
                    self.assertEqual(arow.get("aura"), "1")
                    if par != "Pal Corpse Reap":
                        self.assertNotIn((sb, par), seen_added_auras_by_slot)
                        seen_added_auras_by_slot[(sb, par)] = u_idx

    def test_locked_tables_match_vanilla_schema(self):
        """Every table in tools/mod_builder/locked_tables/ must match the exact column headers of vanilla-reference/."""
        import os
        from mod_builder.common import REPO_ROOT
        from tests.fixture import read_vanilla_tsv

        locked_dir = os.path.join(REPO_ROOT, "tools/mod_builder/locked_tables")
        self.assertTrue(os.path.isdir(locked_dir), f"Missing locked_tables dir: {locked_dir}")
        for fn in sorted(os.listdir(locked_dir)):
            if not fn.endswith(".txt"):
                continue
            with open(os.path.join(locked_dir, fn), "r", encoding="utf-8", errors="replace") as f:
                lock_headers = f.readline().rstrip("\r\n").split("\t")
            van_headers, _ = read_vanilla_tsv(fn)
            self.assertEqual(
                lock_headers,
                van_headers,
                f"locked_tables/{fn} column schema drifted from vanilla-reference/data/global/excel/{fn}",
            )

    def test_vendor_field_split_and_high_light_radius(self):
        """Verify hidden Vendor-vs-Field item split, field affix boost, and High Light Radius on shields/armor."""
        import json
        from mod_builder.common import MOD_ROOT
        from mod_builder.itemtypes_automagic import (
            VENDOR_SHIELD_TYPE2_MAP,
            VENDOR_TAG_CODE,
            VENDOR_TYPE_MAP,
        )

        _, it_rows = read_mod_tsv("itemtypes.txt")
        it_by_code = {r["Code"]: r for r in it_rows if r.get("Code")}
        self.assertIn(VENDOR_TAG_CODE, it_by_code)
        for orig_t, vt in VENDOR_TYPE_MAP.items():
            self.assertIn(vt, it_by_code, f"Missing vendor itemtype {vt}")
            self.assertLessEqual(len(vt), 4, f"Vendor itemtype {vt} exceeds 4-char FourCC limit")
            self.assertEqual(it_by_code[vt].get("Equiv1"), orig_t)
            self.assertEqual(it_by_code[vt].get("Equiv2"), VENDOR_TAG_CODE)
            self.assertEqual(it_by_code[vt].get("TreasureClass"), "0")
        for orig_t2, vt2 in VENDOR_SHIELD_TYPE2_MAP.items():
            self.assertIn(vt2, it_by_code, f"Missing vendor shield type2 {vt2}")
            self.assertEqual(it_by_code[vt2].get("Equiv1"), orig_t2)
            self.assertEqual(it_by_code[vt2].get("Equiv2"), VENDOR_TAG_CODE)
            self.assertEqual(it_by_code[vt2].get("TreasureClass"), "0")

        vtype_set = set(VENDOR_TYPE_MAP.values())
        vsh_t2_set = set(VENDOR_SHIELD_TYPE2_MAP.values()) | {VENDOR_TAG_CODE}
        _, weap_rows = read_mod_tsv("weapons.txt")
        _, arm_rows = read_mod_tsv("armor.txt")

        hd_codes = set(read_mod_hd_items_json().keys())

        v_weap_clones = [r for r in weap_rows if r.get("type") in vtype_set]
        v_arm_clones = [
            r for r in arm_rows
            if r.get("type") in vtype_set
            or (r.get("type") == "shie" and r.get("type2") in vsh_t2_set)
            or (r.get("type") == "belt" and r.get("type2") == "vshp")
        ]
        # Every shield (including vendor clones) MUST keep primary type="shie" (or "ashd")
        # so D2R's Character Select screen orients the 3D shield model properly instead of flipping it.
        bad_shields = [r["code"] for r in arm_rows if r.get("type") == "vshi"]
        self.assertEqual(bad_shields, [], f"Vendor shields must keep primary type='shie', not 'vshi': {bad_shields}")
        bad_belts = [r["code"] for r in arm_rows if r.get("type") == "vblt"]
        self.assertEqual(bad_belts, [], f"Vendor belts must keep primary type='belt', not 'vblt': {bad_belts}")
        v_shields = [r for r in arm_rows if r.get("type") == "shie" and r.get("type2") in vsh_t2_set]
        self.assertGreaterEqual(len(v_shields), 24, "Expected all 24 vendor shield clones to use type='shie' + vendor type2")
        self.assertGreater(len(v_weap_clones), 200)
        self.assertGreater(len(v_arm_clones), 130)
        # Guard D2R's verified ~915 spawnable=1 weapon+armor engine ceiling
        spawnable_eq = sum(1 for r in weap_rows + arm_rows if r.get("spawnable") == "1")
        self.assertLessEqual(spawnable_eq, 912, f"spawnable=1 weapons+armor ({spawnable_eq}) exceeds safe D2R ceiling (912)")

        for r in v_weap_clones + v_arm_clones:
            code = r["code"]
            self.assertEqual(r.get("spawnable"), "1", f"Vendor clone {code} must have spawnable=1 for vendor stock")
            self.assertEqual(r.get("rarity"), "0", f"Vendor clone {code} must have rarity=0 to stay out of monster TCs")
            self.assertIn(code, hd_codes, f"Vendor clone {code} missing from hd/items/items.json")

        # Every Normal vendor weapon clone has exactly 1 stocked Magic vendor & upgraded NM/Hell targets
        norm_v_weaps = [r for r in v_weap_clones if r.get("code") == r.get("normcode")]
        self.assertGreater(len(norm_v_weaps), 70)
        for r in norm_v_weaps:
            stocked = [vn for vn in self.VENDOR_NAMES if int(r.get(f"{vn}MagicMax") or "0") >= 1]
            self.assertEqual(len(stocked), 1, f"Vendor weapon {r['code']} expected 1 Magic vendor, got {stocked}")
            self.assertEqual(r.get(f"{stocked[0]}MagicLvl"), "1")

        # Verify High Light Radius options on shields & body armor + Field boost > Vendor
        _, mp_rows = read_mod_tsv("magicprefix.txt")
        _, ms_rows = read_mod_tsv("magicsuffix.txt")
        # Guard D2R's hardcoded magicprefix/magicsuffix table row limits (<1024 each, <2048 combined)
        self.assertLess(len(mp_rows), 1024, f"magicprefix.txt ({len(mp_rows)}) exceeds 1024 D2R engine limit")
        self.assertLess(len(ms_rows), 1024, f"magicsuffix.txt ({len(ms_rows)}) exceeds 1024 D2R engine limit")
        self.assertLess(len(mp_rows) + len(ms_rows), 2048, "Combined magicprefix+magicsuffix exceeds 2048")

        def pool_prob(rows, itype: str, alvl: int, pred, itype2: str = ""):
            a = get_type_ancestors(itype) | (get_type_ancestors(itype2) if itype2 else set())
            tot, hit = 0, 0
            for r in rows:
                if r.get("spawnable") != "1" or r.get("version") == "0" or r.get("classspecific"):
                    continue
                lvl = int(r.get("level") or "1")
                mx = r.get("maxlevel", "").strip()
                if alvl < lvl or (mx and alvl > int(mx)):
                    continue
                its = {r.get(f"itype{i}", "") for i in range(1, 8) if r.get(f"itype{i}", "")}
                ets = {r.get(f"etype{i}", "") for i in range(1, 6) if r.get(f"etype{i}", "")}
                if not (its & a) or (ets & a):
                    continue
                f = int(r.get("frequency") or "0")
                if f <= 0:
                    continue
                tot += f
                if pred(r):
                    hit += f
            return (hit / tot) if tot else 0.0

        # Cruel & Quickness strictly higher on field swords than vendor swords
        self.assertGreater(
            pool_prob(mp_rows, "swor", 75, lambda r: r["Name"] == "Cruel"),
            pool_prob(mp_rows, "vswo", 75, lambda r: r["Name"] == "Cruel"),
        )
        self.assertGreater(
            pool_prob(ms_rows, "swor", 75, lambda r: r["Name"] == "of Quickness"),
            pool_prob(ms_rows, "vswo", 75, lambda r: r["Name"] == "of Quickness"),
        )
        # Luminous (+3) / Solar (+4) prefixes and of Radiance (+3) / of the Sun (+5) suffixes roll on shields & body armor
        for slot in ("shie", "tors"):
            self.assertGreater(pool_prob(mp_rows, slot, 75, lambda r: r["Name"] == "Luminous"), 0.0)
            self.assertGreater(pool_prob(mp_rows, slot, 75, lambda r: r["Name"] == "Solar"), 0.0)
            self.assertGreater(pool_prob(ms_rows, slot, 75, lambda r: r["Name"] == "of Radiance"), 0.0)
            self.assertGreater(pool_prob(ms_rows, slot, 75, lambda r: r["Name"] == "of the Sun"), 0.0)
        # Critical Castalia affixes (light, stam/regen-stam, half-freeze) are boosted on field drops
        self.assertGreater(
            pool_prob(ms_rows, "shie", 75, lambda r: r["Name"] == "of the Sun", itype2="lshi"),
            pool_prob(ms_rows, "shie", 75, lambda r: r["Name"] == "of the Sun", itype2="vlsh"),
        )
        self.assertGreater(
            pool_prob(mp_rows, "boot", 75, lambda r: r["mod1code"] in ("stam", "regen-stam")),
            pool_prob(mp_rows, "vbot", 75, lambda r: r["mod1code"] in ("stam", "regen-stam")),
        )
        self.assertGreater(
            pool_prob(ms_rows, "boot", 75, lambda r: r["mod1code"] == "half-freeze"),
            pool_prob(ms_rows, "vbot", 75, lambda r: r["mod1code"] == "half-freeze"),
        )

    def test_runewords_disabled_and_sets_gems_no_pierce_or_teleport(self):
        """Hard Castalia boundaries: Runewords permanently disabled; no elemental pierce or Teleport on sets/gems."""
        # 1. All Runewords in runes.txt must have complete == ""
        _, rune_rows = read_mod_tsv("runes.txt")
        enabled_rws = [r.get("Name", r.get("*Rune Name", "?")) for r in rune_rows if r.get("complete", "").strip()]
        self.assertEqual(enabled_rws, [], f"runes.txt: Runewords are banned in Castalia, found enabled: {enabled_rws[:10]}")

        forbidden_pierce_props = {
            "pierce-fire", "pierce-ltng", "pierce-cold", "pierce-pois",
            "pierce-fire-immunity", "pierce-ltng-immunity", "pierce-cold-immunity",
            "pierce-pois-immunity", "pierce-dmg-immunity", "pierce-mag-immunity",
        }
        idx = get_indexed_tables()
        tp_row = idx["skills_by_lower"].get("teleport")
        teleport_refs = {"Teleport", "teleport"}
        if tp_row and tp_row.get("*Id"):
            teleport_refs.add(tp_row["*Id"].strip())
        skill_props = ("charged", "oskill", "skill", "gethit-skill", "hit-skill", "att-skill", "levelup-skill", "kill-skill", "death-skill")

        # 2. setitems.txt
        _, setitem_rows = read_mod_tsv("setitems.txt")
        for r in setitem_rows:
            idx_name = r.get("index", "")
            for i in range(1, 10):
                p = r.get(f"prop{i}", "").strip()
                par = r.get(f"par{i}", "").strip()
                self.assertNotIn(p, forbidden_pierce_props, f"setitems.txt ({idx_name}): forbidden pierce prop {p!r}")
                if p in skill_props:
                    self.assertNotIn(par, teleport_refs, f"setitems.txt ({idx_name}): Teleport forbidden")
            for i in range(1, 6):
                for suf in ("a", "b"):
                    p = r.get(f"aprop{i}{suf}", "").strip()
                    par = r.get(f"apar{i}{suf}", "").strip()
                    self.assertNotIn(p, forbidden_pierce_props, f"setitems.txt ({idx_name}): forbidden pierce aprop {p!r}")
                    if p in skill_props:
                        self.assertNotIn(par, teleport_refs, f"setitems.txt ({idx_name}): Teleport forbidden")

        # 3. sets.txt
        _, set_rows = read_mod_tsv("sets.txt")
        for r in set_rows:
            sname = r.get("index", "")
            for pfx in ("PCode", "FCode"):
                for i in range(1, 9):
                    for suf in ("", "a", "b"):
                        col = f"{pfx}{i}{suf}"
                        if col not in r:
                            continue
                        p = r.get(col, "").strip()
                        par_col = col.replace("Code", "Param")
                        par = r.get(par_col, "").strip()
                        self.assertNotIn(p, forbidden_pierce_props, f"sets.txt ({sname}): forbidden pierce {p!r}")
                        if p in skill_props:
                            self.assertNotIn(par, teleport_refs, f"sets.txt ({sname}): Teleport forbidden")

        # 4. gems.txt
        _, gem_rows = read_mod_tsv("gems.txt")
        for r in gem_rows:
            gname = r.get("name", r.get("code", ""))
            for slot in ("weapon", "helm", "shield"):
                for i in range(1, 4):
                    p = r.get(f"{slot}Mod{i}Code", "").strip()
                    par = r.get(f"{slot}Mod{i}Param", "").strip()
                    self.assertNotIn(p, forbidden_pierce_props, f"gems.txt ({gname}): forbidden pierce {p!r}")
                    if p in skill_props:
                        self.assertNotIn(par, teleport_refs, f"gems.txt ({gname}): Teleport forbidden")

    def test_affix_row_order_deterministic_across_hash_seeds(self):
        """magicprefix.txt and magicsuffix.txt MUST be byte-for-byte identical across
        different PYTHONHASHSEED values. D2R .d2s saves encode Magic/Rare/Crafted affixes
        as 11-bit row indices, so any unsorted set iteration silently mutates saved items'
        affix names and Required Levels across releases."""
        import os
        import subprocess
        import sys

        probe = """
import hashlib, json, sys
sys.path.insert(0, 'tools')
import mod_builder.affixes as af
from mod_builder.common import load_config

digests = {}
def _cap(name, headers, rows):
    h = hashlib.sha256()
    h.update(('\\t'.join(headers) + '\\n').encode())
    for r in rows:
        h.update(('\\t'.join(r.get(c, '') for c in headers) + '\\n').encode())
    digests[name] = h.hexdigest()
    return name

af.write_excel_tsv = _cap
cfg = load_config()
af.build_magicprefix(cfg)
af.build_magicsuffix(cfg)
print(json.dumps(digests, sort_keys=True))
"""
        results = []
        for seed in ("1", "2", "42"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            out = subprocess.check_output(
                [sys.executable, "-c", probe],
                cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                env=env,
                text=True,
            ).strip()
            results.append(out)
        self.assertEqual(
            results[0],
            results[1],
            f"Non-deterministic affix build between PYTHONHASHSEED=1 and 2:\n  seed1={results[0]}\n  seed2={results[1]}",
        )
        self.assertEqual(
            results[0],
            results[2],
            f"Non-deterministic affix build between PYTHONHASHSEED=1 and 42:\n  seed1={results[0]}\n  seed42={results[2]}",
        )

    def test_lockboxes_exclude_internal_cores_and_summoning_stone(self):
        """Lockboxes must NEVER contain Castalia Core I-IV (cc1..cc4), Merc Core I-III (mc1..mc3),
        or Expedition Summoning Stone (est)."""
        from mod_builder.lockboxes import get_lockbox_registry

        forbidden_codes = {"cc1", "cc2", "cc3", "cc4", "mc1", "mc2", "mc3", "est"}
        forbidden_names = {
            "Castalia Core I", "Castalia Core II", "Castalia Core III", "Castalia Core IV",
            "Merc Core I", "Merc Core II", "Merc Core III",
            "Summoning Stone",
        }
        reg = get_lockbox_registry()
        for entry in reg:
            self.assertNotIn(
                entry["base_code"],
                forbidden_codes,
                f"Lockbox {entry['code']} contains forbidden internal base_code {entry['base_code']!r} ({entry['index']})",
            )
            self.assertNotIn(
                entry["index"],
                forbidden_names,
                f"Lockbox {entry['code']} contains forbidden internal item {entry['index']!r}",
            )


if __name__ == "__main__":
    unittest.main()
