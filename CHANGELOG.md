# Castalia Changelog

All notable releases of **Castalia** (`d2r-castalia`) are documented here.
Versioning follows **Save-Aware SemVer** (`vMAJOR.MINOR.PATCH` — see [docs/systems/RELEASE_MANAGEMENT.md](docs/systems/RELEASE_MANAGEMENT.md)):
- `🟢 Save-Compatible` (`PATCH`): Drop-in safe mid-campaign.
- `🟡 Save-Compatible (Respec Recommended)` (`MINOR`): New class/system additions; characters load cleanly.
- `🔴 New Campaign Required` (`MAJOR`): Save-schema breaking change (e.g., `CSvBits` isolation).

---

## [v1.2.12] - 2027-01-02

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### ✨ Highlights
- **Diegetic Magic Damage Feedback:** Every monster Magic spell and melee Magic strike now triggers a distinct arcane impact burst and chime so Magic threats are readable by sight and sound.
- **Arcane Caster Tuning:** Targeted enemy spellcaster adjustments across Acts 1–5 so casters stay threatening through Hell without off-screen instant kills.

### ⚖️ Balance & Gameplay
- **Pure-Magic & Hybrid Melee:** Wraiths now deal pure Magic melee damage with mana drain. Zakarum Zealots, Doom/Abyss Knights, and Succubi/Sirens now deal ~33% more melee damage split 50/50 Physical/Magic across all difficulties; Zealots no longer flee when outleveled.
- **Skeleton Mages & Tainted:** Increased Skeleton Mage cast frequency in all difficulties, increased Fire/Cold/Lightning Mage damage in Normal/Nightmare (Poison Mages in all difficulties), and increased Normal Tainted lightning damage.
- **Nightmare & Hell Casters:** Increased Fallen Shaman Fireballs (slight increase in Normal, larger in Nightmare/Hell), plus Nightmare/Hell Vampire Fireballs, Storm Caster bolts, and Frozen Horror Arctic Blast. Smoothed Gloam Chain Lightning across all difficulties to reduce instant-kill spikes.
- **True Magic Projectiles:** Converted Succubus/Siren Blood Stars and Abyss/Oblivion Knight Unholy Skulls from silent Physical to Magic damage, and added Fire/Ice impact bursts to Knight skulls.

### 🐛 Bug Fixes & Polish
- **Restored Monster Spells:** Fixed Unraveler Unholy Bolt and Frozen Horror Arctic Blast scaling after isolating them from Assassin skill collisions.

## [v1.2.11] - 2026-12-28

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### ✨ Highlights
- **Castalia Shared Stash Materials Tab:** Replaced all 23 deprecated vanilla slots with a custom 26-slot Castalia layout holding all 5 tiers of Healing & Mana Potions, all 3 tiers of Preparation Elixirs, Lockbox Keys, Soul Totems, and Identify Scrolls — all stackable and persisted cleanly across sessions.
- **Focused Chest Loot:** Chests now drop one larger guaranteed Gold pile alongside a tighter, higher-value loot pool featuring Gems, Runes, Jewelry, Healing & Mana Potions, Identify Scrolls, Elixirs, tier-matched Lockbox Keys, Soul Totems, and rarer Lockboxes.

### ⚖️ Balance & Gameplay
- **All Consumable Tiers at Vendors:** Health Potions, Mana Potions, Preparation Elixirs, Lockbox Keys, and Alchemical Grenades now stock every tier directly across Normal, Nightmare, and Hell — gated naturally by gold cost and stacking directly into the new Materials Tab.
- **Scarab Cold Vulnerability:** Reduced Scarab family innate Cold weakness from double-weak (`-70%`) to single-weak (`-35%`), so Spellbreaker Scarab minions now hold neutral Cold resistance.

### 🐛 Bug Fixes & Polish
- **Sorceress Tempo Pulses:** Fixed Sorceress Lightning, Cold, and Fire Wall tempo/slow pulses accidentally affecting Mercenaries and party allies; they now strictly target hostile enemies.
- **Lost City Slingers:** Isolated Act 2 Slinger gas clouds from player Choking Miasma potions so Slingers once again throw standard green poison clouds without knockback.

### 🖥️ Launcher & Co-Op
- **1-Click Campaign Upgrade:** Campaign Hosts can now upgrade an active Co-Op Campaign to the latest Castalia release directly from Host Controls in the Launcher.
- **Linux GPU Stability:** Hardened Vulkan graphics defaults to prevent driver device-lost freezes on older NVIDIA GPUs.

## [v1.2.10] - 2026-12-27

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### ✨ Highlights
- **Mercenary Rework (All 4 Acts):** Overhauled every mercenary across Acts 1, 2, 3, and 5 with distinct roles, custom skill icons, and full synergy scaling—including Fire, Cold, and Lightning Iron Wolves with 3-spell rotations and Act 2 Desert Mercenaries gaining Dodge alongside refreshed aura pools.
- **Veteran Bond Loyalty:** Mercenaries raised alongside you grow permanently stronger—up to 60 shared levels for up to +30% Life, +120% Defense, +120% Physical Damage, +30% Elemental Damage, and +6 All Skills (check anytime with `/merc`).
- **Soul Totems (Field Revival):** Act healers now stock 3 tiers of Vodun-inspired Soul Totems (*Lesser*, *Standard*, and *Greater*) with custom art and ritual audio to revive a fallen mercenary in the field.

