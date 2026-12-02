# Dynamic Co-Op Encounters & Monster Skill Scaling Plan

> **Goal:** Make 2–8 player co-op in Castalia *tactically different* — not just the same monsters with bigger HP bars. As player count increases, bosses and key monster families gain new tactical behaviors (higher speed/tempo, secondary sub-missiles, extended range/AoE, and multi-phase enrages) so party composition, positioning, and co-op tools (`Conduction`, `War Cry`, `Salvation`, `Second Wind`, `Meditation`) genuinely matter.

---

## 1. The Vanilla D2R Co-Op Scaling Problem

D2R's multiplayer `/players N` scaling is hardcoded in C++ and only touches four things:
- **Monster HP:** $\text{Base} \times \frac{N + 1}{2}$ (`+50%` per extra player → `1.5×` P2, `2.5×` P4, `4.5×` P8)
- **Monster XP:** $\text{Base} \times \frac{N + 1}{2}$ (+ proximity party bonus)
- **Monster Physical Damage & AR (NM/Hell only):** $\text{Base} \times (1 + 6.25\% \times (N - 1))$ (`+18.75%` at P4, `+43.75%` at P8)
- **Trash `NoDrop` Chance:** $\text{NoDrop}^{N_{\text{eff}}}$

Everything that makes combat *feel* different — **monster speed, elemental spell damage, projectile count, sub-missiles, AoE radius, and attack patterns** — is **100% static** from P1 to P8. As a result, 2–4 coordinated players easily out-scale P2–P4 monsters and fights feel identical to solo play, just slightly longer.

---

## 2. The Engine Pathway: Reading `stat('maxhp'.accr)` & `stat('hitpoints'.accr)`

While player skills cannot read a target monster's HP in `skills.txt`, **monster skills and monster auras can read their own `stat('maxhp'.accr)` and `stat('hitpoints'.accr)`** (stored in 1/256ths internally).

### A. Removing Invisible HP Roll Noise (`minHP = maxHP`)
- Currently in `monstats.txt`, spawnable monsters have a median `maxHP / minHP` spread of **`1.50×`** (90th percentile `2.02×`), which is barely noticeable in gameplay but blurs `maxhp` thresholds.
- Fixing `minHP = maxHP` (using the midpoint) makes base HP deterministic per monster ID and difficulty.

### B. Exact Player-Count Detection (`clc6 = 1..8`) on Act Bosses & Super Uniques
- Act Bosses (`Andariel`, `Duriel`, `Mephisto`, `Diablo`, `Baal`) and Super Uniques (`Blood Raven`, `Countess`, `Radament`, `Summoner`, `Council`, `Izual`, `Hephasto`, `Nihlathak`, `Ancients`) have a **fixed `mlvl` (`ulvl`)** per difficulty and **never roll Champion/Unique HP multipliers** (and Act Bosses already have `minHP == maxHP` in Castalia).
- Because Nightmare P8 HP overlaps Hell P1 HP (e.g., NM Diablo P8 is `1.36M` vs. Hell Diablo P1 `396k`), we **gate on `ulvl` first** to identify Normal / Nightmare / Hell, then solve $\text{HP}(N) = \text{P1\_HP} \times \frac{N+1}{2}$ for exact integer player count `N = 1..8`:
  ```text
  calc5 = (ulvl < 40) ? <P1_HP_N> : ((ulvl < 75) ? <P1_HP_NM> : <P1_HP_H>)   // Auto-generated from monstats+monlvl
  calc6 = (((stat('maxhp'.accr) / 256) * 2 + clc5 / 2) / clc5) - 1           // Exact player count: 1..8
  ```
  - **32-Bit Overflow Guard:** Divide `stat('maxhp'.accr)` by `256` *before* multiplying by `2` (Hell Baal P8 `maxhp` is `~2.13B`, right under `INT32_MAX`).
  - **Immune to `Static Field`:** `Static Field` reduces `hitpoints`, never `maxhp`, so `clc6` stays locked for the entire encounter.

### C. Random Unique Packs (`monumod.txt`) & Regular Monster Escalation
- In Hell, random Uniques roll a `2×` HP multiplier (`3×` NM, `4×` Normal) stacked multiplicatively with `/players N`:
  - **Solo P1 Trash:** `1.0×` | **Solo P1 Unique:** `2.0×` | **Co-Op P2 Unique:** `3.0×` | **Co-Op P4 Unique:** `5.0×` | **Co-Op P8 Unique:** `9.0×`
- Setting **`ulvl`-bucketed Co-Op Unique thresholds** at **`>= 2.6×`** (Duo Unique) and **`>= 4.5×`** (Full Party Unique) cleanly escalates **Co-Op Unique packs** (`Lightning Enchanted` Charged Bolts, `Cold`/`Fire Enchanted` death novas, `Aura Enchanted` Paladin auras gated on `maxmana == 0`) **without over-buffing Solo P1 Uniques**.
- For regular monster families (`Gloams`, `Oblivion Knights`, `Fallen Shamans`, `Succubi`), setting `minHP = maxHP` + `ulvl`-bucketed `maxhp` tiers escalates both Champions/Uniques in Solo and packs in Co-Op.

### D. Co-Op-Only `<40%` HP Boss Enrage Phases (`clc4 = 0..7`, P2+ Only)
- Act Boss low-HP enrages trigger **strictly at `P2+` (`clc6 >= 2`) when HP drops below `40%`**, ramping smoothly with every additional player (`1` at P2 → `3` at P4 → `7` at P8; always `0` in Solo P1):
  ```text
  calc4 = (clc6 >= 2) ? ((((stat('hitpoints'.accr) * 100) / max(256, stat('maxhp'.accr))) < 40) ? (clc6 - 1) : 0) : 0
  ```
