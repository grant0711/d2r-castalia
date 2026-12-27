"""
Canonical player-facing Release Notes schema, validator, Discord smart-truncator,
and Launcher delta-version selector for Castalia.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

CANONICAL_SECTIONS: Tuple[str, ...] = (
    "### ✨ Highlights",
    "### ⚖️ Balance & Gameplay",
    "### 🐛 Bug Fixes & Polish",
    "### 🖥️ Launcher & Co-Op",
)

HARD_MAX_CHARS = 1800
SOFT_WARN_CHARS = 1400

# Internal engineering jargon that belongs in git log / PR bodies, never in player release notes.
_INTERNAL_JARGON_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b[\w\-]+\.(?:cpp|py|txt|json|dll|h|sh|toml|yml)\b", re.I), "source/config filename"),
    (re.compile(r"\bIFLAG_[A-Z0-9_]+\b"), "internal engine flag (IFLAG_*)"),
    (re.compile(r"\bmessageId\s*=\s*\d+\b", re.I), "internal network messageId"),
    (re.compile(r"\bPYTHONHASHSEED\b"), "internal Python env var"),
    (re.compile(r"\b(?:cc[1-4]|mc[1-3])\b"), "internal core item code"),
    (re.compile(r"\([0-9a-f]{7,10}\)"), "raw git commit hash"),
)

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)")


def parse_semver_tuple(ver: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if not ver:
        return None
    m = _SEMVER_RE.match(str(ver).strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def validate_release_notes(
    notes_body: str,
    *,
    max_chars: int = HARD_MAX_CHARS,
    soft_warn_chars: int = SOFT_WARN_CHARS,
    allow_technical: bool = False,
) -> Tuple[List[str], List[str]]:
    """
    Validate player-facing release notes against Castalia's canonical schema.
    Returns (errors, warnings). Empty errors list means valid.
    """
    errors: List[str] = []
    warnings: List[str] = []
    text = (notes_body or "").strip()
    if not text:
        errors.append("Release notes cannot be empty. Provide player-facing notes via --notes or --notes-file.")
        return errors, warnings

    if len(text) > max_chars:
        errors.append(
            f"Release notes are {len(text)} chars (hard max is {max_chars} chars to prevent Discord clipping and keep Launcher delta notes scannable)."
        )
    elif len(text) > soft_warn_chars:
        warnings.append(
            f"Release notes are {len(text)} chars (approaching {max_chars}-char cap)."
        )

    headings = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("### ")]
    if not headings:
        errors.append(
            "Release notes must use at least one canonical section heading: "
            + ", ".join(CANONICAL_SECTIONS)
        )
    else:
        for h in headings:
            if h not in CANONICAL_SECTIONS:
                errors.append(
                    f"Non-canonical section heading {h!r}. Allowed headings: "
                    + ", ".join(CANONICAL_SECTIONS)
                )

    bullets = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("- ")]
    if not bullets:
        errors.append("Release notes must contain at least one '- ' bullet item.")

    if not allow_technical:
        for pat, label in _INTERNAL_JARGON_PATTERNS:
            m = pat.search(text)
            if m:
                errors.append(
                    f"Internal technical jargon detected ({label}: {m.group(0)!r}). Keep release notes player-facing (or pass --allow-technical to override)."
                )

    return errors, warnings


def truncate_for_discord(body: str, release_url: str, max_chars: int = 3500) -> str:
    """Truncate release notes cleanly at a line/bullet boundary for Discord embeds."""
    text = (body or "").strip()
    if len(text) <= max_chars:
        return text
    suffix = f"\n\n… [Read full release notes →]({release_url})" if release_url else "\n\n…"
    budget = max(200, max_chars - len(suffix))
    cut = text[:budget]
    last_nl = cut.rfind("\n")
    if last_nl > budget // 2:
        cut = cut[:last_nl]
    return cut.rstrip() + suffix


def compute_delta_releases(
    releases: List[Dict[str, Any]],
    from_ver: Optional[str],
    to_ver: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Return all releases strictly newer than `from_ver` and <= `to_ver` (if provided),
    sorted newest-first by semver. If `from_ver` is None/unparseable, returns up to
    the single release matching `to_ver` (or newest 1).
    """
    from_t = parse_semver_tuple(from_ver)
    to_t = parse_semver_tuple(to_ver)

    parsed: List[Tuple[Tuple[int, int, int], Dict[str, Any]]] = []
    for rel in releases or []:
        vt = parse_semver_tuple(rel.get("version") or rel.get("tag"))
        if vt is None:
            continue
        if to_t is not None and vt > to_t:
            continue
        if from_t is not None:
            if vt <= from_t:
                continue
        parsed.append((vt, rel))

    parsed.sort(key=lambda item: item[0], reverse=True)
    if from_t is None:
        return [r for _, r in parsed[:1]]
    return [r for _, r in parsed]
