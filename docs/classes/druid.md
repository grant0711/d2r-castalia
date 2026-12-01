# Castalia — Druid Rework Plan (Draft)

> **Status:** Core Identity Locked — 30-Skill Layout Drafted (Pending 1-Variable Engine Prototypes)  
> **Hard Castalia Boundaries:** Zero Runewords, zero player elemental/sunder pierce (`passive_*_pierce` / `item_pierce_*_immunity`), **Lightning-only instant transmission** (no teleporting pets), 6-tier level grid (`1 / 8 / 16 / 24 / 32 / 40`), 0-Mana physical skills following Castalia's universal Martial Stamina rules.

---

## 1. Core Mechanical Identity: **Co-Op Sustain, Crowd Control & Polar Shapeshift Forms**

The Druid is Castalia's **co-op encounter specialist** — pairing an **ultra-lean Summoning & Totem kit** (Page 1) with a **Tank vs. Rabid-Desperation Shape Shifting split** (Page 2) and a **Hybrid Nature Mage + Targeted Healer** tree (Page 3):

### A. Twin Stationary Totem Shrines (`petmax = 1` Shared, Lvl 24 & Lvl 32)
Because co-op trash clearing is fast-paced (e.g., alongside a Desperation Barbarian or Lightning Sorceress), stationary Totems are designed as **high-impact encounter anchors** planted for tough Elite packs, Super Uniques, Act Bosses, or between-pack recovery — not spammy trash buffs.
- **Shared Cap (`petmax = 1`, `pettype = totem`):** Only **1 Totem** active at a time (tactical choice: *Sustain vs. Offense*). Mobile Spirits (`Oak Sage`) use a separate `pettype` so planting a Totem never despawns your mobile Spirit.
- **Targetable Anchor Rules:** `Velocity = 0`, `Run = 0`, `isAtt = 1`, `isSel = 1`, `noOvly = ""`, `SizeX/Y = 2`, `threat = 8` (monsters attack it if left undefended or clipped by AoE, slightly preferring players at `threat = 10`). Scaling HP, Resistances, Duration, and Aura Radius.
- **Level 24 — Restoration Totem (`deer_shrine` stag totem — *"Portable Well"*):**
  - High flat **`hpregen`** + high **`manarecoverybonus`** party aura (`srvdofunc = 65`) so allies can top off Life & Mana nearby (crucial in no-TP / no-Rejuv Expedition runs and boss breathers).
  - Dual stacked ground aura overlays on the Totem's `aurastate`: **`overlay1 = aura_prayer_front`** + **`overlay2 = meditationfront`**. Uses a dedicated `auratargetstate` so it **stacks cleanly with Paladin auras**.
