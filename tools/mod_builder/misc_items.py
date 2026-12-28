#!/usr/bin/env python3
"""
misc_items.py
Step 3b: Build misc.txt, data/hd/items/items.json, and string tables
(item-names.json, item-modifiers.json):
- 3-Tier Blacksmith's Malus (bml / bm2 / bm3) stocked at blacksmith vendors
- 5-Tier Instantaneous 100% Capped Health (hp1..hp5) & Mana (mp1..mp5) Potions
- 3-Tier 5-Minute (7500 frames) Preparation Elixirs:
    Thawing (wms -> wm2 -> wm3), Antidote (yps -> yp2 -> yp3), Stamina (vps -> vp2 -> vp3)
- Strategic Town Portal & Identify Scrolls/Tomes (tsc, tbk, isc, ibk)
- Gem & Skull levelreq = 1 / 15 / 30 / 45 / 60
- Rune r01..r33 levelreq = 4, 6, 8, ..., 70
"""
import json
import os
from typing import Dict, List, Tuple

from mod_builder.common import (
    read_excel_tsv,
    update_mod_hd_items_json,
    update_mod_strings_json,
    write_excel_tsv,
)

VENDORS = [
    "Charsi", "Gheed", "Akara", "Fara", "Lysander", "Drognan",
    "Hratli", "Alkor", "Ormus", "Elzix", "Asheara", "Cain",
    "Halbu", "Malah", "Larzuk", "Anya", "Jamella",
]


def _clear_vendors(row: Dict[str, str]) -> None:
    for v in VENDORS:
        row[f"{v}Min"] = ""
        row[f"{v}Max"] = ""
        row[f"{v}MagicMin"] = ""
        row[f"{v}MagicMax"] = ""
        row[f"{v}MagicLvl"] = "255"


def _set_vendor_stock(row: Dict[str, str], vendor_list: List[str], vmin: str = "1", vmax: str = "1") -> None:
    for v in vendor_list:
        row[f"{v}Min"] = vmin
        row[f"{v}Max"] = vmax


