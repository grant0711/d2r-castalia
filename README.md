# Castalia

**The Playthrough *Is* the Game.**

**Castalia** is a **playthrough-focused Co-Op (and Solo) overhaul** of *Diablo II: Resurrected* built for players who want to hop in with friends, stay *inside* the game, slay monsters from Act 1 Normal to Act 5 Hell, and hop back out — **with zero endgame treadmill, zero wiki alt-tabbing, and zero 24/7 ladder grind.**

> **Download, Co-Op Discord & Interactive Skill Compendium:**
> - **1-Click Windows Launcher & Latest Release:** **[GitHub Releases](https://github.com/grant0711/d2r-castalia/releases/latest)**
> - **Co-Op Campaigns & Playtests:** **[Join the Castalia Discord](https://discord.gg/3mMNCnaze4)**
> - **Strategy Guide & Skill Trees:** **[https://grant0711.github.io/d2r-castalia/](https://grant0711.github.io/d2r-castalia/)** (or open **[`docs/site/index.html`](docs/site/index.html)** locally)

---

## Why Castalia?

**Castalia is not a competitor to endgame-focused overhauls — it is an entirely different concept.** Where endgame overhauls shine as deep, long-term farming sandboxes, Castalia is built for players who want a **self-contained, playthrough-first Co-Op (or Solo) adventure** from Act 1 Normal to Act 5 Hell. Everything in Castalia flows naturally from five simple principles:

1. **No Endgame — The Journey *Is* the Point:** Act 1 Normal → Act 5 Hell *is* the entire game. Once that clicks, every signature rule makes immediate sense: *of course* there are no Town Portals or universal `Teleport` — why would anyone want to skip past the very playthrough they came to play?
2. **Stay *In* the Game (Zero Wikis, Zero Spreadsheets):** No encyclopedic item databases to study, no runeword cheat sheets to alt-tab to, no 200-recipe Cube manuals. Just **7 memorizable Horadric Cube recipes**, readable monster weaknesses printed right beneath their health bars, instant in-town **Vendor Stock Refresh**, and every item rarity (Magic, Rare, Crafted, Unique, Set) staying useful from Level 1 to Hell Baal.
3. **Built for Busy Schedules (D&D-Style Co-Op + Drop-In Ready):** No empty public lobbies or endless ladder grinds. Schedule a weekly 2-hour session with friends or hop into a public 8-player **Open Party** in 1 click. Missed a week? Spin up a level- and Act-matched **Drop-In character** with starter gold, gems, and runes and jump straight back into the fight. The **Castalia Launcher** auto-detects D2R, handles 1-click Hosting & Direct Join, isolates your saves cleanly, and includes a safe 1-click **Uninstall** that never touches vanilla D2R or other mods.
4. **Asynchronous Competitive Co-Op (Pilgrimage & Hall of Heroes):** Instead of racing to Level 99 on a 24/7 ladder, **Pilgrimage Mode** tracks your party's cumulative playtime across sessions (with SHA-256 save continuity) so small groups can compete asynchronously on the **Hall of Heroes** leaderboard for the fastest **Normal, Nightmare, Hell, or Full Act 1 → Hell Baal** clear — on *your* own schedule.
5. **Tuned From Real Playthroughs (Transparent & Opt-Outable):** Every Act from Normal through Hell is actively balanced so combat stays tense and rewarding — no sudden brick walls and no sleepy steamrolls. The Launcher collects anonymous gameplay balance stats (zone pacing, deaths, and optional post-session difficulty ratings — zero personal data, toggleable anytime in Settings) so real player runs directly guide patch tuning.

---

## Quick Start

### What You See Is How It Works
- Every monster prints its **elemental vulnerability, resistance, and combat trait** directly beneath its health bar.
- Physical silhouettes tell the truth: if a monster is **small**, it is fast, numerous, and fragile; if it is **huge**, it is slow, solitary, and hits like a truck.
- Intuitive connections reward paying attention to the world: town mystics and sages stock caster gear, heavy tower shields slow your block recovery in exchange for armor, and pulling on an enclosed greathelm narrows your light radius in the dark.

### The 7 Horadric Cube Recipes
Everything in the item and crafting economy revolves around **7 Horadric Cube recipes** using materials you find in the world and two tools sold in town (**`Blacksmith's Malus`**, bought from any town's Gamble screen, and **`Untempered Malus`**, bought from Charsi and tempered via her *Tools of the Trade* quest):

| Goal | Horadric Cube Inputs | Output |
| :--- | :--- | :--- |
| **1. Craft Any Item** | **Any Magic Item** + **1 Gem / Skull** + **2 Runes** | **Crafted Item** stamped with the Gem's stat + both Runes' stats *(scaled by Gem quality)* + `1–4` random affixes |
| **2. Distill a Unique / Set** | **Any Unique or Set Item** + **Blacksmith's Malus** + **Magic Jewel** | **Crafted Jewel** containing that Unique or Set item's **Top 4 signature stats** |
| **3. Punch Sockets** | **Unsocketed Weapon / Armor** + **Blacksmith's Malus** + **Perfect Skull** | Adds **1 to 2 Sockets** to the item *(works on Magic, Rare, Crafted, Set, or Unique)* |
| **4. Clear Sockets** | **Socketed Weapon / Armor** + **Blacksmith's Malus** + **Perfect Skull** | **Clears all sockets** on the item *(destroying socketed contents so you can re-socket)* |
| **5. Upgrade Item Base Tier** | **Normal or Exceptional Item** + **Tempered Malus** *(Charsi Quest)* | Upgrades the item's base tier (**Normal $\rightarrow$ Exceptional** or **Exceptional $\rightarrow$ Elite**, 3 per playthrough) |
| **6. Combine / Split Runes & Gems** | **`2x` Identical Gems/Runes** *—or—* **`1x` Rune + `1x` Gem** | **Upgrades** `2-to-1` into the next tier *—or—* **Splits** a Rune into lower runes (`50%` to `100%` recovery by Gem tier) |
| **7. Open a Lockbox** | **Crude / Iron / Ornate Lockbox** + **Matching Lockbox Key** *(Sold in Town)* | Unlocks the **Unique or Set item** sealed inside |

---

## Core Design Principles

1. **Simple Pieces, Infinite Combinations**:
   - Traditional Runewords are removed. Instead, **7 Gem & Skull Families** and **33 Semantic Runes** each grant strictly **one property per slot** with zero overlap.
   - Placing **any Magic item + 1 Gem/Skull + 2 Runes** into the Horadric Cube stamps what you see on the Gem and the two Runes directly onto your item, scaled by the quality of the Gem.
2. **Keeping the World Intact (Expedition Mode & Heart of Darkness)**:
   - Town Portals, Rejuvenation potions, and universal `Teleport` do not exist. Health and Mana potions restore over time on a short cooldown, **Preparation Elixirs** (*Thawing*, *Antidote*, *Stamina*) sustain long pushes, and **Wells** and **Recovery Shrines** act as tactical field checkpoints.
   - **Expedition Mode (Optional Solo or Locked Campaign Ruleset):** Removes all 34 field Waypoints (keeping only the 5 Town WPs) and equips every fresh character with a 7-charge **Summoning Stone** that opens a **15-second one-way Town → Field portal** for fallen allies — unlocking the **Ascendant Expedition** top Hall of Heroes tier.
   - **Heart of Darkness Ambience (Client-Side Optional Toggle):** Smooth 0–100% per-zone lighting and Act-specific storm progression (adapted from [`latedozer/Horror-mod`](https://github.com/latedozer/Horror-mod), MIT), making **Light Radius** — including new `Luminous`/`Solar` and `of Radiance`/`of the Sun` rolls on Shields & Body Armor — a real tactical stat.
3. **Field-First Loot, Every Item Color Has Its Own Crown & No Free Immunity Breakers**:
   - A hidden **Vendor-vs-Field item split** keeps town vendor odds balanced while monster field drops receive a **200% quadratic boost** toward useful and top-tier affixes (including Light Radius, Stamina, and Half Freeze).
   - **Magic (Blue)** items roll up to 2 affixes with higher single-stat ceilings and exclusive binary traits; **Rare (Yellow)** items roll up to 6 solid stats with low-level junk tiers pruned out; **Crafted (Orange)** items combine deterministic Gem + Rune stats with random rolls; **Uniques & Sets** retain their exact vanilla D2R baseline (or can be distilled into **Crafted Jewels**).
   - **Transparent Unique & Set Ruleset (No Wiki Needed):** Uniques & Sets are modified *only* by narrow global rules — Runewords, Unique Charms (Sunder Charms, Annihilus, Torch, Gheed's), and Unique Jewels (Rainbow Facets) are disabled; Elemental Pierce converts to `+% Elemental Skill Damage`; `Cannot Be Frozen` becomes `Half Freeze Duration`; Gold Find is compressed (`0.45×`); Knockback is curated to Heavy 2H weapons & Crossbows; and retired/reworked skills (`Teleport`, `Lower Resist`, etc.) are stripped or swapped to balanced Castalia equivalents.
   - Sunder Charms and player sources of `-Enemy Elemental Resistance %` pierce do not exist; monsters use a readable 2-step **`−70% / −35% / +35% / +70%`** affinity curve (capped at **95%**, matching the player `+Max Res` cap) so overcoming resistant foes rewards multi-element toolkits, crowd control, and **7-Slot Mercenaries**.
4. **Less Screen Noise, Sharper Decisions & Rhythm in Combat**:
   - Monster density is lower, every combat zone spawns **strictly 1 random Unique Boss Pack**, breakable clutter is disabled, 100% of equipment drops are at least **Magic (Blue)**, and **26 Optional Exploration Dungeons** offer heightened challenge and rewards.
   - Reworked classes (**Paladin**, **Barbarian**, **Assassin**, and **Sorceress**) revolve around active combat rhythms rather than passive town pre-buffs. See **[The Castalia Compendium](https://grant0711.github.io/d2r-castalia/)** for all 120 skill descriptions and live calculators.
5. **A Gold Economy That Matters & Castalia Launcher**:
   - Vendor sell-back prices are capped low so Gold is earned from combat, **Super Chests**, and **Gold Find** — and spent on repairs, Maluses, Lockbox Keys, and Act-partitioned Magic vendors (with an instant **Town Vendor Stock Refresh** button built into D2RLoader 1.4.2+, pioneered by [`RuffDood/RuffnecKk-D2RLoader-Suite`](https://github.com/RuffDood/RuffnecKk-D2RLoader-Suite), MIT).
   - The **Castalia Launcher** (`CastaliaLauncher-Setup.exe` / `./bin/d2r-launcher`) handles 1-click Mod Updates, custom-level **Solo Play** (Level 1–99, any Act/WP, 1-click Respec), scheduled D&D-style **Co-Op Campaigns** with isolated profiles, and automatic save-schema archiving on major releases.

---

## Deterministic Build & Verification Pipeline

All mod data files (`castalia/data/`), invariant checks, and the strategy guide website ([`docs/site/index.html`](docs/site/index.html)) are built from a single deterministic pipeline so that documentation and in-game values can never drift:

```bash
./bin/d2r-build-mod.py
```

Running `./bin/d2r-build-mod.py`:
1. Transforms pristine reference tables from `vanilla-reference/` into `castalia/data/` (`game/Diablo II Resurrected/mods/castalia/castalia.mpq/data/`).
2. Runs the full invariant verification suite (`tools/mod_builder/verify.py`).
3. Rebuilds [`docs/site/index.html`](docs/site/index.html) (`tools/build_site.py`) directly from the compiled `.txt` and `.json` outputs in `castalia/data/`.

### Developer Documentation
- **Roadmap & Class Status**: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- **Technical Architecture & CLI Reference**: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Per-Class Technical References**: [`docs/classes/`](docs/classes) (`paladin.md`, `barbarian.md`, `assassin.md`, `sorceress.md`, `amazon.md`)
- **Engine Reference & Pitfalls**: [`docs/engine/FUNCTIONS.md`](docs/engine/FUNCTIONS.md) & [`docs/engine/STATS_AND_PITFALLS.md`](docs/engine/STATS_AND_PITFALLS.md)
