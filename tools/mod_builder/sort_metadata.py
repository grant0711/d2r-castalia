#!/usr/bin/env python3
"""Generate plugins/castalia/src/sort_item_table.h from built Castalia item TSVs.

Maps every 4-byte item code in weapons.txt, armor.txt, and misc.txt to:
  (width, height, SortCategory, subRank)
so castalia.dll's inventory/cube auto-sorter has 100% exact grid dimensions
and deterministic tier/color ordering with zero runtime TSV parsing.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXCEL_DIR = ROOT / "game" / "Diablo II Resurrected" / "mods" / "castalia-dev" / "castalia-dev.mpq" / "data" / "global" / "excel"
OUT_HEADER = ROOT / "plugins" / "castalia" / "src" / "sort_item_table.h"

# Category enum values (must match SortCategory in inventory_sorter.h)
CAT_CUBE = 0
CAT_SUMMONING_STONE = 1
CAT_TOMES_KEYS = 2
CAT_HP_POTS = 3
CAT_MP_POTS = 4
CAT_OTHER_POTS = 5
CAT_RUNES = 6
CAT_GEMS = 7
CAT_JEWELRY = 8
CAT_EQUIPMENT = 9
CAT_PINNED_CORE = 255

# Gem color families -> deterministic color index * 10 + tier (1=Chipped .. 5=Perfect)
GEM_ORDER = {
    # Amethyst
    "gcv": 11, "gfv": 12, "gsv": 13, "gzv": 14, "gpv": 15,
    # Topaz
    "gcy": 21, "gfy": 22, "gsy": 23, "gly": 24, "gpy": 25,
    # Sapphire
    "gcb": 31, "gfb": 32, "gsb": 33, "glb": 34, "gpb": 35,
    # Emerald
    "gcg": 41, "gfg": 42, "gsg": 43, "glg": 44, "gpg": 45,
    # Ruby
    "gcr": 51, "gfr": 52, "gsr": 53, "glr": 54, "gpr": 55,
    # Diamond
    "gcw": 61, "gfw": 62, "gsw": 63, "glw": 64, "gpw": 65,
    # Skull
    "skc": 71, "skf": 72, "sku": 73, "skl": 74, "skz": 75,
}

HP_POT_ORDER = {
    "hp1": 1, "hp2": 2, "hp3": 3, "hp4": 4, "hp5": 5,
    "rps": 6, "rpl": 7, "hpo": 8, "hpf": 9,
}

MP_POT_ORDER = {
    "mp1": 1, "mp2": 2, "mp3": 3, "mp4": 4, "mp5": 5,
    "bps": 6, "bpl": 7, "mpo": 8, "mpf": 9,
}

OTHER_POT_ORDER = {
    # Stamina Elixirs
    "vps": 11, "vp2": 12, "vp3": 13,
    # Thawing Elixirs
    "wms": 21, "wm2": 22, "wm3": 23,
    # Antidote Elixirs
    "yps": 31, "yp2": 32, "yp3": 33,
    # Rejuvs / Misc Elixirs
    "rvs": 41, "rvl": 42, "elx": 50,
}

TOME_KEY_ORDER = {
    "ibk": 1, "isc": 2, "tbk": 3, "tsc": 4,
    "key": 10, "ky2": 11, "ky3": 12,
    "hdm": 20,  # Horadric Malus
}


def make_item_code(code: str) -> int:
    padded = (code[:4]).ljust(4, " ")
    b = padded.encode("ascii")
    return b[0] | (b[1] << 8) | (b[2] << 16) | (b[3] << 24)


def classify_misc(code: str, itype: str, name: str) -> tuple[int, int]:
    if code in ("cc1", "cc2", "cc3", "cc4"):
        return (CAT_PINNED_CORE, int(code[2]))
    if code == "box":
        return (CAT_CUBE, 0)
    if code == "est":
        return (CAT_SUMMONING_STONE, 0)
    if code in HP_POT_ORDER or itype == "hpot":
        return (CAT_HP_POTS, HP_POT_ORDER.get(code, 50))
    if code in MP_POT_ORDER or itype == "mpot":
        return (CAT_MP_POTS, MP_POT_ORDER.get(code, 50))
    if code in OTHER_POT_ORDER or itype in ("spot", "wpot", "apot", "rpot", "elix"):
        return (CAT_OTHER_POTS, OTHER_POT_ORDER.get(code, 60))
    if itype == "rune" or (len(code) == 3 and code[0] == "r" and code[1:].isdigit()):
        return (CAT_RUNES, int(code[1:]) if code[1:].isdigit() else 99)
    if code in GEM_ORDER or itype.startswith("gem"):
        return (CAT_GEMS, GEM_ORDER.get(code, 99))
    if itype in ("jewl", "ring", "amul") or code in ("jew", "rin", "amu"):
        rank = 1 if (itype == "jewl" or code == "jew") else (2 if (itype == "rin" or code == "ring" or code == "rin") else 3)
        return (CAT_JEWELRY, rank)
    if code in ("me1", "me2", "me3"):
        return (CAT_TOMES_KEYS, 34 + int(code[2]))
    if code in TOME_KEY_ORDER or itype in ("book", "scro", "key", "ques"):
        if "lockbox" in name.lower():
            tier = 1 if "crude" in name.lower() else (2 if "reinforced" in name.lower() else 3)
            return (CAT_TOMES_KEYS, 40 + tier)
        return (CAT_TOMES_KEYS, TOME_KEY_ORDER.get(code, 30))
    # Default misc (charms, arrows, bolts, throwing potions, etc.) -> Equipment
    return (CAT_EQUIPMENT, 500)


def build_table() -> list[tuple[int, str, int, int, int, int]]:
    entries: dict[int, tuple[str, int, int, int, int]] = {}

    def ingest(filename: str, kind: str) -> None:
        path = EXCEL_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing {path} — run bin/d2r-build-mod.py first.")
        with path.open(newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                code = (r.get("code") or "").strip()
                if not code or len(code) > 4:
                    continue
                w_str = (r.get("invwidth") or "").strip()
                h_str = (r.get("invheight") or "").strip()
                if not w_str.isdigit() or not h_str.isdigit():
                    continue
                w, h = int(w_str), int(h_str)
                if w < 1 or w > 4 or h < 1 or h > 4:
                    continue
                itype = (r.get("type") or "").strip()
                name = (r.get("name") or "").strip()
                if kind == "misc":
                    cat, sub = classify_misc(code, itype, name)
                elif kind == "armor":
                    cat, sub = (CAT_EQUIPMENT, 100)
                else:  # weapons
                    cat, sub = (CAT_EQUIPMENT, 200)
                u32 = make_item_code(code)
                entries[u32] = (code, w, h, cat, sub)

    ingest("weapons.txt", "weapons")
    ingest("armor.txt", "armor")
    ingest("misc.txt", "misc")

    # Always guarantee Expedition Summoning Stone ('est', 1x2) is registered even when Expedition Mode is OFF
    est_u32 = make_item_code("est")
    if est_u32 not in entries:
        entries[est_u32] = ("est", 1, 2, CAT_SUMMONING_STONE, 0)

    return sorted(
        [(u32, code, w, h, cat, sub) for u32, (code, w, h, cat, sub) in entries.items()],
        key=lambda x: x[0],
    )


def generate_header() -> Path:
    rows = build_table()
    lines = [
        "#pragma once",
        "// AUTO-GENERATED by tools/mod_builder/sort_metadata.py — DO NOT EDIT BY HAND.",
        "#include <cstdint>",
        "#include <cstddef>",
        "",
        "namespace CastaliaSort {",
        "",
        "enum class SortCategory : uint8_t {",
        "    Cube           = 0,",
        "    SummoningStone = 1,",
        "    TomesKeys      = 2,",
        "    HpPots         = 3,",
        "    MpPots         = 4,",
        "    OtherPots      = 5,",
        "    Runes          = 6,",
        "    Gems           = 7,",
        "    Jewelry        = 8,",
        "    Equipment      = 9,",
        "    PinnedCore     = 255,",
        "};",
        "",
        "struct SortItemMeta {",
        "    uint32_t     code;",
        "    uint8_t      width;",
        "    uint8_t      height;",
        "    SortCategory category;",
        "    uint16_t     subRank;",
        "};",
        "",
        f"inline constexpr size_t kSortItemTableCount = {len(rows)};",
        "inline constexpr SortItemMeta kSortItemTable[] = {",
    ]
    for u32, code, w, h, cat, sub in rows:
        lines.append(f"    {{ 0x{u32:08X}u, {w}u, {h}u, static_cast<SortCategory>({cat}u), {sub}u }}, // {code}")
    lines.extend([
        "};",
        "",
        "} // namespace CastaliaSort",
        "",
    ])
    OUT_HEADER.write_text("\n".join(lines), encoding="utf-8")
    return OUT_HEADER


if __name__ == "__main__":
    out = generate_header()
    print(f"Generated {out} ({len(build_table())} items)")
