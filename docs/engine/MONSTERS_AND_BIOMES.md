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
3. **5-Act Elemental Meta & Honest Checks (Normal Baseline):**
   - **Act 1 (Moor & Monastery — 45% Neutral):** Welcoming onboarding Act; **Physical** (Skeletons) & **Fire** (Zombies) shine. *Checks:* Ghosts (`150%` Phys, indoor), Brutes (`Phys`), Fallen Shamans (`Fire`), Undead (`Pois`).
   - **Act 2 (Desert & Tombs — 12% Neutral):** **Cold** reigns (`23%` Weak: Scarabs, Desert Huntresses, Night/Hell Slingers). *Checks:* Claw Vipers (`Very Res Cold`), Blunderbores (`Phys`), Scarabs (`Ltng`), Unravelers (`Very Res Mag`).
   - **Act 3 (Jungle & Kurast — 16% Neutral):** **Lightning** reigns (`25%` Weak: Zakarum Zealots/Hierophants, Thorn Hulks, Mosquitoes, Swamp Dwellers, Fiends). *Checks:* Gloams & Scarabs (`Very Res Ltng`), Gloombats (`Res Ltng`), Zakarum Zealots/Hierophants & Unravelers (`Res/Very Res Mag`, 11% of Act 3).
   - **Act 4 (Hell & Chaos — 21% Neutral, 0% Fire Weak):** **Cold** (`28%`) and **Magic** (`28%`) reign. *Checks:* Oblivion Knights (`Very Res Cold`), Venom Lords & Doom Knights (`Fire`), Burning Souls & Abyss Knights (`Ltng`), Urdars & Finger Mages (`Phys`).
   - **Act 5 (Mount Arreat — 5% Neutral):** **Fire** (`35%`), **Magic** (`22%`), and **Poison** (`11%`) reign into a **Cold Wall** (`35%` Cold Res). *Checks:* Overseers & Ancients (`Fire`), WSK Witches (`Res Mag`), Blood Lords & Siege Beasts (`Very Res Phys`).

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
