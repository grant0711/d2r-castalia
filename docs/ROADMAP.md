# Castalia — Project Status & Next-Phase Roadmap

Single source of truth for what is shipped in **`v1.0.17`** and the staged release roadmap (`v1.1` → `v1.5`) on `master`.

---

## 1. Shipped & Live (`v1.0.17`)

### Core Systems, Economy & Itemization
- **Zero-White / Field-First Loot & Crafting:** 7 Gem/Skull families + 33 Semantic Runes + **7 Horadric Cube Recipes** (~394k rows; Runewords permanently disabled; zero player elemental/sunder pierce).
- **Hidden Vendor-vs-Field Item Split & High Light Radius:** Town vendor stock uses hidden `vshp` clones keeping vendor odds balanced, while monster field drops receive a **200% quadratic boost** toward useful and top-tier affixes (`field_affix_boost_pct = 200`, including Light Radius, Stamina, and Half Freeze). Added `Luminous` (+3) / `Solar` (+4) prefixes and `of Radiance` (+3) / `of the Sun` (+5) suffixes on Shields & Body Armor.
- **Global Martial Stamina, `D2RL::StatService` & Hidden `Castalia Core` (`cc1..cc4`):** Physical skills cost 0 Mana and scale with Stamina (`50% → 100%`; `0` stun below `33%`). `castalia.dll` (`D2RL::StatService`, `RulePlayers | RuleMonsters`) drives Stamina Fatigue speeds and Sorceress Conduction Boons/Busts natively on Players, Mercenaries, and Summons; hidden Column-10 `cc1` holds `Pal Corpse Reap` + `stun-fatigue`/`stun-reset` (auto-rearmed on Solo/Host/Co-Op respawn), leaving `cc2..cc4`, `mc1..mc3`, and Summon `sumskill` slots free.
- **2-Step Monster Resistance Affinities:** Monsters shift by **`−70% / −35% / +35% / +70%`** off the `10%/20%/30%` baseline (capped at `99%`, `++` marker for `±70%`, `coldeffect = 0` on Cold-Resistant foes), paired with **7-Slot Mercenaries** (`mc1..mc3` hidden Core shells, `drop_mercenary_equipment_on_hire = false`).
- **Expedition Mode & Summoning Stone (`castalia.dll`):** Optional Solo toggle or locked Campaign ruleset disabling all 34 field Waypoints (keeping 5 Town WPs) and granting every fresh character a 7-charge **Summoning Stone** (`est`, 15-second one-way Town → Field ally summon portal). Unlocks **Ascendant Expedition** (Full Pilgrimage + Expedition + Isolated Stash) as the top Hall of Heroes tier and grants completed-Act Waypoints when cloning to Solo.
- **Heart of Darkness Ambience (`d2rl-horror-night.dll`):** Client-only optional 0–100% per-zone lighting & Act-specific storm progression adapted from [`latedozer/Horror-mod`](https://github.com/latedozer/Horror-mod) (MIT), with Launcher toggle and volume slider.
- **Native Town Vendor Stock Refresh:** Uses D2RLoader 1.4.1's built-in vendor stock refresh.
- **Castalia Launcher, Campaign Hub & Gated Release Pipeline:** Python 3.12 `castalia_hub` + Windows `CastaliaLauncher-Setup.exe` + Cloudflare Worker/D1 (`castalia-campaign-hub.d2rcastalia.workers.dev`) + Discord `#lfg-sessions`/`#announcements`, featuring **🏆 Pilgrimage** (4 brackets + isolated saves/stash + Hall of Heroes), **⚔️ Open Party** (unified with Solo/Solo-Expedition profiles), **Solo Play** (custom Level 1–99 & Act/WP creator, 1-click Respec), **built-in automatic Host TCP Guard (`4000 → 4001`)**, **rolling `.d2s` backups & 1-click recovery**, **global keybinding inheritance**, **1-click Mod Updates + Solo auto-update**, **Save Schema v2 auto-archiving**, and **66+ automated invariant tests**.

### Class Overhauls
| Class | Status | Reference | Notes |
| :--- | :--- | :--- | :--- |
| **Paladin** | **30 / 30 Done & Playtested** | [`paladin.md`](file:///home/grant/games/d2r/docs/classes/paladin.md) | Aura Mana Devotion, 0-Mana recovery stances, Frontal Cleave `Vengeance`, Bouncing Chain `Blessed Hammer`, S-Curve Party `Conviction`, `Smite` + `Stun Fatigue`, rebalanced `Fist of the Heavens`. |
| **Barbarian** | **30 / 30 Done & Playtested** | [`barbarian.md`](file:///home/grant/games/d2r/docs/classes/barbarian.md) | Stamina Pendulum, `Bloodlust` Fatigue immunity, 2.0s shared Warcry cadence, `Shield Slam` + `Stun Fatigue`, `Frenzy` velocity cap. |
| **Assassin** | **30 / 30 Done & Playtested** | [`assassin.md`](file:///home/grant/games/d2r/docs/classes/assassin.md) | All-weapon Martial Arts, 15m Combo Orbs (hold to imbue / release AoE / spend into empowered Sentries), `Omnislash`. |
| **Sorceress** | **30 / 30 Done** | [`sorceress.md`](file:///home/grant/games/d2r/docs/classes/sorceress.md) | Fire (`10/10`), Lightning (`10/10`), Cold (`10/10`), 3 Elemental Stances, 3 Cross-Tree Passives (`Expansion`/`Stasis`/`Arc`), and 3-Passive `Conduction`. |
| **Amazon** | **Next Up (Design Locked)** | [`amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md) | Cadence (`Sighted`), Reactive Counters (`Riposte`/`Countershot`), Bow vs. Crossbow split, Martial Stamina integration. |
| **Druid** | **Design Drafted** | [`druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md) | Twin stationary Totem Shrines (`deer_shrine` Lvl 24 Portable Well, `horn_shrine` Lvl 32 War Totem with Stamina-Exemption), lean co-op beasts, `Regrowth` HoT, and *Rabid Death* Werewolf vs. Tank Werebear. |
| **Necromancer** | **Design Drafted** | [`necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md) | Battlefield Puppeteer & Architect: AI-manipulation Curses (no `Lower Resist`, reigned-in `Amp`/`Decrepify`), `Death's Command` swarm mark, deterministic `Conduction` trio (`Frost Mage` / `Storm Mage` / `Fire Golem`), and Bone/Poison/Corpse loops. |

---

## 2. Staged Release Roadmap (`v1.1` → `v1.5`)

### Quick Fixes & Plugin Backlog (Fold into `v1.1.0`)
1. **Skill Sequence & Decision Complexity Telemetry (`castalia.dll` + `core.py`):** Per-zone-visit tracking of cast skill sequences (`sk: {skillId: count}`, switch rate `sw%`, capped RLE `seq`, effective skills $2^H$) to distinguish tactical multi-skill mastery from 1-button mind-fog grinding, correlated with `HP/MP/Stam` bands + `zdeaths` + monster resistance matrix. Include Normal Attack (`skillId 0`), ignore periodic aura ticks (only count `dwMode` action casts), and capture intentional Paladin right-click aura swaps via `pRightSkill->wSkillId` with a `~0.5s` dwell debounce.
2. **Expedition Mode Field-Gold Auto-Banking (`castalia.dll`):** Auto-deposit field gold pickups straight to personal stash up to cap (overflow to inventory) via `D2Game::AddPlayerStat` RVA so dying in no-TP Expedition Mode doesn't strand players at `0` gold in town unable to buy potions for a corpse run.
3. **Host↔Joiner Trade-Window Stability Check:** Run a 1-variable Host↔Joiner trade-window stability verification.
4. **Potion Cooldowns & Anti-Stacking Elixirs (`misc_items.py` + `ItemInteractionService`):** Fix Mana Potion missing cooldown (switch `mp1..mp5` off `pSpell=3` or use `ItemInteractionService`), decouple fast/near-instant HP & Mana heal burst from a true 3.0s per-type cooldown across Belt/Inventory/Cube (with independent Shift-Merc timer), and add `UsageConditionCalc` (`state('stamina')==0` / `state('thaw')==0` / `state('antidote')==0`) to `vps..vp3`, `wms..wm3`, and `yps..yp3` so players cannot pre-stack 10× elixir durations in town.
5. **10-Second Rolling-Window Stun DR (`castalia.dll` `D2RL::StatService`):** Replace `cc1`'s `domeleeattack`/`attackedinmelee` `stun-fatigue`/`stun-reset` `itemevent` triggers with per-player Host cast tracking of `Smite` (`97`), `Charge` (`107`), and `Shield Slam` (`139`) driving `shortparam1` (`*ID 355`) directly (`100% → 75% → 50% → 25% → 0%`, resetting 10.0s after the last stun skill cast). Eliminates false stacks from `Zeal`/`Frenzy`, removes the boss-swing reset loophole, works across Solo/Host/P2–P8, and frees `stun-fatigue`/`stun-reset` slots on `cc1`.
6. **Signature Unique Mechanics Pass (`uniqueitems.txt` + `skills.txt` + `D2RL::StatService`):** Elevate select endgame Uniques with **muted, grounded, non-cheesy relic identities** (never overpowered or screen-cluttering, keeping Magic/Rare/Crafted gear competitive):
   - *Heavy 2H AoE Cleave / Aftershock (e.g. `Windhammer`):* `100%` on-strike (`hit-skill`) Strength/Level-scaled physical splash shockwave or subtle delayed `InitSteps` aftershock so slow 2H Uniques feel weighty without raw IAS bloat.
   - *Melee ↔ Projectile Tempo (PoE2 *Daevata's Wind*):* Alternating `domissileattack` ↔ `domeleeattack` short momentum windows (also natural fit for Amazon `cc2`).
   - *Reactive Counter Shields / Bucklers (PoE2 *Rondel de Ezo / Bloodbarrier / Silverthorne*):* `attackedinmelee`/`damagedbymissile` localized debuffs or brief `riposte_ready` windows.
   - *Attribute, Resource & Brink Scaling (`D2RL::StatService`):* Inert unique marker stat driving modest attribute conversions (*Pillar*-style), high-Mana discipline bonuses (`>70%` Mana → modest FCR/DR on a caster staff), or low-HP/Stamina grit bonuses (*Adrenaline Brink* on a 2H Axe).
   - *Curse-Ward / Utility Relics:* `"Cannot Be Cursed"` (`curse_resistance = 100`, with `bar_stamina_reflex` `curable = ""`), corpse-devouring melee relics (`srvdofunc = 82`), and subtle `mc1` Mercenary Vanguard `Battle Cry`/`Taunt` bodyguard procs.
7. **Barbarian Weapon-Grip & Berserk Polish (`berserk.json` + `weapons_armor.py` + `castalia.dll`):**
   - *Berserk No-Shield Gate:* Switch [`berserk.json`](file:///home/grant/games/d2r/tools/mod_builder/classes/barbarian/specs/berserk.json) from `itypea1 = "2hml"` to `itypea1 = "mele"` + `etypeb1 = "shie"` (1-variable verify in-game) so Berserk works with 2H weapons, Dual-Wielding, and 1H + empty offhand while blocking Shields.
   - *Dynamic 2H-Sword Grip Mastery (Option B):* Restore `1or2handed = "1"` (and scaled 1H `mindam`/`maxdam`) on 2H Swords in [`weapons_armor.py`](file:///home/grant/games/d2r/tools/mod_builder/weapons_armor.py), and use `D2RL::InventoryService::getEquippedItem` + `D2RL::StatService` so a 2H Sword held 1-handed (offhand occupied) scales with **One-Handed Mastery** and switches cleanly to **Two-Handed Mastery** when held 2-handed (offhand empty), with zero double-dipping.

### `v1.1.0` — Biomes, Curated Encounters & Expedition Pacing *(Top Priority — Next Up)*
- **Balanced 6-Element 5-Act Diegetic Biome Matrix** + **Curated Deterministic Sawtooth `levels.txt`** (`NumMon = 2` Act breather openers ramping to `NumMon = 3–4` climax dungeons) + **Progressive Difficulty Density, Archetype Pack Sizes & Hard `<= 1.10×` Crowd Guardrail** ([`docs/plans/EXPEDITION_LEVELS_MATRIX.md`](file:///home/grant/games/d2r/docs/plans/EXPEDITION_LEVELS_MATRIX.md)).
- **Vanilla Uniques & Champions + Curated Elite Budgets (`MonUMin`/`MonUMax`) & Static `superuniques.txt`:** Keep Unique Bosses and Champions 100% vanilla behavior (preserving authentic D2 elite combat and readable modifiers), while controlling zone rosters (`mon1..N` / `umon1..N`), elite pack budgets, optional-dungeon spikes, and static Super Uniques.
- **Physical/Magic Resistance Strip Guardrails, Compact Nameplates & Incorporeal Spirits:** Zero `magicresist` strip anywhere; mutually exclusive `curse = 1` Phys-strip caps (`Amplify Damage` `-33%`, Barb `War Cry` `-25%`, `Decrepify` `-17%`) + stackable Sorc Fire Burn (`-10%` → `-43%` max co-op); compact color-coded `Weak:` / `Res:` nameplate format (`Fire`/`Cold`/`Ltng`/`Pois`/`Mag`/`Phys`); `wraith1..9` set to unbreakable **`ResDm = 150%`** (*Immune to Physical*, suppressing duplicate `Res: Phys++` tag) across Normal/NM/Hell ([`EXPEDITION_LEVELS_MATRIX.md` §7](file:///home/grant/games/d2r/docs/plans/EXPEDITION_LEVELS_MATRIX.md)).
- **Disable Terror Zones & Heralds:** Ship empty `desecratedzones.json` in `castalia.mpq` + Launcher `Settings.json` lock (`Offline Desecrated Zones Enabled = 0`) to preserve Castalia's grounded Act 1 → Act 5 diegetic space.
- Locks in Sanctuary's world foundation (100% save-compatible) before shipping `v1.2.0` co-op bosses and the remaining class overhauls.

### `v1.2.0` — The Co-Op Crucible ([`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md))
- Exact `ulvl` + `maxhp` player-count detection (`clc6 = 1..8`) on all 5 Act Bosses (with **P2+ `<40%` HP bespoke enrage phases**) and cloned Super Uniques (linear `P2 → P8` scaling, no enrage).
- Linear `calc`-scaled **`coop_bounty`** (`+15%` MF / `+20%` GF per extra player, `60s` duration), calibrated Gem/Rune `Picks + NoDrop` co-op scaling, tempered Paladin `Vigor` Stamina Recovery (`aurastat3`), and `CSvBits` Save Isolation (`strength` bits `10 → 11`, if slated for a Major schema bump).

### `v1.3.0` — The Amazon (`30` Skills)
- Implement [`docs/classes/amazon.md`](file:///home/grant/games/d2r/docs/classes/amazon.md): Pure-DPS Amazon (`Sighted`, `Riposte`, `Countershot`, Bow vs. Crossbow Siege, `Javelin Barrage`) via `bin/d2r-class`.

### `v1.4.0` — The Druid (`30` Skills)
- Implement [`docs/classes/druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md): Co-op Flex Specialist (`deer_shrine` Lvl 24 Portable Well, `horn_shrine` Lvl 32 War Totem with Stamina Exemption, lean Beasts, `Regrowth` HoT, `Heartwood Strike`, short-duration *Rabid Death* Werewolf vs. Iron Bear + corpse-extended forms).

### `v1.5.0` — The Necromancer (`30` Skills — Completes 7 / 7 Classes!)
- Implement [`docs/classes/necromancer.md`](file:///home/grant/games/d2r/docs/classes/necromancer.md): Battlefield Puppeteer & Architect (AI-manipulation Curses, `Death's Command`, deterministic `Conduction` trio `Frost Mage` / `Storm Mage` / `Fire Golem`, `Dark Pact`, tuned `Corpse Explosion`, and heft-scaled diegetic `Iron Golem` forging).

### Backburner / Nice-to-Have (Launcher, Hub & Release Infra)
- **Multi-Language Localization (`tools/mod_builder/locales/<lang>.json`), Real-Time Co-Op Chat Translator & Regional Outreach:**
  - *Mod Strings:* Overlay translations for Castalia's ~500–800 modified strings while preserving Blizzard's ~30k official vanilla translations. Phase 1: **`deDE` + `frFR`** paired with authentic community outreach on **PlanetDiablo.eu** and **JudgeHype** (where *Castalia* / *Kastalien* has cultural resonance). Phase 2: **`koKR`, `zhCN`, `zhTW`, `plPL`, `ruRU`** tagged on Nexus Mods / GitHub for organic pickup by **Inven/ChaosCube**, **NGA/Bahamut**, and Eastern European modding hubs.
  - *In-Game Co-Op Chat Translator (`castalia.dll` ABI 5 `HttpService` + `postLocalLine` + Worker):* Translate-on-receive party chat (opt-in Launcher toggle + auto-detected language) supporting both Diablo slang/callouts and natural friendly banter, backed by a lightweight LLM / Cloudflare Workers AI + local callout cache + per-install rate limits (`~$0.03` per 3-hour mixed-language session; `$0` in single-language parties).
- **Campaign-Seeded `levels.txt` Swapper (Stage 2):** Deterministic per-campaign archetype-pool variety via `castalia_hub` `world_seed`.
- **Hall of Heroes Per-Player Playtime:** Track `rsvps.play_seconds` & `sessions_joined` on exit and snapshot contributors into Hall of Heroes.
- **Custom Hell Pilgrimage Starter Kits** (`tools/char_templates/`), **Staging Cloudflare Worker (`[env.staging]`)** for pre-prod UAT, and **Automated Nexus Mods API Upload** in `release-publish.yml`.
- **Phase 2 Backburner:** Discord OAuth2 (`identify` scope, `@mention` pings), unlisted invite-code campaigns, D2RLoader auto-updater, Cloud `.d2s` Save Vault, and 0-click auto-join once D2RLoader ships `WidgetService`.
