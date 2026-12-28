#!/usr/bin/env python3
"""
gems_runes.py
Step 3c: Complete Gem, Skull & 33-Rune Semantic Overhaul (gems.txt, item-runes.json):
- 7 Gem & Skull families: strictly 1 affix per slot (Mod1 only, Mod2/Mod3 cleared), zero overlap with Runes
- 33 Semantic Runes (r01..r33): strictly 1 affix per slot (Mod1 only, Mod2/Mod3 cleared), zero nofreeze
- Rename r01..r33 and r01L..r33L in item-runes.json to semantic names
"""
from typing import Dict, List, Tuple

from mod_builder.common import (
    read_excel_tsv,
    read_strings_json,
    upsert_string_entries,
    write_excel_tsv,
    write_strings_json,
)

# (code, weapon_mod, helm_mod, shield_mod)
# Each mod tuple is (Mod1Code, Mod1Param, Mod1Min, Mod1Max)
GEM_SPECS: List[Tuple[str, Tuple[str, str, str, str], Tuple[str, str, str, str], Tuple[str, str, str, str]]] = [
    # Ruby (Fire): Weapon Flat Fire Dmg (dmg-fire) | Armor/Helm Fire Res (8..30%) | Shield Fire Res (12..45%)
    ("gcr", ("dmg-fire", "", "3", "5"), ("res-fire", "", "8", "8"), ("res-fire", "", "12", "12")),
    ("gfr", ("dmg-fire", "", "10", "16"), ("res-fire", "", "12", "12"), ("res-fire", "", "18", "18")),
    ("gsr", ("dmg-fire", "", "28", "45"), ("res-fire", "", "17", "17"), ("res-fire", "", "26", "26")),
    ("glr", ("dmg-fire", "", "65", "100"), ("res-fire", "", "23", "23"), ("res-fire", "", "35", "35")),
    ("gpr", ("dmg-fire", "", "120", "180"), ("res-fire", "", "30", "30"), ("res-fire", "", "45", "45")),
    # Sapphire (Cold): Weapon Flat Cold Dmg (dmg-cold, 3s-7s chill) | Armor/Helm Cold Res (8..30%) | Shield Cold Res (12..45%)
    ("gcb", ("dmg-cold", "75", "2", "4"), ("res-cold", "", "8", "8"), ("res-cold", "", "12", "12")),
    ("gfb", ("dmg-cold", "100", "7", "12"), ("res-cold", "", "12", "12"), ("res-cold", "", "18", "18")),
    ("gsb", ("dmg-cold", "125", "20", "32"), ("res-cold", "", "17", "17"), ("res-cold", "", "26", "26")),
    ("glb", ("dmg-cold", "150", "45", "70"), ("res-cold", "", "23", "23"), ("res-cold", "", "35", "35")),
    ("gpb", ("dmg-cold", "175", "85", "130"), ("res-cold", "", "30", "30"), ("res-cold", "", "45", "45")),
    # Topaz (Lightning): Weapon Flat Light Dmg (dmg-ltng) | Armor/Helm Light Res (8..30%) | Shield Light Res (12..45%)
    ("gcy", ("dmg-ltng", "", "1", "8"), ("res-ltng", "", "8", "8"), ("res-ltng", "", "12", "12")),
    ("gfy", ("dmg-ltng", "", "1", "26"), ("res-ltng", "", "12", "12"), ("res-ltng", "", "18", "18")),
    ("gsy", ("dmg-ltng", "", "1", "72"), ("res-ltng", "", "17", "17"), ("res-ltng", "", "26", "26")),
    ("gly", ("dmg-ltng", "", "1", "165"), ("res-ltng", "", "23", "23"), ("res-ltng", "", "35", "35")),
    ("gpy", ("dmg-ltng", "", "1", "300"), ("res-ltng", "", "30", "30"), ("res-ltng", "", "45", "45")),
    # Emerald (Poison): Weapon Flat Pois Dmg over 3s (75 frames, bit-rate = total * 256 / 75) | Armor/Helm Pois Res (8..30%) | Shield Pois Res (12..45%)
    ("gcg", ("dmg-pois", "75", "34", "34"), ("res-pois", "", "8", "8"), ("res-pois", "", "12", "12")),
    ("gfg", ("dmg-pois", "75", "109", "109"), ("res-pois", "", "12", "12"), ("res-pois", "", "18", "18")),
    ("gsg", ("dmg-pois", "75", "273", "273"), ("res-pois", "", "17", "17"), ("res-pois", "", "26", "26")),
    ("glg", ("dmg-pois", "75", "597", "597"), ("res-pois", "", "23", "23"), ("res-pois", "", "35", "35")),
    ("gpg", ("dmg-pois", "75", "1018", "1018"), ("res-pois", "", "30", "30"), ("res-pois", "", "45", "45")),
    # Amethyst (Arcane/Magic, Purple — aligns with Hexweaver): Weapon Flat Magic Dmg (dmg-mag) | Armor/Helm Magic Res (5..20%) | Shield Magic Res (7..30%)
    ("gcv", ("dmg-mag", "", "2", "4"), ("res-mag", "", "5", "5"), ("res-mag", "", "7", "7")),
    ("gfv", ("dmg-mag", "", "8", "14"), ("res-mag", "", "8", "8"), ("res-mag", "", "11", "11")),
    ("gsv", ("dmg-mag", "", "22", "36"), ("res-mag", "", "11", "11"), ("res-mag", "", "16", "16")),
    ("gzv", ("dmg-mag", "", "50", "80"), ("res-mag", "", "15", "15"), ("res-mag", "", "22", "22")),
    ("gpv", ("dmg-mag", "", "95", "145"), ("res-mag", "", "20", "20"), ("res-mag", "", "30", "30")),
    # Diamond (Physical/Steel, Silver-White — aligns with Juggernaut): Weapon +% Enhanced Dmg (dmg% 10..60%) | Armor/Helm +Flat Defense (ac) | Shield +Flat Defense (ac)
    ("gcw", ("dmg%", "", "10", "10"), ("ac", "", "20", "20"), ("ac", "", "30", "30")),
    ("gfw", ("dmg%", "", "20", "20"), ("ac", "", "45", "45"), ("ac", "", "65", "65")),
    ("gsw", ("dmg%", "", "30", "30"), ("ac", "", "85", "85"), ("ac", "", "120", "120")),
    ("glw", ("dmg%", "", "45", "45"), ("ac", "", "140", "140"), ("ac", "", "195", "195")),
    ("gpw", ("dmg%", "", "60", "60"), ("ac", "", "210", "210"), ("ac", "", "290", "290")),
    # Skull (Death, Attrition & Bone Armor): Weapon -Monster Def Per Hit (dmg-ac -15..-250, SaveBits=10 SaveAdd=512) | Armor/Helm Flat PDR (red-dmg 2..12) | Shield Flat PDR (red-dmg 3..20)
    ("skc", ("dmg-ac", "", "-15", "-15"), ("red-dmg", "", "2", "2"), ("red-dmg", "", "3", "3")),
    ("skf", ("dmg-ac", "", "-30", "-30"), ("red-dmg", "", "4", "4"), ("red-dmg", "", "6", "6")),
    ("sku", ("dmg-ac", "", "-50", "-50"), ("red-dmg", "", "6", "6"), ("red-dmg", "", "10", "10")),
    ("skl", ("dmg-ac", "", "-125", "-125"), ("red-dmg", "", "9", "9"), ("red-dmg", "", "15", "15")),
    ("skz", ("dmg-ac", "", "-250", "-250"), ("red-dmg", "", "12", "12"), ("red-dmg", "", "20", "20")),
]