def build_misc(cfg: dict) -> str:
    headers, rows = read_excel_tsv("misc.txt")
    rows_by_code = {r["code"]: r for r in rows if r.get("code")}

    # 1. 3-Second Burst Health & Mana Potions with 3-Second Cooldown Lockout (hp1..hp5, mp1..mp5)
    # In Act 2, Lysander is the dedicated Alchemist/Apothecary (Health + Mana Potions & Elixirs),
    # while Drognan is the Vizjerei Sage (Caster Weapons, Tomes/Scrolls & Mana Potions only).
    # In Act 3, Alkor is the Kurast Alchemist (Health + Mana Potions, Elixirs, Grenades & Lockbox Keys),
    # while Ormus is the Skatsimi Mage (Caster Weapons, Caster Armor, Tomes/Scrolls, Mana Potions & Lockbox Keys).
    hp_caps = [120, 250, 400, 800, 1500]
    mp_caps = [80, 165, 270, 530, 1000]
    pot_costs = [350, 1200, 2500, 5000, 9000]
    act1_3_hp_vendors = ["Akara", "Lysander", "Alkor"]
    act1_3_mp_vendors = ["Akara", "Lysander", "Drognan", "Alkor", "Ormus"]
    act4_5_pot_vendors = ["Jamella", "Malah"]
    all_hp_vendors = act1_3_hp_vendors + act4_5_pot_vendors
    all_mp_vendors = act1_3_mp_vendors + act4_5_pot_vendors
    potion_helper_rows: List[Dict[str, str]] = []

    for idx in range(5):
        tier = idx + 1
        hp_cap = hp_caps[idx]
        mp_cap = mp_caps[idx]
        cost = str(pot_costs[idx])

        # Health Potion hp1..hp5: uses pSpell=6 with custom state `hp_cooldown` (75 frames = 3.0s)
        # so the engine does NOT cancel the state early when HP hits 100%, enforcing a true 3.0s
        # cooldown AND continuing to heal over the full 3.0s if new damage is taken.
        hcode = f"hp{tier}"
        hrow = rows_by_code[hcode]
        hrow["cost"] = cost
        hrow["pSpell"] = "6"
        hrow["state"] = "hp_cooldown"
        hrow["cstate1"] = ""
        hrow["cstate2"] = ""
        hrow["len"] = "75"
        hrow["stat1"] = "hpregen"
        hrow["calc1"] = str(int(round(hp_cap * 256 / 75)))
        hrow["spelldesc"] = "1"
        hrow["spelldescstr"] = f"ModHpPotDesc{tier}"
        hrow["spelldesccalc"] = ""
        hrow["UsageConditionCalc"] = "(stat('hpregen'.accr)<300)"
        _clear_vendors(hrow)
        hrow["PermStoreItem"] = "1"
        hrow["NightmareUpgrade"] = "xxx"
        hrow["HellUpgrade"] = "xxx"
        # Stock all 5 Health Potion tiers directly across all difficulties (gold cost gates early tiers)
        _set_vendor_stock(hrow, all_hp_vendors, "1", "1")

        # Mana Potion mp1..mp5: uses pSpell=6 with custom state `mp_cooldown` (75 frames = 3.0s)
        # so the engine does NOT cancel early at 100% Mana, restores mp_cap over 3.0s via flat
        # manarecovery (1/256 mana/frame), and sets inert marker *ID 304 to block re-drinking ("Impossible").
        mcode = f"mp{tier}"
        mrow = rows_by_code[mcode]
        mrow["cost"] = cost
        mrow["pSpell"] = "6"
        mrow["state"] = "mp_cooldown"
        mrow["cstate1"] = ""
        mrow["cstate2"] = ""
        mrow["len"] = "75"
        mrow["stat1"] = "manarecovery"
        mrow["calc1"] = str(int(round(mp_cap * 256 / 75)))
        mrow["stat2"] = "item_find_gems_bytime"
        mrow["calc2"] = "1"
        mrow["spelldesc"] = "1"
        mrow["spelldescstr"] = f"ModMpPotDesc{tier}"
        mrow["spelldesccalc"] = ""
        mrow["UsageConditionCalc"] = "(stat('item_find_gems_bytime'.accr)<1)"
        _clear_vendors(mrow)
        mrow["PermStoreItem"] = "1"
        mrow["NightmareUpgrade"] = "xxx"
        mrow["HellUpgrade"] = "xxx"
        # Stock all 5 Mana Potion tiers directly across all difficulties (gold cost gates early tiers)
        _set_vendor_stock(mrow, all_mp_vendors, "1", "1")

    # Keep legacy vendor potion helper codes dormant (unstocked, spawnable=0) so existing .d2s
    # saves holding old Normal/NM helper potions still load cleanly while vendors sell canonical
    # hp1..hp5 / mp1..mp5 codes that stack directly into the Shared Stash Materials Tab.
    for sfx in ("a", "b", "c", "d"):
        hr = dict(rows_by_code["hp1"])
        hr["code"] = f"h1{sfx}"
        hr["namestr"] = f"h1{sfx}"
        _clear_vendors(hr)
        hr["PermStoreItem"] = "0"
        hr["spawnable"] = "0"
        hr["NightmareUpgrade"] = "xxx"
        hr["HellUpgrade"] = "xxx"
        potion_helper_rows.append(hr)

        mr = dict(rows_by_code["mp1"])
        mr["code"] = f"m1{sfx}"
        mr["namestr"] = f"m1{sfx}"
        _clear_vendors(mr)
        mr["PermStoreItem"] = "0"
        mr["spawnable"] = "0"
        mr["NightmareUpgrade"] = "xxx"
        mr["HellUpgrade"] = "xxx"
        potion_helper_rows.append(mr)

    for sfx in ("b", "c", "d"):
        hr = dict(rows_by_code["hp2"])
        hr["code"] = f"h2{sfx}"
        hr["namestr"] = f"h2{sfx}"
        _clear_vendors(hr)
        hr["PermStoreItem"] = "0"
        hr["spawnable"] = "0"
        hr["NightmareUpgrade"] = "xxx"
        hr["HellUpgrade"] = "xxx"
        potion_helper_rows.append(hr)

        mr = dict(rows_by_code["mp2"])
        mr["code"] = f"m2{sfx}"
        mr["namestr"] = f"m2{sfx}"
        _clear_vendors(mr)
        mr["PermStoreItem"] = "0"
        mr["spawnable"] = "0"
        mr["NightmareUpgrade"] = "xxx"
        mr["HellUpgrade"] = "xxx"
        potion_helper_rows.append(mr)

    # 2. Identify Scrolls/Tomes (sold exclusively by each Act's Mystic/Sage);
    # Town Portal Scroll (tsc) and Tome of Town Portal (tbk) removed from all vendors
    scroll_vendors = ["Akara", "Drognan", "Ormus", "Jamella", "Malah"]
    tsc = rows_by_code["tsc"]
    tsc["cost"] = "400"
    _clear_vendors(tsc)

    tbk = rows_by_code["tbk"]
    tbk["cost"] = "600"
    tbk["maxstack"] = "5"
    tbk["spawnstack"] = "0"
    _clear_vendors(tbk)

    isc = rows_by_code["isc"]
    isc["cost"] = "250"
    _clear_vendors(isc)
    _set_vendor_stock(isc, scroll_vendors, "1", "1")

    ibk = rows_by_code["ibk"]
    ibk["cost"] = "10000"
    ibk["maxstack"] = "10"
    ibk["spawnstack"] = "1"
    _clear_vendors(ibk)
    _set_vendor_stock(ibk, scroll_vendors, "1", "1")

    # 3. Gem & Skull levelreq (1 / 15 / 30 / 45 / 60)
    gem_families = [
        ["gcv", "gfv", "gsv", "gzv", "gpv"],
        ["gcy", "gfy", "gsy", "gly", "gpy"],
        ["gcb", "gfb", "gsb", "glb", "gpb"],
        ["gcg", "gfg", "gsg", "glg", "gpg"],
        ["gcr", "gfr", "gsr", "glr", "gpr"],
        ["gcw", "gfw", "gsw", "glw", "gpw"],
        ["skc", "skf", "sku", "skl", "skz"],
    ]
    gem_lvlreqs = ["1", "15", "30", "45", "60"]
    for fam in gem_families:
        for code, lreq in zip(fam, gem_lvlreqs):
            rows_by_code[code]["levelreq"] = lreq

    # 4. Rune r01..r33 levelreq (4, 6, 8, ..., 70)
    for i in range(1, 34):
        rcode = f"r{i:02d}"
        lreq = str(2 + 2 * i)
        rows_by_code[rcode]["levelreq"] = lreq

    # 5. 3-Tier 5-Minute (7500 frames) Preparation Elixirs
    # Stocked exclusively at each Act's Alchemist/Mystic (Akara, Lysander, Alkor, Jamella, Malah)
    elixir_vendors = ["Akara", "Lysander", "Alkor", "Jamella", "Malah"]
    new_rows: List[Dict[str, str]] = list(potion_helper_rows)

    # 5a. Thawing Elixir (wms -> wm2 -> wm3)
    wms = rows_by_code["wms"]
    wms["name"] = "Minor Thawing Elixir"
    wms["cost"] = "600"
    wms["autobelt"] = "1"
    wms["len"] = "7500"
    wms["stat1"] = "coldresist"
    wms["calc1"] = "25"
    wms["stat2"] = "maxcoldresist"
    wms["calc2"] = "4"
    wms["stat3"] = "item_damage_vs_monster"
    wms["calc3"] = "1"
    wms["UsageConditionCalc"] = "(stat('item_damage_vs_monster'.accr)<1)"
    wms["spelldesc"] = "1"
    wms["spelldescstr"] = "ModElixirDesc"
    wms["spelldesccalc"] = ""
    _clear_vendors(wms)
    wms["PermStoreItem"] = "1"
    _set_vendor_stock(wms, elixir_vendors, "1", "1")
    wms["NightmareUpgrade"] = "xxx"
    wms["HellUpgrade"] = "xxx"

    wm2 = dict(wms)
    wm2["name"] = "Greater Thawing Elixir"
    wm2["code"] = "wm2"
    wm2["namestr"] = "wm2"
    wm2["cost"] = "2000"
    wm2["calc1"] = "40"
    wm2["calc2"] = "7"
    _clear_vendors(wm2)
    wm2["PermStoreItem"] = "1"
    _set_vendor_stock(wm2, elixir_vendors, "1", "1")
    wm2["NightmareUpgrade"] = "xxx"
    wm2["HellUpgrade"] = "xxx"

    wm3 = dict(wms)
    wm3["name"] = "Supreme Thawing Elixir"
    wm3["code"] = "wm3"
    wm3["namestr"] = "wm3"
    wm3["cost"] = "5000"
    wm3["calc1"] = "50"
    wm3["calc2"] = "10"
    _clear_vendors(wm3)
    wm3["PermStoreItem"] = "1"
    _set_vendor_stock(wm3, elixir_vendors, "1", "1")
    wm3["NightmareUpgrade"] = "xxx"
    wm3["HellUpgrade"] = "xxx"
    new_rows.extend([wm2, wm3])

    # 5b. Antidote Elixir (yps -> yp2 -> yp3)
    yps = rows_by_code["yps"]
    yps["name"] = "Minor Antidote Elixir"
    yps["cost"] = "600"
    yps["autobelt"] = "1"
    yps["len"] = "7500"
    yps["stat1"] = "poisonresist"
    yps["calc1"] = "25"
    yps["stat2"] = "maxpoisonresist"
    yps["calc2"] = "4"
    yps["stat3"] = "item_damage_percent_vs_monster"
    yps["calc3"] = "1"
    yps["UsageConditionCalc"] = "(stat('item_damage_percent_vs_monster'.accr)<1)"
    yps["spelldesc"] = "1"
    yps["spelldescstr"] = "ModElixirDesc"
    yps["spelldesccalc"] = ""
    _clear_vendors(yps)
    yps["PermStoreItem"] = "1"
    _set_vendor_stock(yps, elixir_vendors, "1", "1")
    yps["NightmareUpgrade"] = "xxx"
    yps["HellUpgrade"] = "xxx"

    yp2 = dict(yps)
    yp2["name"] = "Greater Antidote Elixir"
    yp2["code"] = "yp2"
    yp2["namestr"] = "yp2"
    yp2["cost"] = "2000"
    yp2["calc1"] = "40"
    yp2["calc2"] = "7"
    _clear_vendors(yp2)
    yp2["PermStoreItem"] = "1"
    _set_vendor_stock(yp2, elixir_vendors, "1", "1")
    yp2["NightmareUpgrade"] = "xxx"
    yp2["HellUpgrade"] = "xxx"

    yp3 = dict(yps)
    yp3["name"] = "Supreme Antidote Elixir"
    yp3["code"] = "yp3"
    yp3["namestr"] = "yp3"
    yp3["cost"] = "5000"
    yp3["calc1"] = "50"
    yp3["calc2"] = "10"
    _clear_vendors(yp3)
    yp3["PermStoreItem"] = "1"
    _set_vendor_stock(yp3, elixir_vendors, "1", "1")
    yp3["NightmareUpgrade"] = "xxx"
    yp3["HellUpgrade"] = "xxx"
    new_rows.extend([yp2, yp3])

    # 5c. Stamina Elixir (vps -> vp2 -> vp3)
    # Uses pSpell=6 + state=staminapot + dedicated non-op marker stat3 (item_absorb_thrust_percent=1):
    # - stat1: staminarecoverybonus (+40% / +65% / +90% Stamina Recovery)
    # - stat2: item_staminadrainpct (35% / 50% / 65% Slower Stamina Drain, shaped by stat 154 DR)
    # - stat3: item_absorb_thrust_percent (1, inert marker gating UsageConditionCalc -> "Impossible" for 5 min)
    vps = rows_by_code["vps"]
    vps["name"] = "Minor Stamina Elixir"
    vps["cost"] = "600"
    vps["autobelt"] = "1"
    vps["pSpell"] = "6"
    vps["state"] = "staminapot"
    vps["cstate1"] = ""
    vps["cstate2"] = ""
    vps["len"] = "7500"
    vps["stat1"] = "staminarecoverybonus"
    vps["calc1"] = "40"
    vps["stat2"] = "item_staminadrainpct"
    vps["calc2"] = "35"
    vps["stat3"] = "item_absorb_thrust_percent"
    vps["calc3"] = "1"
    vps["UsageConditionCalc"] = "(stat('item_absorb_thrust_percent'.accr)<1)"
    vps["spelldesc"] = "1"
    vps["spelldescstr"] = "ModElixirDesc"
    vps["spelldesccalc"] = ""
    _clear_vendors(vps)
    vps["PermStoreItem"] = "1"
    _set_vendor_stock(vps, elixir_vendors, "1", "1")
    vps["NightmareUpgrade"] = "xxx"
    vps["HellUpgrade"] = "xxx"

    vp2 = dict(vps)
    vp2["name"] = "Greater Stamina Elixir"
    vp2["code"] = "vp2"
    vp2["namestr"] = "vp2"
    vp2["cost"] = "2000"
    vp2["calc1"] = "65"
    vp2["calc2"] = "50"
    _clear_vendors(vp2)
    vp2["PermStoreItem"] = "1"
    _set_vendor_stock(vp2, elixir_vendors, "1", "1")
    vp2["NightmareUpgrade"] = "xxx"
    vp2["HellUpgrade"] = "xxx"

    vp3 = dict(vps)
    vp3["name"] = "Supreme Stamina Elixir"
    vp3["code"] = "vp3"
    vp3["namestr"] = "vp3"
    vp3["cost"] = "5000"
    vp3["calc1"] = "90"
    vp3["calc2"] = "65"
    _clear_vendors(vp3)
    vp3["PermStoreItem"] = "1"
    _set_vendor_stock(vp3, elixir_vendors, "1", "1")
    vp3["NightmareUpgrade"] = "xxx"
    vp3["HellUpgrade"] = "xxx"
    new_rows.extend([vp2, vp3])

    # Preserve vanilla 'gamble cost' on Ring (rin = 50,000g) and Amulet (amu = 63,000g)
    # since the C++ engine hardcodes spawning 1 'rin' and 1 'amu' into the Gamble UI.
    # 6. Configure 3-Tier Lockbox Keys (key = 1,000g, ky2 = 5,000g, ky3 = 10,000g)
    # Stocked at 1 vendor per Act:
    # Act 1: Gheed, Act 2: Elzix, Act 3: Hratli, Act 4: Jamella, Act 5: Anya.
    from mod_builder.lockboxes import LOCKBOX_TIER_INFO, get_lockbox_registry

    key_vendors = ["Gheed", "Elzix", "Hratli", "Jamella", "Anya"]
    krow = rows_by_code["key"]
    _clear_vendors(krow)
    krow["name"] = LOCKBOX_TIER_INFO[1]["key_name"]
    krow["type"] = "key"
    krow["cost"] = LOCKBOX_TIER_INFO[1]["key_cost"]
    krow["level"] = "1"
    krow["spawnable"] = "1"
    krow["stackable"] = "0"
    krow["minstack"] = ""
    krow["maxstack"] = ""
    krow["spawnstack"] = ""
    krow["multibuy"] = "0"
    krow["PermStoreItem"] = "1"
    krow["NightmareUpgrade"] = "xxx"
    krow["HellUpgrade"] = "xxx"
    krow["spelldesc"] = "1"
    krow["spelldescstr"] = "ModKeyDesc1"
    krow["spelldesccolor"] = "8"

    # Stock all 3 Lockbox Key tiers directly across all difficulties (gold cost gates early tiers)
    _set_vendor_stock(krow, key_vendors, "1", "1")

    # Keep legacy key helper codes (ky0, ky1) dormant (unstocked, spawnable=0) for .d2s save compatibility
    for legacy_k in ("ky0", "ky1"):
        lk = dict(krow)
        _clear_vendors(lk)
        lk["code"] = legacy_k
        lk["namestr"] = legacy_k
        lk["PermStoreItem"] = "0"
        lk["spawnable"] = "0"
        lk["NightmareUpgrade"] = "xxx"
        lk["HellUpgrade"] = "xxx"
        new_rows.append(lk)

    for ktier in (2, 3):
        ktinfo = LOCKBOX_TIER_INFO[ktier]
        knew = dict(krow)
        _clear_vendors(knew)
        knew["name"] = ktinfo["key_name"]
        knew["code"] = ktinfo["key_code"]
        knew["namestr"] = ktinfo["key_code"]
        knew["cost"] = ktinfo["key_cost"]
        knew["PermStoreItem"] = "1"
        _set_vendor_stock(knew, key_vendors, "1", "1")
        knew["NightmareUpgrade"] = "xxx"
        knew["HellUpgrade"] = "xxx"
        knew["spelldescstr"] = f"ModKeyDesc{ktier}"
        new_rows.append(knew)

    # Generate the 536 2x2 Lockbox rows (1 per spawnable Unique & Set item)
    box_template = dict(rows_by_code["hrb"])
    _clear_vendors(box_template)
    box_template["version"] = "100"
    box_template["compactsave"] = "1"
    box_template["rarity"] = "1"
    box_template["spawnable"] = "1"
    box_template["level"] = "1"
    box_template["levelreq"] = "0"
    box_template["nodurability"] = "1"
    box_template["cost"] = "0"
    box_template["alternategfx"] = "box"
    box_template["component"] = "16"
    box_template["invwidth"] = "2"
    box_template["invheight"] = "2"
    box_template["flippyfile"] = "flpbox"
    box_template["invfile"] = "invbox"
    box_template["type"] = "ques"
    box_template["dropsound"] = "item_rare"
    box_template["dropsfxframe"] = "12"
    box_template["usesound"] = "item_rare"
    box_template["PermStoreItem"] = "0"
    box_template["NightmareUpgrade"] = "xxx"
    box_template["HellUpgrade"] = "xxx"
    box_template["spelldesc"] = "1"
    box_template["spelldesccolor"] = "4"

    for entry in get_lockbox_registry():
        bcode = str(entry["code"])
        btier = int(entry["tier"])
        bsound = str(entry["box_sound"])
        brow = dict(box_template)
        brow["name"] = str(entry["box_name"])
        brow["code"] = bcode
        brow["namestr"] = bcode
        brow["dropsound"] = bsound
        brow["usesound"] = bsound
        brow["spelldescstr"] = f"ModLockboxDesc{btier}"
        new_rows.append(brow)

    # Enable Magic-only affix rolling on Arrows (aqv) and Bolts (cqv) from monster drops,
    # set 255 stack size (8-bit nostalgia), and stock White quivers exclusively on each Act's
    # Ranged/Broker vendor (Gheed, Elzix, Asheara, Halbu, Anya).
    quiver_vendors = ["Gheed", "Elzix", "Asheara", "Halbu", "Anya"]
    for qcode in ("aqv", "cqv"):
        qrow = rows_by_code[qcode]
        qrow["level"] = "1"
        qrow["magic lvl"] = "1"
        qrow["compactsave"] = "0"
        qrow["minstack"] = "255"
        qrow["spawnstack"] = "255"
        qrow["maxstack"] = "255"
        _clear_vendors(qrow)
        _set_vendor_stock(qrow, quiver_vendors, "1", "2")

    # Welcome to Castalia starter scroll (cwg): 1x1 non-consumable, droppable, stashable
    # pocket reference spawned in every fresh Level-1 inventory via charstats.txt.
    wrow = dict(rows_by_code["isc"])
    _clear_vendors(wrow)
    wrow["name"] = "A Letter From the Departed Magister"
    wrow["code"] = "cwg"
    wrow["namestr"] = "cwg"
    wrow["type"] = "ques"
    wrow["version"] = "100"
    wrow["compactsave"] = "1"
    wrow["rarity"] = "0"
    wrow["spawnable"] = "0"
    wrow["level"] = "1"
    wrow["levelreq"] = "0"
    wrow["nodurability"] = "1"
    wrow["cost"] = "0"
    wrow["useable"] = "0"
    wrow["pSpell"] = ""
    wrow["quest"] = ""
    wrow["questdiffcheck"] = ""
    wrow["invwidth"] = "2"
    wrow["invheight"] = "2"
    wrow["dropsound"] = "item_book"
    wrow["usesound"] = "item_book"
    wrow["PermStoreItem"] = "0"
    wrow["NightmareUpgrade"] = "xxx"
    wrow["HellUpgrade"] = "xxx"
    wrow["spelldesc"] = "1"
    wrow["spelldescstr"] = "ModWelcomeScrollDesc"
    wrow["spelldesccolor"] = "0"
    new_rows.append(wrow)

    # ── Castalia Core I..IV (cc1..cc4) — Hidden Column 10 Player Charms ──────
    # Spawned auto-identified in column 10 (x=10, y=0..3) via charstats.txt (quality=7).
    # misc.txt spawnable=0 prevents monster drops; uniqueitems.txt spawnable=1 allows charstats minting.
    cm1_tpl = next(r for r in rows if r.get("code") == "cm1")
    for idx, code in enumerate(("cc1", "cc2", "cc3", "cc4"), start=1):
        cr = dict(cm1_tpl)
        cr["name"] = f"Castalia Core {idx}"
        cr["code"] = code
        cr["namestr"] = "cm1"
        cr["spawnable"] = "0"
        cr["unique"] = "1"
        cr["quest"] = ""
        cr["nodurability"] = "1"
        cr["cost"] = "0"
        cr["invfile"] = "castalia_hidden"
        cr["uniqueinvfile"] = "castalia_hidden"
        new_rows.append(cr)

    # ── Merc Core I..III (mc1..mc3) — Co-Opted Hidden Mercenary Jewelry ──────
    # Equipped in hidden Mercenary neck/rrin/lrin via Launcher/d2r-char .d2s auto-sync.
    # spawnable=1 allows Cube minting for fixture generation; absent from all TCs so monsters never drop them.
    amu_tpl = next(r for r in rows if r.get("code") == "amu")
    rin_tpl = next(r for r in rows if r.get("code") == "rin")
    for code, tpl, label, nstr in (
        ("mc1", amu_tpl, "Merc Core I", "amu"),
        ("mc2", rin_tpl, "Merc Core II", "rin"),
        ("mc3", rin_tpl, "Merc Core III", "rin"),
    ):
        mr = dict(tpl)
        mr["name"] = label
        mr["code"] = code
        mr["namestr"] = nstr
        mr["spawnable"] = "1"
        mr["unique"] = "1"
        mr["quest"] = ""
        mr["nodurability"] = "1"
        mr["cost"] = "0"
        new_rows.append(mr)

    # De-collide unused vanilla D2R 3.0 'um1' (Uber Ancient Upgrade Material Fire)
    # so Castalia's weapons.txt 'um1' (Untempered Malus) owns code 'um1' exclusively.
    for row in rows:
        if (row.get("code") or "").strip() == "um1":
            row["code"] = "uq1"
            row["spawnable"] = "0"

    # ── 3-Tier Vodun Soul Totems (me1 / me2 / me3) — In-Field Mercenary Revival ─
    # 1x2 non-belt consumables permanently stocked by act healers/healer-vendors.
    # Right-click intercepted server-side in castalia.dll (OnWrapUseItem0x26) -> ReviveMercInField.
    # Vendor buy price is 1.0x misc.txt cost (minus 10% Act 1 Cain discount at Akara).
    totem_vendors = ("Akara", "Drognan", "Ormus", "Jamella", "Malah")
    totem_specs = [
        ("me1", "Lesser Soul Totem",  "7500",  "1",  "invqll", "flpqll", "ModMercTotemDesc1"),
        ("me2", "Soul Totem",         "30000", "31", "invsol", "flpsol", "ModMercTotemDesc2"),
        ("me3", "Greater Soul Totem", "60000", "61", "invrvl", "flprvl", "ModMercTotemDesc3"),
    ]
    for t_code, t_name, t_cost, t_lvl, t_inv, t_flip, t_desc in totem_specs:
        trow = dict(rows_by_code["yps"])
        _clear_vendors(trow)
        trow["name"] = t_name
        trow["code"] = t_code
        trow["namestr"] = t_code
        trow["type"] = "poti"
        trow["version"] = "100"
        trow["compactsave"] = "1"
        trow["rarity"] = "0"
        trow["spawnable"] = "1"
        trow["level"] = t_lvl
        trow["levelreq"] = "0"
        trow["nodurability"] = "1"
        trow["cost"] = t_cost
        trow["useable"] = "1"
        trow["pSpell"] = "6"
        trow["belt"] = "0"
        trow["UICatOverride"] = ""
        # pSpell=6 requires a non-empty stat1/len to unconditionally consume the item on right-click;
        # +1% stamina recovery for 1s (no state icon) is imperceptible and guarantees clean consumption.
        trow["stat1"] = "staminarecoverybonus"
        trow["calc1"] = "1"
        trow["stat2"] = ""
        trow["calc2"] = ""
        trow["stat3"] = ""
        trow["calc3"] = ""
        trow["len"] = "25"
        trow["state"] = ""
        trow["cstate1"] = ""
        trow["cstate2"] = ""
        trow["quest"] = ""
        trow["questdiffcheck"] = ""
        trow["invwidth"] = "1"
        trow["invheight"] = "2"
        trow["invfile"] = t_inv
        trow["flippyfile"] = t_flip
        trow["dropsound"] = "item_staff"
        trow["usesound"] = ""
        trow["PermStoreItem"] = "1"
        trow["NightmareUpgrade"] = "xxx"
        trow["HellUpgrade"] = "xxx"
        trow["spelldesc"] = "1"
        trow["spelldescstr"] = t_desc
        trow["spelldesccolor"] = "0"
        _set_vendor_stock(trow, totem_vendors, "1", "1")
        new_rows.append(trow)

    rows.extend(new_rows)

    # ── Shared Stash Materials Tab (26 Castalia Consumables / Supplies) ───────
    # Disable all 23 removed vanilla Materials Tab items (Uber keys/organs,
    # essences, tokens, rejuvenation potions, D2R 3.0 statues) and enable
    # AdvancedStashStackable=1 on Castalia's 26 active consumables/supplies.
    removed_vanilla_materials = {
        "pk1", "pk2", "pk3",
        "ua1", "ua2", "ua3", "ua4", "ua5",
        "dhn", "bey", "mbr",
        "xa1", "xa2", "xa3", "xa4", "xa5",
        "rvs", "rvl",
        "toa", "tes", "ceh", "bet", "fed",
    }
    castalia_materials_codes = {
        "wms", "wm2", "wm3",
        "yps", "yp2", "yp3",
        "vps", "vp2", "vp3",
        "key", "ky2", "ky3",
        "hp1", "hp2", "hp3", "hp4", "hp5",
        "mp1", "mp2", "mp3", "mp4", "mp5",
        "me1", "me2", "me3",
        "isc",
    }
    if "AdvancedStashStackable" in headers:
        for row in rows:
            code = (row.get("code") or "").strip()
            if code in removed_vanilla_materials:
                row["AdvancedStashStackable"] = "0"
            elif code in castalia_materials_codes:
                row["AdvancedStashStackable"] = "1"

    return write_excel_tsv("misc.txt", headers, rows)


