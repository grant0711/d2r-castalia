# Castalia v1.2.0 — Unique Archetype Director & Boss Parity Design

> **Core Concept:** Establish one unified, readable difficulty and identity axis across **Random Uniques → SuperUniques → Act Bosses**. Every Random Unique rolls **1 of 10 canonical semantic archetypes** (zero visual aura clutter, zero 5-keyword affix walls), displayed via one clean title + short HUD cue. SuperUniques express exaggerated or dual-archetype signatures on the same grammar, and Act Bosses sit at the apex with full multi-skill kits and Co-Op scaling.

---

## 1. Universal Elemental Laws (Aligned With Gems & Sorceress Stances)

Every elemental archetype obeys the **exact same Law of Elements** players already learn from Castalia's Horadric Cube Gems and Sorceress Stances:

| Element | Gem / Stance | Universal Bust (Counterplay) |
| :--- | :--- | :--- |
| **Fire** | Ruby / Conflagration | **Raw Flesh** — Weak to Physical (`damageresist (36) -35%`) |
| **Cold** | Sapphire / Cryostasis | **Stilling Frost** — Slower Move & Attack Speed (`velocitypercent (67) -15%`, `attackrate (68) -15%`), plus `+35%` Physical DR |
| **Lightning** | Topaz / Overcharge | **Exposed Guard** — Lower Defense (`item_armor_percent (16) -35%`), plus `+20%` Move & Attack Speed |
| **Poison** | Emerald / Venom's Tithe | **Venom's Tithe** — Lower Max Life (`item_maxhp_percent (76) -20%`) |

