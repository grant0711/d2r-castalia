#!/usr/bin/env python3
"""
build_site.py
Generates the late-90s / Arreat Summit ('classic.battle.net/diablo2exp/') static website
for Castalia in /home/grant/games/d2r/docs/site/:
- Extracts all 120 HD Skill Icons (Paladin, Barbarian, Assassin, Sorceress) into img/skills/
- Extracts all 12 Stone Skill Tree Background Plates (3 per class) into img/trees/
- Extracts custom Lockbox, Key, and Preparation Elixir sprites into img/items/
- Generates index.html with authentic 1999/2000 Battle.net Compendium / Arreat Summit tables,
  sidebar navigation, interactive visual skill trees with hover tooltips, and full class guides.
"""
import base64
import html
import json
import os
import re
import struct
import zlib
from typing import Dict, List, Tuple

from mod_builder.char_manager import TEMPLATE_DIR, TIER_TEMPLATE_SLOTS
from mod_builder.common import MOD_ROOT, MOD_STRINGS, REPO_ROOT, VANILLA_ROOT, is_asset_fresh, load_config
from mod_builder.verify import _read_mod_tsv

SITE_DIR = "/home/grant/games/d2r/docs/site"
IMG_SKILLS_DIR = os.path.join(SITE_DIR, "img/skills")
IMG_TREES_DIR = os.path.join(SITE_DIR, "img/trees")
IMG_ITEMS_DIR = os.path.join(SITE_DIR, "img/items")


def _write_png_rgba(path: str, w: int, h: int, rgba_bytes: bytes) -> None:
    """Minimal pure-Python RGBA PNG writer (zero external dependencies)."""
    raw_scanlines = bytearray()
    stride = w * 4
    for y in range(h):
        raw_scanlines.append(0)  # Filter type 0 (None)
        raw_scanlines.extend(rgba_bytes[y * stride : (y + 1) * stride])

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw_scanlines), 9)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", ihdr))
        f.write(_chunk(b"IDAT", compressed))
        f.write(_chunk(b"IEND", b""))


def _downscale_2x_rgba(w: int, h: int, rgba: bytes) -> Tuple[int, int, bytes]:
    nw, nh = w // 2, h // 2
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        sy0 = (y * 2) * w * 4
        sy1 = (y * 2 + 1) * w * 4
        for x in range(nw):
            sx = (x * 2) * 4
            for c in range(4):
                v = (
                    rgba[sy0 + sx + c]
                    + rgba[sy0 + sx + 4 + c]
                    + rgba[sy1 + sx + c]
                    + rgba[sy1 + sx + 4 + c]
                ) // 4
                out[(y * nw + x) * 4 + c] = v
    return nw, nh, bytes(out)


def _extract_skill_icons_and_trees() -> Dict[Tuple[str, int], str]:
    """
    Extract cropped 94x92 skill icons for pal, bar, ass, sor and downscaled 448x584
    stone skill tree background plates (frames 0, 1, 2).
    """
    os.makedirs(IMG_SKILLS_DIR, exist_ok=True)
    os.makedirs(IMG_TREES_DIR, exist_ok=True)

    class_sprite_paths = {
        "pal": (
            os.path.join(VANILLA_ROOT, "data/hd/global/ui/spells/paladin/paskillicon.sprite"),
            os.path.join(VANILLA_ROOT, "data/hd/global/ui/spells/skill_trees/paskilltree.sprite"),
            os.path.join(REPO_ROOT, "tools/mod_builder/classes/paladin/specs"),
        ),
        "bar": (
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/barbarian/baskillicon.sprite"),
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/skill_trees/baskilltree.sprite"),
            os.path.join(REPO_ROOT, "tools/mod_builder/classes/barbarian/specs"),
        ),
        "ass": (
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/assassin/asskillicon.sprite"),
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/skill_trees/asskilltree.sprite"),
            os.path.join(REPO_ROOT, "tools/mod_builder/classes/assassin/specs"),
        ),
        "sor": (
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/sorceress/soskillicon.sprite"),
            os.path.join(MOD_ROOT, "data/hd/global/ui/spells/skill_trees/soskilltree.sprite"),
            os.path.join(REPO_ROOT, "tools/mod_builder/classes/sorceress/specs"),
        ),
    }

    bg_path = os.path.join(VANILLA_ROOT, "data/hd/global/ui/spells/skill_trees/panel_skilltreebg.sprite")
    raw_bg = None
    W_BG, H_BG = 1023, 1298
    BG_X0, BG_Y0 = 63, 15

    # Lazy-load sprite buffers only when an output PNG is missing or stale
    icon_Buffers: Dict[str, Tuple[int, int, bytes]] = {}

    def _get_icon_buf(cls: str) -> Tuple[int, int, bytes]:
        if cls not in icon_Buffers:
            icon_path = class_sprite_paths[cls][0]
            with open(icon_path, "rb") as f:
                raw_ic = f.read()
            w_ic, h_ic = struct.unpack("<II", raw_ic[8:16])
            icon_Buffers[cls] = (w_ic, h_ic, raw_ic[40:])
        return icon_Buffers[cls]

    _, sk_rows = _read_mod_tsv("skills.txt")
    _, sd_rows = _read_mod_tsv("skilldesc.txt")
    sd_by_id = {r["skilldesc"].lower(): r for r in sd_rows if r.get("skilldesc")}

    icon_rel_by_cls_cel: Dict[Tuple[str, int], str] = {}
    FW_IC, FH_IC = 132, 130
    PX0, PX1, PY0, PY1 = 19, 113, 19, 111
    CW, CH = PX1 - PX0, PY1 - PY0

    # Group skills by (cls, frame_idx) -> list of (row, col, cel) so we can stamp them onto the stone tree plate
    tree_stamps: Dict[Tuple[str, int], List[Tuple[int, int, int]]] = {}

    for r in sk_rows:
        cls = r.get("charclass", "")
        if cls not in class_sprite_paths:
            continue
        sd = sd_by_id.get(r.get("skilldesc", "").lower(), {})
        pg = sd.get("SkillPage", "")
        if pg not in ("1", "2", "3"):
            continue
        rw = int(sd.get("SkillRow") or "1")
        cl = int(sd.get("SkillColumn") or "1")
        cel = int(sd.get("IconCel") or "0")
        f_idx = 3 - int(pg)
        tree_stamps.setdefault((cls, f_idx), []).append((rw, cl, cel))

        if (cls, cel) in icon_rel_by_cls_cel:
            continue
        rel_p = f"img/skills/{cls}_{cel}.png"
        out_png = os.path.join(SITE_DIR, rel_p)
        icon_path = class_sprite_paths[cls][0]
        if not is_asset_fresh(out_png, [icon_path, __file__]):
            w_sheet, _, buf = _get_icon_buf(cls)
            cropped = bytearray(CW * CH * 4)
            for dy in range(CH):
                sy = PY0 + dy
                s_off = (sy * w_sheet + cel * FW_IC + PX0) * 4
                d_off = dy * CW * 4
                cropped[d_off : d_off + CW * 4] = buf[s_off : s_off + CW * 4]
            _write_png_rgba(out_png, CW, CH, bytes(cropped))
        icon_rel_by_cls_cel[(cls, cel)] = rel_p

    # Extract 3 stone tree frames per class, compositing:
    #   1) panel_skilltreebg.sprite (carved stone slab background)
    #   2) *skilltree.sprite (recessed stone slot boxes, connecting arrows & active top tab)
    #   3) *skillicon.sprite 132x130 icons inside each slot box
    W_T, H_T, FW_T = 2691, 1169, 897
    ROW_Y_HD = {1: 125, 2: 305, 3: 481, 4: 662, 5: 841, 6: 1017}
    COL_X_HD = {1: 109, 2: 371, 3: 631}

    for cls, (icon_path, tree_path, specs_dir) in class_sprite_paths.items():
        tree_outs = [os.path.join(IMG_TREES_DIR, f"{cls}_frame_{f_idx}.png") for f_idx in range(3)]
        if is_asset_fresh(tree_outs, [tree_path, icon_path, bg_path, specs_dir, __file__]):
            continue
        if raw_bg is None:
            with open(bg_path, "rb") as f:
                raw_bg = f.read()[40:]
        with open(tree_path, "rb") as f:
            raw_t = f.read()[40:]
        w_sheet, _, ic_buf = _get_icon_buf(cls)
        for f_idx in range(3):
            frame_rgba = bytearray(FW_T * H_T * 4)
            # Layer 1: Stone background from panel_skilltreebg.sprite
            for y in range(H_T):
                by = min(H_BG - 1, BG_Y0 + y)
                bg_off = (by * W_BG + BG_X0) * 4
                d_off = y * FW_T * 4
                frame_rgba[d_off : d_off + FW_T * 4] = raw_bg[bg_off : bg_off + FW_T * 4]
                # Ensure full opacity on background slab
                for x_i in range(3, FW_T * 4, 4):
                    frame_rgba[d_off + x_i] = 255

            # Layer 2: Alpha-blend *skilltree.sprite slot boxes & arrows over stone slab
            for y in range(H_T):
                s_off = (y * W_T + f_idx * FW_T) * 4
                d_off = y * FW_T * 4
                for x in range(FW_T):
                    si = s_off + x * 4
                    sa = raw_t[si + 3]
                    if sa > 0:
                        di = d_off + x * 4
                        inv_a = 255 - sa
                        frame_rgba[di] = (raw_t[si] * sa + frame_rgba[di] * inv_a) // 255
                        frame_rgba[di + 1] = (raw_t[si + 1] * sa + frame_rgba[di + 1] * inv_a) // 255
                        frame_rgba[di + 2] = (raw_t[si + 2] * sa + frame_rgba[di + 2] * inv_a) // 255
                        frame_rgba[di + 3] = 255

            # Layer 3: Alpha-blend each skill's 132x130 icon into its stone socket (COL_X + 10, ROW_Y + 13)
            for rw, cl, cel in tree_stamps.get((cls, f_idx), []):
                dst_x0 = COL_X_HD[cl] + 10
                dst_y0 = ROW_Y_HD[rw] + 13
                for dy in range(FH_IC):
                    ty = dst_y0 + dy
                    if not (0 <= ty < H_T):
                        continue
                    s_row_off = (dy * w_sheet + cel * FW_IC) * 4
                    d_row_off = (ty * FW_T + dst_x0) * 4
                    for dx in range(FW_IC):
                        si = s_row_off + dx * 4
                        sa = ic_buf[si + 3]
                        if sa > 0:
                            di = d_row_off + dx * 4
                            inv_a = 255 - sa
                            frame_rgba[di] = (ic_buf[si] * sa + frame_rgba[di] * inv_a) // 255
                            frame_rgba[di + 1] = (ic_buf[si + 1] * sa + frame_rgba[di + 1] * inv_a) // 255
                            frame_rgba[di + 2] = (ic_buf[si + 2] * sa + frame_rgba[di + 2] * inv_a) // 255
                            frame_rgba[di + 3] = 255

            nw, nh, small_bytes = _downscale_2x_rgba(FW_T, H_T, bytes(frame_rgba))
            _write_png_rgba(os.path.join(IMG_TREES_DIR, f"{cls}_frame_{f_idx}.png"), nw, nh, small_bytes)

    # Also extract custom misc item sprites (Lockbox, Key, Elixir)
    os.makedirs(IMG_ITEMS_DIR, exist_ok=True)
    misc_sprites = [
        ("lockbox_wood.png", "herb/herb.sprite"),
        ("lockbox_iron.png", "torch/torch.sprite"),
        ("lockbox_gold.png", "body_part/tail.sprite"),
        ("key_crude.png", "key/skeleton_key.sprite"),
        ("key_iron.png", "body_part/jawbone.sprite"),
        ("key_ornate.png", "body_part/horn.sprite"),
        ("elixir.png", "potion/elixir.sprite"),
    ]
    for out_name, sp_rel in misc_sprites:
        sp_path = os.path.join(MOD_ROOT, "data/hd/global/ui/items/misc", sp_rel)
        out_png = os.path.join(IMG_ITEMS_DIR, out_name)
        if os.path.exists(sp_path) and not is_asset_fresh(out_png, [sp_path, __file__]):
            with open(sp_path, "rb") as f:
                raw_sp = f.read()
            sw, sh = struct.unpack("<II", raw_sp[8:16])
            _write_png_rgba(out_png, sw, sh, raw_sp[40 : 40 + sw * sh * 4])

    return icon_rel_by_cls_cel


def _replace_ternary(s: str) -> str:
    while "?" in s:
        q = s.find("?")
        depth = 0
        start = 0
        for i in range(q - 1, -1, -1):
            if s[i] == ")":
                depth += 1
            elif s[i] == "(":
                if depth == 0:
                    start = i + 1
                    break
                depth -= 1
        depth = 0
        colon = -1
        for i in range(q + 1, len(s)):
            if s[i] == "(":
                depth += 1
            elif s[i] == ")":
                depth -= 1
            elif s[i] == ":" and depth == 0:
                colon = i
                break
        depth = 0
        end = len(s)
        for i in range(colon + 1, len(s)):
            if s[i] == "(":
                depth += 1
            elif s[i] == ")":
                if depth == 0:
                    end = i
                    break
                depth -= 1
        cond = s[start:q].strip()
        t_br = s[q + 1 : colon].strip()
        f_br = s[colon + 1 : end].strip()
        s = s[:start] + f"(({t_br}) if ({cond}) else ({f_br}))" + s[end:]
    return s


def _tiered_val(row: dict, base_col: str, lev_prefix: str, lvl: int) -> int:
    b = int(row.get(base_col, 0) or 0)
    d1 = int(row.get(f"{lev_prefix}1", 0) or 0)
    d2 = int(row.get(f"{lev_prefix}2", 0) or 0)
    d3 = int(row.get(f"{lev_prefix}3", 0) or 0)
    d4 = int(row.get(f"{lev_prefix}4", 0) or 0)
    d5 = int(row.get(f"{lev_prefix}5", 0) or 0)
    return (
        b
        + max(0, min(lvl, 8) - 1) * d1
        + max(0, min(lvl, 16) - 8) * d2
        + max(0, min(lvl, 22) - 16) * d3
        + max(0, min(lvl, 28) - 22) * d4
        + max(0, lvl - 28) * d5
    )


def _eval_skill_expr(sk: dict, sd: dict, miss_map: dict, expr: str, lvl: int, depth: int = 0) -> int:
    if not expr or depth > 8:
        return 0
    e = expr.strip().strip('"').strip()
    if not e:
        return 0

    def repl_sk(m):
        nm = m.group(1)
        return str(lvl) if nm.lower() == sk["skill"].lower() else "0"

    e = re.sub(r"skill\('([^']+)'\.[A-Za-z0-9_]+\)", repl_sk, e)

    def repl_ms(m):
        mn = m.group(1).lower()
        mr = miss_map.get(mn, {})
        r_expr = mr.get("Range", "0") or "0"
        base_r = _eval_skill_expr(sk, sd, miss_map, r_expr, lvl, depth + 1)
        lev_r = int(mr.get("LevRange", 0) or 0)
        return str(base_r + (lvl - 1) * lev_r)

    e = re.sub(r"miss\('([^']+)'\.[A-Za-z0-9_]+\)", repl_ms, e)

    def repl_st(m):
        st = m.group(1).lower()
        if st in ("stamina", "maxstamina", "mana", "maxmana"):
            return "256"
        return "0"

    e = re.sub(r"stat\('([^']+)'\.[A-Za-z0-9_]+\)", repl_st, e)
    e = _replace_ternary(e)

    pars = {f"par{i}": int(sk.get(f"Param{i}", 0) or 0) for i in range(1, 13)}

    def ln(a: int, b: int) -> int:
        return pars[f"par{a}"] + (lvl - 1) * pars[f"par{b}"]

    def dm(a: int, b: int) -> int:
        pa, pb = pars[f"par{a}"], pars[f"par{b}"]
        return int((110 * lvl) * (pb - pa) / (100 * (lvl + 6))) + pa

    hs = int(sk.get("HitShift", 8) or 8)
    raw_emin = _tiered_val(sk, "EMin", "EMinLev", lvl)
    raw_emax = _tiered_val(sk, "EMax", "EMaxLev", lvl)
    raw_pmin = _tiered_val(sk, "MinDam", "MinLevDam", lvl)
    raw_pmax = _tiered_val(sk, "MaxDam", "MaxLevDam", lvl)
    need_esym = any(tok in e for tok in ("enma", "exma", "enms", "exms", "m1en", "m1ex", "m1na", "m1xa", "m2en", "m2ex", "m2na", "m2xa", "m3en", "m3ex", "m3na", "m3xa"))
    need_psym = any(tok in e for tok in ("pnma", "pxma", "m1na", "m1xa", "m2na", "m2xa", "m3na", "m3xa"))
    esym = _eval_skill_expr(sk, sd, miss_map, sk.get("EDmgSymPerCalc", ""), lvl, depth + 1) if need_esym and sk.get("EDmgSymPerCalc") and depth < 4 else 0
    psym = _eval_skill_expr(sk, sd, miss_map, sk.get("DmgSymPerCalc", ""), lvl, depth + 1) if need_psym and sk.get("DmgSymPerCalc") and depth < 4 else 0
    enms = int((raw_emin << hs) * (100 + esym) / 100)
    exms = int((raw_emax << hs) * (100 + esym) / 100)
    enma = enms >> 8
    exma = exms >> 8
    pnma = int((raw_pmin << hs >> 8) * (100 + psym) / 100)
    pxma = int((raw_pmax << hs >> 8) * (100 + psym) / 100)

    d1 = int(sk.get("ELevLen1", 0) or 0)
    d2 = int(sk.get("ELevLen2", 0) or 0)
    d3 = int(sk.get("ELevLen3", 0) or 0)
    elen = int(sk.get("ELen", 0) or 0) + max(0, min(lvl, 8) - 1) * d1 + max(0, min(lvl, 16) - 8) * d2 + max(0, lvl - 16) * d3
    lsym = _eval_skill_expr(sk, sd, miss_map, sk.get("ELenSymPerCalc", ""), lvl, depth + 1) if sk.get("ELenSymPerCalc") and depth < 4 else 0
    edln = int(elen * (100 + lsym) / 100)

    m_shift = int(sk.get("manashift", 8) or 8)
    usmc = max(int(sk.get("minmana", 0) or 0) << 8, (int(sk.get("mana", 0) or 0) + (lvl - 1) * int(sk.get("lvlmana", 0) or 0)) << m_shift)

    if sk.get("ToHitCalc"):
        toht = _eval_skill_expr(sk, sd, miss_map, sk["ToHitCalc"], lvl, depth + 1) if depth < 4 else 0
    else:
        toht = int(sk.get("ToHit", 0) or 0) + (lvl - 1) * int(sk.get("LevToHit", 0) or 0)

    env = {
        "lvl": lvl,
        "blvl": lvl,
        "min": min,
        "max": max,
        "ln12": ln(1, 2),
        "ln34": ln(3, 4),
        "ln56": ln(5, 6),
        "ln78": ln(7, 8),
        "dm12": dm(1, 2),
        "dm34": dm(3, 4),
        "dm56": dm(5, 6),
        "dm78": dm(7, 8),
        "dm91": dm(9, 10),
        "usmc": usmc,
        "toht": toht,
        "enma": enma,
        "exma": exma,
        "enms": enms,
        "exms": exms,
        "edns": raw_emin << hs,
        "edxs": raw_emax << hs,
        "pnma": pnma,
        "pxma": pxma,
        "elen": elen,
        "edln": edln,
        "len": _eval_skill_expr(sk, sd, miss_map, sk.get("auralencalc", ""), lvl, depth + 1) if "len" in e and depth < 4 else 0,
        "madm": ln(3, 4),
        "math": ln(1, 2),
        "mapi": dm(7, 8),
        "manc": dm(9, 10),
    }
    env.update(pars)
    for mi in (1, 2, 3):
        mname = (sd.get(f"descmissile{mi}", "") or sk.get("srvmissilea", "")).lower()
        mr = miss_map.get(mname, {})
        mhs = int(mr.get("HitShift", 8) or 8)
        memin = _tiered_val(mr, "EMin", "MinELev", lvl) or _tiered_val(mr, "EMin", "EMinLev", lvl)
        memax = _tiered_val(mr, "EMax", "MaxELev", lvl) or _tiered_val(mr, "EMax", "EMaxLev", lvl)
        mpmin = _tiered_val(mr, "MinDamage", "MinLevDam", lvl)
        mpmax = _tiered_val(mr, "MaxDamage", "MaxLevDam", lvl)
        env[f"m{mi}en"] = int((memin << mhs >> 8) * (100 + esym) / 100)
        env[f"m{mi}ex"] = int((memax << mhs >> 8) * (100 + esym) / 100)
        env[f"m{mi}na"] = int(((memin or mpmin) << mhs) * (100 + (esym or psym)) / 100)
        env[f"m{mi}xa"] = int(((memax or mpmax) << mhs) * (100 + (esym or psym)) / 100)

    for ci in range(1, 7):
        ck = f"clc{ci}"
        if ck in e and depth < 8:
            env[ck] = _eval_skill_expr(sk, sd, miss_map, sk.get(f"calc{ci}", ""), lvl, depth + 1)

    e_py = e.replace("/", "//")
    return int(eval(e_py, {"__builtins__": {}}, env))


def _fmt_num(v: float) -> str:
    if abs(v - round(v)) < 0.05:
        return str(int(round(v)))
    return f"{v:.1f}"


def _sub_signed_placeholder(tmpl: str, v1_str: str, v20_str: str) -> str:
    m = re.search(r"([+-]?)(%\+?d)(%?)", tmpl)
    if not m:
        return f"{tmpl} {v1_str}" if v1_str == v20_str else f"{tmpl} {v1_str} -> {v20_str}"
    lead_sign, ph, pct = m.group(1), m.group(2), m.group(3)
    sign = lead_sign or ("+" if ph == "%+d" else "")

    def add_s(s: str) -> str:
        if sign == "+" and not s.startswith(("+", "-")):
            return f"+{s}{pct}"
        if sign == "-" and not s.startswith("-"):
            return f"-{s}{pct}"
        return f"{s}{pct}"

    s1 = add_s(v1_str)
    s20 = add_s(v20_str)
    rep = s1 if s1 == s20 else f"{s1} -> {s20}"
    return tmpl[: m.start()] + rep + tmpl[m.end() :]


def _render_skilldesc_line(sk: dict, sd: dict, miss_map: dict, s_map: dict, fn: str, ta: str, tb: str, ca: str, cb: str) -> str:
    def get_s(k: str) -> str:
        return s_map.get(k, s_map.get(k.capitalize(), k)) if k else ""

    s_a = get_s(ta)
    s_b = get_s(tb)
    if fn == "18":
        return s_a
    if fn == "40":
        return ""
    if fn == "76":
        v1 = _eval_skill_expr(sk, sd, miss_map, ca, 1)
        v20 = _eval_skill_expr(sk, sd, miss_map, ca, 20)
        body = s_a.replace("%%", "%").replace("%s", s_b)
        return _sub_signed_placeholder(body, str(v1), str(v20))
    if fn == "77":
        va = _eval_skill_expr(sk, sd, miss_map, ca, 1)
        vb = _eval_skill_expr(sk, sd, miss_map, cb, 1)
        body = s_a.replace("%%", "%").replace("%s", s_b)
        body = re.sub(r"%\+?d", f"+{va}" if "%+d" in body and va >= 0 else str(va), body, count=1)
        body = re.sub(r"%\+?d", str(vb), body, count=1)
        return body
    if fn == "13":
        v1 = 100 + _eval_skill_expr(sk, sd, miss_map, ca, 1)
        v20 = 100 + _eval_skill_expr(sk, sd, miss_map, ca, 20)
        return _sub_signed_placeholder(s_a.replace("%%", "%"), str(v1), str(v20))
    if fn == "36":
        n1 = _eval_skill_expr(sk, sd, miss_map, ca, 1)
        d1 = _eval_skill_expr(sk, sd, miss_map, cb, 1) or 1
        n20 = _eval_skill_expr(sk, sd, miss_map, ca, 20)
        d20 = _eval_skill_expr(sk, sd, miss_map, cb, 20) or 1
        f1 = _fmt_num(n1 / d1)
        f20 = _fmt_num(n20 / d20)
        tmpl = (s_b or s_a).replace("%%", "%")
        return _sub_signed_placeholder(tmpl, f1, f20)
    if fn == "74":
        v1 = _eval_skill_expr(sk, sd, miss_map, ca, 1)
        v20 = _eval_skill_expr(sk, sd, miss_map, ca, 20)
        if v1 == 0 and v20 == 0:
            return ""
        tmpl = s_a.replace("%%", "%")
        return _sub_signed_placeholder(tmpl, str(v1), str(v20))
    if fn == "75":
        a1 = _eval_skill_expr(sk, sd, miss_map, ca, 1)
        b1 = _eval_skill_expr(sk, sd, miss_map, cb, 1)
        a20 = _eval_skill_expr(sk, sd, miss_map, ca, 20)
        b20 = _eval_skill_expr(sk, sd, miss_map, cb, 20)
        if a1 == 0 and b1 == 0 and a20 == 0 and b20 == 0:
            return ""
        tmpl = s_a.replace("%%", "%")
        m_range = re.search(r"([+-]?)(%\+?d)-(%\+?d)(%?)", tmpl)
        if m_range:
            lead, ph1, ph2, pct = m_range.group(1), m_range.group(2), m_range.group(3), m_range.group(4)
            sign = lead or ("+" if "%+d" in (ph1, ph2) else "")
            r1 = f"{sign}{a1}-{b1}{pct}" if a1 != b1 else f"{sign}{a1}{pct}"
            r20 = f"{sign}{a20}-{b20}{pct}" if a20 != b20 else f"{sign}{a20}{pct}"
            rep = r1 if r1 == r20 else f"{r1} -> {r20}"
            return tmpl[: m_range.start()] + rep + tmpl[m_range.end() :]
        out = _sub_signed_placeholder(tmpl, str(a1), str(a20))
        out = _sub_signed_placeholder(out, str(b1), str(b20))
        return out
    return ""


def _build_skill_data_summary(sk: dict, sd: dict, miss_map: dict, s_map: dict) -> Tuple[str, str]:
    """
    Build (plain_tooltip_text, rich_html_cell) for a skill strictly from skills.txt, skilldesc.txt,
    missiles.txt, and skills.json / item-modifiers.json (zero hardcoded skill descriptions).
    """
    raw_long = s_map.get(sd.get("str long", ""), "") or s_map.get(sd.get("str short", ""), "")
    desc_lines = [ln.strip() for ln in raw_long.splitlines() if ln.strip()]
    lore_str = " — ".join(desc_lines)

    stat_lines: List[str] = []
    for prefix, mx in [("desc", 6), ("dsc2", 5)]:
        for i in range(1, mx + 1):
            fn = sd.get(f"{prefix}line{i}", "").strip()
            if not fn:
                continue
            rendered = _render_skilldesc_line(
                sk,
                sd,
                miss_map,
                s_map,
                fn,
                sd.get(f"{prefix}texta{i}", ""),
                sd.get(f"{prefix}textb{i}", ""),
                sd.get(f"{prefix}calca{i}", ""),
                sd.get(f"{prefix}calcb{i}", ""),
            )
            if rendered and rendered not in stat_lines:
                stat_lines.append(rendered)

    # Fallback if descdam=5 skill has EMin/EMax or mana in skills.txt without explicit descline rows
    if not stat_lines:
        if sk.get("EMin") and sk.get("EMax"):
            etype_names = {"fire": "Fire", "ltng": "Lightning", "cold": "Cold", "mag": "Magic", "pois": "Poison"}
            elbl = etype_names.get(sk.get("EType", ""), "Elemental")
            e1_min = _eval_skill_expr(sk, sd, miss_map, "enma", 1)
            e1_max = _eval_skill_expr(sk, sd, miss_map, "exma", 1)
            e20_min = _eval_skill_expr(sk, sd, miss_map, "enma", 20)
            e20_max = _eval_skill_expr(sk, sd, miss_map, "exma", 20)
            stat_lines.append(f"{elbl} Damage: {e1_min}-{e1_max} -> {e20_min}-{e20_max}")
        if sk.get("mana"):
            u1 = _eval_skill_expr(sk, sd, miss_map, "usmc", 1) / 256.0
            u20 = _eval_skill_expr(sk, sd, miss_map, "usmc", 20) / 256.0
            f1, f20 = _fmt_num(u1), _fmt_num(u20)
            stat_lines.append(f"Mana Cost: {f1}" if f1 == f20 else f"Mana Cost: {f1} -> {f20}")

    syn_lines: List[str] = []
    for i in range(1, 8):
        fn = sd.get(f"dsc3line{i}", "").strip()
        if not fn:
            continue
        rendered = _render_skilldesc_line(
            sk,
            sd,
            miss_map,
            s_map,
            fn,
            sd.get(f"dsc3texta{i}", ""),
            sd.get(f"dsc3textb{i}", ""),
            sd.get(f"dsc3calca{i}", ""),
            sd.get(f"dsc3calcb{i}", ""),
        )
        if rendered and rendered not in syn_lines:
            syn_lines.append(rendered)

    # Plain summary for hover tooltip attribute
    plain_parts = []
    if lore_str:
        plain_parts.append(lore_str)
    if stat_lines:
        plain_parts.append("Lvl 1 -> 20: " + " | ".join(stat_lines))
    if syn_lines:
        plain_parts.append("Synergies: " + " | ".join(syn_lines))
    plain_text = " — ".join(plain_parts)

    # Structured HTML for table cell
    html_parts = []
    if lore_str:
        html_parts.append(f'<div>{html.escape(lore_str)}</div>')
    if stat_lines:
        items = " &nbsp;&bull;&nbsp; ".join(f'<span class="d2-blue">{html.escape(s)}</span>' for s in stat_lines)
        html_parts.append(f'<div style="margin-top:3px;"><b class="d2-gold">Lvl 1 &rarr; 20:</b> {items}</div>')
    if syn_lines:
        sitems = " &nbsp;&bull;&nbsp; ".join(f'<span class="d2-green">{html.escape(s)}</span>' for s in syn_lines)
        html_parts.append(f'<div style="margin-top:2px;"><b class="d2-dim">Synergies:</b> {sitems}</div>')
    return plain_text, "".join(html_parts)


def _format_gem_or_rune_mod(code: str, param: str, mn_s: str, mx_s: str, prop_map: dict, isc_map: dict, s_map: dict) -> str:
    mn = int(mn_s or 0)
    mx = int(mx_s or 0)
    if code == "dmg-fire":
        return f"Adds {mn}–{mx} Fire Damage"
    if code == "dmg-cold":
        return f"Adds {mn}–{mx} Cold Damage"
    if code == "dmg-ltng":
        return f"Adds {mn}–{mx} Lightning Damage"
    if code == "dmg-mag":
        return f"Adds {mn}–{mx} Magic Damage"
    if code == "dmg-pois":
        frames = int(param or 75)
        tot = int(round(mn * frames / 256.0))
        secs = int(round(frames / 25.0))
        return f"+{tot} Poison Damage over {secs}s"
    if code == "dmg%":
        return f"+{mn}% Enhanced Damage"
    if code == "dmg-min":
        return f"+{mn} to Minimum Damage"
    if code == "dmg-max":
        return f"+{mn} to Maximum Damage"
    if code == "sight-att%":
        return f"+{mn} to Light Radius, +{mx}% Bonus to Attack Rating"
    if code == "sight-att":
        return f"+{mn} to Light Radius, +{mx} to Attack Rating"
    if code == "indestruct":
        return s_map.get("ModStre9s", "Indestructible")
    if code == "res-all":
        tmpl = s_map.get("strModAllResistances", "All Resistances +%d")
        return tmpl.replace("%+d", f"+{mn}").replace("%d", str(mn))

    pr = prop_map.get(code, {})
    st = pr.get("stat1", "")
    isc = isc_map.get(st, {})
    dfunc = int(isc.get("descfunc", 0) or 0)
    dval = int(isc.get("descval", 1) or 0)
    key = isc.get("descstrpos" if mn >= 0 else "descstrneg", "") or isc.get("descstrpos", "")
    txt = s_map.get(key, key).replace("%%", "%")
    if "%d" in txt or "%+d" in txt:
        v_s = f"+{mn}" if ("%+d" in txt and mn >= 0) else str(mn)
        return re.sub(r"%\+?d", v_s, txt, count=1)
    if dval == 0:
        return txt
    if dfunc in (1, 6, 12, 19):
        val_s = f"+{mn}" if mn >= 0 else str(mn)
    elif dfunc in (2, 7):
        val_s = f"{mn}%"
    elif dfunc in (3, 9):
        val_s = str(mn)
    elif dfunc in (4, 8):
        val_s = f"+{mn}%" if mn >= 0 else f"{mn}%"
    else:
        val_s = str(mn)
    if dval == 1:
        return f"{val_s} {txt}"
    return f"{txt} {val_s}"


