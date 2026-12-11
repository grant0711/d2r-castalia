# Plan: Castalia Core — Hidden Inventory Column (`gridX = 11`) & Always-On Hidden Auras

**Status:** Live-prototyped and verified in `mods/castalia-dev/` (`FINALAGAIN`, `TESTMIGHT`, `TESTSTAM`, `TESTSTAM3`). Ready to formalize into `tools/mod_builder/` when scheduled.

---

## 1. Empirically Verified D2R Engine Facts

Every claim below was verified in live D2R (`mods/castalia-dev/`) on 2026-12-10:

1. **Hidden 11th Inventory Column (`gridX = 11`, UI kept at `10 × 4`):**
   - Setting `gridX = 11` in `inventory.txt` while keeping the HD UI grid `10 × 4` makes column `10` (`x = 10, y = 0..3`) **100% unclickable and unhoverable**.
   - D2R saves and reloads items at `x = 10` cleanly in `.d2s`.
   - Because all 4 cells (`y = 0..3`) are occupied by `1×1` charms, looted/bought items can **never** overflow into column 10; items in column 10 can never be dropped on death, sold, cubed, or moved.
2. **Pixel-Perfect Visual Masking (Zero Blue Bleed):**
   - Transparent `98×98` RGBA sprite (`castalia_hidden.sprite`) hides the charm icons.
   - `InventoryGridWidget`'s occupied-slot blue highlight still bleeds past the right border unless masked in **`playerinventoryexpansionlayouthd.json`** (NOT `playerinventoryoriginallayouthd.json`).
   - Appending an `ImageWidget` (`castalia_col10_mask`) cropped from vanilla `PANEL\Inventory\Background.sprite` at **`rect: { x: 1071, y: 897, width: 91, height: 392 }`** eliminates 100% of blue bleed with pixel-perfect right-border alignment.
3. **Auto-Identified Unique Spawning via `charstats.txt`:**
   - Setting `item1..4 = cc1..cc4` with `item1..4quality = 7` (Unique) in `charstats.txt` spawns all 4 Unique charms **already identified** into column 10 (`x = 10, y = 0..3`) on every brand-new character created in-game (D2R packs starting inventory right-to-left).
   - **Critical rule:** `uniqueitems.txt` MUST have `spawnable = 1` (and `nolimit = 1`, `lvl = 1`, `rarity = 1`) for `charstats.txt` / Cube to instantiate the Unique, while `misc.txt` keeps `spawnable = 0` so monsters/chests never drop `cc1..cc4`.
4. **Both `item_aura` AND `itemevent` Work on Inventory Charms:**
   - Passive stats (`str`, `dex`, `vit`, etc.), `itemevent` triggers (`stun-fatigue`, `stun-reset`, etc.), and `item_aura` (`*ID 151`) all activate from charms in the inventory.
   - **1 `item_aura` per charm limit:** Two `aura` props on the *same* charm overwrite each other (only the last `aura` prop activates). Separate charms (`cc1`, `cc2`, `cc3`, `cc4`) run their `item_aura`s **simultaneously**.
   - Capacity with `gridX = 11`: **4 simultaneous hidden `item_aura`s + up to 44 other hidden props/events** (expandable to 8 charms / 8 `item_aura`s at `gridX = 12` if ever needed).