### ⚖️ Balance & Gameplay
- **Act 1 & Act 5 Focus:** Act 1 Rogues drop curses for Inner Sight, Slow Missiles, and Critical Strike; Act 5 Barbarians drop Battle Orders and Iron Skin for focused 2H/1H combat and offensive auras.
- **Ravager Amplify Damage vs. Wither Armor:** Ravager and Cursed monsters now apply classic red Amplify Damage (-50% Physical Resist on players), cleanly separated from player Wither Armor's silver Armor Break overlay (-70% Physical Resist).

## [v1.2.9] - 2026-12-27

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### 🖥️ Launcher & Co-Op
- **In-App Delta "What's New" Release Notes:** The Castalia Launcher now displays player-facing patch notes directly inside the app — showing only the exact versions between your previous install and the new update (both as a pre-update preview and once automatically after updating).
- **Clickable Version History & Discord Link:** Click your installed version in the Launcher sidebar anytime to browse recent release notes or jump straight into the Castalia Discord for feedback and Co-Op parties.
- **Cleaner Release Announcements:** Standardized release note formatting across GitHub, Discord, Nexus Mods, and the Launcher so patch notes stay concise and never clip mid-sentence.

## [v1.2.8] - 2026-12-27

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Exclude internal Castalia/Merc Cores and Summoning Stone from Lockboxes; always refresh castalia-archetypes.json on Launcher updates; fix Summoning Stone 7/7 spawn and 3,500g/charge repair cost; sync equipped Charge Replenish live to client item tooltips and skill hotbars (Solo/Host + Co-Op Joiners).

## [v1.2.7] - 2026-12-27

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Lock deterministic magicprefix.txt and magicsuffix.txt row ordering across builds so saved Magic/Rare/Crafted items never shift affix names or Required Levels across releases.

## [v1.2.6] - 2026-12-26

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Added /ping in-game chat command and automatic 30-second Co-Op Joiner RTT/jitter logging in castalia.log to benchmark direct vs relay Co-Op latency, plus Compendium and documentation sync for v1.2.5+.

## [v1.2.5] - 2026-12-26

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Server-authoritative discrete Stamina Fatigue bands (Fresh/Winded/Fatigued/Exhausted) synced to Co-Op peers to eliminate sprint and melee/finisher desync; systemic Unique Archetype & SuperUnique lethality tuning (higher Normal ED on Ravager/Berserker/Juggernaut, +25% elemental/magic/poison archetype damage, uncapped dual-archetype SuperUnique ED, +12% per-player Co-Op scaling, +20% SuperUnique Max HP, and -1 Tier Physical weakness floor); and Ghostly Champion Phys Res grid snapping for +1/+2 innate Physical-resistant monsters in Nightmare/Hell.

## [v1.2.4] - 2026-12-22

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

- **Wither Armor & Conditional Armor Break Feedback:** Split player Armor Break out of monster `Amplify Damage` into a dedicated **Wither Armor** curse (custom curdled-blood overhead visual, armor-shatter audio, stacks alongside other curses, and only triggers against Physical-resistant monsters) while keeping `Amplify Damage` exclusively for Ravager monsters. Added a conditional armor-shatter sound effect (synced to Co-Op joiners) whenever `Taunt`, `War Cry`, or `Decrepify` strips a monster's Physical Resistance.
- **D2RLoader 1.4.2-beta Support:** Updated `castalia.dll` to PluginSDK 0.6.0 and enforced `D2RLoader 1.4.2-beta+` in Castalia Launcher for TCP/IP Co-Op parity.
- **Unique Archetypes, Minions, SuperUniques & Bosses:** Exaggerated archetype resistance tiers (`+3/+2/+1`) with clamp-first Armor Break and Ravager `-25%` FHR; snapped Ghostly Champions (`+50%` Phys Res) onto the strict 5-tier grid; unified minion inheritance (1-step toned-down major resists `+3→+2` / `+2→+1`, intact `+1` resists & busts, `50%` scaling boons, and Ravager minion Cursed); rebalanced all 66 SuperUniques and 18 Act/Quest Bosses onto the 5-level resistance grid with canonical archetype & HUD element ordering (`Fire → Cold → Ltng → Pois → Phys → Mag`).
- **Quality of Life & Compendium:** Aligned Den of Evil atmosphere with Act 1 caves and increased Brute spawn reliability; reordered Shared Stash Gems tab (`Ruby → Sapphire → Topaz → Emerald → Diamond → Amethyst → Skull`); added exact color-coded HUD previews and Signature Threat notes to the Compendium.