def build_hd_items_json(cfg: dict) -> str:
    from mod_builder.lockboxes import (
        ELIXIR_SPRITE_INFO,
        LOCKBOX_TIER_INFO,
        TOTEM_SPRITE_INFO,
        build_lockbox_sprites,
        get_lockbox_registry,
    )

    additions = [
        ("h1a", "potion/lesser_healing_potion"),
        ("h1b", "potion/lesser_healing_potion"),
        ("h1c", "potion/lesser_healing_potion"),
        ("h1d", "potion/lesser_healing_potion"),
        ("h2b", "potion/light_healing_potion"),
        ("h2c", "potion/light_healing_potion"),
        ("h2d", "potion/light_healing_potion"),
        ("m1a", "potion/lesser_mana_potion"),
        ("m1b", "potion/lesser_mana_potion"),
        ("m1c", "potion/lesser_mana_potion"),
        ("m1d", "potion/lesser_mana_potion"),
        ("m2b", "potion/light_mana_potion"),
        ("m2c", "potion/light_mana_potion"),
        ("m2d", "potion/light_mana_potion"),
        ("wm2", ELIXIR_SPRITE_INFO["wm2"]["asset"]),
        ("wm3", ELIXIR_SPRITE_INFO["wm3"]["asset"]),
        ("yp2", ELIXIR_SPRITE_INFO["yp2"]["asset"]),
        ("yp3", ELIXIR_SPRITE_INFO["yp3"]["asset"]),
        ("vp2", ELIXIR_SPRITE_INFO["vp2"]["asset"]),
        ("vp3", ELIXIR_SPRITE_INFO["vp3"]["asset"]),
        ("bml", "hammer/horadric_malus"),
        ("bm2", "hammer/horadric_malus"),
        ("bm3", "hammer/horadric_malus"),
        ("um1", "hammer/horadric_malus"),
        ("key", LOCKBOX_TIER_INFO[1]["key_asset"]),
        ("ky0", LOCKBOX_TIER_INFO[1]["key_asset"]),
        ("ky1", LOCKBOX_TIER_INFO[1]["key_asset"]),
        ("ky2", LOCKBOX_TIER_INFO[2]["key_asset"]),
        ("ky3", LOCKBOX_TIER_INFO[3]["key_asset"]),
        ("cwg", "quest/scroll_of_horadric_quest_info"),
        ("cc1", "misc/castalia_hidden"),
        ("cc2", "misc/castalia_hidden"),
        ("cc3", "misc/castalia_hidden"),
        ("cc4", "misc/castalia_hidden"),
        ("mc1", "amulet/amulet"),
        ("mc2", "ring/ring"),
        ("mc3", "ring/ring"),
        # Expedition Mode Summoning Stone (always shipped so toggling Expedition never leaves an invisible sprite)
        ("est", "charm/charm_medium"),
        # 3-Tier Vodun Soul Totems (in-field Mercenary revival)
        ("me1", TOTEM_SPRITE_INFO["me1"]["asset"]),
        ("me2", TOTEM_SPRITE_INFO["me2"]["asset"]),
        ("me3", TOTEM_SPRITE_INFO["me3"]["asset"]),
    ]
    for entry in get_lockbox_registry():
        additions.append((str(entry["code"]), str(entry["box_asset"])))

    build_lockbox_sprites()
    return update_mod_hd_items_json(additions)