- **Automatic Visual Telegraph:** Because `srvdofunc = 65` / `18` only activates `aurastate` when an `aurastatcalc` is non-zero, the boss looks completely normal above `40%` HP (and in Solo P1), then **immediately flares its Phase 2 overlay** the instant HP crosses `<40%` in `P2+`:
  - **Andariel (*Venomous Frenzy*, `bloodlust_state`):** `+velocitypercent` / `+attackrate` (`clc4`-ramped) + lingering poison ground pools on `AndrialSpray`.
  - **Duriel (*Permafrost Rampage*, `holyfreeze` / `shiverarmor`):** Wider/faster `MonHolyFreeze` + radial Frost Nova bursts on `Charge`/`Smite` impacts (no raw movespeed inflation).
  - **Mephisto (*Hatred's Tempest*, `holyshockfront` / `convictionfront`):** Extra `PrimeBolt` bolts (`clc4`-ramped), splitting frost/lightning sparks on `MephistoMissile`, and wider `MephFrostNova`.
  - **Diablo (*Cataclysm of Terror*, `aura_holyfire_front` + `bloodlust_state`):** Faster pursuit speed (`DiabRun`), lingering secondary ember patches on `DiabWall`, and longer `PrimeFirewall` lanes.
  - **Baal (*Destruction Unbound*, `sanctuaryfront`):** Secondary radial sparks on `Baal Nova`, wider `Hoarfrost Wedge`, and heavier `Mana Rift` / tentacle pressure.

### E. Safety & Anti-Cheese Guardrails
1. **Clone Shared Player Skills First:** Bosses that currently point at player skill rows (`Duriel` `Charge`/`Smite`, `Mephisto` `Blizzard`, `Summoner`/`Izual` `Frost Nova`/`Fire Ball`, `Council` `Hydra`, `Ancients` `Whirlwind`/`Shout`) must be given dedicated monster-only skill rows before modifying them.
2. **Never Shrink Ranged Boss `Range` Below AI Cast Distance (`~22–24` subtiles):** Hardcoded C++ boss AIs (`Diablo`, `BaalCrab`) cast ranged spells/novas whenever the player is within `~20–24` subtiles without checking `missiles.txt` `Range`. Keep P1 ranged boss `Range` at a non-cheesable `>= 22–24` subtile floor (trimming only 45–64 subtile off-screen excess), and drive co-op escalation primarily through **projectile count/density, conditional secondary sub-missiles (`Range = 0` in P1 → `> 0` in P2+), pursuit/cast tempo (`aidel` + speed aura), `EDmgSymPerCalc`, and close-range aura/nova radius (`MephFrostNova`, `MonHolyFreeze`)**.

---

## 3. Tactical Levers Available in D2R `.txt` Tables

All four levers below use proven D2R mechanics already verified elsewhere in Castalia:

| Tactical Lever | Engine Mechanism | Example Co-Op Escalation |
| :--- | :--- | :--- |
| **Conditional Secondary Sub-Missiles** | Sub-missile `Range` = `0` in P1, `> 0` at `P2+`/`P4+` *(proven via `foh_conduction_nova` & `cot_conduction_spark`)* | Mephisto's Charged Bolt / Skull Missile splits into radial frost/lightning sparks in P2+; Diablo's Firestorm leaves secondary ember bursts in P4+. |
| **Increased Range & Velocity** | `missiles.txt` `Range` formula & `skills.txt` `aurarangecalc` scaled by `maxhp` tier | Longer-reaching boss beams/novas, wider Shaman fireballs, deeper Viper charges that pressure ranged backliners (`Sorceress`, `Amazon`). |
| **Increased Speed & Attack Tempo** | Monster self-aura (`srvdofunc = 65` or `18`) granting `velocitypercent` + `attackrate` when `maxhp` tier or `<50%` HP phase is active | Bosses and elite packs move and strike noticeably faster in co-op, rewarding frontline CC (`War Cry`, `Holy Freeze`, `Shadow Bind`, `Decrepify`). |
| **Co-Op Elemental Spell Scaling** | `EDmgSymPerCalc` scaled by `maxhp` tier | Closes D2R's hardcoded gap where monster physical damage scales `+6.25%/player` in NM/Hell while elemental spells stay stuck at P1 damage. |

---

## 4. Phased Implementation Roadmap

### Phase 1 — Deterministic HP Foundation
- Set `minHP = maxHP` (midpoint) on all Act Bosses and Super Uniques in `tools/mod_builder/monsters.py` (and evaluate doing the same for regular monsters).
- Export or compute a reference table of exact `P1` `maxhp` values (Normal / Nightmare / Hell) for every Act Boss & Super Unique so `skills.txt` / `missiles.txt` formulas never hardcode drift-prone magic numbers.
- Add unit tests in `tests/test_monster_invariants.py` verifying `minHP == maxHP` and `P1 / P2 / P4 / P8` threshold separation.

### Phase 2 — Act Boss & Super Unique Skill-by-Skill Overhaul (`clc6 = 1..8` + `<50%` HP Phase 2)
Clone any shared player skill rows into dedicated monster-only rows first, then wire exact `clc6` escalations:
- **Andariel (`AndrialSpray` `164`, `AndyPoisonBolt` `201`):** Denser poison spray fan with `clc6`; at `P2+` / `<50%` HP, spray leaves **lingering secondary poison clouds** (`Range = 0` in P1) forcing melee repositioning; `EDmgSymPerCalc` scaling.
- **Duriel (`MonHolyFreeze` `365`, cloned `DurielCharge` / `DurielSmite`):** Wider `MonHolyFreeze` radius (`8 → 12 → 18` st) & faster pulse tempo with `clc6`; `DurielCharge`/`Smite` triggers a **radial Frost Nova sub-burst** at `P2+` / `P4+` so clustered melee must spread out.
- **Mephisto (`PrimeBolt` `186`, `MephistoMissile` `334`, `MephFrostNova` `346`, `PrimePoisonNova` `192`, `PrimeLightning` `185`):** `PrimeBolt` count scales with `clc6` (`base + (clc6-1)*2`); `MephistoMissile` (Skull) splits into **radial frost/lightning sparks** on hit at `P2+` / `<50%` HP; wider `MephFrostNova` (`10 → 16 → 22` st) & `PrimePoisonNova`; `EDmgSymPerCalc` scaling.
- **Diablo (`DiabFire` `195`, `DiabWall` `197`, `DiabLight` `193`, `PrimeFirewall` `188`):** `DiabWall` (Firestorm) drops **lingering secondary ember bursts** at `P2+` / `<50%` HP; longer `PrimeFirewall` lane-splitting in `P4+`; `<50%` HP enrage speed aura (`velocitypercent` + `attackrate`) + lower `aidel` so Diablo aggressively pursues ranged players; `EDmgSymPerCalc` scaling.
- **Baal (`Baal Cold Missiles` `318`, `Baal Nova` `316`, `Baal Inferno` `317`, `Baal Tentacle` `315`):** Wider Hoarfrost Wedge (`318`) & Mana Rift (`317`) pressure in co-op; `Baal Nova` releases secondary ember sparks at `P4+` / `<50%` HP; brisker tentacle pressure in co-op.
- **Key Super Uniques (Dedicated Cloned Skills, Linear `P2 → P8` Scaling, NO `<40%` Enrage):**
  - Clone each Super Unique's target skill(s) into dedicated Super Unique rows (leaving player skills and regular monster skills untouched) and scale their extra effects **linearly via `clc6 - 1` (`0` at P1, `1` subtle at P2 → `7` appreciable at P8)** with **no `<40%` HP enrage** (reserving multi-phase enrages for Act Bosses):
  - **Blood Raven** (`Quick Strike` extra arrows + `Nest` tempo), **Radament** (`UnHolyBolt` multi-bolt fan), **The Summoner** (cloned `Glacial`/`Fireball` splits + `VampireFirewall`), **Travincal Council** (cloned `CouncilHydra` tempo + `ZakarumHeal`), **Izual** (cloned `IzualFrostNova` wider chill + radial ice shards), **Nihlathak** (cloned `Horror Arctic Blast` + `MinionSpawner` tempo), **The Ancients** (cloned `MonLeapAttack` landing shockwave + `AncientWhirlwind`/`Shout`), and **Baal Waves 1–5** (cloned `ShamanFire`, `UnHolyBolt`, `Hydra`, `MegademonInferno`, `Smite`).

### Phase 3 — Expedition Progression Curve: Deterministic Zone Curation, Density & Monster Families
Align encounter complexity (**Resistance Diversity × Behavioral Archetype Diversity**) with the player's growing active toolkit across Normal → Nightmare → Hell:
- **Curated Deterministic `levels.txt` (`mon1..10` Normal vs. `nmon1..10` NM/Hell):**
  - Full zone-by-zone roster, archetype, damage EType, resist, and vulnerability specification: [`docs/plans/EXPEDITION_LEVELS_MATRIX.md`](file:///home/grant/games/d2r/docs/plans/EXPEDITION_LEVELS_MATRIX.md).
  - Replace high-variance `6/3` and `7/3` random pools (`Black Marsh`, `Claw Viper Temple`, `Flayer Jungle`, `Outer Steppes`, `River of Flame`) with curated archetype-slot recipes (`NumMon` matched to pool size) so every zone reliably spawns its intended tactical puzzle (`Swarmer + Brute + Ranged/Caster`).
  - Leverage `mon1..10` (Normal) vs. `nmon1..10` (NM/Hell) so archetype diversity ramps progressively across difficulties, and fill Hell flat spots (`Dry Hills`, `Lower Kurast`, `Bloody Foothills`).
  - *(Optional Stage 2: Campaign-Seeded roster swapper in `castalia_hub` picking 1 monster per archetype pool from a campaign `world_seed` — deterministic within a campaign, varied across campaigns.)*
- **Progressive Density, Pack Size & Zone-Role Pacing (replacing flat `0.45×` / `0.55×` multipliers):**
  - **Difficulty Ramp (`MonDen` / `MonUMin-Max`):** Normal `0.40–0.45×` (`1` Unique) → Nightmare `0.50–0.55×` (`1–2` Uniques) → Hell `0.60–0.65×` (`2` Uniques).
  - **Archetype Pack Size (`MinGrp`/`MaxGrp`):** Swarmers `5–8` (demanding AoE), Brutes/Chargers `1–3` (heavy single-target/CC), Casters/Support `1–2` (surgical priority targets).
  - **Expedition-Leg Rhythm:** Lower density (`0.40–0.45×`) on overland approach zones vs. higher density (`0.60–0.70×`) in climax dungeons (`Claw Viper Temple`, `Durance 2`, `Chaos Sanctuary`, `Worldstone Keep`).
- **Balanced 5-Act Diegetic Biome Resistance Matrix (~2× Resist & ~2× Weakness per Element across all 6 Damage Types):**
  - **Act 1 (Cold, Wet Moorlands):** Resists **Cold** & **Poison** (wet moors, undead rot); Weak to **Fire** & **Lightning** (rot burns, wet ground conducts). *Keep Fire resist strictly on fire-casting **Fallen Shamans** rather than regular Fallen/Carver grunts.*
  - **Act 2 (Blazing Desert Sun):** Resists **Fire** (sun-baked fauna: `pantherwoman`, `slinger`, `sandleaper`, `sandraider`, `clawviper`) & **Lightning** (`scarab`); Weak to **Cold** & **Poison** (living sun-parched raiders/beasts). *Sub-biomes: **Arcane Sanctuary** introduces **Magic Resist**; **Tombs** bring Physical-resistant / Magic-vulnerable undead.*
  - **Act 3 (Damp Jungles & Swamps):** Resists **Poison** (swamp fauna: `fetish`, `arach`, `mosquito`, `frogdemon`) & **Magic** (Kurast Zealots/Temples); Weak to **Fire** & **Lightning** (jungle burns, wet swamp conducts). *Contrast: fire-breathing **Shamans** & **Travincal Council**.*
  - **Act 4 (Hellfire & Brimstone):** Resists **Fire** (`megademon`/`venomlord`), **Lightning** (`willowisp`), & **Physical** (`doomknight`); Weak to **Cold**, **Magic**, & **Physical** (frail `willowisp`).
  - **Act 5 (Frozen Highlands & Siege):** Resists **Cold** (ice natives), **Physical** (`siegebeast`/`bloodlord`), & **Magic** (Worldstone guardians); Weak to **Fire** (melts ice), **Poison** (living highland beasts/demons), & **Physical** (`succubus`/`imp`). *Contrast: invading Siege **Imps/Overseers** (Fire).*
- **Iconic Monster Family Co-Op Escalation:**
  - **Ranged Casters:** `Gloams` (Lightning), `Oblivion Knights` (Elemental Bolts), `Fallen Shamans` (Fireball), `Succubi` (Blood Star) — wider `Range` / conditional split sub-missiles.
  - **Frontline Bruisers:** `Death Lords` / `Minotaurs` / `Claw Vipers` — faster charge/frenzy tempo or wider cleave/shockwave impact.

### Phase 4 — Simulation & Live Co-Op Verification
- Extend `tests/test_skill_simulation.py` to evaluate every reworked monster skill across simulated `P1`, `P2`, `P4`, `P8`, and `<50%` HP states.
- Playtest solo (`/players 1`) vs. `/players 2`, `/players 4`, and `/players 8` in-game to confirm P1 stays fair while P2–P8 feel tactically distinct and exciting.

---

## 5. The Castalia Co-Op Healer & Resource Support Trinity

To give co-op parties genuine role diversity (avoiding a single mandatory support class), Castalia targets **three distinct healer/resource-support archetypes**:

| Class | Support Identity | Health Restore | Stamina Restore | Mana Restore |
| :--- | :--- | :--- | :--- | :--- |
| **Paladin** | Sustained Aura & Targeted Cleric *(gated by Mana upkeep & Devotion)* | `Prayer` (steady aura) + `Holy Bolt` (targeted burst) | **`Vigor` (planned):** Tempered `+11% → +75%` Stamina Recovery Bonus (`staminarecoverybonus` in `aurastat3`, scaled by Mana Devotion; `+Max Stamina` stays removed so Barbarian keeps its niche) | `Meditation` (0-Mana active recovery stance) |
| **Barbarian** | Tactical Burst Warcry Medic *(3.0s shared Warcry CD)* | `Battle Command` (instant party HP burst heal) | `Second Wind` (instant party Stamina refill) + `Enduring Cry` (party `+Max Stamina`) | — |
| **Druid** *(design in [`druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md))* | Targeted HoT + Stationary Totem Shrines (`petmax = 1` shared) | **`Regrowth`** (targeted HoT) + **Restoration Totem** (`deer_shrine` Portable Well: `hpregen`) | **Primal War Totem** (`horn_shrine`: Stamina Fatigue Exemption & effective Stamina Floor — preserves Desperation Barbarians!) | **Restoration Totem** (`deer_shrine`: high `manarecoverybonus`) |

*(See [`docs/classes/druid.md`](file:///home/grant/games/d2r/docs/classes/druid.md) for the full Druid Totem Shrine, `Regrowth`, and `Primal War Totem` design.)*

---

## 6. Co-Op Reward Escalation (Dynamic Magic Find & Gold Find Bounties)

Making co-op harder without making it *more rewarding* discourages group play. Since D2R's `/players N` only lowers trash `NoDrop` (and gives **zero** drop bonus on Act Bosses / Super Uniques, which already have `NoDrop = 0`), we can use the exact same `stat('maxhp'.accr)` detection to reward parties directly:

### Mechanism: Linear `clc6`-Scaled Co-Op Bounty State (`coop_bounty`, `45–60s` Duration)
- Delivered by **Act Bosses & Super Uniques** via a 1-frame `SubMissile1` (`pSrvDoFunc = 2` → `pSrvDoFunc = 14`, `Param1 = 1`, `Param2 = 30`, `Range = 2`) firing a wide `30`-subtile **`coop_bounty`** pulse (`auratargetstate = coop_bounty`, `curse = ""` — never overwrites curses, and applies to all fighting players in the room even if they dodge the attack!). **Duriel** delivers it directly via his native `MonHolyFreeze` (`Id 365`) aura.
- **Smooth Linear Per-Player `calc` Scaling (No Tiered `if/then`, Preserves MF Gear Value):**
  - `aurastat1 = item_magicbonus`: **`(clc6 - 1) * 15`** → `0%` (P1), `+15%` (P2), `+45%` (P4), ..., **`+105%` (P8)** *(keeps dedicated `150%–250%` MF gear strongly advantageous under D2R's `250`-curve diminishing returns)*
  - `aurastat2 = item_goldbonus`: **`(clc6 - 1) * 20`** → `0%` (P1), `+20%` (P2), `+60%` (P4), ..., **`+140%` (P8)** *(offsets co-op repair/potion/merc-revive sinks)*
  - `auralencalc = 1500` (**`60` seconds** — guarantees every party member still has the boon active on the killing blow even if the boss dies well after its last cast).
- **Suitability Inventory:**
  - **Highest (Native Aura):** **Duriel** (`MonHolyFreeze` `365`).
  - **High (`pSrvDoFunc = 2` → `14` on frequent casts):** **Andariel** (`AndrialSpray`/`AndyPoisonBolt`), **Mephisto** (`PrimeBolt`/`MephistoMissile`/`MephFrostNova`/`PrimeLightning`), **Diablo** (`DiabFire`/`DiabWall`/`DiabLight`), **Baal** (`Baal Nova`/`Baal Cold Missiles`/`Baal Inferno`), **Blood Raven** (`Quick Strike`), **Radament & Wave 2** (`UnHolyBolt`), **Summoner** (cloned spells), **Council & Wave 3** (`CouncilHydra`), **Izual** (`IzualFrostNova`), **Nihlathak** (`Horror Arctic Blast`), **Baal Waves 1 & 4** (`ShamanFire`/`MegademonInferno`).
  - **Skip / Low:** **The Ancients** (drop no loot), **Baal Wave 5 (`Lister`)** (`Smite` `do=150` has no missile/state; Baal immediately follows).

### Why This Works So Well in D2R
- **Directly rewards fighting together:** Whoever lands the killing blow has `coop_bounty` active when D2R rolls the drop table — and because it is proximity/combat-applied with a short duration, AFK town leechers don't receive it.
- **Frees co-op players from pure MF gear:** Players can wear real combat/co-op survival gear (`Clarity` runes, resistances, Stamina/Life gear) and still earn strong Unique/Set/Rare odds as their reward for conquering harder co-op bosses.
- **Naturally self-balancing:** D2R's built-in MF diminishing returns (`MF * 250 / (MF + 250)` for Uniques) prevent runaway drop inflation while making the co-op reward immediately noticeable (and visible on the Advanced Stats MF line).

### Co-Op Gem & Rune Scaling via `Picks` + `NoDrop` (Same Solo Average, ~2.7× Co-Op Drops!)
Because **Magic Find does not affect Gems or Runes**, and vanilla Champions/Uniques (`NoDrop = 0`) drop `1.00×` total (`0.25×` per player at P4), we can convert `NoDrop = 0` tables into **higher `Picks` + calibrated `NoDrop`** while preserving the **exact same solo P1 expected value**:

- **Example (`Picks = 4`, `NoDrop = 3 × sumW` → `25%` per pick at P1):**
  - **`P1` (Solo):** `4 × 25.0%` = **`1.00` expected drops** *(identical solo aggregate!)*
  - **`P2` (Duo):** `4 × 43.8%` = **`1.75` expected drops** (`0.88×` / player)
  - **`P4` (4-Player):** `4 × 68.4%` = **`2.73` expected drops** (`0.68×` / player — nearly **3×** more Champion/Unique Gems & Runes!)
  - **`P8`:** `4 × 90.0%` = **`3.60` expected drops**
- **Where it applies cleanly (respecting D2R's 6-item-per-monster hard cap):**
  - **Champions & Uniques:** Keep `1` guaranteed drop (so a Unique/Champion never drops empty in solo) + add a `Picks = 3..4` calibrated `NoDrop` bonus TC for Gems/Runes/Good (stays well under the 6-item cap).
  - **Chests / Containers:** Increase `Picks` (`1 → 2`) and `NoDrop` (`20 → 60`, keeping `0.50` expected items/chest at P1) so P4 chest drops jump from `1.90×` to **`2.73×`**.
  - **Act Bosses:** D2R's hard ceiling is **6 dropped items per kill** (not `Picks = -6` itself). Act Bosses can either keep 6 solo drops + `coop_bounty`, **or** be reshaped into e.g. `2–3` guaranteed drops + `3–4` calibrated `NoDrop` picks (e.g., `~3.5–4.0` avg drops in solo P1 scaling up to **`5.5–6.0` drops** in P4–P8 co-op) so Act Boss loot quantity *also* visibly grows with party size.

---

## 7. Design Guardrail: Player Skill Integrity & Co-Op Summon Scaling

- **Never downgrade player skills in co-op:** A player's own attacks, spells, and buffs should feel 100% consistent and honest whether playing solo or with friends. Difficulty escalation belongs on the **monsters and encounters**, never by silently nerfing the player.
- **Anti-Chain-Stun by Global Design (Not Co-Op Nerfs):** Chain-stun cheese (`Smite`, `War Cry`, `Mind Blast`, `Shockwave`, etc.) should be prevented *globally* across both solo and co-op via genuine skill tradeoffs — casting delays (`localdelay`), high Mana costs, Stamina Exhaustion cutoffs (`0` stun below `33%` Stamina), and short/capped stun windows — rather than hiding a co-op-only stun penalty.
- **Summon-specific co-op tuning (Druid & Necromancer):** Summons are the one clean exception where co-op state (`coop_bounty` / `coop_tier`) can help maintain feel and readability:
  - **Druid:** Keep total summon count very small (e.g., few beasts + stationary Totems) so co-op screens stay readable, and optionally grant **bonus summon survivability** (Life / Resistances / PDR) in co-op encounters so low-count summons and Totems survive escalated co-op boss spells.
  - **Necromancer:** Trim maximum army size slightly (cleaner co-op battlefield, less body-blocking of melee teammates) while using subtle co-op summon scaling (survivability / skill tuning) so the leaner army stays effective against P2–P8 encounters.

---

## 8. Co-Op Integrity & Save Isolation (TODO)

**Goal:** Protect weekly co-op campaigns and the Castalia community from casual vanilla save imports or third-party Hero-Edited characters (e.g., imported vanilla Runewords, Sunder Charms, or hacked stats/items) that would invalidate the mod's rules and ruin the shared experience.

### On the Docket: `gf` Bit-Width Isolation (`CSvBits`)
- **Mechanism:** Widen `CSvBits` on a universal character stat in `itemstatcost.txt` (e.g., `strength` `*ID = 0` from `10` → `11`).
  - Every vanilla `.d2s` and every stock third-party Hero Editor / web save editor hardcodes `CSvBits = 10` for `strength`.
  - Shifting `CSvBits` by 1 bit causes D2R running Castalia to reject **any** vanilla or Hero-Edited save (even a naked Level 1 character with no items) due to `gf` bitstream misalignment.
  - Characters created in-game in Castalia work seamlessly, and our own official tools (`bin/d2r-char` in `tools/mod_builder/char_manager.py` and the embedded website Calculator `.d2s` downloader in `tools/build_site.py`) simply update `STAT_BITS[0] = 11`.
- **Verification & Rollout Checklist:**
  1. Test in-game once to confirm D2R dynamically honors `CSvBits = 11` on `strength` (new Castalia char saves/reloads cleanly; vanilla `.d2s` is rejected).
  2. Update `STAT_BITS` in `tools/mod_builder/char_manager.py` and `tools/build_site.py`.
  3. Roll out cleanly before launching recurring community co-op campaigns (one-time migration/recreation of existing dev test saves).

---

## 9. D2RLoader Expanded Table Ceilings & Co-Op Design Headroom

Because Castalia targets **D2RLoader**, we are no longer bound by vanilla D2R's cramped table ceilings when designing co-op enemy skills, boss phases, and optional dungeon encounters:

### Verified D2RLoader Platform Limits
| Table / System | Vanilla D2R Limit | D2RLoader Expanded Limit | Impact on Castalia |
| :--- | :--- | :--- | :--- |
| **`skills.txt`** | Tight (~380 rows) | **Up to 32,768 rows** + wider skill references | Every Act Boss, Super Unique, and Hell monster family can have dedicated, non-shared skill rows (no recycling player or generic monster skills). |
| **`states.txt`** | Very tight (~255 rows) | **Up to 32,768 rows** | Dedicated visual telegraphs (`diablo_enrage_p2`, `mephisto_storm_charge`), clean `boss_phase_*` / `coop_t*` state flags (keeping calcs well under the 248-char limit), and non-colliding enemy debuffs. |
| **`monstats.txt` / Super Uniques** | ~750 rows | **Up to 32,768 rows** | Bespoke mini-bosses for all **26 Optional Exploration Dungeons** + dedicated co-op "Combo Pack" variants. |
| **Affixes / Sets / Uniques** | 511-candidate affix cap | **Up to 32,768 rows**; 511-candidate cap removed | Zero affix-pool truncation risk as itemization expands. |
| **Base Items** (`weapons`/`armor`/`misc`) | Legacy tight cap | **98,304 combined rows** | Ample room for custom expedition/co-op items and Lockboxes. |
| **Levels & Maps** (`levels.txt`) | Fixed act slots | **Up to 65,535 level IDs**, appended levels in any Act, larger outdoor maps | Long-term runway for custom Castalia expedition dungeons or co-op boss arenas. |
| **Strings & Compilation** | Numeric ID collisions + slow TXT compile | **Namespaced strings** (`d2rloader/metadata.json` → `"namespace": "castalia"` → `castalia:...`) + **`D2RLCompiler 1.0.0`** validated BINs + faster large-table loads + improved Offline Reload | Eliminates Blizzard patch string collisions and slashes startup compile time for Castalia's ~394k-row `cubemain.txt`. |

> [!IMPORTANT]
> **Extended Save Format Tradeoff:** D2RLoader also offers an optional **Extended Save Format** (1 MiB save cap, wider stat/skill/affix IDs, incompatible with retail D2R). Keep the **default retail v105 `.d2s` format** unless/until we intentionally update `char_manager.py`, the Compendium browser `.d2s` builder, and the Castalia Launcher's Drop-In Starter-Kit & telemetry parser to match the extended format.

### Creative Co-Op Design Patterns Unlocked by These Ceilings
1. **Bespoke Role-Testing Boss & Family Kits (`skills.txt`):** Dedicated backline-pressuring volleys (testing frontline CC like `War Cry`, `Holy Freeze`, `Shadow Bind`) and sustained attrition zones (testing Paladin `Prayer`/`Salvation`, Barbarian `Battle Command`, and Druid `Life/Mana Totems`).
2. **Readable Phase Telegraphs & Resource-Targeted Debuffs (`states.txt`):** Visible overlays for `<50%` HP boss enrages and co-op tiers, plus non-colliding enemy debuffs—e.g., *Fatigue Hex* (stamina drain/slow countered by Barbarian `Second Wind` / Paladin `Vigor`) and *Mana Siphon* (countered by Paladin `Meditation` / Druid `Mana Totem`).
3. **26 Signature Dungeon Mini-Bosses (`monstats.txt`):** Custom-paletted, `minHP = maxHP` mini-bosses with bespoke skill loadouts and `coop_bounty` profiles to anchor Castalia's optional dungeons as D&D-style micro-adventure climaxes.
4. **Two-Role "Combo Packs" for Voice-Chat Callouts:** Pairing slow, high-HP bruisers with fragile aura/hex casters using dedicated buff states so co-op parties naturally coordinate target priority (*"Focus the Hex-Weaver while frontline holds the Juggernaut!"*).

---

## 10. Bespoke Curated Unique Captains, Campaign-Seeded Modifiers & Physical/Magic Resistance Guardrails

### A. Replacing Affix Roulette with Bespoke Curated Captains (`monstats.txt` + `monprop.txt`)
Instead of relying solely on vanilla's blind `monumod.txt` affix roulette (which rolls unfair combos like *Conviction + Extra Fast + Lightning Enchanted* and pushes `+70%` biome mobs past `100%` into unintended immunities), Castalia can curb/zero random unique spawns (`MonUMin = MonUMax = 0` or reduced) and populate zones with **curated Captain `monstats.txt` rows** alongside upgraded existing Super Uniques:
- **Zero `.ds1` Editing Required:** Pre-allocate fixed Captain `monstats.txt` slots (`boss = 1` gold nameplate, `MinGrp = MaxGrp = 1`, `minion1 = <zone_mob>`, `PartyMin/Max = 3–5`, `Rarity = 1`, Elite-grade `TreasureClass` + `4–5×` XP) so `hcIdx` row indices never shift across seeds (100% save-compatible).
- **Readable Visual & Mechanical Identity:** Each Captain gets its own `+20%` 3D model scale (`TransformComponent` in a lightweight `data/hd/character/enemy/<id>.json` wrapper), bespoke movement speed (`Velocity`/`Run`), and bespoke missile/skill rows (e.g., `+20%` fireball velocity & range over its minions).
- **Counter-Element Climax Captains (Clamped `<= 99%`):** Trash mobs follow the biome's diegetic affinities, while Zone Climax Captains can deliberately roll **distinct counter-elements** to force mid-level stance swaps, hybrid skill pivots, or co-op role handoffs — with all `ResFi/Co/Lt/Po/Ma/Dm` explicitly clamped **`<= 99%`** (shifting a vulnerability down whenever a counter-resistance rises, never blindly stacking `+75%`/`+40%` into `100%+` walls).
- **Cloned Monster-Only Aura Rows (`skills.txt`):** Because Castalia's Paladin `Conviction` scales off `Resist Fire/Cold/Lightning` hard points (`0` on monsters) and all Paladin auras scale by Aura Mana Devotion (`clc6`), monster-held auras (`monprop.txt` `aura`) must use dedicated monster-only clones (`MonMight`, `MonConcentration`, `MonFanaticism`, `MonHolyFreeze`, `MonHolyFire`, `MonHolyShock`, `MonConviction` tuned to `-25% / -35% / -50%` Res instead of vanilla's `-125%`).

### B. Campaign-Seeded Determinism (`world_seed`) & Sawtooth Pairing Pools
- **Deterministic *Within* a Campaign, Varied *Between* Campaigns:** Every player in a campaign shares a single `world_seed` from the Campaign Hub; before launch, the Launcher deterministically compiles the tiny TSVs (`monstats.txt`, `monprop.txt`, `superuniques.txt`, `levels.txt` — `< 100 ms`, never touching `cubemain.txt` or `.d2s` saves). Parties that retreat from a tough Captain can scout, counter-gear, and come back to beat *that exact threat* (huge synergy with Expedition Mode).
- **4-Stage Sawtooth Affix Tiers × Progressive Difficulty Escalation (`Normal < Nightmare < Hell`):**
  Normal intentionally holds back both Captain density and affix count so Nightmare and Hell feel like genuine mechanical escalations (not just higher HP):

  | Sawtooth Stage | Normal *(Learn Biomes)* | Nightmare *(Tactical Escalation)* | Hell *(Full Crucible)* |
  | :--- | :--- | :--- | :--- |
  | **Stage 1 (Act Opener)** | **0–1** Captain · **1 mod** *(mild: `Spectral Hit`, `Cold Enchanted`, `MonBlessedAim`, `MonHolyFire`)* | **1** Captain · **1–2 mods** | **1** Captain · **2 mods** |
  | **Stage 2 (Mid-Act)** | **0–1** Captain *(skip if zone has a Super Unique)* · **1 mod** *(or 1 + mild flavor)* | **1** Captain · **2 mods** *(unlocks `MonMight`, `MonHolyShock`, `Multiple Shots`, `Mana Burn`)* | **1–2** Captains · **2–3 mods** |
  | **Stage 3 (Late Required Climax)** | **1** Captain per ~2 floors · **2 mods max** *(no `MonFanaticism` / `MonConviction` in Normal required zones)* | **1** Captain/floor · **2–3 mods** *(unlocks `MonHolyFreeze` & `MonFanaticism`)* | **1** Captain/floor · **3 mods** *(counter-element shifts clamped `<= 99%`, `+20%` missile vel/range, `MonFanaticism` / `MonConviction`)* |
  | **Stage 4 (Optional Side Dungeons Only)** | **1** Captain in final vault · **2 mods** *(taste of `MonMight` / `MonHolyFreeze`; no 3-mod apex combos)* | **1–2** Captains · **3 mods** *(unlocks `MonConviction` & first apex pairings)* | **1–2** Captains · **3-mod Apex Pairings** *(`Extra Fast + Fanaticism`, `Fast + Strong + Cursed`, `MonConviction + LE/FE`, `Stone Skin + Teleport`, `Mana Burn + Fast + Multishot`)* |

### C. Physical & Magic Resistance Strip Ceiling (Anti-Cure-All Guardrail)
To prevent Physical or Magic damage from bypassing Castalia's 2-step resistance affinities and Zero-Pierce boundary:
- **`0%` Magic Resistance Strip Everywhere:** Remove `magicresist` strip from Barbarian `War Cry` (`0%` across all classes). Magic-resistant (`+35%`/`+70%`) monsters are represented evenly across all 5 Acts in the 6-element biome matrix.
- **Mutually Exclusive Physical-Vulnerability Curse Slot (`curse = 1` in `states.txt`):**
  - Set `curse = 1` on `bar_warcry_debuff` so **Barbarian `War Cry`**, **Necromancer `Amplify Damage`**, and **Necromancer `Decrepify`** are automatically mutually exclusive:
    - **Necromancer `Amplify Damage`:** caps at **`-33%`** `damageresist`
    - **Barbarian `War Cry`:** caps at **`-25%`** `damageresist` (`0%` `magicresist`)
    - **Necromancer `Decrepify`:** caps at **`-17%`** (`16.67%`) `damageresist`
- **Stackable Secondary Co-Op Debuff:**
  - **Sorceress Fire Burn (`Meteor` / `Inferno` / `Hydra` / `Enchant`, `curse = ""`):** caps at **`-10%`** `damageresist` → **maximum possible co-op Physical strip = `-43%`** (`Amp` + `Fire Burn`).
- **Heavy Brute HP Verification (`monstats.txt`):** Existing `99%` Phys Res Heavy Brutes (Yetis, Blunderbores, Thorned Hulks, Blood Lords, Siege Beasts) already have **`725%–1,592%` Hell HP** (`856.5%` median vs `247.5%` baseline = `3.5×` HP), yielding **`~7.9×`–`13×` effective physical HP** even under `-25%` to `-43%` strip — no HP buff needed.

### D. Incorporeal Spirits Exception (`wraith1..9` — True Diegetic Physical Immunity)
- Unlike Heavy Brutes, Ghosts/Wraiths (`wraith1..9`) have low raw Hell HP (`200%`) and represent incorporeal spirits.
- Set `wraith1..9` to **`ResDm = 150%`** across **Normal, Nightmare, and Hell** (the **sole** intentional `>= 100%` immunity exception in `test_monster_invariants.py`):
  - D2R natively displays **"Immune to Physical"** under their nameplate from Act 1 Normal onward — **suppress Castalia's custom `Res: Phys++` nameplate tag on `wraith1..9`** so the UI never displays redundant duplicate Physical resistance text.
  - Unbreakable even by peak `-43%` co-op strip (at D2's 1/5 immunity penalty, `-43%` only subtracts `-8%`).
  - Because raw HP is low (`200%`), any elemental skill, magic attack, Alchemical Grenade, or Chipped-Gem-socketed swap weapon melts them cleanly — a classic, diegetic RPG check starting in Act 1 Forgotten Tower & Jail.

### E. Compact Monster Nameplate Format (`DescStr` & Elite Readability)
- **Standardized Compact Format:** Shorten `Vulnerable: X | Resists: Y` to **`Weak: <Elem>[++] | Res: <Elem>[++][, <Elem2>]`** using ASCII-safe 4-letter color-coded element names (`Fire` red, `Cold` blue, `Ltng` yellow, `Pois` green, `Mag` orange, `Phys` white) — e.g. `Weak: Cold | Res: Fire++, Phys | Resurrects` — leaving clean horizontal room for 2-resistance monsters and Captain traits without wrapping.
- **Elites & Super Uniques:**
  - **Bespoke Curated Captains (`boss = 1` + `monprop.txt`):** Display `DescStr` natively under their gold boss bar (combining seeded traits + `Weak:` / `Res:`).
  - **Existing Super Uniques (`superuniques.txt`):** Carry a compact inline `Weak:` tag in `Name` (`monsters.json`) while Line 2 shows `Mod1..3`.
  - **Future Polish (Optional Client-Only HUD Plugin):** Once consolidated on ABI 5 / `WidgetService`, a client-only D2RLoader HUD plugin can read live unit resistance stats directly to render unified `Weak:` / `Res:` nameplates across every monster class (including live curse/debuff shifts).