# (code, semantic_name, weapon_mod, helm_mod, shield_mod)
RUNE_SPECS: List[Tuple[str, str, Tuple[str, str, str, str], Tuple[str, str, str, str], Tuple[str, str, str, str]]] = [
    # Tier 1 (r01-r11, lvl 4-24 Normal)
    ("r01", "Truesight", ("sight-att", "", "1", "100"), ("sight-att", "", "1", "50"), ("sight-att", "", "1", "50")),
    ("r02", "Siphoning", ("mana-kill", "", "2", "2"), ("mana-kill", "", "1", "1"), ("mana-kill", "", "1", "1")),
    ("r03", "Reaping", ("heal-kill", "", "3", "3"), ("heal-kill", "", "2", "2"), ("heal-kill", "", "2", "2")),
    ("r04", "Mighty", ("str", "", "10", "10"), ("str", "", "10", "10"), ("str", "", "10", "10")),
    ("r05", "Deft", ("dex", "", "10", "10"), ("dex", "", "10", "10"), ("dex", "", "10", "10")),
    ("r06", "Stalwart", ("vit", "", "10", "10"), ("vit", "", "10", "10"), ("vit", "", "10", "10")),
    ("r07", "Mystic", ("enr", "", "10", "10"), ("enr", "", "10", "10"), ("enr", "", "10", "10")),
    ("r08", "Prosperous", ("gold%", "", "25", "25"), ("gold%", "", "15", "15"), ("gold%", "", "15", "15")),
    ("r09", "Fortuitous", ("mag%", "", "20", "20"), ("mag%", "", "15", "15"), ("mag%", "", "15", "15")),
    ("r10", "Fortified", ("ac", "", "50", "50"), ("ac%", "", "35", "35"), ("ac%", "", "35", "35")),
    ("r11", "Tempered", ("dmg-min", "", "9", "9"), ("dmg-min", "", "6", "6"), ("dmg-min", "", "7", "7")),
    # Tier 2 (r12-r22, lvl 26-46 Nightmare)
    ("r12", "Honed", ("dmg-max", "", "15", "15"), ("dmg-max", "", "10", "10"), ("dmg-max", "", "8", "8")),
    ("r13", "Vampiric", ("lifesteal", "", "7", "7"), ("lifesteal", "", "4", "4"), ("lifesteal", "", "4", "4")),
    ("r14", "Leeching", ("manasteal", "", "7", "7"), ("manasteal", "", "4", "4"), ("manasteal", "", "4", "4")),
    ("r15", "Vigorous", ("stam-kill", "", "10", "10"), ("stamdrain", "", "20", "20"), ("stam-block", "", "5", "5")),
    ("r16", "Alacrity", ("swing2", "", "15", "15"), ("move2", "", "15", "15"), ("block2", "", "20", "20")),
    ("r17", "Poise", ("att%", "", "40", "40"), ("balance2", "", "20", "20"), ("block", "", "10", "10")),
    ("r18", "Channeling", ("cast2", "", "10", "10"), ("cast2", "", "8", "8"), ("cast2", "", "8", "8")),
    ("r19", "Rending", ("openwounds", "", "20", "20"), ("openwounds", "", "10", "10"), ("openwounds", "", "10", "10")),
    ("r20", "Crippling", ("slow", "", "15", "15"), ("slow", "", "8", "8"), ("slow", "", "10", "10")),
    ("r21", "Clarity", ("regen-mana", "", "45", "45"), ("regen-mana", "", "20", "20"), ("regen-mana", "", "30", "30")),
    ("r22", "Vital", ("hp", "", "40", "40"), ("hp%", "", "6", "6"), ("hp%", "", "6", "6")),
    # Tier 3 (r23-r33, lvl 48-70 Late Nightmare & Hell)
    ("r23", "Lethal", ("deadly", "", "15", "15"), ("deadly", "", "8", "8"), ("deadly", "", "8", "8")),
    ("r24", "Crushing", ("crush", "", "15", "15"), ("crush", "", "8", "8"), ("crush", "", "8", "8")),
    ("r25", "Prismatic", ("res-all", "", "12", "12"), ("res-all", "", "12", "12"), ("res-all", "", "18", "18")),
    ("r26", "Scorching", ("extra-fire", "", "10", "10"), ("res-fire-max", "", "4", "4"), ("abs-fire%", "", "5", "5")),
    ("r27", "Glacial", ("extra-cold", "", "10", "10"), ("res-cold-max", "", "4", "4"), ("abs-cold%", "", "5", "5")),
    ("r28", "Tempest", ("extra-ltng", "", "10", "10"), ("res-ltng-max", "", "4", "4"), ("abs-ltng%", "", "5", "5")),
    ("r29", "Virulent", ("extra-pois", "", "10", "10"), ("res-pois-max", "", "4", "4"), ("res-pois-len", "", "25", "25")),
    ("r30", "Eldritch", ("extra-mag", "", "10", "10"), ("res-mag-max", "", "4", "4"), ("abs-mag%", "", "5", "5")),
    ("r31", "Adamant", ("ignore-ac", "", "1", "1"), ("red-dmg%", "", "6", "6"), ("red-dmg%", "", "6", "6")),
    ("r32", "Eternal", ("indestruct", "", "1", "1"), ("indestruct", "", "1", "1"), ("indestruct", "", "1", "1")),
    ("r33", "Sovereign", ("allskills", "", "1", "1"), ("allskills", "", "1", "1"), ("allskills", "", "1", "1")),
]