def _build_monsters_tab_html() -> str:
    """Build the comprehensive Monsters tab (4 Core Archetypes, 11 Unique Archetypes,
    66 Curated SuperUnique Dual-Archetypes, and 5 Act Boss Apex Encounters) directly
    from archetype_balance.json and unique_archetypes.py so the guide never drifts."""
    bal_path = os.path.join(REPO_ROOT, "tools", "mod_builder", "archetype_balance.json")
    with open(bal_path, "r", encoding="utf-8") as f:
        bal = json.load(f)

    from mod_builder.unique_archetypes import ARCHETYPE_IDS, SUPERUNIQUE_ARCHETYPES

    arch_colors = {
        "Cinderborn":   "#fc4646",
        "Frostbound":   "#789cff",
        "Stormcaller":  "#ffff64",
        "Plaguebearer": "#44f044",
        "Juggernaut":   "#c8d8e8",
        "Ravager":      "#ffa800",
        "Hexweaver":    "#c080f2",
        "Blooddrinker": "#e8508a",
        "Spellbreaker": "#7cddcd",
        "Berserker":    "#ff9494",
        "Marksman":     "#94c858",
    }

    def badge(name: str) -> str:
        c = arch_colors.get(name, "#f0f0f0")
        return f'<span style="color:{c};font-weight:bold;">{html.escape(name)}</span>'

    def fmt3(arr, suffix="%", sign=True) -> str:
        parts = []
        for v in arr:
            s = f"+{v}" if (sign and v > 0) else str(v)
            parts.append(f"{s}{suffix}")
        return " / ".join(parts)

    g = bal["global"]
    m_str = fmt3(g["mastery"])
    su_hp_pct = g.get("superunique_hp_pct", 120)
    spd_cap = fmt3(g["speed_cap"])
    p_scale = g["player_scale_pct_per_extra"]
    min_scale = g["minion_scale_pct"]

    cin = bal["cinderborn"]
    fro = bal["frostbound"]
    sto = bal["stormcaller"]
    plg = bal["plaguebearer"]
    jug = bal["juggernaut"]
    rav = bal["ravager"]
    hxw = bal["hexweaver"]
    bld = bal["blooddrinker"]
    spb = bal["spellbreaker"]
    ber = bal["berserker"]
    mrk = bal["marksman"]

    def fmt_tier(delta: int) -> str:
        t = round(delta / 35)
        sign = "+" if t > 0 else ""
        unit = "Tier" if abs(t) == 1 else "Tiers"
        return f"<b>{sign}{t} {unit}</b>"

    unique_rows_spec = [
        (
            "Cinderborn", "Elemental (Fire)",
            f"{fmt_tier(cin['fire_res_delta'])} Fire Res (capped at <code>Res++</code>); mlvl-scaled Fire damage ({fmt3(g['elem_scale_pct'], '%', False)}); {m_str} Fire Mastery",
            f"<b>Fire Law (Raw Flesh):</b> {fmt_tier(cin['phys_res_delta'])} Phys Res",
            "Punish with Physical weapons, crushing blows, and melee focus-fire.",
        ),
        (
            "Frostbound", "Elemental (Cold)",
            f"{fmt_tier(fro['cold_res_delta'])} Cold Res (capped at <code>Res++</code>); {fmt_tier(fro['phys_res_delta'])} Phys Res; mlvl-scaled Cold damage + {fro['cold_length_frames']/25.0:.0f}s base Chill; {m_str} Cold Mastery",
            f"<b>Cold Law (Stilling Frost):</b> {fro['frw'][0]}% Move &amp; Attack Speed",
            "Outmaneuver its slow stride and melt it with Fire, Lightning, or Magic.",
        ),
        (
            "Stormcaller", "Elemental (Lightning)",
            f"{fmt_tier(sto['ltng_res_delta'])} Lightning Res (capped at <code>Res++</code>); {fmt3(sto['frw'])} Move &amp; Attack Speed; high-variance Lightning damage; {m_str} Lightning Mastery",
            f"<b>Lightning Law (Exposed Guard):</b> {sto['def'][0]}% Defense",
            "Low-AR melee and ranged builds land hits reliably; stack Lightning Resist.",
        ),
        (
            "Plaguebearer", "Elemental (Poison)",
            f"{fmt_tier(plg['pois_res_delta'])} Poison Res (capped at <code>Res++</code>); punishing {plg['pois_length_frames']/25.0:.0f}s Poison ({fmt3(g['pois_scale_pct'], '%', False)} rate); {m_str} Poison Mastery",
            f"<b>Poison Law (Venom's Tithe):</b> Spawns at {plg['spawn_hp_pct']}% Max Life (-{100 - plg['spawn_hp_pct']}%)",
            "Burst down its reduced health pool quickly; keep Antidotes or Poison Resist ready.",
        ),
        (
            "Juggernaut", "Heavy Physical",
            f"{fmt_tier(jug['phys_res_delta'])} Phys Res (capped at <code>Res++</code>); +{jug['def'][0]}% Defense; {fmt3(jug['ed'])} Physical ED; {fmt3(jug['cb'], '%', False)} Crushing Blow; +{jug['fhr'][0]}% FHR",
            f"<b>Heavy Plate:</b> {jug['frw'][0]}% Move Speed",
            "Kite its slow, telegraphed swings and use elemental/magic damage or Armor Break (Taunt/War Cry/Decrepify/Amp).",
        ),
        (
            "Ravager", "Fast Physical / Curse",
            f"{fmt_tier(rav['phys_res_delta'])} Phys Res; {fmt3(rav['frw'])} FRW; {fmt3(rav['ias'])} IAS; {fmt3(rav['ed'])} ED; {fmt3(rav['ar'])} AR; {rav['ow'][0]}% Open Wounds; <b>Cursed</b> (Amplify Damage on hit)",
            f"<b>Reckless Guard:</b> {rav['def'][0]}% Defense; {rav['fhr'][0]}% FHR (staggers easily)",
            "Interrupt its rush with fast counter-hits to trigger hit-recovery staggers.",
        ),
        (
            "Hexweaver", "Arcane / Curse",
            f"{fmt_tier(hxw['mag_res_delta'])} Magic Res (capped at <code>Res++</code>); {fmt3(hxw['fcr'])} FCR; Magic damage + {m_str} Magic Mastery; {fmt3(hxw['mana_drain'], '%', False)} Mana Drain; <b>16-yard Lower Resist Hex</b> (-30%/-40%/-50% all 5 resists)",
            f"<b>Fragile Caster:</b> {fmt_tier(hxw['phys_res_delta'])} Phys Res",
            "Priority target — rush and eliminate with Physical or elemental damage before its allies shred you.",
        ),
        (
            "Blooddrinker", "Sustain / Bruiser",
            f"Restores <b>{fmt3(bld['heal_pct'], '%', False)} Max HP on hit</b> ({min_scale}% on minions); {fmt3(bld['ed'])} ED; {fmt3(bld['ow'], '%', False)} Open Wounds; {fmt3(bld['ar'])} AR",
            "<b>Anti-Heal Counterplay:</b> Halted completely by <b>Poison</b>, <b>Open Wounds</b>, or <b>Prevent Monster Heal</b>",
            "Apply Poison, Open Wounds, or Prevent Monster Heal — or block/kite so it cannot connect.",
        ),
        (
            "Spellbreaker", "Anti-Caster",
            f"{fmt_tier(spb['all_elem_res_delta'])} All 5 Elemental &amp; Magic Resists (capped at <code>Res++</code>); scaling Flat Magic Damage Reduced; {fmt3(spb['ed'])} ED",
            f"<b>Weak to Steel:</b> {fmt_tier(spb['phys_res_delta'])} Phys Res",
            "The ultimate martial check — Physical attackers, mercenaries, or exploiting its natural biome weakness tear through it.",
        ),
        (
            "Berserker", "Execute / Enrage",
            f"Calm: {fmt_tier(ber['calm_phys_res_delta'])} Phys Res, {fmt3(ber['calm_ed'])} ED. Below <b>{ber['enrage_hp_pct']}% HP</b>: {fmt3(ber['rage_ed'])} ED, {fmt3(ber['rage_frw'])} FRW, {fmt3(ber['rage_ias'])} IAS/Animrate, +{ber['rage_ar'][0]}% AR",
            f"<b>Blood-Blind:</b> Drops Calm armor and shifts to {fmt_tier(ber['rage_phys_res_delta'])} Phys Res while [Enraged]",
            "Save burst skills or crowd control to finish it cleanly once it crosses 50% HP.",
        ),
        (
            "Marksman", "Ranged Volley",
            f"<b>3-Projectile Multishot</b> spread (applies to archers &amp; missile casters); {fmt3(mrk['ed'])} ED; {fmt3(mrk['ias'])} IAS/FCR; {fmt3(mrk['ar'])} AR",
            f"<b>Glass Archer:</b> {fmt_tier(mrk['phys_res_delta'])} Phys Res; {mrk['def'][0]}% Defense",
            "Sidestep perpendicular to the 3-bolt fan and close the gap onto its frail frame.",
        ),
    ]

    unique_rows_html = []
    for idx, (aname, role, boons, bust, counter) in enumerate(unique_rows_spec):
        bg = "#120e0a" if idx % 2 == 0 else "#17120c"
        unique_rows_html.append(
            f'<tr bgcolor="{bg}">'
            f'<td>{badge(aname)}<br><span style="font-size:11px;color:#9b8d7a;">{role}</span></td>'
            f'<td>{boons}</td>'
            f'<td>{bust}</td>'
            f'<td style="color:#c8baa5;">{counter}</td>'
            f'</tr>'
        )

    su_display_acts = [
        ("Act 1 — The Sightless Eye", [
            ("Corpsefire", "Den of Evil"),
            ("Bishibosh", "Cold Plains"),
            ("Bonebreak", "Crypt"),
            ("Coldcrow", "Cave Level 1"),
            ("Rakanishu", "Stony Field"),
            ("Treehead WoodFist", "Dark Wood"),
            ("Griswold", "Tristram"),
            ("The Countess", "Forgotten Tower 5"),
            ("Pitspawn Fouldog", "Jail Level 2"),
            ("The Smith", "Barracks"),
            ("Boneash", "Cathedral"),
        ]),
        ("Act 2 — The Secret of the Vizjerei", [
            ("Radament", "Sewers Level 3"),
            ("Leatherarm", "Stony Tomb 2 (Creeping Feature)"),
            ("Bloodwitch the Wild", "Halls of the Dead 3"),
            ("Beetleburst", "Far Oasis"),
            ("Coldworm the Burrower", "Maggot Lair 3"),
            ("Dark Elder", "Lost City"),
            ("Fangskin", "Claw Viper Temple 2"),
            ("Fire Eye", "Palace Cellar 3"),
            ("The Summoner", "Arcane Sanctuary"),
            ("Ancient Kaa the Soulless", "False Tal Rasha's Tomb"),
        ]),
        ("Act 3 — The Infernal Gate", [
            ("Web Mage the Burning", "Spider Cavern (Sszark)"),
            ("Witch Doctor Endugu", "Flayer Dungeon 3"),
            ("Stormtree", "Lower Kurast"),
            ("Sarina the Battlemaid", "Ruined Temple"),
            ("Icehawk Riftwing", "Kurast Sewers 1"),
            ("Ismail Vilehand", "Travincal Council"),
            ("Geleb Flamefinger", "Travincal Council"),
            ("Toorc Icefist", "Travincal Council"),
            ("Bremm Sparkfist", "Durance of Hate 3"),
            ("Wyand Voidfinger", "Durance of Hate 3"),
            ("Maffer Dragonhand", "Durance of Hate 3"),
        ]),
        ("Act 4 — The Harrowing", [
            ("The Feature Creep", "River of Flame (Hephasto)"),
            ("Grand Vizier of Chaos", "Chaos Sanctuary"),
            ("Lord De Seis", "Chaos Sanctuary"),
            ("Infector of Souls", "Chaos Sanctuary"),
        ]),
        ("Act 5 — Lord of Destruction", [
            ("Siege Boss", "Bloody Foothills (Shenk)"),
            ("Dac Farren", "Bloody Foothills"),
            ("Megaflow Rectifier", "Frigid Highlands (Eldritch)"),
            ("Eyeback Unleashed", "Frigid Highlands"),
            ("Sharp Tooth Sayer", "Frigid Highlands"),
            ("Threash Socket", "Arreat Plateau"),
            ("Bonesaw Breaker", "Glacial Trail"),
            ("Frozenstein", "Frozen River"),
            ("Snapchip Shatter", "Icy Cellar"),
            ("Pindleskin", "Nihlathak's Temple"),
            ("Nihlathak Boss", "Halls of Vaught"),
            ("Ancient Barbarian 1", "Arreat Summit (Talic)"),
            ("Ancient Barbarian 2", "Arreat Summit (Madawc)"),
            ("Ancient Barbarian 3", "Arreat Summit (Korlic)"),
            ("Baal Subject 1", "Throne Wave 1 (Colenzo)"),
            ("Baal Subject 2", "Throne Wave 2 (Achmel)"),
            ("Baal Subject 3", "Throne Wave 3 (Bartuc)"),
            ("Baal Subject 4", "Throne Wave 4 (Ventar)"),
            ("Baal Subject 5", "Throne Wave 5 (Lister)"),
        ]),
    ]

    pretty_su_names = {
        "Leatherarm": "Creeping Feature",
        "Web Mage the Burning": "Sszark the Burning",
        "The Feature Creep": "Hephasto the Armorer",
        "Siege Boss": "Shenk the Overseer",
        "Megaflow Rectifier": "Eldritch the Rectifier",
        "Threash Socket": "Thresh Socket",
        "Nihlathak Boss": "Nihlathak",
        "Ancient Barbarian 1": "Talic the Defender",
        "Ancient Barbarian 2": "Madawc the Guardian",
        "Ancient Barbarian 3": "Korlic the Protector",
        "Baal Subject 1": "Colenzo the Annihilator",
        "Baal Subject 2": "Achmel the Cursed",
        "Baal Subject 3": "Bartuc the Bloody",
        "Baal Subject 4": "Ventar the Unholy",
        "Baal Subject 5": "Lister the Tormentor",
    }

    # Load live monstats.txt + superuniques.txt to render the EXACT in-game HUD line
    # (in Fire -> Cold -> Ltng -> Pois -> Phys -> Mag order) so the website never drifts.
    import csv as _csv
    from mod_builder.common import MOD_EXCEL
    mon_excel = os.path.join(MOD_EXCEL, "monstats.txt")
    su_excel  = os.path.join(MOD_EXCEL, "superuniques.txt")
    mon_by_id: dict[str, dict] = {}
    if os.path.isfile(mon_excel):
        with open(mon_excel, "r", encoding="utf-8", errors="replace", newline="") as _f:
            for _r in _csv.DictReader(_f, delimiter="\t"):
                if _r.get("Id"):
                    mon_by_id[_r["Id"]] = _r
    su_cls_by_name: dict[str, str] = {}
    if os.path.isfile(su_excel):
        with open(su_excel, "r", encoding="utf-8", errors="replace", newline="") as _f:
            for _r in _csv.DictReader(_f, delimiter="\t"):
                if _r.get("Superunique"):
                    su_cls_by_name[_r["Superunique"]] = _r.get("Class", "")

    elem_colors = {
        "Fire": "#fc4646", "Cold": "#6998ff", "Ltng": "#ffd84d",
        "Pois": "#52d652", "Phys": "#d0dce8", "Mag":  "#c48aff",
    }
    elem_disp_order = [
        ("Fi", "Fire"), ("Co", "Cold"), ("Li", "Ltng"),
        ("Po", "Pois"), ("Dm", "Phys"), ("Ma", "Mag"),
    ]

    def _arch_step(arch: str, code: str) -> int:
        if arch == "Cinderborn":   return round(cin["fire_res_delta"] / 35) if code == "Fi" else (round(cin["phys_res_delta"] / 35) if code == "Dm" else 0)
        if arch == "Frostbound":   return round(fro["cold_res_delta"] / 35) if code == "Co" else (round(fro["phys_res_delta"] / 35) if code == "Dm" else 0)
        if arch == "Stormcaller":  return round(sto["ltng_res_delta"] / 35) if code == "Li" else 0
        if arch == "Plaguebearer": return round(plg["pois_res_delta"] / 35) if code == "Po" else 0
        if arch == "Juggernaut":   return round(jug["phys_res_delta"] / 35) if code == "Dm" else 0
        if arch == "Ravager":      return round(rav["phys_res_delta"] / 35) if code == "Dm" else 0
        if arch == "Hexweaver":    return round(hxw["mag_res_delta"] / 35) if code == "Ma" else (round(hxw["phys_res_delta"] / 35) if code == "Dm" else 0)
        if arch == "Spellbreaker": return round(spb["all_elem_res_delta"] / 35) if code != "Dm" else round(spb["phys_res_delta"] / 35)
        if arch == "Berserker":    return round(ber["calm_phys_res_delta"] / 35) if code == "Dm" else 0
        if arch == "Marksman":     return round(mrk["phys_res_delta"] / 35) if code == "Dm" else 0
        return 0

    def _render_hud_html(mid: str, pair: tuple[str, str] | None = None) -> str:
        mr = mon_by_id.get(mid, {})
        parts: list[str] = []
        if pair:
            p1, p2 = pair
            if ARCHETYPE_IDS.get(p1, 99) > ARCHETYPE_IDS.get(p2, 99):
                p1, p2 = p2, p1
            parts.append(f'{badge(p1)} <span style="color:#f0f0f0;font-weight:bold;">+</span> {badge(p2)}')
        if mr.get("demon") == "1":
            parts.append('<span style="color:#d4b886;">Demon</span>')
        elif mr.get("lUndead") == "1" or mr.get("hUndead") == "1":
            parts.append('<span style="color:#d4b886;">Undead</span>')
        weak_spans, res_spans = [], []
        for code, lbl in elem_disp_order:
            v = int(mr.get(f"Res{code}") or 0)
            st = round((v - 5) / 35) if v < 100 else 0
            if pair:
                st += _arch_step(pair[0], code) + _arch_step(pair[1], code)
            st = max(-1 if code == "Dm" else -2, min(2, st))
            col = elem_colors[lbl]
            if st == -2:   weak_spans.append(f'<b style="color:{col};">{lbl}--</b>')
            elif st == -1: weak_spans.append(f'<b style="color:{col};">{lbl}</b>')
            elif st == 1:  res_spans.append(f'<b style="color:{col};">{lbl}</b>')
            elif st == 2:  res_spans.append(f'<b style="color:{col};">{lbl}++</b>')
        if weak_spans:
            parts.append('<span style="color:#d4b886;">Weak:</span> ' + '<span style="color:#9b8d7a;">, </span>'.join(weak_spans))
        if res_spans:
            parts.append('<span style="color:#d4b886;">Res:</span> ' + '<span style="color:#9b8d7a;">, </span>'.join(res_spans))
        sep = ' <span style="color:#6b5b45;">|</span> '
        return f'<span style="font-size:12px;">{sep.join(parts)}</span>'

    su_slap_notes = {
        # Act 1
        "Corpsefire":               "Heavy armored zombie with Crushing Blow + lingering Poison hits.",
        "Bishibosh":                "Cinderborn-empowered Shaman Fireballs amplified by 16-yd Lower Resist Hex.",
        "Bonebreak":                "Fast-rushing skeleton applying Amplify Damage + Poison on swing.",
        "Coldcrow":                 "3-arrow Frostbound Multishot volley that chills and slows on contact.",
        "Rakanishu":                "Lightning-charged Fallen who snaps into Blood-Blind speed &amp; damage below 50% HP.",
        "Treehead WoodFist":        "Armored Brute anchor that trades composure for massive Enraged swings below 50% HP.",
        "Griswold":                 "Armored Crushing Blow bruiser who heals 6&ndash;10% Max HP on every unblocked hit.",
        "The Countess":             "Fast Rogue melee hits dealing heavy Fire damage while leeching life.",
        "Pitspawn Fouldog":         "Fast rushing Tainted spitting Stormcaller-empowered Lightning balls + Amplify Damage on hit.",
        "The Smith":                "Fire-forged hammer brute &mdash; blazing melee blows that erupt into Enraged frenzy below 50% HP.",
        "Boneash":                  "3-bolt Plaguebearer Poison Mage volley boosted by Poison Mastery.",
        # Act 2
        "Radament":                 "Poison breath &amp; Skeleton raiser whose Lower Resist Hex shreds player Poison Res.",
        "Leatherarm":               "Slow, tanky Mummy wall delivering chilling Crushing Blow melee hits.",
        "Bloodwitch the Wild":      "Fast Huntress claws leeching Max HP, then exploding into Enraged frenzy below 50% HP.",
        "Beetleburst":              "Lightning Scarab discharges behind an anti-caster Spellbreaker shell.",
        "Coldworm the Burrower":    "Armored Maggot Queen stacking Cold Chill + heavy Poison pressure.",
        "Dark Elder":               "Fast Zombie packing dual Lightning + Poison melee strikes.",
        "Fangskin":                 "Lightning-charged Serpent Charge rush with Amplify Damage on hit.",
        "Fire Eye":                 "Fast Sand Raider rush combining Fire-enchanted slashes with Amplify Damage.",
        "The Summoner":             "Frostbound-empowered Glacial Spike &amp; Frost Nova amplified by Lower Resist Hex.",
        "Ancient Kaa the Soulless": "Fast Cursed Ravager skeleton pack proccing Amplify Damage while Kaa fires Magic-Mastery Unholy Bolts under Lower Resist Hex.",
        # Act 3
        "Web Mage the Burning":     "Blazing, venomous Giant Spider stacking dual Fire + Poison melee pressure.",
        "Witch Doctor Endugu":      "Cinderborn-empowered Fetish Inferno streams behind an anti-caster Spellbreaker shell.",
        "Stormtree":                "Frenzy Thorn Hulk delivering Lightning-charged blows that ramp wildly below 50% HP.",
        "Sarina the Battlemaid":    "High-speed Rogue rush stacking Amplify Damage + Max HP leech on hit.",
        "Icehawk Riftwing":         "Swooping Fiend dealing dual Cold Chill + Lightning strikes.",
        "Ismail Vilehand":          "Fast Council bruiser stacking Amplify Damage AND Lower Resist Hex simultaneously.",
        "Geleb Flamefinger":        "Cinderborn-empowered Hydras paired with fast Stormcaller Lightning strikes.",
        "Toorc Icefist":            "Chilling Council bruiser behind an anti-caster Spellbreaker wall.",
        "Bremm Sparkfist":          "Lightning-charged Council pressure amplified by 16-yd Lower Resist Hex.",
        "Wyand Voidfinger":         "Fast Council rush applying Amplify Damage behind Spellbreaker resists.",
        "Maffer Dragonhand":        "Lower Resist Hex Council caster who erupts into Enraged melee below 50% HP.",
        # Act 4
        "The Feature Creep":        "Hellforge Overlord packing Fire-forged Crushing Blows and heavy Physical armor.",
        "Grand Vizier of Chaos":    "3-bolt Mana-Burn Finger Mage volley paired with 16-yd Lower Resist Hex.",
        "Lord De Seis":             "Oblivion Knight missile &amp; curse pressure behind Spellbreaker resists + Lower Resist.",
        "Infector of Souls":        "Fast Venom Lord rush pairing Cinderborn Inferno &amp; Fire melee with Amplify Damage.",
        # Act 5
        "Siege Boss":               "Armored Overseer commander with Crushing Blow who erupts into Enraged swings below 50% HP.",
        "Dac Farren":               "Teleporting Imp firing Fire &amp; Cold-infused bolts.",
        "Megaflow Rectifier":       "Fast Enslaved rush applying Amplify Damage behind anti-caster Spellbreaker resists.",
        "Eyeback Unleashed":        "Highest single-target melee DPS in Hell &mdash; Enraged Death Mauler + Amplify Damage.",
        "Sharp Tooth Sayer":        "Anti-caster Overseer who leeches Max HP whenever his melee swings connect.",
        "Threash Socket":           "Chilling Siege Beast Charge &amp; Stomp applying Amplify Damage on hit.",
        "Bonesaw Breaker":          "Charging Reanimated Barbarian behind Spellbreaker resists who enrages below 50% HP.",
        "Frozenstein":              "Chilling armored Yeti anchor with heavy Crushing Blow slams.",
        "Snapchip Shatter":         "Frozen Horror Arctic Blast &amp; Chill paired with Max HP leech on hit.",
        "Pindleskin":               "Lethal Reanimated Charge stacking Juggernaut Crushing Blow + Ravager Amplify Damage.",
        "Nihlathak Boss":           "Corpse Explosion &amp; Lower Resist Hex behind Spellbreaker resists (weak to Steel!).",
        "Ancient Barbarian 1":      "Fire-forged Whirlwind tank with Crushing Blow and heavy Physical armor.",
        "Ancient Barbarian 2":      "3-axe chilling Double Throw Marksman volley.",
        "Ancient Barbarian 3":      "Lightning-charged Leap Attack bruiser who drops guard and enrages below 50% HP.",
        "Baal Subject 1":           "Cinderborn Fallen Shaman lobbing Fireballs while resurrecting fast Cursed Ravager Warped Ones.",
        "Baal Subject 2":           "Poison &amp; Magic Unraveler artillery amplified by Lower Resist Hex.",
        "Baal Subject 3":           "Cinderborn-empowered Council Hydras who snaps into Enraged melee below 50% HP.",
        "Baal Subject 4":           "Venom Lord melee &amp; Poison wall behind anti-caster Spellbreaker resists.",
        "Baal Subject 5":           "Armored Minion of Destruction Smite/Crushing Blow anchor that enrages below 50% HP.",
    }

    su_sections_html = []
    for act_title, entries in su_display_acts:
        rows_h = []
        for idx, (su_key, zone) in enumerate(entries):
            a1, a2 = SUPERUNIQUE_ARCHETYPES.get(su_key, ("Juggernaut", "Ravager"))
            bg = "#120e0a" if idx % 2 == 0 else "#17120c"
            pretty_name = pretty_su_names.get(su_key, su_key)
            cls_id = su_cls_by_name.get(su_key, "")
            hud_html = _render_hud_html(cls_id, (a1, a2))
            slap = su_slap_notes.get(su_key, "")
            rows_h.append(
                f'<tr bgcolor="{bg}">'
                f'<td><b class="d2-bright-gold">{html.escape(pretty_name)}</b><br><span style="font-size:11px;color:#9b8d7a;">{html.escape(zone)}</span></td>'
                f'<td>{hud_html}</td>'
                f'<td style="font-size:12px;color:#c8baa5;">{slap}</td>'
                f'</tr>'
            )
        su_sections_html.append(
            f'<tr bgcolor="#261e14"><th colspan="3" align="left" class="table-banner">{act_title}</th></tr>'
            + "".join(rows_h)
        )

    act_bosses = [
        (
            "Act I &mdash; Andariel, Maiden of Anguish",
            "Catacombs Level 4",
            "andariel",
            ("Plaguebearer", "Ravager"),
            "High-tempo poison &amp; melee hunter with sweeping Venom Spray volleys and punishing physical claws. Fire vulnerability rewards Fire casters and Ruby-socketed weapons.",
            "Venomous Frenzy (&lt;50% HP, P1&ndash;P8): accelerates pursuit and attack cadence while leaving lingering poison ground hazards that force constant repositioning.",
        ),
        (
            "Act II &mdash; Duriel, Lord of Pain",
            "Tal Rasha's Chamber",
            "duriel",
            ("Frostbound", "Juggernaut"),
            "Crushing armored juggernaut inside a claustrophobic arena &mdash; Holy Freeze aura, heavy Smite/Charge slams, and high Physical + Cold durability.",
            "Permafrost Rampage (&lt;50% HP, P1&ndash;P8): widens Holy Freeze pressure and triggers radial Frost Novas on Charge/Smite impacts.",
        ),
        (
            "Act III &mdash; Mephisto, Lord of Hatred",
            "Durance of Hate Level 3",
            "mephisto",
            ("Frostbound", "Stormcaller"),
            "Arcane storm caster combining high-variance Lightning bolts, piercing Skull Missiles, Blizzard zones, and Frost Nova bursts.",
            "Hatred's Tempest (&lt;50% HP, P1&ndash;P8): expands PrimeBolt fans, adds splitting skull sparks, and widens Frost Nova coverage.",
        ),
        (
            "Act IV &mdash; Diablo, Lord of Terror",
            "The Chaos Sanctuary",
            "diablo",
            ("Cinderborn", "Stormcaller"),
            "The classic Sanctuary apex duel &mdash; Red Lightning Hose, expanding Fire Nova rings, Firestorm lanes, Cold Touch, and Bone Prisons.",
            "Cataclysm of Terror (&lt;50% HP, P1&ndash;P8): faster pursuit, lingering ember bursts along Firestorm trails, and extended Firewall lanes.",
        ),
        (
            "Act V &mdash; Baal, Lord of Destruction",
            "The Worldstone Chamber",
            "baalcrab",
            ("Hexweaver", "Spellbreaker"),
            "Endgame reality-warper wielding Hoarfrost Wedge knockback waves, Mana Rift drain, Festering Appendages, teleportation, and Decrepify/Blood Mana pressure.",
            "Destruction Unbound (&lt;50% HP, P1&ndash;P8): unleashes secondary radial Nova sparks, wider Hoarfrost Wedges, and heavier Mana Rift / tentacle pressure.",
        ),
    ]

    boss_cards_html = []
    for btitle, bzone, bmid, (ba1, ba2), bkit, bphase2 in act_bosses:
        if ARCHETYPE_IDS.get(ba1, 99) > ARCHETYPE_IDS.get(ba2, 99):
            ba1, ba2 = ba2, ba1
        boss_hud = _render_hud_html(bmid, None)
        boss_cards_html.append(
            f'<div style="border:1px solid #5c4b32;background:#14100b;padding:12px 16px;margin:0 0 10px 0;">'
            f'  <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;border-bottom:1px solid #3a2e1f;padding-bottom:6px;margin-bottom:8px;">'
            f'    <span style="font-size:15px;font-weight:bold;color:#f5e1a4;">{btitle}</span>'
            f'    <span style="font-size:12px;color:#b8aa96;">{bzone} &nbsp;|&nbsp; Apex Pair: {badge(ba1)} <span style="color:#f0f0f0;font-weight:bold;">+</span> {badge(ba2)}</span>'
            f'  </div>'
            f'  <div style="margin:0 0 6px 0;"><b class="d2-dim" style="font-size:11.5px;">In-Game HUD:</b> &nbsp;{boss_hud}</div>'
            f'  <p style="margin:0 0 6px 0;font-size:13px;line-height:1.55;color:#d8cbb8;"><b class="d2-gold">Signature Kit:</b> {bkit}</p>'
            f'  <p style="margin:0;font-size:13px;line-height:1.55;color:#d8cbb8;"><b style="color:#fc4646;">Phase 2 Enrage:</b> {bphase2}</p>'
            f'</div>'
        )

    return f"""
    <!-- TAB: MONSTERS & ENCOUNTER ARCHITECTURE -->
    <div class="tab-panel" id="tab-monsters">
    <a name="monsters"></a>
    <a name="monsters-core"></a>

    <!-- HERO CALLOUT: READ THE BADGE, PICK YOUR TOOL -->
    <div style="border:2px solid #8a6d3b;background:linear-gradient(180deg,#1c150c 0%,#120e09 100%);padding:14px 18px;margin:4px 0 16px 0;">
      <div style="margin-bottom:8px;">
        <div style="font-size:15px;font-weight:bold;color:#f5e1a4;letter-spacing:0.4px;">READ THE BADGE, PICK YOUR TOOL &mdash; ZERO SPREADSHEET MATH</div>
        <div style="font-size:11.5px;color:#a8e6a1;font-weight:bold;letter-spacing:0.3px;margin-top:2px;">ALL YOU NEED TO PLAY &bull; EVERYTHING BELOW IS OPTIONAL REFERENCE</div>
      </div>
      <p style="margin:0 0 10px 0;font-size:13px;line-height:1.6;color:#dfd4c3;">
        You do <b>not</b> need to memorize this page to play Castalia. Vanilla Diablo II hid monster resistances behind arbitrary numbers, stacking <code>-Enemy Res</code> gear, Sunder charms, and opaque <code>1/5th</code> immunity-breaking math. Castalia replaces all of that with a single <b>5-tier live HUD grammar</b> where <b>what you see over a monster's head is the whole tactical puzzle</b>:
      </p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:10px;">
        <div style="border:1px solid #4a3c28;background:#14100b;padding:9px 12px;font-size:12.5px;line-height:1.55;color:#d8cbb8;">
          <b class="d2-bright-gold">1. Five Clean Tiers, Always Visible</b><br>
          Every monster sits on a strict <b>&plusmn;35% / &plusmn;70%</b> ladder around the <code>5% N / 15% NM / 25% H</code> baseline:
          <code>Weak: X--</code> &rarr; <code>Weak: X</code> &rarr; <i>Neutral</i> &rarr; <code>Res: X</code> &rarr; <code>Res: X++</code> (<b>95%</b> Hell cap &mdash; exact parity with the player max-res cap).
        </div>
        <div style="border:1px solid #4a3c28;background:#14100b;padding:9px 12px;font-size:12.5px;line-height:1.55;color:#d8cbb8;">
          <b style="color:#fc4646;">2. Honest Elemental Badges (Zero Pierce)</b><br>
          Players cannot shred elemental resistances. If a monster wears <code>Res: Fire++</code>, you don't try to out-math it &mdash; you pivot to your second element, rely on your mercenary, or coordinate with your party.
        </div>
        <div style="border:1px solid #4a3c28;background:#14100b;padding:9px 12px;font-size:12.5px;line-height:1.55;color:#d8cbb8;">
          <b style="color:#c8d8e8;">3. Physical &ldquo;Armor Break&rdquo; (Stops at Neutral)</b><br>
          <code>Taunt</code>, <code>War Cry</code> &amp; <code>Decrepify</code> (<b>1-Tier Break</b>) and <code>Wither Armor</code> (<b>2-Tier Break</b>) pop <code>Res: Phys</code> / <code>Res: Phys++</code> right off the live HUD, stopping cleanly at Neutral &mdash; breaking armor walls without manufacturing artificial DPS multipliers on unarmored enemies.
        </div>
      </div>
      <div style="font-size:12.5px;color:#b8aa96;border-top:1px solid #3a2e1f;padding-top:7px;">
        <b class="d2-gold">That's it &mdash; you're ready to play:</b> See <code>Weak:</code> &rarr; <i>exploit it</i>. &nbsp;&bull;&nbsp; See <code>Res: Elem++</code> &rarr; <i>pivot elements or party</i>. &nbsp;&bull;&nbsp; See <code>Res: Phys</code> / <code>Phys++</code> &rarr; <i>pop it with Armor Break</i>. &nbsp;<span style="color:#9b8d7a;"><i>(Keep scrolling only if you're curious about the archetypes, SuperUniques, biomes, and design philosophy under the hood.)</i></span>
      </div>
    </div>

    <!-- 1. THE 4 CORE MONSTER ARCHETYPES & RESISTANCE GRID -->
    <div class="section-block">
      <div class="section-title-bar">
        <h2>1. THE 4 CORE MONSTER ARCHETYPES &amp; RESISTANCE GRID</h2>
        <div class="section-sub">Readable tactical silhouettes, diegetic equipment drops, and a strict &plusmn;35% / &plusmn;70% elemental grid</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:10px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.6;color:#d8cbb8;">
        Castalia rebuilds Sanctuary's monster progression on one coherent axis from <b>Normal Packs &rarr; Random Uniques &rarr; SuperUniques &rarr; Act Bosses</b>. Zone rosters stay <b>100% identical across Normal, Nightmare, and Hell</b> (zero chaotic Act 5 guest-monster soup), density stays at or below vanilla to preserve clear tactical space, and every monster's resistances obey a strict <b>&plusmn;35% / &plusmn;70% two-step grid</b> on top of the <code>5% / 15% / 25%</code> N/NM/H baseline (peaking at <b>95%</b> in Hell &mdash; exact parity with the player <code>+Max Res</code> cap, zero accidental elemental immunities; only incorporeal <i>Wraiths</i> and <i>Swarms</i> carry <code>Immune: Phys</code>).
      </div>
      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">
        <tr bgcolor="#261e14">
          <th colspan="5" align="left" class="table-banner">THE 4 CORE MONSTER ARCHETYPES (NORMAL BASELINE)</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="16%" align="left">Archetype</th>
          <th width="14%">Pack Size</th>
          <th width="20%">Combat Profile</th>
          <th width="24%" align="left">Battlefield Role</th>
          <th width="26%" align="left">Diegetic Gear Drop Bias (50% Slot)</th>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Heavy Brutes</b><br><span style="font-size:11px;color:#9b8d7a;">Yetis, Blunderbores, Thorn Hulks, Siege Beasts</span></td>
          <td align="center">1&ndash;2</td>
          <td align="center">3.40&times; HP &bull; 1.70&times; Dmg<br>10% Crit &bull; Slow</td>
          <td>High-health frontline anchors with crushing, telegraphed blows that punish standing still.</td>
          <td><b>2H Weapons, Heavy/Med Plate, Heavy Shields &amp; Helms</b> (2.5&times; gear rate/kill to match small pack size).</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">Elite Infantry</b><br><span style="font-size:11px;color:#9b8d7a;">Goatmen, Rogues, Skeletons, Doom Knights</span></td>
          <td align="center">2&ndash;4</td>
          <td align="center">2.50&times; HP &bull; 1.45&times; Dmg<br>8% Crit &bull; Balanced</td>
          <td>Disciplined skirmishers, archers, and shield-bearers forming the backbone of every Act.</td>
          <td><b>1H Axes/Maces/Swords, Shields, Helms, Light/Med Armor.</b></td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Arcane Casters</b><br><span style="font-size:11px;color:#9b8d7a;">Shamans, Skel Mages, Unravelers, Gloams, Witches</span></td>
          <td align="center">2&ndash;3</td>
          <td align="center">2.15&times; HP &bull; 1.50&times; Dmg<br>+2&ndash;5 SkLvl &bull; Ranged</td>
          <td>Elemental artillery, raisers, and curse-weavers that reward flanking and target priority.</td>
          <td><b>Staves, Wands, Scepters, Orbs, Circlets, Heads, Pelts &amp; Light Robes</b> (1.4&times; gear rate/kill).</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">Swarmers</b><br><span style="font-size:11px;color:#9b8d7a;">Fallen, Fetishes, Leapers, Scarabs, Flayers</span></td>
          <td align="center">4&ndash;5</td>
          <td align="center">1.30&times; HP &bull; 1.20&times; Dmg<br>Fast (+2 Vel)</td>
          <td>Fast flanking pockets separated by readable breathing room &mdash; rewards cleave and AoE.</td>
          <td><b>Light Armor, Gloves, Boots, Belts, Daggers, Javelins, Claws &amp; Bows.</b></td>
        </tr>
      </table>
    </div>

    <!-- 2. THE 11 RANDOM UNIQUE ARCHETYPES -->
    <a name="monsters-uniques"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>2. THE 11 RANDOM UNIQUE ARCHETYPES</h2>
        <div class="section-sub">One clean, color-coded tactical archetype per Random Unique (P1&ndash;P8) &mdash; zero 5-keyword affix walls</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:10px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.6;color:#d8cbb8;">
        Every Random Unique rolls <b>1 of 11 semantic archetypes</b> from its monster family's diegetic pool (e.g., Skeletons never roll <i>Blooddrinker</i>; only missile-firing families roll <i>Marksman</i>), rendered on a single unified HUD line below the health bar with its exact live resistances and weaknesses. Values below scale across <b>Normal / Nightmare / Hell</b> (plus <b>+{p_scale}% per extra player</b> in both Co-Op and offline <code>/players N</code>), and the HUD updates <b>live in real time</b> whenever Armor Break (<i>Wither Armor</i> = 2 Tiers; <i>Decrepify / Taunt / War Cry</i> = 1 Tier, stopping cleanly at Neutral) or Enrage shifts a monster's tier.<br>
        <b class="d2-gold">Minion Inheritance:</b> A Unique's pack minions inherit a <b>{min_scale}% echo</b> of their leader's scaling boons, <b>1-step toned-down major resistances</b> (<code>+3 &rarr; +2</code>, <code>+2 &rarr; +1</code>) while preserving <code>+1</code> resists and full archetype busts so the same counterplay applies to the whole pack, plus <b>Ravager Cursed (Amplify Damage)</b> on hit (displayed as <code>&lt;Archetype&gt; minion</code>, retained even after their leader falls), while skipping leader-only auras, Crushing Blow, Open Wounds, and Multishot.
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin:10px 0 14px 0;">
        <div style="border:1px solid #5a4628;background:#0e0b08;padding:6px;border-radius:3px;">
          <img src="img/hud_unique_berserker.jpg" alt="Random Unique HUD — Sharp Brow the Impaler (Berserker)" style="width:100%;height:auto;display:block;border-radius:2px;">
          <div style="font-size:11.5px;color:#b8aa96;padding:6px 4px 2px 4px;text-align:center;">
            <b style="color:#ff8c38;">Random Unique HUD</b> &mdash; <i>Sharp Brow the Impaler</i> (<code>Berserker | Weak: Cold | Res: Fire</code>)
          </div>
        </div>
        <div style="border:1px solid #5a4628;background:#0e0b08;padding:6px;border-radius:3px;">
          <img src="img/hud_superunique_eldritch.jpg" alt="SuperUnique Dual-Archetype HUD — Eldritch the Rectifier (Ravager + Cinderborn)" style="width:100%;height:auto;display:block;border-radius:2px;">
          <div style="font-size:11.5px;color:#b8aa96;padding:6px 4px 2px 4px;text-align:center;">
            <b style="color:#fc4646;">SuperUnique Dual-Archetype HUD</b> &mdash; <i>Eldritch the Rectifier</i> (<code>Ravager + Cinderborn | Weak: Phys, Pois | Res: Fire, Cold</code>)
          </div>
        </div>
      </div>
      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">
        <tr bgcolor="#261e14">
          <th colspan="4" align="left" class="table-banner">THE 11 CANONICAL UNIQUE ARCHETYPES (NORMAL / NIGHTMARE / HELL)</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="16%" align="left">Archetype</th>
          <th width="34%" align="left">Boons (N / NM / H)</th>
          <th width="26%" align="left">Bust (Counterplay Law)</th>
          <th width="24%" align="left">How to Beat It</th>
        </tr>
        {"".join(unique_rows_html)}
      </table>
    </div>

    <!-- 3. SUPERUNIQUE DUAL-ARCHETYPES -->
    <a name="monsters-superuniques"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>3. SUPERUNIQUE DUAL-ARCHETYPES (ACTS I&ndash;V)</h2>
        <div class="section-sub">Named Sanctuary champions combine 2 hand-curated archetypes transparently on the same grammar</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:10px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.6;color:#d8cbb8;">
        Every SuperUnique stacks <b>2 curated archetypes</b> in canonical priority order with <b>+{su_hp_pct - 100}% Max HP</b>, uncapped combined Enhanced Damage, transparent boons, busts, and clamped 5-level resistances &mdash; for example, <i>Hephasto the Armorer</i> (<b>Cinderborn + Juggernaut</b>) combines Juggernaut's <code>+3 Tiers</code> Physical armor with Cinderborn's <code>-1 Tier</code> Fire Law for a clean <code>Res: Fire++, Phys++</code> forge brute. Guardrails cap combined Speed at <code>{spd_cap}</code>, Physical weakness at <code>-1 Tier</code> (<code>Weak: Phys</code>), and all Resistances at <code>Res++</code> (<code>75% / 85% / 95%</code>) &mdash; clamped <i>before</i> Armor Break so debuffs always strip cleanly.
      </div>
      <table width="100%" border="1" cellpadding="4" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="22%" align="left">SuperUnique &amp; Zone</th>
          <th width="42%" align="left">Exact In-Game HUD</th>
          <th width="36%" align="left">Signature Threat (What Slaps)</th>
        </tr>
        {"".join(su_sections_html)}
      </table>
    </div>

    <!-- 4. THE 5 ACT BOSSES -->
    <a name="monsters-bosses"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>4. THE 5 ACT BOSSES &mdash; APEX ENCOUNTERS <span style="font-size:11px;color:#c8a868;font-weight:normal;margin-left:6px;">(Act Boss Rework Next Up)</span></h2>
        <div class="section-sub">Dual-Archetype apex kits with &lt;50% HP Phase 2 Enrages scaling smoothly from Solo P1 to Co-Op P8</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:10px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.6;color:#d8cbb8;">
        Act Bosses sit at the summit of Castalia's encounter ladder: each combines a signature <b>Dual-Archetype</b> identity with a bespoke multi-skill kit and a <b>Phase 2 Enrage below 50% HP</b> that is active from <b>Solo P1 through Co-Op P8</b>, starting at a fair, readable solo baseline and escalating smoothly with every teammate in the chamber.
      </div>
      {"".join(boss_cards_html)}
    </div>

    <!-- 5. TACTICAL ENCOUNTER PACING, SAWTOOTH CURVE & DIEGETIC DROPS -->
    <a name="monsters-pacing"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>5. TACTICAL ENCOUNTER PACING, SAWTOOTH CURVE &amp; DIEGETIC DROPS</h2>
        <div class="section-sub">How difficulty scales through scenario structure, pack geometry, and player adaptation</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.65;color:#d8cbb8;">
        Rather than scaling endgame strictly through higher monster density, larger health pools, and faster damage numbers, Castalia explores a complementary approach: difficulty rises by <b>changing the tactical structure of the room in front of you</b>, inviting you to adapt your <i>actions</i>, positioning, and toolkit from zone to zone.
      </div>
      <table width="100%" border="1" cellpadding="10" cellspacing="0" bordercolor="#4a3c28" class="arreat-table">
        <tr>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">Scenario Variety Over Raw Density</h3>
            <p style="margin-top:0;">Castalia keeps overall density at or below vanilla so every encounter has readable geometry, then intentionally contrasts <b>pack size, formation, and composition</b> across zones:</p>
            <ul style="margin:0 0 8px 0;padding-left:18px;font-size:12.5px;line-height:1.6;color:#d8cbb8;">
              <li><b>Swarm &amp; Skirmisher Zones</b> (larger, agile packs): reward <b>AoE clearing</b>, corridor kiting, and clean resource tempo.</li>
              <li><b>Heavy Brute &amp; Escort Zones</b> (sparse 1&ndash;2 elite anchors backed by casters): reward <b>single-target burst</b>, <b>Crowd Control</b>, <b>Armor Break</b>, and careful target priority.</li>
              <li><b>Deliberate 5-Act Resistance Checks</b>: each Act tests different elemental and physical resistances, rewarding players who pivot stances, lean on mercenaries, or coordinate party elements instead of one-button brute force.</li>
            </ul>
          </td>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">Sawtooth Pacing &amp; Quantitative Difficulty Index</h3>
            <p style="margin-top:0;">Rather than a flat, exhausting treadmill, Castalia paces the journey on a deliberate <b>Sawtooth Curve</b>: each Act climbs steadily toward a tense Act Boss climax, then eases slightly at the start of the next Act or Difficulty so your hard-won gear upgrades and skill choices <i>visibly pay off</i> before the next ascent. Every release is quantitatively audited against our <b>Difficulty Index across all 133 zones in Normal, Nightmare, and Hell</b>.</p>

            <h3 class="d2-bright-gold">Diegetic Treasure Classes (Hunt the Silhouette)</h3>
            <p style="margin-bottom:0;">Monster drop tables mirror what each archetype actually fights with (<b>50% archetype-matched slot bias</b>: Brutes drop Heavy 2H &amp; Plate, Casters drop Staves/Orbs/Wands/Circlets, Skirmishers drop Light Armor/Bows/Javelins) and unlock <b>field-exclusive apex affixes</b> (such as <code>267&ndash;399%</code> Cruel weapons). Choosing <i>which</i> dangerous zones to clear directly fuels the gear you need for the next check.</p>
          </td>
        </tr>
      </table>

      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table" style="margin-top:12px;">
        <tr bgcolor="#261e14">
          <th colspan="4" align="left" class="table-banner">THE 5-ACT BIOME REWORK &mdash; ELEMENTAL METAS &amp; HONEST CHECKS</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="20%" align="left">Act &amp; Biome</th>
          <th width="24%" align="left">Dominant Elements (&ldquo;King&rdquo;)</th>
          <th width="12%">Neutral %</th>
          <th width="44%" align="left">Honest Checks (Tactical Counters)</th>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Act I</b><br><span style="font-size:11px;color:#9b8d7a;">Moor &amp; Monastery</span></td>
          <td><b style="color:#c8d8e8;">Physical</b> <span style="color:#9b8d7a;">(15%)</span> &amp; <b style="color:#fc4646;">Fire</b> <span style="color:#9b8d7a;">(12%)</span><br><span style="font-size:11px;color:#9b8d7a;">Welcoming onboarding Act</span></td>
          <td align="center"><b>43%</b></td>
          <td>Ghosts (<code>Immune: Phys</code>, indoor), Brutes (<code>Res: Phys</code>), Fallen Shamans (<code>Fire</code>), Undead (<code>Pois</code>, 27%).</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">Act II</b><br><span style="font-size:11px;color:#9b8d7a;">Desert &amp; Tombs</span></td>
          <td><b style="color:#6998ff;">Cold</b> <span style="color:#9b8d7a;">(20% Weak)</span> &amp; <b style="color:#c8d8e8;">Phys</b> <span style="color:#9b8d7a;">(17%)</span><br><span style="font-size:11px;color:#9b8d7a;">Scarabs, Huntresses, Slingers</span></td>
          <td align="center"><b>16%</b></td>
          <td>Claw Vipers (<code>Res: Cold++</code>), Blunderbores (<code>Phys</code>), Scarabs (<code>Res: Ltng++</code>, 20%), Unravelers (<code>Res: Mag++</code>, 15%).</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Act III</b><br><span style="font-size:11px;color:#9b8d7a;">Jungle &amp; Kurast</span></td>
          <td><b style="color:#ffd84d;">Lightning</b> <span style="color:#9b8d7a;">(19%)</span> &amp; <b style="color:#c8d8e8;">Phys</b> <span style="color:#9b8d7a;">(18%)</span><br><span style="font-size:11px;color:#9b8d7a;">Zakarum, Hulks, Fiends, Swamp Dwellers</span></td>
          <td align="center"><b>16%</b></td>
          <td>Gloams &amp; Scarabs (<code>Res: Ltng++</code>), Gloombats &amp; Fiends (<code>Res: Ltng</code>, 14%), Zakarum &amp; Unravelers (<code>Res/Res++ Mag</code>, 12%).</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">Act IV</b><br><span style="font-size:11px;color:#9b8d7a;">Hell &amp; Chaos</span></td>
          <td><b style="color:#6998ff;">Cold</b> <span style="color:#9b8d7a;">(29%)</span> &amp; <b style="color:#c48aff;">Magic</b> <span style="color:#9b8d7a;">(29%)</span><br><span style="font-size:11px;color:#9b8d7a;">0% Fire Weak</span></td>
          <td align="center"><b>21%</b></td>
          <td>Oblivion Knights (<code>Res: Cold++</code>), Venom Lords &amp; Doom Knights (<code>Fire</code>, 21%), Burning Souls (<code>Ltng</code>, 29%), Urdars (<code>Phys</code>, 29%).</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Act V</b><br><span style="font-size:11px;color:#9b8d7a;">Mount Arreat</span></td>
          <td><b style="color:#fc4646;">Fire</b> <span style="color:#9b8d7a;">(29%)</span>, <b style="color:#c48aff;">Magic</b> <span style="color:#9b8d7a;">(21%)</span>, <b style="color:#c8d8e8;">Phys</b> <span style="color:#9b8d7a;">(16%)</span><br><span style="font-size:11px;color:#9b8d7a;">Into a 28% Cold Wall</span></td>
          <td align="center"><b>12%</b></td>
          <td>Overseers &amp; Ancients (<code>Fire</code>), WSK Witches (<code>Res: Mag</code>), Blood Lords (<code>Res: Phys++</code>) &amp; Siege Beasts (<code>Res: Phys</code>).</td>
        </tr>
      </table>
    </div>

    <!-- APPENDIX: INFORMATIONAL COMPLEXITY & CORE PRINCIPLES -->
    <a name="monsters-appendix"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>APPENDIX &mdash; INFORMATIONAL COMPLEXITY &amp; CORE DESIGN PRINCIPLES</h2>
        <div class="section-sub">Why 11 canonical archetypes (1&times; Unique, 2&times; SuperUnique) replace vanilla's 13-affix combinatorial explosion</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 14px;margin:8px 0 12px 0;font-size:13px;line-height:1.65;color:#d8cbb8;">
        <p style="margin-top:0;">
          In vanilla <i>Diablo II</i>, difficulty scales from Normal to Hell by stacking <b>1, 2, or 3 random affixes</b> drawn from <b>13 <code>monumod</code> modifiers</b> (with <i>Aura Enchanted</i> hiding 7 further distinct aura sub-rolls). By Hell, a player kiting through a dungeon must parse <b>hundreds of opaque combinations</b> &mdash; plus hidden multiplicative interactions like <i>Extra Strong + Cursed + Fanaticism</i> &mdash; in under a second. Castalia applies the exact same first-principles philosophy from our <a href="#overview" style="color:#ffd87a;">Overview Core Pillars</a> to Sanctuary's enemies: keep the <b>cognitive alphabet small, legible, and diegetic</b>, and scale <b>tactical execution</b> rather than combinatorial noise.
        </p>
      </div>

      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table" style="margin-bottom:12px;">
        <tr bgcolor="#261e14">
          <th colspan="5" align="left" class="table-banner">COMBINATORIAL STATE SPACE &amp; SHANNON ENTROPY &mdash; VANILLA D2R VS. CASTALIA</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="20%" align="left">Encounter Tier</th>
          <th width="20%">Vanilla <code>C(13, k)</code></th>
          <th width="22%">Vanilla w/ 7 Aura Rolls</th>
          <th width="20%">Castalia (<code>11</code> Archetypes)</th>
          <th width="18%">Noise Reduction</th>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Normal Unique</b> (<code>k=1</code>)</td>
          <td align="center">13 <span style="color:#9b8d7a;font-size:11px;">(3.70 bits)</span></td>
          <td align="center">19 <span style="color:#9b8d7a;font-size:11px;">(4.25 bits)</span></td>
          <td align="center"><b style="color:#66e07a;">11</b> <span style="color:#9b8d7a;font-size:11px;">(3.46 bits)</span></td>
          <td align="center">1.2&times; &ndash; 1.7&times;</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">Nightmare Unique</b> (<code>k=2</code>)</td>
          <td align="center">78 <span style="color:#9b8d7a;font-size:11px;">(6.29 bits)</span></td>
          <td align="center">150 <span style="color:#9b8d7a;font-size:11px;">(7.23 bits)</span></td>
          <td align="center"><b style="color:#66e07a;">11</b> <span style="color:#9b8d7a;font-size:11px;">(3.46 bits)</span></td>
          <td align="center"><b style="color:#ffd87a;">7&times; &ndash; 14&times;</b></td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b class="d2-bright-gold">Hell Unique</b> (<code>k=3</code>)</td>
          <td align="center">286 <span style="color:#9b8d7a;font-size:11px;">(8.16 bits)</span></td>
          <td align="center">682 <span style="color:#9b8d7a;font-size:11px;">(9.41 bits)</span></td>
          <td align="center"><b style="color:#66e07a;">11</b> <span style="color:#9b8d7a;font-size:11px;">(3.46 bits)</span></td>
          <td align="center"><b style="color:#ffd87a;">26&times; &ndash; 62&times;</b></td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b class="d2-bright-gold">SuperUnique</b> (Named)</td>
          <td align="center">286&ndash;715 <span style="color:#9b8d7a;font-size:11px;">(re-rolled)</span></td>
          <td align="center">682&ndash;1,700+ <span style="color:#9b8d7a;font-size:11px;">(re-rolled)</span></td>
          <td align="center"><b style="color:#66e07a;">Curated Pair</b> <span style="color:#9b8d7a;font-size:11px;">(of C(11,2)=55)</span></td>
          <td align="center"><b style="color:#ffd87a;">Fixed / 0 surprise</b></td>
        </tr>
      </table>

      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table" style="margin-bottom:12px;">
        <tr bgcolor="#261e14">
          <th colspan="5" align="left" class="table-banner">THE UNIFIED 6-COLOR VISUAL GRAMMAR &mdash; LEARN 6 COLORS ONCE, READ ALL OF SANCTUARY</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="16%" align="left">Domain</th>
          <th width="20%" align="left">Gem &amp; Crafting</th>
          <th width="20%" align="left">Monster Archetype</th>
          <th width="20%" align="left">Live Monster HUD</th>
          <th width="24%" align="left">Gear &amp; Conduit Tints</th>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b style="color:#fc4646;">Fire (Red)</b></td>
          <td>Ruby &bull; Fire Res / Dmg</td>
          <td><b style="color:#fc4646;">Cinderborn</b></td>
          <td><code>Res: Fire</code> / <code>Weak: Fire</code></td>
          <td>Fire Conduit Staff &bull; Ruby Tint</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b style="color:#6998ff;">Cold (Blue)</b></td>
          <td>Sapphire &bull; Cold Res / Dmg</td>
          <td><b style="color:#6998ff;">Frostbound</b></td>
          <td><code>Res: Cold</code> / <code>Weak: Cold</code></td>
          <td>Cold Conduit Staff &bull; Sapphire Tint</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b style="color:#ffd84d;">Lightning (Yellow)</b></td>
          <td>Topaz &bull; Ltng Res / Dmg</td>
          <td><b style="color:#ffd84d;">Stormcaller</b></td>
          <td><code>Res: Ltng</code> / <code>Weak: Ltng</code></td>
          <td>Lightning Conduit Staff &bull; Topaz Tint</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b style="color:#52e066;">Poison (Green)</b></td>
          <td>Emerald &bull; Pois Res / Dmg</td>
          <td><b style="color:#52e066;">Plaguebearer</b></td>
          <td><code>Res: Pois</code> / <code>Weak: Pois</code></td>
          <td>Emerald / Venom Affix Tint</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><b style="color:#c48aff;">Magic (Purple)</b></td>
          <td>Amethyst &bull; Magic Res / Dmg</td>
          <td><b style="color:#c48aff;">Hexweaver</b></td>
          <td><code>Res: Mag</code> / <code>Weak: Mag</code></td>
          <td>Magic Dmg &amp; Prismatic Tint</td>
        </tr>
        <tr bgcolor="#17120c">
          <td><b style="color:#c8d8e8;">Physical (Silver-White)</b></td>
          <td>Diamond &bull; %ED / Flat Def</td>
          <td><b style="color:#c8d8e8;">Juggernaut</b></td>
          <td><code>Res: Phys</code> / <code>Weak: Phys</code></td>
          <td>Godly Plate (White) &bull; Cruel (Black)</td>
        </tr>
      </table>

      <table width="100%" border="1" cellpadding="10" cellspacing="0" bordercolor="#4a3c28" class="arreat-table">
        <tr>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">1. High Signal-to-Noise &amp; One Shared Visual Language</h3>
            <p style="margin-top:0;">Grounded in <b>Overview Pillar 2</b> (<i>Bounded Rationality</i> &amp; <i>System 1 / System 2</i> attention): per monster family, Castalia's diegetic pools narrow each zone to <b>4&ndash;7 valid archetypes</b> (<code>2.0&ndash;2.8 bits</code>). Crucially, we aligned our <b>6-color palette across every system in the game</b> &mdash; Gems, Horadric Crafting, Monster Archetypes, Live HUD badges, Elemental Conduit Staves, and item sprite tints all speak the exact same color language. You never re-learn a separate legend for crafting vs. combat vs. loot: Red means Fire, Purple means Magic, and Silver-White means Physical <i>(with one affectionate nod to 25 years of Diablo II nostalgia: high-ED Cruel weapons still gleam obsidian black)</i>.</p>

            <h3 class="d2-bright-gold">2. Eliminating Behind-the-Scenes Spreadsheet Math</h3>
            <p style="margin-bottom:0;">Grounded in <b>Overview Pillar 1</b> (<i>Combinatorial Grammar</i>): vanilla hides every resistance between <code>-100%</code> and <code>99%</code>, forces wiki lookups, and layers stacking <code>-Enemy Res</code> gear, Sunder charms, and opaque <code>1/5th</code> immunity-breaking penalties on top. Castalia deletes that hidden spreadsheet completely. Every monster sits on one visible 5-tier grid (<code>Weak--</code>, <code>Weak</code>, neutral, <code>Res</code>, <code>Res++</code>) capped at <b>95%</b> in Hell (exact parity with the player <code>95%</code> max-res cap). With <b>zero player elemental pierce</b>, elemental badges are always honest &mdash; and for pure Physical builds, <b>Armor Break</b> (<i>Taunt / War Cry / Decrepify</i> = 1 Tier; <i>Wither Armor</i> = 2 Tiers) pops <code>Res: Phys</code> / <code>Res: Phys++</code> right off the live HUD, stopping cleanly at Neutral. One glance at the health bar gives you everything you need to act.</p>
          </td>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">3. Asymmetric Tradeoffs &amp; Bounded Lethality</h3>
            <p style="margin-top:0;">Grounded in <b>Overview Pillar 4</b> (<i>Non-Dominated Choices &amp; Kiss-Curse Tradeoffs</i>): vanilla's 3-mod stacking creates unintended multiplicative one-shot spikes (<code>~6&times;</code> physical damage) that punish melee builds disproportionately while giving no counterplay handle. Every Castalia archetype pairs a signature <b>Boon</b> with an explicit <b>Bust</b> (<i>Cinderborn / Hexweaver / Spellbreaker / Marksman</i> open <code>-35%</code> Physical DR; <i>Berserker</i> drops <code>-35%</code> Physical DR when Enraged; <i>Plaguebearer</i> spawns at <code>80%</code> Max HP; <i>Blooddrinker</i> is halted by Poison, Open Wounds, or Prevent Monster Heal), while SuperUnique pairs enforce <code>speed_cap</code>, a <code>-1 Tier</code> Physical weakness floor, and <code>95%</code> resist guardrails.</p>

            <h3 class="d2-bright-gold">4. Learnable Mastery Across the Pilgrimage</h3>
            <p style="margin-bottom:0;">Grounded in <b>Overview Pillar 3</b> (<i>The Magic Circle &amp; Playthrough-First Design</i>): because all 66 SuperUniques carry <b>fixed, hand-curated Dual-Archetypes</b> across Normal, Nightmare, and Hell &mdash; and zone rosters never devolve into chaotic Act 5 guest-monster soup &mdash; players build real, transferable Sanctuary knowledge from Act 1 Normal all the way to Hell Baal.</p>
          </td>
        </tr>
      </table>
    </div>

    </div>
"""


