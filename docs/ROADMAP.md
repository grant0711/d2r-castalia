# Castalia — Project Status & Next-Phase Roadmap

Single source of truth for what is shipped in **`v1.2.10`** and the staged roadmap (`v1.2.x` → `v1.5`) on `master`.

---

## 1. Shipped & Live (`v1.2.10`)

### Core Systems, Economy & Itemization
- **Zero-White / Field-First Loot & Crafting:** 7 Gem/Skull families (Shared Stash Gems tab ordered `Ruby → Sapphire → Topaz → Emerald → Diamond → Amethyst → Skull`, matching the 6-color elemental grammar) + 33 Semantic Runes + **7 Horadric Cube Recipes** (~394k rows; Runewords & NPC Gambling permanently disabled; zero player elemental/sunder pierce).
- **Hidden Vendor-vs-Field Item Split, Conduit Staves & High Light Radius:** Town vendor stock uses hidden `vshp` clones (vendor Cruel capped at `300% ED`, reserving `267–399%` Magic Cruel for field drops), while monster field drops receive a **200% quadratic boost** toward top-tier affixes (`Luminous`/`Solar`, `of Radiance`/`of the Sun`). Long (`Fire`), Gnarled (`Cold`), and Battle (`Lightning`) staff lines act as dedicated **Elemental Conduit Staves**, and automagic skill rolls use **Curated 2-Skill Pairs**.
- **50/50 Diegetic Archetype Drops & Brute Rewards:** Brutes, Casters, and Swarmers lean toward fitting equipment drops without starving potions, gems, or runes. Heavy Brutes award **+25% XP** and carry improved TreasureClass quality/NoDrop.
- **Unified 50% Combat Stamina Engine & Discrete Co-Op Fatigue Bands (`v1.2.5`):** Physical skills cost 0 Mana and scale with Stamina (`50% → 100%`). Below `50%` Stamina, **Server-Authoritative Discrete Fatigue Bands** (`Winded 25–49%` / `Fatigued 10–24%` / `Exhausted 0–9%` with `3%` upward hysteresis, synced to all Co-Op peers via `messageId = 10`) replace continuous per-tick FRW/IAS/FCR/FHR/FBR drift, eliminating sprint and Co-Op animation desync. Smooth `Charge`/`Shield Slam`, Barbarian `Bloodlust` 1.5-Stamina floor, Potion/Elixir cooldowns, and hidden Column-10 `Castalia Core` (`cc1..cc4`).
- **Unique Relic Mechanics:** Vanilla-baseline Unique & Set reset with 20s Self-Repair charge replenishment, 4s Life/Mana/Stamina Recoup, uncapped Missing-Life ED, True On-Block Shield & Gear perks, Stand-Your-Ground (`1.5s`), First-Hit Guard (`4s`), and full Host + Joiner Co-Op parity.
- **Biomes of Sanctuary, Unique Archetype Director & 66 Curated SuperUniques (`v1.2.0`–`v1.2.5`):**
  - Curated 5-Act monster rosters (`mon == nmon`, Terror Zones & Heralds disabled) on a strict **5-tier 95%-capped resistance grid** (`5% / 15% / 25%` N/NM/H baseline; `±35% / ±70%` steps; `-1` Tier Physical weakness floor; Ghostly Champions snapped cleanly onto the grid; Incorporeal Wraiths/Swarms `150%` Phys Immune).
  - **11 Semantic Unique Archetypes** (`castalia-archetypes.json` hot-reloadable, `+12%/player` Co-Op scaling, uncapped SuperUnique ED, `+20%` SuperUnique Max HP) + **66 Curated Dual-Archetype SuperUniques** + **Minion Inheritance** (`50%` scaling boons, 1-step toned-down major resists `+3→+2` / `+2→+1` with intact `+1` resists & busts, Ravager minion Cursed), rendered on a unified live Host + Joiner Active Monster HUD (`Fire → Cold → Ltng → Pois → Phys → Mag`).
  - **Wither Armor & Conditional Armor Break Feedback (`v1.2.4` / `v1.2.10`):** Player/item 2-tier Armor Break uses dedicated **`Wither Armor`** (Skill `460`, `-70%` PDR, `states.txt` ID `237`, silver `defense_curse` overlay, custom shatter audio, cancels silently on non-Phys-resistant foes), cleanly decoupled from Ravager/Cursed monster **`Amplify Damage`** (Skill `66`, vanilla red overlay, exact `-50%` Physical Resist strip). `Taunt`, `War Cry`, and `Decrepify` play a heavy armor-shatter SFX on OFF→ON breaks, stopping cleanly at Neutral.