## [v1.2.3] - 2026-12-21

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Aligned all Fiend (batdemon) variants to Res: Ltng / Weak: Phys to match their lightning attack identity and Gloombats; updated Compendium Monsters HUD screenshots (Diamond Silver-White Phys), Act 2/3 biome percentages, Cruel obsidian-black color note, and cleaned up player-facing HUD copy.

## [v1.2.2] - 2026-12-20

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

- **95% Monster Resistance Parity & Zero-Spreadsheet Combat:** Shifted monster resistance baselines to `5% / 15% / 25%` (N/NM/Hell) with an exact `95%` Hell cap matching player `+Max Res` parity; added the **Armor Break Floor** (`Taunt`, `War Cry`, `Decrepify`, and `Amplify Damage` strip bonus Physical Resistance down to Neutral without pushing Neutral/Weak monsters lower) and concise Armor Break tooltips.
- **Elemental Conduit Staves & Curated 2-Skill Pairs:** Turned Long (`Fire Conduit`), Gnarled (`Cold Conduit`), and Battle (`Lightning Conduit`) staff lines into dedicated elemental conduits with colored badges, matching `+% Elemental Skill Damage` (including Early Normal tier), weighted `+Skill Tab` & `75%` single-resist affinity, and `rareprefix` alignment; fixed Sorceress `skilltab` prefix IDs (`3=Ltng, 4=Cold, 5=Fire`); capped automagic skill rolls at 2 with Early/Mid/Endgame curated pairs across Sorc/Pal/Bar/Ass.
- **Item Readability & Diegetic Colors:** Applied a 7-band `descpriority` tooltip hierarchy, enforced the 6-color diegetic affix tinting palette (preserving obsidian-black Cruel weapons), removed `+50% Damage to Undead` noise from Staves/Wands, excluded Staves from Knockback, capped vendor-shopped Cruel weapons at `300% ED` (reserving `267–399%` Magic Cruel for field drops), and allowed Hexweaver aura to stack cleanly with Ravager Amplify Damage.
- **Compendium Monsters Overhaul:** Added the "Read the Badge, Pick Your Tool" quick-start hero box, Tactical Encounter Pacing / Difficulty Index / 5-Act Biome Rework table, and Unified 6-Color Grammar appendix.

## [v1.2.1] - 2026-12-20

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Fixed vendor-purchased belts not expanding potion rows on hover (vendor belt clones now keep primary type='belt' + type2='vshp' and belt=5 for Plated/War/Colossus belts), fixed um1 blue Untempered Malus field drops (Charsi vendor-only + D2R 3.0 misc.txt de-collision), swapped Amethyst (Purple -> Magic) and Diamond (Silver-White -> Physical) for 1-to-1 6-color Gem/Archetype/HUD parity, and updated double-weakness HUD labels to Weak: X--.

## [v1.2.0] - 2026-12-20

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Unique Archetype Director (11 canonical archetypes + 50% minion inheritance), 66 Curated SuperUnique Dual-Archetypes, unified live Host/Joiner resistance HUD with strict ±35%/±70% grid & global -70% floor, /players N convergence with Co-Op scaling, snapped Physical debuffs (Amp -70%, Decrep/Taunt/War Cry -35%), and new Monsters strategy guide tab with in-game HUD screenshots.

## [v1.1.2] - 2026-12-19

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

- **Charge & Shield Slam Rubber-Banding Fix:** Suspended Stamina Fatigue's movement/attack speed penalty during active Charge and Shield Slam dashes (and cleanly re-applied it on exit) so both skills glide smoothly along their stamina-scaled speed curve from 100% down to 0% Stamina with zero threshold rubber-banding.

## [v1.1.1] - 2026-12-18

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

- **Inventory Auto-Sort Fix:** Fixed the Inventory Sort button stopping after leaving and recreating a game (and ensured Co-Op joiners wire the button reliably on join).
- **Charge & Shield Slam Polish:** Unified Paladin Charge and Barbarian Shield Slam on smooth stamina drain with zero rubber-banding, raised their 0%-stamina velocity floor from -10% to +40% so dashing always feels faster than running, fixed Concentrate mistakenly sharing Shield Slam's dash ID, and added the Charge dust kick-up overlay to Shield Slam.
- **Black Marsh Yeti Captains & Treehead Woodfist:** Gave Black Marsh its own Yeti variant leading Night Clan retinues while keeping Treehead Woodfist's Dark Wood pack vanilla.
- **Barbarian Taunt Rework:** Enraged monsters now gain +35% Physical Damage and +25% Attack & Move Speed while suffering -6% to -25% Physical Resistance (mutually exclusive with War Cry/curses) and -10% to -67% Attack Rating (4.0 + 0.5/lvl mana, 5s + 1s/lvl duration, 2s Warcry cooldown), with a crimson Bloodlust aura, subtle red tint, and grounded audio.

## [v1.1.0] - 2026-12-17

**Save Compatibility:** 🟡 Save-Compatible (Respec Recommended)

