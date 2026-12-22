# Castalia — Necromancer Rework Plan (Draft)

> **Status:** Core Identity Drafted — Iterating on 30-Skill Layout & Engine Prototypes  
> **Hard Castalia Boundaries:** Zero Runewords, zero item/passive elemental/sunder pierce (`passive_*_pierce` / `item_pierce_*_immunity` banned; **Necromancer-exclusive `Lower Resist` ("Magic Break")** is allowed ONLY as a tight-radius active curse stripping **1 Tier** of bonus Fire/Cold/Ltng/Pois/Mag resistance **capped strictly at Neutral**, mirroring Physical Armor Break), **Lightning-only instant transmission** (no teleporting pets), snapped Armor Break (`Amplify Damage` = 2 Tiers / `Decrepify` = 1 Tier, stopping at Neutral), 6-tier level grid (`1 / 8 / 16 / 24 / 32 / 40`).

---

## 1. Core Mechanical Identity: **Battlefield Puppeteer, Terrain Architect & Corpse Executioner**

The Necromancer is **not** a healer (Druid/Paladin), **not** a frontline tank (Barbarian/Werebear/Paladin), and **not** a selfish weapon-DPS (Amazon). Instead, he owns three distinct tactical domains:

### A. Curses — **Enemy AI Manipulation & Mitigation (Not Resistance Melt)**
With `Lower Resist` eliminated and `Amplify Damage` / `Decrepify` heavily reigned in (modest `-15%` to `-25%` PDR instead of `-100%` / `-50%`), the Necromancer's tactical curses become the centerpiece of Hell co-op control:
- **AI Shutdown & Chaos:** `Dim Vision` (neutralizes Hell Gloams/Archers/Succubi), `Attract` & `Confuse` (turns deadly Extra-Fast/Fanaticism packs against each other), `Terror` (isolates Unique bosses from their packs).
- **Mitigation & Sustain Enablement:** `Weaken` (`-Enemy Damage%`), `Decrepify` (Slow + modest PDR), and `Life Tap` (rewards aggressive melee allies without replacing Druid/Paladin healing).
- **Lvl 40 Capstone (`Death's Command`, reclaiming `Lower Resist` `Id 91`):** Uses `srvdofunc = 155` (**zero teleport**, `calc1 = 0` no CC cleanse — expendable undead!, high `calc2 = 5–8` swarm count) to converge your undead squad onto a priority target and apply flat **`-normal_damage_reduction` / `-magic_damage_reduction`** (amplifying multi-hit Skeleton/Mage/Teeth volleys with zero elemental pierce; cleanly distinct from Druid's `Predator's Mark`).

### B. Poison & Bone — **Terrain Architecture, Magic DPS & Corpse Economy**
- **Battlefield Geometry:** `Bone Wall` & `Bone Prison` physically reshape Expedition corridors and cage deadly elites/bosses.
- **Pure Magic Damage:** `Teeth`, `Bone Spear`, and `Bone Spirit` provide clean Magic DPS that bypasses elemental immunities organically.
- **Corpse & Blight Chain-Reactions:**
  - **`Corpse Explosion` (Tactical Cluster-Finisher, Not a 1-Point Screen Nuke):** Rebalanced via `calc1`/`calc2` scaling with level (`~15%–25%` base HP at Lvl 1 → `~45%–65%` at Lvl 20 instead of flat `70%–120%`), tight radius cap (`6 → 12` half-squares / `3–6` yd, modestly widened by `Grim Harvest` / Fire `Conduction`), **`2.0–3.0s` `localdelay` (`50–75` frames)** to stop FCR chain-spam, and real mana cost (`30 + 3/lvl`).
  - **`Poison Dagger` / `Poison Explosion` / `Poison Nova`:** Spreading blight + Prevent Monster Heal.

### C. Summoning — **Pared-Down Undead Vanguard, Cross-Tree Passives & `Dark Pact`**
To keep co-op screens readable and eliminate vanilla's 8-summon bloat, redundant passives (`Skeleton Mastery`, `Golem Mastery`, `Summon Resist`) are collapsed into **1 unified `Undead Mastery`**, `Revive` is **removed from the skill tree** (remaining an item-charge quirk only), and **2 cross-tree passives** (`Grim Harvest` & `Dark Dominion`) bridge Summoning into Poison & Bone and Curses:
- **Deterministic Tri-Elemental `Conduction` Trio:**
  - **Cold — `Summon Frost Mage` (Lvl 16, `skmage_cold1` blue visual, `max 2–3` elite):** Deterministic Cold caster (`Glacial Spike` + `Frost Nova` dual-spell AI or compound payload); scales with **Cold `Conduction` (`Cryostasis`)** via `Stasis` freeze/chill duration + `Expansion` splash.
  - **Lightning — `Summon Storm Mage` (Lvl 24, `skmage_ltng1` gold/white visual, `max 2–3` elite):** Deterministic Lightning caster (`Chain Lightning` + `Charged Bolt` dual-spell AI or compound payload); scales with **Lightning `Conduction` (`Overcharge`)** via `Arc` extra chains/bolts + range.
    - *Frost & Storm Mages share `pettype = skeletonmage` (`petmax = 2–3` elite cap — few in number, powerful)* so the Necromancer can mix-and-match solo or match a Sorceress teammate's stance.
  - **Fire — `Fire Golem` (Lvl 40, `Id 94`):** `Holy Fire` aura + summon explosion; scales with **Fire `Conduction` (`Conflagration`)** via `Expansion` aura radius + `Arc` faster pulse tempo.
  - *(Note: `target0`, `target1`, and `item_slash_damage_percent` are passed onto the summoned Mages and Fire Golem via `passivestat`s so their own spells/auras inherit `Conduction`.)*
- **2 Cross-Tree Passives:**
  - **`Grim Harvest` (Lvl 16):** Scales `Corpse Explosion` / `Poison Explosion` radius, `Bone Wall` / `Bone Prison` HP & duration, and Summon `% PDR` / `FHR`.
  - **`Dark Dominion` (Lvl 32):** Scales ALL Curse durations & radii and amplifies Elite Mage + Bone/Poison spell damage.
- **Diegetic `Iron Golem` Forging (Lvl 32, `Id 90`, No `thorns` / No `fade`, Baseline `threat = 10`):**
  - Solid gleaming metal construct (vanilla `thorns` and `fade` transparency removed) with baseline **`threat = 10`** (so Weapon-forged Golems don't unnecessarily hog aggro). Persists across games (permadeath on the consumed item creates real Castalia stakes) and inherits **100%** of the consumed metal item's affixes — including Castalia's socketed **Gems & 33 Semantic Runes**.
  - Piggybacks 1 hidden zero-tooltip stat (`ig_forge = archetype * 10 + heft`, where `heft = 1..6` scales across Medium/Heavy weight & Normal/Exceptional/Elite tier — e.g. Kite Shield vs. Elite Heavy Aegis) onto existing `automagic` groups, read live by the Golem's `sumskill1` (`ig_marker = 1` ensures zero effect on players/mercs):
    - **Metal Shield (`11`–`16`) → *Bulwark Golem*:** `+% PDR`, `+Defense%`, `+All Res` + **emits `Attract`** (1-variable test: self-`attract` turning the Bulwark Golem into a dynamic aggro magnet without overwriting enemy curses; fallback: applying `attract` to its attacker/target so nearby monsters dogpile it).
    - **Metal Armor / Helm (`21`–`26`) → *Juggernaut Golem*:** Massive `+Max HP%`, high `hpregen`, `FHR`, `Cannot Be Frozen` — pure steady regenerating wall of steel.
    - **Bladed Weapon (`31`–`36`) → *Reaper Golem*:** `+IAS`, `Open Wounds`, `Deadly Strike` + **`Razor Flurry`** (bleeding slash/razor fan on swing).
    - **Heavy / Reach Weapon (`41`–`46`) → *Crusher Golem*:** `Crushing Blow`, `+% ED`, `Slow` + **`Seismic Slam`** (crushing radial stagger wave on impact).
- **Lvl 40 Capstone — `Dark Pact` (Replaces `Revive` `Id 95`):**
  - Confers a **bastardized necromancy state** onto an ally (`srvdofunc = 25` targeted or `srvdofunc = 68` party ring) for `30–60s`: **enemies slain by that ally reanimate as temporary shambling undead (`Returned` / `skeleton1`)** fighting for them (`auraevent1 = "kill"` + `auraeventfunc1 = "31"` — D2R's native `item_reanimate` event handler; `monstats` `*hcIdx = 0` is `skeleton1`).

---

## 2. 30-Skill Slot Map (Working Draft — Iterating)

### Tree 1: Curses (`SkillPage = 1`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 66 | R1C2 | 1 | Amplify Damage | **Amplify Damage** — Reigned-in Physical vulnerability capped at **`-33%` PDR** (`curse = 1`, mutually exclusive with Barb `War Cry` & `Decrepify`; max `-43%` with Sorc Fire `-10%`) |
| 71 | R2C1 | 8 | Dim Vision | **Dim Vision** — AoE Blind shutting down Hell ranged packs (Gloams/Archers) |
| 72 | R2C3 | 8 | Weaken | **Weaken** — Strong `-Enemy Damage%` mitigation against Hell spikes |
| 76 | R3C2 | 16 | Iron Maiden | **Iron Maiden** — *(Open for rework: viable Thorns/Punish curse or Anti-Attacker debuff)* |
| 77 | R3C3 | 16 | Terror | **Terror** — Surgical pack-splitting to isolate Unique bosses |
| 81 | R4C1 | 24 | Confuse | **Confuse** — AoE AI chaos turning dense packs on themselves |
| 82 | R4C2 | 24 | Life Tap | **Life Tap** — Aggressive melee sustain enablement |
| 86 | R5C1 | 32 | Attract | **Attract** — Single-target aggro magnet forcing nearby enemies to dogpile one monster |
| 87 | R5C3 | 32 | Decrepify | **Decrepify** — Tempo control (Slow + `-Enemy Damage%` + capped **`-17%` PDR**, mutually exclusive with `Amp` & Barb `War Cry`) |
| 91 | R6C2 | 40 | Lower Resist | **Lower Resist ("Magic Break")** — Tight-radius Necromancer-exclusive curse stripping **1 Tier** (`-35%`) of bonus Fire, Cold, Lightning, Poison, and Magic resistance, **capped strictly at Neutral** (mirrors Physical Armor Break in `castalia.dll` `OnCastaliaStatRule`; never pushes Neutral/Weak foes lower; zero item/charge/proc sources). *(Alternative: `Death's Command` on another Curse slot such as `Iron Maiden` `Id 76`.)* |

### Tree 2: Poison & Bone (`SkillPage = 2`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 67 | R1C2 | 1 | Teeth | **Teeth** — Rapid multi-bolt Magic fan (synergizes with `Death's Command` flat `-MDR`) |
| 68 | R1C3 | 1 | Bone Armor | **Bone Armor** — Personal Physical absorb shield |
| 73 | R2C1 | 8 | Poison Dagger | **Poison Dagger** — *(Open for iteration: melee poison strike or rework)* |
| 74 | R2C2 | 8 | Corpse Explosion | **Corpse Explosion** — Tactical cluster-finisher (`~15–25% → 45–65%` HP scaling with level, tight `3–6` yd cap, `2–3s` `localdelay`) |
| 78 | R3C3 | 16 | Bone Wall | **Bone Wall** — Corridor/choke battlefield architecture |
| 83 | R4C1 | 24 | Poison Explosion | **Poison Explosion** — Corpse-driven spreading poison cloud + anti-regen |
| 84 | R4C2 | 24 | Bone Spear | **Bone Spear** — Piercing line Magic DPS |
| 88 | R5C3 | 32 | Bone Prison | **Bone Prison** — Target-caging terrain lockdown |
| 92 | R6C1 | 40 | Poison Nova | **Poison Nova** — Radial poison capstone + anti-regen |
| 93 | R6C2 | 40 | Bone Spirit | **Bone Spirit** — Homing high-damage Magic boss killer |

### Tree 3: Summoning (`SkillPage = 3`)
| Id | Pos | Req | Vanilla Slot | Proposed Castalia Role |
|---:|:---:|---:|---|---|
| 69 | R1C1 | 1 | Skeleton Mastery | **Undead Mastery *(Passive)*** — Unified HP, Damage, and Resistances for ALL Necromancer summons |
| 70 | R1C3 | 1 | Raise Skeleton | **Raise Skeleton** — Lean frontline melee squad (trimmed cap for co-op readability) |
| 75 | R2C2 | 8 | Clay Golem | **Clay Golem** — Slowing physical frontline tank (`25%` innate PDR) |
| 79 | R3C1 | 16 | Golem Mastery | **Grim Harvest *(Cross-Tree Passive)*** — Scales Corpse/Poison Explosion radius, Bone Wall/Prison HP, & Summon `% PDR`/FHR |
| 80 | R3C3 | 16 | Raise Skeletal Mage | **Summon Frost Mage** — Elite Cold caster (`skmage_cold1`, `max 2–3` shared `pettype`), **Cold `Conduction`** synergy |
| 85 | R4C3 | 24 | BloodGolem | **Summon Storm Mage** — Elite Lightning caster (`skmage_ltng1`, `max 2–3` shared `pettype`), **Lightning `Conduction`** synergy |
| 89 | R5C1 | 32 | Summon Resist | **Dark Dominion *(Cross-Tree Passive)*** — Extends ALL Curse radii/durations & amplifies Elite Mage + Bone/Poison damage |
| 90 | R5C2 | 32 | IronGolem | **Iron Golem** — Solid metal relic (no `thorns`/`fade`); inherits 100% of item + Gems/Runes & unlocks `heft`-scaled **Bulwark / Juggernaut / Reaper (`Razor Flurry`) / Crusher (`Seismic Slam`)** archetype |
| 94 | R6C2 | 40 | FireGolem | **Fire Golem** — `Holy Fire` aura + death explosion, **Fire `Conduction`** synergy |
| 95 | R6C3 | 40 | Revive | **Dark Pact** *(`srvdofunc = 25`/`68`, `auraevent1 = kill`, `auraeventfunc1 = 31`)* — Confers bastardized necromancy onto allies so their kills reanimate temporary `Returned` skeletons |

---

## 3. Open Design Questions & 1-Variable Prototypes
1. **`Dark Pact` Reanimation Event (`auraevent1 = "kill"`, `auraeventfunc1 = "31"`):** Run a 1-variable test to confirm whether D2R's `item_reanimate` event handler (`func 31`) fires cleanly from a skill's `aurastate` on an ally (defaulting `monstats` `*hcIdx = 0` = `skeleton1`), or if it needs an item-event bridge.
2. **Elite Mage Dual-Skill AI:** Test `AI = ShadowMaster` / `AI = Vampire` / `AI = Summoner` with `sumskill1` + `sumskill2` (confirming smooth player-following via `pettype.txt` `warp = 1`), vs. guaranteed `AI = NecroPet` with compound dual-payload missiles (`Chain Lightning + Charged Bolt` / `Glacial Spike + Frost Nova`).
3. **Conduction Inheritance:** Verify passing `target0` / `target1` / `item_slash_damage_percent` via `passivestat1..3` onto `Frost Mage`, `Storm Mage`, and `Fire Golem` cleanly scales their missile/aura formulas.
4. **Diegetic `Iron Golem` Forging (`ig_forge` + `Bulwark Attract` / `Razor Flurry` / `Seismic Slam`):** Verify `IronGolem`'s `sumskill1` reads `stat('ig_forge'.accr)` from the consumed metal item, test whether self-`attract` on the Bulwark Golem pulls enemy aggro without overwriting curses (fallback: `attract` on attacker), and test triggering `Razor Flurry` / `Seismic Slam` cleanly (`ig_marker > 0`).
