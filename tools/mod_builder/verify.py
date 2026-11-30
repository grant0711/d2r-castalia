#!/usr/bin/env python3
"""
verify.py
Automated, Non-Tautological TDD Test Suite Orchestrator for Castalia (D2R Overhaul Mod).
Executes all modular unittest suites under `tests/` at the end of d2r-build-mod.py:
  1.  test_engine_contracts.py        — Referential integrity, function-to-column coupling, zero pierce, itemstatcost & FourCC bounds
  2.  test_skill_simulation.py        — Formula syntax/reference linting, monotonic scaling, Sorceress stance matrix & fizzle simulation
  3.  test_skill_trees.py             — Skill tree prerequisite DAG, canonical reqlevel gates (1/8/16/24/32/40), and UI connector arrows
  4.  test_skill_ids.py               — Reworked skill ID/slug integrity, staffmod pools, and class-item skill references
  5.  test_world_invariants.py        — TreasureClassEx, objects.txt, shrines.txt, objpreset.txt, misc.txt, books.txt, charstats.txt
  6.  test_item_invariants.py         — weapons/armor/runes/sets/gems, vendor-vs-field split, affix diversity & locked unique/set parity
  7.  test_monster_invariants.py      — monstats affinities/resistances/aidist, levels density & Optional Dungeons, cubemain & hireling auras
  8.  test_expedition_mode.py         — Expedition Mode toggle (TP/WP restrictions, atomic writes, cubemain non-mutation)
  9.  test_atmosphere_addon.py        — Heart of Darkness Ambience lighting/storm progression & toggle
  10. test_char_manager.py            — Character template generation, drop-in level/gold progression & .d2s integrity
  11. test_campaign_hub.py            — Campaign Hub API, drop-in validation, lobby/in-game live state & log tailing
  12. test_launcher_ux.py             — Desktop Launcher UX, schema archival, update flows & network helpers
  13. test_shared_stash_and_timer.py  — Shared stash handling & campaign session timer
"""
import io
import os
import sys
import unittest
from typing import List

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.fixture import clear_fixture_caches, read_mod_tsv as _read_mod_tsv  # re-exported for build_site.py


SUITE_DESCRIPTIONS = [
    "engine referential, function-column coupling, itemstatcost & zero elemental/sunder pierce contracts",
    "behavioral skill formula linting, stance matrix & cross-stance fizzle simulation",
    "class skill tree prerequisite DAG, reqlevel gates & UI connector arrow geometry",
    "reworked skill ID/slug integrity, staffmod pools & class-item skill references",
    "TreasureClassEx, objects.txt, shrines.txt & misc.txt world/drop invariants",
    "weapons/armor/runes/sets/gems, vendor-vs-field split, affix diversity & locked unique/set parity",
    "monster affinities/resistance caps, optional dungeons, cubemain distillation & hireling 9-aura matrix",
    "Expedition Mode toggle, atomic writes & cubemain non-mutation",
    "Heart of Darkness Ambience progression & toggle",
    "character save manager, drop-in templates & gold/level scaling",
    "Campaign Hub API, drop-in validation & lobby/in-game live state",
    "Castalia Launcher UX, schema archival & update flows",
    "shared stash handling & campaign session timer",
]


def verify_all(cfg: dict = None) -> List[str]:
    """Run all modular test suites under tests/ and raise AssertionError if any fail."""
    clear_fixture_caches()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=REPO_ROOT)

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=2)
    result = runner.run(suite)

    if not result.wasSuccessful():
        details = []
        for test_case, tb in result.failures + result.errors:
            details.append(f"--- {test_case} ---\n{tb}")
        raise AssertionError(
            f"Verification test suite failed ({len(result.failures)} failures, {len(result.errors)} errors):\n"
            + "\n".join(details)
        )

    return list(SUITE_DESCRIPTIONS)


if __name__ == "__main__":
    passed = verify_all()
    print(f"All {len(passed)} test suites passed:")
    for desc in passed:
        print(f"  [OK] {desc}")