- **Level 32 — Primal War Totem (`horn_shrine` horned-skull totem — *"Offensive Pack Anchor"*):**
  - **Empowers the Pack (`sumskill1` party aura):** Projects a hidden **repurposed Stamina-Exemption + Stamina-Floor stat** (scaled by the Druid's Lvl 16 **Wild Kinship** passive) + offensive pack kicker (`+AR%` / `Open Wounds` / `+ED%`).
    - Exempts all nearby allies from **Global `Stamina Fatigue`** without refilling their Stamina bar.
    - All **decay-with-Stamina skills** across Paladin, Barbarian, Assassin, Amazon, and Werebear read `max(stam_pct, stat('<druid_totem_stat>'.accr))` (factored into a free `calc5` slot to stay well under D2R's 248-char limit).
    - **Preserves Desperation Barbarians:** Desperation skills (`Double Swing`, `Double Throw`, `Frenzy`, `Berserk`, `Bloodlust`) still read real `100 - stam%`, so low-Stamina Barbarians keep full Desperation & Bloodlust bonuses *while* gaining Stamina Fatigue immunity and full-power `Whirlwind`/`Leap Attack`/`Shield Slam` inside the Totem.
  - **Degrades Enemies:** Uses `srvdofunc = 56` (`FireGolem` summon hook) to spawn `srvmissilea` on the totem's exact tile — unleashing an on-plant radial burst and/or a stationary `pSrvDoFunc = 14` → `srvdofunc = 30` pulse that degrades nearby enemies (`-Enemy Defense%`, `-Enemy Damage%`, `-Enemy Speed`, zero elemental pierce).

### B. Ultra-Lean Summon Footprint & Twin Lvl 40 Summoning Capstones
To keep co-op screens readable and avoid body-blocking melee teammates, total physical Druid summons are tightly capped:
- **1 Totem** (`petmax = 1` shared) + **1 Mobile Spirit** (`Oak Sage`) + **1–2 Physical Beasts** (lean Spirit/Dire Wolves or 1 Grizzly) + **2–3 untargetable Ravens** + **1 untargetable Poison Creeper**.
- **Lvl 40 Capstone 1 — `Summon Grizzly`:** Heavy single-body frontline tank (`threat = 12–13`) with Stun + Knockback.
- **Lvl 40 Capstone 2 — `Predator's Mark` (`srvdofunc = 155`, NO Teleport):**
  - Marks a priority monster with a non-curse control debuff (`-Defense%`, Slow, `-Damage%`; stacks with Necro curses) and commands your beasts (`calc1 = 1` CC cleanse, `calc2 = 1–3`) to **physically sprint** onto it with boosted movespeed (`Param7`) — **strictly zero teleport** (preserving Castalia's Lightning-only instant transmission rule).
  - *(Differentiated from future Necromancer Mark, which will use `calc1 = 0`, high `calc2 = 5–8` swarm count, and flat `-PDR/-MDR` multi-hit fragility.)*
  - *(Fallback if `srvdofunc = 155` hardcodes teleport even at `aurarangecalc = 0 / 999`: pivot `r6.c1` to **Call of the Wild**, a Warcry-style `srvdofunc = 68` howl that frenzies your pack & degrades nearby enemies.)*

### C. Shape Shifting: **Short-Duration Tactical Forms — Werewolf ("Rabid Death") vs. Werebear (Tank)**
- **Short-Term Tactical Duration (Not "Cast-and-Forget"):** Vanilla `Wearwolf`/`Wearbear` lasts `40s` base and scales up to **`460s` (~7.7 min)** with `Lycanthropy` (`1000 + 1000 + 500*(lvl-1)` frames). In Castalia, both forms are reworked into **short-term tactical transformations** (e.g., ~`12–15s` base, scaling modestly to ~`25–30s` with `Lycanthropy`) so shifting is an active combat decision rather than a permanent passive.
- **Strict Human-Only Casting Boundary (`restrict = 0`):** While in **Werewolf or Werebear** form, the Druid **cannot cast any Summoning, Totem, or Elemental skills** (`restrict = ""` across all Page 1 and Page 3 skills).
  - **Human Form** = Tactical commander, healer, totem-planter, elemental caster, and wood-weapon skirmisher (`Heartwood Strike`).
  - **Beast Form** = Committed melee burst or frontline lockdown window — shift in for the fight, then return to Human to heal, refresh totems/beasts, or reset Rabid Decay.
- **Werewolf (`r1.c1` Lvl 1) — *"Rabid Death"* Desperation Melee:**
  - Shifting into Wolf form starts at **`0` Light Radius decay** and **`0` Life Drain** at 100% Stamina.
  - Exempt from Global `Stamina Fatigue` slow (`wolf_marker > 0`); instead, a live `domeleeattack` proc (`Dru Rabid Decay`, `srvdofunc = 18`, 4–5s duration, `create_season = 1`) dynamically scales **both** penalties as Stamina approaches `0%`:
    - **`item_lightradius`:** `0` at 100% Stamina → **`-7` tunnel-vision darkness** near 0% Stamina (amplified by Heart of Darkness Ambience).
    - **`hpregen`:** `0` at 100% Stamina → **accelerating rabid Life Drain** near 0% Stamina.
  - **Single Desperation Capstone (`Fury`, `r6.c1` Lvl 40):** The **one** Werewolf skill that scales inversely with Stamina (`100 - stam%`), growing deadlier and deadlier as you sink into darkness and bleeding.
  - **Stamina-Burning Engine:** Active Wolf combat Stamina consumer (primary candidate: `Feral Rage` `srvdofunc = 120` with `auraevent1 = "install"`, `auraeventfunc1 = "3"`, `EType = "stam"`; verified backup: `Dru Stamina Reflex` `srvdofunc = 30` via missile/pounce).
- **Werebear (`r2.c3` Lvl 8) — Frontline Tank & Co-Op CC:**
  - High `+Max HP%`, `+Defense%`, `+PDR%`, uninterruptible (`skill_concentration`), **Decay-with-Stamina** scaling (`Maul`, `Shock Wave` wide cone stun peel) — rewards deliberate pacing and fighting inside the Lvl 32 War Totem.
- **Corpse-Driven Indefinite Transformation (`Blood Feast` & `Carrion Gorge`, `srvdofunc = 137`):**
  - Because `states.txt` stores the 3D beast transform directly on `wolf` (`gfxclass = 430`, `setfunc = 14`) and `bear` (`gfxclass = 431`, `setfunc = 14`), a `TargetCorpse = 1` devour skill using `srvdofunc = 137` (`fenris rage`) can **overwrite and refresh `aurastate = wolf` or `bear` without un-shifting**.
  - Gated via `restrict = 2` + `State1 = wolf` (**`Blood Feast`**) and `State1 = bear` (**`Carrion Gorge`**): as long as the Druid keeps killing and devouring corpses in a shower of gore, they can **sustain Bear or Wolf form indefinitely** — paying the cost of being locked out of all Summoning, Totem, and Elemental spells while shifted.
- **`Thick Hide` *(Shifted-Only Passive)*:** Grants `+% PDR` / `FHR` strictly while in **Werewolf or Werebear** form (read via `skill('Thick Hide'.*)` directly inside `Wearwolf`, `Wearbear`, `Blood Feast`, and `Carrion Gorge`'s `aurastat`s, just like vanilla `Lycanthropy` — zero bonus in Human form).

### D. Elemental: **Hybrid Nature Mage, `Regrowth` Heal & Wood-Weapon Battle-Druid**
- **1 Targeted Ally Heal (`Regrowth`, `r2.c3` Lvl 8):** Replaces vanilla filler `Arctic Blast` (`srvdofunc = 25`, Human form only): a targeted **Heal-over-Time (`hpregen`)** castable on any party member, Mercenary, or Summon (or self on open ground), with a distinct **application burst (`castoverlay`)** and **active duration overlay (`overlay1`/`overlay2`)**.
- **Wood-Weapon Elemental Melee (`Heartwood Strike`, `r4.c2` Lvl 24, replacing `Twister`):**
  - Uses **`srvstfunc = 35` + `srvdofunc = 2`** (vanilla `Vengeance` hook), gated to **Human form only (`restrict = 0`)** and **Druid Wood Weapons** (`itypea1 = club`, `itypea2 = staf`, or custom `wood` itemtype).
  - Dynamically deals **Fire (`calc1`)**, **Cold (`calc2`)**, and/or **Physical (`DmgSymPerCalc`)** damage based directly on the Druid's investment in matching Elemental skills (`calc3` Lightning = `0`):
    - **Fire points** (`Firestorm`, `Fissure`, `Volcano`, `Armageddon`) → `calc1` Fire `%`
    - **Cold points** (`Hurricane`, `Cyclone Armor`) → `calc2` Cold `%`
    - **Physical Earth/Wind points** (`Molten Boulder`, `Tornado`, `Volcano`) → `DmgSymPerCalc` Physical `%ED`
  - Gives Human-form Druids a rewarding melee staff/club combat option that mirrors their Elemental build and organically handles Hell immunities.
- All Fire/Earth spells use `localdelay` only (no `globaldelay`) so the Druid is never locked out of spot-healing with `Regrowth` or planting a Totem.
- Natural **Fire + Physical + Cold** tri-damage coverage respects Castalia's zero-elemental-pierce boundary.

---

## 2. 30-Skill Slot Map (Working Draft)

### Tree 1: Summoning (`SkillPage = 1`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 221 | R1C2 | 1 | Raven | **Raven** — Untargetable (`Size 0`), cap `2–3`, **Blind CC** vs. ranged/archer packs |
| 222 | R1C3 | 1 | Plague Poppy | **Poison Creeper** — Untargetable (`Size 0`), ground Poison DoT + **Slow / Anti-Regen** |
| 226 | R2C1 | 8 | Oak Sage | **Oak Sage** — Mobile Spirit (`Velocity 8–10`, separate `pettype`), party `+Max HP%` & durability for fast trash |
| 227 | R2C2 | 8 | Summon Spirit Wolf | **Spirit Wolf** — Lean pack (`max 2`), fast **Cold/Chill** flankers |
| 231 | R3C3 | 16 | Cycle of Life | **Wild Kinship *(Passive)*** — Scales Summons/Totems (HP/Res/Dmg/Radius) & Druid Stamina Floor; *projected by Lvl 32 War Totem* |
| 236 | R4C1 | 24 | Heart of Wolverine | **Restoration Totem** *(`deer_shrine`, `petmax = 1` shared)* — **Portable Well**: high `hpregen` + `manarecoverybonus` (`Prayer + Meditation` dual overlay) |
| 237 | R4C2 | 24 | Summon Fenris | **Dire Wolf** — Lean pack (`max 1–2`), **Physical / Open Wounds** bruisers |
| 241 | R5C1 | 32 | Vines | **Primal War Totem** *(`horn_shrine`, `petmax = 1` shared)* — **Offensive Anchor**: projects **Stamina Fatigue Exemption + Stamina Floor** & Pack buffs + enemy-degrading pulse |
| 246 | R6C1 | 40 | Spirit of Barbs | **Predator's Mark** *(`srvdofunc = 155`, zero teleport)* — CC-cleansing Pack Sprint/Focus-Fire + non-curse Control Debuff *(fallback: `Call of the Wild` howl)* |
| 247 | R6C2 | 40 | Summon Grizzly | **Summon Grizzly** — `max 1`, heavy frontline tank (`threat 12–13`), **Stun + Knockback** |

### Tree 2: Shape Shifting (`SkillPage = 2`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 223 | R1C1 | 1 | Wearwolf | **Werewolf** — Short-duration (`~12–15s` base) feral form (`wolf_marker = 1`); `0` decay at full Stamina, live **Rabid Decay** (`-Light Radius` + `-hpregen`) as Stamina drops; exempt from `Stamina Fatigue` slow |
| 224 | R1C2 | 1 | Shape Shifting | **Lycanthropy *(Passive)*** — Modest form duration scaling (`~15s → 25–30s`), `+Max HP%`, shifted survivability |
| 228 | R2C3 | 8 | Wearbear | **Werebear** — Short-duration (`~12–15s` base) tank form (`+Max HP%`, `+Defense%`, `+PDR%`, uninterruptible); Decay-with-Stamina domain |
| 232 | R3C1 | 16 | Feral Rage | **Feral Rage** — Stacking Movespeed + Life Leech + **active Stamina-burning hook** to drive Werewolf Desperation |
| 233 | R3C3 | 16 | Maul | **Maul** — Heavy `0`-Mana Bear bruiser stacking `%ED` + **Stun** (Decay-with-Stamina; shines inside War Totem) |
| 238 | R4C1 | 24 | Rabies | **Blood Feast** *(`srvdofunc = 137`, `TargetCorpse = 1`, `State1 = wolf`)* — Devour a corpse in Wolf form to **refresh `wolf` duration** + burst `hpregen` (sustaining *Rabid Death* indefinitely while kills keep coming) |
| 239 | R4C2 | 24 | Fire Claws | **Thick Hide *(Shifted-Only Passive)*** — Grants `+% PDR` / `FHR` **strictly while in Wolf or Bear form** (pulled into `wolf`/`bear` `aurastat`s, zero bonus in Human form) |
| 242 | R5C2 | 32 | Hunger | **Carrion Gorge** *(`srvdofunc = 137`, `TargetCorpse = 1`, `State1 = bear`)* — Devour a corpse in Bear form to **refresh `bear` duration** + surge HP/PDR (holding the frontline indefinitely) |
| 243 | R5C3 | 32 | Shock Wave | **Shock Wave** — Wide cone **Stun** peel for co-op (Decay-with-Stamina; shines inside War Totem) |
| 248 | R6C1 | 40 | Fury | **Fury *(Werewolf Capstone)*** — The **single** Werewolf Desperation skill scaling stronger and stronger as Stamina drops toward `0%` & darkness closes in |

### Tree 3: Elemental (`SkillPage = 3`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 225 | R1C1 | 1 | Firestorm | **Firestorm** — Ground Fire tendrils (`localdelay` only) |
| 229 | R2C1 | 8 | Molten Boulder | **Molten Boulder** — Rolling **Fire/Phys + Knockback CC** (`localdelay` only) |
| 230 | R2C3 | 8 | Arctic Blast | **Regrowth** *(`srvdofunc = 25`, Human-only)* — **Targeted Ally/Merc/Summon HoT** (`hpregen`) with distinct application + duration overlays |
| 234 | R3C1 | 16 | Eruption | **Fissure** — Ground Fire eruption zone (`localdelay` only) |
| 235 | R3C3 | 16 | Cyclone Armor | **Cyclone Armor** — Personal Elemental absorb shield |
| 240 | R4C2 | 24 | Twister | **Heartwood Strike** *(`srvstfunc = 35`, `srvdofunc = 2`, Human + Wood Weapons only)* — Vengeance-style staff/club strike dealing **Fire (`calc1`)**, **Cold (`calc2`)**, and/or **Physical (`DmgSymPerCalc`)** based on investment in matching Elemental skills (`calc3` = `0`) |
| 244 | R5C1 | 32 | Volcano | **Volcano** — Sustained **Fire/Phys** boss/choke eruption (`localdelay` only) |
| 245 | R5C2 | 32 | Tornado | **Tornado** — Heavy **Physical** wind nuker |
| 249 | R6C1 | 40 | Armageddon | **Armageddon** — Raining **Fire/Phys** storm *(Human-only cast; storm persists if you shift afterward)* |
| 250 | R6C2 | 40 | Hurricane | **Hurricane** — Chilling **Cold** aura storm *(Human-only cast; storm persists if you shift afterward)* |

---

## 3. Target Endgame Build Matrix (~Lvl 70: `100 + 60` Hybrid Benchmarks)

With Castalia's `2` skills/level + quest points (~`160` points at Level 70–75), `bin/d2r-balance` will benchmark **3 Primary 100-Point Cores** paired with **3 Secondary 60-Point Splashes** — covering all three classic co-op roles (**Tank**, **Healer/Support**, **DPS**) while keeping every build solo-viable:

### Primary 100-Point Cores
1. **Packmaster / Totem Shaman *(Summoning — Support / Encounter Commander)*:** `20 Wild Kinship` + `20 Primal War Totem` *(or `Restoration Totem`)* + `20 Summon Grizzly` + `20 Predator's Mark` + `20 Oak Sage` *(or `Dire Wolf`)*.
2. **Rabid Werewolf *(Shape Shifting — High-Risk Desperation Melee DPS)*:** `20 Werewolf` + `20 Lycanthropy` + `20 Feral Rage` + `20 Blood Feast` *(or `Thick Hide`)* + `20 Fury`.
3. **Elemental Cataclysm *(Elemental — Hybrid Caster / Wood-Weapon DPS)*:** Either **Earth/Fire** (`20 Firestorm`, `20 Molten Boulder`, `20 Fissure`, `20 Volcano`, `20 Armageddon`) or **Storm/Battle-Druid** (`20 Tornado`, `20 Hurricane`, `20 Cyclone Armor`, `20 Heartwood Strike`, `20 Regrowth`).

### Secondary 60-Point Splashes
1. **Totem & Pack Support *(Summoning — Support / Sustain)*:** `20 Wild Kinship` + `20 Primal War Totem` *(or `Restoration Totem`)* + `20 Summon Grizzly` *(or `Oak Sage`)*.
2. **Iron Bear Tank & Peel *(Shape Shifting — Frontline Tank / CC)*:** `20 Werebear` + `20 Shock Wave` + `20 Thick Hide` *(or `Carrion Gorge` / `Maul`)*.
3. **Verdant Medic & Heartwood Skirmisher *(Elemental — Spot-Healer / PI-Breaker)*:** `20 Regrowth` + `20 Heartwood Strike` + `20 Hurricane` *(or `Fissure` / `Cyclone Armor`)*.

### Co-Op Trinity Flex Pairings
- **Tank + Support (*Totem Guardian*):** `Summon 100 + Iron Bear 60` — drops Totem & Grizzly, shifts into Bear to `Shock Wave` peel and defend the anchor.
- **Healer + Support/DPS (*Field Medic / Battle-Shaman*):** `Summon 100 + Verdant/Heartwood 60` (or `Elemental 100 + Summon 60`) — spot-heals with `Regrowth`, drops Well/War Totems, and deals Fire/Cold/Phys via `Heartwood Strike` or Elemental spells.
- **Tank + DPS (*Stormbear / Armageddon Bear*):** `Elemental 100 + Iron Bear 60` — casts `Hurricane` or `Armageddon` in Human form, then shifts into Bear to stun-lock enemies inside the storm.
- **Burst DPS + Offensive Support (*Pack Alpha*):** `Rabid Wolf 100 + War Totem 60` — drops the War Totem on tough packs/bosses to empower melee teammates and degrade enemies, then dives into *Rabid Death* `Fury`.

---

## 4. HD Asset Repurposing Plan (Shrine Totems)
- **Co-opted Shrine Models:**
  - **Lvl 24 Restoration Totem:** `data/hd/objects/shrines_other/deer_shrine/model/torso.model` + `deer_shrine.skeleton` + `deer_shrine_{neutral,operating,opened}.animation` (`objects.txt` `*ID = 2`, `Token = SF`).
  - **Lvl 32 Primal War Totem:** `data/hd/objects/shrines_other/horn_shrine/model/torso.model` + `horn_shrine.skeleton` + `horn_shrine_{neutral,operating,opened}.animation` (`objects.txt` `*ID = 83`, `Token = HS`).
- **Remove from Act 1 Shrines:** Redirect `deer_shrine` and `horn_shrine` in `data/hd/objects/objects.json` (or override their shrine `.json` files) to standard Act 1 stone shrine assets (`shrine_altar` / `holy_shrine_act_1`) — zero `.ds1` map edits required.
- **Monster Binding (`data/hd/character/monsters.json`):** Split `oaksage` (mobile spirit) from the two totem monster entries, giving each totem its own `UnitDefinition` JSON + `UNIT_MONSTER` `AnimationStateMachine` binding monster states (`neutral`, `gethit`, `death`, `dead`, `skill1`) to the shrine's `.animation` clips, with `TransformDefinitionComponent` scale tuning.

---

## 5. Pre-Build 1-Variable Engine Prototypes (Verify Before Locking Specs)
Following [`STATS_AND_PITFALLS.md`](file:///home/grant/games/d2r/docs/engine/STATS_AND_PITFALLS.md) (strictly 1 variable per test iteration):
1. **Shrine-to-Monster HD Swap:** Mount `deer_shrine` onto a `Velocity = 0` Druid totem in `monsters.json` + `UNIT_MONSTER` state machine and verify stacked `aura_prayer_front` + `meditationfront` overlays render cleanly underneath.
2. **`srvdofunc = 56` (`FireGolem` hook) on `pettype = totem`:** Verify it spawns the `horn_shrine` Totem (`sumskill1` friendly aura) **and** fires `srvmissilea` (`pSrvDoFunc = 14` → `srvdofunc = 30` enemy-degrading pulse) on the totem's tile without Golem-only side effects.
3. **`srvdofunc = 155` (`Death Mark`) Non-Teleport Check:** Test `aurarangecalc = 0` vs. `999` on Druid Beasts (`grizzly`/`spiritwolf`) to confirm whether it suppresses teleport while keeping physical sprint + CC cleanse + focus-fire (or confirm fallback to `Call of the Wild`).
4. **`Feral Rage` (`srvdofunc = 120`) Self-Stamina Drain:** Test `auraevent1 = "install"` + `auraeventfunc1 = "3"` + `EType = "stam"` on `Feral Rage` (if self-`install` doesn't reflect onto self, use verified `Dru Stamina Reflex` `srvdofunc = 30` via missile/pounce).
5. **`Blood Feast` / `Carrion Gorge` (`srvdofunc = 137`) Corpse-Driven Form Refresh:** Verify that `srvdofunc = 137` (`TargetCorpse = 1`, `restrict = 2`, `State1 = wolf`/`bear`) cleanly overwrites and extends `aurastate = wolf`/`bear` without un-shifting or flickering the 3D beast model.
6. **Repurposed Stat Registration:** Claim and register 2–3 unused vanilla stat IDs (`<= 367`) in [`STATS_AND_PITFALLS.md`](file:///home/grant/games/d2r/docs/engine/STATS_AND_PITFALLS.md) before implementation: `druid_totem_vigor` (War Totem Stamina-Exemption / Stamina-Floor), `druid_wolf_marker` (Werewolf Rabid Decay gate), and `druid_kinship` (if separate from `druid_totem_vigor`).
