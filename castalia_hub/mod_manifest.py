"""
castalia_hub/mod_manifest.py — Deterministic SHA-256 integrity manifest for mods/castalia/.

Used by:
  - `bin/d2r-release` to embed `castalia_manifest.json` inside every official release zip
  - `castalia_hub/core.py` (`ensure_version_installed`) to verify the live `<D2R>/mods/castalia/`
    against the official manifest (or cached release dir for pre-manifest versions) and auto-heal
    if any `.txt` table or bundled plugin DLL drifted from the official release.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Tuple

MANIFEST_FILENAME = "castalia_manifest.json"
MANIFEST_SCHEMA = 1

# Files legitimately mutated when the user toggles Expedition Mode ON/OFF in the Launcher.
# Both the clean Standard hash and the Expedition-applied hash are recorded in `allowed_hashes`.
EXPEDITION_MUTABLE_EXCEL_FILES = frozenset({
    "levels.txt",
    "objects.txt",
    "automap.txt",
    "itemtypes.txt",
    "misc.txt",
    "skills.txt",
    "uniqueitems.txt",
})

# Bundled plugins checked in either `d2rloader/plugins/` or `d2rloader/plugins_disabled/`.
TRACKED_PLUGINS = (
    "castalia.dll",
    "d2rl-horror-night.dll",
)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _iter_excel_files(excel_dir: str) -> List[Tuple[str, str]]:
    """Return sorted list of (rel_posix_path_under_excel, abs_path) for all files under excel_dir."""
    out: List[Tuple[str, str]] = []
    if not os.path.isdir(excel_dir):
        return out
    for root, dirs, files in os.walk(excel_dir):
        dirs.sort()
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, excel_dir).replace(os.sep, "/")
            out.append((rel, full))
    return out


def _compute_expedition_hashes(excel_dir: str) -> Dict[str, str]:
    """
    Compute the expected Expedition-ON SHA-256 hashes for EXPEDITION_MUTABLE_EXCEL_FILES
    in an isolated temp directory without mutating `excel_dir`.
    """
    needed = ("levels.txt", "objects.txt", "automap.txt", "itemtypes.txt", "misc.txt", "uniqueitems.txt", "skills.txt")
    if not all(os.path.isfile(os.path.join(excel_dir, fn)) for fn in ("levels.txt", "misc.txt")):
        return {}
    try:
        from mod_builder.expedition import apply_expedition_mode
    except Exception:
        return {}

    tmp_dir = tempfile.mkdtemp(prefix="castalia_exp_hash_")
    try:
        for fn in needed:
            src = os.path.join(excel_dir, fn)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(tmp_dir, fn))
        apply_expedition_mode(enabled=True, excel_dir=tmp_dir, update_strings=False)
        out: Dict[str, str] = {}
        for fn in sorted(EXPEDITION_MUTABLE_EXCEL_FILES):
            p = os.path.join(tmp_dir, fn)
            if os.path.isfile(p):
                out[fn] = sha256_file(p)
        return out
    except Exception:
        return {}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def build_mod_manifest(
    mod_dir: str,
    version: str,
    mod_name: str = "castalia",
    include_expedition_hashes: bool = True,
) -> Dict[str, Any]:
    """
    Build a deterministic manifest dict for `<mod_dir>` (which contains `<mod_name>.mpq/`
    and optionally `d2rloader/plugins/`).
    """
    mpq_dir = os.path.join(mod_dir, f"{mod_name}.mpq")
    excel_dir = os.path.join(mpq_dir, "data", "global", "excel")

    files_map: Dict[str, Any] = {}
    for meta in ("modinfo.json", "castalia_version.json", "data/global/dataversionbuild.txt"):
        p = os.path.join(mpq_dir, meta)
        if os.path.isfile(p):
            files_map[f"{mod_name}.mpq/{meta}"] = sha256_file(p)

    exp_hashes = _compute_expedition_hashes(excel_dir) if include_expedition_hashes else {}
    for rel, full in _iter_excel_files(excel_dir):
        key = f"{mod_name}.mpq/data/global/excel/{rel}"
        std_sha = sha256_file(full)
        if rel in exp_hashes and exp_hashes[rel] != std_sha:
            files_map[key] = [std_sha, exp_hashes[rel]]
        else:
            files_map[key] = std_sha

    plugins_map: Dict[str, str] = {}
    for dll_name in TRACKED_PLUGINS:
        for sub in ("plugins", "plugins_disabled"):
            p = os.path.join(mod_dir, "d2rloader", sub, dll_name)
            if os.path.isfile(p):
                plugins_map[dll_name] = sha256_file(p)
                break

    return {
        "schema": MANIFEST_SCHEMA,
        "version": str(version).lstrip("v"),
        "mod_name": mod_name,
        "files": files_map,
        "plugins": plugins_map,
    }


def verify_mod_against_manifest(
    mod_dir: str,
    manifest: Dict[str, Any],
    mod_name: str = "castalia",
) -> Tuple[bool, List[str]]:
    """
    Verify `<mod_dir>` against a manifest dict.
    Returns `(ok, mismatches)` where `mismatches` lists human-readable reason strings.
    """
    mismatches: List[str] = []
    files_map = manifest.get("files") or {}
    expected_excel_rels = set()

    for rel_key, expected in files_map.items():
        # Normalize mod_name prefix if needed
        full = os.path.join(mod_dir, *rel_key.split("/"))
        prefix = f"{mod_name}.mpq/data/global/excel/"
        if rel_key.startswith(prefix):
            expected_excel_rels.add(rel_key[len(prefix):])
        if not os.path.isfile(full):
            mismatches.append(f"missing:{rel_key}")
            continue
        actual = sha256_file(full)
        allowed = expected if isinstance(expected, list) else [expected]
        if actual not in allowed:
            mismatches.append(f"modified:{rel_key}")

    # Also detect unexpected extra files dropped into excel/ (e.g. prototype tables)
    excel_dir = os.path.join(mod_dir, f"{mod_name}.mpq", "data", "global", "excel")
    for rel, _ in _iter_excel_files(excel_dir):
        if rel not in expected_excel_rels:
            mismatches.append(f"extra:{mod_name}.mpq/data/global/excel/{rel}")

    plugins_map = manifest.get("plugins") or {}
    for dll_name, expected_sha in plugins_map.items():
        found_path = None
        for sub in ("plugins", "plugins_disabled"):
            cand = os.path.join(mod_dir, "d2rloader", sub, dll_name)
            if os.path.isfile(cand):
                found_path = cand
                break
        if not found_path:
            mismatches.append(f"missing:d2rloader/plugins/{dll_name}")
        else:
            actual = sha256_file(found_path)
            if actual != expected_sha:
                mismatches.append(f"modified:d2rloader/plugins/{dll_name}")

    return (len(mismatches) == 0, mismatches)


def verify_mod_directory(
    live_mod_dir: str,
    cache_mod_dir: Optional[str] = None,
    version: Optional[str] = None,
    mod_name: str = "castalia",
) -> Tuple[bool, List[str]]:
    """
    Verify `live_mod_dir` against:
      1. `castalia_manifest.json` inside `cache_mod_dir/<mod_name>.mpq/` (most authoritative —
         cannot be tampered with by dirty dev writes to `live_mod_dir`),
      2. Else a dynamically computed manifest from `cache_mod_dir` (backwards-compatible with
         pre-manifest release zips like v1.0.16!),
      3. Else `castalia_manifest.json` inside `live_mod_dir/<mod_name>.mpq/`.
    If none of the above exist, returns `(True, [])` (no baseline available to verify against).
    """
    manifest: Optional[Dict[str, Any]] = None

    if cache_mod_dir and os.path.isdir(os.path.join(cache_mod_dir, f"{mod_name}.mpq")):
        cache_manifest_path = os.path.join(cache_mod_dir, f"{mod_name}.mpq", MANIFEST_FILENAME)
        if os.path.isfile(cache_manifest_path):
            try:
                with open(cache_manifest_path, "r", encoding="utf-8") as fp:
                    manifest = json.load(fp)
            except Exception:
                manifest = None
        if manifest is None:
            manifest = build_mod_manifest(
                cache_mod_dir,
                version=version or "",
                mod_name=mod_name,
                include_expedition_hashes=True,
            )

    if manifest is None:
        live_manifest_path = os.path.join(live_mod_dir, f"{mod_name}.mpq", MANIFEST_FILENAME)
        if os.path.isfile(live_manifest_path):
            try:
                with open(live_manifest_path, "r", encoding="utf-8") as fp:
                    manifest = json.load(fp)
            except Exception:
                manifest = None

    if not manifest:
        return (False, [f"missing:{MANIFEST_FILENAME}"])

    return verify_mod_against_manifest(live_mod_dir, manifest, mod_name=mod_name)