- **Mercenary Rework, Veteran Bond & Vodun Soul Totems (`v1.2.10`):**
  - Full 4-Act mercenary skill & synergy overhaul: curse-free Act 1 Rogues (`Inner Sight`/`Fire`/`Exploding`, `Slow Missiles`/`Cold`/`Freezing`, `Multiple Shot`/`Strafe`/`Critical Strike`), Act 2 Desert Mercs (`Normal: Prayer/Defiance/Blessed Aim`, `NM: Cleansing/Holy Freeze/Vigor`, `Hell: Thorns/Salvation/Redemption` + `Dodge` passive), Act 3 Iron Wolves (`50/33/17` cast weights with full synergy scaling via `maxstamina==0`), and Act 5 Barbarians (2H `Strike/Concentrate` vs. 1H `Frenzy/Flurry` with `Might`/`Concentration`/`Fanaticism`).
  - **Veteran Bond (`castalia.dll`, `/merc`):** Name-keyed loyalty progression (`char:classId:nameSeed` in `merc_bonds.json`, up to 60 levels raised together) granting up to `+30%` Life, `+120%` Def, `+120%` Phys ED, `+30%` Elem Dmg, and `+6` All Skills.
  - **3-Tier Vodun Soul Totems (`me1`/`me2`/`me3`):** `1×2` consumables (`7.5k / 30k / 60k` gold, Lv `1–30 / 1–60 / 1–99`) sold by Act healers with custom tilted Vodun sprites, Ghost Wand 3D ground models, diegetic `"I can't"` class voice in town/invalid states, and custom reversed-soul + wood-snap audio on in-field mercenary revival.
- **Inventory Auto-Sort, Expedition Mode & Heart of Darkness:** Atomic `10×4` Inventory auto-sorter (`Alt+S` / `/sort` / satchel button), optional **Expedition Mode** (no field WPs + 7-charge 15s Summoning Stone), and client-only **Heart of Darkness Ambience** (`d2rl-horror-night.dll`, MIT).
- **Castalia Launcher, Campaign Hub & D2RLoader `1.4.2-beta` (`PluginSDK 0.6.0`):** Windows `CastaliaLauncher-Setup.exe` + Cloudflare Worker/D1 + Discord `#lfg-sessions`/`#announcements`, **🏆 Pilgrimage**, **⚔️ Open Party**, **Solo Play**, Host TCP Guard (`4000 → 4001`), `/ping` Co-Op RTT/jitter monitor (`messageId = 11`), 1-click Mod Updates, Save Schema v2, and 93 automated invariant tests.

