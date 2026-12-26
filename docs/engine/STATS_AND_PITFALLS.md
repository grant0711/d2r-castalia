# 1-Variable Diagnostic Protocol, Stat Registry & Verified D2R Engine Pitfalls

**Read this before adding any custom stat, state, `itemevent`, itemtype, plugin hook, or complex calc formula.**
Every entry below is empirically verified in-game in D2R Castalia (`v1.0.2`). Anything not verified is explicitly marked as unverified.

---

## 0. Controlled 1-Variable Diagnostic Protocol & Pre-Commit Checklist

Whenever implementing a new skill, experimenting with an unverified D2R engine function (`srvstfunc`/`srvdofunc`/`pSrvDoFunc`/`itemevent`), or debugging unexpected in-game behavior, **never guess blindly or change 3 variables at once**:
1. **Inspect compiled TSV output first** (`castalia.mpq/data/global/excel/*.txt`) — verify formula length (`<= 248` chars), column counts, and stat/state/itemtype IDs before assuming a C++ quirk.
2. **List falsifiable hypotheses (`H1, H2, H3`)** and run a minimal **Baseline Control** first to prove the core hook fires.
3. **Add a temporary visible debug signal** (e.g., `overlay1 = "shout"` / `"energyshield"`) when testing invisible states/events so in-game testing gives an unambiguous YES/NO.
4. **Change strictly 1 variable per test iteration**, record the result, lock in a unit test (`tests/`), and remove all temporary debug overlays/QA flags before committing.
5. **Pre-Commit Checklist:**
   - All temporary debug overlays & QA cube recipes removed; `mod_config.json` has `qa_* = false`.
   - `python3 -m unittest -v` passes 100% (`66+` tests).
   - Any newly verified engine limit or pitfall is recorded in this file (never leave scratch diagnostic logs in the repo).

---

## 1. Repurposed Vanilla Stat ID Registry (`itemstatcost.txt`)

> **Hard Rule:** **NEVER append brand-new stat IDs past `*ID = 367` (`heraldtier`).** Appended stats fail `itemevent` dispatch and break `.d2s` item parsing if ever removed. Always repurpose an existing unused vanilla stat ID and register it here so two systems never collide.