5. **No Global `item_aura` Tooltip Hiding Needed:**
   - Because players can never hover `cc1..cc4`, we do **not** need to blank `item_aura` (`*ID 151`) `descfunc` globally in `affixes.py`. Visible Uniques (e.g. **Azurewrath's Level 12 Sanctuary**) keep native vanilla aura tooltips with zero display-stat hacks.
6. **Strictly Self-Only Continuous Ticking Aura (`srvdofunc = 65`) + Zero-Skip Bypass:**
   - `srvdofunc = 65` with `aurafilter = 73729` (players only) and `aurarangecalc = 0` applies **strictly to the caster** (`dist == 0`) every `perdelay` frames (`perdelay = 15` = `0.6s`).
   - `SKILLS_SetAuraStat` skips writing any `aurastatcalc` that evaluates to `0`, leaving the last non-zero value stuck on the state.
   - **Verified bypass:** Pair a constant **`-50`** aura on one charm (`Stamina Fatigue Base`) with a dynamic **`50 - penalty`** aura on another charm (`Stamina Fatigue`). Since `50 - penalty` is always strictly positive (`+10..+50`), it never evaluates to `0`, updates smoothly every `0.6s`, and cancels to exact **`0%`** when rested (`>= 65%` stamina) or under Barbarian `Bloodlust`.

---

## 2. Implementation Checklist (When Ready to Build)

### A. Permanent Mod Assets (`tools/mod_builder/` + static assets)
- [ ] **Sprites:** Commit `castalia_hidden.sprite` (`98×98` transparent) and `castalia_col10_mask.sprite` + `castalia_col10_mask.lowend.sprite` (`91×392` cropped from vanilla `PANEL\Inventory\Background.sprite` at `(1071, 897)`) into `tools/mod_builder/assets/` and copy into `data/hd/global/ui/panel/inventory/` and `data/hd/items/misc/` during build.
- [ ] **HD Item Mapping (`items.json`):** Map `cc1..cc4` → `"misc/castalia_hidden"` in `data/hd/items/items.json`.
- [ ] **HD UI Layout (`playerinventoryexpansionlayouthd.json`):** Append the `castalia_col10_mask` `ImageWidget` at the end of `children`:
  ```json
  {
      "type": "ImageWidget", "name": "castalia_col10_mask",
      "fields": {
          "rect": { "x": 1071, "y": 897, "width": 91, "height": 392 },
          "filename": "PANEL\\Inventory\\castalia_col10_mask"
      }
  }
  ```
- [ ] **Excel Tables (`tools/mod_builder/`):**
  - `inventory.txt`: Set `gridX = 11` on `Amazon2` / `Paladin2` / etc. (all player expansion inventory rows, `10×4` → `11×4`).
  - `misc.txt`: Add `cc1..cc4` (`type = schar`, `invwidth = 1`, `invheight = 1`, `spawnable = 0`, `unique = 1`, `quest = 10`, `invfile = castalia_hidden`, `nodrop/nosell` flags).
  - `uniqueitems.txt`: Add `Castalia Core I..IV` (`spawnable = 1`, `nolimit = 1`, `lvl = 1`, `rarity = 1`):
    - **`Castalia Core I` (`cc1`):** `aura = Velocity Scalar (1)`, `stun-fatigue = 100`, `stun-reset = 100`
    - **`Castalia Core II` (`cc2`):** `aura = Pal Corpse Reap (1)`
    - **`Castalia Core III` (`cc3`):** `aura = Velocity Scalar Base (1)` (`-50` constant offset on `FRW/IAS/FCR/FHR/FBR`)
    - **`Castalia Core IV` (`cc4`):** `aura = Elemental Conduit (1)` + static `-1` (or `-N` for busts) offsets on `passive_fire/ltng/cold_mastery`, `manarecoverybonus`, `damageresist`, `item_armor_percent`
  - `charstats.txt`: Place `cc1..cc4` in `item1..4` (`item1..4quality = 7`, `item1..4count = 1`) for all playable classes. *(Note: dual-slot starting classes hit the 10-item `charstats.txt` cap when adding 4 cores — decide whether to drop their 2× starter `vps` Stamina Potions or trim another starter slot.)*
  - `states.txt`: Register `velocity_scalar` (`aura = 1`), `velocity_scalar_base` (`aura = 1`), and `elemental_conduit` (`aura = 1`), all with zero overlay/sound.
  - `skills.txt`: Replace `Stamina Fatigue` with **`Velocity Scalar`** (`aura = 1, srvdofunc = 65, aurafilter = 73729, aurarangecalc = 0, perdelay = 15`, summing Stamina Fatigue + Conduction speed boons/busts around `+50`) + **`Velocity Scalar Base`** (`aurastatcalc1..5 = -50`), and add **`Elemental Conduit`** (`aura = 1, srvdofunc = 65, aurafilter = 73729, aurarangecalc = 0, perdelay = 15`).

### B. Cleanup of Superseded Workarounds
- [ ] **Strip gear-slot hidden `automagic`:** Remove hidden `Stamina Fatigue`, `Stun Fatigue/Reset`, and `Pal Corpse Reap` from `automagic.txt` Groups `320/321/324/325/326` (`tools/mod_builder/itemtypes_automagic.py`).
- [ ] **Strip Unique/Set armor injections:** Revert the hidden `Stamina/Stun Fatigue` and `Pal Corpse Reap` prop injections from `tools/mod_builder/locked_tables/uniqueitems.txt` and `setitems.txt`, giving `Marrowwalk` and all Unique/Set armor back their full prop budgets.
- [ ] **Restore vanilla `item_aura` tooltips & Azurewrath:**
  - Revert the global `item_aura` (`*ID 151`) `descfunc = ""` blanking in `tools/mod_builder/affixes.py`.
  - Restore **Level 12 Sanctuary** on `Azurewrath` in `locked_tables/uniqueitems.txt` (keeping the other 13 Uniques + 1 Set stripped as decided).
- [ ] **Retire unused stats (optional):** `stamina-fatigue` and `stamina-fatigue-r` in `itemstatcost.txt`/`properties.txt` are no longer needed once `Stamina Fatigue` is a ticking `item_aura`.

### C. Legacy Save & Future-Update `.d2s` Auto-Sync
Because D2R bakes an item's rolled props into the `.d2s` bitstream at creation time:
- [ ] Generate a clean Lv 1 character after building `cc1..cc4` and extract the 4 engine-canonical item blobs (`tools/char_templates/core_cc1.bin .. core_cc4.bin`).
- [ ] Add a `sync_castalia_cores(d2s_path)` helper (shared by `bin/d2r-char` and `castalia_hub/core.py` on Launcher launch):
  - Inspects inventory items at `(x = 10, y = 0..3)` (or code `cc1..cc4`).
  - If missing or byte-different from the current `core_cc1..4.bin` (e.g. legacy campaign character or after a Castalia update adds new Core props), cleanly inserts/replaces those 4 items at `(x = 10, y = 0..3)` and recalculates the `.d2s` checksum.
  - Refresh `tools/char_templates/*.d2s` so all starter templates include `cc1..cc4`.

### D. Edge-Case Verification & Docs
- [ ] Check **Legacy graphics (`G` key)** (`playerinventoryexpansionlayout.json`) and **Controller UI** (`controller/playerinventoryexpansionlayouthd.json`) to see if they need matching masks.
- [ ] Add unit/invariant tests for `cc1..cc4` (`misc.txt`, `uniqueitems.txt`, `charstats.txt`, `skills.txt`, `states.txt`, and `sync_castalia_cores`).
- [ ] Fold permanent engine findings into [`docs/engine/STATS_AND_PITFALLS.md`](file:///home/grant/games/d2r/docs/engine/STATS_AND_PITFALLS.md) and [`docs/ARCHITECTURE.md`](file:///home/grant/games/d2r/docs/ARCHITECTURE.md), then delete this plan file.

---

## 3. New Design Possibilities Unlocked by Castalia Core

With 48 permanent, zero-UI-clutter hidden slots (and up to 4–8 simultaneous invisible `item_aura`s) on every character from Level 1:

1. **Skill-Transforming Unique & Set Items (Without Ugly Tooltips):**
   - Put a clean, readable custom stat on a Unique/Set item (e.g. `"Transforms Holy Fire into a chilling pulse"` or `"Redemption consumes corpses twice as fast"`), and gate a hidden `item_aura` or `auraevent` inside `Castalia Core` on `stat('<marker>'.accr) > 0`.
   - Zero hidden auras on player-visible gear, zero `"Level 1 An Evil Force When Equipped"` text, and full freedom to author build-defining Uniques.
2. **Clean Party-Wide State Decoders (e.g., Sorceress `Conduction Decoder`):**
   - Any party-wide buff (like `Conduction`) only needs to broadcast a tiny marker stat (`target0` / `goldlost`) from the caster; each party member's `Castalia Core` decodes it locally via a self-only `srvdofunc = 65` aura — eliminating hacks like `afterglow.json`'s `+1%` inactive elemental mastery.
3. **Continuous Real-Time Environmental & Resource Systems:**
   - Like real-time `Stamina Fatigue`, any system that reacts to live HP %, Mana %, Stamina %, Light Radius, or active class states can now tick cleanly every `0.4s–2.0s` without needing combat hit/attack triggers or gear-slot `automagic`.
4. **Future Class Reworks (`Amazon`, `Druid`, `Necromancer`):**
   - Gives upcoming class reworks reliable access to dual-aura mechanics, passive resource loops, and cross-skill state watchers without fighting `skills.txt` single-`srvdofunc` limitations or consuming Unique/Set item prop budgets.

---

## 4. Mercenary Parity — Co-Opting Mercenary Jewelry Slots (`neck`, `rrin`, `lrin`)

### Why Mercenaries Need Their Own Mechanism
- Mercenaries have no inventory grid (so `gridX = 11` charms cannot live on them).
- For mechanics like **Sorceress `Conduction`** (`afterglow.json`, `srvdofunc = 22` explicit radial `conduction_wave`), `sorc_conduction` only has 6 `aurastat` slots (already full with `target0`, `fire/ltng/cold mastery` with the `+1%` zero-skip hack, `target1`, and `goldlost`).
- To keep `Conduction`'s exact cast-to-radiate loop while **eliminating the `+1%` inactive elemental bleed** AND **granting the full extra boons of the active stance** to both **Players and Mercenaries**, Mercenaries also need a hidden carrier for the `Conduction Decoder` aura.

### Candidate Architecture: Co-Opting 3 of Castalia's 10 Mercenary Equip Slots
- Castalia **already** enables all 10 equipment slots on Mercenaries (`head`, `tors`, `rarm`, `larm`, `belt`, `feet`, `glov`, `neck`, `rrin`, `lrin`), so D2R `.d2s` loading, stat/aura activation, and death/revive persistence for those `BodyLoc`s are already proven.
- Rather than giving up all 6 extra slots, we keep **7 player-equippable Mercenary slots** (`head`, `tors`, `rarm`, `larm`, `belt`, `feet`, `glov`) and **co-opt just the 3 jewelry slots** — **`neck` (`2`), `rrin` (`6`), `lrin` (`7`)** — as hidden Mercenary Core slots:
  - Remove `slot_neck`, `slot_right_hand`, and `slot_left_hand` from `hirelinginventorypanelhd.json` (and patch/regenerate `panel\hireling\hirelingpanel.sprite` to erase the 3 decorative border boxes left behind where the amulet/ring slots used to sit).
  - Yields **3 simultaneous hidden `item_aura`s + up to 33 other hidden props/events** on every Mercenary (e.g., `Elemental Conduit`, `Velocity Scalar`, `Velocity Scalar Base`).
  - **Verified live (`DRU.d2s`):** All 3 simultaneous `item_aura`s activate cleanly while hidden, and a 120-byte `jf` bundle (`40` bytes × 3) splices into `.d2s` with byte-exact round-trip parity.

### Remaining Checks Before Building
1. **Migrate existing Mercenary jewelry (if any):** When first rolling out the Launcher `.d2s` sync, check if any existing character's Mercenary currently wears player-equipped rings/amulet in `BodyLoc 2/6/7` (move them to player stash/inventory or warn before overwriting).
2. **Newly Hired Mercenaries:** Because `charstats.txt` only spawns items on Players (not newly hired Mercenaries), a freshly hired Mercenary won't have the hidden `neck`/`rrin`/`lrin` Core items until the next Launcher `.d2s` sync (or an optional `castalia.dll` hook on hire if we want instant same-session parity).
3. **D2RLoader 1.4.1 Mercenary Re-Hire Drop (Verified & Resolved):** Confirmed live that D2RLoader 1.4.1 drops `neck/rrin/lrin` items on re-hire by default; disable this optional re-hire drop param in our mod-local `d2rloader.toml` override. *(Also confirmed live: all 3 simultaneous `item_aura`s activate cleanly on Mercenaries from `neck/rrin/lrin`.)*

### Summons Parity — Empirically Verified (`skills.txt` `sumskill`)
- **Proven Engine Rules (Live Tested on `AMA`/`NEC`/`DRU`):**
  - `monprop.txt` `aura` does **not** activate on player summons (`Wolves`, `Grizzly`, `Golems`, `Skeletons`).
  - `monequip.txt` `neck/rrin/lrin` does **not** activate auras on `Valkyrie`.
  - **`skills.txt` `sumskill1..5` DOES activate auras on every summon** (`Clay Golem`, `Fire Golem`, `Raise Skeleton`, `Spirit Wolf`, `Dire Wolf`, `Grizzly`, `Valkyrie`), with a hard limit of **1 active `sumskill` aura per summon** (later `sumskill` auras overwrite earlier ones).
- **Clean 1-Aura Solution (`Summon Conduit` — Zero `monprop`/`monequip`/`.d2s` Needed):**
  - Summons have no Mana (no `manarecoverybonus`) and cast on `A1` attack speed (no `FCR`), and players cannot inspect summon Advanced Stats — so writing `1` instead of `0` when inactive completely avoids the zero-skip bug with zero Base aura needed!
  - **Physical Summons (`Skeleton`, `Clay/Blood/Iron Golem`, `Dire Wolf`, `Grizzly`, `Valkyrie`):** 1 `sumskill` aura (`Summon Conduit — Physical`, 4 of 6 slots: `damageresist`, `item_armor_percent`, `item_fastermovevelocity`, `item_fastergethitrate`).
  - **Spirit Wolves (`Summon Conduit — Cold`):** Same 4 stats + `passive_cold_mastery` (5 of 6 slots; Spirit Wolves deal Cold melee damage in D2R 2.4+).
  - **Skeletal Mages (`Summon Conduit — Mage`):** All 6 slots (`passive_fire/ltng/cold_mastery`, `damageresist`, `item_armor_percent`, `item_fastermovevelocity`).
  - **Fire Golem & Druid Spirits (`Oak Sage`, etc.):** Keep their 1 native `sumskill` aura (`FireGolem`'s `Holy Fire` already scales radius with `Expansion` and tick speed with `Arc` under Fire `Conduction`).
  - **Revives & Converted Monsters:** Receive `sorc_conduction`'s inert integer markers (`target0`, `target1`, `goldlost`) cleanly with zero side effects and zero `+1%` bleed.




---

## 5. Semantic Channels & `Conduction` (`Elemental Conduit` + `Velocity Scalar`)

Rather than dedicating a separate `item_aura` pair to each individual skill, Castalia Core organizes dynamic stats into **reusable semantic channels** shared across players (`cc1..cc4`) and Mercenaries (`neck`, `rrin`, `lrin`):

### A. Channel Layout
- **`Velocity Scalar` (`cc1` + `cc3` Base `-50` / Merc `rrin` + `lrin`):**
  Universal animation-speed bus (`FRW`, `IAS`, `FCR`, `FHR`, `FBR`). Sums all negative contributors (Stamina Fatigue, Cryostasis FRW/FCR bust, future curses) and positive contributors (Conflagration FCR, Overcharge FRW/FHR/FBR, future adrenaline/Uniques) around `+50` (clamped `>= 1` so it never hits `0`, snapping cleanly to exact `0%` when neutral).
- **`Elemental Conduit` (`cc4` / Merc `neck` — static `-N` offsets via `Save Add`, no second Base aura needed):**
  - `aurastat1`: `passive_fire_mastery` (Conflagration Fire Dmg — `Save Add = 50`)
  - `aurastat2`: `passive_ltng_mastery` (Overcharge Ltng Dmg — `Save Add = 50`)
  - `aurastat3`: `passive_cold_mastery` (Cryostasis Cold Dmg — `Save Add = 50`)
  - `aurastat4`: `manarecoverybonus` (Conflagration Mana Regen)
  - `aurastat5`: `damageresist` (Cryostasis Phys DR boon / Conflagration Phys DR bust)
  - `aurastat6`: `item_armor_percent` (Cryostasis Def % boon / Overcharge Def % bust)
  *(Check `Save Add` for `manarecoverybonus`, `damageresist`, and `item_armor_percent` before locking static `-N` offsets.)*

### B. `Conduction` (`sorc_conduction`, `srvdofunc = 22`) Payload & Progression Curves
`Conduction` retains its exact explicit cast-to-radiate loop (`conduction_wave`) and broadcasts 5 clean integer payloads onto nearby Players and Mercenaries (zero `+1%` inactive mastery bleed):
- `aurastat1 = target0`: `stance_id * 1000 + (Expansion * T / 100)` (`1000` Fire / `2000` Ltng / `3000` Cold)
- `aurastat2 = target1`: `1 + (Stasis * T / 100)`
- `aurastat3 = goldlost`: `1 + (Arc * T / 100)`
- `aurastat4 = <inert_boon_payload>`: `P_boon = Stance_DR(lvl) * T / 100`
- `aurastat5 = <inert_bust_payload>`: `P_bust = Stance_DR(lvl) * B / 100`

**Locked Scaling Curves:**
- **Stance Elemental Damage (uncapped DR):** `S(lvl) = 5 + 42*(lvl-1)/(lvl+12)` (`+5%` @ L1 → `+22%` @ L10 → `+29%` @ L20 → `+33%` @ L27 → `+36%` @ L40; asymptote `+47%`)
- **`Conduction` Boon Transfer `T` (front-loaded DR, capped at `100%`):** `T(lvl) = min(100, 40 + 83*(lvl-1)/(lvl+6))` (`40%` @ L1 → `70%` @ L5 → `86%` @ L10 → `100%` @ L20+)
- **`Conduction` Bust Transfer `B` (linear to `0%` floor):** `B(lvl) = max(0, 100 - 75*(lvl-1)/19)` (`100%` @ L1 → `85%` @ L5 → `65%` @ L10 → `25%` @ L20 → **`0%` @ L27+**)
- **`Expansion` / `Stasis` / `Arc` (softer quadratic S-curve, transferring at `T%`):** `max(1, cap * lvl² / (lvl² + 49))` (`50%` of cap at `Lvl 7` instead of `Lvl 9`, keeping `Lvl 1` at `+1%` to prevent 1-pt dips):
  - `Lvl 5`: `+16%` Expansion / `+33%` Stasis / `+25%` Arc
  - `Lvl 7`: `+25%` Expansion / `+50%` Stasis / `+37%` Arc
  - `Lvl 15`: `+41%` Expansion / `+82%` Stasis / `+61%` Arc
  - `Lvl 20`: `+44%` Expansion / `+89%` Stasis / `+66%` Arc

### C. Worked Example — How `Expansion` & `Arc` Transfer onto Paladin Auras
Paladin aura formulas read transferred `Expansion` (`target0 % 1000`) and `Arc` (`goldlost - 1`) directly:
- **Party Aura Radius** (`Might`, `Redemption`, `Prayer`, `Vigor`, `Fanaticism`, `Conviction`, etc.): `base_radius * (100 + (exp_tr * 2) / 3) / 100`
- **Offensive Pulse Radius** (`Holy Fire`, `Holy Shock`, `Sanctuary`): `base_radius + (exp_tr * 4) / 50` subtiles
- **Pulse / Corpse Tick Speed** (`Holy Fire`, `Holy Shock`, `Sanctuary`, `Pal Corpse Reap`): `50 - (arc_tr * 15) / 75` frames (`2.00s` down to `1.40s`)

| Sorceress Profile | Transferred `Expansion` | Paladin Party Aura Radius *(e.g. L20 Redemption `35` sub / `23.3` yds)* | Offensive Pulse Radius | Transferred `Arc` | Paladin Pulse / Reap Tick (`50f` base) |
|---|---|---|---|---|---|
| **NM Dual-Ele** (`Cond L10 = 86%`, Passives `L7`) | **`+21%`** *(from `+25%`)* | **`+14%`** (`35 → 39` sub / `23.3 → 26.0` yds) | `+1` subtile | **`+31%`** *(from `+37%`)* | **`44f` (`1.76s`, `1.14×` rate)** |
| **Hell Endgame** (`Cond L20 = 100%`, Passives `L15`) | **`+41%`** *(from `+41%`)* | **`+27%`** (`35 → 44` sub / `23.3 → 29.3` yds) | `+3` subtiles | **`+61%`** *(from `+61%`)* | **`38f` (`1.52s`, `1.32×` rate)** |

### D. Worked Example — `Arc` Discrete Projectile / Hit Breakpoints (`FoH`, `Blessed Hammer`, `Zeal`, `Dragon Talon`)
Skills reading `goldlost - 1` (`COND_ARC`) unlock discrete bonus hits/bolts at `>= 25` (`+1` FoH Holy Bolt under Lightning Conduction, Blessed Hammer, Inferno/Charged Bolt Sentry shot, Shock Field tile), `>= 40` (`+1` Zeal swing / Dragon Talon kick), and `>= 55` (`+2` FoH Holy Bolts / Blessed Hammers / Sentry shots):

| `Conduction` Lvl | Breakpoint | Old (`lvl³` × linear `T`) | **New (`lvl²` × front-loaded `T`)** |
|---|---|---:|---:|
| **Lvl 5** *(40% → **70%**)* | `+1` FoH Bolt / Hammer (`>=25`) | `Arc Lvl 16` | **`Arc Lvl 7`** |
| | `+1` Zeal / Talon Hit (`>=40`) | *unreachable* | **`Arc Lvl 13`** |
| | `+2` FoH Bolts (`>=55`) | *unreachable* | *unreachable* |
| **Lvl 10** *(60% → **86%**)* | `+1` FoH Bolt / Hammer (`>=25`) | `Arc Lvl 10` | **`Arc Lvl 6`** |
| | `+1` Zeal / Talon Hit (`>=40`) | `Arc Lvl 19` | **`Arc Lvl 10`** |
| | `+2` FoH Bolts (`>=55`) | *unreachable* | **`Arc Lvl 17`** |
| **Lvl 15** *(80% → **95%**)* | `+1` FoH Bolt / Hammer (`>=25`) | `Arc Lvl 9` | **`Arc Lvl 6`** |
| | `+1` Zeal / Talon Hit (`>=40`) | `Arc Lvl 12` | **`Arc Lvl 9`** |
| | `+2` FoH Bolts (`>=55`) | `Arc Lvl 21` | **`Arc Lvl 13`** |
| **Lvl 20** *(100% → **100%**)* | `+1` FoH Bolt / Hammer (`>=25`) | `Arc Lvl 8` | **`Arc Lvl 5`** |
| | `+1` Zeal / Talon Hit (`>=40`) | `Arc Lvl 10` | **`Arc Lvl 8`** |
| | `+2` FoH Bolts (`>=55`) | `Arc Lvl 13` | **`Arc Lvl 12`** |

### E. QA Verification Reference — Exact Recipient Busts (`B(lvl) = max(0, 100 - 75*(lvl-1)/19)`)

**Stance `Lvl 10` (NM / Early Hell Dual-Element Sorc):**
| `Conduction` Lvl | Boon `T` | Bust `B` | Fire: Phys DR | Cold: FRW / FCR | Lightning: Def % |
|---:|---:|---:|---:|---:|---:|
| **1** | 40% | 100% | `-13%` | `-17%` / `-12%` | `-52%` |
| **5** | 70% | 85% | `-11%` | `-14%` / `-10%` | `-44%` |
| **10** | 86% | 65% | `-8%` | `-11%` / `-7%` | `-33%` |
| **15** | 95% | 45% | `-5%` | `-7%` / `-5%` | `-23%` |
| **20** | 100% | 25% | `-3%` | `-4%` / `-3%` | `-13%` |
| **25** | 100% | 6% | `0%` | `-1%` / `0%` | `-3%` |
| **27+** | 100% | **`0%`** | **`0%`** | **`0%` / `0%`** | **`0%`** |

**Stance `Lvl 20` (Maxed Endgame Stance):**
| `Conduction` Lvl | Boon `T` | Bust `B` | Fire: Phys DR | Cold: FRW / FCR | Lightning: Def % |
|---:|---:|---:|---:|---:|---:|
| **1** | 40% | 100% | `-25%` | `-30%` / `-20%` | `-100%` |
| **5** | 70% | 85% | `-21%` | `-25%` / `-17%` | `-85%` |
| **10** | 86% | 65% | `-16%` | `-19%` / `-13%` | `-65%` |
| **15** | 95% | 45% | `-11%` | `-13%` / `-9%` | `-45%` |
| **20** | 100% | 25% | `-6%` | `-7%` / `-5%` | `-25%` |
| **25** | 100% | 6% | `-1%` | `-1%` / `-1%` | `-6%` |
| **27+** | 100% | **`0%`** | **`0%`** | **`0%` / `0%`** | **`0%`** |