### Class Overhauls (`4 / 7` Shipped)
| Class | Status | Reference | Notes |
| :--- | :--- | :--- | :--- |
| **Paladin** | **30 / 30 Done & Playtested** | [`paladin.md`](file:///home/grant/games/d2r/docs/classes/paladin.md) | Aura Mana Devotion, 0-Mana recovery stances, Frontal Cleave `Vengeance`, Bouncing Chain `Blessed Hammer`, S-Curve Party `Conviction`, `Smite` + `Stun Fatigue`, smooth `Charge`. |
| **Barbarian** | **30 / 30 Done & Playtested** | [`barbarian.md`](file:///home/grant/games/d2r/docs/classes/barbarian.md) | Stamina Pendulum, `Bloodlust` Fatigue immunity & 1.5-Stamina floor, 2.0s Warcry cadence, `Shield Slam` (`148`), reckless-rage `Taunt` & `War Cry` Armor Break. |
| **Assassin** | **30 / 30 Done & Playtested** | [`assassin.md`](file:///home/grant/games/d2r/docs/classes/assassin.md) | All-weapon Martial Arts, 15m Combo Orbs (hold to imbue / release AoE / spend into empowered Sentries), `Omnislash`. |
| **Sorceress** | **30 / 30 Done** | [`sorceress.md`](file:///home/grant/games/d2r/docs/classes/sorceress.md) | Fire / Lightning / Cold (`30/30`), 3 Elemental Stances, 3 Cross-Tree Passives (`Expansion`/`Stasis`/`Arc`), and 3-Passive `Conduction`. |
| **Amazon** | **Next Class Up (Design Locked)** | [`amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) | Cadence (`Sighted`), Reactive Counters (`Riposte`/`Countershot`), Bow vs. Crossbow Siege split, Martial Stamina integration. |
| **Druid** | **Design Drafted** | [`druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md) | Twin stationary Totem Shrines (`deer_shrine` Portable Well, `horn_shrine` War Totem), lean co-op beasts, `Regrowth` HoT, *Rabid Death* Werewolf vs. Tank Werebear. |
| **Necromancer** | **Design Drafted** | [`necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md) | Battlefield Puppeteer & Architect: `Wither Armor`, `Decrepify`, tight-radius 1-Tier `Lower Resist` Magic Break (capped at Neutral), `Death's Command`, deterministic `Conduction` trio, Bone/Poison/Corpse loops. |

---

## 2. Active Next Queue (`v1.2.x`)

### A. Act Boss Reworks — Apex Encounters (Next Up!)
Design & build bespoke multi-phase encounters for **Andariel, Duriel, Mephisto, Diablo, and Baal** (see [`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md)):
- Distinct `<40%` HP enrage/phase shifts and signature skill/missile pressure tuned for both Solo and 2–8 player Co-Op.
- Player-count-aware tempo/skill scaling so Act Bosses sit decisively above SuperUniques as the true climax of each Act.
- Optional proximity `coop_bounty` (`+MF`/`+GF` for fighting together) & calibrated Co-Op Gem/Rune drops.

### B. Co-Op Networking & Latency Evaluation
- Benchmark real in-game Joiner RTT/jitter via **`/ping` + 30s `castalia.log` logging** comparing `playit.gg` relay vs. **direct port forwarding (`TCP 4000`)**.
- Based on measured latency/jitter gains, make Go/No-Go call on building the **Zero-Config P2P Co-Op Mesh** ([`docs/plans/HEADSCALE_TSNET_MESH.md`](file:///home/grant/games/d2r/docs/plans/HEADSCALE_TSNET_MESH.md)).

### C. Quick-Win Polish & Bug Fixes
1. **Long-Session `timeline_json` Telemetry Investigation:** Identify why multi-hour Host sessions (e.g. `tel-2f03191fe842`) occasionally upload `timeline_json = NULL` (likely payload size limit or log-tail edge case on exit).
2. **Berserk No-Shield Gate (`berserk.json`):** Switch from `itypea1 = "2hml"` to `itypea1 = "mele"` + `etypeb1 = "shie"` (1-variable in-game verify) so Berserk works with 2H, Dual-Wield, and 1H + empty offhand while blocking Shields.
3. **Dynamic 2H-Sword Grip Mastery (`weapons_armor.py` + `castalia.dll`):** Restore `1or2handed = "1"` on 2H Swords and dynamically select 1H vs. 2H Mastery via `InventoryService::getEquippedItem` + `StatService`.
4. **10-Second Rolling-Window Stun DR (`castalia.dll`):** Replace `cc1`'s `domeleeattack` `stun-fatigue`/`stun-reset` triggers with Host cast tracking of `Smite` / `Charge` / `Shield Slam` driving `shortparam1` (`100% → 75% → 50% → 25% → 0%`, 10s rolling reset).
5. **Expedition Mode Field-Gold Auto-Banking & Corpse-Run Resolve (`castalia.dll`):** Auto-deposit field gold pickups to personal stash + grant `+20% FRW` & `+50% Stamina Recovery` while naked on a corpse run (`equippedCount == 0`) so no-TP Expedition corpse runs never soft-lock.

---

## 3. Major Class Milestones (`v1.3` → `v1.5`)
- **`v1.3.0` — The Amazon (`30` Skills):** Implement [`docs/classes/amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) via `bin/d2r-class`.
- **`v1.4.0` — The Druid (`30` Skills):** Implement [`docs/classes/druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md).
- **`v1.5.0` — The Necromancer (`30` Skills — 7/7 Complete!):** Implement [`docs/classes/necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md).

---

## 4. Content & Infra Backlog (Nice-to-Have)
- **Signature Unique Items Content Pass:** Universal Geometry Stats (`+% Area`, `+% Duration`, `+N Projectiles`), grounded Relic identities, and Paladin `Redemption` Stamina restore on corpse consume.
- **Multi-Language Localization & In-Game Co-Op Chat Translator:** Overlay translations for ~500–800 modified Castalia strings + opt-in party chat translation via `HttpService`.
- **Shared Stash Materials Tab Repurpose:** 1-variable test of `AdvancedStashStackable = 1` persistence for Maluses, Keys, Identify Scrolls, Elixirs, and Potions.
- **3-Stage Release Pipeline (`Alpha / Beta / Stable`):** [`docs/plans/THREE_STAGE_PIPELINE.md`](file:///home/grant/games/d2r/docs/plans/THREE_STAGE_PIPELINE.md).
- **Campaign & Hub Polish:** Campaign-seeded `levels.txt` swapper, Hall of Heroes per-player playtime, Hell Pilgrimage starter kits, Discord OAuth2, unlisted invite-code campaigns, D2RLoader auto-updater, and Cloud `.d2s` Save Vault.