*(All monster resistance shifts strictly obey Castalia's **`±35%` / `±70%`** grid on top of the `10% / 20% / 30%` N/NM/H baseline, capped at **`99%`** — preserving Castalia's zero-accidental-immunity contract, except Incorporeal Wraiths' hardcoded `150%` Physical Immunity.)*

---

## 2. The 10 Canonical Unique Archetypes (`itemstatcost.txt`, `N / NM / H` Scaling)

Values listed as `N / NM / H` scale progressively across **Normal / Nightmare / Hell** (replacing vanilla's 1 / 2 / 3 random `monumod` affix count with deterministic difficulty scaling).

### A. Elemental Archetypes (4)

#### 1. Cinderborn *(Fire)*
- **HUD Label:** `Cinderborn`
- **Boons:**
  - `fireresist (39)`: **`+35%`** *(cap 99%)*
  - `firemindam (48)` / `firemaxdam (49)`: `mlvl`-scaled fire damage (`1.0× / 1.4× / 1.8×` across N/NM/H)
  - `passive_fire_mastery (329)`: **`+25% / +40% / +60%`** *(empowers native Fire spells)*
- **Bust (Fire Law):**
  - `damageresist (36)`: **`-35%`**

#### 2. Frostbound *(Cold)*
- **HUD Label:** `Frostbound`
- **Boons:**
  - `coldresist (43)`: **`+35%`** *(cap 99%)*
  - `damageresist (36)`: **`+35%`** *(cap 99%; strict ±35% grid, matches Cryostasis physical durability)*
  - `coldmindam (54)` / `coldmaxdam (55)`: `mlvl`-scaled cold damage (`1.0× / 1.4× / 1.8×` across N/NM/H)
  - `coldlength (56)`: **`+75` frames (3.0s)** chill duration
  - `passive_cold_mastery (331)`: **`+25% / +40% / +60%`** *(empowers native Cold spells)*
- **Bust (Cold Law):**
  - `velocitypercent (67)`: **`-15%`**
  - `attackrate (68)`: **`-15%`**

#### 3. Stormcaller *(Lightning)*
- **HUD Label:** `Stormcaller`
- **Boons:**
  - `lightresist (41)`: **`+35%`** *(cap 99%)*
  - `velocitypercent (67)`: **`+15% / +20% / +25%`** *(matches Overcharge speed surge)*
  - `attackrate (68)`: **`+15% / +20% / +25%`** *(matches Overcharge speed surge)*
  - `lightmindam (50)` / `lightmaxdam (51)`: high-variance `mlvl`-scaled lightning damage (`1.0× / 1.4× / 1.9×`)
  - `passive_ltng_mastery (330)`: **`+25% / +40% / +60%`** *(empowers native Lightning spells)*
- **Bust (Lightning Law):**
  - `item_armor_percent (16)`: **`-35%`**

#### 4. Blighted *(Poison)*
- **HUD Label:** `Blighted`
- **Boons:**
  - `poisonresist (45)`: **`+35%`** *(cap 99%)*
  - `poisonmindam (57)` / `poisonmaxdam (58)`: `mlvl`-scaled poison damage (`1.0× / 1.5× / 2.0×`)
  - `poisonlength (59)`: **`+125` frames (5.0s)** poison duration
  - `passive_pois_mastery (332)`: **`+25% / +40% / +60%`** *(empowers native Poison spells)*
- **Bust (Poison Law):**
  - `item_maxhp_percent (76)`: **`-20%`** *(applied on spawn so bar starts full at 80% HP)*

---

### B. Physical & Arcane Archetypes (3)

#### 5. Juggernaut *(Heavy Physical)*
- **HUD Label:** `Juggernaut`
- **Boons:**
  - `damageresist (36)`: **`+35%`** *(cap 99%; aligns with Castalia's ±35% resistance grid)*
  - `item_armor_percent (16)`: **`+100%`**
  - `damagepercent (25)`: **`+90% / +130% / +175%`** *(`1.9× / 2.3× / 2.75×` physical damage — hits hard like a true Juggernaut without vanilla's 4.5×–9.0× Extra Strong + Fanaticism + Cursed one-shots)*
  - `item_crushingblow (136)`: **`10% / 15% / 25%`**
  - `item_fastergethitrate (99)`: **`+50%`**
- **Bust:**
  - `velocitypercent (67)`: **`-15%`** *(slow, telegraphed, kiteable)*

#### 6. Ravager *(Fast Physical + Amplify Damage)*
- **HUD Label:** `Ravager`
- **Boons:**
  - `velocitypercent (67)`: **`+25% / +35% / +40%`**
  - `attackrate (68)`: **`+20% / +30% / +35%`**
  - `other_animrate (69)`: **`+15% / +20% / +25%`**
  - `damagepercent (25)`: **`+25% / +40% / +60%`**
  - `item_tohit_percent (119)`: **`+40% / +50% / +65%`**
  - `item_openwounds (135)`: **`+25%`**
  - `item_skillonhit (198)`: **`25% / 35% / 45%` Chance to Cast Lvl 1 `Amplify Damage` (`66`) on melee hit** *(layer `(66 << 6) | 1` — Castalia's `-33%` Phys Res for 8.0s; blocked hits do not proc it)*
- **Bust:**
  - `item_armor_percent (16)`: **`-25%`** *(aggressive hunter, softer guard)*
  - `item_fastergethitrate (99)`: **`-50%`** *(staggers easily when struck)*

#### 7. Hexweaver *(Arcane / Caster + Lower Resist Curse)*
- **HUD Label:** `Hexweaver`
- **Boons:**
  - `magicresist (37)`: **`+35%`** *(cap 99%)*
  - `item_fastercastrate (105)`: **`+25% / +35% / +50%`**
  - `magicmindam (52)` / `magicmaxdam (53)`: `mlvl`-scaled magic damage (`1.0× / 1.4× / 1.8×`)
  - `passive_mag_mastery (357)`: **`+25% / +40% / +60%`**
  - `manadrainmindam (62)`: calibrated light mana siphon
  - `item_skillonhit (198)`: **`25% / 35% / 45%` Chance to Cast monster-only `MonLowerResist`** on melee or missile hit *(cloned dedicated monster curse row: `-20% / -25% / -35%` Fire/Cold/Lightning/Poison/Magic Resist on players for `8.0s` via `aurastat1..5`; fires on both `domeleedamage` and `domissiledamage`, blocked hits do not proc it)*
- **Bust:**
  - `damageresist (36)`: **`-35%`** *(fragile to steel)*

---

### C. Behavioral / Tactical Archetypes (3)

#### 8. Blooddrinker *(Vampiric)*
- **HUD Label:** `Blooddrinker`
- **Boons:**
  - `lifedrainmindam (60)`: **`12% / 15% / 20%`** *(or C++ `CombatService` heal-on-unblocked-hit capped per hit to prevent infinite stalls)*
  - `damagepercent (25)`: **`+40% / +65% / +95%`** *(harder unblocked hits make life steal genuinely threatening)*
  - `item_openwounds (135)`: **`+25% / +35% / +50%`**
  - `item_tohit_percent (119)`: **`+35% / +50% / +65%`**
- **Counterplay:** Rewards high Block, Defense, Stun, or kiting; unblocked hits sustain the monster.

#### 9. Spellbreaker *(Anti-Caster)*
- **HUD Label:** `Spellbreaker`
- **Boons:**
  - `fireresist (39)`, `lightresist (41)`, `coldresist (43)`, `poisonresist (45)`, `magicresist (37)`: **`+35%`** *(all capped at 99%)*
  - `magic_damage_reduction (35)`: `mlvl`-scaled flat MDR
  - `damagepercent (25)`: **`+15% / +25% / +35%`** *(so it isn't a harmless punching bag)*
- **Bust:**
  - `damageresist (36)`: **`-35%`** *(flips party roles — casters support/CC while physical fighters melt it)*

#### 10. Berserker *(Execute Enrage)*
- **HUD Label:** `Berserker`
- **Above 40% HP:**
  - `damagepercent (25)`: **`+20% / +25% / +30%`**
- **Below 40% HP** *(live `hitpoints (6)` / `maxhp (7)` check in `OnCastaliaStatRule`)*:
  - `damagepercent (25)`: **`+90% / +130% / +180%`** *(terrifying execute race)*
  - `velocitypercent (67)`: **`+30% / +40% / +45%`**
  - `attackrate (68)`: **`+35% / +45% / +55%`**
  - `item_tohit_percent (119)`: **`+50%`**
  - `damageresist (36)`: **`-35%`** *(reckless glass-cannon execute race)*

#### 11. Marksman *(Ranged / Missile Volley)*
- **HUD Label:** `Marksman`
- **Boons:**
  - Native **3-missile fan spread** (`monumod 29` injected into `anEnchants`; works on all `MissA1`/`MissA2` archers, slingers, quill rats, blowdarts, skeleton mages, and `Skill1` missile casters)
  - `damagepercent (25)`: **`+15% / +25% / +35%`** *(kept modest so overlapping volleys don't one-shot)*
  - `attackrate (68)` & `item_fastercastrate (105)`: **`+15% / +20% / +25%`**
  - `item_tohit_percent (119)`: **`+35% / +50% / +65%`**
- **Bust (Glass Sniper — rewards gap-closing):**
  - `damageresist (36)`: **`-35%`** *(strict `±35%` grid)*
  - `item_armor_percent (16)`: **`-25%`**

---

## 3. Permitted Unique Archetypes by Monster Family (All 64 Spawnable `umon` Families)

Random Uniques roll deterministically from `seed` strictly within their monster family's diegetic pool below (202 spawnable `umon` IDs across 64 families; `ancientbarb1..3` are SuperUniques only). Abbreviations: **Cin**=Cinderborn, **Fro**=Frostbound, **Sto**=Stormcaller, **Bli**=Blighted, **Jug**=Juggernaut, **Rav**=Ravager, **Hex**=Hexweaver, **Bld**=Blooddrinker, **Spb**=Spellbreaker, **Ber**=Berserker.

### A. Casters & Ranged (19 Families)

| Monster Family (`BaseId`) | Spawnable IDs | Native Affinity / Role | Permitted Archetypes |
| :--- | :--- | :--- | :--- |
| `skmage_fire1` | `skmage_fire2..4` | Fire Caster (`+Fi`, `-Ph`) | `Cinderborn`, `Hexweaver`, `Spellbreaker` |
| `skmage_ltng1` | `skmage_ltng3..5` | Ltng Caster (`+Li`, `-Ph`) | `Stormcaller`, `Hexweaver`, `Spellbreaker` |
| `skmage_pois1` | `skmage_pois4..5` | Pois Caster (`+Po`, `-Ph`) | `Blighted`, `Hexweaver`, `Spellbreaker` |
| `fallenshaman1` | `fallenshaman1, 2, 4` | Fire Shaman (`+Fi`) | `Cinderborn`, `Hexweaver`, `Spellbreaker` |
| `fetishshaman1` | `fetishshaman3` | Fire Shaman (`+Fi`, `-Co`) | `Cinderborn`, `Hexweaver`, `Spellbreaker` |
| `imp1` | `imp1, 2, 4, 6, 8` | Fire Teleport Skirmisher | `Cinderborn`, `Ravager`, `Hexweaver` |
| `vampire1` | `vampire1..6` | Fire/Arcane Caster (`-Ma`) | `Cinderborn`, `Hexweaver`, `Blooddrinker`, `Spellbreaker` |
| `willowisp1` | `willowisp1..4` | Ltng Spirit (`+Li`, `+Ph`) | `Stormcaller`, `Hexweaver`, `Spellbreaker` |
| `cantor1` | `cantor2..3` | Cold/Ltng Priest (`+Ma`, `-Li`) | `Frostbound`, `Stormcaller`, `Hexweaver`, `Spellbreaker` |
| `unraveler1` | `unraveler1..4` | Unholy/Magic Necromancer (`+Ma`) | `Blighted`, `Hexweaver`, `Spellbreaker`, `Blooddrinker` |
| `doomknight3` | `doomknight3, dkmag3` | Oblivion Knight (`+Co`, `-Ph`) | `Frostbound`, `Hexweaver`, `Spellbreaker` |
| `succubus1` | `succubus2..6, 8` | Blood Star / Curse Flier (`-Ph`) | `Hexweaver`, `Blooddrinker`, `Cinderborn`, `Ravager` |
| `succubuswitch1` | `succubuswitch2, 3, 9` | Stygian Fury (`+Ma`, `-Ph`) | `Hexweaver`, `Blooddrinker`, `Spellbreaker`, `Cinderborn` |
| `fingermage1` | `fingermage2..3` | Mana-Drain Spirit (`+Ph`, `-Ma`) | `Hexweaver`, `Stormcaller`, `Frostbound` |
| `cr_archer1` | `cr_archer1, 6, 7, 8` | Rogue Archer (Neutral) | `Cinderborn`, `Frostbound`, `Stormcaller`, `Ravager`, `Blooddrinker`, `Berserker`, `Spellbreaker` |
| `sk_archer1` | `sk_archer1, 3, 4, 5` | Skeleton Archer (`+Po`, `-Ph`) | `Blighted`, `Frostbound`, `Cinderborn`, `Ravager` |
| `slinger1` | `slinger2, 4` | Javelin Slinger (`+Fi`, `-Co`) | `Cinderborn`, `Ravager`, `Berserker`, `Spellbreaker` |
| `slinger5` | `slinger5, 6` | Cat Slinger (`+Fi`, `-Co`) | `Cinderborn`, `Ravager`, `Berserker`, `Spellbreaker` |
| `fetishblow1` | `fetishblow3` | Blowdart Fetish (Neutral) | `Blighted`, `Ravager`, `Cinderborn` |

### B. Heavy Brutes, Hulks & Siege (9 Families)

| Monster Family (`BaseId`) | Spawnable IDs | Native Affinity / Role | Permitted Archetypes |
| :--- | :--- | :--- | :--- |
| `brute2` | `brute1, 2, 4, 5, 6` | Yeti / Brute (`+Ph`) | `Juggernaut`, `Berserker`, `Blooddrinker`, `Spellbreaker` |
| `snowyeti1` | `snowyeti1..3` | Snow Yeti (`+Co`, `-Fi`) | `Frostbound`, `Juggernaut`, `Berserker`, `Spellbreaker` |
| `blunderbore1` | `blunderbore1..4` | Blunderbore / Urdar (`+Ph`) | `Juggernaut`, `Berserker`, `Spellbreaker`, `Blooddrinker` |
| `thornhulk1` | `thornhulk2..3` | Frenzy Hulk (`+Ph`, `-Li`) | `Juggernaut`, `Berserker`, `Ravager`, `Blooddrinker` |
| `bloodlord1` | `bloodlord1..7` | Frenzy Blood Lord (`+Ph`, `-Ma`) | `Juggernaut`, `Berserker`, `Blooddrinker`, `Ravager`, `Cinderborn` |
| `frozenhorror1` | `frozenhorror1..3` | Arctic Horror (`+Co`, `-Fi`) | `Frostbound`, `Juggernaut`, `Spellbreaker` |
| `megademon1` | `megademon3, 6` | Venom Lord (`+Fi`, `-Co`) | `Cinderborn`, `Juggernaut`, `Berserker`, `Blooddrinker` |
| `siegebeast1` | `siegebeast2` | Siege Beast (`+Ph`, `-Ma`) | `Juggernaut`, `Berserker`, `Spellbreaker` |
| `regurgitator1` | `regurgitator1` | Corpse Spitter (Neutral) | `Blighted`, `Juggernaut`, `Blooddrinker`, `Berserker` |

### C. Infantry, Knights & Frontline Fighters (18 Families)

| Monster Family (`BaseId`) | Spawnable IDs | Native Affinity / Role | Permitted Archetypes |
| :--- | :--- | :--- | :--- |
| `zombie1` | `zombie1, 2, 3, 5` | Zombie (`+Po`, `-Fi`) | `Blighted`, `Juggernaut`, `Blooddrinker` |
| `mummy1` | `mummy1, 2, 4, 6` | Mummy (`+Po`, `-Fi`) | `Blighted`, `Juggernaut`, `Frostbound` |
| `skeleton1` | `skeleton1, 4, 5, 6` | Skeleton (`+Po`, `-Ph`) | `Blighted`, `Ravager`, `Berserker`, `Frostbound` |
| `reanimatedhorde1` | `reanimatedhorde1, 3..6` | Charging Undead (`+Co`, `-Fi`) | `Frostbound`, `Ravager`, `Berserker`, `Juggernaut` |
| `goatman1` | `goatman1..5` | Goatman (Neutral) | `Juggernaut`, `Ravager`, `Berserker`, `Blooddrinker`, `Spellbreaker` |
| `corruptrogue1` | `corruptrogue1..6` | Corrupt Rogue (Neutral) | `Ravager`, `Blooddrinker`, `Cinderborn`, `Frostbound`, `Spellbreaker` |
| `cr_lancer1` | `cr_lancer8` | Corrupt Lancer (Neutral) | `Ravager`, `Stormcaller`, `Spellbreaker`, `Berserker` |
| `sandraider1` | `sandraider1..5` | Sand Raider (Neutral + Fire Hit) | `Cinderborn`, `Ravager`, `Berserker`, `Blooddrinker` |
| `pantherwoman1` | `pantherwoman1..2` | Saber Cat (`+Fi`, `-Co`) | `Cinderborn`, `Ravager`, `Berserker`, `Blooddrinker` |
| `clawviper1` | `clawviper2, 3, 5` | Charging Viper (`+Co`) | `Frostbound`, `Ravager`, `Stormcaller`, `Berserker` |
| `zealot1` | `zealot1..3` | Zakarum Zealot (`+Ma`, `-Li`) | `Spellbreaker`, `Juggernaut`, `Ravager`, `Berserker` |
| `doomknight1` | `doomknight1` | Doom Knight (`+Fi`, `-Ma`) | `Cinderborn`, `Juggernaut`, `Berserker`, `Spellbreaker` |
| `doomknight2` | `doomknight2` | Abyss Knight (`+Li`, `-Co`) | `Stormcaller`, `Hexweaver`, `Spellbreaker`, `Juggernaut` |
| `overseer1` | `overseer2, 4, 5, 6` | Overseer (`+Fi`) | `Cinderborn`, `Juggernaut`, `Berserker`, `Spellbreaker` |
| `minion1` | `minion1..2` | Enslaved (`+Co`, `-Po`) | `Frostbound`, `Ravager`, `Berserker` |
| `deathmauler1` | `deathmauler1, 3` | Death Mauler (`-Po`) | `Juggernaut`, `Ravager`, `Berserker`, `Blooddrinker` |
| `bighead1` | `bighead1, 5` | Tainted (`+Li`, `-Co`) | `Stormcaller`, `Hexweaver`, `Berserker`, `Spellbreaker` |
| `vilemother1` | `vilemother1, 3` | Flesh Spawner (Neutral) | `Blighted`, `Blooddrinker`, `Juggernaut` |

### D. Swarmers, Beasts, Bugs & Spirits (17 Families)

| Monster Family (`BaseId`) | Spawnable IDs | Native Affinity / Role | Permitted Archetypes |
| :--- | :--- | :--- | :--- |
| `fallen1` | `fallen1, 3, 6` | Fallen / Carver (Neutral) | `Ravager`, `Cinderborn`, `Stormcaller`, `Berserker` |
| `quillrat1` | `quillrat1..2` | Quill Rat (Neutral) | `Ravager`, `Blighted`, `Cinderborn` |
| `foulcrow1` | `foulcrow1..2` | Foul Crow (Neutral) | `Ravager`, `Blooddrinker`, `Stormcaller` |
| `vulture1` | `vulture2..4` | Vulture Demon (Neutral) | `Ravager`, `Blooddrinker`, `Blighted` |
| `batdemon1` | `batdemon1, 2, 3, 6` | Gloombat (`+Li`/`-Li`, `-Ph`) | `Stormcaller`, `Blooddrinker`, `Ravager`, `Frostbound` |
| `baboon1` | `baboon3..4` | Dune Beast (Neutral) | `Ravager`, `Berserker`, `Blooddrinker` |
| `sandleaper1` | `sandleaper1..3` | Sand Leaper (Neutral) | `Ravager`, `Berserker`, `Cinderborn` |
| `scarab1` | `scarab2..6, 8` | Lightning Scarab (`+Li`, `-Co`) | `Stormcaller`, `Juggernaut`, `Spellbreaker`, `Ravager` |
| `sandmaggot1` | `sandmaggot1, 2, 7` | Sand Maggot (`+Po`) | `Blighted`, `Juggernaut`, `Frostbound` |
| `arach1` | `arach2..7` | Giant Spider (`+Fi` or `+Po`) | `Blighted`, `Cinderborn`, `Ravager`, `Blooddrinker` |
| `fetish1` | `fetish3` | Flayer (Neutral) | `Ravager`, `Berserker`, `Cinderborn`, `Blighted` |
| `bonefetish1` | `bonefetish3, 5, 6, 7` | Undead Stygian Doll (`+Po`, `-Ph`) | `Blighted`, `Ravager`, `Berserker` |
| `frogdemon1` | `frogdemon1` | Swamp Dweller (`+Po`, `-Li`) | `Blighted`, `Ravager`, `Blooddrinker` |
| `mosquito1` | `mosquito1..4` | Giant Mosquito (`-Li`, `-Ph`) | `Blooddrinker`, `Blighted`, `Ravager` |
| `putriddefiler1` | `putriddefiler1..4` | Putrid Defiler (`+Po`, `-Fi`) | `Blighted`, `Hexweaver`, `Blooddrinker` |
| `swarm1` | `swarm1, 4, 5` | Incorporeal Swarm (`150% Ph`) | `Blighted`, `Blooddrinker`, `Ravager`, `Stormcaller` |
| `wraith1` | `wraith1, 2, 3, 5` | Incorporeal Wraith (`150% Ph`) | `Hexweaver`, `Frostbound`, `Stormcaller`, `Blooddrinker` |

---

## 4. SuperUnique Dual-Archetype System (Transparent 2-Archetype Stacking)

Every SuperUnique is a **hand-curated pair of 2 Canonical Archetypes** (displayed cleanly as e.g. `Cinderborn · Juggernaut`), stacking both archetypes' stats transparently — zero new mechanics for players to memorize, and emergent dual-archetype interactions!

### Stacking Guardrails (Preventing Degenerate Combos)
To keep double-offensive or double-speed pairings thrilling without recreating vanilla's `9×` one-shot spikes:
- **Combined `damagepercent` cap:** **`+130%` (Normal) / `+180%` (NM) / `+235%` (Hell)** *(e.g. `Juggernaut + Berserker` `<40%` HP caps at `3.35×` instead of `4.55×`, still brutal without instant one-shots)*.
- **Combined `velocitypercent` / `attackrate` cap:** **`+45% / +55% / +60%`** *(keeps `Stormcaller + Ravager` fast and readable without teleport-speed animation glitches)*.
- **Resistance cap:** **`99%`** on all 6 resistances (zero accidental immunities).

### Emergent Dual-Archetype Examples
- **`Cinderborn + Juggernaut`** (*The Smith*, *Hephasto*): Cinderborn's `-15%` Phys DR trims Juggernaut's `+35%` → net `+20%` Phys DR, `+35%` FiRes, heavy Physical + Fire blows, slow stride.
- **`Juggernaut + Berserker`** (*Treehead Woodfist*, *Shenk*, *Lister*): Starts as a slow armored tank (`+35%` Phys DR, `-15%` FRW); below 40% HP, cracks open (`+15%` Phys DR) and surges into a fast, crushing berserker (`+30%` net FRW, `+55%` IAS, `+235%` Hell ED cap).
- **`Stormcaller + Ravager`** (*Fangskin*, *Bartuc*): Blistering speed (`+60%` cap), Lightning + Amplify Damage, AND double-exposed guard (`-60%` Def, `-50%` FHR) — a glass-cannon assassin that staggers when you counter-hit.
- **`Hexweaver + Spellbreaker`** (*Lord De Seis*, *Nihlathak*): Wards all magic/elements (`+35%` all res, `+70%` MagRes), rapid `MonLowerResist`, and double physical weakness (`-50%` Phys DR).

| Act | SuperUnique | Zone | Dual Archetype Pair |
|---:|---|---|---|
| **A1** | **Corpsefire** | Den of Evil | **Blighted** + **Juggernaut** |
| **A1** | **Bishibosh** | Cold Plains | **Cinderborn** + **Hexweaver** |
| **A1** | **Blood Raven** | Burial Grounds | **Ravager** + **Hexweaver** |
| **A1** | **Bonebreak** | Crypt | **Juggernaut** + **Blighted** |
| **A1** | **Coldcrow** | Cave 1 | **Frostbound** + **Ravager** |
| **A1** | **Rakanishu** | Stony Field | **Stormcaller** + **Berserker** |
| **A1** | **Treehead Woodfist** | Dark Wood | **Juggernaut** + **Berserker** |
| **A1** | **Griswold** | Tristram | **Juggernaut** + **Blooddrinker** |
| **A1** | **The Countess** | Tower Cellar 5 | **Cinderborn** + **Blooddrinker** |
| **A1** | **Pitspawn Fouldog** | Jail 2 | **Frostbound** + **Ravager** |
| **A1** | **The Smith** | Barracks | **Juggernaut** + **Cinderborn** |
| **A1** | **Boneash** | Cathedral | **Blighted** + **Frostbound** |
| **A2** | **Radament** | Sewers 3 | **Blighted** + **Hexweaver** |
| **A2** | **Creeping Feature** | Stony Tomb 2 | **Frostbound** + **Juggernaut** |
| **A2** | **Bloodwitch the Wild** | Halls of the Dead 3 | **Ravager** + **Blooddrinker** |
| **A2** | **Beetleburst** | Far Oasis | **Stormcaller** + **Spellbreaker** |
| **A2** | **Coldworm the Burrower** | Maggot Lair 3 | **Blighted** + **Frostbound** |
| **A2** | **Dark Elder** | Lost City | **Ravager** + **Blighted** |
| **A2** | **Fangskin** | Claw Viper Temple 2 | **Stormcaller** + **Ravager** |
| **A2** | **Fire Eye** | Palace Cellar 3 | **Cinderborn** + **Ravager** |
| **A2** | **The Summoner** | Arcane Sanctuary | **Hexweaver** + **Frostbound** |
| **A2** | **Ancient Kaa** | False Tomb | **Stormcaller** + **Hexweaver** |
| **A3** | **Sszark the Burning** | Spider Cavern | **Berserker** + **Blighted** |
| **A3** | **Witch Doctor Endugu** | Flayer Dungeon 3 | **Cinderborn** + **Hexweaver** |
| **A3** | **Stormtree** | Lower Kurast | **Stormcaller** + **Berserker** |
| **A3** | **Battlemaid Sarina** | Ruined Temple | **Ravager** + **Blooddrinker** |
| **A3** | **Icehawk Riftwing** | Sewers 1 | **Frostbound** + **Blooddrinker** |
| **A3** | **Ismail / Geleb / Toorc** | Travincal | **Hexweaver+Ravager** / **Cinderborn+Juggernaut** / **Frostbound+Spellbreaker** |
| **A3** | **Bremm / Wyand / Maffer** | Durance 3 | **Stormcaller+Hexweaver** / **Spellbreaker+Blooddrinker** / **Ravager+Berserker** |
| **A4** | **Izual** | Plains of Despair | **Frostbound** + **Juggernaut** |
| **A4** | **Hephasto the Armorer** | River of Flame | **Juggernaut** + **Cinderborn** |
| **A4** | **Grand Vizier of Chaos** | Chaos Sanctuary | **Cinderborn** + **Hexweaver** |
| **A4** | **Lord De Seis** | Chaos Sanctuary | **Hexweaver** + **Spellbreaker** |
| **A4** | **Infector of Souls** | Chaos Sanctuary | **Cinderborn** + **Ravager** |
| **A5** | **Shenk the Overseer** | Bloody Foothills | **Juggernaut** + **Berserker** |
| **A5** | **Dac Farren** | Bloody Foothills | **Frostbound** + **Cinderborn** |
| **A5** | **Eldritch / Eyeback / Sharptooth** | Frigid Highlands | **Ravager+Cinderborn** / **Berserker+Ravager** / **Blooddrinker+Juggernaut** |
| **A5** | **Thresh Socket** | Arreat Plateau | **Juggernaut** + **Spellbreaker** |
| **A5** | **Bonesaw Breaker** | Glacial Trail | **Ravager** + **Berserker** |
| **A5** | **Frozenstein** | Frozen River | **Frostbound** + **Juggernaut** |
| **A5** | **Snapchip Shatter** | Icy Cellar | **Frostbound** + **Berserker** |
| **A5** | **Pindleskin** | Nihlathak's Temple | **Ravager** + **Cinderborn** |
| **A5** | **Nihlathak** | Halls of Vaught | **Hexweaver** + **Spellbreaker** |
| **A5** | **Talic / Madawc / Korlic** | Arreat Summit | **Juggernaut+Cinderborn** / **Spellbreaker+Stormcaller** / **Berserker+Frostbound** |
| **A5** | **Baal Waves 1–5** | Throne of Destruction | **Cinderborn+Hexweaver** → **Blighted+Hexweaver** → **Stormcaller+Spellbreaker** → **Cinderborn+Ravager** → **Juggernaut+Berserker** |

---

## 5. Act Boss Apex Map (Same Axis + `<40%` HP Phase 2 Scaling `P1 → P8`)

- **Random Uniques (`P1–P8`):** Strictly **1 Archetype** at all player counts for maximum readability; archetype offense/tempo scales smoothly with live player count (`+8–10%` per extra player).
- **SuperUniques (`P1–P8`):** Strictly **2 Archetypes** + linear `P2–P8` cloned skill scaling (no `<40%` enrage unless one of its 2 archetypes is *Berserker*).
- **Act Bosses (`P1–P8`):** **2 Archetypes** + bespoke multi-skill kit + **`<40%` HP Phase 2 Enrage active at ALL player counts (`P1 → P8`)** — starting at a fair, readable Solo `P1` baseline (`clc4 = 1`) and scaling smoothly with each additional player (`clc4 = clc6 = 1..8`).

| Act | Act Boss | Apex Archetype Pair | `<40%` HP Phase 2 Enrage (`P1` Baseline → `P8` Apex) |
|---:|---|---|---|
| **A1** | **Andariel** | **Blighted** + **Ravager** | *Venomous Frenzy* — faster pursuit/attacks + lingering poison ground pools |
| **A2** | **Duriel** | **Frostbound** + **Juggernaut** | *Permafrost Rampage* — wider Holy Freeze + radial Frost Nova on Charge/Smite impact |
| **A3** | **Mephisto** | **Stormcaller** + **Frostbound** | *Hatred's Tempest* — extra PrimeBolt fan, splitting skull sparks, wider Frost Nova |
| **A4** | **Diablo** | **Cinderborn** + **Stormcaller** | *Cataclysm of Terror* — faster pursuit, lingering ember bursts on Firestorm, longer Firewall lanes |
| **A5** | **Baal** | **Hexweaver** + **Spellbreaker** | *Destruction Unbound* — secondary radial Nova sparks, wider Hoarfrost Wedge, heavier Mana Rift/tentacles |

---

## 6. Technical Architecture Notes (`castalia.dll` ABI 5)

1. **Zero-Aura Unique Capture (`EncounterService::decideAura`):**
   - Restrict `monumod.txt` random Unique affix pool to `Aura Enchanted` (ID `30`, blanked display name).
   - `decideAura(unitId, classId, monsterLevel, seed, unit)` fires on **100% of random Unique spawns**, returns **`-1`** (no visible aura!), deterministically rolls an archetype from `seed` + `classId` family pool, and registers `gUniqueArchetypes[unitId] = archetype`.
2. **Live Stat Application (`StatService` `RuleMonsters` + `CombatService`):**
   - `OnCastaliaStatRule` checks `gUniqueArchetypes` (and SuperUnique `classId` / `superuniqueId`) to apply each archetype's exact `itemstatcost.txt` modifiers dynamically — including **Berserker's `<40%` HP check** and **99% resistance cap**!
   - `Blood-Drinker` heal-on-unblocked-hit runs in `CombatService` (capped per hit to avoid unkillable stalls).
3. **Co-Op Sync & Clean HUD Cue (`NetworkService` + `OverlayService` / `WidgetService`):**
   - Host broadcasts `(unitId, archetypeId)` to P2–P8 Joiners over `gCoreNetChan`.
   - When targeting/hovering a Unique, render **1 clean archetype title + 3-word cue** (e.g. `Spellbreaker — Wards Magic · Weak to Steel`) via D2RLoader's HUD, replacing vanilla's 5-keyword wall.