def build_site() -> str:
    icon_map = _extract_skill_icons_and_trees()
    mod_version = str(load_config().get("version", "0.0.0"))
    monsters_tab_html = _build_monsters_tab_html()

    _, sk_rows = _read_mod_tsv("skills.txt")
    _, sd_rows = _read_mod_tsv("skilldesc.txt")
    _, miss_rows = _read_mod_tsv("missiles.txt")
    _, gem_rows = _read_mod_tsv("gems.txt")
    _, misc_rows = _read_mod_tsv("misc.txt")
    _, prop_rows = _read_mod_tsv("properties.txt")
    _, isc_rows = _read_mod_tsv("itemstatcost.txt")

    sd_by_id = {r["skilldesc"].lower(): r for r in sd_rows if r.get("skilldesc")}
    miss_map = {r["Missile"].lower(): r for r in miss_rows if r.get("Missile")}
    gems_by_code = {r["code"]: r for r in gem_rows if r.get("code")}
    misc_by_code = {r["code"]: r for r in misc_rows if r.get("code")}
    prop_map = {r["code"]: r for r in prop_rows if r.get("code")}
    isc_map = {r["Stat"]: r for r in isc_rows if r.get("Stat")}

    s_map: Dict[str, str] = {}
    for jf in ("skills.json", "item-modifiers.json", "item-runes.json", "item-names.json", "item-gems.json"):
        jpath = os.path.join(MOD_STRINGS, jf)
        if os.path.exists(jpath):
            with open(jpath, "r", encoding="utf-8-sig") as f:
                for e in json.load(f):
                    if isinstance(e, dict) and "Key" in e and e["Key"] not in s_map:
                        s_map[e["Key"]] = e["enUS"]

    sk_name_by_raw = {}
    for r in sk_rows:
        sd = sd_by_id.get(r.get("skilldesc", "").lower(), {})
        nm = s_map.get(sd.get("str name", ""), r.get("skill", ""))
        sk_name_by_raw[r.get("skill", "")] = nm

    class_meta = [
        (
            "pal",
            "Paladin",
            "Aura Mana Upkeep, Resistance-Synergized Elemental Cleave & Chain Hammer",
            {3: "Defensive Auras", 2: "Offensive Auras", 1: "Combat Skills"},
        ),
        (
            "bar",
            "Barbarian",
            "The Stamina Pendulum (0-Mana Melee) & In-Combat Warcry Stances",
            {3: "Warcries", 2: "Combat Masteries", 1: "Combat Skills"},
        ),
        (
            "ass",
            "Assassin",
            "All-Weapon Martial Arts, 15-Minute Held Combo Orbs & Orb-Fed Sentries",
            {3: "Martial Arts", 2: "Shadow Disciplines", 1: "Traps & Blades"},
        ),
        (
            "sor",
            "Sorceress",
            "Elemental Stance-Dancer, Directional Blinks & Co-Op Conduction",
            {3: "Fire Spells", 2: "Cold Spells", 1: "Lightning Spells"},
        ),
    ]

    class_lore_html: Dict[str, str] = {
        "pal": (
            '<div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.55;font-size:13px;color:#d8cbb8;">'
            '<div style="color:#d4af37;font-weight:bold;letter-spacing:0.5px;margin-bottom:6px;">THE PALADIN &mdash; TEMPLAR OF LIVING AURAS &amp; TACTICAL STEEL</div>'
            '<p style="margin:0 0 8px 0;">In Castalia, a Paladin\'s auras are no longer effortless background stat sticks &mdash; they are <b>living prayers governed by Aura Mana Devotion</b>. '
            'All 17 Mana-upkeep auras draw steady Mana and hold <b>100% power and radius from 50%&ndash;100% Mana</b>, then smoothly degrade in <b>both effectiveness and radius</b> as Mana falls '
            '(<b>75%</b> at 25% Mana, <b>50%</b> at 10% Mana, extinguishing to <b>0% power and 0-yard radius at 0% Mana</b> &mdash; visibly dropping off teammates when a Paladin runs dry), '
            'turning Energy, Mana regen, and the 0-Mana recovery stances (<b>Prayer</b>, <b>Meditation</b>, <b>Redemption</b>) into core tactical decisions. '
            '<b>Conviction</b> empowers Elemental Skill Damage (capped at <b>+50% self / +33% party</b>) while shattering monster defenses.</p>'
            '<p style="margin:0;">His physical martial arts (<b>Sacrifice</b>, <b>Smite</b>, <b>Charge</b>, and 5-hit <b>Zeal</b>) cost <b>zero Mana</b> and ride Castalia\'s <b>Martial Stamina</b> rules '
            '(50% &rarr; 100% power with Stamina; Stun and Knockback cut off below 50% Stamina). <b>Vengeance</b> sweeps in a wide <b>elemental frontal cleave</b>, '
            '<b>Blessed Hammer</b> is reborn as a <b>bouncing Chain Hammer</b> that knocks back and stuns entire packs, and <b>Sanctuary</b> stands alongside <b>Holy Fire</b>, '
            '<b>Holy Freeze</b>, and <b>Holy Shock</b> as a true magic pulse-and-weapon aura.</p>'
            '</div>'
        ),
        "bar": (
            '<div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.55;font-size:13px;color:#d8cbb8;">'
            '<div style="color:#d4af37;font-weight:bold;letter-spacing:0.5px;margin-bottom:6px;">THE BARBARIAN &mdash; MASTER OF THE STAMINA PENDULUM</div>'
            '<p style="margin:0 0 8px 0;">Every martial warrior in Castalia fights on Stamina and pays the price for exhaustion &mdash; but <b>only the Barbarian weaponizes both ends of the bar</b> through the '
            '<b>Stamina Pendulum</b>. When fresh, <b>Well-Rested</b> strikes (<b>Strike</b>, <b>Shield Slam</b>, <b>Concentrate</b>) hit with maximum precision and force; '
            '<b>Stamina Spenders</b> (<b>Leap</b>, <b>Leap Attack</b>, <b>Whirlwind</b>) deliberately burn breath for explosive engagements and sweeping momentum; '
            'and where other fighters falter in fatigue, the Barbarian\'s <b>Exhaustion</b> skills (<b>Flurry</b>, <b>Barrage</b>, <b>Frenzy</b>, <b>Berserk</b>) surge in ferocity, '
            'while active <b>Bloodlust</b> grants full immunity to global <b>Stamina Fatigue</b> and keeps Stamina from ever hitting zero.</p>'
            '<p style="margin:0;">His Warcries are active battlefield roars on a shared 2-second cadence &mdash; <b>Battle Command</b> (party HP burst heal), <b>Second Wind</b> (party Stamina refill), '
            '<b>Enduring Cry</b> (party Max Stamina), <b>Taunt</b> (reckless-rage pull: boosts enemy damage &amp; speed while exposing Physical Resistance and Attack Rating), '
            '<b>War Cry</b> (AoE stun &amp; -6% to -25% Physical Resistance), and self-only <b>Bloodlust</b>.</p>'
            '</div>'
        ),
        "ass": (
            '<div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.55;font-size:13px;color:#d8cbb8;">'
            '<div style="color:#d4af37;font-weight:bold;letter-spacing:0.5px;margin-bottom:6px;">THE ASSASSIN &mdash; ALL-WEAPON MARTIAL ARTIST &amp; ORB-FED TACTICIAN</div>'
            '<p style="margin:0 0 8px 0;">Freed from claw-only restrictions, the Assassin brings <b>Martial Arts</b> to any melee weapon in her hands. Her five Charge-Up disciplines &mdash; '
            '<b>Tiger Strike</b>, <b>Flamestrike</b>, <b>Blades of Ice</b>, <b>Electrocute</b>, and <b>Cobra Strike</b> &mdash; build orbiting charges that last <b>15 minutes</b> and drive a constant, '
            'on-the-fly tactical choice: <b>(1) Hold your orbs</b> to continuously imbue every attack with that element\'s nature for sustained damage (even spinning through packs with <b>Omnislash</b> without spending a charge), '
            '<b>(2) Release them immediately</b> via a finisher for a quick, explosive AoE burst right at the Assassin\'s feet (scaling from tight melee bursts at Level 1 to ~1/3 screen at Level 20), or '
            '<b>(3) Spend them into Sentries</b> (<b>Shrapnel</b>, <b>Fire</b>, <b>Ice</b>, <b>Lightning</b>, or <b>Soul Siphon</b>) to lay supercharged, empowered traps that control the screen with expanded range, duration, and payloads like micro-stuns, solid freeze, Flash Blind, and Life Tap.</p>'
            '<p style="margin:0;">Backed by zero-Mana Martial Stamina strikes (<b>Tiger Strike</b>, <b>Dragon Talon</b>, <b>Dragon Claw</b>) and Shadow techniques like <b>Flow</b>, <b>Shadow Bind</b>, and <b>Caltrops</b>, '
            'she rewards fluid, split-second rhythm between holding elemental momentum, detonating at point-blank range, and locking down the battlefield.</p>'
            '</div>'
        ),
        "sor": (
            '<div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.55;font-size:13px;color:#d8cbb8;">'
            '<div style="color:#d4af37;font-weight:bold;letter-spacing:0.5px;margin-bottom:6px;">THE SORCERESS &mdash; ELEMENTAL STANCE-DANCER &amp; CONDUIT</div>'
            '<p style="margin:0 0 8px 0;">The Sorceress of Castalia no longer stands in place spamming a single spell &mdash; she <b>becomes</b> the element she commands. '
            'By weaving between three mutually exclusive <b>Elemental Stances</b> &mdash; the glass-cannon fury of <b>Conflagration</b>, the lightning-fast storm of <b>Overcharge</b>, '
            'and the armored bastion of <b>Cryostasis</b> &mdash; she reshapes her spells mid-fight while accepting steep defensive trade-offs and locking out opposing elements until she shifts her attunement. '
            'With unrestricted Teleport removed, survival comes from sharp positioning and elemental mobility (<b>Blaze</b>, <b>Blink</b>, <b>Avalanche</b>).</p>'
            '<p style="margin:0;">Her true breakthrough is <b>Conduction</b> &mdash; a cooperative art that transfers her matching Elemental Skill Damage (up to <b>+30%</b>) '
            'alongside her three independent cross-tree passives (<b>Expansion</b> radius, <b>Stasis</b> duration/stun, and <b>Arc</b> chains/strikes/pulse tempo) to any teammate or hireling, '
            'transforming how Paladin, Barbarian, and Assassin skills behave across the entire battlefield.</p>'
            '</div>'
        ),
    }

    # Pixel coordinates on the 448x584 (half-size of 897x1169) stone tree image
    col_x_half = {1: (109 + 29) // 2, 2: (371 + 29) // 2, 3: (631 + 29) // 2}
    row_y_half = {
        1: (125 + 32) // 2,
        2: (305 + 32) // 2,
        3: (481 + 32) // 2,
        4: (662 + 32) // 2,
        5: (841 + 32) // 2,
        6: (1017 + 32) // 2,
    }

    def get_s(k: str) -> str:
        return s_map.get(k, s_map.get(k.capitalize(), k)) if k else ""

    calc_skills_data: Dict[str, dict] = {}
    referenced_missiles: set = set()

    class_sections_html = []
    for cls_code, cls_title, cls_subtitle, page_titles in class_meta:
        by_page: Dict[int, List[dict]] = {3: [], 2: [], 1: []}
        for r in sk_rows:
            if r.get("charclass") != cls_code:
                continue
            sd = sd_by_id.get(r.get("skilldesc", "").lower(), {})
            pg_s = sd.get("SkillPage", "")
            if pg_s not in ("1", "2", "3"):
                continue
            pg = int(pg_s)
            rw = int(sd.get("SkillRow") or "1")
            cl = int(sd.get("SkillColumn") or "1")
            cel = int(sd.get("IconCel") or "0")
            nm = s_map.get(sd.get("str name", ""), r["skill"])
            req_lvl = int(r.get("reqlevel") or "1")
            max_lvl = int(r.get("maxlvl") or "20")
            raw_prereqs = [
                r.get(f"reqskill{k}", "").strip()
                for k in (1, 2, 3)
                if r.get(f"reqskill{k}", "").strip()
            ]
            prereqs = [sk_name_by_raw.get(p, p) for p in raw_prereqs]
            icon_rel = icon_map.get((cls_code, cel), "")
            plain_tip, rich_html = _build_skill_data_summary(r, sd, miss_map, s_map)
            anchor_id = f"sk-{cls_code}-{r['*Id']}"

            # Collect raw skilldesc lines and missile references for the live JS D2R calculator
            raw_long = get_s(sd.get("str long", "")) or get_s(sd.get("str short", ""))
            lore_str = " — ".join(ln.strip() for ln in raw_long.splitlines() if ln.strip())
            desc_lines_js = []
            for prefix, mx in [("desc", 6), ("dsc2", 5)]:
                for i in range(1, mx + 1):
                    fn = sd.get(f"{prefix}line{i}", "").strip()
                    if fn:
                        ca_s = sd.get(f"{prefix}calca{i}", "").strip().strip('"').strip()
                        cb_s = sd.get(f"{prefix}calcb{i}", "").strip().strip('"').strip()
                        for m_match in re.findall(r"miss\('([^']+)'\.", ca_s + " " + cb_s):
                            referenced_missiles.add(m_match.lower())
                        desc_lines_js.append({
                            "fn": fn,
                            "ta": get_s(sd.get(f"{prefix}texta{i}", "")),
                            "tb": get_s(sd.get(f"{prefix}textb{i}", "")),
                            "ca": ca_s,
                            "cb": cb_s,
                        })
            syn_lines_js = []
            for i in range(1, 8):
                fn = sd.get(f"dsc3line{i}", "").strip()
                if fn:
                    ca_s = sd.get(f"dsc3calca{i}", "").strip().strip('"').strip()
                    cb_s = sd.get(f"dsc3calcb{i}", "").strip().strip('"').strip()
                    syn_lines_js.append({
                        "fn": fn,
                        "ta": get_s(sd.get(f"dsc3texta{i}", "")),
                        "tb": get_s(sd.get(f"dsc3textb{i}", "")),
                        "ca": ca_s,
                        "cb": cb_s,
                    })

            dm_list = []
            for mi in (1, 2, 3):
                mname = (sd.get(f"descmissile{mi}", "") or r.get("srvmissilea", "")).lower().strip()
                if mname:
                    referenced_missiles.add(mname)
                dm_list.append(mname)

            calc_skills_data[r["skill"]] = {
                "id": r["*Id"],
                "anchor": anchor_id,
                "rawName": r["skill"],
                "name": nm,
                "cls": cls_code,
                "page": pg,
                "row": rw,
                "col": cl,
                "reqlevel": req_lvl,
                "maxlvl": max_lvl,
                "reqskills": raw_prereqs,
                "prereqNames": prereqs,
                "lore": lore_str,
                "HitShift": int(r.get("HitShift") or 8),
                "manashift": int(r.get("manashift") or 8),
                "mana": int(r.get("mana") or 0),
                "lvlmana": int(r.get("lvlmana") or 0),
                "minmana": int(r.get("minmana") or 0),
                "ToHit": int(r.get("ToHit") or 0),
                "LevToHit": int(r.get("LevToHit") or 0),
                "ToHitCalc": r.get("ToHitCalc", "").strip().strip('"').strip(),
                "auralencalc": r.get("auralencalc", "").strip().strip('"').strip(),
                "EType": r.get("EType", ""),
                "EMin": [int(r.get("EMin") or 0)] + [int(r.get(f"EMinLev{k}") or 0) for k in range(1, 6)],
                "EMax": [int(r.get("EMax") or 0)] + [int(r.get(f"EMaxLev{k}") or 0) for k in range(1, 6)],
                "EDmgSymPerCalc": r.get("EDmgSymPerCalc", "").strip().strip('"').strip(),
                "MinDam": [int(r.get("MinDam") or 0)] + [int(r.get(f"MinLevDam{k}") or 0) for k in range(1, 6)],
                "MaxDam": [int(r.get("MaxDam") or 0)] + [int(r.get(f"MaxLevDam{k}") or 0) for k in range(1, 6)],
                "DmgSymPerCalc": r.get("DmgSymPerCalc", "").strip().strip('"').strip(),
                "ELen": [int(r.get("ELen") or 0)] + [int(r.get(f"ELevLen{k}") or 0) for k in range(1, 4)],
                "ELenSymPerCalc": r.get("ELenSymPerCalc", "").strip().strip('"').strip(),
                "Params": [int(r.get(f"Param{k}") or 0) for k in range(1, 13)],
                "Calcs": [r.get(f"calc{k}", "").strip().strip('"').strip() for k in range(1, 7)],
                "descmissiles": dm_list,
                "descLines": desc_lines_js,
                "synLines": syn_lines_js,
            }

            by_page[pg].append({
                "id": r["*Id"],
                "raw_name": r["skill"],
                "anchor": anchor_id,
                "name": nm,
                "row": rw,
                "col": cl,
                "reqlevel": req_lvl,
                "prereqs": prereqs,
                "icon": icon_rel,
                "plain_tip": plain_tip,
                "rich_html": rich_html,
            })

        trees_row_html = []
        tables_html = []
        for pg in (3, 2, 1):
            frame_idx = 3 - pg
            t_title = page_titles[pg]
            sk_list = sorted(by_page[pg], key=lambda x: (x["row"], x["col"]))

            overlay_nodes = []
            table_rows = []
            for sk in sk_list:
                px = col_x_half[sk["col"]]
                py = row_y_half[sk["row"]]
                prereq_str = ", ".join(sk["prereqs"]) if sk["prereqs"] else "None"
                tip_title = html.escape(sk["name"])
                tip_meta = f"Required Level: {sk['reqlevel']} | Prerequisites: {html.escape(prereq_str)}"
                tip_body = html.escape(sk["plain_tip"])
                raw_attr = html.escape(sk["raw_name"])
                overlay_nodes.append(
                    f'<a href="#{sk["anchor"]}" class="tree-icon-slot state-locked" '
                    f'id="slot-{sk["anchor"]}" data-skill="{raw_attr}" data-cls="{cls_code}" '
                    f'style="left:{px}px; top:{py}px;" '
                    f'data-name="{tip_title}" data-meta="{tip_meta}" data-desc="{tip_body}">'
                    f'<img src="{sk["icon"]}" width="47" height="46" class="tree-slot-art" alt="{tip_title}">'
                    f'<span class="tree-lvl-badge" id="badge-{sk["anchor"]}">0</span>'
                    f'<span class="tree-live-stat" id="livestat-{sk["anchor"]}"></span>'
                    f'</a>'
                )
                table_rows.append(
                    f'<tr id="{sk["anchor"]}">'
                    f'<td align="center" width="64" bgcolor="#0c0a08">'
                    f'<img src="{sk["icon"]}" width="48" height="47" class="sk-table-icon" alt="{tip_title}">'
                    f'</td>'
                    f'<td width="190" bgcolor="#120f0c">'
                    f'<b class="d2-gold">{tip_title}</b> '
                    f'<span class="sk-alloc-pill" id="tbl-pill-{sk["anchor"]}"></span><br>'
                    f'<span class="d2-dim">Req Level: <b>{sk["reqlevel"]}</b></span><br>'
                    f'<span class="d2-dim">Prereqs: {html.escape(prereq_str)}</span>'
                    f'</td>'
                    f'<td bgcolor="#0c0a08" class="sk-desc-cell">'
                    f'<div class="sk-live-row" id="tbl-live-{sk["anchor"]}"></div>'
                    f'{sk["rich_html"]}'
                    f'</td>'
                    f'</tr>'
                )

            tab_labels_html = []
            for tab_i, tab_pg in enumerate((3, 2, 1)):
                tab_cls = "tree-tab-label active" if tab_pg == pg else "tree-tab-label"
                tab_left = 2 + tab_i * 149
                tab_text = html.escape(page_titles[tab_pg]).replace(" &amp; ", "<br>&amp; ").replace(" ", "<br>", 1)
                tab_labels_html.append(
                    f'<div class="{tab_cls}" style="left:{tab_left}px;"><span>{tab_text}</span></div>'
                )

            trees_row_html.append(
                f'<td align="center" valign="top" bgcolor="#080705">'
                f'<div class="tree-plate-header">{html.escape(t_title)} '
                f'<span class="d2-dim" id="tree-pts-{cls_code}-{pg}">(0 pts)</span></div>'
                f'<div class="tree-canvas">'
                f'<img src="img/trees/{cls_code}_frame_{frame_idx}.png" width="448" height="584" class="tree-bg-img" alt="{html.escape(t_title)}">'
                f'{"".join(tab_labels_html)}'
                f'{"".join(overlay_nodes)}'
                f'</div>'
                f'</td>'
            )

            tables_html.append(
                f'<table width="100%" border="1" cellpadding="6" cellspacing="0" bordercolor="#4a3c28" class="arreat-table" style="margin-top:10px;">'
                f'<tr bgcolor="#261e14">'
                f'<th colspan="3" align="left" class="table-banner">{html.escape(cls_title)} — {html.escape(t_title)}</th>'
                f'</tr>'
                f'<tr bgcolor="#1a140e" class="table-subhdr">'
                f'<th width="64">Icon</th><th width="190" align="left">Skill &amp; Tier</th><th align="left">Effect &amp; Tactical Role</th>'
                f'</tr>'
                f'{"".join(table_rows)}'
                f'</table>'
            )

        wp_options_html = (
            '<optgroup label="Normal Difficulty">'
            '<option value="a1n" selected>Normal — Act 1 (+0 quest pts)</option>'
            '<option value="a2n">Normal — Act 2 (+1 quest pt)</option>'
            '<option value="a3n">Normal — Act 3 (+2 quest pts)</option>'
            '<option value="a4n">Normal — Act 4 (+2 quest pts)</option>'
            '<option value="a5n">Normal — Act 5 (+4 quest pts)</option>'
            '</optgroup>'
            '<optgroup label="Nightmare Difficulty">'
            '<option value="a1nm">Nightmare — Act 1 (+4 quest pts)</option>'
            '<option value="a2nm">Nightmare — Act 2 (+5 quest pts)</option>'
            '<option value="a3nm">Nightmare — Act 3 (+6 quest pts)</option>'
            '<option value="a4nm">Nightmare — Act 4 (+6 quest pts)</option>'
            '<option value="a5nm">Nightmare — Act 5 (+8 quest pts)</option>'
            '</optgroup>'
            '<optgroup label="Hell Difficulty">'
            '<option value="a1h">Hell — Act 1 (+8 quest pts)</option>'
            '<option value="a2h">Hell — Act 2 (+9 quest pts)</option>'
            '<option value="a3h">Hell — Act 3 (+10 quest pts)</option>'
            '<option value="a4h">Hell — Act 4 (+10 quest pts)</option>'
            '<option value="a5h">Hell — Act 5 (+12 quest pts)</option>'
            '<option value="all">Hell — All Quests &amp; WPs (+12 quest pts)</option>'
            '</optgroup>'
        )

        class_sections_html.append(
            f'<div class="tab-panel" id="tab-class-{cls_code}">'
            f'<a name="class-{cls_code}"></a>'
            f'<div class="section-block">'
            f'<div class="section-title-bar">'
            f'<h2>{html.escape(cls_title.upper())} SKILL TREES &amp; CALCULATOR</h2>'
            f'<div class="section-sub">{html.escape(cls_subtitle)} — Set Level &amp; Difficulty/Act and allocate skills (Left-Click +1, Right-Click -1, Shift ±5)</div>'
            f'</div>'
            f'{class_lore_html.get(cls_code, "")}'
            f'<div class="calc-hud-bar" id="calc-hud-{cls_code}">'
            f'  <div class="calc-hud-row">'
            f'    <label class="calc-stat-box" for="calc-clvl-{cls_code}">Level: <input type="number" class="calc-clvl-input" id="calc-clvl-{cls_code}" data-clvl-cls="{cls_code}" min="1" max="99" value="1" /></label>'
            f'    <label class="calc-stat-box" for="calc-wp-{cls_code}">Difficulty / Act: <select class="calc-wp-select" id="calc-wp-{cls_code}" data-wp-cls="{cls_code}">{wp_options_html}</select></label>'
            f'    <span class="calc-stat-box">Points Available: <b class="d2-bright-gold" id="calc-rem-{cls_code}">0</b> <span class="d2-dim">/ <span id="calc-maxpts-{cls_code}">0</span> <span id="calc-pts-breakdown-{cls_code}">(0 lvl + 0 quest)</span></span></span>'
            f'    <span class="calc-stat-box">Spent: <b class="d2-gold" id="calc-pts-{cls_code}">0</b></span>'
            f'  </div>'
            f'  <div class="calc-hud-row calc-hud-actions">'
            f'    <span class="calc-msg" id="calc-msg-{cls_code}">Set Character Level &amp; Difficulty/Act to plan your build (create characters directly in the Castalia Launcher)</span>'
            f'    <div class="calc-hud-right">'
            f'      <button type="button" class="calc-reset-btn" data-reset-cls="{cls_code}">&#8634; Reset Skills</button>'
            f'    </div>'
            f'  </div>'
            f'</div>'
            f'<table width="100%" border="1" cellpadding="6" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">'
            f'<tr>{"".join(trees_row_html)}</tr>'
            f'</table>'
            f'<details class="compendium-drawer">'
            f'<summary>&#128214; Show Detailed 30-Skill Reference Compendium for {html.escape(cls_title)} (Level 1&ndash;20 Progression Tables)</summary>'
            f'{"".join(tables_html)}'
            f'</details>'
            f'</div>'
            f'</div>'
        )

    calc_missiles_data: Dict[str, dict] = {}
    for mname in sorted(referenced_missiles):
        mr = miss_map.get(mname, {})
        if not mr:
            continue
        emin_arr = [int(mr.get("EMin") or 0)] + [int(mr.get(f"MinELev{k}") or mr.get(f"EMinLev{k}") or 0) for k in range(1, 6)]
        emax_arr = [int(mr.get("EMax") or 0)] + [int(mr.get(f"MaxELev{k}") or mr.get(f"EMaxLev{k}") or 0) for k in range(1, 6)]
        pmin_arr = [int(mr.get("MinDamage") or 0)] + [int(mr.get(f"MinLevDam{k}") or 0) for k in range(1, 6)]
        pmax_arr = [int(mr.get("MaxDamage") or 0)] + [int(mr.get(f"MaxLevDam{k}") or 0) for k in range(1, 6)]
        calc_missiles_data[mname] = {
            "HitShift": int(mr.get("HitShift") or 8),
            "Range": (mr.get("Range") or "0").strip().strip('"').strip(),
            "LevRange": int(mr.get("LevRange") or 0),
            "EMin": emin_arr,
            "EMax": emax_arr,
            "MinDam": pmin_arr,
            "MaxDam": pmax_arr,
        }

    calc_payload_json = json.dumps({"skills": calc_skills_data, "missiles": calc_missiles_data}, separators=(",", ":"))

    # Build character generator payload (6 base64 .d2s templates, charstats.txt pools, and experience.txt curve)
    _, cstat_rows = _read_mod_tsv("charstats.txt")
    _, exp_rows = _read_mod_tsv("experience.txt")
    exp_by_lvl: Dict[int, int] = {1: 0}
    for er in exp_rows:
        lv_s = (er.get("Level") or "").strip()
        if lv_s.isdigit():
            exp_by_lvl[int(lv_s) + 1] = int(er.get("Amazon") or 0)
    exp_table_arr = [exp_by_lvl.get(lv, 0) for lv in range(100)]

    char_classes_data: Dict[str, dict] = {}
    class_order = [
        ("pal", 3, "Paladin"),
        ("bar", 4, "Barbarian"),
        ("ass", 6, "Assassin"),
        ("sor", 1, "Sorceress"),
        ("ama", 0, "Amazon"),
        ("nec", 2, "Necromancer"),
        ("dru", 5, "Druid"),
    ]
    cs_by_name = {r["class"]: r for r in cstat_rows if r.get("class")}
    for c_short, c_id, c_name in class_order:
        cr = cs_by_name.get(c_name, {})
        if cr:
            char_classes_data[c_short] = {
                "id": c_id,
                "name": c_name,
                "str": int(cr.get("str") or 0),
                "dex": int(cr.get("dex") or 0),
                "int": int(cr.get("int") or 0),
                "vit": int(cr.get("vit") or 0),
                "stamina": int(cr.get("stamina") or 0),
                "hpadd": int(cr.get("hpadd") or 0),
                "LifePerLevel": int(cr.get("LifePerLevel") or 0),
                "ManaPerLevel": int(cr.get("ManaPerLevel") or 0),
                "StaminaPerLevel": int(cr.get("StaminaPerLevel") or 0),
                "StatPerLevel": int(cr.get("StatPerLevel") or 5),
                "SkillsPerLevel": int(cr.get("SkillsPerLevel") or 2),
            }

    tmpl_b64_map: Dict[str, str] = {}
    for slot_name, _slot_desc in TIER_TEMPLATE_SLOTS:
        tp = os.path.join(TEMPLATE_DIR, f"{slot_name}.d2s")
        if os.path.exists(tp):
            with open(tp, "rb") as tf:
                tmpl_b64_map[slot_name] = base64.b64encode(tf.read()).decode("ascii")

    char_gen_payload_json = json.dumps(
        {
            "classes": char_classes_data,
            "exp": exp_table_arr,
            "templates": tmpl_b64_map,
        },
        separators=(",", ":"),
    )

    # Build 7 Gem & Skull Families table dynamically from gems.txt and misc.txt
    gem_families = [
        ("Ruby", "Fire", 'class="d2-red"', ["gcr", "gfr", "gsr", "glr", "gpr"]),
        ("Sapphire", "Cold", 'class="d2-blue"', ["gcb", "gfb", "gsb", "glb", "gpb"]),
        ("Topaz", "Lightning", 'class="d2-yellow"', ["gcy", "gfy", "gsy", "gly", "gpy"]),
        ("Emerald", "Poison", 'class="d2-green"', ["gcg", "gfg", "gsg", "glg", "gpg"]),
        ("Amethyst", "Arcane", 'style="color:#c878ff;"', ["gcv", "gfv", "gsv", "gzv", "gpv"]),
        ("Diamond", "Physical", 'style="color:#c8d8e8;"', ["gcw", "gfw", "gsw", "glw", "gpw"]),
        ("Skull", "Attrition", 'class="d2-gold"', ["skc", "skf", "sku", "skl", "skz"]),
    ]
    gem_tier_reqs = [misc_by_code.get(c, {}).get("levelreq", "1") or "1" for c in ["gcr", "gfr", "gsr", "glr", "gpr"]]
    gem_bust_docs = {
        "Ruby": ("Crafting Bust (All Slots)", ["-2% Phys DR", "-3% Phys DR", "-4% Phys DR", "-6% Phys DR", "-8% Phys DR"]),
        "Sapphire": ("Crafting Bust (-IAS / -FCR / -FBR / -FRW / -FHR by slot)", ["-3% Spd", "-5% Spd", "-7% Spd", "-10% Spd", "-12% Spd"]),
        "Topaz": ("Crafting Bust (All Slots)", ["-6% Total Def", "-10% Total Def", "-15% Total Def", "-20% Total Def", "-25% Total Def"]),
        "Emerald": ("Crafting Bust (All Slots)", ["-2% Max Life", "-3% Max Life", "-5% Max Life", "-7% Max Life", "-9% Max Life"]),
        "Amethyst": ("Crafting Bust (All Slots)", ["-2% Max Mana", "-3% Max Mana", "-5% Max Mana", "-7% Max Mana", "-9% Max Mana"]),
        "Diamond": ("Crafting Bust (All Slots)", ["+2 Elem/Mag Dmg", "+4 Elem/Mag Dmg", "+7 Elem/Mag Dmg", "+11 Elem/Mag Dmg", "+15 Elem/Mag Dmg"]),
        "Skull": ("Crafting Bust (All Slots)", ["Drain -2 / -1 Light", "Drain -4 / -1 Light", "Drain -6 / -2 Light", "Drain -8 / -2 Light", "Drain -10 / -3 Light"]),
    }
    gem_rows_html: List[str] = []
    for f_idx, (fam_name, fam_sub, fam_style, f_codes) in enumerate(gem_families):
        bg_attr = ' bgcolor="#120e0a"' if f_idx % 2 == 1 else ""
        slot_defs = [
            ("weapon", "Martial Weapon / Gloves (0.6x) / Ring (0.5x)"),
            ("helm", "Armor & Staff (1.0x) / Helm, Orb & Wand (0.75x) / Boots-Belt (0.6x) / Amulet (0.5x)"),
            ("shield", "Shield / Off-Hand (1.0x)"),
        ]
        for s_idx, (s_prefix, s_label) in enumerate(slot_defs):
            cells = []
            for t_idx, gc in enumerate(f_codes):
                gr = gems_by_code[gc]
                mod_txt = html.escape(
                    _format_gem_or_rune_mod(
                        gr[f"{s_prefix}Mod1Code"],
                        gr[f"{s_prefix}Mod1Param"],
                        gr[f"{s_prefix}Mod1Min"],
                        gr[f"{s_prefix}Mod1Max"],
                        prop_map,
                        isc_map,
                        s_map,
                    )
                )
                if t_idx == 4:
                    mod_txt = f"<b>{mod_txt}</b>"
                cells.append(f'<td align="center">{mod_txt}</td>')
            first_col = (
                f'<td rowspan="4"><b {fam_style}>{html.escape(fam_name)}</b><br>'
                f'<span class="d2-dim">({html.escape(fam_sub)})</span></td>'
                if s_idx == 0
                else ""
            )
            gem_rows_html.append(f"<tr{bg_attr}>{first_col}<td>{s_label}</td>{''.join(cells)}</tr>")
        bust_lbl, bust_vals = gem_bust_docs[fam_name]
        b_cells = [
            f'<td align="center" style="color:#e06c60;">{"<b>" + html.escape(v) + "</b>" if i == 4 else html.escape(v)}</td>'
            for i, v in enumerate(bust_vals)
        ]
        gem_rows_html.append(f'<tr{bg_attr}><td style="color:#e06c60;"><i>{html.escape(bust_lbl)}</i></td>{"".join(b_cells)}</tr>')

    # Build 33 Semantic Runes table dynamically from gems.txt, misc.txt, and item-runes.json
    rune_rows_html: List[str] = []
    for r_num in range(1, 34):
        rc = f"r{r_num:02d}"
        gr = gems_by_code[rc]
        mr = misc_by_code.get(rc, {})
        r_name = s_map.get(rc, gr.get("name", rc))
        r_lvl = mr.get("levelreq", "1") or "1"
        bg_attr = ' bgcolor="#120e0a"' if r_num % 2 == 0 else ""
        w_txt = html.escape(_format_gem_or_rune_mod(gr["weaponMod1Code"], gr["weaponMod1Param"], gr["weaponMod1Min"], gr["weaponMod1Max"], prop_map, isc_map, s_map))
        h_txt = html.escape(_format_gem_or_rune_mod(gr["helmMod1Code"], gr["helmMod1Param"], gr["helmMod1Min"], gr["helmMod1Max"], prop_map, isc_map, s_map))
        s_txt = html.escape(_format_gem_or_rune_mod(gr["shieldMod1Code"], gr["shieldMod1Param"], gr["shieldMod1Min"], gr["shieldMod1Max"], prop_map, isc_map, s_map))
        rune_rows_html.append(
            f"<tr{bg_attr}>"
            f'<td align="center">{rc}</td>'
            f'<td><span class="d2-orange">{html.escape(r_name)}</span> (Lvl {html.escape(r_lvl)})</td>'
            f"<td>{w_txt}</td><td>{h_txt}</td><td>{s_txt}</td>"
            f"</tr>"
        )

    html_doc = f"""<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">
<html>
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<title>The Castalia Compendium - Diablo II: Resurrected Tactical Overhaul</title>
<style type="text/css">
  body {{
    background-color: #000000;
    background-image: radial-gradient(circle at 50% 0%, #1a120b 0%, #050403 45%, #000000 100%);
    color: #d4c8b0;
    font-family: Verdana, Tahoma, Arial, Helvetica, sans-serif;
    font-size: 12px;
    line-height: 1.5;
    margin: 0;
    padding: 0;
  }}
  a:link, a:visited {{
    color: #c7b377;
    text-decoration: underline;
  }}
  a:hover {{
    color: #ffffff;
    background-color: #2b2114;
    text-decoration: none;
  }}
  h1, h2, h3, .gothic-hdr, .table-banner, .tree-plate-header {{
    font-family: "Exocet", "Cinzel", "Palatino Linotype", "Book Antiqua", Georgia, serif;
    letter-spacing: 1px;
  }}
  .d2-gold {{ color: #c7b377; }}
  .d2-bright-gold {{ color: #f0d890; font-weight: bold; }}
  .d2-blue {{ color: #6969ff; font-weight: bold; }}
  .d2-yellow {{ color: #ffff00; font-weight: bold; }}
  .d2-orange {{ color: #ff9900; font-weight: bold; }}
  .d2-green {{ color: #00e600; font-weight: bold; }}
  .d2-unique {{ color: #b8a472; font-weight: bold; }}
  .d2-red {{ color: #ff4d4d; font-weight: bold; }}
  .d2-dim {{ color: #8c8270; font-size: 11px; }}

  /* Arreat Summit Frame Layout */
  .top-banner {{
    background: linear-gradient(180deg, #24190e 0%, #0d0906 60%, #000000 100%);
    border-bottom: 2px ridge #7a633e;
    padding: 14px 20px 10px 20px;
    text-align: center;
  }}
  .top-banner h1 {{
    color: #c7b377;
    font-size: 28px;
    margin: 0;
    text-shadow: 2px 2px 0px #000000, 0 0 12px #804000;
    letter-spacing: 3px;
  }}
  .top-banner .subtitle {{
    color: #9e8f74;
    font-size: 11px;
    margin-top: 4px;
  }}
  .sidebar-cell {{
    background-color: #0b0907;
    border-right: 2px ridge #5c4b32;
    width: 215px;
    padding: 10px;
  }}
  .nav-box {{
    border: 1px solid #4a3c28;
    background-color: #120e0a;
    margin-bottom: 12px;
  }}
  .nav-box-hdr {{
    background: linear-gradient(180deg, #332617 0%, #1c140c 100%);
    border-bottom: 1px solid #5c4b32;
    color: #f0d890;
    font-family: "Palatino Linotype", Georgia, serif;
    font-size: 12px;
    font-weight: bold;
    padding: 5px 8px;
    text-align: center;
    text-transform: uppercase;
    letter-spacing: 1px;
  }}
  .nav-list {{
    list-style-type: square;
    color: #7a633e;
    margin: 6px 8px 8px 22px;
    padding: 0;
    font-size: 11px;
  }}
  .nav-list li {{
    margin-bottom: 4px;
  }}
  .content-cell {{
    padding: 16px 22px 40px 22px;
    max-width: 1440px;
  }}
  .section-block {{
    margin-bottom: 32px;
  }}
  .section-title-bar {{
    background: linear-gradient(90deg, #2b1f12 0%, #140f09 65%, #000000 100%);
    border: 1px ridge #6e5838;
    padding: 7px 12px;
    margin-bottom: 10px;
  }}
  .section-title-bar h2 {{
    color: #f0d890;
    font-size: 16px;
    margin: 0;
  }}
  .section-title-bar .section-sub {{
    color: #a3957b;
    font-size: 11px;
    margin-top: 2px;
  }}
  .arreat-table {{
    border-collapse: collapse;
    border: 2px ridge #5c4b32;
    background-color: #0b0907;
    font-size: 12px;
  }}
  .arreat-table th, .arreat-table td {{
    border: 1px solid #382d1e;
  }}
  .table-banner {{
    color: #f0d890;
    font-size: 14px;
    padding: 6px 10px;
    background: linear-gradient(90deg, #302314 0%, #17110a 100%);
  }}
  .table-subhdr th {{
    color: #c7b377;
    font-size: 11px;
    text-transform: uppercase;
    padding: 5px 8px;
  }}
  .quote-box {{
    background-color: #110d09;
    border: 1px inset #4a3c28;
    padding: 10px 14px;
    margin-bottom: 12px;
    color: #cbbd9f;
  }}

  /* Interactive Stone Skill Tree Canvas (448x584) */
  .tree-plate-header {{
    background-color: #1f170e;
    border: 1px solid #5c4b32;
    color: #f0d890;
    font-size: 13px;
    font-weight: bold;
    padding: 4px 6px;
    margin-bottom: 4px;
    width: 436px;
  }}
  .tree-canvas {{
    position: relative;
    width: 448px;
    height: 584px;
    border: 2px inset #6e5838;
    margin: 0 auto;
    overflow: hidden;
  }}
  .tree-bg-img {{
    position: absolute;
    left: 0;
    top: 0;
    width: 448px;
    height: 584px;
    display: block;
    z-index: 1;
  }}
  .tree-tab-label {{
    position: absolute;
    top: 4px;
    width: 146px;
    height: 40px;
    z-index: 3;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    font-family: "Exocet", "Cinzel", "Palatino Linotype", Georgia, serif;
    font-size: 11px;
    font-weight: bold;
    line-height: 1.15;
    color: #857760;
    text-shadow: 1px 1px 2px #000000;
    text-transform: uppercase;
    pointer-events: none;
  }}
  .tree-tab-label.active {{
    color: #f0d890;
    text-shadow: 1px 1px 2px #000000, 0 0 8px #805500;
  }}
  .tree-icon-slot {{
    position: absolute;
    width: 47px;
    height: 46px;
    display: block;
    border: 1px solid transparent;
    text-decoration: none;
    z-index: 5;
    cursor: pointer;
    user-select: none;
  }}
  .tree-slot-art {{
    position: absolute;
    left: 0;
    top: 0;
    width: 47px;
    height: 46px;
    display: block;
    pointer-events: none;
    transition: filter 0.12s ease;
  }}
  .tree-icon-slot.state-locked .tree-slot-art {{
    filter: grayscale(100%) brightness(0.32) contrast(1.1);
  }}
  .tree-icon-slot.state-avail .tree-slot-art {{
    filter: grayscale(88%) brightness(0.58);
  }}
  .tree-icon-slot.state-avail:hover .tree-slot-art {{
    filter: grayscale(30%) brightness(0.88);
  }}
  .tree-icon-slot.state-alloc .tree-slot-art {{
    filter: none;
  }}
  .tree-icon-slot.state-alloc {{
    border: 1px solid rgba(240, 216, 144, 0.55);
    box-shadow: 0 0 6px rgba(255, 170, 0, 0.35);
  }}
  .tree-icon-slot:hover {{
    border: 1px solid #f0d890;
    box-shadow: 0 0 10px #ffaa00;
    background-color: rgba(255, 200, 80, 0.12);
    z-index: 10;
  }}
  .tree-lvl-badge {{
    position: absolute;
    left: 65px;
    top: 29px;
    width: 24px;
    height: 22px;
    line-height: 22px;
    text-align: center;
    color: #6b5e4c;
    font-size: 10px;
    font-weight: bold;
    font-family: Tahoma, sans-serif;
    text-shadow: 1px 1px 1px #000000;
    pointer-events: none;
  }}
  .tree-icon-slot.state-avail .tree-lvl-badge {{
    color: #a8987e;
  }}
  .tree-icon-slot.state-alloc .tree-lvl-badge {{
    color: #f0d890;
    font-size: 11px;
    text-shadow: 1px 1px 2px #000000, 0 0 5px #805500;
  }}
  .tree-live-stat {{
    position: absolute;
    left: -10px;
    top: 47px;
    width: 92px;
    text-align: center;
    font-size: 9px;
    font-family: Tahoma, Verdana, sans-serif;
    font-weight: bold;
    color: #78a8ff;
    background-color: rgba(8, 6, 4, 0.90);
    border: 1px solid #5c4b32;
    padding: 1px 2px;
    line-height: 1.15;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    display: none;
    pointer-events: none;
    z-index: 9;
    text-shadow: 1px 1px 1px #000000;
  }}
  .tree-icon-slot.state-alloc .tree-live-stat {{
    display: block;
  }}

  /* Character Build Calculator HUD Bar */
  .calc-hud-bar {{
    display: flex;
    flex-direction: column;
    gap: 8px;
    background: linear-gradient(180deg, #1f170f 0%, #100c08 100%);
    border: 2px ridge #6e5838;
    padding: 8px 12px;
    margin-bottom: 8px;
  }}
  .calc-hud-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .calc-hud-actions {{
    justify-content: space-between;
    border-top: 1px solid #352919;
    padding-top: 7px;
  }}
  .calc-hud-left, .calc-hud-right {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .calc-stat-box {{
    background-color: #0b0907;
    border: 1px inset #4a3c28;
    padding: 3px 9px;
    font-size: 12px;
    color: #d4c8b0;
  }}
  .calc-name-input {{
    background-color: #16110b;
    border: 1px solid #8c734b;
    color: #f0d890;
    font-weight: bold;
    font-size: 12px;
    width: 105px;
    padding: 1px 6px;
    margin-left: 4px;
  }}
  .calc-clvl-input {{
    background-color: #16110b;
    border: 1px solid #8c734b;
    color: #f0d890;
    font-weight: bold;
    font-size: 12px;
    width: 48px;
    padding: 1px 4px;
    margin-left: 4px;
    text-align: center;
  }}
  .calc-wp-select {{
    background-color: #16110b;
    border: 1px solid #8c734b;
    color: #f0d890;
    font-weight: bold;
    font-size: 11px;
    padding: 2px 5px;
    margin-left: 4px;
  }}
  .calc-name-input:focus, .calc-clvl-input:focus, .calc-wp-select:focus {{
    outline: none;
    border-color: #f0d890;
    box-shadow: 0 0 4px rgba(240, 216, 144, 0.4);
  }}
  .calc-download-btn {{
    background: linear-gradient(180deg, #4b3419 0%, #261a0c 100%);
    border: 2px ridge #c7b377;
    color: #f0d890;
    font-family: "Exocet", "Cinzel", "Palatino Linotype", Georgia, serif;
    font-size: 11px;
    font-weight: bold;
    padding: 4px 12px;
    cursor: pointer;
    text-transform: uppercase;
    letter-spacing: 0.4px;
  }}
  .calc-download-btn:hover {{
    background: linear-gradient(180deg, #634420 0%, #332210 100%);
    color: #ffffff;
  }}
  .calc-over-budget {{
    color: #ff6b6b !important;
  }}
  .calc-gates {{
    display: inline-flex;
    gap: 4px;
    align-items: center;
  }}
  .gate-pill {{
    background-color: #14100b;
    border: 1px solid #3a2e1e;
    color: #665a48;
    font-size: 10px;
    font-weight: bold;
    padding: 2px 6px;
    cursor: pointer;
  }}
  .gate-pill:hover {{
    border-color: #b89860;
    color: #f0d890;
  }}
  .gate-pill.unlocked {{
    background-color: #291e10;
    border-color: #8c734b;
    color: #f0d890;
    box-shadow: 0 0 4px rgba(240, 216, 144, 0.25);
  }}
  .calc-msg {{
    color: #a8987e;
    font-size: 11px;
    font-style: italic;
  }}
  .calc-msg.warn {{
    color: #ff6b6b;
    font-style: normal;
    font-weight: bold;
  }}
  .calc-reset-btn {{
    background: linear-gradient(180deg, #3b2816 0%, #1e140b 100%);
    border: 1px outset #8c734b;
    color: #f0d890;
    font-family: "Exocet", "Cinzel", "Palatino Linotype", Georgia, serif;
    font-size: 11px;
    font-weight: bold;
    padding: 4px 10px;
    cursor: pointer;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }}
  .calc-reset-btn:hover {{
    background: linear-gradient(180deg, #52381f 0%, #2b1d10 100%);
    color: #ffffff;
  }}
  .sk-alloc-pill {{
    display: inline-block;
    background-color: #291e10;
    border: 1px solid #8c734b;
    color: #f0d890;
    font-size: 10px;
    font-weight: bold;
    padding: 0 5px;
    margin-left: 4px;
  }}
  .sk-alloc-pill:empty {{
    display: none;
  }}
  .sk-live-row {{
    background-color: #16110b;
    border-left: 3px solid #f0d890;
    padding: 4px 8px;
    margin-bottom: 5px;
    font-size: 11px;
  }}
  .sk-live-row:empty {{
    display: none;
  }}
  .sk-table-icon {{
    border: 1px ridge #6e5838;
  }}
  .sk-desc-cell {{
    color: #d8ccb8;
    line-height: 1.45;
  }}

  /* Floating In-Game D2 Tooltip */
  #d2-tooltip {{
    position: fixed;
    display: none;
    pointer-events: none;
    background-color: rgba(0, 0, 0, 0.95);
    border: 2px ridge #8c734b;
    padding: 9px 13px;
    max-width: 370px;
    z-index: 9999;
    text-align: center;
    box-shadow: 4px 4px 0px #000000;
  }}
  #d2-tooltip .tt-name {{
    color: #c7b377;
    font-family: "Palatino Linotype", Georgia, serif;
    font-size: 14px;
    font-weight: bold;
    margin-bottom: 3px;
  }}
  #d2-tooltip .tt-meta {{
    color: #6969ff;
    font-size: 11px;
    margin-bottom: 5px;
  }}
  #d2-tooltip .tt-desc {{
    color: #ffffff;
    font-size: 11px;
    line-height: 1.42;
  }}
  .retro-footer {{
    border-top: 2px ridge #4a3c28;
    margin-top: 30px;
    padding-top: 12px;
    text-align: center;
    font-size: 10px;
    color: #786d5c;
  }}

  /* Top Web 1.0 Arreat Summit Tab Bar & Single-View Panels */
  .top-tab-bar {{
    background: linear-gradient(180deg, #1b140c 0%, #0d0906 100%);
    border-bottom: 2px ridge #7a633e;
    padding: 8px 12px 0 12px;
    text-align: center;
    white-space: nowrap;
    overflow-x: auto;
  }}
  .top-tab-btn {{
    display: inline-block;
    background: linear-gradient(180deg, #281d11 0%, #140e08 100%);
    border: 2px outset #6e5838;
    border-bottom: none;
    color: #b8a472;
    font-family: "Exocet", "Cinzel", "Palatino Linotype", Georgia, serif;
    font-size: 12px;
    font-weight: bold;
    letter-spacing: 0.5px;
    padding: 7px 14px 6px 14px;
    margin: 0 2px;
    cursor: pointer;
    text-decoration: none;
    user-select: none;
  }}
  .top-tab-btn:hover {{
    background: linear-gradient(180deg, #382817 0%, #1d150c 100%);
    color: #ffffff;
  }}
  .top-tab-btn.active {{
    background: linear-gradient(180deg, #4b361e 0%, #24190d 100%);
    border-color: #c7b377;
    color: #f0d890;
    text-shadow: 0 0 8px #805500;
    position: relative;
    top: 1px;
    padding-bottom: 7px;
  }}
  .tab-panel {{
    display: none;
  }}
  .tab-panel.active {{
    display: block;
  }}
  .compendium-drawer {{
    margin-top: 14px;
    background-color: #110d09;
    border: 1px ridge #5c4b32;
    padding: 8px 12px;
  }}
  .compendium-drawer summary {{
    color: #f0d890;
    font-family: "Palatino Linotype", Georgia, serif;
    font-size: 13px;
    font-weight: bold;
    cursor: pointer;
    user-select: none;
  }}
  .compendium-drawer summary:hover {{
    color: #ffffff;
  }}
</style>
</head>
<body>

<div id="d2-tooltip">
  <div class="tt-name" id="tt-name"></div>
  <div class="tt-meta" id="tt-meta"></div>
  <div class="tt-desc" id="tt-desc"></div>
</div>

<!-- TOP ARREAT SUMMIT BANNER -->
<div class="top-banner">
  <h1>&#9876; THE CASTALIA COMPENDIUM &#9876;</h1>
  <div class="subtitle">Official Strategy Guide &amp; Horadric Grimoire for <b>Diablo II: Resurrected — Castalia</b> &middot; <span style="color:#f0d890;font-weight:bold;">v{mod_version}</span> &middot; <a href="https://github.com/grant0711/d2r-castalia/releases/latest/download/CastaliaLauncher-Setup.exe" target="_blank" rel="noopener" style="color:#f0d890;font-weight:bold;text-decoration:underline;">&#11015; Download Launcher (Win64)</a> &middot; <a href="https://github.com/grant0711/d2r-castalia/releases/latest" target="_blank" rel="noopener" style="color:#8cd0ff;text-decoration:underline;">All Releases</a> &middot; <a href="https://discord.gg/3mMNCnaze4" target="_blank" rel="noopener" style="color:#a8b4ff;text-decoration:underline;">Join Co-Op Discord</a></div>
</div>

<!-- TOP ARREAT SUMMIT NAVIGATION TABS -->
<div class="top-tab-bar" id="top-tab-bar">
  <a href="#overview" class="top-tab-btn active" data-tab="tab-overview">&#9876; Overview &amp; Cube</a>
  <a href="#coop" class="top-tab-btn" data-tab="tab-coop">&#9876; Co-Op</a>
  <a href="#gems-skulls" class="top-tab-btn" data-tab="tab-items">&#9874; Gems &amp; 33 Runes</a>
  <a href="#monsters" class="top-tab-btn" data-tab="tab-monsters">&#128128; Monsters</a>
  <a href="#class-pal" class="top-tab-btn" data-tab="tab-class-pal">Paladin</a>
  <a href="#class-bar" class="top-tab-btn" data-tab="tab-class-bar">Barbarian</a>
  <a href="#class-ass" class="top-tab-btn" data-tab="tab-class-ass">Assassin</a>
  <a href="#class-sor" class="top-tab-btn" data-tab="tab-class-sor">Sorceress</a>
  <a href="#roadmap" class="top-tab-btn" data-tab="tab-roadmap">&#128220; Roadmap</a>
</div>

<table width="100%" border="0" cellpadding="0" cellspacing="0">
<tr>
  <!-- MAIN CONTENT AREA -->
  <td valign="top" class="content-cell">

    <!-- TAB 1: OVERVIEW, 7 CUBE RECIPES & DESIGN PHILOSOPHY -->
    <div class="tab-panel active" id="tab-overview">
    <a name="overview"></a>
    <a name="quickstart"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>WELCOME TO CASTALIA</h2>
      </div>

      <div class="quote-box">
        <p style="margin:0 0 8px 0;font-size:14px;"><b class="d2-bright-gold">The Playthrough <i>Is</i> the Game.</b> <b>Castalia</b> is a <b>playthrough-focused Co-Op (and Solo) overhaul</b> of <i>Diablo II: Resurrected</i> &mdash; not a competitor to endgame-focused overhauls, but an entirely different concept. It is built for players who want to hop in with friends, stay <i>inside</i> the game, slay monsters from Act 1 Normal to Act 5 Hell, and hop back out &mdash; with <b>no endgame treadmill, no wiki alt-tabbing, and no 24/7 ladder grind</b>.</p>
        <ul style="margin:6px 0 8px 0;padding-left:20px;line-height:1.55;font-size:13px;">
          <li style="margin-bottom:4px;"><b class="d2-gold">No Endgame &mdash; The Journey Is the Point:</b> Why skip past the playthrough with Town Portals or Teleport when the Act 1 &rarr; Hell Baal journey <i>is</i> the entire adventure?</li>
          <li style="margin-bottom:4px;"><b class="d2-gold">Stay In the Game (Zero Wikis):</b> No massive item databases or runeword cheat sheets to study &mdash; just <b>7 memorizable Cube recipes</b>, readable monster health bars, and instant vendor refresh.</li>
          <li style="margin-bottom:4px;"><b class="d2-gold">Respects Busy Schedules:</b> D&amp;D-style scheduled Co-Op, 1-click Launcher Host/Direct Join, and level/Act-matched <b>Drop-In characters</b> so nobody gets left behind.</li>
          <li style="margin-bottom:4px;"><b class="d2-gold">Async Competitive Co-Op:</b> Compete on <i>your</i> schedule in <b>Pilgrimage Mode</b> &mdash; race other parties for the fastest clear on the <b>Hall of Heroes</b> leaderboard instead of grinding a ladder to 99.</li>
          <li style="margin-bottom:0;"><b class="d2-gold">Tuned From Real Playthroughs:</b> Every Act is actively balanced so combat stays tense and rewarding &mdash; using anonymous, opt-outable gameplay balance data (zone pacing, deaths, and optional post-session difficulty ratings, zero personal info) to catch difficulty spikes and keep every run dialed in.</li>
        </ul>
      </div>

      <a name="cube-recipes"></a>
      <table width="100%" border="1" cellpadding="6" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">
        <tr bgcolor="#261e14">
          <th colspan="3" align="left" class="table-banner">&#9874; THE 7 HORADRIC CUBE RECIPES (ALL YOU NEED TO PLAY)</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="22%" align="left">Recipe Purpose</th>
          <th width="38%" align="left">Horadric Cube Inputs</th>
          <th width="40%" align="left">Resulting Output</th>
        </tr>
        <tr>
          <td><span class="d2-orange">1. Craft Any Item</span></td>
          <td><span class="d2-blue">Any Magic Item</span> + <b>1 Gem / Skull</b> + <span class="d2-orange">2 Runes</span></td>
          <td><span class="d2-orange">Crafted Item</span> stamped with the Gem's boon &amp; non-offsettable bust + both Runes' stats <i>(scaled by Gem tier &amp; slot)</i> + <code>1–4</code> random affixes</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><span class="d2-orange">2. Distill a Unique / Set</span></td>
          <td><span class="d2-unique">Any Unique</span> or <span class="d2-green">Set Item</span> + <span class="d2-blue">Blacksmith's Malus</span> + <span class="d2-blue">Magic Jewel</span></td>
          <td><span class="d2-orange">Crafted Jewel</span> containing that Unique or Set item's <b>Top 4 signature stats</b></td>
        </tr>
        <tr>
          <td><span class="d2-bright-gold">3. Punch Sockets</span></td>
          <td><b>Unsocketed Weapon / Armor</b> + <span class="d2-blue">Blacksmith's Malus</span> + <b>Perfect Skull</b></td>
          <td>Punches sockets by quality: <span class="d2-blue">Magic</span> <b>2&ndash;3</b>, <span class="d2-yellow">Rare</span> / <span class="d2-orange">Crafted</span> <b>1&ndash;2</b>, <span class="d2-unique">Unique</span> / <span class="d2-green">Set</span> <b>1</b> <i>(capped by base item max)</i></td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><span class="d2-bright-gold">4. Clear Sockets</span></td>
          <td><b>Socketed Weapon / Armor</b> + <span class="d2-blue">Blacksmith's Malus</span> + <b>Perfect Skull</b></td>
          <td><b>Clears all sockets</b> on the item <i>(destroying socketed contents so you can re-socket)</i></td>
        </tr>
        <tr>
          <td><span class="d2-yellow">5. Upgrade Base Tier</span></td>
          <td><b>Normal or Exceptional Item</b> + <span class="d2-yellow">Tempered Malus</span> <i>(Charsi Quest)</i></td>
          <td>Upgrades base tier (<b>Normal &rarr; Exceptional</b> or <b>Exceptional &rarr; Elite</b>; strictly 3 per playthrough)</td>
        </tr>
        <tr bgcolor="#120e0a">
          <td><span class="d2-gold">6. Combine / Split Runes &amp; Gems</span></td>
          <td><b>2x Identical Gems/Runes</b> <i>—or—</i> <span class="d2-orange">1x Rune</span> + <b>1x Gem</b></td>
          <td><b>Upgrades 2-to-1</b> into next tier <i>—or—</i> <b>Splits</b> a Rune into lower runes (<code>50%</code> to <code>100%</code> recovery by Gem tier)</td>
        </tr>
        <tr>
          <td><span class="d2-unique">7. Unlock a Lockbox</span></td>
          <td><img src="img/items/lockbox_wood.png" width="22" height="22" align="absmiddle"> <b>Crude / Iron / Ornate Lockbox</b> + <img src="img/items/key_crude.png" width="22" height="22" align="absmiddle"> <b>Matching Key</b></td>
          <td>Unlocks the <span class="d2-unique">Unique</span> or <span class="d2-green">Set</span> item sealed inside <i>(Keys sold by town vendors for 5k / 25k / 50k Gold)</i></td>
        </tr>
      </table>
    </div>

    <!-- CORE DESIGN PHILOSOPHY -->
    <a name="philosophy"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>THE VISION OF CASTALIA: CORE PILLARS &amp; WORLD RULES</h2>
        <div class="section-sub">What sets Castalia apart from vanilla Diablo II &mdash; a tighter, more deliberate Sanctuary</div>
      </div>

      <table width="100%" border="1" cellpadding="10" cellspacing="0" bordercolor="#4a3c28" class="arreat-table">
        <tr>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">1. First Principles &amp; Diegetic Gear <sup>(1)</sup></h3>
            <p>Runewords are gone. Instead of memorizing wiki flashcards, every Gem, Skull, and Rune follows one consistent, slot-bound rule &mdash; letting you engineer over <b>390,000 crafting combinations</b> from first principles. Every item behaves like what it looks like: light armor favors agility, heavy plate favors protection, blunt weapons deliver raw force, and caster gear channels magic.</p>

            <h3 class="d2-bright-gold">2. High Signal-to-Noise &amp; Field-First Loot <sup>(4)</sup></h3>
            <p>White junk items are eliminated and overall drop volume is sharply curtailed so that nearly every item hitting the ground is worth inspecting, equipping, or crafting. A hidden <b>Vendor-vs-Field item split</b> keeps town vendor odds balanced while monster field drops receive a <b>200% quadratic boost</b> toward useful and top-tier affixes (including Light Radius, Stamina, and Half Freeze). Every monster displays its <span class="d2-gold">elemental vulnerability, resistance, and combat trait</span> directly beneath its health bar.</p>

            <h3 class="d2-bright-gold">3. An Unbroken Dungeon, Darkness &amp; Living Resources <sup>(2)(6)</sup></h3>
            <p>Town Portals, Rejuvenation Potions, and universal <i>Teleport</i> do not exist. Potions heal steadily over time on a short cooldown, <img src="img/items/elixir.png" width="18" height="18" align="absmiddle"> <b>Preparation Elixirs</b> sustain long expeditions (without town pre-stacking), and dungeon <b>Wells</b> and <b>Shrines</b> become vital footholds. Spells and sustained prayers demand active <b>Mana</b> discipline, while martial combat runs on a unified <b>Stamina Engine</b>: swings and dashes spend breath, dropping below <b>50% Stamina</b> steps through <b>3 discrete Stamina Fatigue bands</b> (<i>Winded</i> / <i>Fatigued</i> / <i>Exhausted</i>, plus loss of Stun/Knockback), and pausing to catch your breath triggers <b>2&times; front-loaded recovery</b>. Optional <b>Heart of Darkness Ambience</b> (adapted from <a href="https://github.com/latedozer/Horror-mod" target="_blank" rel="noopener" style="color:#8cd0ff;">latedozer/Horror-mod</a>, MIT) deepens lighting and Act-specific storms as you push into each Act's climax &mdash; making <b>Light Radius</b> (including new <i>Luminous</i>/<i>Solar</i> and <i>of Radiance</i>/<i>of the Sun</i> rolls on Shields &amp; Body Armor) a genuine tactical stat.</p>
          </td>
          <td width="50%" valign="top" bgcolor="#0e0b08">
            <h3 class="d2-bright-gold" style="margin-top:0;">4. No Dominant Meta &mdash; Real Tradeoffs Everywhere <sup>(3)(5)</sup></h3>
            <p style="margin-top:0;">Castalia is engineered around <b>non-dominated choices</b> so no single item, element, or playstyle erases the rest:</p>
            <ul>
              <li><b>Item Rarities:</b> <span class="d2-blue">Magic</span> (highest single-stat ceilings &amp; exclusive traits), <span class="d2-yellow">Rare</span> (broad multi-stat workhorses), <span class="d2-orange">Crafted</span> (deterministic Gem boons with non-offsettable busts + 2 Runes), and <span class="d2-unique">Uniques</span>/<span class="d2-green">Sets</span> (familiar vanilla identities or distillable Jewels) each hold their own crown.</li>
              <li><b>Unique &amp; Set Transparency (Vanilla Baseline + Global Rules):</b> Every droppable Unique and Set starts from its exact vanilla D2R stats &mdash; modified by transparent global rules: no Runewords, no Unique Charms or Unique Jewels (no Sunder Charms, Annihilus, Torch, Gheed's, or Rainbow Facets), zero Elemental Pierce (converted to <code>+% Elemental Skill Damage</code>), <code>Cannot Be Frozen</code> &rarr; <code>Half Freeze Duration</code>, Gold Find compressed (<code>0.45&times;</code>), Knockback curated to Heavy 2H weapons &amp; Crossbows, and retired/reworked skills cleanly stripped or swapped to balanced equivalents.</li>
              <li><b>Castalia Relic Mechanics (Discoverable In-Game, Zero Spoiler List):</b> Every item that self-repairs also <b>replenishes 1 skill charge every 20 seconds</b> (active or swap), and vanilla <code>Damage Taken Goes to Mana</code> on Uniques/Sets is upgraded to <b>4-Second Mana Recoup</b> (triggered by all HP damage, including spells). Select neglected Uniques also carry grounded, distillable Castalia traits &mdash; <b>Life Recoup</b> (4s), <b>Missing-Life Enhanced Damage</b>, <b>True On-Block Perks</b> (instant recovery or 3&ndash;4s counter windows), <b>Stand-Your-Ground</b> (fortress bonuses after 1.5s stationary), and <b>First-Hit Guard</b> (opening-blow mitigation after 4s untouched).</li>
              <li><b>Gear &amp; Weapon Archetypes:</b> Light, medium, and heavy armor trade agility and stamina for defense and protection; two-handed weapons and staves compete meaningfully against one-handed weapon-and-shield setups.</li>
              <li><b>Mutually Exclusive Stances &amp; Auras:</b> Classes commit to active, competing stances, warcries, and prayers with real trade-offs rather than stacking every buff passively at once.</li>
              <li><b>No Free Immunity Breakers:</b> Zero Sunder Charms and zero personal elemental pierce ensure no single-element build solves every encounter &mdash; rewarding hybrid toolkits, mercenaries, and co-op teamwork.</li>
            </ul>

            <h3 class="d2-bright-gold" id="gold-economy">5. The Combat Gold Standard <sup>(7)</sup></h3>
            <p style="margin-bottom:0;">Low vendor sell caps eliminate hauling scrap back to town. Gold is earned directly from combat, Super Chests, and <b>Gold Find</b> &mdash; and spent on equipment repairs, socketing materials, Lockbox Keys, and Act-partitioned Magic vendors (with D2RLoader 1.4+'s native in-town <b>Vendor Stock Refresh</b> button).</p>
          </td>
        </tr>
      </table>

      <details class="compendium-drawer">
        <summary>&#128218; Theoretical Influences &amp; Design Notes (1–7)</summary>
        <div class="quote-box" style="font-size:11px; margin-top:8px; margin-bottom:0;">
          <ol style="margin:4px 0 4px 18px; padding:0;">
            <li><b>Combinatorial Grammar:</b> Inspired by Hermann Hesse's <i>Das Glasperlenspiel</i> (<i>The Glass Bead Game</i>, 1943), where a small, transparent alphabet of symbols yields near-infinite combinations without arbitrary exceptions.</li>
            <li><b>The Magic Circle &amp; Diegetic Space:</b> Draws on Johan Huizinga's <i>Homo Ludens</i> (1938) and the concept of the <i>Magic Circle</i>—the fragile boundary that gives play-worlds their emotional gravity so long as instant escape hatches do not break the frame.</li>
            <li><b>Pareto Frontiers &amp; Non-Dominated Strategies:</b> Rooted in multi-objective game theory and Pareto optimality, ensuring that item rarities, armor weights, two-handed vs. shield loadouts, mutually exclusive class stances/warcries, and elemental vs. hybrid builds occupy distinct strengths rather than collapsing into a single dominant meta.</li>
            <li><b>Bounded Rationality &amp; Signal-to-Noise:</b> Informed by Herbert Simon's <i>Bounded Rationality</i>, Daniel Kahneman's <i>System 1 / System 2</i> attention model, and Barry Schwartz's <i>The Paradox of Choice</i>.</li>
            <li><b>Loss Aversion &amp; Asymmetric Tradeoffs:</b> Draws on Daniel Kahneman and Amos Tversky's <i>Prospect Theory</i> (1979), using voluntary vulnerabilities (Kiss-Curse items and Elemental Stances) to make build-defining power feel earned.</li>
            <li><b>Homeostatic Flow:</b> Based on Mihaly Csikszentmihalyi's <i>Flow</i> (1990), coupling skill effectiveness to oscillating resource pendulums (Stamina, Aura Mana Upkeep, Held Combo Orbs, and Stance Dials).</li>
            <li><b>Sound Money, Marginal Utility &amp; Reinforcement Schedules:</b> Draws on Carl Menger's theory of marginal utility (1871), intertemporal opportunity cost, and B.F. Skinner's reinforcement schedules—preventing extinction of reinforcement during dry loot streaks by anchoring Gold to combat.</li>
          </ol>
        </div>
      </details>
    </div>
    </div>

    <!-- TAB 2: GEMS, SKULLS & 33 RUNES -->
    <div class="tab-panel" id="tab-items">
    <a name="gems-skulls"></a>
    <div class="section-block">
      <div class="section-title-bar">
        <h2>GEMS, SKULLS &amp; THE 33 SEMANTIC RUNES</h2>
        <div class="section-sub">Strictly 1 property per slot, zero overlap, used for both Socketing and Horadric Cube Crafting</div>
      </div>

      <div class="quote-box" style="margin-bottom:14px;">
        <p style="margin-top:0;"><b>The Law of the Cube — Every Virtue Carries Its Nature:</b> <i>Socketing</i> a Gem or Skull lets you borrow its boon cleanly. <i>Fusing</i> it in the Horadric Cube binds its full nature into the item—stamping both its boon and an inseparable drawback (scaled by slot) that no rival stone can erase:</p>
        <ul style="margin-bottom:0;">
          <li><b style="color:#ff5555;">Ruby (Scorched Flesh):</b> Bearing fire leaves the wearer blistered and raw, taking heavier physical blows (<code>-Physical DR %</code>).</li>
          <li><b style="color:#69b4ff;">Sapphire (Stilling Frost):</b> Ice numbs the bearer's sinew, slowing attack, cast, block, recovery, or stride (<code>-IAS / -FCR / -FBR / -FHR / -FRW</code>).</li>
          <li><b style="color:#ffe455;">Topaz (Exposed Guard):</b> Lightning demands an open grounding path, forcing an unguarded stance (<code>-Total Defense %</code> across all slots).</li>
          <li><b style="color:#44dd55;">Emerald (The Venom's Tithe):</b> Mastering venom means carrying a drop in your own veins, permanently taxing vitality (<code>-Max Life %</code>).</li>
          <li><b style="color:#c878ff;">Amethyst (The Refracting Prism):</b> Sustaining an arcane ward continuously reserves a share of your own magical pool (<code>-Max Mana %</code>).</li>
          <li><b style="color:#c8d8e8;">Diamond (Dense &amp; Conductive):</b> Condensing matter into brute weight turns heavy gear into a spell conduit (<code>+Elemental/Magic Damage Received</code>).</li>
          <li><b class="d2-gold">Skull (The Grave's Bargain):</b> Bone deadens mortal wounds while wrapping the bearer in darkness and draining living warmth (<code>Drain Life</code> &amp; <code>-Light Radius</code>).</li>
        </ul>
      </div>

      <table width="100%" border="1" cellpadding="5" cellspacing="0" bordercolor="#5c4b32" class="arreat-table" style="margin-bottom:16px;">
        <tr bgcolor="#261e14">
          <th colspan="7" align="left" class="table-banner">7 GEM &amp; SKULL FAMILIES (Level Req: {" / ".join(gem_tier_reqs)} &nbsp;|&nbsp; Crafting Output ilvl: 14 / 29 / 44 / 59 / 100% clvl)</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th align="left">Family</th>
          <th align="left">Slot Group</th>
          <th>Chipped (Req {gem_tier_reqs[0]})<br><span class="d2-dim">Rune Mult: 0.20-0.30x</span></th>
          <th>Flawed (Req {gem_tier_reqs[1]})<br><span class="d2-dim">Rune Mult: 0.35-0.45x</span></th>
          <th>Standard (Req {gem_tier_reqs[2]})<br><span class="d2-dim">Rune Mult: 0.55-0.65x</span></th>
          <th>Flawless (Req {gem_tier_reqs[3]})<br><span class="d2-dim">Rune Mult: 0.75-0.85x</span></th>
          <th>Perfect (Req {gem_tier_reqs[4]})<br><span class="d2-dim">Rune Mult: 0.90-1.00x</span></th>
        </tr>
        {"".join(gem_rows_html)}
      </table>

      <a name="runes-33"></a>
      <table width="100%" border="1" cellpadding="4" cellspacing="0" bordercolor="#5c4b32" class="arreat-table">
        <tr bgcolor="#261e14">
          <th colspan="5" align="left" class="table-banner">THE 33 SEMANTIC RUNES</th>
        </tr>
        <tr bgcolor="#1a140e" class="table-subhdr">
          <th width="8%">Rune</th>
          <th width="20%" align="left">Semantic Name (Lvl Req)</th>
          <th width="24%" align="left">Weapon / Gloves (0.6x) / Ring (0.5x)</th>
          <th width="24%" align="left">Armor / Helm (0.75x) / Boots-Belt (0.6x) / Amul (0.5x)</th>
          <th width="24%" align="left">Shield / Off-Hand (1.0x)</th>
        </tr>
        {"".join(rune_rows_html)}
      </table>
    </div>
    </div>
    {monsters_tab_html}

    <!-- TAB 5: CO-OP DESIGN -->
    <div class="tab-panel" id="tab-coop">
    <a name="coop"></a>
    <a name="coop-conduction"></a>
    <a name="coop-trinity"></a>

    <div class="section-block">
      <div class="section-title-bar">
        <h2>PLAYING CO-OP &mdash; CAMPAIGN LAUNCHER &amp; D2RLOADER</h2>
        <div class="section-sub">Async competitive Pilgrimages &amp; 1-click Open Parties &mdash; D&amp;D-style co-op built for busy schedules</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.6;font-size:13px;color:#d8cbb8;">
        <p style="margin:0 0 8px 0;">Castalia replaces the 24/7 ladder grind with <b>asynchronous competitive co-op</b> and <b>scheduled D&amp;D-style sessions</b>. Play an hour or two a week with friends and compete on the <b>Hall of Heroes</b> leaderboard for the fastest clear &mdash; or drop into a casual <b>Open Party</b> in one click. Everything is built so you spend your limited time <i>slaying monsters</i>, not managing saves, ports, or wikis.</p>
        <ul style="margin:0 0 12px 0;padding-left:18px;">
          <li style="margin-bottom:5px;"><b class="d2-gold">Joining / Dropping In:</b> Pick a party in the launcher, select your character, and click <b>&#9654; Play</b> once the Host is <b>&#128994; LIVE &mdash; IN GAME</b>. D2R opens straight to <b>Direct Join</b> with the Host's address and port pre-filled (for private Pilgrimages, the session password is automatically copied to your clipboard). For in-progress Pilgrimages, the launcher generates a <b>level- and Act-matched Drop-In character</b> with starter gold, gems, and runes.</li>
          <li style="margin-bottom:0;"><b class="d2-gold">Hosting a Party:</b> Click <b>+ Host Co-Op</b>, choose <b>Open Party</b> or <b>Pilgrimage</b>, and set your time slot. Configure your port forward or <code>playit.gg</code> tunnel once in <b>Settings</b>, select your character, and hit <b>&#9654; Play</b> &mdash; D2R opens straight to <b>Host Game</b> with every field pre-filled for 1-click game creation.</li>
        </ul>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px 0;">
          <a href="https://github.com/grant0711/d2r-castalia/releases/latest/download/CastaliaLauncher-Setup.exe" target="_blank" rel="noopener" style="display:inline-block;background:#3a2b14;border:1px solid #d4af37;color:#f5e1a4;font-weight:bold;padding:8px 16px;text-decoration:none;border-radius:3px;">&#11015; Download Castalia Launcher Installer (Windows x64)</a>
          <a href="https://d2rloader.net/" target="_blank" rel="noopener" style="display:inline-block;background:#1a1510;border:1px solid #5a4628;color:#8cd0ff;padding:8px 14px;text-decoration:none;border-radius:3px;">Install D2RLoader 1.4.2-beta (Required) &#8599;</a>
          <a href="https://discord.gg/3mMNCnaze4" target="_blank" rel="noopener" style="display:inline-block;background:#1a1510;border:1px solid #5a4628;color:#a8b4ff;padding:8px 14px;text-decoration:none;border-radius:3px;">Join Co-Op Discord &#8599;</a>
        </div>
        <div style="border-left:3px solid #6db3f2;background:#0f1419;padding:8px 12px;margin:0 0 12px 0;font-size:12.5px;line-height:1.55;color:#cfe2f3;">
          <b style="color:#8cd0ff;">D2RLoader 1.4.2-beta Required:</b> Fixes TCP/IP guest join refusals after a host plays a game, eliminates the manual Steam <code>.build.config</code> workaround, and resolves the RTX 50-series DLSS black-world bug. <b>Co-Op note:</b> All party members must upgrade to <code>1.4.2-beta</code> together (1.4.2 hosts and 1.4.1 guests cannot join each other).
        </div>
        <details style="margin:0 0 14px 0;border:1px solid #3a2e1f;background:#0f0c08;padding:8px 12px;border-radius:3px;">
          <summary style="cursor:pointer;color:#d4af37;font-weight:bold;">Linux / Steam Deck Install Instructions (Proton / Wine)</summary>
          <ol style="margin:8px 0 4px 18px;padding:0;line-height:1.6;">
            <li><b>Install D2RLoader:</b> Download from <a href="https://d2rloader.net/" target="_blank" rel="noopener" style="color:#8cd0ff;">d2rloader.net</a> and extract into your <code>Diablo II Resurrected</code> folder.</li>
            <li><b>Clone &amp; run the Launcher (Python 3.10+, zero pip packages required):</b><br><code>git clone https://github.com/grant0711/d2r-castalia.git &amp;&amp; cd d2r-castalia &amp;&amp; ./bin/d2r-launcher</code></li>
            <li><b>Set paths once in Settings:</b> Point <b>D2R Game Directory</b> to your D2R install folder and <b>D2R Save Directory</b> to your Wine/Proton prefix's <code>.../Saved Games/Diablo II Resurrected/mods/castalia</code> folder. The launcher auto-downloads the pinned Castalia release and isolates your saves.</li>
          </ol>
        </details>
        <div style="text-align:center;margin:0 0 12px 0;">
          <a href="img/castalia_launcher.png" target="_blank" rel="noopener">
            <img src="img/castalia_launcher.png" alt="Castalia Campaign Launcher" style="max-width:100%;height:auto;border:1px solid #5a4628;border-radius:3px;box-shadow:0 2px 12px rgba(0,0,0,0.65);">
          </a>
        </div>
        <ul style="margin:0;padding-left:18px;">
          <li style="margin-bottom:6px;"><b class="d2-gold">Windows Installer (<code>CastaliaLauncher-Setup.exe</code>) &amp; Clean Uninstall:</b> Per-user install with automatic Battle.net &amp; Steam D2R path detection across any drive, 1-click Mod &amp; Launcher updates (SHA-256 verified), and a safe <b>Uninstall Castalia</b> option in Settings that leaves vanilla D2R and other mods completely untouched.</li>
          <li style="margin-bottom:6px;"><b class="d2-gold">Solo Play &amp; Crash-Safe Isolated Profiles:</b> Create Solo characters at any Level (1&ndash;99) and Act/WP with 1-click Respec and an optional <b>Solo Expedition Mode</b> toggle. Co-Op launches mount only your selected character (preventing wrong-character joins), isolate mod settings, and automatically recover cleanly on exit or crash.</li>
          <li style="margin-bottom:0;"><b class="d2-gold">2 Bundled Mod-Scoped D2RLoader Plugins + Native 1.4+ Vendor Refresh:</b> <code>castalia.dll</code> (unified core plugin: 1-click Co-Op Host/Direct Join auto-navigation, Expedition Mode field WP removal &amp; 15s Summoning Stone portals, Combat Stamina &amp; Relic mechanics, 1-click <b>Inventory Auto-Sort</b> via the Inventory satchel button / <code>Alt+S</code> / <code>/sort</code> with live Launcher category ordering while leaving your Horadric Cube untouched, and anonymous zone telemetry) and <code>d2rl-horror-night.dll</code> (<b>Heart of Darkness Ambience</b>, adapted from <a href="https://github.com/latedozer/Horror-mod" target="_blank" rel="noopener" style="color:#8cd0ff;">latedozer/Horror-mod</a>, MIT), plus D2RLoader 1.4+ native <b>Town Vendor Stock Refresh</b>.</li>
        </ul>
      </div>
    </div>

    <!-- PILGRIMAGE & HALL OF HEROES -->
    <div class="section-block">
      <div class="section-title-bar">
        <h2>&#127942; PILGRIMAGE MODE, OPEN PARTY &amp; HALL OF HEROES</h2>
        <div class="section-sub">Two distinct campaign modes &mdash; structured, timed fair-play runs or relaxed drop-in co-op</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.6;font-size:13px;color:#d8cbb8;">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;margin-bottom:14px;">
          <div style="border:1px solid #8a6c30;background:#1a140c;padding:12px 14px;border-radius:3px;">
            <div style="font-weight:bold;color:#f0d890;font-size:14px;margin-bottom:6px;">&#127942; Pilgrimage Mode (Timed &amp; Hall of Heroes)</div>
            <ul style="margin:0;padding-left:18px;font-size:12.5px;">
              <li style="margin-bottom:4px;"><b>Equalized Fresh Start:</b> Host sticks to one character from the bracket's start through its final Baal kill. No importing outside characters.</li>
              <li style="margin-bottom:4px;"><b>Auto-Enforced Fair Play:</b> On launch, the launcher automatically sets earned respecs only (<code>enable_respec = false</code>), difficulty scaling = <code>1</code> (strictly follows actual party size), fresh maps each session, and disables console &amp; global plugins &mdash; then cleanly restores your Solo settings on exit.</li>
              <li style="margin-bottom:4px;"><b>Checksum Integrity:</b> Saves are isolated per campaign and SHA-256 verified between sessions (with crash-recovery exemption) so Hero Editors and offline grinding are prevented without ever punishing honest play.</li>
              <li style="margin-bottom:0;"><b>Private &amp; Synchronized:</b> Each Host launch generates a fresh session password (pre-filled for Hosts, auto-copied to confirmed Joiners' clipboards), Joiners unlock automatically once the Host is <b>&#128994; LIVE &mdash; IN GAME</b>, and cumulative Host playtime is tracked across sessions.</li>
            </ul>
          </div>
          <div style="border:1px solid #4a3c28;background:#110e0a;padding:12px 14px;border-radius:3px;">
            <div style="font-weight:bold;color:#8cd0ff;font-size:14px;margin-bottom:6px;">&#9876; Open Party (Casual Drop-In, Farming &amp; Build Testing)</div>
            <ul style="margin:0;padding-left:18px;font-size:12.5px;">
              <li style="margin-bottom:4px;"><b>Uses Your Solo Roster Directly:</b> Pick any existing Solo character (or spin up a new character at any Level &amp; Act) with your Global Shared Stash &mdash; no RSVPs or roster sign-up required.</li>
              <li style="margin-bottom:4px;"><b>Smart Difficulty Matching:</b> Host difficulty auto-fills from your selected character's highest unlocked difficulty, and Joiners are automatically guarded against joining with an under-progressed character once the Host is in-game.</li>
              <li style="margin-bottom:4px;"><b>Public 8-Player &amp; Free Respecs:</b> Opens to up to 8 players with Alt+click respec enabled (<code>enable_respec = true</code>) so your group can experiment freely.</li>
              <li style="margin-bottom:0;"><b>Untimed &amp; Relaxed:</b> Zero friction drop-in co-op (not eligible for the Hall of Heroes leaderboard).</li>
            </ul>
          </div>
        </div>

        <a name="coop-expedition"></a>
        <div style="border:1px solid #d9534f;background:#231310;padding:12px 14px;border-radius:3px;margin-bottom:14px;">
          <div style="font-weight:bold;color:#f7c66a;font-size:14px;margin-bottom:6px;">&#129517; Expedition Mode &amp; The Summoning Stone (Optional Hardcore Exploration Ruleset)</div>
          <p style="margin:0 0 6px 0;font-size:12.5px;">Available as a <b>Solo Play</b> toggle or locked at <b>Campaign Creation</b> (for both Pilgrimage and Open Party):</p>
          <ul style="margin:0;padding-left:18px;font-size:12.5px;">
            <li style="margin-bottom:4px;"><b>Zero Field Waypoints:</b> All 34 field Waypoints (and their world stones &amp; minimap icons) are removed, leaving only the <b>5 Town Waypoints</b> for Act-to-Act travel. Every push into the wilderness is a true expedition.</li>
            <li style="margin-bottom:4px;"><b>The Summoning Stone (7 Charges):</b> Every fresh Expedition character spawns with a unique, non-droppable 1&times;2 <b>Summoning Stone</b> (~3,500g/charge repair). Casting <i>Summon Ally</i> in the field opens a <b>15-second one-way Town &rarr; Field portal</b> (non-clickable from the field) to bring fallen teammates back to the front line.</li>
            <li style="margin-bottom:0;"><b>&#128081; Ascendant Expedition Tier:</b> Combining <b>Full Pilgrimage (Lvl 1 &rarr; Hell Baal) + Expedition Mode</b> unlocks Castalia's highest Hall of Heroes tier. Cloning an Expedition character to Solo automatically grants all Waypoints for Acts you have already completed.</li>
          </ul>
        </div>

        <h3 style="color:#f0d890;margin:0 0 6px 0;font-size:14px;">Four Pilgrimage Brackets &amp; Hall of Heroes</h3>
        <p style="margin:0 0 8px 0;">Choose the commitment length that fits your group's schedule. Once the Host clears the bracket's final Baal quest, <b>&#127942; Complete &rarr; Hall of Heroes</b> unlocks and archives your party's elapsed time, builds, deaths, and roster into its bracket leaderboard:</p>
        <table style="width:100%;border-collapse:collapse;font-size:12.5px;margin-bottom:4px;">
          <thead>
            <tr style="border-bottom:1px solid #5a4628;color:#f0d890;text-align:left;">
              <th style="padding:6px 8px;">Bracket</th>
              <th style="padding:6px 8px;">Starting Point</th>
              <th style="padding:6px 8px;">Victory Goal</th>
              <th style="padding:6px 8px;">Best For</th>
            </tr>
          </thead>
          <tbody>
            <tr style="border-bottom:1px solid #2b2217;">
              <td style="padding:6px 8px;"><b>&#127942; Full Pilgrimage</b></td>
              <td style="padding:6px 8px;">Lvl 1 &middot; Act 1 Normal</td>
              <td style="padding:6px 8px;">Hell Baal (A5H Q6)</td>
              <td style="padding:6px 8px;">Flagship multi-week guild / friend-group run (15&ndash;25 hrs)</td>
            </tr>
            <tr style="border-bottom:1px solid #2b2217;">
              <td style="padding:6px 8px;"><b>&#129353; Normal Only</b></td>
              <td style="padding:6px 8px;">Lvl 1 &middot; Act 1 Normal</td>
              <td style="padding:6px 8px;">Normal Baal (A5N Q6)</td>
              <td style="padding:6px 8px;">Weekend LFG one-shots &amp; onboarding new players (3&ndash;6 hrs)</td>
            </tr>
            <tr style="border-bottom:1px solid #2b2217;">
              <td style="padding:6px 8px;"><b>&#129352; Nightmare Only</b></td>
              <td style="padding:6px 8px;">Lvl 44 Starter Kit &middot; Act 1 NM</td>
              <td style="padding:6px 8px;">NM Baal (A5NM Q6)</td>
              <td style="padding:6px 8px;">Jumping straight into Lvl 30+ capstone builds (4&ndash;7 hrs)</td>
            </tr>
            <tr>
              <td style="padding:6px 8px;"><b>&#129351; Hell Only</b></td>
              <td style="padding:6px 8px;">Lvl 65 Starter Kit &middot; Act 1 Hell</td>
              <td style="padding:6px 8px;">Hell Baal (A5H Q6)</td>
              <td style="padding:6px 8px;">Endgame gauntlet &amp; equalized speedrun challenge (6&ndash;10 hrs)</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- HOW TO HOST -->
    <div class="section-block">
      <div class="section-title-bar">
        <h2>HOW TO HOST A CAMPAIGN (5-MINUTE SETUP)</h2>
        <div class="section-sub">Host directly over TCP/IP via free router port forwarding (port 4000) or a playit.gg TCP tunnel ($3/mo)</div>
      </div>
      <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 12px 0;line-height:1.65;font-size:13px;color:#d8cbb8;">
        <ol style="margin:0 0 10px 18px;padding:0;">
          <li style="margin-bottom:6px;"><b class="d2-gold">Install Launcher &amp; D2RLoader:</b> Run <code>CastaliaLauncher-Setup.exe</code> &mdash; D2R and your Saved Games folder are detected automatically on Windows. Verify the sidebar shows <code>D2RLoader: Ready &#10003;</code>.</li>
          <li style="margin-bottom:6px;"><b class="d2-gold">Set Up Your Co-Op Host Address (One-Time):</b>
            <ul style="margin:4px 0 0 16px;padding:0;">
              <li><b>Option A &mdash; Router Port Forward <i>(Free)</i>:</b> Forward <b>TCP port <code>4000</code></b> on your router to your PC's LAN IP, then click <b>Detect My IP</b> in <b>Settings &rarr; Co-Op Host Address</b> (auto-fills <code>&lt;your_public_ip&gt;:4000</code> and tests port 4000 immediately).</li>
              <li><b>Option B &mdash; <code>playit.gg</code> Custom TCP Tunnel <i>($3/month &mdash; hides your IP, works behind CGNAT)</i>:</b> Install the <a href="https://playit.gg/download" target="_blank" rel="noopener" style="color:#8cd0ff;">playit.gg agent</a>, create a <b>Custom TCP Tunnel</b> pointing to local <code>127.0.0.1:4000</code>, and paste your assigned <code>&lt;ip&gt;:&lt;port&gt;</code> into <b>Settings &rarr; Co-Op Host Address</b>.</li>
            </ul>
          </li>
          <li style="margin-bottom:6px;"><b class="d2-gold">Create &amp; Publish Your Party:</b> Click <b>+ Host Co-Op</b>, pick <b>&#9876; Open Party</b> or <b>&#127942; Pilgrimage</b> (plus bracket), optionally toggle <b>&#129517; Expedition Mode</b>, and set your session time. Your party automatically posts to <a href="https://discord.gg/3mMNCnaze4" target="_blank" rel="noopener" style="color:#a8b4ff;">#lfg-sessions on Discord</a>.</li>
          <li style="margin-bottom:6px;"><b class="d2-gold">1-Click Launch &amp; Auto-LIVE:</b> Select your character and click <b>&#9654; Play</b>. D2R opens straight to <b>Host Game</b> with Game Name, Difficulty, Max Players, and Password (Pilgrimage) already filled in &mdash; just click <b>Create Game</b>! The launcher automatically flips your party to <b>&#128994; LIVE &mdash; IN GAME</b> and unlocks 1-click <b>Direct Join</b> for your teammates.</li>
          <li style="margin-bottom:0;"><b class="d2-gold">Verify Anytime:</b> Click <b>Test Connection</b> in Settings (works even before launching D2R) to confirm external TCP port 4000 reachability. When you exit D2R, your level, Act/WP, elapsed time, and save checksum sync automatically.</li>
        </ol>
      </div>
    </div>

    </div>

    <!-- TABS 5-8: INTERACTIVE CLASS SKILL TREES & COMPENDIUM -->
    {"".join(class_sections_html)}

    <!-- TAB 9: DEVELOPMENT ROADMAP -->
    <div class="tab-panel" id="tab-roadmap">
      <a name="roadmap"></a>
      <a name="class-ama"></a>
      <a name="class-dru"></a>
      <a name="class-nec"></a>

      <div class="section-block">
        <div class="section-title-bar">
          <h2>CASTALIA DEVELOPMENT ROADMAP &mdash; v{mod_version} &rarr; v1.5</h2>
          <div class="section-sub">Staged release plan from live v1.1 World Biomes through the Co-Op Crucible and all 7/7 reworked classes</div>
        </div>

        <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:10px 0 14px 0;line-height:1.6;font-size:13px;color:#d8cbb8;">
          <p style="margin:0;">Castalia is built in disciplined, playable milestones. Every release keeps existing systems cohesive and save-compatible wherever possible, layering Sanctuary&rsquo;s world pacing and co-op encounters onto the live <b>v{mod_version}</b> foundation before shipping each remaining class overhaul on the 30-skill, 6-tier Castalia grid.</p>
        </div>

        <!-- STAGED RELEASE TIMELINE TABLE -->
        <table width="100%" border="1" cellpadding="8" cellspacing="0" bordercolor="#4a3c28" class="arreat-table" style="margin-bottom:16px;">
          <tr><th colspan="3" align="left" class="table-banner">STAGED RELEASE MILESTONES (v1.1 &rarr; v1.5)</th></tr>
          <tr bgcolor="#1a140e" class="table-subhdr">
            <th align="left" width="16%">Milestone</th>
            <th align="left" width="16%">Status</th>
            <th align="left" width="68%">Key Features &amp; Player Impact</th>
          </tr>
          <tr bgcolor="#120e0a">
            <td><b class="d2-bright-gold">v1.1.x</b><br><span class="d2-gold">Biomes &amp; Expedition Pacing</span></td>
            <td><span style="display:inline-block;background:#1a3320;border:1px solid #4fa865;color:#a8f0b8;font-size:11px;font-weight:bold;padding:2px 7px;border-radius:3px;">SHIPPED</span></td>
            <td style="line-height:1.55;">
              <ul style="margin:0;padding-left:18px;">
                <li style="margin-bottom:4px;"><b class="d2-gold">Curated 5-Act Biomes &amp; Diegetic Drops:</b> Readable <code>&plusmn;35% / &plusmn;70%</code> monster affinities across Normal, Nightmare, and Hell, Terror Zones &amp; Heralds disabled, Unique Hulk Captains leading zone retinues, and archetype-fitting equipment drops.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Unified 50% Stamina &amp; Skill Polish:</b> Single 50% Stamina threshold, smooth rubber-band-free Charge &amp; Shield Slam, and reworked Barbarian Taunt.</li>
                <li style="margin-bottom:0;"><b class="d2-gold">Inventory Auto-Sort QoL:</b> One-click Inventory satchel button (<code>Alt+S</code> / <code>/sort</code>) with live Launcher category ordering (Horadric Cube untouched).</li>
              </ul>
            </td>
          </tr>
          <tr bgcolor="#17120c">
            <td><b class="d2-bright-gold">v1.2.x</b><br><span class="d2-gold">The Co-Op Crucible</span></td>
            <td><span style="display:inline-block;background:#19301e;border:1px solid #4fa866;color:#9df0b2;font-size:11px;font-weight:bold;padding:2px 7px;border-radius:3px;">LIVE (v1.2.5)</span></td>
            <td style="line-height:1.55;">
              <ul style="margin:0;padding-left:18px;">
                <li style="margin-bottom:4px;"><b class="d2-gold">Unique Archetype Director &amp; 66 Curated SuperUniques:</b> Replaces vanilla's 5-keyword affix wall with 11 aura-free semantic archetypes, dual-archetype SuperUniques (+20% HP, uncapped ED, +12%/player Co-Op scaling), and a live 5-tier 95%-capped resistance HUD.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Wither Armor &amp; Armor Break Feedback:</b> Splits player Armor Break into its own non-curse <i>Wither Armor</i> (custom curdled-blood visual &amp; shatter audio) plus conditional armor-shatter cues on <i>Taunt</i>, <i>War Cry</i>, and <i>Decrepify</i>.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Co-Op Synced Stamina Fatigue &amp; Element Conduits:</b> Server-authoritative discrete Fatigue bands eliminating sprint/Co-Op desync, Elemental Conduit Staves, and D2RLoader 1.4.2-beta enforcement.</li>
                <li style="margin-bottom:0;"><b class="d2-gold">Next Up (Act Boss Reworks):</b> Bespoke multi-phase &lt;40% HP enrages and Co-Op encounter mechanics for Andariel, Duriel, Mephisto, Diablo, and Baal.</li>
              </ul>
            </td>
          </tr>
          <tr bgcolor="#17120c">
            <td><b class="d2-bright-gold">v1.3.0</b><br><span class="d2-gold">The Amazon</span><br><span class="d2-dim">30 Skills</span></td>
            <td><span style="display:inline-block;background:#1e1a14;border:1px solid #6b5839;color:#d4c3a3;font-size:11px;font-weight:bold;padding:2px 7px;border-radius:3px;">DESIGN LOCKED</span></td>
            <td style="line-height:1.55;">
              <ul style="margin:0;padding-left:18px;">
                <li style="margin-bottom:4px;"><b class="d2-gold">Reactive Counters (<code>Riposte</code> &amp; <code>Countershot</code>):</b> Incoming melee swings (even if dodged or blocked) open a 3-second spear/javelin <i>Riposte</i> window; incoming missiles open a 3-second <i>Countershot</i> return-fire window.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Setup &rarr; Payoff Cadence (<code>Sighted</code>):</b> Tactical openers (<i>Inner Sight</i>, <i>Impale</i>, <i>Poison Javelin</i>, elemental arrows) light up a 4-second window empowering payoff volleys, flurries, and <i>Javelin Barrage</i>.</li>
                <li style="margin-bottom:0;"><b class="d2-gold">Bow vs. Crossbow Siege Split:</b> Fast, Stamina-driven <b>Bows</b> for agile skirmishers vs. heavy <b>Crossbows</b> (<i>Siege Bolt</i>, <i>Ballista</i>) whose mechanical draw bypasses Stamina degradation &mdash; enabling a Heavy Armor Arbalest fighting behind 4-tier scaling <i>Valkyrie</i> and <i>Decoy</i>.</li>
              </ul>
            </td>
          </tr>
          <tr bgcolor="#120e0a">
            <td><b class="d2-bright-gold">v1.4.0</b><br><span class="d2-gold">The Druid</span><br><span class="d2-dim">30 Skills</span></td>
            <td><span style="display:inline-block;background:#1e1a14;border:1px solid #6b5839;color:#d4c3a3;font-size:11px;font-weight:bold;padding:2px 7px;border-radius:3px;">DESIGN DRAFTED</span></td>
            <td style="line-height:1.55;">
              <ul style="margin:0;padding-left:18px;">
                <li style="margin-bottom:4px;"><b class="d2-gold">Twin Stationary Totem Shrines:</b> Targetable, defensible battlefield anchors &mdash; a Lvl 24 <b>Portable Well</b> sustain shrine and a Lvl 32 <b>War Totem</b> granting party Stamina-Exemption and combat tempo.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Lean Co-Op Beasts &amp; <code>Regrowth</code> HoT:</b> Fewer, tougher animal companions tuned for Nightmare/Hell survivability and clean party screen readability, backed by active heal-over-time support and <i>Heartwood Strike</i>.</li>
                <li style="margin-bottom:0;"><b class="d2-gold">Distinct Shapeshifting Identities:</b> Short-duration, explosive <i>Rabid Death</i> Werewolf vs. immovable <i>Iron Bear</i> tank &mdash; with corpse-extended form loops and active Fire/Wind casting rhythms.</li>
              </ul>
            </td>
          </tr>
          <tr bgcolor="#17120c">
            <td><b class="d2-bright-gold">v1.5.0</b><br><span class="d2-gold">The Necromancer</span><br><span class="d2-dim">30 Skills &middot; 7/7 Complete</span></td>
            <td><span style="display:inline-block;background:#1e1a14;border:1px solid #6b5839;color:#d4c3a3;font-size:11px;font-weight:bold;padding:2px 7px;border-radius:3px;">DESIGN DRAFTED</span></td>
            <td style="line-height:1.55;">
              <ul style="margin:0;padding-left:18px;">
                <li style="margin-bottom:4px;"><b class="d2-gold">Battlefield Puppeteer &amp; AI-Manipulation Curses:</b> Tactical positioning and crowd-control Curses (<i>Wither Armor</i>, <i>Decrepify</i>, and tight-radius 1-Tier <i>Lower Resist</i> Magic Break capped at Neutral) paired with <i>Death&rsquo;s Command</i> swarm targeting.</li>
                <li style="margin-bottom:4px;"><b class="d2-gold">Deterministic <code>Conduction</code> Trio:</b> Tight, co-op-readable armies featuring a deterministic elemental trio (<i>Frost Mage</i> / <i>Storm Mage</i> / <i>Fire Golem</i>) that hooks directly into party Conduction combos.</li>
                <li style="margin-bottom:0;"><b class="d2-gold">Bone, Poison &amp; Diegetic Golem Crafting:</b> Intentional Bone/Poison/<i>Dark Pact</i> loops, re-tuned <i>Corpse Explosion</i>, and weapon-heft-scaled <i>Iron Golem</i> forging.</li>
              </ul>
            </td>
          </tr>
        </table>

        <!-- SHIPPED TODAY SUMMARY -->
        <table width="100%" border="1" cellpadding="7" cellspacing="0" bordercolor="#4a3c28" class="arreat-table" style="margin-bottom:16px;">
          <tr><th colspan="3" align="left" class="table-banner">SHIPPED &amp; LIVE TODAY (v{mod_version})</th></tr>
          <tr bgcolor="#1a140e" class="table-subhdr">
            <th align="left" width="22%">System / Class</th>
            <th align="left" width="16%">Status</th>
            <th align="left" width="62%">Highlights</th>
          </tr>
          <tr bgcolor="#120e0a">
            <td><a href="#class-pal" data-tab-link="tab-class-pal"><b class="d2-bright-gold">Paladin</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; 30 / 30 Live</span></td>
            <td>Aura Mana Devotion, 0-Mana recovery stances, Frontal Cleave <i>Vengeance</i>, Bouncing Chain <i>Blessed Hammer</i>, S-Curve Party <i>Conviction</i>, <i>Smite</i> + <i>Stun Fatigue</i>.</td>
          </tr>
          <tr bgcolor="#17120c">
            <td><a href="#class-bar" data-tab-link="tab-class-bar"><b class="d2-bright-gold">Barbarian</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; 30 / 30 Live</span></td>
            <td>Stamina Pendulum, <i>Bloodlust</i> Fatigue immunity, 2.0s shared Warcry cadence, <i>Shield Slam</i> + <i>Stun Fatigue</i>, <i>Frenzy</i> velocity cap.</td>
          </tr>
          <tr bgcolor="#120e0a">
            <td><a href="#class-ass" data-tab-link="tab-class-ass"><b class="d2-bright-gold">Assassin</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; 30 / 30 Live</span></td>
            <td>All-weapon Martial Arts, 15m Combo Orbs (hold to imbue / release AoE / spend into empowered Sentries), <i>Omnislash</i>.</td>
          </tr>
          <tr bgcolor="#17120c">
            <td><a href="#class-sor" data-tab-link="tab-class-sor"><b class="d2-bright-gold">Sorceress</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; 30 / 30 Live</span></td>
            <td>Fire / Lightning / Cold (10/10 each), 3 Elemental Stances, 3 Cross-Tree Passives (<i>Expansion</i> / <i>Stasis</i> / <i>Arc</i>), and 3-Passive <i>Conduction</i>.</td>
          </tr>
          <tr bgcolor="#120e0a">
            <td><a href="#overview" data-tab-link="tab-overview"><b class="d2-gold">Core Economy &amp; World</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; Live</span></td>
            <td>7 Gem/Skull families, 33 Semantic Runes, 7 Horadric Cube Recipes, Hidden Vendor-vs-Field item split (200% quadratic field affix boost + High Light Radius), Global Stamina &amp; Stun Fatigue, 2-Step Monster Affinities, 10-Slot Mercenaries.</td>
          </tr>
          <tr bgcolor="#17120c">
            <td><a href="#coop" data-tab-link="tab-coop"><b class="d2-gold">Launcher &amp; Campaign Modes</b></a></td>
            <td><span style="color:#78d98a;font-weight:bold;">&#10003; Live</span></td>
            <td>Scheduled <b>&#127942; Pilgrimage</b> &amp; <b>&#9876; Open Party</b> co-op, <b>&#129517; Expedition Mode</b> (Summoning Stone, no field WPs), <b>Heart of Darkness Ambience</b>, Instant Town Vendor Refresh, Hall of Heroes, rolling save backups &amp; 1-click updates.</td>
          </tr>
        </table>

        <!-- BACKBURNER / LAUNCHER & CAMPAIGN ENHANCEMENTS -->
        <div style="border:1px solid #4a3c28;background:#14100b;padding:12px 16px;margin:0;line-height:1.6;font-size:13px;color:#d8cbb8;">
          <div style="color:#d4af37;font-weight:bold;letter-spacing:0.5px;margin-bottom:6px;">FUTURE CAMPAIGN &amp; LAUNCHER ENHANCEMENTS (BACKBURNER)</div>
          <ul style="margin:0;padding-left:18px;">
            <li style="margin-bottom:5px;"><b class="d2-gold">Campaign-Seeded Biome Variety:</b> Optional per-campaign deterministic zone seeds so repeat Pilgrimages roll fresh, curated monster-archetype combinations across Acts.</li>
            <li style="margin-bottom:5px;"><b class="d2-gold">Hall of Heroes Playtime Chronicles:</b> Per-player playtime &amp; session-count tracking recorded permanently alongside every completed Pilgrimage entry.</li>
            <li style="margin-bottom:0;"><b class="d2-gold">Custom Hell Pilgrimage Starter Kits &amp; Social QoL:</b> Hand-tuned Hell-only starter kits, unlisted invite-code campaigns, and deeper Discord/D2RLoader quality-of-life automation.</li>
          </ul>
        </div>
      </div>
    </div>

    <div class="retro-footer">
      &#9876; <b>THE CASTALIA COMPENDIUM</b> &#9876; &nbsp;|&nbsp; Built for <i>Diablo II: Resurrected</i>
    </div>

  </td>
</tr>
</table>

<script type="text/javascript">
var D2_CALC_DATA = {calc_payload_json};
(function() {{
  var DATA = D2_CALC_DATA;
  var SKILLS = DATA.skills;
  var MISSILES = DATA.missiles;

  // Allocated points per raw skill name: {{ "Sacrifice": 0, ... }}
  var alloc = {{}};
  var skillsByCls = {{ pal: [], bar: [], ass: [], sor: [] }};
  for (var k in SKILLS) {{
    if (Object.prototype.hasOwnProperty.call(SKILLS, k)) {{
      alloc[k] = 0;
      var c = SKILLS[k].cls;
      if (skillsByCls[c]) skillsByCls[c].push(SKILLS[k]);
    }}
  }}

  function tieredVal(arr, lvl) {{
    if (!arr || !arr.length) return 0;
    var b = arr[0] || 0;
    var d1 = arr[1] || 0, d2 = arr[2] || 0, d3 = arr[3] || 0, d4 = arr[4] || 0, d5 = arr[5] || 0;
    return b
      + Math.max(0, Math.min(lvl, 8) - 1) * d1
      + Math.max(0, Math.min(lvl, 16) - 8) * d2
      + Math.max(0, Math.min(lvl, 22) - 16) * d3
      + Math.max(0, Math.min(lvl, 28) - 22) * d4
      + Math.max(0, lvl - 28) * d5;
  }}

  function tieredLen(arr, lvl) {{
    if (!arr || !arr.length) return 0;
    var b = arr[0] || 0, d1 = arr[1] || 0, d2 = arr[2] || 0, d3 = arr[3] || 0;
    return b
      + Math.max(0, Math.min(lvl, 8) - 1) * d1
      + Math.max(0, Math.min(lvl, 16) - 8) * d2
      + Math.max(0, lvl - 16) * d3;
  }}

  // Recursive-descent D2R integer expression parser (with Math.trunc on '/')
  function evalArith(str, env) {{
    var pos = 0;
    var n = str.length;
    function skipWS() {{ while (pos < n && str.charCodeAt(pos) <= 32) pos++; }}

    function parseTernary() {{
      var cond = parseCmp();
      skipWS();
      if (pos < n && str.charAt(pos) === '?') {{
        pos++;
        var tVal = parseTernary();
        skipWS();
        if (pos < n && str.charAt(pos) === ':') pos++;
        var fVal = parseTernary();
        return cond ? tVal : fVal;
      }}
      return cond;
    }}

    function parseCmp() {{
      var left = parseAdd();
      while (true) {{
        skipWS();
        if (str.substr(pos, 2) === '>=') {{ pos += 2; left = (left >= parseAdd()) ? 1 : 0; }}
        else if (str.substr(pos, 2) === '<=') {{ pos += 2; left = (left <= parseAdd()) ? 1 : 0; }}
        else if (str.substr(pos, 2) === '==') {{ pos += 2; left = (left === parseAdd()) ? 1 : 0; }}
        else if (str.substr(pos, 2) === '!=') {{ pos += 2; left = (left !== parseAdd()) ? 1 : 0; }}
        else if (pos < n && str.charAt(pos) === '>') {{ pos++; left = (left > parseAdd()) ? 1 : 0; }}
        else if (pos < n && str.charAt(pos) === '<') {{ pos++; left = (left < parseAdd()) ? 1 : 0; }}
        else break;
      }}
      return left;
    }}

    function parseAdd() {{
      var left = parseMul();
      while (true) {{
        skipWS();
        var ch = str.charAt(pos);
        if (ch === '+') {{ pos++; left = left + parseMul(); }}
        else if (ch === '-') {{ pos++; left = left - parseMul(); }}
        else break;
      }}
      return left;
    }}

    function parseMul() {{
      var left = parseUnary();
      while (true) {{
        skipWS();
        var ch = str.charAt(pos);
        if (ch === '*') {{ pos++; left = left * parseUnary(); }}
        else if (ch === '/') {{
          pos++;
          var r = parseUnary();
          left = r !== 0 ? Math.trunc(left / r) : 0;
        }}
        else break;
      }}
      return left;
    }}

    function parseUnary() {{
      skipWS();
      if (pos < n && str.charAt(pos) === '+') {{ pos++; return parseUnary(); }}
      if (pos < n && str.charAt(pos) === '-') {{ pos++; return -parseUnary(); }}
      return parsePrimary();
    }}

    function parsePrimary() {{
      skipWS();
      if (pos < n && str.charAt(pos) === '(') {{
        pos++;
        var v = parseTernary();
        skipWS();
        if (pos < n && str.charAt(pos) === ')') pos++;
        return v;
      }}
      var start = pos;
      if (pos < n && str.charCodeAt(pos) >= 48 && str.charCodeAt(pos) <= 57) {{
        while (pos < n && str.charCodeAt(pos) >= 48 && str.charCodeAt(pos) <= 57) pos++;
        return parseInt(str.slice(start, pos), 10) || 0;
      }}
      while (pos < n && /[A-Za-z0-9_]/.test(str.charAt(pos))) pos++;
      var ident = str.slice(start, pos);
      skipWS();
      if (pos < n && str.charAt(pos) === '(') {{
        pos++;
        var args = [];
        skipWS();
        if (pos < n && str.charAt(pos) !== ')') {{
          args.push(parseTernary());
          skipWS();
          while (pos < n && str.charAt(pos) === ',') {{
            pos++;
            args.push(parseTernary());
            skipWS();
          }}
        }}
        if (pos < n && str.charAt(pos) === ')') pos++;
        if (ident === 'min') return Math.min(args[0] || 0, args[1] || 0);
        if (ident === 'max') return Math.max(args[0] || 0, args[1] || 0);
        return 0;
      }}
      return Object.prototype.hasOwnProperty.call(env, ident) ? env[ident] : 0;
    }}

    return parseTernary() | 0;
  }}

  function evalSkillExpr(sk, expr, lvl, depth) {{
    if (!expr || (depth || 0) > 10) return 0;
    var d = depth || 0;
    var e = String(expr).trim();
    if (!e) return 0;

    e = e.replace(/skill\\('([^']+)'\\.[A-Za-z0-9_]+\\)/g, function(_, nm) {{
      if (nm.toLowerCase() === sk.rawName.toLowerCase()) return String(lvl);
      for (var rk in alloc) {{
        if (rk.toLowerCase() === nm.toLowerCase()) return String(alloc[rk] || 0);
      }}
      return "0";
    }});

    e = e.replace(/miss\\('([^']+)'\\.[A-Za-z0-9_]+\\)/g, function(_, mn) {{
      var mr = MISSILES[mn.toLowerCase()];
      if (!mr) return "0";
      var baseR = evalSkillExpr(sk, mr.Range || "0", lvl, d + 1);
      return String(baseR + (lvl - 1) * (mr.LevRange || 0));
    }});

    e = e.replace(/stat\\('([^']+)'\\.[A-Za-z0-9_]+\\)/g, function(_, st) {{
      var s = st.toLowerCase();
      return (s === "stamina" || s === "maxstamina" || s === "mana" || s === "maxmana") ? "256" : "0";
    }});

    var P = sk.Params;
    function ln(a, b) {{ return (P[a - 1] || 0) + (lvl - 1) * (P[b - 1] || 0); }}
    function dm(a, b) {{
      var pa = P[a - 1] || 0, pb = P[b - 1] || 0;
      return Math.trunc((110 * lvl) * (pb - pa) / (100 * (lvl + 6))) + pa;
    }}

    var hs = sk.HitShift || 8;
    var rawEmin = tieredVal(sk.EMin, lvl);
    var rawEmax = tieredVal(sk.EMax, lvl);
    var rawPmin = tieredVal(sk.MinDam, lvl);
    var rawPmax = tieredVal(sk.MaxDam, lvl);
    var needEsym = (e.indexOf("enma") !== -1 || e.indexOf("exma") !== -1 || e.indexOf("enms") !== -1 || e.indexOf("exms") !== -1 || e.indexOf("m1") !== -1 || e.indexOf("m2") !== -1 || e.indexOf("m3") !== -1);
    var needPsym = (e.indexOf("pnma") !== -1 || e.indexOf("pxma") !== -1 || e.indexOf("m1na") !== -1 || e.indexOf("m1xa") !== -1 || e.indexOf("m2na") !== -1 || e.indexOf("m2xa") !== -1 || e.indexOf("m3na") !== -1 || e.indexOf("m3xa") !== -1);
    var esym = (needEsym && sk.EDmgSymPerCalc && d < 6) ? evalSkillExpr(sk, sk.EDmgSymPerCalc, lvl, d + 1) : 0;
    var psym = (needPsym && sk.DmgSymPerCalc && d < 6) ? evalSkillExpr(sk, sk.DmgSymPerCalc, lvl, d + 1) : 0;
    var enms = Math.trunc((rawEmin << hs) * (100 + esym) / 100);
    var exms = Math.trunc((rawEmax << hs) * (100 + esym) / 100);
    var enma = enms >> 8;
    var exma = exms >> 8;
    var pnma = Math.trunc(((rawPmin << hs) >> 8) * (100 + psym) / 100);
    var pxma = Math.trunc(((rawPmax << hs) >> 8) * (100 + psym) / 100);

    var elen = tieredLen(sk.ELen, lvl);
    var lsym = (sk.ELenSymPerCalc && d < 4) ? evalSkillExpr(sk, sk.ELenSymPerCalc, lvl, d + 1) : 0;
    var edln = Math.trunc(elen * (100 + lsym) / 100);

    var mShift = sk.manashift || 8;
    var usmc = Math.max((sk.minmana || 0) << 8, ((sk.mana || 0) + (lvl - 1) * (sk.lvlmana || 0)) << mShift);
    var toht = (sk.ToHitCalc && d < 4)
      ? evalSkillExpr(sk, sk.ToHitCalc, lvl, d + 1)
      : ((sk.ToHit || 0) + (lvl - 1) * (sk.LevToHit || 0));

    var env = {{
      lvl: lvl, blvl: lvl,
      ln12: ln(1, 2), ln34: ln(3, 4), ln56: ln(5, 6), ln78: ln(7, 8),
      dm12: dm(1, 2), dm34: dm(3, 4), dm56: dm(5, 6), dm78: dm(7, 8), dm91: dm(9, 10),
      usmc: usmc, toht: toht,
      enma: enma, exma: exma, enms: enms, exms: exms,
      edns: rawEmin << hs, edxs: rawEmax << hs,
      pnma: pnma, pxma: pxma,
      elen: elen, edln: edln,
      len: (e.indexOf("len") !== -1 && d < 4) ? evalSkillExpr(sk, sk.auralencalc, lvl, d + 1) : 0,
      madm: ln(3, 4), math: ln(1, 2), mapi: dm(7, 8), manc: dm(9, 10)
    }};
    for (var pi = 1; pi <= 12; pi++) env["par" + pi] = P[pi - 1] || 0;

    for (var mi = 1; mi <= 3; mi++) {{
      var mname = (sk.descmissiles && sk.descmissiles[mi - 1]) || "";
      var mr = MISSILES[mname] || {{}};
      var mhs = mr.HitShift || 8;
      var memin = tieredVal(mr.EMin, lvl);
      var memax = tieredVal(mr.EMax, lvl);
      var mpmin = tieredVal(mr.MinDam, lvl);
      var mpmax = tieredVal(mr.MaxDam, lvl);
      env["m" + mi + "en"] = Math.trunc(((memin << mhs) >> 8) * (100 + esym) / 100);
      env["m" + mi + "ex"] = Math.trunc(((memax << mhs) >> 8) * (100 + esym) / 100);
      env["m" + mi + "na"] = Math.trunc(((memin || mpmin) << mhs) * (100 + (esym || psym)) / 100);
      env["m" + mi + "xa"] = Math.trunc(((memax || mpmax) << mhs) * (100 + (esym || psym)) / 100);
    }}

    for (var ci = 1; ci <= 6; ci++) {{
      var ck = "clc" + ci;
      if (e.indexOf(ck) !== -1 && d < 8) {{
        env[ck] = evalSkillExpr(sk, sk.Calcs[ci - 1] || "", lvl, d + 1);
      }}
    }}

    return evalArith(e, env);
  }}

  function fmtNum(v) {{
    if (Math.abs(v - Math.round(v)) < 0.05) return String(Math.round(v));
    return v.toFixed(1);
  }}

  function subSignedSingle(tmpl, valStr) {{
    var m = tmpl.match(/([+-]?)(%\\+?d)(%?)/);
    if (!m) return tmpl + " " + valStr;
    var lead = m[1], ph = m[2], pct = m[3];
    var sign = lead || (ph === "%+d" ? "+" : "");
    var s = String(valStr);
    if (sign === "+" && s.charAt(0) !== "+" && s.charAt(0) !== "-") s = "+" + s + pct;
    else if (sign === "-" && s.charAt(0) !== "-") s = "-" + s + pct;
    else s = s + pct;
    return tmpl.slice(0, m.index) + s + tmpl.slice(m.index + m[0].length);
  }}

  function renderSingleLevelLine(sk, lnObj, lvl) {{
    var fn = lnObj.fn, ta = lnObj.ta || "", tb = lnObj.tb || "", ca = lnObj.ca || "", cb = lnObj.cb || "";
    if (fn === "18") return ta;
    if (fn === "40") return "";
    if (fn === "76") {{
      var v = evalSkillExpr(sk, ca, lvl);
      var body = ta.replace(/%%/g, "%").replace("%s", tb);
      return subSignedSingle(body, String(v));
    }}
    if (fn === "77") {{
      var va = evalSkillExpr(sk, ca, lvl);
      var vb = evalSkillExpr(sk, cb, lvl);
      var b77 = ta.replace(/%%/g, "%").replace("%s", tb);
      b77 = b77.replace(/%\\+?d/, (b77.indexOf("%+d") !== -1 && va >= 0 ? "+" : "") + va);
      b77 = b77.replace(/%\\+?d/, String(vb));
      return b77;
    }}
    if (fn === "13") {{
      var v13 = 100 + evalSkillExpr(sk, ca, lvl);
      return subSignedSingle(ta.replace(/%%/g, "%"), String(v13));
    }}
    if (fn === "36") {{
      var n = evalSkillExpr(sk, ca, lvl);
      var d = evalSkillExpr(sk, cb, lvl) || 1;
      var f = fmtNum(n / d);
      var tmpl36 = (tb || ta).replace(/%%/g, "%");
      return subSignedSingle(tmpl36, f);
    }}
    if (fn === "74") {{
      var v74 = evalSkillExpr(sk, ca, lvl);
      if (v74 === 0) return "";
      return subSignedSingle(ta.replace(/%%/g, "%"), String(v74));
    }}
    if (fn === "75") {{
      var a = evalSkillExpr(sk, ca, lvl);
      var b = evalSkillExpr(sk, cb, lvl);
      if (a === 0 && b === 0) return "";
      var tmpl75 = ta.replace(/%%/g, "%");
      var mr = tmpl75.match(/([+-]?)(%\\+?d)-(%\\+?d)(%?)/);
      if (mr) {{
        var lead = mr[1], ph1 = mr[2], ph2 = mr[3], pct = mr[4];
        var sign = lead || ((ph1 === "%+d" || ph2 === "%+d") ? "+" : "");
        var r = (a !== b) ? (sign + a + "-" + b + pct) : (sign + a + pct);
        return tmpl75.slice(0, mr.index) + r + tmpl75.slice(mr.index + mr[0].length);
      }}
      var out = subSignedSingle(tmpl75, String(a));
      out = subSignedSingle(out, String(b));
      return out;
    }}
    return "";
  }}

  function getSkillLevelLines(sk, lvl) {{
    var lines = [];
    for (var i = 0; i < sk.descLines.length; i++) {{
      var s = renderSingleLevelLine(sk, sk.descLines[i], lvl);
      if (s && lines.indexOf(s) === -1) lines.push(s);
    }}
    if (!lines.length) {{
      if (sk.EMin && (sk.EMin[0] || sk.EMax[0])) {{
        var etMap = {{ fire: "Fire", ltng: "Lightning", cold: "Cold", mag: "Magic", pois: "Poison" }};
        var elbl = etMap[sk.EType] || "Elemental";
        var emin = evalSkillExpr(sk, "enma", lvl);
        var emax = evalSkillExpr(sk, "exma", lvl);
        lines.push(elbl + " Damage: " + emin + "-" + emax);
      }}
      if (sk.mana) {{
        var u = fmtNum(evalSkillExpr(sk, "usmc", lvl) / 256);
        lines.push("Mana Cost: " + u);
      }}
    }}
    return lines;
  }}

  function getPrimaryShortStat(sk, lvl) {{
    var lines = getSkillLevelLines(sk, lvl);
    if (!lines.length) return "";
    // Prefer a damage / main effect line over Mana Cost / Duration / Radius / Delay
    var chosen = lines[0];
    for (var i = 0; i < lines.length; i++) {{
      var ln = lines[i];
      if (!/^(Mana Cost|Duration|Blaze Duration|Radius|Range|Casting Delay|Minimum Mana)/i.test(ln)) {{
        chosen = ln;
        break;
      }}
    }}
    return chosen
      .replace(/Physical Damage Received Reduced by /i, "DR ")
      .replace(/Physical Damage Reduced by /i, "DR ")
      .replace(/to Monster Defense Per Hit/i, "Mon Def")
      .replace(/Lightning Damage:/i, "Ltng:")
      .replace(/Magic Damage:/i, "Magic:")
      .replace(/Cold Damage:/i, "Cold:")
      .replace(/Fire Damage:/i, "Fire:")
      .replace(/Poison Damage:/i, "Pois:")
      .replace(/Attack Rating:/i, "AR:")
      .replace(/Enhanced Damage/i, "ED")
      .replace(/Damage:/i, "Dmg:")
      .replace(/Defense:/i, "Def:");
  }}

  var charLevels = {{ pal: 1, bar: 1, ass: 1, sor: 1 }};
  var charWps = {{ pal: "a1n", bar: "a1n", ass: "a1n", sor: "a1n" }};

  function questSkillPointsForWp(wpCode) {{
    var wp = parseWpCode(wpCode);
    var qSk = 0;
    for (var d = 0; d <= wp.diff; d++) {{
      var compUpto = (d < wp.diff) ? 5 : (wp.full ? wp.act : (wp.act - 1));
      if (compUpto >= 1) qSk += 1; // Den of Evil
      if (compUpto >= 2) qSk += 1; // Radament
      if (compUpto >= 4) qSk += 2; // Izual
    }}
    return qSk;
  }}

  function maxSkillRankForCharLevel(sk, clvl) {{
    if (clvl < sk.reqlevel) return 0;
    return Math.min(sk.maxlvl, clvl - sk.reqlevel + 1);
  }}

  function getClassTotals(cls) {{
    var list = skillsByCls[cls] || [];
    var clvl = charLevels[cls] || 1;
    var wpCode = charWps[cls] || "a1n";
    var total = 0;
    var byPage = {{ 1: 0, 2: 0, 3: 0 }};
    var highestReq = 1;
    var minReqClvl = 1;
    var overCapSkills = [];
    for (var i = 0; i < list.length; i++) {{
      var sk = list[i];
      var pts = alloc[sk.rawName] || 0;
      total += pts;
      byPage[sk.page] = (byPage[sk.page] || 0) + pts;
      if (pts > 0) {{
        if (sk.reqlevel > highestReq) highestReq = sk.reqlevel;
        var neededClvl = sk.reqlevel + pts - 1;
        if (neededClvl > minReqClvl) minReqClvl = neededClvl;
        var cap = maxSkillRankForCharLevel(sk, clvl);
        if (pts > cap) {{
          overCapSkills.push({{ name: sk.name, pts: pts, cap: cap, neededClvl: neededClvl }});
        }}
      }}
    }}
    var lvlPts = (clvl - 1) * 2;
    var questPts = questSkillPointsForWp(wpCode);
    var maxPts = Math.min(255, lvlPts + questPts);
    var rem = maxPts - total;
    return {{
      total: total,
      clvl: clvl,
      wpCode: wpCode,
      lvlPts: lvlPts,
      questPts: questPts,
      maxPts: maxPts,
      rem: rem,
      highestReq: highestReq,
      minReqClvl: minReqClvl,
      overCapSkills: overCapSkills,
      byPage: byPage
    }};
  }}

  function checkCanAdd(sk) {{
    var pts = alloc[sk.rawName] || 0;
    if (pts >= sk.maxlvl) {{
      return {{ ok: false, reason: sk.name + " is already at Maximum Level (" + sk.maxlvl + ")." }};
    }}
    var tots = getClassTotals(sk.cls);
    if (tots.clvl < sk.reqlevel) {{
      return {{
        ok: false,
        reason: "Requires Character Level " + sk.reqlevel + " (raise Character Level above)."
      }};
    }}
    var lvlCap = maxSkillRankForCharLevel(sk, tots.clvl);
    if (pts >= lvlCap) {{
      var nextClvl = sk.reqlevel + pts;
      return {{
        ok: false,
        reason: sk.name + " is capped at Level " + lvlCap + " for Character Level " + tots.clvl + " (requires Character Level " + nextClvl + " for Level " + (pts + 1) + ")."
      }};
    }}
    var missingReqs = [];
    for (var i = 0; i < sk.reqskills.length; i++) {{
      var rq = sk.reqskills[i];
      if ((alloc[rq] || 0) < 1) {{
        missingReqs.push(SKILLS[rq] ? SKILLS[rq].name : rq);
      }}
    }}
    if (missingReqs.length > 0) {{
      return {{ ok: false, reason: "Requires Prerequisite: " + missingReqs.join(", ") }};
    }}
    if (tots.rem <= 0) {{
      return {{
        ok: false,
        reason: "No unspent skill points remaining (raise Character Level or remove points)."
      }};
    }}
    return {{ ok: true, reason: "" }};
  }}

  function checkCanRemove(sk) {{
    var pts = alloc[sk.rawName] || 0;
    if (pts <= 0) return {{ ok: false, reason: "" }};
    var list = skillsByCls[sk.cls] || [];
    if (pts === 1) {{
      for (var i = 0; i < list.length; i++) {{
        var other = list[i];
        if ((alloc[other.rawName] || 0) > 0 && other.reqskills.indexOf(sk.rawName) !== -1) {{
          return {{ ok: false, reason: "Cannot remove last point: required by " + other.name + "." }};
        }}
      }}
    }}
    return {{ ok: true, reason: "" }};
  }}

  function setClassMessage(cls, text, isWarn) {{
    var el = document.getElementById("calc-msg-" + cls);
    if (!el) return;
    el.textContent = text;
    el.className = isWarn ? "calc-msg warn" : "calc-msg";
  }}

  function updateClassUI(cls) {{
    var tots = getClassTotals(cls);
    var clvlEl = document.getElementById("calc-clvl-" + cls);
    var wpEl = document.getElementById("calc-wp-" + cls);
    var ptsEl = document.getElementById("calc-pts-" + cls);
    var remEl = document.getElementById("calc-rem-" + cls);
    var maxPtsEl = document.getElementById("calc-maxpts-" + cls);
    var breakdownEl = document.getElementById("calc-pts-breakdown-" + cls);
    if (clvlEl && document.activeElement !== clvlEl) clvlEl.value = String(tots.clvl);
    if (wpEl && wpEl.value !== tots.wpCode) wpEl.value = tots.wpCode;
    if (ptsEl) ptsEl.textContent = String(tots.total);
    if (maxPtsEl) maxPtsEl.textContent = String(tots.maxPts);
    if (breakdownEl) breakdownEl.textContent = "(" + tots.lvlPts + " lvl + " + tots.questPts + " quest)";
    if (remEl) {{
      remEl.textContent = String(tots.rem);
      if (tots.rem < 0) remEl.classList.add("calc-over-budget");
      else remEl.classList.remove("calc-over-budget");
    }}

    for (var pg = 1; pg <= 3; pg++) {{
      var tpEl = document.getElementById("tree-pts-" + cls + "-" + pg);
      if (tpEl) tpEl.textContent = "(" + (tots.byPage[pg] || 0) + " pts)";
    }}

    var gatesWrap = document.getElementById("calc-gates-" + cls);
    if (gatesWrap) {{
      var pills = gatesWrap.querySelectorAll(".gate-pill");
      for (var g = 0; g < pills.length; g++) {{
        var gateLvl = parseInt(pills[g].getAttribute("data-gate") || "1", 10);
        if (tots.clvl >= gateLvl) pills[g].classList.add("unlocked");
        else pills[g].classList.remove("unlocked");
      }}
    }}

    var list = skillsByCls[cls] || [];
    for (var i = 0; i < list.length; i++) {{
      var sk = list[i];
      var pts = alloc[sk.rawName] || 0;
      var slotEl = document.getElementById("slot-" + sk.anchor);
      var badgeEl = document.getElementById("badge-" + sk.anchor);
      var liveEl = document.getElementById("livestat-" + sk.anchor);
      var tblPill = document.getElementById("tbl-pill-" + sk.anchor);
      var tblLive = document.getElementById("tbl-live-" + sk.anchor);

      if (badgeEl) badgeEl.textContent = String(pts);

      var canAdd = checkCanAdd(sk).ok;
      if (slotEl) {{
        slotEl.classList.remove("state-locked", "state-avail", "state-alloc");
        if (pts > 0) slotEl.classList.add("state-alloc");
        else if (canAdd) slotEl.classList.add("state-avail");
        else slotEl.classList.add("state-locked");
      }}

      if (pts > 0) {{
        var shortStat = getPrimaryShortStat(sk, pts);
        if (liveEl) liveEl.textContent = shortStat;
        if (tblPill) tblPill.textContent = "Allocated: Lvl " + pts + "/" + sk.maxlvl;
        if (tblLive) {{
          var curLines = getSkillLevelLines(sk, pts);
          tblLive.innerHTML = '<b class="d2-bright-gold">Current Allocated Level ' + pts + ':</b> <span class="d2-blue">' + curLines.join(" &nbsp;&bull;&nbsp; ") + '</span>';
        }}
      }} else {{
        if (liveEl) liveEl.textContent = "";
        if (tblPill) tblPill.textContent = "";
        if (tblLive) tblLive.innerHTML = "";
      }}
    }}
  }}

  var activeSlot = null;

  function renderTooltipForSlot(slotEl) {{
    if (!slotEl) return;
    var rawName = slotEl.getAttribute("data-skill") || "";
    var sk = SKILLS[rawName];
    if (!sk) return;

    var pts = alloc[rawName] || 0;
    var tots = getClassTotals(sk.cls);

    ttName.innerHTML = sk.name + (pts > 0
      ? ' <span class="d2-bright-gold">(Level ' + pts + '/' + sk.maxlvl + ')</span>'
      : ' <span class="d2-dim">(Unallocated)</span>');

    var lvlOk = tots.clvl >= sk.reqlevel;
    var lvlHtml = '<span class="' + (lvlOk ? 'd2-green' : 'd2-red') + '">Required Level: ' + sk.reqlevel + '</span>';
    var prereqParts = [];
    for (var i = 0; i < sk.reqskills.length; i++) {{
      var rq = sk.reqskills[i];
      var rqName = SKILLS[rq] ? SKILLS[rq].name : rq;
      var rqOk = (alloc[rq] || 0) >= 1;
      prereqParts.push('<span class="' + (rqOk ? 'd2-green' : 'd2-red') + '">' + rqName + '</span>');
    }}
    var prereqHtml = prereqParts.length ? (" | Prereqs: " + prereqParts.join(", ")) : "";
    ttMeta.innerHTML = lvlHtml + prereqHtml;

    var htmlBlocks = [];
    if (sk.lore) {{
      htmlBlocks.push('<div style="color:#d8ccb8; margin-bottom:5px;">' + sk.lore + '</div>');
    }}

    if (pts === 0) {{
      var firstLines = getSkillLevelLines(sk, 1);
      if (firstLines.length) {{
        htmlBlocks.push('<div style="color:#f0d890; font-weight:bold; margin-top:4px;">First Level (Level 1):</div>');
        htmlBlocks.push('<div style="color:#78a8ff;">' + firstLines.join("<br>") + '</div>');
      }}
    }} else {{
      var curLines = getSkillLevelLines(sk, pts);
      if (curLines.length) {{
        htmlBlocks.push('<div style="color:#f0d890; font-weight:bold; margin-top:4px;">Current Skill Level (' + pts + '):</div>');
        htmlBlocks.push('<div style="color:#78a8ff;">' + curLines.join("<br>") + '</div>');
      }}
      if (pts < sk.maxlvl) {{
        var nextLines = getSkillLevelLines(sk, pts + 1);
        if (nextLines.length) {{
          htmlBlocks.push('<div style="color:#a8987e; font-weight:bold; margin-top:5px;">Next Level (' + (pts + 1) + '):</div>');
          htmlBlocks.push('<div style="color:#8ca8d8;">' + nextLines.join("<br>") + '</div>');
        }}
      }}
    }}

    var synOut = [];
    for (var s = 0; s < sk.synLines.length; s++) {{
      var sl = renderSingleLevelLine(sk, sk.synLines[s], Math.max(1, pts));
      if (sl) synOut.push(sl);
    }}
    if (synOut.length) {{
      htmlBlocks.push('<div style="color:#00e600; margin-top:6px; font-size:10px;"><b>Synergies:</b><br>' + synOut.join("<br>") + '</div>');
    }}

    var check = checkCanAdd(sk);
    if (!check.ok && pts < sk.maxlvl) {{
      htmlBlocks.push('<div style="color:#ff6b6b; margin-top:5px; font-size:10px;">' + check.reason + '</div>');
    }} else if (pts < sk.maxlvl) {{
      htmlBlocks.push('<div style="color:#8c8270; margin-top:5px; font-size:10px;">Left-Click: +1 pt (Shift: +5) &nbsp;|&nbsp; Right-Click: -1 pt</div>');
    }}

    ttDesc.innerHTML = htmlBlocks.join("");
  }}

  var tt = document.getElementById('d2-tooltip');
  var ttName = document.getElementById('tt-name');
  var ttMeta = document.getElementById('tt-meta');
  var ttDesc = document.getElementById('tt-desc');
  var slots = document.querySelectorAll('.tree-icon-slot');

  for (var i = 0; i < slots.length; i++) {{
    slots[i].addEventListener('mouseenter', function(e) {{
      activeSlot = this;
      renderTooltipForSlot(this);
      tt.style.display = 'block';
    }});
    slots[i].addEventListener('mousemove', function(e) {{
      var x = e.clientX + 16;
      var y = e.clientY + 16;
      if (x + 380 > window.innerWidth) x = e.clientX - 386;
      if (y + tt.offsetHeight + 20 > window.innerHeight) y = Math.max(8, e.clientY - tt.offsetHeight - 12);
      tt.style.left = x + 'px';
      tt.style.top = y + 'px';
    }});
    slots[i].addEventListener('mouseleave', function() {{
      activeSlot = null;
      tt.style.display = 'none';
    }});
    slots[i].addEventListener('click', function(e) {{
      e.preventDefault();
      var rawName = this.getAttribute('data-skill') || '';
      var sk = SKILLS[rawName];
      if (!sk) return;
      var count = e.shiftKey ? 5 : 1;
      var added = 0;
      var lastCheck = {{ ok: true, reason: "" }};
      for (var c = 0; c < count; c++) {{
        lastCheck = checkCanAdd(sk);
        if (!lastCheck.ok) break;
        alloc[rawName] = (alloc[rawName] || 0) + 1;
        added++;
      }}
      if (added > 0) {{
        var tots = getClassTotals(sk.cls);
        setClassMessage(sk.cls, sk.name + " -> Level " + alloc[rawName] + " (" + tots.rem + " pts remaining)", false);
        updateClassUI(sk.cls);
        renderTooltipForSlot(this);
      }} else if (lastCheck.reason) {{
        setClassMessage(sk.cls, lastCheck.reason, true);
        renderTooltipForSlot(this);
      }}
    }});
    slots[i].addEventListener('contextmenu', function(e) {{
      e.preventDefault();
      var rawName = this.getAttribute('data-skill') || '';
      var sk = SKILLS[rawName];
      if (!sk) return;
      var count = e.shiftKey ? 5 : 1;
      var removed = 0;
      var lastCheck = {{ ok: true, reason: "" }};
      for (var c = 0; c < count; c++) {{
        lastCheck = checkCanRemove(sk);
        if (!lastCheck.ok) break;
        alloc[rawName] = (alloc[rawName] || 0) - 1;
        removed++;
      }}
      if (removed > 0) {{
        var tots = getClassTotals(sk.cls);
        setClassMessage(sk.cls, "Removed point from " + sk.name + " (" + tots.rem + " pts remaining)", false);
        updateClassUI(sk.cls);
        renderTooltipForSlot(this);
      }} else if (lastCheck.reason) {{
        setClassMessage(sk.cls, lastCheck.reason, true);
        renderTooltipForSlot(this);
      }}
    }});
  }}

  function refreshCalcStatusMessage(cls) {{
    var tots = getClassTotals(cls);
    if (tots.rem < 0) {{
      setClassMessage(cls, "Over budget by " + (-tots.rem) + " pts at Level " + tots.clvl + " (raise level/act or remove points).", true);
    }} else if (tots.overCapSkills.length > 0) {{
      var bad = tots.overCapSkills[0];
      setClassMessage(cls, bad.name + " (Lvl " + bad.pts + ") requires Character Level " + bad.neededClvl + " (max Lvl " + bad.cap + " at Char Level " + tots.clvl + ").", true);
    }} else {{
      setClassMessage(cls, "Lvl " + tots.clvl + " (" + tots.wpCode + "): " + tots.rem + " / " + tots.maxPts + " pts available (" + tots.lvlPts + " lvl + " + tots.questPts + " quest) — " + tierLabelForLevel(tots.clvl), false);
    }}
  }}

  function applyCharLevel(cls, rawVal) {{
    var v = parseInt(rawVal, 10);
    if (isNaN(v)) return;
    if (v < 1) v = 1;
    if (v > 99) v = 99;
    charLevels[cls] = v;
    updateClassUI(cls);
    refreshCalcStatusMessage(cls);
  }}

  function applyCharWp(cls, wpVal) {{
    charWps[cls] = wpVal || "a1n";
    updateClassUI(cls);
    refreshCalcStatusMessage(cls);
  }}

  var clvlInputs = document.querySelectorAll('.calc-clvl-input');
  for (var li = 0; li < clvlInputs.length; li++) {{
    clvlInputs[li].addEventListener('input', function() {{
      var cls = this.getAttribute('data-clvl-cls') || '';
      applyCharLevel(cls, this.value);
    }});
    clvlInputs[li].addEventListener('blur', function() {{
      var cls = this.getAttribute('data-clvl-cls') || '';
      var v = parseInt(this.value, 10);
      if (isNaN(v) || v < 1) v = 1;
      if (v > 99) v = 99;
      this.value = String(v);
      applyCharLevel(cls, v);
    }});
  }}

  var wpSelects = document.querySelectorAll('.calc-wp-select');
  for (var wi = 0; wi < wpSelects.length; wi++) {{
    wpSelects[wi].addEventListener('change', function() {{
      var cls = this.getAttribute('data-wp-cls') || '';
      applyCharWp(cls, this.value);
    }});
  }}

  var resetBtns = document.querySelectorAll('.calc-reset-btn[data-reset-cls]');
  for (var r = 0; r < resetBtns.length; r++) {{
    resetBtns[r].addEventListener('click', function() {{
      var cls = this.getAttribute('data-reset-cls') || '';
      var list = skillsByCls[cls] || [];
      for (var k = 0; k < list.length; k++) {{
        alloc[list[k].rawName] = 0;
      }}
      updateClassUI(cls);
      var tots = getClassTotals(cls);
      setClassMessage(cls, "All skills reset — " + tots.maxPts + " skill points available (" + tots.lvlPts + " lvl + " + tots.questPts + " quest).", false);
    }});
  }}

  var copyPathBtns = document.querySelectorAll('.calc-copy-path-btn');
  for (var cp = 0; cp < copyPathBtns.length; cp++) {{
    copyPathBtns[cp].addEventListener('click', function() {{
      var btn = this;
      var winPath = "%USERPROFILE%\\\\Saved Games\\\\Diablo II Resurrected\\\\mods\\\\castalia";
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(winPath);
      }}
      btn.textContent = "✓ Copied Save Path!";
      setTimeout(function() {{ btn.innerHTML = "&#128203; Save Path"; }}, 3000);
    }});
  }}

  var BLOCKED_UI_NAMES = {{
    pal: 1, pally: 1, pala: 1, paladin: 1,
    bar: 1, barb: 1, barbarian: 1,
    ass: 1, assa: 1, assin: 1, sin: 1, assassin: 1,
    sor: 1, sorc: 1, sorceress: 1,
    ama: 1, zon: 1, amazon: 1,
    nec: 1, necro: 1, necromancer: 1,
    dru: 1, druid: 1, warlock: 1,
    castalia: 1, test: 1, hero: 1, player: 1, char: 1, character: 1, name: 1
  }};

  var dlBtns = document.querySelectorAll('.calc-download-btn[data-dl-cls]');
  for (var db = 0; db < dlBtns.length; db++) {{
    dlBtns[db].addEventListener('click', async function() {{
      var cls = this.getAttribute('data-dl-cls') || 'pal';
      var nameEl = document.getElementById('calc-name-' + cls);
      var cleanName = sanitizeCharName(nameEl ? nameEl.value : '');
      if (cleanName.length < 2) {{
        setClassMessage(cls, "Please enter a unique character name (2–15 letters) before downloading.", true);
        if (nameEl) nameEl.focus();
        return;
      }}
      var normName = cleanName.toLowerCase().replace(/[_-]/g, '');
      if (BLOCKED_UI_NAMES[normName]) {{
        setClassMessage(cls, "Please choose a unique character name — generic names like '" + cleanName + "' can collide with another player in co-op.", true);
        if (nameEl) {{ nameEl.focus(); nameEl.select(); }}
        return;
      }}
      var tots = getClassTotals(cls);
      if (tots.rem < 0) {{
        setClassMessage(cls, "Cannot download: over skill point budget by " + (-tots.rem) + " pts (raise Level/Act or remove points).", true);
        return;
      }}
      if (tots.overCapSkills.length > 0) {{
        var bad = tots.overCapSkills[0];
        setClassMessage(cls, "Cannot download: " + bad.name + " (Lvl " + bad.pts + ") requires Character Level " + bad.neededClvl + " (currently Level " + tots.clvl + ").", true);
        return;
      }}
      try {{
        var bytes = generateD2sClientSide(cleanName, cls, tots.clvl, tots.wpCode, alloc);
        var saved = await saveD2sBytes(bytes, cleanName + ".d2s");
        if (saved) {{
          setClassMessage(cls, "✓ Saved " + cleanName + ".d2s (Lvl " + tots.clvl + ", " + tots.wpCode + ", " + tots.total + " pts spent, " + tots.rem + " unspent) — drop in Saved Games\\\\Diablo II Resurrected\\\\mods\\\\castalia", false);
        }}
      }} catch (err) {{
        setClassMessage(cls, "Error generating .d2s: " + (err.message || String(err)), true);
      }}
    }});
  }}

  // Pre-fill calculator from URL query parameters (e.g. ?name=Alex&class=bar&level=55&wp=a3nm)
  (function applyUrlParamsToCalc() {{
    if (!window.location.search) return;
    var sp = new URLSearchParams(window.location.search);
    var cls = (sp.get("class") || "pal").toLowerCase();
    if (!charLevels.hasOwnProperty(cls)) cls = "pal";
    var changed = false;
    if (sp.get("name")) {{
      var ne = document.getElementById("calc-name-" + cls);
      if (ne) {{ ne.value = sanitizeCharName(sp.get("name")); changed = true; }}
    }}
    if (sp.get("level")) {{
      var lv = Math.max(1, Math.min(99, parseInt(sp.get("level"), 10) || 1));
      charLevels[cls] = lv;
      changed = true;
    }}
    if (sp.get("wp")) {{
      charWps[cls] = sp.get("wp").toLowerCase();
      changed = true;
    }}
    if (changed) {{
      updateClassUI(cls);
      refreshCalcStatusMessage(cls);
    }}
  }})();

  // Initialize all 4 classes
  updateClassUI("pal");
  updateClassUI("bar");
  updateClassUI("ass");
  updateClassUI("sor");

  // =========================================================================
  // EMBEDDED CHARACTER SAVE (.D2S) GENERATOR (100% STATIC GITHUB PAGES)
  // =========================================================================
  var CHAR_GEN_DATA = {char_gen_payload_json};

  function defaultGoldForLevel(lvl) {{
    if (lvl < 10) return 0;
    if (lvl < 20) return 60000;
    if (lvl < 30) return 240000;
    if (lvl < 40) return 315000;
    if (lvl < 50) return 535000;
    if (lvl < 60) return 825000;
    if (lvl < 70) return 1240000;
    return 1450000;
  }}

  function tierKeyForLevel(lvl) {{
    if (lvl < 10) return "default";
    if (lvl < 15) return "tier1_chipped";
    if (lvl < 30) return "tier2_flawed";
    if (lvl < 45) return "tier3_normal";
    if (lvl < 60) return "tier4_flawless";
    return "tier5_perfect";
  }}

  function tierLabelForLevel(lvl) {{
    var g = defaultGoldForLevel(lvl).toLocaleString();
    if (lvl < 10) return "Starter: 4x Minor Healing Potions";
    if (lvl < 15) return "Starter: Cube, ID Tome, Chipped Gems/Skulls, Runes + " + g + "g";
    if (lvl < 30) return "Starter: Cube, ID Tome, Flawed Gems/Skulls, Runes + " + g + "g";
    if (lvl < 45) return "Starter: Cube, ID Tome, Normal Gems/Skulls, Runes + " + g + "g";
    if (lvl < 60) return "Starter: Cube, ID Tome, Flawless Gems/Skulls, Runes + " + g + "g";
    return "Starter: Cube, ID Tome, Perfect Gems/Skulls, Runes + " + g + "g";
  }}

  function sanitizeCharName(raw) {{
    return (raw || "").replace(/[^A-Za-z_-]/g, "").slice(0, 15);
  }}

  // Client-side D2R v105 .d2s binary generator (static fallback when /api/char.d2s is offline)
  var ACT_COMPLETED_QUEST_WORDS = {{
    1: [[0,0x0001],[1,0x9001],[2,0x901D],[3,0x104D],[4,0x9019],[5,0x1015],[6,0x101D],[7,0x0001],[8,0x0001]],
    2: [[8,0x0001],[9,0x1011],[10,0x1C79],[11,0x9005],[12,0x1181],[13,0x1005],[14,0x1C25],[15,0x0001],[16,0x0001]],
    3: [[16,0x0001],[17,0x1001],[18,0x10FD],[19,0x13F9],[20,0x1001],[21,0x100D],[22,0x1381],[23,0x0001],[24,0x0001]],
    4: [[24,0x0001],[25,0x1001],[26,0x1201],[27,0x1001],[28,0x0001],[32,0x0001]],
    5: [[32,0x0001],[35,0x9021],[36,0x1001],[37,0x178D],[38,0x801E],[39,0x1029],[40,0x148D]]
  }};
  var ACT_CUMULATIVE_WPS = {{ 0: 0, 1: 9, 2: 18, 3: 27, 4: 30, 5: 39 }};
  var ACT_TOWN_WP_BIT = {{ 1: 0, 2: 9, 3: 18, 4: 27, 5: 30 }};
  var STAT_BITS = {{ 0:10, 1:10, 2:10, 3:10, 4:10, 5:8, 6:21, 7:21, 8:21, 9:21, 10:21, 11:21, 12:7, 13:32, 14:25, 15:25 }};

  function b64ToUint8Array(b64) {{
    var bin = window.atob(b64);
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }}

  function findMarker(buf, str, start) {{
    var s = start || 0;
    for (var i = s; i <= buf.length - str.length; i++) {{
      var ok = true;
      for (var j = 0; j < str.length; j++) {{
        if (buf[i + j] !== str.charCodeAt(j)) {{ ok = false; break; }}
      }}
      if (ok) return i;
    }}
    return -1;
  }}

  function parseWpCode(wpStr) {{
    var s = (wpStr || "a1n").toLowerCase().replace(/[:-_]/g, "");
    if (s === "all") return {{ diff: 2, act: 5, full: true }};
    if (s === "start") return {{ diff: 0, act: 1, full: false }};
    var act = parseInt(s.charAt(1), 10) || 1;
    var dp = s.slice(2);
    var full = false;
    if (dp.slice(-4) === "done") {{ full = true; dp = dp.slice(0, -4) || "n"; }}
    var diff = (dp === "h" || dp === "hell") ? 2 : ((dp === "nm" || dp === "nightmare") ? 1 : 0);
    return {{ diff: diff, act: act, full: full }};
  }}

  function encodeGfSection(statsObj) {{
    var bits = "";
    function revBits(val, width) {{
      var b = "";
      var v = val >>> 0;
      for (var i = 0; i < width; i++) {{
        b += (v & 1) ? "1" : "0";
        v = v >>> 1;
      }}
      return b;
    }}
    for (var sid = 0; sid <= 15; sid++) {{
      if (statsObj[sid] !== undefined && statsObj[sid] !== null) {{
        bits += revBits(sid, 9);
        bits += revBits(statsObj[sid], STAT_BITS[sid]);
      }}
    }}
    bits += "111111111";
    while (bits.length % 8 !== 0) bits += "0";
    var out = new Uint8Array(bits.length / 8);
    for (var i = 0; i < out.length; i++) {{
      var byteVal = 0;
      for (var b = 0; b < 8; b++) {{
        if (bits.charAt(i * 8 + b) === "1") byteVal |= (1 << b);
      }}
      out[i] = byteVal;
    }}
    return out;
  }}

  function generateD2sClientSide(cleanName, clsCode, level, wpCode, allocMap) {{
    var tKey = tierKeyForLevel(level);
    var b64 = CHAR_GEN_DATA.templates[tKey] || CHAR_GEN_DATA.templates["default"];
    var raw = b64ToUint8Array(b64);
    var dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
    var cs = CHAR_GEN_DATA.classes[clsCode] || CHAR_GEN_DATA.classes["pal"];

    // 1. Set 16-byte Character Name (0x12B) & Class ID (24) & Level (27, 43)
    for (var i = 0; i < 16; i++) raw[0x12B + i] = (i < cleanName.length) ? cleanName.charCodeAt(i) : 0;
    raw[24] = cs.id;
    raw[27] = level;
    if (raw[43] !== 0) raw[43] = level;

    // 2. Progression byte (21) & Active difficulty/town bytes (152..154)
    var wp = parseWpCode(wpCode);
    var progVal = Math.min(15, wp.diff * 5 + (wp.full ? wp.act : Math.max(0, wp.act - 1)));
    if (wp.diff === 2 && wp.act === 5 && wp.full) progVal = 15;
    raw[21] = progVal;
    raw[26] = 0x1E;
    var arrivalIdx = Math.min(4, wp.full ? wp.act : Math.max(0, wp.act - 1));
    raw[152] = 0; raw[153] = 0; raw[154] = 0;
    raw[152 + wp.diff] = 0x80 | arrivalIdx;

    // 3. Woo! Quests & Quest Bonuses
    var woo = findMarker(raw, "Woo!", 0);
    var qSk = 0, qSt = 0, qLife = 0;
    if (woo !== -1) {{
      for (var d = 0; d < 3; d++) {{
        var base = woo + 10 + d * 96;
        for (var w = 0; w < 48; w++) dv.setUint16(base + w * 2, 0, true);
        if (d <= wp.diff) {{
          var maxAct = (d < wp.diff) ? 5 : wp.act;
          var compFinal = (d < wp.diff) ? true : wp.full;
          var compUpto = compFinal ? maxAct : (maxAct - 1);
          dv.setUint16(base, 0x0001, true);
          for (var a = 1; a <= compUpto; a++) {{
            var pairs = ACT_COMPLETED_QUEST_WORDS[a] || [];
            for (var p = 0; p < pairs.length; p++) {{
              var wIdx = pairs[p][0], wVal = pairs[p][1];
              dv.setUint16(base + wIdx * 2, dv.getUint16(base + wIdx * 2, true) | wVal, true);
            }}
          }}
        }}
        var q41 = dv.getUint16(base + 41 * 2, true);
        dv.setUint16(base + 41 * 2, (q41 | 0x8001) & ~0x0002, true);
        if (dv.getUint16(base + 1 * 2, true) & 1) qSk += 1;
        if (dv.getUint16(base + 9 * 2, true) & 1) qSk += 1;
        if (dv.getUint16(base + 17 * 2, true) & 1) qSt += 5;
        if (dv.getUint16(base + 20 * 2, true) & 1) qLife += 20;
        if (dv.getUint16(base + 25 * 2, true) & 1) qSk += 2;
      }}
    }}

    // 4. WS Waypoints (using BigInt for 39-bit masks)
    var ws = findMarker(raw, "WS", woo !== -1 ? woo : 0);
    if (ws !== -1) {{
      for (var d2 = 0; d2 < 3; d2++) {{
        var off = ws + 8 + d2 * 24;
        var mask = 1n;
        if (d2 < wp.diff) {{
          mask = (1n << 39n) - 1n;
        }} else if (d2 === wp.diff) {{
          if (!wp.full && wp.act === 1) {{
            mask = 1n;
          }} else if (wp.full) {{
            var nWps = BigInt(ACT_CUMULATIVE_WPS[wp.act]);
            mask = (1n << nWps) - 1n;
            if (wp.act < 5) mask |= (1n << BigInt(ACT_TOWN_WP_BIT[wp.act + 1]));
          }} else {{
            var pWps = BigInt(ACT_CUMULATIVE_WPS[wp.act - 1] || 0);
            var tBit = BigInt(ACT_TOWN_WP_BIT[wp.act]);
            mask = ((1n << pWps) - 1n) | (1n << tBit);
          }}
        }}
        raw[off] = 2; raw[off + 1] = 1;
        for (var mb = 0; mb < 5; mb++) {{
          raw[off + 2 + mb] = Number((mask >> BigInt(mb * 8)) & 0xFFn);
        }}
      }}
    }}

    // 5. Reroll Map Seed
    if (woo >= 248) {{
      var seedOff = (woo === 403) ? 155 : (woo - 162);
      dv.setUint32(seedOff, Math.floor(Math.random() * 0x7FFFFFFD) + 1, true);
    }}

    // 6. Build gf stats & 30 allocated skill bytes, preserving raw[jm:] bit-for-bit
    var gf = findMarker(raw, "gf", ws !== -1 ? ws : 0);
    var ifPos = findMarker(raw, "if", gf);
    var jm = findMarker(raw, "JM", ifPos);
    var life = cs.hpadd + cs.vit + (level - 1) * (cs.LifePerLevel / 4.0) + qLife;
    var mana = cs.int + (level - 1) * (cs.ManaPerLevel / 4.0);
    var stam = cs.stamina + (level - 1) * (cs.StaminaPerLevel / 4.0);
    var statPts = (level - 1) * cs.StatPerLevel + qSt;
    var totalSkPts = Math.min(255, (level - 1) * cs.SkillsPerLevel + qSk);
    var clsSkills = (skillsByCls[clsCode] || []).slice().sort(function(a, b) {{
      return (parseInt(a.id, 10) || 0) - (parseInt(b.id, 10) || 0);
    }});
    var skillBytes = new Uint8Array(30);
    var spentSkPts = 0;
    for (var si = 0; si < clsSkills.length && si < 30; si++) {{
      var skObj = clsSkills[si];
      var rawSv = Math.max(0, (allocMap && allocMap[skObj.rawName]) || 0);
      var maxLegal = maxSkillRankForCharLevel(skObj, level);
      var sv = Math.min(rawSv, maxLegal, Math.max(0, totalSkPts - spentSkPts));
      skillBytes[si] = sv;
      spentSkPts += sv;
    }}
    var unspentSkPts = Math.max(0, totalSkPts - spentSkPts);
    var sGold = defaultGoldForLevel(level);
    var statsObj = {{
      0: cs.str,
      1: cs.int,
      2: cs.dex,
      3: cs.vit,
      6: Math.round(life * 256),
      7: Math.round(life * 256),
      8: Math.round(mana * 256),
      9: Math.round(mana * 256),
      10: Math.round(stam * 256),
      11: Math.round(stam * 256),
      12: level,
      13: CHAR_GEN_DATA.exp[level] || 0
    }};
    if (statPts > 0) statsObj[4] = statPts;
    if (unspentSkPts > 0) statsObj[5] = unspentSkPts;
    if (sGold > 0) statsObj[15] = sGold;

    var gfBytes = encodeGfSection(statsObj);
    var tailLen = raw.length - jm;
    var totalLen = gf + 2 + gfBytes.length + 2 + 30 + tailLen;
    var rebuilt = new Uint8Array(totalLen);
    rebuilt.set(raw.subarray(0, gf), 0);
    rebuilt[gf] = 0x67; rebuilt[gf + 1] = 0x66; // 'gf'
    rebuilt.set(gfBytes, gf + 2);
    var newIf = gf + 2 + gfBytes.length;
    rebuilt[newIf] = 0x69; rebuilt[newIf + 1] = 0x66; // 'if'
    rebuilt.set(skillBytes, newIf + 2);
    rebuilt.set(raw.subarray(jm), newIf + 2 + 30);

    // 7. Recompute file length (offset 8) and 32-bit rotate-left checksum (offset 12)
    var rdv = new DataView(rebuilt.buffer, rebuilt.byteOffset, rebuilt.byteLength);
    rdv.setUint32(8, rebuilt.length, true);
    rdv.setUint32(12, 0, true);
    var csum = 0;
    for (var ci = 0; ci < rebuilt.length; ci++) {{
      csum = (((csum << 1) | (csum >>> 31)) >>> 0);
      csum = ((csum + rebuilt[ci]) >>> 0);
    }}
    rdv.setUint32(12, csum, true);
    return rebuilt;
  }}

  async function saveD2sBytes(bytes, filename) {{
    if (window.showSaveFilePicker) {{
      try {{
        var handle = await window.showSaveFilePicker({{
          suggestedName: filename,
          types: [{{ description: "Diablo II Character Save (.d2s)", accept: {{ "application/octet-stream": [".d2s"] }} }}]
        }});
        var writable = await handle.createWritable();
        await writable.write(bytes);
        await writable.close();
        return true;
      }} catch (err) {{
        if (err && err.name === "AbortError") return false;
      }}
    }}
    var blob = new Blob([bytes], {{ type: "application/octet-stream" }});
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(function() {{ document.body.removeChild(a); URL.revokeObjectURL(url); }}, 500);
    return true;
  }}

  // =========================================================================
  // TOP ARREAT SUMMIT TAB ROUTER (REDUCES PAGE DENSITY TO 1 FOCUSED PANEL)
  // =========================================================================
  var tabBtns = document.querySelectorAll(".top-tab-btn");
  var tabPanels = document.querySelectorAll(".tab-panel");
  var tabLinks = document.querySelectorAll("[data-tab-link]");

  var HASH_TO_TAB = {{
    "#overview": "tab-overview",
    "#quickstart": "tab-overview",
    "#cube-recipes": "tab-overview",
    "#philosophy": "tab-overview",
    "#gold-economy": "tab-overview",
    "#notes": "tab-overview",
    "#char-generator": "tab-class-pal",
    "#class-pal": "tab-class-pal",
    "#class-bar": "tab-class-bar",
    "#class-ass": "tab-class-ass",
    "#class-sor": "tab-class-sor",
    "#roadmap": "tab-roadmap",
    "#class-ama": "tab-roadmap",
    "#class-dru": "tab-roadmap",
    "#class-nec": "tab-roadmap",
    "#gems-skulls": "tab-items",
    "#runes-33": "tab-items",
    "#monsters": "tab-monsters",
    "#monsters-core": "tab-monsters",
    "#monsters-uniques": "tab-monsters",
    "#monsters-superuniques": "tab-monsters",
    "#monsters-bosses": "tab-monsters",
    "#monsters-appendix": "tab-monsters",
    "#coop": "tab-coop",
    "#coop-conduction": "tab-coop",
    "#coop-trinity": "tab-coop",
    "#coop-roadmap": "tab-roadmap",
    "#coop-expedition": "tab-coop"
  }};

  function activateTab(tabId, skipScroll) {{
    if (!tabId) return;
    for (var i = 0; i < tabPanels.length; i++) {{
      if (tabPanels[i].id === tabId) tabPanels[i].classList.add("active");
      else tabPanels[i].classList.remove("active");
    }}
    for (var j = 0; j < tabBtns.length; j++) {{
      if (tabBtns[j].getAttribute("data-tab") === tabId) tabBtns[j].classList.add("active");
      else tabBtns[j].classList.remove("active");
    }}
    if (!skipScroll) window.scrollTo(0, 0);
  }}

  for (var tb = 0; tb < tabBtns.length; tb++) {{
    tabBtns[tb].addEventListener("click", function(e) {{
      e.preventDefault();
      var tid = this.getAttribute("data-tab");
      var href = this.getAttribute("href");
      if (tid) activateTab(tid, true);
      if (href && window.history && window.history.replaceState) {{
        window.history.replaceState(null, "", href);
      }}
    }});
  }}

  for (var tl = 0; tl < tabLinks.length; tl++) {{
    tabLinks[tl].addEventListener("click", function(e) {{
      var tid = this.getAttribute("data-tab-link");
      var href = this.getAttribute("href");
      if (tid) {{
        e.preventDefault();
        activateTab(tid, true);
        if (href && window.history && window.history.replaceState) {{
          window.history.replaceState(null, "", href);
        }}
      }}
    }});
  }}

  function syncTabFromLocation() {{
    var h = (window.location.hash || "").toLowerCase();
    var sp = new URLSearchParams(window.location.search || "");
    if (HASH_TO_TAB[h]) {{
      activateTab(HASH_TO_TAB[h], true);
      return;
    }}
    if (h.indexOf("#sk-pal-") === 0) {{ activateTab("tab-class-pal", true); return; }}
    if (h.indexOf("#sk-bar-") === 0) {{ activateTab("tab-class-bar", true); return; }}
    if (h.indexOf("#sk-ass-") === 0) {{ activateTab("tab-class-ass", true); return; }}
    if (h.indexOf("#sk-sor-") === 0) {{ activateTab("tab-class-sor", true); return; }}
    if (sp.get("name") || sp.get("class") || sp.get("level") || sp.get("wp")) {{
      var qCls = (sp.get("class") || "pal").toLowerCase();
      var targetTab = (qCls === "bar" || qCls === "ass" || qCls === "sor") ? ("tab-class-" + qCls) : "tab-class-pal";
      activateTab(targetTab, true);
      return;
    }}
  }}

  window.addEventListener("hashchange", syncTabFromLocation);
  syncTabFromLocation();
}})();
</script>
</body>
</html>
"""
    out_html = os.path.join(SITE_DIR, "index.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html_doc)
    return out_html


if __name__ == "__main__":
    p = build_site()
    print(f"Built site at: {p}")