def _apply_single_slot_mods(
    row: Dict[str, str],
    wmod: Tuple[str, str, str, str],
    hmod: Tuple[str, str, str, str],
    smod: Tuple[str, str, str, str],
) -> None:
    for prefix, mod in [("weapon", wmod), ("helm", hmod), ("shield", smod)]:
        row[f"{prefix}Mod1Code"] = mod[0]
        row[f"{prefix}Mod1Param"] = mod[1]
        row[f"{prefix}Mod1Min"] = mod[2]
        row[f"{prefix}Mod1Max"] = mod[3]
        for idx in (2, 3):
            row[f"{prefix}Mod{idx}Code"] = ""
            row[f"{prefix}Mod{idx}Param"] = ""
            row[f"{prefix}Mod{idx}Min"] = ""
            row[f"{prefix}Mod{idx}Max"] = ""


def build_gems_txt(cfg: dict) -> str:
    headers, rows = read_excel_tsv("gems.txt")
    rows_by_code = {r["code"]: r for r in rows if r.get("code")}

    for code, wmod, hmod, smod in GEM_SPECS:
        _apply_single_slot_mods(rows_by_code[code], wmod, hmod, smod)

    for code, sem_name, wmod, hmod, smod in RUNE_SPECS:
        row = rows_by_code[code]
        row["name"] = f"{sem_name} Rune"
        _apply_single_slot_mods(row, wmod, hmod, smod)

    return write_excel_tsv("gems.txt", headers, rows)


