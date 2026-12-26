# Castalia — Monster, Biome & Difficulty Design Contract

Single source of truth for **every monster, zone, and difficulty modification** in [`tools/mod_builder/monsters.py`](file:///home/grant/games/d2r/tools/mod_builder/monsters.py), enforced by [`tests/test_monster_invariants.py`](file:///home/grant/games/d2r/tests/test_monster_invariants.py) and audited via [`bin/d2r-zone-difficulty`](file:///home/grant/games/d2r/bin/d2r-zone-difficulty).

---

## 1. Hard Resistance & Biome Rules (Never Violate)
1. **Strict 2-Step Resistance Grid (`±35%` / `±70%`):**
   - Difficulty baselines: **Normal `5%`**, **Nightmare `15%`**, **Hell `25%`**.
   - Every progression monster may ONLY shift an element by **`-70%`** (*Very Weak*), **`-35%`** (*Weak*), **`0%`** (*Neutral*), **`+35%`** (*Res*), or **`+70%`** (*Very Res*), capped at **`95%`** in Hell (exact parity with player `+Max Res` cap; zero player elemental/sunder pierce; zero accidental elemental immunities).
   - **Sole Immunity Exception:** Incorporeal Ghosts (`wraith1..9`) and Insect Swarms (`swarm1..5`) have unbreakable **`ResDm = 150%`** (*Immune to Physical*) across Normal, Nightmare, and Hell.
   - **Cold Chill Rule:** Cold-Resistant monsters have `coldeffect = 0`.
2. **Diegetic Biology First:**
   - Never break a monster's visual/attack identity to pad an Act total (e.g., *Gloombats* deal Lightning and resist Lightning; *Spear Cats* throw chilled javelins and stay Neutral; *Snow Yetis / Frozen Horrors* stay strictly inside ice caves; *Ghosts* stay strictly indoors; *Burial Grounds* stays pure undead).
3. **5-Act Elemental Meta & Honest Checks (Normal Baseline, live `levels.txt` slot-weighted):**
   - **Act 1 (Moor & Monastery — 43% Neutral):** Welcoming onboarding Act; **Physical** (`15%` Weak) & **Fire** (`12%` Weak) shine. *Checks:* Ghosts (`150%` Phys, indoor), Brutes (`Res: Phys`), Fallen Shamans (`Fire`), Undead (`Pois`, `27%`).
   - **Act 2 (Desert & Tombs — 16% Neutral):** **Cold** (`20%` Weak) & **Physical** (`17%` Weak) lead. *Checks:* Claw Vipers (`Res: Cold++`), Blunderbores (`Phys`), Scarabs (`Res: Ltng++`, `20%`), Unravelers (`Res: Mag++`, `15%`).
   - **Act 3 (Jungle & Kurast — 16% Neutral):** **Lightning** (`19%` Weak) & **Physical** (`18%` Weak) lead. *Checks:* Gloams & Scarabs (`Res: Ltng++`), Gloombats & Fiends (`Res: Ltng`, `14%`), Zakarum Zealots/Hierophants & Unravelers (`Res/Res++ Mag`, `12%`).
   - **Act 4 (Hell & Chaos — 21% Neutral, 0% Fire Weak):** **Cold** (`29%` Weak) and **Magic** (`29%` Weak) reign. *Checks:* Oblivion Knights (`Res: Cold++`), Venom Lords & Doom Knights (`Fire`, `21%`), Burning Souls & Abyss Knights (`Ltng`, `29%`), Urdars & Finger Mages (`Phys`, `29%`).
   - **Act 5 (Mount Arreat — 12% Neutral):** **Fire** (`29%` Weak), **Magic** (`21%` Weak), and **Physical** (`16%` Weak) lead into a **Cold Wall** (`28%` Cold Res / `24%` `Res: Cold++`). *Checks:* Overseers & Ancients (`Fire`), WSK Witches (`Res: Mag`), Blood Lords (`Res: Phys++`) & Siege Beasts (`Res: Phys`).

---

## 2. The 4 Monster Archetypes (`monstats.txt` — Normal Baseline)
| Archetype | Pack Size (`Min–Max` / `Party`) | HP | Melee/Elem Dmg | AR | Crit % *(Van 5%)* | Speed | `Sk*lvl` Bonus *(Lvl 1→40)* |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Heavy Brutes** | `1–2` *(party `1–1`)* | `3.40x` | `1.70x` | `1.50x` | `10%` | `-1` *(<= van)* | `+1 → +4` |
| **Elite Infantry** | `2–4` *(party `1–2`; Scarabs `3–4 + 2–3p`)* | `2.50x` | `1.45x` | `1.40x` | `8%` | `0` | `+1 → +4` |
| **Arcane Casters** | `2–3` *(party `2–3`; Shamans vanilla)* | `2.15x` | `1.50x` | `1.35x` | `8%` | `0` | `+2 → +5` |
| **Swarmers** | **Vanilla `+1`** *(cap `4–5`)* | `1.30x` | `1.20x` | `1.25x` | `7%` *(Blowguns `12%`)* | `+2` | `+0 → +2` |
| **Optional Dungeons** | Half-sized elite packs | `1.20x` arch | `1.00–1.20x` | `1.20x` arch | arch | arch | arch |
| **Dedicated SuperUniques** | Boss class | arch | arch | arch | `12%` | arch | `+1` extra |
| **Quest Bosses** | Solo | `2.40–3.10x` | scaled | scaled | `14–15%` | scaled | Custom |
| **Act Bosses (Andariel–Baal)** | Solo | `2.75–3.00x` | `1.70–1.75x` | scaled | `15–18%` | Custom | Custom kits |

- **XP Multiplier:** `3.84x` on progression monsters (`mod_config.json` `normal_monster_xp_multiplier`) to keep 1–99 leveling smooth under lower zone density.
- **Defense (`AC`):** `1.15x` Normal / `1.25x` Nightmare / `1.35x` Hell.
- **Why modest swarmers + lower density:** Slightly larger swarmer packs (`+1` over vanilla, cap `4–5`) combined with reduced zone density create **localized overwhelming pockets** separated by readable tactical space — never wall-to-wall screen chaos.
- **Diegetic Archetype Equipment Bias (`treasureclass.py` + `monsters.py`, Option B):** On Regular, Champion, and Unique equipment rolls, all 4 archetypes split **50% Standard `Act X Equip` + 50% Archetype Gear** (auto-generated from `weapons.txt`/`armor.txt` matching the exact Act/Difficulty `ilvl` band; composes cleanly with `Skel` and `Opt` TCs): Heavy Brutes (`Brute` — 2H weapons, heavy/med plate, heavy shields/helms), Elite Infantry (`Infan` — 1H axes/maces/hammers/swords/clubs, shields, helms, light/med armor), Arcane Casters (`Cast` — staves, wands, scepters, orbs, circlets, heads, pelts, light robes), and Swarmers (`Swarm` — light armor, gloves, boots, belts, daggers, javelins, throwing arms, claws, bows). To compensate for smaller pack sizes (`1–2` Brutes, `2–3` Casters), regular `Brute` TCs shift `NoDrop → Equip` by **`2.5x`** (`4.0% → 9.9%` gear/kill) and `Cast` TCs by **`1.4x`** (`3.5% → 5.1%` gear/kill) while keeping the total TC denominator invariant — **Gold, Potions, Ammo, Gems, and Runes remain 100% untouched**.

---

## 3. Nightmare & Hell Scaling Contract (Zero Screen-Filled Chaos)
| Lever | Normal | Nightmare | Hell | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Zone Monster Composition** | Curated 5-Act | **100% Identical** | **100% Identical** | `mon1..N` copied verbatim to `nmon1..N` and `umon1..N` |
| **Zone Density (`MonDen`)** | Curated (`<= van`) | **`1.05x`** Normal (`<= van`) | **`1.10x`** Normal (`<= van`) | Zero `CROWD!` flags across all 122 zones |
| **Unique / Champ Packs** | Curated (`0–3U`) | **`+1U`** *(cap `4U`)* | **`+2U`** *(cap `5U`)* | `0U` intro zones become `1U` NM / `1–2U` Hell |
| **Extra HP Scaling** | `1.00x` | `1.10x` | `1.20x` | Applied on top of archetype `hp_mult` |
| **Extra Damage Scaling** | `1.00x` | `1.08x` | `1.18x` | Applies to `A1/A2/S1` and `El1..El3` |
| **Extra AR Scaling** | `1.00x` | `1.08x` | `1.15x` | Applies to `A1TH/A2TH/S1TH` |
| **AI Aggro Radius (`aidist`)** | `38` *(Boss `45`)* | `42` *(Boss `50`)* | `46` *(Boss `55`)* | Vanilla default is `35` |
| **AI Reaction Delay (`aidel`)** | Vanilla (`~15f`) | **`-15%`** (`~12f`, floor `5f`) | **`-25%`** (`~10f`, floor `5f`) | Sharper flanking & casting with zero extra clutter |
| **`MonsterSkillBonus`** | `+0` | **`+7`** | **`+14`** | Scales NM/Hell monster spells against 600–1,200 HP & 50–75% player resists (`difficultylevels.txt`) |
| **Unique / Champ Dmg Bonus** | `100%` | `110%` | `120%` | `difficultylevels.txt` |
| **Elite HP Bonuses (`monumod.txt`)** | Min `60%` / Ch `110%` / Uni `160%` | Min `70%` / Ch `130%` / Uni `190%` | Min `80%` / Ch `150%` / Uni `220%` | Moderated so already-tanky `2.5x–4.1x` base archetypes don't turn into `13x–27x` HP brick walls |
| **Terror Zones & Heralds** | **Disabled** | **Disabled** | **Disabled** | Empty `data/hd/global/excel/desecratedzones.json` + Launcher `Settings.json` lock (`Offline Desecrated Zones Enabled = 0`) |

---

## 4. Unique Archetype Director, SuperUniques & Armor Break (`v1.2.x`)
- **11 Semantic Unique Archetypes (`tools/mod_builder/unique_archetypes.py` + `archetype_balance.json`):** Random Uniques route through `monumod 30` (`EncounterService::decideAura`, suppressing visual auras) and roll 1 archetype from their family's diegetic pool (`Cinderborn`, `Frostbound`, `Stormcaller`, `Plaguebearer`, `Juggernaut`, `Ravager`, `Hexweaver`, `Blooddrinker`, `Spellbreaker`, `Berserker`, `Marksman`). Balance values hot-reload from `castalia-archetypes.json` via `/reloadarchetypes` with **`+12%` per extra player** Co-Op/`/players` scaling.
- **66 Curated Dual-Archetype SuperUniques:** Every SuperUnique stacks 2 curated archetypes in canonical priority order with **`+20%` Max HP** (`superunique_hp_pct = 120`, combining cleanly with Plaguebearer's `80%` → `96%`), **uncapped combined Enhanced Damage**, and `speed_cap` (`80 / 95 / 110`).
- **Minion Inheritance:** Pack minions inherit a **`50%` echo** of scaling boons, **1-step toned-down major resistances** (`+3 → +2`, `+2 → +1`) while keeping `+1` resists and full archetype busts intact, plus **Ravager Cursed (`Amplify Damage`)** on hit; leader-only auras, Crushing Blow, Open Wounds, and Multishot are skipped.
- **Strict Physical Floor, Ghostly Snap & Armor Break:**
  - Physical weakness is capped at **`-1` Tier (`-35%` delta)** (`Weak: Phys` max — never `Weak: Phys--`).
  - Ghostly Champions' hardcoded `+50%` Phys Res snaps cleanly onto the 35%-step grid (`-15%` for innate `≤ +1`, `-50%` for innate `+2`, guarded on `!(meta.flags & 4u)` so Incorporeal Immunes stay immune).
  - **Armor Break Floor:** `Wither Armor` (2 Tiers, `-70%`, non-curse `states.txt` ID `237`) and `Taunt` / `War Cry` / `Decrepify` (1 Tier, `-35%`) strip bonus Physical Resistance down to Neutral (`diffBase`) and never push Neutral/Weak monsters lower. Archetype resistances clamp *before* Armor Break so `Res: Phys++` always strips cleanly.
- **Live Active Monster HUD:** Unified Host + Joiner subline (`Fire → Cold → Ltng → Pois → Phys → Mag`, 6-color grammar matching Gems & Conduit Staves) synced via `messageId = 7` & `8`.
