# Castalia Mercenary Rework & Veteran Bond — Design Plan

> **Status:** Revised Design Draft (incorporating user feedback — ready for final sign-off)  
> **Target Scope:** All 4 Mercenary Acts (`hireling.txt`, `skills.txt`, `hirelingdesc.txt`) + `castalia.dll` **Veteran Bond** system + automated Mercenary Skill Integrity tests.

---

## 1. Design Goals

1. **Fix Every Rework Breakage:** Eliminate all broken, self-harming, dead-passive, and stamina-inverted skills caused by Castalia's Sorceress and Barbarian class reworks.
2. **Make Every Act & Difficulty Choice Meaningful:**
   - **Act 1 Rogue Scouts:** Clean, curse-free Amazon-flavored ranged companions (Fire + Inner Sight, Cold + Slow Missiles, Pure Physical DPS).
   - **Act 2 Desert Mercenaries:** Frontline spear/polearm utility & defensive aura anchors (9 distinct auras across Normal/NM/Hell, including **Redemption**).
   - **Act 3 Iron Wolves:** True elemental battle-mages with working spells, real elemental damage masteries, and zero stance/mana deadweight.
   - **Act 5 Barbarians:** Heavy melee bruisers (2H Armored Juggernaut vs. 1H Dual-Wield Blender) with properly guarded stamina math, no `Battle Orders`, and offensive auras.
3. **Reward Raising a Mercenary With You ("Veteran Bond"):** Give players a genuine, un-cheesable reason to keep and invest in an early mercenary all the way through Nightmare and Hell — without patching brittle `D2R.exe` RVAs.
4. **Future-Proof Against Upcoming Class Reworks (Amazon, Druid, Necromancer):** Add automated invariant tests ensuring no mercenary ever references a dead passive, stance-gated self-debuff, unguarded stamina/mana formula, or forbidden elemental pierce stat.

---

## 2. New System: Veteran Bond (`castalia.dll`, Zero New RVAs)

### Name-Based Identity & Re-Hire Memory
- Every hired mercenary in D2R has a deterministic **`wNameId`** (their name index in `hireling.txt`, e.g., *Emilio*, *Waheed*, *Kyoko*, *Ahsab*) plus their `hirelingId`.
- By keying Veteran Bond on **`(charName, hirelingId, nameId)`** in `d2rloader/config/merc_bonds.json` (with Co-Op sync for joiners):
  - **Incremental tracking:** Each time your active merc levels up while in your service (`currentLevel > lastSeenLevel`), their `bond_levels` increments by `+1` (capped at `60`).
  - **Re-hiring an old friend works!** If you raise *Emilio* for 35 levels, dismiss him to try an Act 3 Iron Wolf, and later re-hire *Emilio* at Greiz, **he remembers you** and immediately regains his `35` bond levels (and continues climbing toward `60`).
  - **Un-cheesable:** Hiring a brand-new merc at Lv 74 in Normal starts at `0` bond levels.
  - **Simple migration for existing characters:** Starts tracking cleanly from their current level forward (`bond_levels = 0` on first sight).

### Revised Veteran Bond Scaling Curve (Linear up to 60 Levels Raised Together)
| Stat | Per Level Raised Together | At 10 Lvls | At 30 Lvls | Max (60 Lvls) |
|---|---|---|---|---|
| **Max Life %** | `+0.5%` | `+5%` | `+15%` | **`+30%`** |
| **Defense %** | `+2%` | `+20%` | `+60%` | **`+120%`** |
| **Enhanced Damage %** *(phys)* | `+2%` | `+20%` | `+60%` | **`+120%`** |
| **Elemental Skill Damage %** *(Fire/Cold/Ltng)* | `+0.5%` | `+5%` | `+15%` | **`+30%`** |
| **+To All Skills** | `+1` per 10 levels | `+1` | `+3` | **`+6`** |