def build_misc_strings(cfg: dict) -> Tuple[str, str]:
    from mod_builder.lockboxes import LOCKBOX_TIER_INFO, get_lockbox_registry

    # 1. item-names.json
    name_updates = [
        (0, "wms", "Minor Thawing Elixir"),
        (60001, "wm2", "Greater Thawing Elixir"),
        (60002, "wm3", "Supreme Thawing Elixir"),
        (63560, "me1", "Lesser Soul Totem"),
        (63561, "me2", "Soul Totem"),
        (63562, "me3", "Greater Soul Totem"),
        (0, "yps", "Minor Antidote Elixir"),
        (60003, "yp2", "Greater Antidote Elixir"),
        (60004, "yp3", "Supreme Antidote Elixir"),
        (0, "vps", "Minor Stamina Elixir"),
        (60005, "vp2", "Greater Stamina Elixir"),
        (60006, "vp3", "Supreme Stamina Elixir"),
        (60007, "bml", "Blacksmith's Malus"),
        (61995, "um1", "Untempered Malus"),
        (0, "key", LOCKBOX_TIER_INFO[1]["key_name"]),
        (61993, "ky0", LOCKBOX_TIER_INFO[1]["key_name"]),
        (61994, "ky1", LOCKBOX_TIER_INFO[1]["key_name"]),
        (60008, "ky2", LOCKBOX_TIER_INFO[2]["key_name"]),
        (60009, "ky3", LOCKBOX_TIER_INFO[3]["key_name"]),
        (61970, "h1a", "Minor Healing Potion"),
        (61971, "h1b", "Minor Healing Potion"),
        (61972, "h1c", "Minor Healing Potion"),
        (61973, "h1d", "Minor Healing Potion"),
        (61974, "h2b", "Light Healing Potion"),
        (61975, "h2c", "Light Healing Potion"),
        (61976, "h2d", "Light Healing Potion"),
        (61977, "m1a", "Minor Mana Potion"),
        (61978, "m1b", "Minor Mana Potion"),
        (61979, "m1c", "Minor Mana Potion"),
        (61980, "m1d", "Minor Mana Potion"),
        (61981, "m2b", "Light Mana Potion"),
        (61982, "m2c", "Light Mana Potion"),
        (61983, "m2d", "Light Mana Potion"),
        (63510, "cwg", "ÿc4A Letter From the Departed Magister"),
        # Expedition Mode Summoning Stone (always shipped so toggling Expedition never shows "An evil force")
        (63500, "est", "Stone"),
        (63501, "Summoning Stone", "Summoning"),
    ]
    next_lb_id = 62000
    for entry in get_lockbox_registry():
        name_updates.append((next_lb_id, str(entry["code"]), str(entry["box_display_name"])))
        next_lb_id += 1
    out_names = update_mod_strings_json("item-names.json", name_updates)

    # 2. item-modifiers.json
    mod_updates = [
        (0, "Charmdes", ""),
        (60010, "ModHpPotDesc1", "Restores 120 Life (3 Seconds)"),
        (60011, "ModHpPotDesc2", "Restores 250 Life (3 Seconds)"),
        (60012, "ModHpPotDesc3", "Restores 400 Life (3 Seconds)"),
        (60013, "ModHpPotDesc4", "Restores 800 Life (3 Seconds)"),
        (60014, "ModHpPotDesc5", "Restores 1500 Life (3 Seconds)"),
        (60015, "ModMpPotDesc1", "Restores 80 Mana (3 Seconds)"),
        (60016, "ModMpPotDesc2", "Restores 165 Mana (3 Seconds)"),
        (60017, "ModMpPotDesc3", "Restores 270 Mana (3 Seconds)"),
        (60018, "ModMpPotDesc4", "Restores 530 Mana (3 Seconds)"),
        (60019, "ModMpPotDesc5", "Restores 1000 Mana (3 Seconds)"),
        (60020, "ModMalusDesc1", "Transmute with Gear + Perfect Skull to Add Sockets (Magic 2-3, Rare/Craft 1-2, Unique/Set 1)"),
        (63522, "ModElixirDesc", "Duration: 5 Minutes"),
        (
            63511,
            "ModWelcomeScrollDesc",
            # D2R renders \n-delimited spelldescstr lines bottom-to-top, so reverse the visual order.
            "\n".join(reversed([
                " ",
                "ÿc0To the initiate entering where I have at last stepped free:",
                "ÿc5This Sanctuary is darker, yet every pattern speaks in the open.",
                "ÿc5Your arts grow twice as swiftly; weave two paths rather than one.",
                "ÿc5Town merchants grant a foothold; true spoils fall from foes in the field.",
                "ÿc5Every foe wears its strengths and frailties in plain sight; strike true.",
                "ÿc5No Magister plays alone - walk the road with companions.",
                "ÿc0There is no throne beyond Arreat. The journey is the Game.",
                " ",
                "ÿc4-- THE SEVEN HORADRIC RECIPES --",
                "ÿc81. Forge: ÿc3Magic Gear ÿc0+ Gem/Skull + 2 Runes",
                "ÿc82. Distill: ÿc4Unique ÿc0or ÿc2Set ÿc0+ ÿc3Blacksmith's Malus ÿc0+ ÿc3Jewel",
                "ÿc83. Socket: ÿc0Gear + ÿc3Blacksmith's Malus ÿc0+ Perfect Skull",
                "ÿc84. Purge: ÿc0Socketed Gear + ÿc3Blacksmith's Malus ÿc0+ Perfect Skull",
                "ÿc85. Upgrade: ÿc0Gear + ÿc9Tempered Malus ÿc0(Charsi's Forge)",
                "ÿc86. Transmute: ÿc02x Same Gem/Rune = Up | Rune + Gem = Split",
                "ÿc87. Unlock: ÿc4Lockbox ÿc0+ Matching Key (Sold in Town)",
            ])),
        ),
        (
            63512,
            "ModSummonStoneDesc",
            # D2R renders \n-delimited spelldescstr lines bottom-to-top, so reverse visual order.
            "ÿc0Bind Summon Ally to your skill bar to cast.\n"
            "ÿc5Opens a one-way passage from town to draw allies back to the front.",
        ),
        (63563, "ModMercTotemDesc1", "Right-click to revive a fallen Mercenary (Lv 1-30) in the field"),
        (63564, "ModMercTotemDesc2", "Right-click to revive a fallen Mercenary (Lv 1-60) in the field"),
        (63565, "ModMercTotemDesc3", "Right-click to revive any fallen Mercenary in the field"),
        (60021, "ModKeyDesc1", "Unlocks Crude Wooden Lockbox"),
        (60022, "ModKeyDesc2", "Unlocks Reinforced Iron Lockbox"),
        (60023, "ModKeyDesc3", "Unlocks Ornate Gilded Lockbox"),
        (60024, "ModLockboxDesc1", "Requires Crude Lockbox Key"),
        (61991, "ModLockboxDesc2", "Requires Iron Lockbox Key"),
        (61992, "ModLockboxDesc3", "Requires Ornate Lockbox Key"),
        (0, "ModStr2t", "Elemental/Magic Damage Received -%d"),
        (61995, "ModStr2tNegative", "Elemental/Magic Damage Received +%d"),
        (61996, "ModTotalDefPos", "Total Defense Increased by %d%%"),
        (61997, "ModTotalDefNeg", "Total Defense Reduced by %d%%"),
        (61998, "ModStr2gNegative", "Decrease Maximum Life %d%%"),
        (61999, "ModStr2hNegative", "Decrease Maximum Mana %d%%"),
    ]
    out_mods = update_mod_strings_json("item-modifiers.json", mod_updates)
    return out_names, out_mods


def build_stamina_state(cfg: dict) -> str:
    """Delegate to skills.build_states so states.txt always includes both staminapot and custom skill states."""
    from mod_builder.skills import build_states

    return build_states(cfg)


def build_misc_all(cfg: dict) -> str:
    from mod_builder.affixes import build_itemstatcost

    p1 = build_misc(cfg)
    p2 = build_hd_items_json(cfg)
    p3, p4 = build_misc_strings(cfg)
    p5 = build_stamina_state(cfg)
    p6 = build_itemstatcost(cfg)
    return f"{p1}, {p2}, {p3}, {p4}, {p5}, {p6}"