### 🎒 Inventory Auto-Sort
- **One-Click Inventory Sorting:** Added a satchel Sort button directly on the Inventory panel (plus a rebindable `Alt+S` hotkey and `/sort` command) that cleanly organizes your 10×4 inventory while leaving your Horadric Cube completely untouched.
- **Launcher Configuration:** Choose **Left First** or **Right First** packing and customize your category priority order in the Castalia Launcher (**Settings → Inventory Auto-Sort**). Changes apply live on your next sort — no game restart needed, and every player's personal layout works in Co-Op.

### 🌍 Biomes of Sanctuary
- **Curated 5-Act Ecosystems:** Every Act now features a distinct monster roster and elemental identity with readable strengths and weaknesses (±35% / ±70%) that stay consistent across Normal, Nightmare, and Hell.
- **Smoother Nightmare & Hell Progression:** Difficulty scales through sharper monster AI, stronger spells, denser packs, and extra Unique groups rather than sudden one-shot crit spikes. Terror Zones and Heralds are disabled to preserve the handcrafted Act 1–5 journey.
- **Diegetic Drops:** Brutes, Casters, and Swarmers lean toward fitting equipment drops (heavy armor/weapons from Brutes, staves/wands/circlets from Casters, light gear from Swarmers) without starving potions, gems, or runes.

### 👹 Unique Hulk Captains & Brute Rewards
- **No More 6-Brute Walls:** Unique Blood Lords, Yetis, Blunderbores/Urdars, Thorn Hulks, Corpse Spitters, and Snow Yetis now spawn as a single formidable **Hulk Captain** leading a retinue of local zone minions (Treehead Woodfist remains untouched).
- **Worth Fighting:** Heavy Brutes now award **+25% XP** and carry improved drop odds and item quality.

### ⚡ Stamina Polish & Barbarian Bloodlust
- **One Clean 50% Line:** Simplified Stamina management so Fatigue onset, 2× low-stamina recovery, Knockback, and Stun thresholds all share a single **50% Stamina** cutoff. Trimmed melee swing drain and reined in Swarm/Mosquito stamina-draining bites.
- **Charge & Shield Slam Fix:** Eliminated mid-charge rubber-banding when dashing across stamina thresholds.
- **Barbarian Bloodlust:** Active Bloodlust now keeps your Stamina from hitting zero (preventing forced walk animations), trades a steeper plateauing Life Drain for a stronger Bloodlust damage bonus, and shifts Exhaustion synergies more clearly toward low-stamina play.

## [v1.0.24] - 2026-12-16

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Vanilla-baseline Unique & Set reset with transparent global rules, 20s Self-Repair skill charge replenishment (active & swap), 4-second Mana & Life Recoup (50% cap), uncapped Missing-Life Enhanced Damage, True On-Block Shield & Gear Perks, Stand-Your-Ground (1.5s stationary), First-Hit Guard (4s untouched), and full Host + Joiner Co-Op parity.

## [v1.0.23] - 2026-12-15

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Combat Stamina Engine (weapon-weight swing drain, front-loaded recovery, Crossbow exemption, diminishing returns on Slower Stamina Drain, <33% Stamina Knockback gate, Stamina-on-Kill & true On-Block); 33-Rune shuffle (new r15 Vigorous rune, Truesight flat AR, Poise %AR); Potion & Elixir cooldown markers + simplified vanilla-style tooltips; Atmosphere & Immersion bundle (cave pupil dark adaptation, pure-black loading screens, per-Act HDR lighting passes, continuous Act 1 stage-1 progression, Harrogath alpine lighting + light snow flurry, all under one Atmosphere toggle); Abyss/Oblivion Knight cast fix.

## [v1.0.22] - 2026-12-13

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Hotfix: Prevents hidden Castalia Core charms from ever spilling into visible inventory on existing characters, and automatically removes & re-seats any misplaced Castalia Core charm back into hidden storage on game join.

## [v1.0.21] - 2026-12-13

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Fixes Andariel/Tyrael quest exit portals in Expedition Mode (T-011), adds player velocity debuff floors (FCR -50%, FRW -45%, IAS -35%, FHR/FBR -25%) so stacked Cryostasis + Stamina Fatigue stays playable, and moves starter kits, hidden Core Charms, and Expedition Summoning Stones to native runtime ItemService provisioning with unified Level 1–60+ inventory layouts and 3/5/7/9 Personal Stash rune/gem crafting kits.

## [v1.0.20] - 2026-12-12

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Hotfix: Restores the Expedition Mode Summoning Stone's name and inventory sprite so it no longer appears invisible or labeled 'An evil force'.

## [v1.0.19] - 2026-12-12

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Hotfix: fixed Lightning Nova & Frost Nova hitting monsters twice on a single wave, and restored the Expedition Summoning Stone's proper name and visible sprite on existing characters.

## [v1.0.18] - 2026-12-12

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Hotfix: restored Heart of Darkness per-zone weather & lighting table (levels.tsv) so towns stay calm and storms progress cleanly across each Act instead of falling back to default rain/thunder in Act 1 Town.