*(With `+6 to All Skills` at max bond, a Veteran Bond merc genuinely out-scales a fresh Lv 74 hire in both raw survivability/damage AND effective aura/spell levels!)*

---

## 3. Act-by-Act Rework Plan

### Act 1 — Rogue Scouts (`Id 0–5` & `39–41`) — Simplified, Zero Curses
**Identity:** Clean, focused Amazon-flavored ranged companions (eliminating `Lower Resist`, `Wither Armor`, and all Necromancer/Assassin curses so Rogues never spam or overwrite player curses).

| Variant | Difficulty | Proposed Skills (`L20 / L45 / L75 / L85`) | Notes |
|---|---|---|---|
| **Fire Rogue** (`0 / 2 / 4`) | N / NM / H | `Inner Sight` (`9→27`) + `Fire Arrow` (`9→27`) + `Exploding Arrow` (`6→14`) | Consistent utility + fire AoE across all difficulties. |
| **Ice Rogue** (`1 / 3 / 5`) | N / NM / H | `Slow Missiles` (`9→27`) + `Cold Arrow` (`9→27`) + `Freezing Arrow` (`6→14`) | Fixes Lv 36 `Freezing Arrow` `5 → 4` dip; clean smooth progression matching `Exploding Arrow`. |
| **PhysBow Rogue** (`39 / 40 / 41`) | N / NM / H | `Multiple Shot` (`9→27`) + `Strafe` (`6→14`) + `Critical Strike` (`6→14`, Passive) | Pure physical ranged DPS (zero curses!). |

---

### Act 2 — Desert Mercenaries (`Id 6–14` & `30–35`) — 9-Aura Matrix With `Redemption`
**Identity:** Frontline spear/polearm utility & defensive aura anchors. All reworked Paladin auras already guard `(stat('maxmana') == 0) ? 100 : ...`, so mercs cleanly get 100% aura strength & radius.

**Proposed 9-Aura Matrix + `Dodge` Passive:**
- **Normal (`Id 6 / 7 / 8`):** **`Prayer`** | `Defiance` | `Blessed Aim`
- **Nightmare (`Id 9,30 / 10,31 / 11,32`):** `Cleansing` | `Holy Freeze` | `Vigor`
- **Hell (`Id 12,33 / 13,34 / 14,35`):** **`Thorns`** | `Salvation` | **`Redemption`** *(Meditation removed from Act 2 pool)*

**Unified Skill Level Curve (Fixes Duplicate NM/Hell ID Drift):**
- `Jab` (`Skill1`): `4+10/32` (`L9`) → `14+10/32` (`L43`) → `24+10/32` (`L75`) (`7 / 14 / 24 / 27`)
- `Aura` (`Skill2`): `4+7/32` (`L9`) → `11+7/32` (`L43`) → `18+0/32` (`L75`) (`6 / 11 / 18 / 18`, plus up to **`+6`** from Veteran Bond → **`slvl 24`**!)
- `Dodge` (`Skill3`, Passive): `4+4/32` (`L9`) → `8+4/32` (`L43`) → `12+0/32` (`L75`) (`5 / 8 / 12 / 12`, plus up to **`+6`** from Veteran Bond → **`slvl 18`**!)

*(Note: Let me know if you prefer swapping a different aura instead of `Sanctuary` for `Redemption`.)*

---

### Act 3 — Iron Wolves (`Id 15–23`) — Full Spell Rework With Live Merc Synergies (Zero Hidden Masteries!)
**Engine Mechanism (Transparent Merc Synergies):**
- Normally, D2R's `.blvl` synergy formulas evaluate to `0` on mercenaries (since mercs have no hard skill points).
- By adding a clean `(stat('maxstamina'.accr) == 0)` branch in `EDmgSymPerCalc` on the Iron Wolf's Sorceress spells:
  - **Players (`maxstamina > 0`):** Strictly read `.blvl` (zero impact on Sorceress players!).
  - **Mercenaries (`maxstamina == 0`):** Read `.lvl` (soft skill level) of their own `hireling.txt` skills — so **their 3 visible skills directly synergize each other with zero hidden mastery skills**, and Veteran Bond's **`+6 to All Skills`** boosts both cast level and synergy levels!

