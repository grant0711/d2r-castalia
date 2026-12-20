# Castalia — Project Status & Next-Phase Roadmap

Single source of truth for what is shipped in **`v1.1.2`** and the staged release roadmap (`v1.2` → `v1.5`) on `master`.

---

## 1. Shipped & Live (`v1.1.2`)

### Core Systems, Economy & Itemization
- **Zero-White / Field-First Loot & Crafting:** 7 Gem/Skull families + 33 Semantic Runes (including `r15` Vigorous) + **7 Horadric Cube Recipes** (~394k rows; Runewords & NPC Gambling permanently disabled; zero player elemental/sunder pierce).
- **Hidden Vendor-vs-Field Item Split & High Light Radius:** Town vendor stock uses hidden `vshp` clones keeping vendor odds balanced, while monster field drops receive a **200% quadratic boost** toward useful and top-tier affixes (`field_affix_boost_pct = 200`, including Light Radius, Stamina, and Half Freeze). Added `Luminous` (+3) / `Solar` (+4) prefixes and `of Radiance` (+3) / `of the Sun` (+5) suffixes on Shields & Body Armor.
- **50/50 Diegetic Archetype Drops & Brute Rewards (`v1.1.0`):** Brutes, Casters, and Swarmers lean toward fitting equipment drops without starving potions, gems, or runes. Heavy Brutes award **+25% XP** and carry improved TreasureClass quality/NoDrop.
- **Unified 50% Combat Stamina Engine & `D2RL::StatService` (`v1.0.23`–`v1.1.2`):** Physical skills cost 0 Mana and scale with Stamina (`50% → 100%`). All Stamina thresholds share a single **`50%` line** (Fatigue onset, 2× front-loaded recovery, Knockback & Stun cutoffs). Weapon-weight swing drain (`3.0% / 4.5% / 7.5%`), Crossbow exemption, smooth `Charge` (`107`) & `Shield Slam` (`148`) velocity (`+40%` floor at 0% Stamina, Fatigue FRW/IAS suspended during `dwMode == 18` so zero rubber-banding), Barbarian `Bloodlust` 1.5-Stamina floor & plateaued Life Drain, Potion & Elixir cooldowns with anti-stacking, and hidden Column-10 `Castalia Core` (`cc1..cc4`, auto-rearmed on Solo/Host/Co-Op respawn).
- **Unique Relic Mechanics (`v1.0.24`):** Vanilla-baseline Unique & Set reset with transparent global rules, 20s Self-Repair skill charge replenishment (active & swap), 4-second Life/Mana/Stamina Recoup, uncapped Missing-Life Enhanced Damage, True On-Block Shield & Gear perks, Stand-Your-Ground (`1.5s` stationary), First-Hit Guard (`4s` untouched), and full Host + Joiner Co-Op parity.
- **Biomes of Sanctuary (`v1.1.0`–`v1.1.1`):** Curated 5-Act monster rosters with `±35% / ±70%` elemental affinity grid (capped at `99%`, `++` marker for `±70%`, `coldeffect = 0` on Cold-Resistant foes, unbreakable `ResDm = 150%` Incorporeal Wraiths), `mon == nmon` Normal/NM/Hell roster parity, Terror Zones & Heralds disabled, **Unique Hulk Captains** leading in-zone biome retinues (including Black Marsh's cloned `brute6` Yeti keeping Treehead Woodfist vanilla), **7-Slot Mercenaries** (`mc1..mc3`), and 4-pillar 399-zone Difficulty Index snapshots.
- **Inventory Auto-Sort (`v1.1.0`–`v1.1.1`):** Atomic `10×4` Inventory auto-sorter (Horadric Cube untouched, Col 10 `cc1..cc4` hard-pinned) with a native `100×100` tarnished-metal satchel button on the Inventory panel, rebindable `Alt+S` hotkey, `/sort` command, Co-Op Joiner→Host relay, and live hot-reloading category/direction config (`castalia-sort.ini`) in the Castalia Launcher.
- **Expedition Mode & Summoning Stone (`castalia.dll`):** Optional Solo toggle or locked Campaign ruleset disabling all 34 field Waypoints (keeping 5 Town WPs) and granting every fresh character a 7-charge **Summoning Stone** (`est`, 15-second one-way Town → Field ally summon portal). Unlocks **Ascendant Expedition** as the top Hall of Heroes tier.
- **Heart of Darkness Ambience (`d2rl-horror-night.dll`):** Client-only optional per-zone lighting, cave pupil dark adaptation, pure-black loading screens, per-Act HDR passes, Harrogath alpine snow, and Act-specific storm progression under one Launcher Atmosphere toggle.
- **Castalia Launcher, Campaign Hub & Gated Release Pipeline:** Python 3.12 `castalia_hub` + Windows `CastaliaLauncher-Setup.exe` + Cloudflare Worker/D1 (`castalia-campaign-hub.d2rcastalia.workers.dev`) + Discord `#lfg-sessions`/`#announcements`, featuring **🏆 Pilgrimage**, **⚔️ Open Party**, **Solo Play**, built-in Host TCP Guard (`4000 → 4001`), rolling `.d2s` backups, skill-sequence & zone telemetry (`sk`/`sw`/`seq`), 1-click Mod Updates, Save Schema v2 auto-archiving, and 92 automated invariant tests.

### Class Overhauls
| Class | Status | Reference | Notes |
| :--- | :--- | :--- | :--- |
| **Paladin** | **30 / 30 Done & Playtested** | [`paladin.md`](file:///home/grant/games/d2r/docs/classes/paladin.md) | Aura Mana Devotion, 0-Mana recovery stances, Frontal Cleave `Vengeance`, Bouncing Chain `Blessed Hammer`, S-Curve Party `Conviction`, `Smite` + `Stun Fatigue`, smooth stamina-scaled `Charge`, rebalanced `Fist of the Heavens`. |
| **Barbarian** | **30 / 30 Done & Playtested** | [`barbarian.md`](file:///home/grant/games/d2r/docs/classes/barbarian.md) | Stamina Pendulum, `Bloodlust` Fatigue immunity & 1.5-Stamina floor, 2.0s shared Warcry cadence, `Shield Slam` (`148`) + `Stun Fatigue`, reckless-rage `Taunt` rework (`+35%` Dmg / `+25%` Speed vs `-6%..-25%` Phys Res & `-10%..-67%` AR), `Frenzy` velocity cap. |
| **Assassin** | **30 / 30 Done & Playtested** | [`assassin.md`](file:///home/grant/games/d2r/docs/classes/assassin.md) | All-weapon Martial Arts, 15m Combo Orbs (hold to imbue / release AoE / spend into empowered Sentries), `Omnislash`. |
| **Sorceress** | **30 / 30 Done** | [`sorceress.md`](file:///home/grant/games/d2r/docs/classes/sorceress.md) | Fire (`10/10`), Lightning (`10/10`), Cold (`10/10`), 3 Elemental Stances, 3 Cross-Tree Passives (`Expansion`/`Stasis`/`Arc`), and 3-Passive `Conduction`. |
| **Amazon** | **Next Class Up (Design Locked)** | [`amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) | Cadence (`Sighted`), Reactive Counters (`Riposte`/`Countershot`), Bow vs. Crossbow split, Martial Stamina integration. |
| **Druid** | **Design Drafted** | [`druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md) | Twin stationary Totem Shrines (`deer_shrine` Lvl 24 Portable Well, `horn_shrine` Lvl 32 War Totem with Stamina-Exemption), lean co-op beasts, `Regrowth` HoT, and *Rabid Death* Werewolf vs. Tank Werebear. |
| **Necromancer** | **Design Drafted** | [`necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md) | Battlefield Puppeteer & Architect: AI-manipulation Curses (no `Lower Resist`, reigned-in `Amp`/`Decrepify`), `Death's Command` swarm mark, deterministic `Conduction` trio (`Frost Mage` / `Storm Mage` / `Fire Golem`), and Bone/Poison/Corpse loops. |

---

## 2. Small One-Off Fixes & Quick Wins (Next `v1.1.x` Patches)
1. **Berserk No-Shield Gate (`berserk.json`):** Switch [`berserk.json`](file:///home/grant/games/d2r/tools/mod_builder/classes/barbarian/specs/berserk.json) from `itypea1 = "2hml"` to `itypea1 = "mele"` + `etypeb1 = "shie"` (1-variable verify in-game) so Berserk works with 2H weapons, Dual-Wielding, and 1H + empty offhand while blocking Shields.
2. **Dynamic 2H-Sword Grip Mastery (`weapons_armor.py` + `castalia.dll`):** Restore `1or2handed = "1"` (and scaled 1H `mindam`/`maxdam`) on 2H Swords in [`weapons_armor.py`](file:///home/grant/games/d2r/tools/mod_builder/weapons_armor.py), and use `D2RL::InventoryService::getEquippedItem` + `D2RL::StatService` so a 2H Sword held 1-handed (offhand occupied) scales with **One-Handed Mastery** and switches cleanly to **Two-Handed Mastery** when held 2-handed (offhand empty), with zero double-dipping.
3. **10-Second Rolling-Window Stun DR (`castalia.dll` `D2RL::StatService`):** Replace `cc1`'s `domeleeattack`/`attackedinmelee` `stun-fatigue`/`stun-reset` triggers with per-player Host cast tracking of `Smite` (`97`), `Charge` (`107`), and `Shield Slam` (`148`) driving `shortparam1` (`*ID 355`) directly (`100% → 75% → 50% → 25% → 0%`, resetting 10.0s after the last stun skill cast). Eliminates false stacks from `Zeal`/`Frenzy`, closes the boss-swing reset loophole, works across Solo/Host/P2–P8, and frees `cc1` slots.
4. **Expedition Mode Field-Gold Auto-Banking (`castalia.dll`):** Auto-deposit field gold pickups straight to personal stash up to cap (overflow to inventory) via `D2Game::AddPlayerStat` RVA so dying in no-TP Expedition Mode doesn't strand players at `0` gold in town unable to buy potions for a corpse run.
5. **Corpse-Run Resolve (`castalia.dll` `D2RL::StatService`):** Detect player death with equipped gear (`PLRMODE_DEATH`/`PLRMODE_DEAD`) → set `corpseRunActive = true` until `equippedCount > 0` (corpse claimed or gear equipped via `getEquippedItem` slots `1..10`). While naked on a corpse run, grant **`+20% FRW` + `+50% Stamina Recovery`** (synced Host↔Joiner via `CastaliaBuffSyncPacket`) — softens no-TP Expedition corpse runs with zero combat exploitability.

---

## 3. Staged Release Roadmap (`v1.2` → `v1.5`)

### `v1.2.0` — The Co-Op Crucible ([`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md))
- Exact `ulvl` + `maxhp` player-count detection (`clc6 = 1..8`) on all 5 Act Bosses (with **P2+ `<40%` HP bespoke enrage phases**) and cloned Super Uniques (linear `P2 → P8` scaling, no enrage).
- **Unique Archetype Director (`castalia.dll`, ABI 5 `EncounterService::decideAura` + `StatService` + `CombatService` + `OverlayService`/`WidgetService`):** Full C++ takeover of random Unique monster modifiers with **zero visual aura clutter** — make `Aura Enchanted` (`monumod` ID `30`, blanked string, returning `-1` / no visible aura) the sole random affix so 100% of random Unique spawns fire `decideAura(unitId, classId, monsterLevel, seed, unit)`. `castalia.dll` rolls deterministically from per-monster-family weighted pools across **core & behavioral archetypes** (*Juggernaut* [Phys+Slow], *Relentless* [Phys+Fast], *Frostbound*, *Stormcaller*, *Cinderborn*, *Blighted*, *Arcane*, plus behavioral archetypes: *Berserker* [enrages `<40%` HP], *Blood-Drinker* [life steal on unblocked hit], *Sapping* [calibrated Stamina drain], *Spined* [anti-spam thorns], *Spellbreaker* [`+35%` Elem/Mag Res, `-35%` Phys Res], *Stalker* [heavy opener, `-25%` HP]), applies live `RuleMonsters` stat rules, syncs `(unitId → archetype)` Host→Joiner via `NetworkService`, and renders **one clean archetype title + 3-word self-explanatory cue** (e.g. `Spellbreaker — Resists Elements · Weak to Steel`) via D2RLoader's HUD replacing vanilla's 5-keyword wall. **SuperUniques** (`superuniques.txt`) stay hand-curated and mostly vanilla with subtle diegetic touches.
- **AoE Taunt R&D (`castalia.dll`):** Optional C++ hook invoking `srvdofunc = 71` (`Taunt`) across nearby tauntable monsters when a tank Barbarian casts Taunt (or on post-block riposte).
- Linear `calc`-scaled **`coop_bounty`** (`+15%` MF / `+20%` GF per extra player, `60s` duration), calibrated Gem/Rune `Picks + NoDrop` co-op scaling, tempered Paladin `Vigor` Stamina Recovery (`aurastat3`), and `CSvBits` Save Isolation (`strength` bits `10 → 11`, if slated for a Major schema bump).

### `v1.3.0` — The Amazon (`30` Skills)
- Implement [`docs/classes/amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md): Pure-DPS Amazon (`Sighted`, `Riposte`, `Countershot`, Bow vs. Crossbow Siege, `Javelin Barrage`) via `bin/d2r-class`.

### `v1.4.0` — The Druid (`30` Skills)
- Implement [`docs/classes/druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md): Co-op Flex Specialist (`deer_shrine` Lvl 24 Portable Well, `horn_shrine` Lvl 32 War Totem with Stamina Exemption, lean Beasts, `Regrowth` HoT, `Heartwood Strike`, short-duration *Rabid Death* Werewolf vs. Iron Bear + corpse-extended forms).

### `v1.5.0` — The Necromancer (`30` Skills — Completes 7 / 7 Classes!)
- Implement [`docs/classes/necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md): Battlefield Puppeteer & Architect (AI-manipulation Curses, `Death's Command`, deterministic `Conduction` trio `Frost Mage` / `Storm Mage` / `Fire Golem`, `Dark Pact`, tuned `Corpse Explosion`, and heft-scaled diegetic `Iron Golem` forging).

---

## 4. Content & Infra Backlog (Nice-to-Have)
- **Signature Unique Items Content Pass (`uniqueitems.txt` + `skills.txt` + `D2RL::StatService`):**
  - *Universal Geometry Stats on Class-Tailored Uniques (`+% Area & Aura Radius`, `+% Skill & Buff Duration`, `+N Bonus Projectiles & Chains` — pure `.txt` formulas, Blacksmith's Malus distillable):* Generalize Sorceress's `Expansion` / `Stasis` / `Arc` pattern onto 3 unused zero-collision stats (`*ID 254–264`, `descfunc = 19`) read directly in `skills.txt` calcs across all classes.
  - *Grounded Relic Identities:* Heavy 2H AoE Cleave/Aftershock (`Windhammer`), Melee↔Projectile tempo (`domissileattack`/`domeleeattack`), Reactive Counter Shields (`attackedinmelee`/`damagedbymissile`), Attribute/Resource/Brink scaling, `"Cannot Be Cursed"` (`curse_resistance = 100`), and subtle `mc1` Mercenary Vanguard procs.
  - *Paladin `Redemption` Stamina Restore* on corpse consume.
- **Multi-Language Localization & Real-Time Co-Op Chat Translator:** Overlay translations for Castalia's ~500–800 modified strings (`deDE`/`frFR` Phase 1; `koKR`/`zhCN`/`zhTW`/`plPL`/`ruRU` Phase 2) + opt-in in-game party chat translation via `HttpService` + `postLocalLine`.
- **Zero-Config P2P Co-Op Mesh (`tsnet` Sidecar + Headscale):** Replace `playit.gg` relay latency with direct P2P WireGuard UDP ([`docs/plans/HEADSCALE_TSNET_MESH.md`](file:///home/grant/games/d2r/docs/plans/HEADSCALE_TSNET_MESH.md)).
- **3-Stage Release & Isolation Pipeline (`Alpha / Beta / Stable`):** Full design in [`docs/plans/THREE_STAGE_PIPELINE.md`](file:///home/grant/games/d2r/docs/plans/THREE_STAGE_PIPELINE.md).
- **Campaign & Hub Polish:** Campaign-seeded `levels.txt` swapper, Hall of Heroes per-player playtime, custom Hell Pilgrimage starter kits (`tools/char_templates/`), Discord OAuth2 (`identify`), unlisted invite-code campaigns, D2RLoader auto-updater, and Cloud `.d2s` Save Vault.
