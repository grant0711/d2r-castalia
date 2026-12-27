# Castalia (D2R Mod) — Agent Fast-Path CLI Rules

## 0. Fast Context Orientation (Read Before Authoring Skills or Stats)
- **Project Status & Next Queue:** [`docs/ROADMAP.md`](file:///home/grant/games/d2r/docs/ROADMAP.md)
- **System Architecture, Launcher, Plugins & Release Pipeline:** [`docs/ARCHITECTURE.md`](file:///home/grant/games/d2r/docs/ARCHITECTURE.md)
- **1-Variable Diagnostic Protocol, Repurposed Stat IDs & Verified D2R C++ Pitfalls:** [`docs/engine/STATS_AND_PITFALLS.md`](file:///home/grant/games/d2r/docs/engine/STATS_AND_PITFALLS.md) — **always check before claiming a stat ID, `states.txt`/`automagic.txt`/`itemtypes.txt` slot, or assuming a vanilla `srvdofunc`/`itemevent` behavior.**
- **Monster, Biome & Difficulty Design Contract:** [`docs/engine/MONSTERS_AND_BIOMES.md`](file:///home/grant/games/d2r/docs/engine/MONSTERS_AND_BIOMES.md) — **always check before editing `monsters.py`, zone rosters, pack sizes, or monster resistances (enforces strict `±35%`/`±70%` resistance grid, 5-Act metas, `mon == nmon` parity, and zero-chaos NM/Hell scaling).**
- **Engine Function Lookup:** [`docs/engine/FUNCTIONS.md`](file:///home/grant/games/d2r/docs/engine/FUNCTIONS.md)
- **Per-Class Technical Docs:** [`docs/classes/`](file:///home/grant/games/d2r/docs/classes) (`paladin.md`, `barbarian.md`, `assassin.md`, `sorceress.md`, `amazon.md`).
- **Active Pre-Build Design Plans (`docs/plans/`):** Temporary design docs live under `docs/plans/<feature>.md` while being built. Once shipped, fold their permanent facts into `ARCHITECTURE.md`, `STATS_AND_PITFALLS.md`, and `README.md`, then delete the plan file.

### Development vs. Live Environment Isolation (CRITICAL — ALWAYS USE `castalia-dev`)
During development and playtesting, we **ALWAYS** operate inside the isolated **`castalia-dev`** environment so live Co-Op/Solo campaigns in `mods/castalia/` are never tainted:
- **Dev Mod Data (default target of `bin/d2r-build-mod.py` & `bin/d2r-class`):** `game/Diablo II Resurrected/mods/castalia-dev/castalia-dev.mpq/`
- **Dev Plugins (ALWAYS install test `castalia.dll` / `d2rl-horror-night.dll` here):** `game/Diablo II Resurrected/mods/castalia-dev/d2rloader/plugins/`
- **Dev Plugin Logs (ALWAYS read these during dev diagnostics):** `game/Diablo II Resurrected/mods/castalia-dev/d2rloader/logs/` (`castalia-expedition.log`, `castalia.log`, `horror-night.log`) + `game/Diablo II Resurrected/d2rloader/logs/d2rloader.log`
- **Dev Config & Sidecars:** `game/Diablo II Resurrected/mods/castalia-dev/d2rloader/config/`
- **Dev Launch Commands:** `bin/d2r-launcher --dev` or `bin/d2r-mod --dev`
- **Live / Production (`mods/castalia/`):** Reserved strictly for released `origin/release` builds (`bin/d2r-launcher` without `--dev`, and `bin/d2r-release`). **NEVER** install experimental DLLs or dev test files into `mods/castalia/`.

---

## 1. Instant Character Creation, Modification & Respec (`bin/d2r-char`)
When the user asks to create, modify, reset, or list a character (e.g., *"Create a lvl 55 paladin at act3 nm"*), **DO NOT** inspect `char_manager.py`, grep the codebase, or reason from first principles. Run `/home/grant/games/d2r/bin/d2r-char` immediately in a single `run_command` call:

```bash
# Create a new character (automatically picks the matching Gem/Skull/Rune tier template, stash gold, quest bonuses & difficulty unlock):
/home/grant/games/d2r/bin/d2r-char create <NAME> --class <ama|sor|nec|pal|bar|dru|ass> --level <1..99> --wp <TARGET>

# Example: "Create a lvl 55 paladin at act3 nm" ->
/home/grant/games/d2r/bin/d2r-char create PAL --class pal --level 55 --wp a3nm

# Modify an existing character in place (keeping all their items intact):
/home/grant/games/d2r/bin/d2r-char set <NAME> [--class <cls>] [--level <1..99>] [--wp <TARGET>] [--stash-gold <N>]

# Refund all skill points (or --stats to also refund stat points) on an existing character:
/home/grant/games/d2r/bin/d2r-char reset <NAME> [--stats] [--level <N>] [--wp <TARGET>]

# List all saved characters or inspect the 5 Gem/Skull tier templates:
/home/grant/games/d2r/bin/d2r-char list
/home/grant/games/d2r/bin/d2r-char templates
```

### Waypoint (`--wp`) Target Codes
- `start` / `a1n`: Start at the beginning of Normal Act 1 (Rogue Encampment town WP unlocked)
- `a1n` .. `a5n`: Start at the **beginning** of Normal Act 1..5 (all preceding Acts completed, spawning in that Act's town with its town WP unlocked)
- `a1nm` .. `a5nm`: Start at the **beginning** of Nightmare Act 1..5 (all of Normal + preceding Nightmare Acts completed, spawning in that Act's town with its town WP unlocked)
- `a1h` .. `a5h`: Start at the **beginning** of Hell Act 1..5 (all of Normal & Nightmare + preceding Hell Acts completed, spawning in that Act's town with its town WP unlocked)
- `<act><diff>-done` (e.g. `a3nm-done`, `a5n-done`): Also complete all quests & waypoints *inside* that Act
- `all`: All 39 Waypoints and quests across Normal, Nightmare, and Hell completed

### Default Character Naming Convention
If the user does not specify a character name (e.g., *"Create a lvl 55 paladin at act3 nm"*), default `<NAME>` to the uppercase class short name: `PAL`, `BAR`, `ASS`, `SORC`, `AMA`, `NEC`, or `DRU`.

---

## 2. Unified Class Skill Iteration (`bin/d2r-class`) & Mod Build (`bin/d2r-build-mod.py`)
- All reworked classes (`pal`, `bar`, `ass`, `sor` — and upcoming `ama`, `dru`, `nec`) follow the exact same declarative per-skill JSON spec pattern under `tools/mod_builder/classes/<class>/{registry.py, engine.py, state.json, specs/_shared.json, specs/<slug>.json}`.
- Query any class's 30-slot map, engine functions, or skill diffs directly from the CLI without grepping:
  - `/home/grant/games/d2r/bin/d2r-class <pal|bar|ass|sor> map [tree]`
  - `/home/grant/games/d2r/bin/d2r-class <cls> show <slug>`
  - `/home/grant/games/d2r/bin/d2r-class <cls> funcs [query]`
  - `/home/grant/games/d2r/bin/d2r-class <cls> patterns [slug]`
- Build & run invariant tests:
  - `/home/grant/games/d2r/bin/d2r-class <cls> build`
  - `/home/grant/games/d2r/bin/d2r-class <cls> test`
  - `python3 /home/grant/games/d2r/bin/d2r-build-mod.py [step...]`

---

## 3. Target Niche & Hard Castalia Design Boundaries (Never Violate)

### Castalia's Playerbase Niche & Positioning
- **Grounded, Diegetic Playthrough Overhaul:** While many popular D2R overhauls (*D2R Reimagined*, *New Sanctuary*, PD2/PoE-inspired mods) focus on supporting rich endgame mechanics, expanded item tiers, and high-density farming loops, Castalia targets a complementary niche: a **playthrough-first, Act 1 Normal → Act 5 Hell journey** (solo or scheduled D&D-style co-op campaigns via the Castalia Launcher) for veteran D2 players who want a tense, readable, self-contained adventure.
- **Protect the *Magic Circle* & Meaningful Friction:** Preserve deliberate friction that gives Sanctuary weight — no Town Portals (only Expedition Mode's 15s one-way Summoning Stone), no Rejuvenation potions, no universal `Teleport`, real Gold/Durability/Stamina/Light Radius tradeoffs, and **7 memorizable Horadric Cube recipes** instead of massive recipe tables.
- **Every Item Color Has Its Own Crown:** Magic, Rare, Crafted, Unique, and Set items must each retain distinct, non-dominated value from Level 1 to Hell Baal.

### Hard Boundaries
- **Runewords are BANNED / DISABLED:** All Runewords in `runes.txt` are explicitly disabled (`complete = ""` in `tools/mod_builder/unique_sets.py`). Runes exist exclusively for direct socketing and Gem+Rune Horadric Cube crafting. **Never** suggest, analyze, or design around Runewords (`Enigma`, `Infinity`, `Dream`, `Dragon`, `Eternity`, `Spirit`, etc.) as playable items in Castalia.
- **Gambling is REMOVED / DISABLED:** Castalia has no NPC gambling (`gamble.txt` / Gheed gambling is disabled). Gold is spent on vendor bases/magic gear, repairs, potions, mercenary revives, and crafting/economy sinks. **Never** suggest gambling as a gearing path.
- **Zero Player Elemental / Sunder Pierce:** Player skills and summons must never grant `passive_*_pierce` or `item_pierce_*_immunity`.
- **Controlled Vanilla Sync (`bin/d2r-vanilla-sync`):** After any Blizzard D2R patch, never blindly overwrite `vanilla-reference/` with `d2r-extract-txt`. Always run `bin/d2r-vanilla-sync stage` → `audit` → selective `apply` (`schema-only` / `accept` / `keep`).
- **Release PRs Are Strictly User-Merged:** Agents may prepare, stage, refresh, and update release PRs (`bin/d2r-release prepare`), but **NEVER** merge a release PR (`gh pr merge` on `release`). Always leave the final review and merge to the user.
- **Canonical Player-Facing Release Notes (`bin/d2r-release prepare --notes-file`):** Every release cascades identically to GitHub Releases, Discord, Nexus Mods, and the Launcher's Delta "What's New" modal. Enforced automatically by `castalia_hub/release_notes.py`:
  - **Hard cap:** `<= 1,800` chars (aim for `<= 1,400` chars).
  - **Canonical `###` sections ONLY** (omit empty sections): `### ✨ Highlights`, `### ⚖️ Balance & Gameplay`, `### 🐛 Bug Fixes & Polish`, `### 🖥️ Launcher & Co-Op`.
  - **Bullet style:** `- **Bold Topic:** 1–2 crisp player-facing sentences.`
  - **Zero internal jargon:** Never put source/data filenames (`.cpp`, `.py`, `.txt`, `.json`, `.dll`), `IFLAG_*`, `messageId=`, internal item codes (`cc1..cc4`, `mc1..mc3`), or raw commit hashes in release notes — keep those in `git log` / PR bodies.
- **Additional Fast-Path CLIs:** `bin/d2r-balance` (skill DPS/mana benchmarking), `bin/d2r-launcher` (desktop Campaign & Solo Launcher), `bin/d2r-campaign` (Campaign Hub CLI), `bin/d2r-release` (gated release packaging & PR pipeline).