def build_item_runes_json(cfg: dict) -> str:
    entries = read_strings_json("item-runes.json")
    updates: List[Tuple[int, str, str]] = []
    for code, sem_name, _, _, _ in RUNE_SPECS:
        updates.append((0, code, f"{sem_name} Rune"))
        updates.append((0, f"{code}L", sem_name))
    entries = upsert_string_entries(entries, updates)
    return write_strings_json("item-runes.json", entries)


# Canonical 26-slot Castalia Shared Stash Materials Tab layout:
# (itemCode, x, y, width, height) in PC panel coordinates (1162x1507).
CASTALIA_MATERIALS_SLOTS_PC: List[Tuple[str, int, int, int, int]] = [
    # Left Block (3 cols: x=102, 206, 310) — Preparation Elixirs & Lockbox Keys
    ("wms", 102, 232, 98, 98), ("wm2", 206, 232, 98, 98), ("wm3", 310, 232, 98, 98),
    ("yps", 102, 336, 98, 98), ("yp2", 206, 336, 98, 98), ("yp3", 310, 336, 98, 98),
    ("vps", 102, 440, 98, 98), ("vp2", 206, 440, 98, 98), ("vp3", 310, 440, 98, 98),
    ("key", 102, 574, 98, 98), ("ky2", 206, 574, 98, 98), ("ky3", 310, 574, 98, 98),
    # Right Block (5 cols: x=546, 650, 754, 858, 962) — Potions, Soul Totems, Identify Scroll
    ("hp1", 546, 232, 98, 98), ("hp2", 650, 232, 98, 98), ("hp3", 754, 232, 98, 98), ("hp4", 858, 232, 98, 98), ("hp5", 962, 232, 98, 98),
    ("mp1", 546, 336, 98, 98), ("mp2", 650, 336, 98, 98), ("mp3", 754, 336, 98, 98), ("mp4", 858, 336, 98, 98), ("mp5", 962, 336, 98, 98),
    ("me1", 546, 476, 98, 196), ("me2", 650, 476, 98, 196), ("me3", 754, 476, 98, 196),
    ("isc", 962, 574, 98, 98),
]

