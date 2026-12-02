# Castalia — Curated Expedition Levels & Monster Matrix

> **Purpose:** Blueprint for replacing vanilla's random `4–7`-of-`3` monster rolls in `levels.txt` with **deterministic, biome-aligned Expedition Legs** using a **Sawtooth / Stepped Act Progression Curve**: every Act opens with a **breather zone** (`NumMon = 2`, lower density, 2 archetypes — `Blood Moor`, `Rocky Waste`, `Spider Forest`, `Outer Steppes`, `Bloody Foothills`) so players decompress after an Act Boss, then ramps up in archetype diversity, resistance pressure, and density toward that Act's climax dungeon.  
> **Companion Plan:** [`docs/plans/COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md)  
> **Optional Stage 2:** Each zone's `Archetype` slots can later back a Campaign-Seeded swapper (deterministic within a campaign, varied across campaigns) without breaking zone balance.

---

## 1. Biome Resistance & Archetype Legend

### Balanced 6-Element Biome Rules (~2× Resist & ~2× Weakness Each)
- **Act 1 — Cold, Wet Moorlands:** Resists **Cold / Poison** | Weak to **Fire / Lightning** *(Fire resist strictly on fire-casting **Fallen Shamans**, NOT Fallen/Carver grunts)*
- **Act 2 — Blazing Desert Sun:** Resists **Fire / Lightning** | Weak to **Cold / Poison** *(**Arcane Sanctuary** = **Magic Resist**; **Tombs** = **Physical Resist / Magic Weak**)*
- **Act 3 — Damp Jungles & Swamps:** Resists **Poison / Magic** (Kurast Zealots) | Weak to **Fire / Lightning** *(Contrast: fire-breathing **Shamans** & **Council**)*
- **Act 4 — Hellfire & Brimstone:** Resists **Fire / Lightning / Physical** | Weak to **Cold / Magic / Physical** (frail `willowisp`)
- **Act 5 — Frozen Highlands & Siege:** Resists **Cold / Physical / Magic** (Worldstone) | Weak to **Fire / Poison / Physical** (frail `succubus`/`imp`)

### Archetype Pack-Size Targets (`monstats.txt` `MinGrp`–`MaxGrp`)
- **Swarmer:** `5–8` (AoE clear test)
- **Brute / Charger:** `1–3` (single-target burst / Stun / Tank test)
- **Ranged:** `2–4` (positioning / projectile denial test)
- **Caster / Support:** `1–2` (priority target / `Predator's Mark` / `Dim Vision` test)

---

## 2. Act 1 — Cold, Wet Moorlands (`NumMon`: Normal `2–3` → NM/Hell `3`)

| Expedition Leg / Zone (`Id`) | Density Role (`N / NM / H`) | Curated Monsters (`monstats.txt` Id) | Archetype | Damage EType | Resists | Vulnerability |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Leg 1: Blood Moor (`2`) *(Act 1 Breather — `NumMon = 2`)* ** | Breather (`0.40 / 0.45 / 0.50`) | `zombie1`<br>`fallen1` | Swarmer<br>Swarmer | Phys<br>Phys | Poison<br>— *(no Fire res!)* | Fire<br>Lightning |
| **Den of Evil (`8`)** | Starter Cave (`0.45 / 0.55 / 0.65`) | `zombie1`<br>`brute1`<br>`fallenshaman1` | Swarmer<br>Brute<br>Caster | Phys<br>Phys<br>Fire | Poison<br>Cold<br>Fire | Fire<br>Lightning<br>Cold |
| **Leg 2: Cold Plains (`3`) & Burial Grounds (`17`)** | Overland (`0.40 / 0.50 / 0.60`) | `corruptrogue1`<br>`cr_lancer1`<br>`fallenshaman1` | Swarmer<br>Ranged<br>Caster | Phys<br>Phys<br>Fire | Cold<br>Cold<br>Fire | Lightning<br>Lightning<br>Cold |
| **Crypt (`18`) & Mausoleum (`19`)** | Undead Vault (`0.50 / 0.60 / 0.70`) | `skeleton6`<br>`zombie2`<br>`wraith1` *(NM/H)* | Swarmer<br>Swarmer<br>Caster | Phys<br>Phys<br>Phys+Mag | —<br>Poison<br>Physical | Fire<br>Fire<br>Magic |
| **Leg 3: Stony Field (`4`) & Underground Passage (`10, 14`)** | Overland → Cave (`0.45 / 0.55 / 0.65`) | `skeleton1`<br>`goatman1`<br>`cr_archer1` | Swarmer<br>Brute<br>Ranged | Phys<br>Phys<br>Phys+Cold | —<br>Cold<br>Cold | Fire<br>Lightning<br>Fire |
| **Dark Wood (`5`) & Tristram (`38`)** | Woodland (`0.45 / 0.55 / 0.65`) | `fallen2`<br>`goatman2`<br>`sk_archer1` | Swarmer<br>Brute<br>Ranged | Phys<br>Phys<br>Phys+Fire | —<br>Cold<br>— | Lightning<br>Lightning<br>Fire |
| **Leg 4: Black Marsh (`6`) & Tower Cellar (`21–25`)** | Marsh → Tower (`0.50 / 0.60 / 0.70`) | `fallen3`<br>`goatman3`<br>`wraith1`<br>`cr_archer3` *(NM/H)* | Swarmer<br>Brute<br>Caster<br>Ranged | Phys<br>Phys<br>Phys+Mag<br>Phys | —<br>Cold<br>Physical<br>Cold | Lightning<br>Lightning<br>Magic<br>Fire |
| **Tamoe (`7`) & Pit (`12, 16`)** | Highland → Pit (`0.50 / 0.60 / 0.70`) | `fallen6`<br>`corruptrogue4`<br>`cr_archer8` | Swarmer<br>Brute<br>Ranged | Phys<br>Phys<br>Phys+Light | —<br>Cold<br>Cold | Lightning<br>Lightning<br>Fire |
| **Leg 5: Barracks (`28`) & Jail (`29–31`)** | Fortress (`0.55 / 0.65 / 0.70`) | `goatman5`<br>`sk_archer3`<br>`skmage_fire2` *(or `wraith2`)* | Brute<br>Ranged<br>Caster | Phys<br>Phys<br>Fire | Cold<br>—<br>Fire | Lightning<br>Fire<br>Cold |
| **Cathedral (`33`) & Catacombs (`34–37`)** | Climax Dungeon (`0.55 / 0.65 / 0.75`) | `zombie3`<br>`bighead1`<br>`fallenshaman4` *(L1–2)* / `vampire5` *(L3–4)* | Swarmer<br>Brute<br>Caster | Phys+Pois<br>Light<br>Fire | Poison<br>Lightning<br>Fire | Fire<br>Cold<br>Cold |

---

## 3. Act 2 — Blazing Desert Sun, Tombs & Arcane (`NumMon`: Normal `3` → NM/Hell `3–4`)

| Expedition Leg / Zone (`Id`) | Density Role (`N / NM / H`) | Curated Monsters (`monstats.txt` Id) | Archetype | Damage EType | Resists | Vulnerability |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Leg 1: Sewers (`47–49`)** | Undead Sewer (`0.50 / 0.60 / 0.70`) | `skeleton4`<br>`mummy1`<br>`sk_archer4` *(or `skmage_fire3` L3)* | Swarmer<br>Brute<br>Ranged | Phys<br>Phys+Pois<br>Phys+Fire | —<br>Poison<br>Fire | Fire<br>Fire<br>Cold |
| **Leg 2: Rocky Waste (`41`) *(Act 2 Breather — `NumMon = 2`)* ** | Breather (`0.40 / 0.45 / 0.50`) | `sandleaper1`<br>`pantherwoman1` | Swarmer<br>Brute | Phys<br>Phys | Fire<br>Fire | Cold<br>Poison |
| **Dry Hills (`42`)** | Open Desert (`0.45 / 0.55 / 0.60`) | `sandleaper2`<br>`pantherwoman2`<br>`slinger5` | Swarmer<br>Brute<br>Ranged | Phys<br>Phys<br>Phys | Fire<br>Fire<br>Fire | Cold<br>Poison<br>Poison |
| **Halls of the Dead (`56, 57, 60`)** | Desert Tomb (`0.55 / 0.65 / 0.70`) | `skeleton5`<br>`mummy2`<br>`unraveler1` | Swarmer<br>Brute<br>Caster | Phys<br>Phys+Pois<br>Mag+Pois | —<br>Poison<br>Magic | Fire<br>Fire<br>Physical |
| **Leg 3: Far Oasis (`43`) & Maggot Lair (`62–64`)** | Oasis → Lair (`0.45 / 0.55 / 0.65`) | `scarab2`<br>`swarm1`<br>`sandmaggot1` *(Lair)* / `vulture2` *(Oasis)* | Swarmer<br>Swarmer<br>Brute | Light<br>Phys+Stam<br>Pois / Phys | Lightning<br>Physical<br>Poison / Fire | Cold<br>Fire<br>Fire / Cold |
| **Leg 4: Lost City (`44`) & Valley of Snakes (`45`)** | Sun-Baked Ruins (`0.45 / 0.55 / 0.65`) | `sandraider2`<br>`clawviper2`<br>`slinger6` | Swarmer<br>Brute/Charger<br>Ranged | Phys+Fire<br>Phys+Cold<br>Phys | Fire<br>Fire *(desert)*<br>Fire | Cold<br>Cold<br>Poison |
| **Claw Viper Temple (`58, 61`)** | Climax Dungeon (`0.55 / 0.65 / 0.75`) | `mummy2`<br>`clawviper3`<br>`unraveler2` | Swarmer<br>Brute/Charger<br>Caster | Phys+Pois<br>Phys+Cold<br>Mag+Pois | Poison<br>Cold *(shadowed)*<br>Magic | Fire<br>Fire<br>Physical |
| **Leg 5: Harem (`51`) & Palace Cellars (`52–54`)** | Palace (`0.50 / 0.60 / 0.70`) | `sandraider3`<br>`blunderbore1`<br>`sk_archer5`<br>`skmage_cold4` *(NM/H)* | Swarmer<br>Brute<br>Ranged<br>Caster | Phys+Fire<br>Phys+Stun<br>Phys<br>Cold | Fire<br>Physical<br>—<br>Cold | Cold<br>Magic<br>Poison<br>Fire |
| **Arcane Sanctuary (`74`)** | Arcane Sub-Biome (`0.50 / 0.60 / 0.70`) | `goatman4`<br>`wraith4`<br>`vampire1` | Brute<br>Swarmer<br>Caster | Phys<br>Phys+Mag<br>Fire | Magic *(Arcane)*<br>Physical<br>Fire | Poison<br>Magic<br>Cold |
| **Leg 6: Canyon (`46`) & Tal Rasha's Tombs (`66–72`)** | Climax Tomb (`0.55 / 0.65 / 0.75`) | `scarab4`<br>`blunderbore2`<br>`unraveler3`<br>`vampire1` *(NM/H)* | Swarmer<br>Brute<br>Caster<br>Caster | Light<br>Phys+Stun<br>Mag+Pois<br>Fire | Lightning<br>Physical<br>Poison<br>Fire | Cold<br>Magic<br>Fire<br>Cold |

---

## 4. Act 3 — Damp Jungles, Swamps & Kurast Temples (`NumMon`: Normal `3` → NM/Hell `3–4`)

| Expedition Leg / Zone (`Id`) | Density Role (`N / NM / H`) | Curated Monsters (`monstats.txt` Id) | Archetype | Damage EType | Resists | Vulnerability |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Leg 1: Spider Forest (`76`) *(Act 3 Breather — `NumMon = 2`)* ** | Breather (`0.40 / 0.45 / 0.50`) | `arach3`<br>`thornhulk1` | Swarmer<br>Brute | Pois<br>Phys | Poison<br>Poison | Fire<br>Lightning |
| **Spider Cavern (`84–85`)** | Damp Cave (`0.50 / 0.60 / 0.65`) | `arach3`<br>`thornhulk1`<br>`batdemon2` | Swarmer<br>Brute<br>Ranged | Pois<br>Phys<br>Fire | Poison<br>Poison<br>— | Fire<br>Lightning<br>Cold |
| **Leg 2: Great Marsh (`77`) & Swampy Pit (`86, 87, 90`)** | Wet Swamp (`0.45 / 0.55 / 0.65`) | `frogdemon1`<br>`thornhulk2`<br>`willowisp1` | Swarmer<br>Brute<br>Caster | Pois<br>Phys<br>Light | Poison<br>Poison<br>Lightning | Lightning<br>Fire<br>Physical |
| **Leg 3: Flayer Jungle (`78`) & Flayer Dungeon (`88, 89, 91`)** | Jungle → Dungeon (`0.50 / 0.60 / 0.70`) | `fetish3`<br>`fetishblow3`<br>`fetishshaman3`<br>`wraith5` *(Dungeon NM/H)* | Swarmer<br>Ranged<br>Caster<br>Caster | Phys<br>Pois<br>Fire<br>Phys+Mag | Poison<br>Poison<br>Fire *(telegraphed)*<br>Physical | Fire<br>Lightning<br>Cold<br>Magic |
| **Leg 4: Lower Kurast (`79`), Bazaar (`80`), Upper (`81`)** | Kurast City (`0.45 / 0.55 / 0.65`) | `zealot1`–`3`<br>`thornhulk3`<br>`cantor1`–`2` | Swarmer<br>Brute<br>Caster | Phys<br>Phys<br>Light+Cold | Magic *(Kurast)*<br>Poison<br>Magic *(Kurast)* | Lightning<br>Fire<br>Physical |
| **Kurast Sewers (`92–93`) & Temples (`94–99`)** | Temple Vaults (`0.55 / 0.65 / 0.70`) | `bonefetish4`<br>`clawviper5`<br>`unraveler4` *(or `vampire6`)* | Swarmer<br>Brute/Charger<br>Caster | Phys+Death<br>Phys+Cold<br>Mag / Fire | Poison<br>Cold<br>Fire | Fire<br>Fire<br>Cold |
| **Leg 5: Travincal (`83`) & Durance of Hate (`100–102`)** | Climax Dungeon (`0.55 / 0.65 / 0.75`) | `bonefetish5`<br>`blunderbore3`<br>`vampire3`<br>`cantor3` *(Travincal)* | Swarmer<br>Brute<br>Caster<br>Caster | Phys+Death<br>Phys+Stun<br>Fire<br>Light+Cold | Poison<br>Physical<br>Fire<br>Magic | Fire<br>Magic<br>Cold<br>Physical |

---

## 5. Act 4 — Hellfire & Brimstone (`NumMon`: Normal `3` → NM/Hell `3–4`)

| Expedition Leg / Zone (`Id`) | Density Role (`N / NM / H`) | Curated Monsters (`monstats.txt` Id) | Archetype | Damage EType | Resists | Vulnerability |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Leg 1: Outer Steppes (`104`) *(Act 4 Breather — `NumMon = 2`)* ** | Breather (`0.40 / 0.45 / 0.55`) | `vilemother1`<br>`doomknight1` | Swarmer<br>Brute | Pois<br>Phys+Elem | Poison<br>Physical | Fire<br>Magic |
| **Plains of Despair (`105`)** | Hell Overland (`0.45 / 0.55 / 0.65`) | `regurgitator1`<br>`doomknight1`<br>`willowisp3` | Swarmer<br>Brute<br>Caster | Phys<br>Phys+Elem<br>Light | Fire<br>Physical<br>Lightning | Cold<br>Magic<br>Physical |
| **Leg 2: City of the Damned (`106`)** | Hell Ruins (`0.50 / 0.60 / 0.70`) | `bighead5`<br>`doomknight2`<br>`fingermage2` | Brute<br>Brute/Caster<br>Caster | Light<br>Phys+Elem<br>Light+Mana | Lightning<br>Physical<br>Lightning | Cold<br>Magic<br>Physical |
| **River of Flame (`107`)** | Hell Forge (`0.55 / 0.65 / 0.70`) | `vilemother3`<br>`blunderbore4`<br>`doomknight2`<br>`megademon3` *(NM/H)* | Swarmer<br>Brute<br>Caster<br>Brute | Pois<br>Phys+Stun<br>Elem<br>Fire | Poison<br>Physical<br>Cold<br>Fire | Fire<br>Magic<br>Magic<br>Cold |
| **Leg 3: Chaos Sanctuary (`108`)** | Climax Dungeon (`0.60 / 0.70 / 0.75`) | `fingermage3`<br>`doomknight3`<br>`megademon3` | Caster<br>Brute/Caster<br>Brute | Light+Mana<br>Elem+Curse<br>Fire | Lightning<br>Physical<br>Fire | Physical<br>Magic<br>Cold |

---

## 6. Act 5 — Frozen Highlands, Ice Caves & Worldstone (`NumMon`: Normal `3` → NM/Hell `3–4`)

| Expedition Leg / Zone (`Id`) | Density Role (`N / NM / H`) | Curated Monsters (`monstats.txt` Id) | Archetype | Damage EType | Resists | Vulnerability |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Leg 1: Bloody Foothills (`110`) *(Act 5 Breather — `NumMon = 2`)* ** | Breather (`0.40 / 0.45 / 0.55`) | `minion1`<br>`deathmauler1` | Swarmer<br>Ranged | Phys<br>Phys | Cold<br>Physical | Poison<br>Poison |
| **Frigid Highlands (`111`)** | Siege Front (`0.50 / 0.60 / 0.65`) | `minion1`<br>`imp1`<br>`siegebeast2` | Swarmer<br>Caster<br>Brute | Phys<br>Fire<br>Phys+Stun | Cold<br>Fire<br>Physical | Poison<br>Cold<br>Magic |
| **Arreat Plateau (`112`)** | Highland Siege (`0.50 / 0.60 / 0.65`) | `minion2`<br>`siegebeast2`<br>`overseer2` | Swarmer<br>Brute<br>Caster | Phys<br>Phys+Stun<br>Phys+Whip | Cold<br>Physical<br>Fire | Poison<br>Magic<br>Cold |
| **Leg 2: Crystalline Passage (`113`) & Frozen River (`114`)** | Ice Cave (`0.55 / 0.65 / 0.70`) | `reanimatedhorde1`<br>`frozenhorror1`<br>`succubus3`<br>`bloodlord1` *(NM/H)* | Swarmer<br>Brute/Caster<br>Ranged<br>Brute | Phys+Charge<br>Cold<br>Phys+Curse<br>Phys+Frenzy | Cold<br>Cold<br>—<br>Physical | Fire<br>Fire<br>Physical<br>Poison |
| **Glacial Trail (`115`), Tundra (`117`), & Ancients' Way (`118`)** | Ice Caves (`0.55 / 0.65 / 0.70`) | `snowyeti3`<br>`frozenhorror3`<br>`deathmauler3`<br>`succubus6` *(NM/H)* | Brute<br>Brute/Caster<br>Ranged<br>Ranged | Phys<br>Cold<br>Phys<br>Phys+Curse | Cold<br>Cold<br>Physical<br>— | Poison<br>Fire<br>Poison<br>Physical |
| **Leg 3: Halls of Anguish / Pain / Vaught (`122–124`)** | Nihlathak Vault (`0.55 / 0.65 / 0.75`) | `reanimatedhorde4`<br>`bloodlord2`<br>`putriddefiler2`<br>`succubus4` *(NM/H)* | Swarmer<br>Brute<br>Caster<br>Ranged | Phys+Charge<br>Phys+Frenzy<br>Pois<br>Phys+Curse | Cold<br>Physical<br>Poison<br>— | Fire<br>Poison<br>Fire<br>Physical |
| **Leg 4: Worldstone Keep (`128–130`)** | Arcane Finale (`0.60 / 0.70 / 0.75`) | `reanimatedhorde5`<br>`bloodlord5`<br>`succubuswitch2`<br>`putriddefiler4` *(NM/H)* | Swarmer<br>Brute<br>Caster<br>Caster | Phys+Charge<br>Phys+Frenzy<br>Phys+Curse<br>Pois | Magic *(WSK)*<br>Physical<br>Magic *(WSK)*<br>Poison | Fire<br>Poison<br>Physical<br>Fire |
| **Throne of Destruction (`131`)** | Climax Arena (`0.60 / 0.70 / 0.75`) | `bloodlord5`<br>`succubuswitch3`<br>`willowisp4` *(NM/H)* | Brute<br>Caster<br>Caster | Phys+Frenzy<br>Phys+Curse<br>Light | Physical<br>Magic *(WSK)*<br>Lightning | Poison<br>Physical<br>Physical |

---

## 7. Curated Bespoke Unique Captains, Resistance Guardrails & Compact Nameplates (`v1.1.0`)

*(Scope boundary: In **`v1.1.0`**, existing static **Super Uniques stay as-is** — they get their co-op `clc6` scaling pass in `v1.2.0` [`COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md). In `v1.1.0`, we eliminate random Champion/Unique affix roulette and build curated bespoke Unique Captains directly into the 5-Act levels matrix.)*

### A. Replacing Random Champion & Unique Packs with Bespoke Captains (`monstats.txt` + `monprop.txt` + `levels.txt`)
- **Eliminate Random Champion/Unique Roulette:** Set `MonUMin = MonUMax = 0` across `levels.txt` (removing random Champion packs and blind `monumod.txt` affix roulette).
- **Zero `.ds1` Editing Required:** Pre-allocate fixed Captain `monstats.txt` slots (`boss = 1` gold nameplate, `MinGrp = MaxGrp = 1`, `minion1 = <zone_mob>`, `PartyMin/Max = 3–5`, `Rarity = 1`, Elite-grade `TreasureClass` + `4–5×` XP) so `hcIdx` row indices never shift (100% save-compatible and ready for Campaign-Seeded `world_seed` swapping).
- **Pure `.txt` First (Deferring HD Model Scale & Custom FX to `v1.2.0`):** In `v1.1.0`, each Captain is defined purely in `.txt` (`monstats.txt` + `monprop.txt` + `levels.txt`) so we can lock in how bespoke Captain resistances, auras, and affixes pair with our 5-Act diegetic biomes. Visual `+20%` 3D model scaling (`TransformComponent` JSONs) and bespoke projectile velocity/range upgrades move cleanly into `v1.2.0` ([`COOP_ENCOUNTERS.md`](file:///home/grant/games/d2r/docs/plans/COOP_ENCOUNTERS.md)).
- **Counter-Element Climax Captains (Clamped `<= 99%`):** Trash mobs follow the biome's diegetic affinities, while Zone Climax Captains can deliberately carry **distinct counter-elements** to force mid-level stance swaps, hybrid skill pivots, or co-op role handoffs — with all `ResFi/Co/Lt/Po/Ma/Dm` explicitly clamped **`<= 99%`** (shifting a vulnerability down whenever a counter-resistance rises).
- **Cloned Monster-Only Aura Rows (`skills.txt`):** Because Castalia's Paladin `Conviction` scales off `Resist Fire/Cold/Lightning` hard points (`0` on monsters) and all Paladin auras scale by Aura Mana Devotion (`clc6`), monster-held auras (`monprop.txt` `aura`) use dedicated monster-only clones (`MonMight`, `MonConcentration`, `MonFanaticism`, `MonHolyFreeze`, `MonHolyFire`, `MonHolyShock`, `MonConviction` tuned to `-25% / -35% / -50%` Res instead of vanilla's `-125%`).

### B. 4-Stage Sawtooth Affix Tiers × Progressive Difficulty Escalation (`Normal < Nightmare < Hell`)
Normal intentionally holds back both Captain density and affix count so Nightmare and Hell feel like genuine mechanical escalations (not just higher HP):

| Sawtooth Stage | Normal *(Learn Biomes)* | Nightmare *(Tactical Escalation)* | Hell *(Full Crucible)* |
| :--- | :--- | :--- | :--- |
| **Stage 1 (Act Opener)** | **0–1** Captain · **1 mod** *(mild: `Spectral Hit`, `Cold Enchanted`, `MonBlessedAim`, `MonHolyFire`)* | **1** Captain · **1–2 mods** | **1** Captain · **2 mods** |
| **Stage 2 (Mid-Act)** | **0–1** Captain *(skip if zone already has a Super Unique)* · **1 mod** *(or 1 + mild flavor)* | **1** Captain · **2 mods** *(unlocks `MonMight`, `MonHolyShock`, `Multiple Shots`, `Mana Burn`)* | **1–2** Captains · **2–3 mods** |
| **Stage 3 (Late Required Climax)** | **1** Captain per ~2 floors · **2 mods max** *(no `MonFanaticism` / `MonConviction` in Normal required zones)* | **1** Captain/floor · **2–3 mods** *(unlocks `MonHolyFreeze` & `MonFanaticism`)* | **1** Captain/floor · **3 mods** *(counter-element shifts clamped `<= 99%`, `MonFanaticism` / `MonConviction`)* |
| **Stage 4 (Optional Side Dungeons Only)** | **1** Captain in final vault · **2 mods** *(taste of `MonMight` / `MonHolyFreeze`; no 3-mod apex combos)* | **1–2** Captains · **3 mods** *(unlocks `MonConviction` & first apex pairings)* | **1–2** Captains · **3-mod Apex Pairings** *(`Extra Fast + Fanaticism`, `Fast + Strong + Cursed`, `MonConviction + LE/FE`, `Stone Skin + Teleport`, `Mana Burn + Fast + Multishot`)* |

*(Future Stage 2 Launcher hook: **Campaign-Seeded Determinism (`world_seed`)** will roll each zone's Captain package from these Stage 1–4 pools once per campaign — deterministic within a campaign so scouting & counter-building matter, fresh between campaigns.)*

### C. Physical & Magic Resistance Strip Ceiling (Anti-Cure-All Guardrail)
- **`0%` Magic Resistance Strip Everywhere:** Remove `magicresist` strip from Barbarian `War Cry` (`0%` across all classes).
- **Mutually Exclusive Physical-Vulnerability Curse Slot (`curse = 1` in `states.txt`):**
  - Set `curse = 1` on `bar_warcry_debuff` so **Barbarian `War Cry`**, **Necromancer `Amplify Damage`**, and **Necromancer `Decrepify`** are mutually exclusive:
    - **Necromancer `Amplify Damage`:** caps at **`-33%`** `damageresist`
    - **Barbarian `War Cry`:** caps at **`-25%`** `damageresist` (`0%` `magicresist`)
    - **Necromancer `Decrepify`:** caps at **`-17%`** (`16.67%`) `damageresist`
- **Stackable Secondary Co-Op Debuff:**
  - **Sorceress Fire Burn (`Meteor` / `Inferno` / `Hydra` / `Enchant`, `curse = ""`):** caps at **`-10%`** `damageresist` → **maximum possible co-op Physical strip = `-43%`** (`Amp` + `Fire Burn`).
- **Heavy Brute HP Verification:** Existing `99%` Phys Res Heavy Brutes (`725%–1,592%` Hell HP, `856.5%` median = `3.5×` baseline) maintain **`~7.9×`–`13×` effective physical HP** even under `-25%` to `-43%` strip — no HP buff needed.

### D. Incorporeal Spirits Exception (`wraith1..9` — True Diegetic Physical Immunity)
- Set `wraith1..9` to **`ResDm = 150%`** across **Normal, Nightmare, and Hell** (the sole intentional `>= 100%` immunity exception in `test_monster_invariants.py`):
  - D2R natively displays **"Immune to Physical"** under their nameplate from Act 1 Normal onward — **suppress Castalia's custom `Res: Phys++` tag on `wraith1..9`** so the UI never shows duplicate Physical resistance text.
  - Unbreakable even by peak `-43%` co-op strip (`-8%` at 1/5 immunity penalty); low `200%` raw HP ensures any elemental skill, magic attack, Alchemical Grenade, or Chipped-Gem-socketed swap weapon melts them cleanly.

### E. Compact Monster Nameplate Format (`DescStr` & Elite Readability)
- **Standardized Compact Format:** Shorten `Vulnerable: X | Resists: Y` to **`Weak: <Elem>[++] | Res: <Elem>[++][, <Elem2>]`** using ASCII-safe 4-letter color-coded element names (`Fire` red, `Cold` blue, `Ltng` yellow, `Pois` green, `Mag` orange, `Phys` white) — e.g. `Weak: Cold | Res: Fire++, Phys | Resurrects` — leaving clean horizontal room for 2-resistance monsters and Captain traits.
- **Bespoke Curated Captains (`boss = 1` + `monprop.txt`):** Display `DescStr` natively under their gold boss bar (combining seeded traits + `Weak:` / `Res:`).
- **Future Polish:** Once consolidated on D2RLoader ABI 5 / `WidgetService`, an optional client-only HUD plugin can read live unit resistance stats directly to render unified `Weak:` / `Res:` nameplates across every monster class (including Super Uniques and live curse/debuff shifts).