## [v1.0.17] - 2026-12-12

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Unified D2RL::StatService reactive engine for Sorceress Conduction (Players, Mercenaries & Summons) and Stamina Fatigue, Hidden Column-10 Castalia Core & 7-slot Mercenary UI with Solo/Host/Co-Op respawn re-arm, Dual-Aura Paladin Redemption & accelerated Sanctuary cadence, Sorceress Conduction/Stance DR overhaul & wider Nova/Frost Nova hitboxes, restored item_aura tooltips (Azurewrath), and Launcher SHA-256 manifest auto-heal.

## [v1.0.16] - 2026-12-10

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Fix Co-Op Host playit.gg tunnel restarting every 5 minutes during live sessions (fixed datetime.datetime.strptime call and removed mid-game tunnel refresh from Host heartbeats).

## [v1.0.15] - 2026-12-08

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Starter onboarding (Letter From the Departed Magister, expanded Lv1 kit, Corpsefire guaranteed drop), D2RLoader 1.4.1-beta ABI 5 upgrade (native 10g/lvl Vendor Refresh, 12% stationary gold pickup, Launcher 1.4.1-1.4.x safeguard), and in-game /n playtest notes.

## [v1.0.14] - 2026-12-06

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Automated Nexus Mods v3 release pipeline, decoupled Compendium Pages deploys, and refreshed Compendium & README overview.

## [v1.0.13] - 2026-12-06

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Co-Op Host & Join Overhaul: 1-click Multiplayer auto-open (ShowHost for Hosts, ShowBrowse + Direct Join for Joiners) with native D2RLoader state.json pre-fill & clean restore; required & isolated single-character Co-Op launching; distinct Open Party (8-player listed, auto-difficulty from character progression, live Host difficulty Joiner guard, streamlined roster-free UI) vs. Pilgrimage (per-launch auto-generated password with clipboard copy & Join Guide); automatic stale campaign cleanup (20m ghost-live demotion, 24h Host-only archive, 7d ephemeral purge, 30d dormant Pilgrimage archive); mod-local [d2rcore.*] isolation + startup crash recovery; 1-click Detect My IP with port 4000 probe; Quit Launcher lock while D2R is running & 180s background-tab watchdog fix; 5-minute non-town gate on post-session feedback banner.

## [v1.0.12] - 2026-12-06

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Add 25 Hz per-zone skill-ID, sequence & flow complexity telemetry (sk/sw/2^H/seq, including Paladin active/swapped auras) in castalia.dll and Castalia Launcher, plus 1.5s server-idle watchdog to flush final-zone telemetry on Save & Exit.

## [v1.0.11] - 2026-12-05

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Switch Assassin Shuriken to IAS-scaled S2 animation (scales with claws & Burst of Speed, 9f cap), tune Shuriken velocity (16->24), bounces (5->8 at Lv 20), and search radius scaling (15->20), and tune Paladin Blessed Hammer velocity (14->22), bounces (3->6 by Lv 25), and search radius (14).

## [v1.0.10] - 2026-12-05

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Fix Assassin Shuriken bouncing VFX (strip TrackReleasePointDefinitionComponent so bounces travel enemy-to-enemy), restore in-game Co-Op Host/Join Guide overlay in unified castalia.dll, and queue offline post-session syncs so transient network glitches never void Pilgrimage runs.

## [v1.0.9] - 2026-12-05

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Assassin Shuriken client missile visibility fix (anim=SC), heavy Blade Sentinel sawblade visual (expansion_bladefury_c), +50% flat damage & heavier velocity; unified castalia.dll with off-screen pRoomsNear Expedition WP/Summoning Stone fix and per-zone HP/MP/Stam telemetry; Launcher UX overhaul defaulting to Solo, Co-Op tab with public-lobby clarity, auto-start playit, live Host reachability check, and post-session feedback banner.