# Controller panel uses x+66 and tighter vertical bounds (y=198..618)
CASTALIA_MATERIALS_SLOTS_CONTROLLER: List[Tuple[str, int, int, int, int]] = [
    ("wms", 168, 198, 98, 98), ("wm2", 272, 198, 98, 98), ("wm3", 376, 198, 98, 98),
    ("yps", 168, 302, 98, 98), ("yp2", 272, 302, 98, 98), ("yp3", 376, 302, 98, 98),
    ("vps", 168, 406, 98, 98), ("vp2", 272, 406, 98, 98), ("vp3", 376, 406, 98, 98),
    ("key", 168, 520, 98, 98), ("ky2", 272, 520, 98, 98), ("ky3", 376, 520, 98, 98),
    ("hp1", 612, 198, 98, 98), ("hp2", 716, 198, 98, 98), ("hp3", 820, 198, 98, 98), ("hp4", 924, 198, 98, 98), ("hp5", 1028, 198, 98, 98),
    ("mp1", 612, 302, 98, 98), ("mp2", 716, 302, 98, 98), ("mp3", 820, 302, 98, 98), ("mp4", 924, 302, 98, 98), ("mp5", 1028, 302, 98, 98),
    ("me1", 612, 422, 98, 196), ("me2", 716, 422, 98, 196), ("me3", 820, 422, 98, 196),
    ("isc", 1028, 520, 98, 98),
]


def _encode_png_to_spa1(src_png: str, out_sprite: str, width: int, height: int) -> None:
    import os
    import struct
    import subprocess
    from .common import is_asset_fresh

    if is_asset_fresh(out_sprite, [src_png, __file__]):
        return
    os.makedirs(os.path.dirname(out_sprite), exist_ok=True)
    cmd = [
        "ffmpeg", "-v", "error", "-i", src_png,
        "-vf", f"scale={width}:{height}:flags=lanczos",
        "-f", "rawvideo", "-pix_fmt", "rgba", "-",
    ]
    raw_bytes = subprocess.check_output(cmd)
    expected = width * height * 4
    if len(raw_bytes) != expected:
        raise RuntimeError(f"Unexpected RGBA size for {out_sprite}: {len(raw_bytes)} != {expected}")
    header = struct.pack(
        "<4sHHIIIIIIII",
        b"SpA1", 31, width, width, height, 0, 1, 0, 0, expected, 4,
    )
    with open(out_sprite, "wb") as f:
        f.write(header)
        f.write(raw_bytes)


