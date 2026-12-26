# Castalia — Developer Architecture & Pipeline Handbook

This document provides a technical orientation for developers working on **Castalia** (`d2r-castalia`). Everything in the mod is generated deterministically from pristine vanilla tables (`vanilla-reference/`) into `castalia/data/` (`game/Diablo II Resurrected/mods/castalia/castalia.mpq/data/`), verified by an automated invariant suite (`tools/mod_builder/verify.py`), and published to the strategy guide website (`docs/site/index.html`).

> **New Session Orientation:** Read [`docs/ROADMAP.md`](file:///home/grant/games/d2r/docs/ROADMAP.md) (what is shipped & what is next) and [`docs/engine/STATS_AND_PITFALLS.md`](file:///home/grant/games/d2r/docs/engine/STATS_AND_PITFALLS.md) (1-variable diagnostic protocol, repurposed stat registry & verified D2R C++ limits) before making skill, stat, or plugin changes.

---

## 1. Repository Layout

```text
/home/grant/games/d2r/
├── README.md                           # Player-facing overview, 7 Horadric Cube recipes & install links
├── AGENTS.md                           # Agent fast-path CLI rules, playerbase niche & hard design boundaries
├── bin/                                # Executable CLI entrypoints
│   ├── d2r-build-mod.py                # Master pure-function build, invariant verification & site generator
│   ├── d2r-balance                     # Skill DPS/mana benchmarking across Normal/NM/Hell
│   ├── d2r-campaign                    # Campaign Hub CLI (create/list/join/launch)
│   ├── d2r-char                        # Multi-class .d2s character generator, respec/waypoint/gold CLI
│   ├── d2r-class                       # Unified declarative per-skill JSON CLI for all classes
│   ├── d2r-launcher                    # Castalia Desktop Launcher & Campaign Hub UI entrypoint
│   ├── d2r-mod                         # Offline mod launcher (D2RLoader default, --direct for D2R.exe)
│   ├── d2r-release                     # Save-aware SemVer release packager, Draft Release & PR workflow
│   ├── d2r-tcp-guard                   # TCP/IP port-scanner filter proxy for Campaign Hosts
│   ├── d2r-vanilla-sync                # Controlled post-patch vanilla-reference stage/audit/apply CLI
│   └── setup/                          # One-time CASC extraction & Battle.net prefix setup scripts
├── castalia_hub/                       # Python 3.12 Desktop Launcher & Campaign Hub engine
│   ├── core.py                         # Save profile swapper, schema migration, plugin toggles, D2RLoader launch
│   ├── ui_server.py                    # Local HTTP bridge (/local/* JSON API) serving static/index.html
│   ├── local_server.py                 # Local SQLite mirror of Campaign Hub API for offline testing
│   ├── d2s_telemetry.py                # .d2s parser (level, Act/WP, top castable skills, SHA-256 continuity)
│   ├── tcp_guard.py                    # D2RTcpGuard TLS/HTTP/burst scanner filter
│   └── static/index.html               # Single-file Launcher UI (Campaigns, Solo Play, Hall of Heroes, Settings)
├── worker/                             # Cloudflare Worker + D1 Campaign Hub API & Discord webhook bot
│   ├── schema.sql                      # D1 schema (campaigns, rsvps, chronicles; expedition_mode, atmosphere_addon)
│   ├── wrangler.toml                   # Cloudflare deployment config (castalia-campaign-hub)
│   └── src/index.js                    # REST API + Discord #lfg-sessions live embed updates
├── plugins/                            # D2RLoader PluginSDK ABI 4 C++ plugins (built via GitHub Actions MSVC)
│   ├── castalia-autohost/              # In-game Host/Join Guide overlay inside D2RLoader Multiplayer UI
│   ├── castalia-expedition/            # Server hook: field WP erasure + 15s one-way Summoning Stone portals
│   ├── castalia-atmosphere/            # Pinned MIT adapter for latedozer/Horror-mod (Heart of Darkness)
│   └── castalia-vendor-refresh/        # Pinned MIT adapter for RuffDood/RuffnecKk-D2RLoader-Suite (instant refresh)
├── assets/                             # Custom source artwork (skill icons, Lockboxes, Keys, Elixirs)
├── tools/
│   ├── build_site.py                   # Data-driven Arreat Summit Compendium & JS skill calculator generator
│   ├── char_templates/                 # Starter .d2s templates + engine-verified 40-byte summoning_stone.item
│   └── mod_builder/                    # Pure-function data transformation modules
│       ├── common.py                   # TSV/JSON readers/writers, config loader, HD asset/string helpers
│       ├── mod_config.json             # Tunable global parameters (version, save_schema, field_affix_boost_pct)
│       ├── verify.py                   # Automated invariant verification harness (66+ unit tests)
│       ├── skills.py & classes/        # Unified per-class declarative JSON-spec packages (pal, bar, ass, sor)
│       ├── affixes.py                  # Field-drop 200% quadratic boost, High Light Radius, itemstatcost.txt
│       ├── atmosphere.py               # 0–100% per-zone Heart of Darkness lighting & storm levels.tsv builder
│       ├── balance.py                  # Multi-difficulty DPS/mana evaluator backing bin/d2r-balance
│       ├── books_shrines.py            # Scroll/Tome removal & Shrine/Well tuning
│       ├── char_manager.py             # .d2s generator, Summoning Stone injector, completed-Act WP granter
│       ├── cubemain.py                 # 7 Horadric Cube recipe families (~394,000 rows)
│       ├── expedition.py               # Runtime Expedition Mode toggle (levels/objects/automap/misc/uniqueitems)
│       ├── gamble_npc.py               # Act-partitioned vendor inventory & gamble tables
│       ├── gems_runes.py               # 7 Gem/Skull families & 33 Semantic Runes
│       ├── itemratio.py                # Drop quality ratios (100% Magic+ equipment floor)
│       ├── itemtypes_automagic.py      # Automagic pools (304–323), 7-slot merc UI, hidden Col-10 Core mask, vshp vendor split, quivers
│       ├── lockboxes.py                # 536 Unique/Set Lockbox item codes & key sprite generators
│       ├── misc_items.py               # Potions, Preparation Elixirs, Keys, Maluses, Gem levelreqs
│       ├── monsters.py                 # 4 Archetypes, 2-step ±35%/±70% resists (95% Hell cap), 7-slot mercs, charstats Core cc1..cc4
│       ├── treasureclass.py            # Treasure class hierarchy, Gem tier progression, Skeleton skull bias
│       ├── unique_sets.py              # Vanilla-baseline Unique/Set tables + narrow global boundary rules (locked_tables/) & Runeword/Unique Charm/Jewel ban
│       ├── vanilla_sync.py             # Controlled post-patch vanilla-reference diff & selective sync
│       └── weapons_armor.py            # Base balance, 5-Archetype shields, hidden v?? vendor clones, missiles.txt
├── docs/
│   ├── ROADMAP.md                      # Single-page status dashboard (Shipped & Next-Phase Queue)
│   ├── ARCHITECTURE.md                 # This developer handbook
│   ├── classes/                        # One canonical technical reference per class (pal/bar/ass/sor/ama)
│   ├── engine/                         # Cross-class D2R engine references (FUNCTIONS.md, STATS_AND_PITFALLS.md)
│   ├── plans/                          # Temporary pre-build design specs (folded & deleted once shipped)
│   └── site/                           # Auto-generated Compendium & interactive skill calculator (index.html)
├── vanilla-reference/                  # Read-only pristine D2R extracted tables and sprites
└── castalia/                           # Compiled mod output symlinked into D2R's mods/castalia/castalia.mpq
```

---

## 2. The Pure-Function Build & Verification Pipeline

Never hand-edit files inside `castalia/data/`. Every file in `castalia/data/` is deterministically generated from `vanilla-reference/` (configured by `"mod_name": "castalia"` in `tools/mod_builder/mod_config.json`) by running:

```bash
python3 /home/grant/games/d2r/bin/d2r-build-mod.py
```

You can also rebuild individual steps (which always run the full `verify.py` invariant suite and regenerate `docs/site/index.html` afterward):

```bash
python3 /home/grant/games/d2r/bin/d2r-build-mod.py skills
python3 /home/grant/games/d2r/bin/d2r-build-mod.py gems cubemain
```

### Working on Multiple Mods Side-by-Side
- The D2R game folder (`game/Diablo II Resurrected/mods/<mod_name>/<mod_name>.mpq`) and save folder (`Saved Games/Diablo II Resurrected/mods/<mod_name>/`) isolate each mod by `<mod_name>`.
- `tools/mod_builder/mod_config.json` sets `"mod_name": "castalia"` (overridable via `D2R_MOD_NAME=<name>`), and `./bin/d2r-mod [--mod <name>]` and `./bin/d2r-char [--mod <name>]` can launch or manage saves for any mod installed under `mods/`.

### How `tools/build_site.py` Eliminates Documentation Drift
- `tools/build_site.py` contains **zero hardcoded skill descriptions, rune stats, or gem stats**.
- Instead, it reads the compiled `.txt` and `.json` files in `castalia/data/` (`skills.txt`, `skilldesc.txt`, `missiles.txt`, `gems.txt`, `misc.txt`, `properties.txt`, `itemstatcost.txt`, `skills.json`, `item-modifiers.json`, `item-runes.json`), composites the in-game stone skill tree plates (`img/trees/<cls>_frame_0..2.png`), and embeds a real-time JavaScript D2R integer formula evaluator into `docs/site/index.html`.
- Whenever a skill formula, synergy, gem, or rune is changed in Python or JSON specs, running `d2r-build-mod.py` or `d2r-sorc build` automatically updates the website and interactive skill calculator.

---

## 3. Iterating on Class Skills (`bin/d2r-sorc` & `tools/mod_builder/classes/`)

### Reference Commands (No Codebase Grepping Required)
Before implementing or modifying a skill, query the indexed server/client function catalog directly from the CLI:

```bash
# 1. View all 30 Sorceress skill slots, their vanilla row mappings, status, and active variant:
./bin/d2r-sorc map

# 2. Look up proven skills.txt (srvstfunc/srvdofunc/cltstfunc/cltdofunc) & missiles.txt functions:
./bin/d2r-sorc funcs
./bin/d2r-sorc funcs "166"

# 3. Look up the exact archetype pattern, stance marker, and cross-stance fizzle guard for a skill:
./bin/d2r-sorc patterns frost_dart

# 4. Inspect a single skill's design intent, active patch, and diff against vanilla:
./bin/d2r-sorc show frost_dart
```

### Controlled Experiment Loop
1. **Create or update a variant** in `tools/mod_builder/classes/sorceress/specs/<slug>.json` (or via `d2r-sorc variant` / `d2r-sorc set`).
2. **Activate & build**:
   ```bash
   ./bin/d2r-sorc use <slug> <variant>
   ./bin/d2r-sorc build
   ```
3. **Run TDD Behavioral Simulation & Verify**:
   ```bash
   ./bin/d2r-sorc test <slug>
   python3 -m unittest -v
   ```
4. **Mark done & compact**:
   ```bash
   ./bin/d2r-sorc status <slug> done
   ./bin/d2r-sorc compact <slug>
   ```
   Running `d2r-sorc compact` prunes obsolete inactive variants from `specs/<slug>.json` (keeping `"baseline"` and the active variant) so spec files stay under `~4 KB` and never saturate context windows.

---

## 4. Non-Tautological TDD Test Suite (`tests/`)

Instead of tautological config assertions, the test suite under [`tests/`](file:///home/grant/games/d2r/tests) (orchestrated automatically at the end of `d2r-build-mod.py` via [`tools/mod_builder/verify.py`](file:///home/grant/games/d2r/tools/mod_builder/verify.py) or run directly via `python3 -m unittest -v`) enforces 4 layers of emergent and architectural invariants:

1. [`tests/test_engine_contracts.py`](file:///home/grant/games/d2r/tests/test_engine_contracts.py) — Universal C++ engine contracts: referential integrity across all tables/strings, function-to-column coupling rules (`srvdofunc`/`cltdofunc` companion column requirements), the **Zero Elemental Pierce / Zero Sunder Charm** foundational boundary across all player skills, binary `uint8_t`/`int16_t` bounds, and `descline=19` format string guards.
2. [`tests/test_skill_simulation.py`](file:///home/grant/games/d2r/tests/test_skill_simulation.py) & [`tests/calc_eval.py`](file:///home/grant/games/d2r/tests/calc_eval.py) — Parses and evaluates every D2R formula across `skills.txt`, `missiles.txt`, and `skilldesc.txt`, simulating reworked skills across neutral, matching-stance, and opposing-stance states (verifying cross-stance fizzle on offensive spells and hard `restrict=2, State1=sorc_stance_<tree>` gating on mobility utility skills).
3. [`tests/test_skill_trees.py`](file:///home/grant/games/d2r/tests/test_skill_trees.py) — Skill tree prerequisite DAG, canonical `{1, 8, 16, 24, 32, 40}` level gates, and UI connector arrow geometry.
4. [`tests/test_world_invariants.py`](file:///home/grant/games/d2r/tests/test_world_invariants.py), [`tests/test_item_invariants.py`](file:///home/grant/games/d2r/tests/test_item_invariants.py), [`tests/test_monster_invariants.py`](file:///home/grant/games/d2r/tests/test_monster_invariants.py), [`tests/test_char_manager.py`](file:///home/grant/games/d2r/tests/test_char_manager.py) — Property-based world, economy, vendor, staffmod, affix, distillation, monster affinity, optional dungeon, hireling, and `.d2s` character generator invariants.

---

## 5. Character & Starter-Kit Provisioning (`bin/d2r-char`)

[`bin/d2r-char`](file:///home/grant/games/d2r/bin/d2r-char) (backed by [`tools/mod_builder/char_manager.py`](file:///home/grant/games/d2r/tools/mod_builder/char_manager.py) and starter `.d2s` templates in [`tools/char_templates/`](file:///home/grant/games/d2r/tools/char_templates)) generates or modifies character saves across all 7 classes while preserving 100% of the template's `JM` item section (equipped gear, belt potions, inventory Horadric Cube, and Personal Stash Tab 1 runes):

```bash
# List all characters in Saved Games/mods/castalia:
./bin/d2r-char list

# Generate a Paladin at level 53 with waypoints through Act 3 Nightmare and 500,000 stash gold:
./bin/d2r-char create PALADIN --class pal --level 53 --wp a3nm --stash-gold 500000

# Refund all skill points (and optionally reset stats or level) on an existing test character:
./bin/d2r-char reset SORC
./bin/d2r-char set ASSASSIN --level 40 --wp a1nm --stash-gold 1000000

# Ingest an in-game prepared character (holding a Horadric Cube & runes) as a reusable template:
./bin/d2r-char save-template TESTER --as default
```

---

## 6. Castalia Launcher, Campaign Hub & Bundled D2RLoader Plugins

### Desktop Launcher (`castalia_hub/`) & Cloudflare Worker (`worker/`)
- **Distribution:** Windows ships via Inno Setup **`CastaliaLauncher-Setup.exe`** (and portable `castalia-launcher-win64.zip`, built by `.github/workflows/build-launcher.yml` using PSF-signed embeddable Python 3.12 + `CloseApplications=force`); Linux runs `./bin/d2r-launcher` directly.
- **Profile Isolation & Split Stash:** Saves live under `~/.local/share/castalia-hub/profiles/` (`solo/`, `_global_stash/`, `campaign-<id>/`) and are swapped cleanly into the live D2R save dir on launch, restoring `solo/` on exit.
- **Auto-Updates & Save Schema Migration:** `ensure_version_installed()` downloads `castalia-v*.zip` with SHA-256 verification, syncs `plugins/`, `plugins_disabled/`, and `config/`, and runs `check_save_schema_migration()` — automatically archiving pre-upgrade saves into `profiles_archive/schema_v<old>_<ts>/` whenever `save_schema` increments on a breaking release (excluding the active launch target).
- **Campaign Hub API:** Cloudflare Worker + D1 (`castalia-campaign-hub.d2rcastalia.workers.dev`) powers **🏆 Pilgrimage** (4 brackets: Full / Normal / Nightmare / Hell, SHA-256 continuity, Host `🟢 LIVE` gate, Hall of Heroes) and **⚔️ Open Party**, posting live session embeds to Discord `#lfg-sessions`.
- **Host Networking:** Hosts expose TCP `4000` via free router port forwarding or a `playit.gg` Custom TCP Tunnel ($3/mo, zero router config), optionally fronted by `bin/d2r-tcp-guard` (`D2RTcpGuard`).

### Development vs. Live Environment Isolation (`castalia-dev` vs. `castalia`)
Local git checkouts maintain two completely separate mod roots under `game/Diablo II Resurrected/mods/` so active development never contaminates live Solo/Co-Op campaigns:
- **Development (`mods/castalia-dev/`):**
  - Default build output of `tools/mod_builder/common.py` (`bin/d2r-build-mod.py`, `bin/d2r-class`) into `mods/castalia-dev/castalia-dev.mpq/`.
  - Dev plugins, config sidecars, and logs live under `mods/castalia-dev/d2rloader/{plugins,config,logs}/`.
  - Launched via `bin/d2r-launcher --dev` (runs from the current checkout) or `bin/d2r-mod --dev`.
- **Live / Production (`mods/castalia/`):**
  - Reserved for released builds (`bin/d2r-launcher` without `--dev` automatically syncs and execs a detached worktree at `origin/release`, and `bin/d2r-release` explicitly sets `D2R_MOD_NAME=castalia`).
  - Experimental `castalia.dll` builds must always be installed to `mods/castalia-dev/d2rloader/plugins/` and diagnosed via `mods/castalia-dev/d2rloader/logs/` — never into `mods/castalia/`.

### Bundled D2RLoader Plugins (`mods/castalia-dev/d2rloader/plugins/` in dev; `mods/castalia/d2rloader/plugins/` in release)
1. **`castalia.dll`** (`plugins/castalia/`, unified core plugin on `PluginSDK 0.6.0` / ABI 5, targeting `D2RLoader 1.4.2-beta+`):
   - **`D2RL::StatService` Reactive Stat Engine (`RulePlayers | RuleMonsters`):** Computes all 11 dynamic Sorceress Conduction Boons/Busts (Players, Mercenaries, Summons — depending on `target0` `*ID 173` + `unsentparam1` `*ID 84`), **Server-Authoritative Discrete Stamina Fatigue Bands** (`Winded 25–49%` / `Fatigued 10–24%` / `Exhausted 0–9%` with `3%` upward hysteresis, Barbarian `Bloodlust` exempt, synced to all Co-Op peers via `messageId = 10` with zero per-tick `stamina` cache churn), Unique Relic mechanics, and the **Unique Archetype Director** (`castalia-archetypes.json` hot-reloadable, 11 archetypes, 66 dual-archetype SuperUniques, `+20%` SuperUnique HP, uncapped SuperUnique ED, `+12%/p` Co-Op scaling, `-1` Tier Physical weakness floor, and Ghostly Champion `+50%` grid snapping).
   - **Wither Armor & Conditional Armor Break Audio (`CombatService` + `SoundService`):** Cancels `Wither Armor` (`skillId = 66`, `states.txt` ID `237`, custom curdled-blood `wither_armor` HD overlay) item procs silently on non-Phys-resistant monsters, and plays `castalia_armor_break` on UI thread (7-tick AoE cooldown, broadcast to Co-Op peers via `messageId = 9`) on OFF→ON breaks from `Taunt`, `War Cry`, and `Decrepify`.
   - **Co-Op Network Channel (`gCoreNetChan`):** `messageId 1..6` (respawn rearm, starter kits, inventory sort, buff sync), `7` (Unique archetype sync), `8` (live monster resist HUD sync), `9` (Armor Break SFX broadcast), `10` (Stamina Fatigue band broadcast), and `11` (2s Joiner RTT/jitter ping probe + `/ping` command + 30s `castalia.log` summary).
   - **Hidden Column-10 `Castalia Core` (`cc1..cc4`) & 7-Slot Mercenary (`mc1..mc3`) Framework:** Player inventories expand to `gridX = 11` (Column 10 masked off by `castalia_col10_mask.sprite`, holding `cc1` = `Pal Corpse Reap` + `stun-fatigue`/`stun-reset` and 3 free slots `cc2..cc4`); Mercenary panels use a clean 7-slot UI (`drop_mercenary_equipment_on_hire = false` enforced in mod-local `d2rloader.toml`). On death-respawn for Solo, Host, and Co-Op Joiners (P2–P8), `castalia.dll` re-arms `cc1..cc4` via `LifecycleService::PlayerResurrected` + `NetworkService` + `ThreadService::runOnGameThread` + `InventoryService`/`ItemService`.
   - **Auto-Host / Join Guide, Telemetry & Expedition Mode:** Displays Host/Join guidance from `castalia_launch_intent.json`, logs zone telemetry + `/n` playtest notes, and when Expedition Mode is toggled ON, erases field Waypoint stones and enforces 15-second one-way Summoning Stone portals.
2. **`d2rl-horror-night.dll`** (`plugins/castalia-atmosphere/`, pinned MIT adapter for `latedozer/Horror-mod`): Client-only **Heart of Darkness Ambience** driven by 0–100% per-zone `darkPct`/`stormPct` in `levels.tsv`, toggled via Launcher checkbox & volume slider.
   *(Note: `d2rl-ruffneckk-vendor-stock-refresh.dll` was retired in `v1.0.15` in favor of D2RLoader 1.4.1's native vendor stock refresh.)*

---

## 7. Gated Release & Vanilla-Sync Workflows

### Save-Aware SemVer Releases (`bin/d2r-release`)
1. **Prepare on `master`:**
   ```bash
   ./bin/d2r-release prepare <patch|minor|major|X.Y.Z> [--compat compatible|respec|breaking] [--notes "..."]
   ```
   Bumps `tools/mod_builder/mod_config.json` (`save_schema += 1` when `breaking`), updates `CHANGELOG.md`, runs the full `d2r-build-mod.py` build + 93-test verification + Compendium rebuild, packages `dist/castalia-vX.Y.Z.zip` (mod data + bundled plugins + configs) & `.sha256`, creates a Draft GitHub Release, and opens a Release PR into `release`.
2. **Publish:** Merging the Release PR into `release` triggers `.github/workflows/release-publish.yml`, which builds & attaches `CastaliaLauncher-Setup.exe`, promotes the Draft Release, deploys GitHub Pages from `release`, and posts the release embed to Discord (with crimson Fresh-Start warning on `breaking` releases).

### Controlled Blizzard Patch Sync (`bin/d2r-vanilla-sync`)
Never overwrite `vanilla-reference/` blindly after a Blizzard patch. Always run:
```bash
./bin/d2r-vanilla-sync stage    # Extract updated Blizzard tables to staging dir
./bin/d2r-vanilla-sync audit    # Diff staged schema/rows against vanilla-reference/
./bin/d2r-vanilla-sync apply    # Selectively apply (schema-only / accept / keep)
```

### Blizzard D2R Binary Patch Runbook (`castalia.dll` RVAs & Memory Probes)
All `D2RL::*Service` hooks (`StatService`, `EncounterService`, `OverlayService`, `WidgetService`, `NetworkService`, `InventoryService`, `ItemService`, `LifecycleService`, `ThreadService`, `ChatCommandService`, `InputService`) and `/players N` convergence (`Settings.json` mtime poller) are **zero-RVA / patch-proof**. Several struct layouts (`Unit::pInfo`, `Unit::pStatListEx`, `Room::pRoomsNear`, `MonsterData::wUniqueNo`, `MonsterData::anEnchants`) are also **auto-discovered at runtime**.

The only `D2R.exe` binary-coupled addresses live at the top of [`plugins/castalia/src/server_module.cpp`](file:///home/grant/games/d2r/plugins/castalia/src/server_module.cpp#L51-L70) (currently verified for **D2R `3.4.95032`**):

| Symbol | `3.4.95032` RVA / Offset | Purpose | How to Re-Acquire on Next D2R Patch |
| :--- | :---: | :--- | :--- |
| `kRvaFrame` + `kFrameEntry[16]` | `0x406550` | Server tick hook (`Game* game`) driving Stamina/Recoup, Expedition one-way portals, minion linking, and 5-tick Host→Joiner resist sync | `ApiInstallInlineHook` verifies `kFrameEntry[16]` and logs `ERROR: ApiInstallInlineHook(Frame ...)` loudly on mismatch. Match function signature / call-graph in unpacked `D2R.exe` dump (Ghidra) and update `kRvaFrame` + `kFrameEntry[16]`. |
| `kRvaIterPlayers` | `0x490d00` | `GAME_ForEachPlayer(Game*, cb, ctx)` | Match signature / xrefs from `kRvaFrame` in unpacked `D2R.exe` dump. |
| `kRvaUnitRoom` | `0x34b440` | `UNITS_GetRoom(Unit*)` | Match signature / xrefs in unpacked `D2R.exe` dump. |
| `kRvaRoomLevel` | `0x2efc10` | `DUNGEON_GetLevelIdFromRoom(Room*)` | Match signature / xrefs in unpacked `D2R.exe` dump. |
| `kRvaFindUnit` | `0x48fe80` | `GAME_FindUnit(Game*, type, id)` | Match signature / xrefs in unpacked `D2R.exe` dump. |
| `kRvaDetachUnit` | `0x4a5800` | `UNITS_DetachFromRoom(Unit*)` *(Expedition field WP & 15s portal cleanup)* | Match signature / xrefs near `kRvaRemoveUnit` in unpacked `D2R.exe` dump. |
| `kRvaRoomForget` | `0x2ef4d0` | `ROOM_RemoveUnit(Room*, Unit*)` *(Expedition cleanup)* | Match signature / xrefs near `kRvaRoomLevel` in unpacked `D2R.exe` dump. |
| `kRvaRemoveUnit` | `0x48faa0` | `GAME_RemoveUnit(Game*, Unit*)` *(Expedition cleanup)* | Match signature / xrefs near `kRvaFindUnit` in unpacked `D2R.exe` dump. |
| `kRvaHoverData` | `0x2a41630` | Global `D2RHoverData { uint8_t isHovered; uint8_t isItemTooltip; pad[2]; uint32_t unitType; uint32_t unitId; }` *(Unified Live Monster HUD — Host & Joiner)* | **Option A (Ghidra):** Follow xref from monster health-bar / tooltip renderer in unpacked `D2R.exe`. **Option B (30s Runtime Probe):** Hover a logged Unique monster (`unitId` from `castalia-expedition.log`), scan `.data` with region-level SEH for `{ 1, 0, ?, ?, 1, unitId }`, then unhover (`isHovered == 0`) — narrows to 1 exact RVA in 2 samples. |
| `kRoomUnitFirstOff` / `kUnitRoomNextOff` | `+0xa8` / `+0x160` | `Room::pUnitFirst` / `Unit::pRoomNext` linked-list traversal | Rarely changes across D2R patches; verify via `ProcessPlayerRoom` & Expedition portal lock test. |
| `ObjectData::nDestLevel` | `Unit+0x10` → `+0x00` | Zeroed on Field Object `59` to enforce one-way Town → Field Summoning Stone portals | Verify in `castalia-dev` with Expedition Mode ON: cast Summoning Stone in Blood Moor, confirm Field portal cannot be clicked back to Town and both portals vanish after 15s. |

**Post-Patch Verification Checklist (Always in `mods/castalia-dev/` first):**
1. Wait for matching D2RLoader release and run `bin/d2r-vanilla-sync stage → audit → apply`.
2. Update any shifted RVAs in `plugins/castalia/src/server_module.cpp`, rebuild `castalia.dll` via CI, and install into `mods/castalia-dev/d2rloader/plugins/`.
3. Launch `castalia-dev` and verify in `castalia-expedition.log`: clean `ApiInstallInlineHook`, `Discovered Unit::pStatListEx`, `Pre-measured ... exact D2R token widths`, live monster HUD hover (`kRvaHoverData` + `kRvaFindUnit`), and Expedition Mode 15s one-way portal expiry (`kRvaDetachUnit`/`kRvaRoomForget`/`kRvaRemoveUnit`).
4. Update `d2r_patch` in `docs/site/latest.json` (and `tools/mod_builder/mod_config.json` if applicable).