| `*ID` | Stat Name | Owner in Castalia | Encoding / Events | Notes |
| :---: | :--- | :--- | :--- | :--- |
| `104` | `skill_bypass_demons` | Global **Stun Fatigue** (`Castalia Core I`, `cc1`) | `Encode=2`, `fCallback=1`, `itemevent1=domeleeattack (20)` | Casts `Stun Fatigue` (`*Id 437`). Zero tooltip. |
| `105` | `skill_bypass_undead` | Paladin **Sanctuary** (`passivestat3`) | Vanilla | **In use — do not repurpose.** |
| `106` | `skill_bypass_beasts` | *(Retired — formerly Stamina Fatigue ranged trigger)* | `Encode=2`, `fCallback=1`, `damagerelated=1`, `itemevent1=damagedbymissile (21)`, `itemevent2=domissileattack (20)` | Available for future ranged `itemevent` hooks (Stamina Fatigue now lives in `D2RL::StatService`). |
| `161` | `skill_handofathena` | Sorceress **Conflagration** (Fire Stance marker = `1`) | Vanilla (`Send Bits=12`) | **In use.** |
| `162` | `skill_staminapercent` | Stamina Potion / Elixir (`misc.txt` `vps`) | Vanilla | **In use.** |
| `163` | `skill_passive_staminapercent` | Global **Stun Reset** (`Castalia Core I`, `cc1`) | `Encode=2`, `fCallback=1`, `op=""`, `itemevent1=attackedinmelee (21)` | Casts `Stun Reset` (`*Id 438`). Zero tooltip. *(Vanilla `op=1/maxstamina` cleared.)* |
| `164` | `skill_concentration` | Paladin **Concentration** / Druid **Werebear** | Vanilla | **In use.** |
| `166` | `skill_pierce` | Barbarian **Throwing Mastery** (`passivestat3`) | Vanilla | **In use.** |
| `167` | `skill_conviction` | *(Retired — formerly Stamina Fatigue melee trigger)* | `Encode=2`, `fCallback=1`, `itemevent1=attackedinmelee (21)`, `itemevent2=domeleeattack (20)` | Available for future melee `itemevent` hooks (Stamina Fatigue now lives in `D2RL::StatService`). |
| `168` | `skill_chillingarmor` | Barbarian **Bloodlust** active marker (`= 1`) | Vanilla | Exempts Bloodlust from `Stamina Fatigue` and drives Exhaustion bonus. |
| `169` | `skill_frenzy` | Sorceress **Cryostasis** (Cold Stance marker = `1`) | Vanilla | **In use.** |
| `170` | `skill_decrepify` | Sorceress **Overcharge** (Lightning Stance marker = `1`) | Vanilla | **In use.** |
| `173` | `target0` | Sorceress **Conduction** (`stance*1000 + Expansion`, `1000..3050`) | Vanilla (`Send Bits=32`) | Decoded via `COND_STANCE = (stat('target0'.accr)/1000)` and `COND_EXP = (stat('target0'.accr) - COND_STANCE*1000)`. |
| `174` | `target1` | Sorceress **Conduction** (`1 + Stasis`, `1..101`) | Vanilla (`Send Bits=32`) | `+1` offset guarantees non-zero write for `srvdofunc=25` overwrite. |
| `175` | `goldlost` | **DO NOT REPURPOSE** — D2Game C++ writes real death-gold-loss here! | Vanilla (`Send Bits=24`) | Caused `T-012` (Sanctuary 4-frame tick drain after dying once). |
| `257` | `item_slash_damage_percent` | Sorceress **Conduction** (`1 + Arc`, `1..76`) | `Signed=0`, `Send Bits=8`, `Save Bits=""` (patched in `afterglow.json`) | Replaced `goldlost` (`*ID 175`). 100% dead beta-cut stat with zero C++ writers; `+1` offset guarantees non-zero write for `srvdofunc=25`. |
| `176` | `conversion_level` | Sorceress **Arc** passive (`+1` chain/bolt per 6 lvls, cap `+3`) | Vanilla (`Send Bits=8`) | **In use.** |
| `177` | `conversion_maxhp` | Sorceress **Stasis** passive (duration S-curve, up to `+100%`) | Vanilla (`Send Bits=16`) | **In use.** |
| `184` | `create_season` | Inert non-zero `1`-frame state wipe marker (`= 1`) | Vanilla | Used by `Stamina Fatigue` and `Stun Reset` so `srvdofunc=18` always overwrites existing states. |
| `355` | `shortparam1` | Global **Stun Fatigue** stack counter (`0..4`) | Vanilla (`Send Bits=16`, `Save Bits=""`) | Incremented by `Stun Fatigue` (`domeleeattack`), read by `Smite` / `Charge` / `Shield Slam`, wiped by `Stun Reset`. |
| `84` | `unsentparam1` | Sorceress **Conduction** packed Boon+Bust (`1 + P_boon*1000 + P_bust`) | `Send Bits=16`, `Save Bits=""` (patched in `afterglow.json`) | Decoded by `D2RL::StatService` (`RulePlayers \| RuleMonsters`) on Server & Client; `+1` offset guarantees non-zero write. *(Replaced `modifierlist_skill` `*ID 350`, which D2R C++ overwrites with `(skillId << 5) \| ...`, causing `1765` on `Lightning Mastery` `*Id 55`!)* |
| `354` | `source_unit_id` | Paladin **Redemption** active marker (`= 1`) | Vanilla (`Send Bits=32`, `Save Bits=""`) | Set by Party `Redemption` (`srvdofunc=65`); gates hidden `item_aura` `Pal Corpse Reap` (`srvdofunc=82`) on `Castalia Core I` (`cc1`). |
| `151` | `item_aura` | Item-granted auras (visible Uniques like Azurewrath + hidden `Castalia Core`/`Merc Core`) | Vanilla (restored!) | Tooltips restored natively now that hidden utility auras live on unhoverable `cc1..cc4` / `mc1..mc3`. Limit: **1 `item_aura` per item**. |
| — | `ironmaiden_level` | Sorceress **Expansion** passive (radius S-curve, up to `+50%`) | Vanilla | **In use.** |
| — | `lifetap_level` | Sorceress **Arc** passive (range S-curve, up to `+75%`) | Vanilla | **In use.** |
| — | `item_slash_damage` / `item_absorb_slash` | Assassin **Fists of Fire** held-orb fire damage (`op=2`) | Custom `op=2` in `affixes.py` | **In use.** |
| — | `item_crush_damage` / `item_absorb_crush` | Assassin **Blades of Ice** held-orb cold damage (`op=2`) | Custom `op=2` in `affixes.py` | **In use.** |
| — | `item_thrust_damage_percent` / `item_absorb_thrust` | Assassin **Claws of Thunder** held-orb lightning damage (`op=2`) | Custom `op=2` in `affixes.py` | **In use.** |
| `265` | `item_absorb_slash_percent` | **Flat Stamina After Each Kill** (`stam-kill`, `r15 Vigorous` Weapon) | `Send Bits=8`, `Save Bits=8`, `descfunc=19` | Read in `castalia.dll` `OnCoreMonsterDeath` (`LifecycleService::registerMonsterDeathListener`). |
| `266` | `item_absorb_crush_percent` | **Flat Stamina on Block** (`stam-block`, `r15 Vigorous` Shield) | `Send Bits=8`, `Save Bits=8`, `descfunc=19` | Read in `castalia.dll` `PLRMODE_BLOCK=9` rising-edge detector. |
| `267` | `item_absorb_thrust_percent` | **Stamina Elixir Active Marker** (`vps`/`vp2`/`vp3` `stat3=1`) | `Send Bits=8`, zero tooltip | Gates `UsageConditionCalc=(stat('item_absorb_thrust_percent'.accr)<1)` so Stamina Elixirs refuse re-drinking ("Impossible") for 5 min regardless of gear `staminarecoverybonus`. *(Note: `op=1` stats like `skill_staminapercent` do not expose `.accr` to `UsageConditionCalc`.)* |
| `304` | `item_find_gems_bytime` | **Mana Potion Cooldown Marker** (`mp1..mp5` & vendor clones `stat2=1`) | `Send Bits=8`, `Encode=""`, zero tooltip | Gates `UsageConditionCalc=(stat('item_find_gems_bytime'.accr)<1)` under `pSpell=6`, `state=mp_cooldown`, `len=75` (3.0s) so Mana Potions refuse re-drinking ("Impossible") for the full 3.0s. |
| `309` | `item_damage_vs_monster` | **Thawing Elixir Active Marker** (`wms`/`wm2`/`wm3` `stat3=1`) | `Send Bits=8`, `damagerelated=""`, zero tooltip | Gates `UsageConditionCalc=(stat('item_damage_vs_monster'.accr)<1)` so Thawing Elixirs refuse re-drinking ("Impossible") for 5 min. |
| `310` | `item_damage_percent_vs_monster` | **Antidote Elixir Active Marker** (`yps`/`yp2`/`yp3` `stat3=1`) | `Send Bits=8`, `damagerelated=""`, zero tooltip | Gates `UsageConditionCalc=(stat('item_damage_percent_vs_monster'.accr)<1)` so Antidote Elixirs refuse re-drinking ("Impossible") for 5 min. |
| `311` | `item_tohit_vs_monster` | **Life Recoup % (4 Seconds)** (`recoup-life`, 6 bespoke Uniques) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `damagerelated=""`, `descfunc=19` | Read in `castalia.dll` 25 Hz `ΔHP` ring buffer (`50%` hard cap). |
| `312` | `item_tohit_percent_vs_monster` | **Mana Recoup % (4 Seconds)** (`dmg-to-mana` repointed, 7 Uniques + 7 Sets) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `damagerelated=""`, `descfunc=19` | Replaces vanilla physical-only instant `dmg-to-mana`; `Vulpine`/`Dun` disabled. Read in `castalia.dll` 25 Hz `ΔHP` ring buffer (`50%` hard cap). |
| `313` | `item_ac_vs_monster` | **Missing-Life Linear Enhanced Damage %** (`missing-hp-dmg%`, 5 bespoke Uniques) | `Signed=0`, `Send Bits=10`, `Save Bits=8`, `descfunc=19` | Live `D2RL::StatService` rule on `stat 17/18` (`item_maxdamage_percent`/`item_mindamage_percent`), uncapped. |
| `314` | `item_ac_percent_vs_monster` | **Flat Life on Block** (`life-block`, `Steelclash`, `The Ward`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `descfunc=19` | Read in `castalia.dll` `PLRMODE_BLOCK=9` rising-edge detector. |
| `296` | `item_damage_demon_bytime` | **Flat Mana on Block** (`mana-block`, `Visceratuant`, `Spirit Ward`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Read in `castalia.dll` `PLRMODE_BLOCK=9` rising-edge detector. |
| `297` | `item_damage_undead_bytime` | **Riposte ED% After Blocking (4s)** (`block-dmg%`, `Swordback Hold`, `Spike Thorn`) | `Signed=0`, `Send Bits=9`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 4s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 17/18`. |
| `298` | `item_tohit_demon_bytime` | **Lightning Skill Dmg % After Blocking (4s)** (`block-ltng%`, `Stormchaser`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 4s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 330`. |
| `299` | `item_tohit_undead_bytime` | **Tri-Elem Skill Dmg % After Blocking (4s)** (`block-elem%`, `Tiamat's Rebuke`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 4s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 329/330/331`. |
| `300` | `item_crushingblow_bytime` | **Cold Skill Dmg % After Blocking (4s)** (`block-cold%`, `Medusa's Gaze`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 4s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 331`. |
| `301` | `item_openwounds_bytime` | **FCR % After Blocking (4s)** (`block-fcr`, `Radimant's Sphere`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 4s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 105`. |
| `302` | `item_kick_damage_bytime` | **FRW % After Blocking (3s)** (`block-frw`, `Blackoak Shield`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | Timed 3s buff in `castalia.dll` `PLRMODE_BLOCK=9` → `StatService` `stat 96`. |
| `303` | `item_deadlystrike_bytime` | **Physical DR % While Stationary 1.5s** (`stand-dr%`, `Tearhaunch`, `Steel Carapice`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | `dwMode` stationary tracker (38 ticks) in `castalia.dll` → `StatService` `stat 36`. |
| `295` | `item_stamina_bytime` | **Enhanced Damage % While Stationary 1.5s** (`stand-dmg%`, `Cliffkiller`, `Hellrack`) | `Signed=0`, `Send Bits=9`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | `dwMode` stationary tracker (38 ticks) in `castalia.dll` → `StatService` `stat 17/18`. |
| `294` | `item_regenstamina_bytime` | **IAS % While Stationary 1.5s** (`stand-ias`, `Steelpillar`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | `dwMode` stationary tracker (38 ticks) in `castalia.dll` → `StatService` `stat 93`. |
| `293` | `item_find_magic_bytime` | **Flat Tri-Elem Absorb While Stationary 1.5s** (`stand-abs`, `Black Hades`) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | `dwMode` stationary tracker (38 ticks) in `castalia.dll` → `StatService` `stat 143/145/149`. |
| `292` | `item_find_gold_bytime` | **Flat All Damage Reduced on First Hit (4s Untouched)** (`first-hit-dr`, 5 bespoke Uniques) | `Signed=0`, `Send Bits=8`, `Save Bits=8`, `Encode=""`, `op=""`, `descfunc=19` | `ΔHP` untouched tracker (4.0s) in `castalia.dll` → `StatService` `stat 34` (`normal_damage_reduction`) + `stat 35` (`magic_damage_reduction`). |
| `289` | `item_absorb_fire_bytime` | **Fire Conduit Staff Tooltip Badge** (`conduit-fire`, `automagic` grp `324`) | `Signed=0`, `Send Bits=2`, `Save Bits=2`, `Encode=""`, `op=""`, `descpriority=255`, `descfunc=19` | Top-priority red `ÿc1Fire Conduit` badge on Long Staff / Quarterstaff / Stalagmite. |
| `288` | `item_absorb_cold_bytime` | **Cold Conduit Staff Tooltip Badge** (`conduit-cold`, `automagic` grp `325`) | `Signed=0`, `Send Bits=2`, `Save Bits=2`, `Encode=""`, `op=""`, `descpriority=255`, `descfunc=19` | Top-priority blue `ÿc3Cold Conduit` badge on Gnarled Staff / Cedar Staff / Elder Staff. |
| `290` | `item_absorb_ltng_bytime` | **Lightning Conduit Staff Tooltip Badge** (`conduit-ltng`, `automagic` grp `326`) | `Signed=0`, `Send Bits=2`, `Save Bits=2`, `Encode=""`, `op=""`, `descpriority=255`, `descfunc=19` | Top-priority yellow `ÿc9Lightning Conduit` badge on Battle Staff / Gothic Staff / Shillelagh. |

### Reserved `states.txt`, `automagic.txt`, `itemtypes.txt` & `misc.txt` Slots
- **`states.txt` `group` in use:** `1..13` (`10` = Barb Battle Orders vs Bloodlust; `11` = Barb Shout vs Enduring Cry; `13` = Sorc 3 Elemental Stances). **Next free group: `14`.** *(Note: Sorceress tri-elemental monster speed uses a single unified `sorc_tempo` state with `group = ""` and `curse = ""` so Cold/Lightning/Fire overwrite each other via `srvdofunc = 30` without colliding with Necromancer curses.)*
- **`automagic.txt` custom groups:** `304..326` (shields, helms, staves/orbs, class helms/pelts; `324/325/326` = Fire/Cold/Lightning Elemental Conduit Staves). **Total rows must stay `< 2048`** (`.d2s` 11-bit auto-affix ID limit; enforced by `test_automagic_rows_fit_d2s_save_format`).
- **`itemtypes.txt` custom tags & subtypes:** `vshp` (Vendor Shop tag) + 26 4-char `v*` vendor subtypes (`Equiv1 = orig_type`, `Equiv2 = vshp`, `TreasureClass = 0`, `Rarity = 0`) + 4 vendor shield `type2` subtypes (`vlsh`/`vmsh`/`vhsh`/`vbsh`, `Equiv1 = lshi/mshi/hshi/bshd`, `Equiv2 = vshp`); `sfir`/`scld`/`sltn` (Fire/Cold/Lightning Conduit Staff `type2` tags, `Equiv1 = 2hml`); `esum` (Expedition Summoning Stone, `Equiv1 = mcha`, `Repair = 1`); `ltor`/`mtor`/`htor`/`ctor`, `lshi`/`mshi`/`hshi`, `lash`/`mash`/`hash`, `lglv`/`mglv`/`hglv`, `lbot`/`mbot`/`hbot`, `1hml`/`2hml`, `bcas`/`bhlm`/`bshd`, `hlm1` (row 37 Merc Equip trick), `jwly`, `btbl`, `malu`, `umal`.
- **`misc.txt` / `uniqueitems.txt` Expedition item:** `est` (`Summoning Stone`, Unique `*ID = 483`, `carry1 = 1099`, 1×2 Large Charm, 7/7 charges of `Townportal O Skill` `*Id = 411` renamed `Summon Ally`, `quest = 10` blocks Shared Stash).

---

## 2. Explicitly Verified FALSE / Engine Pitfalls (Do NOT Re-Attempt)

1. **Formula Buffer & Nesting Overflow (`skills.txt`, `skilldesc.txt`, `missiles.txt`):**
   - **Fact:** D2R's TSV formula buffer is **255 bytes**, and deeply nested formulas near ~246+ chars silently compile to `0` (verified on `Smite` `calc2` at 246 chars and `Hydra` `EDmgSymPerCalc` at 284 chars).
   - **Mitigation:** Always factor sub-expressions into free `calc1..6` slots so every formula stays short and flat. Enforced automatically at `<= 248` chars by `test_calc_formula_character_length_limits`.
2. **Unspaced Ternary Unary Minus (`?-`):**
   - **Fact:** D2R's calc parser silently compiles `?-15:` (no space) to `0`. Always write `0-(...)`. Enforced by `test_calc_formula_character_length_limits`.
3. **Zero-Value Overwrites on `srvdofunc = 18` & `srvdofunc = 25`:**
   - **Fact:** D2R skips overwriting an existing `aurastate` if *all* `aurastatcalc1..6` values evaluate to `0`.
   - **Mitigation:** For 1-frame state wipes (`Stamina Fatigue`, `Stun Reset`), always include an inert non-zero stat (`aurastat = create_season`, `aurastatcalc = 1`). For stance-swap overwrites (`Conduction`), add `+1` offsets (`1 + Stasis`, `1 + Arc`).
4. **Self-Incrementing States Must NOT Have a `states.txt` `group`:**
   - **Fact:** `srvdofunc = 18` strips all states in `group` (including itself) *before* evaluating `aurastatcalc1..6`. Putting `stun_fatigue` in `group = 14` reset `shortparam1` to `0` before `+1` ran, locking stacks at `1` forever.
5. **`srvdofunc = 150` (`Smite`) Engine Hardcodes:**
   - **Fact:** `srvdofunc = 150` ignores `aurastate`/`auratargetstate`/`HitClass`, hardcodes `HITCLASS_STUN` impact audio (`impact_stun_1..3`) in C++, and treats `ResultFlags = 8` (Knockback) as a static boolean bit.
   - **Fact:** Pairing `srvstfunc = 32` (`Concentrate`) or `srvstfunc = 39` (`Berserk`) with `srvdofunc = 150` clobbers `Smite`'s stun execution (and `srvstfunc = 39` hardcodes `armor_override_percent = 100`, dropping Defense to 0!).
   - **Fact (`descdam = 10` LCS Quirk — Verified 2026-11-28):** `skilldesc.txt` `descdam = 10` (Smite Character Screen damage) ignores both `ddam calc1` and live `calc1` Stamina scaling — it hardcodes vanilla `ln34` (`Param3 + (lvl-1)*Param4`). Actual server-side Smite damage (`srvdofunc = 150`) and the Skill Tree tooltip (`desccalca2 = clc1`) **do** evaluate `calc1` dynamically with Stamina.
6. **`srvdofunc = 67` (`Charge`) Engine Hardcode:**
   - **Fact:** Knockback is hardcoded inside `srvdofunc = 67` in C++ even when `ResultFlags = ""`.
7. **Negative `staminarecoverybonus` Cannot Drain Stamina:**
   - **Fact:** Empirically tested with `staminarecoverybonus = -2500` — D2R clamps standing/walking Stamina regen at `>= 0`. It cannot actively drain Stamina (unlike `hpregen`, which supports negative Life Drain).
8. **`itemevent` & `properties.txt` Constraints:**
   - **Fact:** `doactive` is **NOT** emitted for item events in D2R.
   - **Fact:** `properties.txt` `func2 = 11` is ignored; only `func1 = 11` registers a proc (split into separate properties).
   - **Fact:** `hitbymissile` does NOT fire `func 21` (use `damagedbymissile` + `damagerelated = 1`).
   - **Fact:** Always clear vanilla `op` / `op stat1` columns when repurposing a stat for `Encode = 2` `itemevent` (leftover `op = 1` on `skill_passive_staminapercent` blocked `Stun Reset` until cleared).
   - **Unverified / Known Issue:** `itemevent2 = kill` (`func 20`) on `skill_passive_staminapercent` did NOT fire in Test 4 while `itemevent1 = attackedinmelee` (`func 21`) on the same stat *did* fire. Do not assume `itemevent2 = kill` works on repurposed stats without a controlled 1-variable test.
9. **`srvdofunc = 166` Blink (`Phase Step` / `Glacier Step`) Client-Only `ExplosionMissile`:**
   - **Fact:** `hitfunc = 42` (`ExplosionMissile`) spawns on the client only — never deals server damage or applies states. Use the warp's server trail-dropper (`pSrvDoFunc = 2` -> `SubMissile1`).
10. **Never Repurpose `lastexp` (`*ID = 29`) or `armor_override_percent` (`*ID = 182`):**
    - **Fact:** `lastexp` holds the character's actual previous XP value (millions at Lvl 60); `armor_override_percent` is overwritten to `100` by `srvstfunc = 39`.
11. **Dual Website Evaluators (`tools/build_site.py`):**
    - **Fact:** `build_site.py` has *two* expression evaluators — Python `_eval_skill_expr` (static tables) and browser JS `evalSkillExpr` (live tooltips). Both must default `mana`/`maxmana`/`stamina`/`maxstamina` to `256` and stay in sync.
12. **`srvdofunc = 23` (`aurastate = blaze`) + `srvdofunc = 30` (`pSrvDoFunc = 14`) Conflict (Verified 2026-11-28):**
    - **Fact:** Adding `aurafilter`/`auratargetstate`/`aurastat1..4` onto a `srvdofunc = 23` (`aurastate = blaze`) skill row and triggering `srvdofunc = 30` (`pSrvDoFunc = 14, Param2 = 30`) against that same skill breaks monster AI (impacted monsters stall in idle wobble and stop pursuing) and can trigger self-damage/frozen-lock on the caster.
    - **Mitigation:** Keep `srvdofunc = 23` (`blaze`) skill rows pure self-buff (`aurafilter`/`auratargetstate`/`aurastat*` empty). If a missile spawned by a `srvdofunc = 23` skill needs to apply a `srvdofunc = 30` debuff, point the pulse missile's `Skill` column to a clean skill with `aurastate = ""` (e.g. `Frost Nova` for `cold_thaw`).
13. **`srvdofunc = 30` (`Curse`) & `srvdofunc = 25` (`Enchant`) Ignore `states.txt` `group` (Verified 2026-11-28):**
    - **Fact:** Neither `srvdofunc = 30` nor `srvdofunc = 25` enforces `states.txt` `group` mutual exclusion (`cold_thaw` + `pulse_ring_frenzy` stacked in `group = 14`; `sorc_conduction` + `sorc_stance_cold` stacked in `group = 13`). Additionally, `srvdofunc = 25` ignores `TargetableOnly = 1` and hardcodes self-targeting on empty-ground clicks, and `srvdofunc = 30` ignores `aurafilter` bit `0x040000`.
    - **Mitigation:** For `srvdofunc = 30` mutual exclusion without colliding with Necromancer `curse = 1` states, target the **same `auratargetstate`** (e.g. `sorc_tempo`, overwriting its statlist & duration in place). Only `srvdofunc = 18` reliably enforces `states.txt` `group`.
- **`srvdofunc = 29` (`periodic = 1`, Thunder Storm) Re-Arms `localdelay` & `globaldelay` on Every Periodic Tick (Verified in-game):**
    - Every periodic bolt tick on the server re-arms both `localdelay` and `globaldelay` (`T_last_bolt + delay`), while the client UI only counts from `T_cast + delay`.
    - This creates an invisible server-side lockout equal to `auralencalc` after the UI cooldown clears (e.g., `6.0s` duration + `8.0s` `globaldelay` → client clears at `8.0s`, server silently rejects casts until `13.9s`).
    - **Mitigation:** Leave `localdelay` and `globaldelay` empty on `periodic = 1` (`srvdofunc = 29`) skills; gate them instead via stance requirement (`restrict = 2`, `State1 = <stance>`), high upfront mana cost, or duration/DPS tuning. Also keep `aurafilter`/`auratargetstate`/`aurastat*` empty on `srvdofunc = 29` rows (route any `pSrvDoFunc = 14` pulse missiles to a clean non-`aurastate` skill row).
14. **Hard D2R Table Row & Spawnable Ceilings (Verified `v1.0.x`):**
    - **`magicprefix.txt` & `magicsuffix.txt` Cap (`< 1,024` rows each / `< 2,048` combined):** Exceeding `1,024` rows per table overflows a fixed 32 KB stack buffer (`D2R.exe + 0x9110C6`). Enforced by `test_vendor_field_split_and_high_light_radius` (dead charm-only & Classic `version = 0` rows are pruned in `affixes.py` to keep both tables well under 1,024).
    - **Combined `weapons.txt` + `armor.txt` `spawnable = 1` Cap (`<= 915` items, ~`1,583` total with `misc.txt`):** Exceeding ~`915` `spawnable = 1` weapon+armor rows triggers `Items.cpp:4651` / `0x9110C6` crashes. Enforced at `<= 912` by `test_vendor_field_split_and_high_light_radius` (8 pure caster/offhand/class-helm types stay unsplit).
    - **Town Vendors Require `spawnable = 1`:** Setting `spawnable = 0` hides items from town vendors unless `PermStoreItem = 1`. To keep vendor clones out of monster auto-TCs (`weap3..87` / `armo3..87`) while still stocking them at vendors, set `spawnable = 1`, `rarity = 0` on the item row AND `TreasureClass = 0`, `Rarity = 0` on its `v*` `itemtypes.txt` row.
    - **FourCC `itemtypes.txt` `Code` Limit (`<= 4` chars):** Every `itemtypes.txt` `Code` is packed into a 4-byte FourCC — never exceed 4 characters.
15. **D2R `.d2s` Character Names Cannot Contain Digits (`0–9`):**
    - **Fact:** D2R silently hides any `.d2s` character whose name contains digits or spaces (only `[A-Za-z]` plus at most one `-` or `_`, length 2–15). Enforced in both `castalia_hub/core.py` and `castalia_hub/static/index.html`.
16. **D2RLoader ABI 4 Plugins & One-Way Portal Safety (Verified `v1.0.x`):**
    - **ABI 4 Manifest Required:** Every D2RLoader plugin must embed `D2RL_PLUGIN_MANIFEST_RESOURCE_ID RCDATA { D2RL_PLUGIN_RESOURCE_DWORD(D2RL_PLUGIN_ABI_VERSION) }` in a `.rc` file and export `D2RLoaderGetPluginInfo`, `D2RLoaderLoadPlugin`, `D2RLoaderUnloadPlugin`.
    - **One-Way Field Portal (`Object 59`):** Never zero or cross-Act modify `ObjectData->destLvl` (`+0x08`) — clicking crashes across Acts. Instead hold Field-side Object 59 at `dwMode = 1` (`Selectable1 = 0` in `objects.txt`) without touching `destLvl` and vanish both portals after 15s (375 frames).
    - **Never Rewrite `cubemain.txt` at Runtime:** `cubemain.txt` is 112 MB (~395k rows); runtime toggles (`expedition.py`) must never touch it unless `seed_recipe=True`, and all runtime TSV edits must use atomic `.tmp` + `os.replace()`.
17. **Character Select Screen 3D Shield Orientation Requires Primary `type = "shie"` (Verified `v1.0.6`):**
    - **Fact:** D2R's Character Select screen renderer checks `armor.txt` primary `type == "shie"` directly (without walking `Equiv1` in `itemtypes.txt`) to orient 3D shields on the off-hand. Setting a custom primary type like `vshi` (even with `Equiv1 = shie`) causes vendor shields (`vbn`, `vbo`, etc.) to render flipped/backwards on the Character Select screen.
    - **Mitigation:** All shield rows in `armor.txt` (including vendor clones) MUST keep primary `type = "shie"` (or `"ashd"`). Vendor shields carry `vshp` via `type2` (`vlsh`/`vmsh`/`vhsh`/`vbsh` → `Equiv1 = lshi/mshi/hshi/bshd`, `Equiv2 = vshp`). Enforced by `test_vendor_field_split_and_high_light_radius`.
18. **Assassin `anim = S1` (`modeId = 13`) & `anim = TH` (`modeId = 11`) Skill Animation Pitfalls (Verified `v1.0.9`–`v1.0.10`):**
    - **Fact (`S1`):** `D2Client` does **not** dispatch `cltdofunc = 27` (`Chain Lightning` / `Shuriken`) on Assassin `anim = S1` (`PLRMODE_SKILL1`, regardless of `animdata.d2` `event = 1` or `2`). Server `srvdofunc = 26` still fires, so the initial missile is invisible until it hits Enemy #1 and bounces.
    - **Fact (`TH`):** Assigning `anim = TH` (`PLRMODE_THROW`) to a non-throwing-weapon skill soft-locks the character in throw state when casting with claws/melee weapons.
    - **Mitigation:** Use `anim = SC`, `seqtrans = SC` for FCR-scaled Assassin cast-missile skills, or `anim = S2`, `seqtrans = S2` (`PLRMODE_SKILL2`, `UseAttackRate = 1`) for **IAS-scaled** Assassin skills like `Shuriken` (verified in-game: `D2Client` dispatches `cltdofunc = 27` cleanly on `S2`).
19. **Append-Only Rule for `magicprefix.txt` & `magicsuffix.txt` (Verified `v1.0.9`):**
    - **Fact:** D2R `.d2s` saves store Magic/Rare/Crafted item affixes as **11-bit row indices** into `magicprefix.txt` and `magicsuffix.txt` (not names). Inserting, deleting, or reordering rows (including inserting before `_expand_vendor_affix_twins()`) shifts all subsequent indices and silently mutates existing saved items' mods and `levelreq` across upgrades.
    - **Mitigation:** Across save-compatible releases, always append new custom affixes at the **very end** of the table (after vendor twins) and retire old affixes in place (`spawnable = 0`, `frequency = 0`) rather than deleting rows. Otherwise mark the release `--compat breaking`.
20. **`TrackReleasePointDefinitionComponent` on Bouncing/Chain HD Missiles (Verified `v1.0.9`):**
    - **Fact:** Vanilla HD missile definitions like `expansion_bladefury_c.json` attach `TrackReleasePointDefinitionComponent` (`transitionTime: 0.2`), which interpolates the missile's VFX from the **caster's hand release point** to the missile's world position over `0.2s` on spawn. On chain-bouncing skills (`srvdofunc = 26`, `pSrvHitFunc = 12`), every bounce missile inherits `pOwner = caster`, so D2R pulls every bounce VFX back to the player's body — making bounces look like rapid-fire multi-casts from the player instead of enemy-to-enemy bounces.
    - **Mitigation:** Never bind a bouncing/sub-spawned missile directly to a vanilla HD missile JSON containing `TrackReleasePointDefinitionComponent`; emit a clean copy (e.g., `castalia_shuriken.json`) with that component stripped.
21. **Never Repurpose `modifierlist_skill` (`*ID 350`) / `modifierlist_level` (`*ID 351`) (Verified 2026-12-11):**
    - **Fact:** D2R C++ internally encodes `(skillId << 5) | ...` into `modifierlist_skill` when an `aurastate` is applied (e.g. `Lightning Mastery` `*Id = 55` overwrote `modifierlist_skill` to `55 << 5 | 5 = 1765`, blowing up Conduction to `+1764%` Lightning Damage).
    - **Mitigation:** Use `unsentparam1` (`*ID 84`, `Send Bits = 16` in `afterglow.json`) for packed Conduction Boon+Bust (`1 + P_boon*1000 + P_bust`).
22. **Hidden `Castalia Core` (`cc1..cc4`) & `D2RL::StatService` Architecture Rules (Verified 2026-12-11):**
    - **1 `item_aura` per item:** A 2nd `aura` prop on the same item overwrites the 1st; separate items (`cc1..cc4`, `mc1..mc3`) run simultaneously, and `1 item_aura` coexists cleanly with multiple `itemevent` props on the same charm (`cc1` holds `Pal Corpse Reap` + `stun-fatigue` + `stun-reset`).
    - **Never set `quest = "10"` on `cc1..cc4`:** D2R silently deletes `quest = "10"` items on load for characters past Normal Quest 10 (`a1nm`/`a1h`). Keep `quest = ""`.
    - **Player Death Clears `EVENT_AURA` on Inventory Charms:** Even with `plrstaydeath = 1`, D2R drops periodic `EVENT_AURA` timers on inventory charms on death. `castalia.dll` (`server_module.cpp`) re-arms `cc1..cc4` cleanly 10 frames after respawn for Solo, Host, AND Co-Op Joiners (P2–P8) via official `PluginSDK 0.5.0` `LifecycleService::PlayerResurrected` + `NetworkService` + `ThreadService::runOnGameThread` + `InventoryService`/`ItemService`.
    - **Delegate Pure Stat Math to `D2RL::StatService` (`stats.h`):** Reactive `StatRule`s (`RulePlayers | RuleMonsters`, dependencies `target0` `173`, `unsentparam1` `84`, `stamina` `10`, `maxstamina` `11`, `skill_chillingarmor` `168`) handle all 11 Conduction + Stamina Fatigue stats natively on both Server and Client (including live `stamina` sprint ticks, newly hired/re-hired/revived Mercenaries, and all Summons) with zero negative offsets and zero bleed — keeping `cc2..cc4`, `mc1..mc3`, and all Summon `sumskill` slots 100% free for parallel `srvdofunc` auras and combat `itemevent`s.
    - **Never use unary `-1` in `skills.txt` `min()`/`max()`:** `min(-1, ...)` triggers `BC_ASSERT: tOp.nOperands >= nop` (`Fog\src\BitManip\BBE.cpp:834`). Always write `0-1`.
23. **D2R `SpA1` Multi-Frame UI Sprite Header Offset `6` Is `frameWidth` (Verified `v1.1.0`):**
    - **Fact:** In D2R's `SpA1` sprite format (e.g., 4-frame `ButtonWidget` sprites), the `uint16_t` at byte offset `6` is **`frameWidth`** (e.g., `100` for a `400×100` 4-frame sprite), NOT bytes-per-pixel. Writing `4` there renders the button 4px wide.
24. **`WidgetService::setWidgetEventMessage` & Handle Reuse Across Game Rejoins (Verified `v1.1.0`–`v1.1.1`):**
    - **Fact 1:** Custom `ButtonWidget` click messages in layout JSON (`onClickMessage`) are ignored by D2R for non-native targets. Omit `onClickMessage` from the layout JSON and bind it on the UI thread via `WidgetService::setWidgetEventMessage(ctx, btn, EventKind::Click, "Target", "Cmd")`, intercepted by `SharedEventService::registerUiMessageListener`.
    - **Fact 2:** When leaving and recreating a game, D2R destroys and constructs a fresh `ButtonWidget`, but D2RLoader reuses the **same** `WidgetHandle` slot for the same path. Caching `if (btn != gWiredBtn)` silently breaks the button in Game 2+. Always set a `gSortBtnNeedsRewire = true` flag on game leave/enter (`New server game=` and `OnCoreNetClientState` disconnect/connect) and force `setWidgetEventMessage` on the UI thread for both Host and Co-Op Joiners.
25. **`Charge` (`107`) & `Shield Slam` (`148`) Stamina Rubber-Banding & Skill IDs (Verified `v1.1.1`–`v1.1.2`):**
    - **Fact 1:** Barbarian **Shield Slam** lives in the vanilla `Stun` slot (**ID `148`**), NOT `139` (`Concentrate`). Both `107` and `148` use `srvstfunc = 31` / `srvdofunc = 67` (`dwMode = 18` `SEQUENCE`).
    - **Fact 2:** `Charge`/`Shield Slam` rubber-bands below `50%` Stamina when `OnCastaliaStatRule` applies steep Stamina Fatigue `-FRW(96)` / `-IAS(93)` simultaneously with `calc2`'s stamina speed curve. Suspending `OnCastaliaStatRule` Fatigue `93`/`96` while `dwMode == 18` and calling `RefreshUnitStatsBothSides(..., {93, 96})` on `dwMode == 18` entry/exit gives smooth `calc2` degradation (`+40%` floor at `0%` Stamina) with zero rubber-banding.
26. **Cloning `monstats.txt` Rows & `superuniques.txt` `minion1` Inheritance (Verified `v1.1.1`):**
    - **Fact 1:** `superuniques.txt` spawns a SuperUnique's minions using its `Class` row's `minion1` in `monstats.txt` (so giving `brute3` `minion1 = goatman3` gave Treehead Woodfist Goatmen minions).
    - **Fact 2:** Cloning a `monstats.txt` row (e.g., `brute3 → brute6` for Black Marsh) requires a 1-line HD model mapping (`"brute6": "brute2"`) in `data/hd/character/monsters.json` so D2R's HD renderer draws its 3D model.
27. **`Wither Armor` (`states.txt` `237`) & Custom HD `.particles` Overlays (Verified `v1.2.4`):**
    - **Fact 1:** Player Armor Break (`skillId = 66`, keeping internal key `Amplify Damage` for `.d2s`/`uniqueitems.txt` compatibility) uses `states.txt` ID `237` (`witherarmor`, `curse = ""` so it stacks alongside other curses, `overlay1 = wither_armor`, `onsound = castalia_wither_armor`, `ItemCastSound = ""`). Vanilla `states.txt` ID `9` (`amplifydamage`) stays untouched for Ravager monsters (`monumod 7`) cursing players. `bar_warcry_debuff` is `states.txt` ID `242`.
    - **Fact 2:** Custom HD overlays like `vfx_wither_armor.particles` (PopcornFX binary) pull their colors from uncompressed `44 + 256×16×4` RGBA8 gradient `.texture` files referenced inside the `.particles` file via exact-length lowercase paths + `dependencies.textures` in `data/hd/overlays/common/<name>.json`.
28. **Ghostly Champion `+50%` Phys Res & Minion `resDelta == 0` Pitfalls (Verified `v1.2.4`–`v1.2.5`):**
    - **Fact 1:** Ghostly Champions receive a hardcoded `+50%` Physical Resistance in D2R C++ (off Castalia's 35%-step grid, and `+1`/`+2` innate Phys Res monsters cross `>= 100%` into Physical Immune in NM/Hell). Guard snapping on `!(meta.flags & 4u)` (Incorporeal Physical Immune) instead of `ev->value < 100`, subtracting `15` for innate `≤ +1` and `50` for innate `+2`.
    - **Fact 2:** In `ApplyUniqueArchetypeStatRule`, always evaluate `ComputeExpectedResSteps` for all 6 resistance stats even when raw `resDelta == 0`, because minion major-resist tone-down (`+3→+2`, `+2→+1`) can make the clamped net delta non-zero even when raw deltas cancel.
29. **Co-Op `stamina` Desync & Server-Authoritative Discrete Fatigue Bands (Verified `v1.2.5`):**
    - **Fact:** D2R never broadcasts Player A's live `stamina` (`stat 10`) to Player B's client, and even locally `D2Client` only receives periodic `stamina` syncs. Registering `stat 10`/`11` as `StatRule` dependencies on `FRW (96)`/`IAS (93)`/`FCR (105)`/`FHR (99)`/`FBR (102)` caused continuous sprint rubber-banding and remote Co-Op animation desync. Always evaluate Stamina Fatigue on the server using discrete bands (`0..3` with `3%` upward hysteresis), drop `10`/`11` from `StatRule` dependencies, refresh explicitly on band transitions, and broadcast `(guid, band)` to all Co-Op peers (`messageId = 10`).