def build_materials_stash_sprites() -> List[str]:
    """Compile assets/ui/panel_additionalstash_consumables.png into HD and lowend SpA1 sprites."""
    import os
    from .common import MOD_ROOT, REPO_ROOT

    src_png = os.path.join(REPO_ROOT, "assets", "ui", "panel_additionalstash_consumables.png")
    if not os.path.isfile(src_png):
        return []
    out_dir = os.path.join(
        MOD_ROOT, "data", "hd", "global", "ui", "panel", "stash", "additionalstash"
    )
    hd_path = os.path.join(out_dir, "panel_additionalstash_consumables.sprite")
    lo_path = os.path.join(out_dir, "panel_additionalstash_consumables.lowend.sprite")
    _encode_png_to_spa1(src_png, hd_path, 1162, 1507)
    _encode_png_to_spa1(src_png, lo_path, 581, 754)
    return [hd_path, lo_path]


def build_gems_stash_layouts() -> List[str]:
    """Update D2R 3.0 Shared Stash tabs in both PC and Controller bankexpansionlayouthd.json:
    1. Reorder advancedstash_gems columns to Castalia's canonical
       Fire -> Cold -> Ltng -> Pois -> Phys -> Mag -> Skull order.
    2. Replace advancedstash_materials with Castalia's 26 active consumables/supplies.
    """
    import json
    import os
    from .common import MOD_ROOT, VANILLA_ROOT
    mod_data = os.path.join(MOD_ROOT, "data")
    vanilla_data = os.path.join(VANILLA_ROOT, "data")

    # Map gem itemCode -> Castalia column index 0..6
    def _gem_col(code: str) -> int | None:
        if code.startswith("sk"):
            return 6  # Skull
        if len(code) == 3 and code.startswith("g"):
            return {"r": 0, "b": 1, "y": 2, "g": 3, "w": 4, "v": 5}.get(code[2])
        return None

    out_paths: List[str] = []
    for rel, mat_slots in (
        ("global/ui/layouts/bankexpansionlayouthd.json", CASTALIA_MATERIALS_SLOTS_PC),
        ("global/ui/layouts/controller/bankexpansionlayouthd.json", CASTALIA_MATERIALS_SLOTS_CONTROLLER),
    ):
        src = os.path.join(vanilla_data, rel)
        if not os.path.isfile(src):
            continue
        with open(src, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        def _visit(node):
            if isinstance(node, dict):
                if node.get("name") == "advancedstash_gems" and isinstance(node.get("children"), list):
                    children = node["children"]
                    xs = sorted({
                        c["fields"]["rect"]["x"]
                        for c in children
                        if isinstance(c, dict)
                        and isinstance(c.get("fields", {}).get("rect"), dict)
                        and "x" in c["fields"]["rect"]
                    })
                    if len(xs) == 7:
                        for c in children:
                            code = str(c.get("fields", {}).get("itemCode", "")).strip()
                            col = _gem_col(code)
                            if col is not None:
                                c["fields"]["rect"]["x"] = xs[col]
                        children.sort(
                            key=lambda c: (
                                c.get("fields", {}).get("rect", {}).get("x", 0),
                                c.get("fields", {}).get("rect", {}).get("y", 0),
                            )
                        )
                elif node.get("name") == "advancedstash_materials" and isinstance(node.get("children"), list):
                    node["children"] = [
                        {
                            "type": "AdvancedStashSlotWidget",
                            "name": code,
                            "fields": {
                                "rect": {"width": w, "height": h, "x": x, "y": y},
                                "itemCode": code,
                            },
                        }
                        for code, x, y, w, h in mat_slots
                    ]
                for v in node.values():
                    _visit(v)
            elif isinstance(node, list):
                for item in node:
                    _visit(item)

        _visit(data)
        dst = os.path.join(mod_data, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        out_paths.append(dst)
    return out_paths


def build_gems_runes(cfg: dict) -> str:
    p1 = build_gems_txt(cfg)
    p2 = build_item_runes_json(cfg)
    p3 = build_gems_stash_layouts()
    p4 = build_materials_stash_sprites()
    return ", ".join([p1, p2] + p3 + p4)