**Proposed Mutually-Synergizing 3-Spell Kits (Eliminating `Conflagration` self-debuff, `Avalanche` trail, and dead `Warmth`/`Equilibrium`/`Conduction` S4 passives):**

| Iron Wolf | S1 (`Chance=50`, `Mode=7`) | S2 (`Chance=33`, `Mode=7`) | S3 (`Chance=17`, `Mode=7`) | S4 |
|---|---|---|---|---|
| **Fire** (`15/18/21`) | **`Fire Bolt`** (`7→28`) | **`Pyroclasm`** (`5→26`) | **`Brimstone Lance`** (`5→24`) | *(None — pure 3-skill synergy triangle)* |
| **Cold** (`16/19/22`) | **`Ice Bolt`** (`7→28`) | **`Frost Nova`** (`5→25`) | **`Icicle Spear`** (`5→24`) | *(None — all 3 mutually synergize)* |
| **Lightning** (`17/20/23`) | **`Static Lance`** (`7→28`) | **`Nova`** (`5→25`) | **`Spearbolt`** (`5→24`) | *(None — all 3 mutually synergize)* |

*(All Sorceress spells used here will be verified to have clean non-stance baseline damage & zero fizzle when cast by a mercenary.)*

---

### Act 5 — Barbarian Warriors (`Id 24–29` & `36–38`) — Stamina Fix & No `Battle Orders`
**Identity:** Heavy frontline melee bruisers with offensive auras.

1. **Fix Stamina Formula Inversion (`skills.txt` Barbarian specs):**
   - Guard `(stat('maxstamina'.accr) == 0)` on `Strike` (`Bash`), `Concentrate`, `Flurry` (`Double Swing`), and `Frenzy`:
     - **`Strike` & `Concentrate`:** `maxstamina == 0` → treat as `100%` stamina (fixes the 50% damage nerf on 2H Barbarians!).
     - **`Flurry` & `Frenzy`:** `maxstamina == 0` → treat as `50%` stamina (fixes the permanent `+411% ED` empty-stamina desperation bug on 1H Frenzy Barbarians!).
   - *Zero impact on Barbarian players* (players always have `maxstamina > 0`).
2. **Remove `Battle Orders` & `Iron Skin` from Act 5 Barbarians:**
   - **2H Barbarian (`Id 24–29`):** `Strike` (`6→18`) + **`Concentrate`** (`6→18`, armored uninterruptible swing) + `Might` (N) / `Concentration` (NM/H) (`5→15`).
   - **1H Frenzy Barbarian (`Id 36–38`):** `Frenzy` (`6→18`) + `Flurry` (`6→18`) + `Might` (N) / `Fanaticism` (NM/H) (`5→15`).
   - *(With Veteran Bond's `+6 to All Skills`, Act 5 mercs scale up to `slvl 24` attacks and `slvl 21` auras!)*

---

## 4. Automated Invariant Guardrails (`tests/test_monster_invariants.py`)

Automated `test_hireling_skill_integrity` suite to prevent future class reworks (**Amazon**, **Druid**, **Necromancer**) from silently breaking mercenaries:
1. Every `Skill1..Skill6` in `hireling.txt` exists in `skills.txt`.
2. Every passive (`Mode == 5`) grants at least one non-mana `passivestat` (blocks dead `Warmth`/`Equilibrium`/`Conduction`).
3. Zero mercenary skills apply Sorceress stance self-debuffs (`sorc_stance_*`), `Lower Resist`, `Wither Armor`, or forbidden elemental pierce (`passive_*_pierce`).
4. Every mercenary skill referencing `stamina` or `mana` guards `maxstamina == 0` / `maxmana == 0`.
5. Strictly monotonic skill-level progression across brackets and uniform Act 2 aura ID pairs.
