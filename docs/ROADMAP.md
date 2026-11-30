# Castalia — Project Status & Next-Phase Roadmap

Single source of truth for what is shipped in **`v1.0.2`** and what is queued next on `master`.

---

## 1. Shipped & Live (`v1.0.2`)

### Core Systems, Economy & Itemization
- **Zero-White / Field-First Loot & Crafting:** 7 Gem/Skull families + 33 Semantic Runes + **7 Horadric Cube Recipes** (~394k rows; Runewords permanently disabled; zero player elemental/sunder pierce).
- **Hidden Vendor-vs-Field Item Split & High Light Radius:** Town vendor stock uses hidden `vshp` clones keeping vendor odds balanced, while monster field drops receive a **200% quadratic boost** toward useful and top-tier affixes (`field_affix_boost_pct = 200`, including Light Radius, Stamina, and Half Freeze). Added `Luminous` (+3) / `Solar` (+4) prefixes and `of Radiance` (+3) / `of the Sun` (+5) suffixes on Shields & Body Armor.
- **Global Martial Stamina, Stamina Fatigue & Stun Fatigue:** Physical skills cost 0 Mana and scale with Stamina (`50% → 100%`; `0` stun below `33%`). Hidden `automagic` Groups `324`/`325` drive Stamina Fatigue & Stun Fatigue/Reset.
- **2-Step Monster Resistance Affinities:** Monsters shift by **`−70% / −35% / +35% / +70%`** off the `10%/20%/30%` baseline (capped at `99%`, `++` marker for `±70%`, `coldeffect = 0` on Cold-Resistant foes), paired with **10-Slot Mercenaries**.
- **Expedition Mode & Summoning Stone (`castalia-expedition.dll` v0.5.1):** Optional Solo toggle or locked Campaign ruleset disabling all 34 field Waypoints (keeping 5 Town WPs) and granting every fresh character a 7-charge **Summoning Stone** (`est`, 15-second one-way Town → Field ally summon portal). Unlocks **Ascendant Expedition** (Full Pilgrimage + Expedition + Isolated Stash) as the top Hall of Heroes tier and grants completed-Act Waypoints when cloning to Solo.
- **Heart of Darkness Ambience (`d2rl-horror-night.dll`):** Client-only optional 0–100% per-zone lighting & Act-specific storm progression adapted from [`latedozer/Horror-mod`](https://github.com/latedozer/Horror-mod) (MIT), with Launcher toggle and volume slider.
- **Instant Town Vendor Stock Refresh (`d2rl-ruffneckk-vendor-stock-refresh.dll`):** Instant in-town vendor refresh button adapted from [`RuffDood/RuffnecKk-D2RLoader-Suite`](https://github.com/RuffDood/RuffnecKk-D2RLoader-Suite) (MIT).
- **Castalia Launcher, Campaign Hub & Gated Release Pipeline:** Python 3.12 `castalia_hub` + Windows `CastaliaLauncher-Setup.exe` + Cloudflare Worker/D1 (`castalia-campaign-hub.d2rcastalia.workers.dev`) + Discord `#lfg-sessions`/`#announcements`, featuring **🏆 Pilgrimage** (4 brackets + Hall of Heroes), **⚔️ Open Party**, **Solo Play** (custom Level 1–99 & Act/WP creator, 1-click Respec), **1-click Mod Updates + Solo auto-update**, **Save Schema v2 auto-archiving**, and **66+ automated invariant tests**.

### Class Overhauls
| Class | Status | Reference | Notes |
| :--- | :--- | :--- | :--- |
| **Paladin** | **30 / 30 Done & Playtested** | [`paladin.md`](file:///home/grant/games/d2r/docs/classes/paladin.md) | Aura Mana Devotion, 0-Mana recovery stances, Frontal Cleave `Vengeance`, Bouncing Chain `Blessed Hammer`, S-Curve Party `Conviction`, `Smite` + `Stun Fatigue`, rebalanced `Fist of the Heavens`. |
| **Barbarian** | **30 / 30 Done & Playtested** | [`barbarian.md`](file:///home/grant/games/d2r/docs/classes/barbarian.md) | Stamina Pendulum, `Bloodlust` Fatigue immunity, 2.0s shared Warcry cadence, `Shield Slam` + `Stun Fatigue`, `Frenzy` velocity cap. |
| **Assassin** | **30 / 30 Done & Playtested** | [`assassin.md`](file:///home/grant/games/d2r/docs/classes/assassin.md) | All-weapon Martial Arts, 15m Combo Orbs (hold to imbue / release AoE / spend into empowered Sentries), `Omnislash`. |
| **Sorceress** | **30 / 30 Done** | [`sorceress.md`](file:///home/grant/games/d2r/docs/classes/sorceress.md) | Fire (`10/10`), Lightning (`10/10`), Cold (`10/10`), 3 Elemental Stances, 3 Cross-Tree Passives (`Expansion`/`Stasis`/`Arc`), and 3-Passive `Conduction`. |
| **Amazon** | **Next Up (Design Locked)** | [`amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) | Cadence (`Sighted`), Reactive Counters (`Riposte`/`Countershot`), Bow vs. Crossbow split, Martial Stamina integration. |
| **Druid** | **Upcoming** | [`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md) | Stationary targetable Life/Mana Totems (`item_healafterkill`/`item_manaafterkill`), lean co-op companions, Stamina shapeshifting. |
| **Necromancer** | **Upcoming** | [`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md) | Quality-over-quantity co-op summon roster, tactical Curses (respecting zero-pierce boundary), Bone/Poison/Corpse loops. |

---

## 2. Next-Phase Queue

### A. Quick Fixes & Playtest Polish
1. **Expedition Plugin Room-Seam Fix (`castalia_expedition.cpp`):** Scan adjacent rooms (`pRoomsNear`) alongside the player's current room so Summoning Stone portals cast near room boundaries are always caught on frame 1.
2. **Sorceress Cold Playtest & Balance Pass:** Playtest Cold (`10/10`) in-game and benchmark against Fire/Lightning via `bin/d2r-balance`.
3. **Assassin Finisher Audit:** Audit Charges 1/2/3 release radii, projectile counts, and travel ranges across all 5 Charge-Up skills ([`assassin.md`](file:///home/grant/games/d2r/docs/classes/assassin.md#L107-L108)).
4. **Expedition-Path Resistance Cohesion & Trade-Window Stability:** Audit multi-zone monster resistance spreads along continuous expedition legs (e.g., Act 2 Rocky Waste → Claw Viper Temple) and run a 1-variable Host↔Joiner trade-window stability check.

### B. Remaining Class Overhauls
1. **Amazon Overhaul (`30` skills):** Implement [`docs/classes/amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) using the unified `bin/d2r-class` JSON spec engine.
2. **Druid & Necromancer Overhauls (`30` skills each):** Stationary Life/Mana Totems, lean co-op summon armies (investigating non-colliding summons), and full 6-tier Castalia skill grids.

### C. Dynamic Co-Op Encounters, Bounty & Anti-Cheat ([`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md))
- Deterministic Act Boss/Super Unique HP (`minHP = maxHP`) → `maxhp`-gated P2+/P4+ & `<50% HP` boss enrage phases → iconic monster family co-op escalation & combo packs.
- Proximity `coop_bounty` (`+MF`/`+GF` for active co-op combat), calibrated Gem/Rune `Picks + NoDrop` co-op scaling, tempered Paladin `Vigor` Stamina Recovery (`aurastat3`), and `CSvBits` Save Isolation (`strength` bits `10 → 11`).

### D. Launcher, Hub & Release Infra (Backburner / Nice-to-Have)
- **Built-in Host Scanner Shield:** Embed `castalia_hub.tcp_guard.D2RTcpGuard` directly inside the Launcher for zero-setup Windows/Linux scanner protection.
- **Hall of Heroes Per-Player Playtime:** Track `rsvps.play_seconds` & `sessions_joined` on exit and snapshot contributors into Hall of Heroes.
- **Custom NM/Hell Pilgrimage Starter Kits** (`tools/char_templates/`), **Staging Cloudflare Worker (`[env.staging]`)** for pre-prod UAT, and **Automated Nexus Mods API Upload** in `release-publish.yml`.
- **Phase 2 Backburner:** Discord OAuth2 (`identify` scope, `@mention` pings), unlisted invite-code campaigns, D2RLoader auto-updater, Cloud `.d2s` Save Vault, and 0-click auto-join once D2RLoader ships `WidgetService`.