## [v1.0.8] - 2026-12-03

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Sorceress starter spell collision/mana/range fixes (Fire Bolt, Ice Bolt, Static Lance), early-game onboarding economy (3,500 starting gold, 350g Minor Potions, Level-1 Triumphant MAEK on Staves/Orbs, Level-1 Slotted 1-socket prefix & 2-socket Mechanist's), and Heart of Darkness Ambience deterministic Act 1 weather fix in Expedition Mode.

## [v1.0.7] - 2026-12-02

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Expedition Mode v0.5.2 boss quest portal fix & non-Expedition Summoning Stone isolation; disabled vanilla random rain in calm towns & Act 1 starter meadows; fixed flipped 3D vendor shields on Character Select screen; Launcher semver downgrade guard; polished Website Roadmap tab.

## [v1.0.6] - 2026-12-01

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### Changes
- Merge remote-tracking branch 'origin/release' (d773aa0)
- chore(launcher): remove Start Level/Act inputs from Create Campaign modal (f3bcd66)
- refactor(launcher): unify Open Party with Solo profiles (by Expedition Mode) and isolate Pilgrimage saves/stash (50480da)
- fix(launcher): prevent live save overwrite on swap, wait for D2R.exe on Windows, and add rolling .d2s backup & 1-click recovery (3574b61)
- chore(launcher): clarify free port-forward vs playit.gg Custom TCP in Host Tunnel tooltip (4cb5c28)
- chore(launcher): add playit.gg link and setup hover tooltip to Host Tunnel setting (7e2402b)
- feat(launcher): bundle automatic Host TCP Guard reserving ports 4000->4001 with loud preflight (a7fdcd8)
- chore(launcher): left-align EXPEDITION MODE checkbox on Solo Play card (b4852c9)
- chore(launcher): simplify Solo Play header and remove verbose profile description (c83fac4)
- chore(launcher): move + Create Campaign button from global topbar into Campaigns view (4cf8cc3)
- fix(launcher): make Windows Browse dialog TopMost/windowless and toast when Linux picker is missing (c7e57fe)
- feat(launcher): isolate Solo Expedition saves into profiles/solo_expedition/ and match EXPEDITION MODE tooltip (a1f63ec)
- chore(launcher): standardize Solo green launch buttons to ▶ Play (e4f8f88)
- chore(launcher): standardize green campaign launch buttons to ▶ Play (b14f29c)
- chore(launcher): remove verbose Level 1 starter kit banner from Create Character modal (3090220)
- chore(launcher): remove Heart of Darkness toggle from campaign view; always use personal Settings (default ON) (cc8159d)
- chore(launcher): keep Create Campaign submit button label static (898b0b9)
- chore(launcher): style Right Now preset button as ghost to match other time presets (581f689)
- feat(hub,worker,launcher): show Recruiting when seats open and Full when party is full (0e85109)
- chore(launcher): require non-empty campaign title on Create Campaign submit (2a3d0c0)
- feat(hub,worker): set next_session_utc to now when host goes live (730ffd2)
- chore(launcher): remove Tonight/Tomorrow 8 PM quick-pick buttons (cec5e51)
- feat(launcher): add hover ? tooltip next to EXPEDITION MODE in Create Campaign modal (0405ac8)
- chore(launcher): simplify Campaign Rules box to SHARED STASH and EXPEDITION MODE (f866f6e)
- chore(launcher): streamline Create Campaign modal (remove description/version picker, default to Open Party) (9dfdc6e)
- chore(launcher): clean up removed _defaultNextSessionLocal fallback in _utcIsoToTzInput (ab49b92)
- feat(launcher): replace datetime-local with 3-dropdown Day/Time/TZ picker, quick presets, and live preview (5aef6d0)
- chore(launcher): remove Schedule Label input from campaign create & schedule modals (825fd20)
- feat(launcher): add Right Now / +15m / +30m / +1h quick session time buttons to campaign modals (fec6bb7)

## [v1.0.5] - 2026-12-01

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Nightmare Pilgrimage drop-in rebalance (Lvl 44 start unlocking Merciless +81-100% ED on Charsi Exceptional bases, enriched 44-item tier3_normal.d2s starter kit with 535k gold & Expedition Summoning Stone), automatic global D2R keybinding capture & inheritance (.key/.keyo/.ctl/.ctlo) across new campaigns, and auto-deleting Discord campaign embeds when campaigns are deleted.

## [v1.0.4] - 2026-11-30

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Fix drop-in character creation & Launcher respec reading vanilla 1 skill/level instead of Castalia's 2 skills/level (now reads live castalia.mpq charstats.txt with Castalia fallback), auto-install castalia.mpq before opening character creation, and fix Windows CRLF path bug in vendor-refresh CI workflow.

## [v1.0.3] - 2026-11-30

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Heart of Darkness Ambience 1.6.1 overhaul (Act 1 true zone-by-zone darkness progression & bright lightning flashes, Canyon of the Magi Saharan red sandstorm, smooth 2.5s crossfades, subterranean low-pass muffled thunder & depth ambience), Light Radius base 8 (+10 gear stacking up to 18), Truesight Rune (r01: +Light Radius & AR) with Flawless/Perfect Gem amplification for Tier 1 r01/r03-r08 crafts, Sorceress BBE.cpp:834 ternary fix, and Castalia Launcher in-app verified self-update + clean pythonw.exe auto-exit & single-instance handoff.

## [v1.0.2] - 2026-11-29

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### Hotfix (v1.0.2)
- **Fix `cubemain.txt` Load Error on Windows Expedition Toggle:** Stopped `expedition.py` from rewriting the 112 MB `cubemain.txt` on every Expedition toggle/launch (making toggling 100x faster and preventing mid-write truncation) and switched all Expedition TSV writes to atomic `os.replace`.

## [v1.0.1] - 2026-11-29

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### Launcher & Windows Fixes (v1.0.1)
- **Windows Expedition Mode Fix:** Bundled `tools/mod_builder/expedition.py` and vanilla reference tables (`levels.txt`, `objects.txt`, `automap.txt`) in the Windows Launcher package so Expedition Mode characters (with the Summoning Stone) load cleanly on Windows.
- **1-Click Mod Update & Solo Auto-Update:** Added a sidebar **Update Mod** button and automatic mod version syncing on **Launch Solo**.
- **Clean Windows Upgrades:** `Launch Castalia.bat` and `CastaliaLauncher-Setup.exe` now automatically stop any stale background `pythonw.exe` Launcher process before starting or upgrading.
- **First-Launch Schema Migration Guard:** Excluded the active launch target profile from auto-archiving during a first-launch breaking-release upgrade.

## [v1.0.0] - 2026-11-29

**Save Compatibility:** 🔴 New Campaign Required (save schema changed)

### Headline Features (v1.0.0 Fresh Start)
- **Expedition Mode & Summoning Stone:** Optional locked campaign & solo ruleset disabling all 34 field Waypoints and equipping every fresh character with a 7-charge **Summoning Stone** (one-way 15-second Town-to-Field ally summon portal). Introduces the **Ascendant Expedition** top Hall of Heroes tier and automatic completed-Act Waypoint grant when cloning an Expedition character to Solo.
- **Heart of Darkness Ambience:** Progressive 0–100% per-zone atmospheric lighting and Act-specific storms (adapted from latedozer/Horror-mod, MIT), available as a simple client-side toggle with volume slider in the Launcher.
- **Town Vendor Stock Refresh:** Instant in-town vendor stock refresh button (adapted from RuffnecKk-D2RLoader-Suite, MIT).
- **Field-Drop Affix Overhaul & High Light Radius:** Hidden Vendor-vs-Field item split keeps town vendor odds balanced while monster field drops receive a 200% quadratic boost toward useful and top-tier affixes (including Light Radius, Stamina/Recovery, and Half Freeze). Added **Luminous** (+3 Light) & **Solar** (+4 Light) prefixes plus **of Radiance** (+3 Light) & **of the Sun** (+5 Light) suffixes to Shields and Body Armor.
- **Launcher & Save Schema v2:** Added custom-level Solo character creation, D2R character-name validation, reworked-only class selection, and automatic pre-1.0 save archiving to `profiles_archive/` on first launch.

## [v0.5.1] - 2026-11-28

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### Gameplay Fixes & Tuning
- **Paladin Auras on Mercenaries & Aura-Enchanted Monsters:** Fixed Aura Mana Devotion (`calc5`) returning `0%` on zero-mana units (`maxmana == 0`), restoring full aura power, Cold Damage, and character-page tooltip display on Act 2 Holy Freeze (and all 17 Paladin-aura) mercenaries & monsters.
- **Sorceress — Thunder Storm (`heavens_wrath`):** Removed `localdelay`/`globaldelay` (which `srvdofunc = 29` `periodic = 1` ticks re-armed on the server causing silent recast lockouts), cleared polluted target-aura columns from `Charged Bolt` (routing frenzy pulse to `Lightning`), fixed duration to 6.0s, increased mana cost (`90 + 4/lvl`), trimmed damage by ~10%, and tightened strike/chain radius by ~15%.
- **Thawing Elixirs:** Changed `thawing` state overlay from `korliccoldpierce` to `aura_resistcold` so it is visually distinct from Sorceress `Cryostasis`.

### Campaign Hub & Launcher
- **Three-State Live Discord Presence:** Distinguishes `🟢 LIVE — IN LOBBY`, `🟢 LIVE — IN GAME` (TCP/IP Host), and `🟠 LIVE — LOCAL GAME (NOT HOSTING)` (accidental Single-Player warning), plus live 30-second `.d2s` level and Act/Difficulty streaming to Discord.
- **Clone to Solo & Delete Solo Character:** Added one-way read-only **Clone to Solo** (renames `.d2s` to `<Name>_Solo` without touching campaign saves or Pilgrimage SHA-256) and **Delete** on Solo Play characters.
- **Bug Fixes:** Fixed Host **Kick** button using stale `rsvp_token` instead of `host_token`, and fixed NM/Hell drop-in starter gold & Horadric Cube gating.

## [v0.5.0] - 2026-11-28

**Save Compatibility:** 🟡 Save-Compatible (Respec Recommended)

All 4 Alpha classes (Paladin, Barbarian, Assassin, Sorceress — 120/120 skills) complete! Finalizes the Sorceress Cold tree (Frozen Orb Glacial Singularity capstone, Avalanche Knockback/Freeze surge with smooth snowstorm audio, Permafrost Cryostasis freeze field, Blizzard, Icicle Spear, custom HD icons), adds radiating party Conduction (zero solo double-dipping), unifies tri-elemental monster tempo (Fire -Phys Res, Cold gradual thaw, Lightning supercharge), aligns monster coldeffect with deterministic Cold affinities (+ ++ nameplate subtitles), reorders Sorceress tabs to Fire -> Cold -> Lightning, makes Assassin Shadow Bind non-curse, and balances Sorceress trees to 1.00x Fire / 1.15x Lightning / 0.85x Cold with 0.80x 60-pt hybrid parity.

## [v0.4.4] - 2026-11-28

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

### Changes
- docs: document 4 Pilgrimage brackets in LAUNCHER_SPEC (8496273)
- feat(pilgrimage): add Full, Normal-only, Nightmare-only, and Hell-only Pilgrimage brackets (ad55718)
- Merge feat/launcher-ux-and-host-toolkit: Pilgrimage/Open rulesets, split-stash, integrity checks, host toolkit (ece0a0b)
- feat(pilgrimage): add Host+Joiner .d2s SHA-256 continuity, LIVE gate, and rules UI (39761f8)
- feat(launcher): scope server-authoritative rules & chat_messages log hook to Host only (63da6fe)
- feat(launcher): enforce Pilgrimage vs Open Party d2rloader.toml & Settings.json rules with crash-safe restore (e42945f)
- feat(ui): group Create Campaign version selector by MAJOR.MINOR (e.g. v0.4.x) (65b0d82)
- feat(hub): add Pilgrimage vs Open Party campaign_mode with Host single-char lock and HoH gating (4bdb112)
- feat(ui): display stash mode pill and elapsed play time in Campaign Detail header (0d49d72)
- feat(telemetry): display top 3 castable/aura skills in build_summary (excluding passives) (5dcf8fb)
- feat(ui): gate Complete -> Hall of Heroes button on Host Hell Act 5 Q6 (Baal) completion (e459c7d)
- feat(hub): add locked shared_stash toggle (global vs isolated .d2i) and cumulative host elapsed play time (06bbb07)
- feat(launcher): TDD launcher UX & host toolkit (skill names, import+respec, folder picker, host reachability, tcp_guard) (4794614)
- feat(worker): bump Discord campaign embed to bottom of channel when going live (ccd65b8)

## [v0.4.3] - 2026-11-27

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Playtest #2 co-op & economy tuning + Windows Installer: increased gold pile multipliers (+15%: 2.75/4.6/8.0), added Act-scaled monster potion drops (Hybrid Option C: 10% Act Junk trickle + 1 guaranteed on Champs/Uniques + 2 on SuperUniques), tuned NoDrop on Champs/Uniques/SuperUniques/Act Bosses/Super Chests to preserve exact P1 solo means while scaling drops cleanly with party size (P2-P5), tier-scaled Crafted levelreq offsets (-8/-10/-12/-15/-19), smoothed Barrage (70% base / +40% exhausted) and Increased Speed (+19% at slvl 1 -> +43% at slvl 20), added CastaliaLauncher-Setup.exe Windows installer + returning-character auto-import + Discord next-session bump.

## [v0.4.2] - 2026-11-26

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Playtest #1 fixes & Drop-In co-op polish: fixed early Act 1 Blood Moor/Cold Plains white & cracked drops (itemratio.txt), calibrated Act 1 Drop-In gold to 10,000g at Lv 15, gated Horadric Cube on Host possession, added exact Host quest & waypoint cloning onto new Drop-In saves, added auto-bump of campaign version on Host launch for same-minor patch releases, auto-restore of solo saves on campaign exit, and automatic stale playit tunnel refresh on Go Live.

## [v0.4.1] - 2026-11-26

**Save Compatibility:** 🟢 Save-Compatible (drop-in safe mid-campaign)

Launcher UX & scheduling polish: added Host Edit Schedule modal with explicit GMT+/- timezone selector, pre-filled default session timestamps, live Discord embed updates with localized countdowns, and 1-click Add to Google Calendar links.

## [v0.4.0] - 2026-11-26

**Save Compatibility:** 🟡 Save-Compatible (Respec Recommended)

First public Alpha release of Castalia! Includes the Castalia Campaign Launcher (Windows x64 & Linux), live Cloudflare Campaign Hub, castalia-autohost.dll D2RLoader plugin, 4 reworked classes (Paladin, Barbarian, Assassin, Sorceress), zero-Runeword Gem+Rune Cube crafting, and the updated Compendium.

## [v0.3.0] - 2026-11-25

**Save Compatibility:** 🟢 Initial Versioned Baseline

### Included in Baseline
- **Core Economy & Crafting:** Zero-White equipment drops, 7 Gem/Skull families, 33 Semantic Runes, 7 Horadric Cube recipes (~394k rows; Runewords permanently disabled; zero player elemental/sunder pierce).
- **Global Combat Systems:** Martial Stamina & Stamina Fatigue, Global Stun Fatigue (`Smite`, `Charge`, `Shield Slam`), 5-Archetype Shield Damage & Durability progression.
- **Class Overhauls:** Paladin (30/30), Barbarian (30/30), Assassin (30/30), Sorceress (24/30 — Fire, Lightning, Stances, Cross-Tree Passives & 3-Passive Conduction).
- **Tooling & Compendium:** Unified declarative `spec_engine` + `bin/d2r-class`, `.d2s` Character Builder embedded in `docs/site/index.html`, and gated `release` branch pipeline.
