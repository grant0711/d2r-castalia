# Castalia 3-Stage Deploy & Isolation Pipeline (`Alpha → Beta → Stable`)

## 1. Core Goal
Eliminate cross-contamination between active development, opt-in community playtesting, and stable player releases:

| Stage | Audience | Mod Folder (`-mod`) | Save & Launcher State | Backend / API | Distribution & Auto-Update |
|---|---|---|---|---|---|
| **Alpha** *(local WIP integration — `development` branch)* | **Dev only (local machine)** | `mods/castalia-alpha/` *(completely isolated from `mods/castalia/`)* | `~/.local/share/castalia-hub-alpha/` + `Saved Games/.../mods/castalia-alpha/` | **100% Local SQLite API (`127.0.0.1:8797`)** — local campaigns & local telemetry only (zero cloud traffic) | Built locally via `d2r-build-mod.py --mod-name castalia-alpha`; launched via `bin/d2r-launcher --alpha` |
| **Beta** *(next version — `master` branch, e.g. `v1.1.0-beta.1`)* | **Opt-in Beta Testers (cloud)** | `mods/castalia/` *(hot-swapped via Launcher's `versions/` cache, tagged `v1.1.0-beta.1`)* | Separate Launcher profile `solo_beta` / `solo_beta_expedition` + Beta campaigns *(never touches Stable saves!)* | Dedicated Cloudflare Worker `[env.beta]` (`castalia-campaign-hub-beta.d2rcastalia.workers.dev`) + `castalia-campaigns-beta` D1 ($0 extra) | GitHub **Pre-Release** (`prerelease: true`, tag `v1.1.0-beta.N`). **No Nexus Mods, no `#announcements`, no auto-update for Stable users.** Accessible only via explicit multi-step opt-in in Launcher Settings. |
| **Stable** *(current release — `release` branch, e.g. `v1.0.15`)* | **Everyone** | `mods/castalia/` | `~/.local/share/castalia-hub/` (`solo`, `solo_expedition`, Stable campaigns) | Production Cloudflare Worker (`castalia-campaign-hub.d2rcastalia.workers.dev`) + `castalia-campaigns` D1 | GitHub **Latest Release** (`prerelease: false`, tag `vX.Y.Z`). Auto-updates Launcher & Mod, deploys Compendium, uploads to Nexus Mods, posts to Discord `#announcements`. |

---

## 2. Git Branch & Promotion Flow (`development` → Alpha, `master` → Beta, `release` → Stable)

```mermaid
flowchart LR
  M["master (Beta — Cloud Pre-Release)"] -->|"branch off"| F["feat/* (Feature Branch)"]
  F -->|"merge for local Alpha testing"| D["development (Alpha — Local Integration)"]
  F -->|"merge when ready for Beta"| M
  M -.->|"auto-sync on push (GitHub Action)"| D
  M -->|"PR + Isolated Subagent Gate"| R["release (Stable Production)"]
  H["hotfix/* (Urgent Stable Fix)"] --> R
  R -.->|"back-merge"| M
```

- **Feature Branches (`feat/*`):** Always branched **off `master`**.
- **Alpha (`development` branch — Local WIP Integration):**
  - Merge one or more `feat/*` branches into `development` to playtest multiple concurrent WIP features together locally on `castalia-alpha`.
  - **Hard Rule: NEVER merge `development` into `master` directly.** Features graduate to Beta by merging their individual `feat/*` branch into `master`.
  - **Auto-Sync (`master → development`):** A lightweight GitHub Action (`.github/workflows/sync-development.yml`) automatically merges `master` into `development` on every push to `master` (if a WIP conflict occurs, it skips cleanly with a notice rather than blocking Beta).
  - **1-Command Purge / Reset:** `bin/d2r-release reset-dev` (confirmation-safe, `--force` optional) hard-resets `development` cleanly back to `origin/master` (`git reset --hard origin/master && git push --force-with-lease origin development`) whenever you want to discard abandoned WIP commits from Alpha.
- **Beta (`master` branch — Cloud Pre-Release):**
  - Merging a finished `feat/*` branch into `master` promotes it to Beta.
  - Running `bin/d2r-release prepare-beta <X.Y.Z-beta.N>` on `master` stages a **GitHub Pre-Release** (`--prerelease`) with `castalia-vX.Y.Z-beta.N.zip`, `.sha256`, and `difficulty-index-vX.Y.Z-beta.N.json`.
  - `.github/workflows/beta-publish.yml` deploys the **Beta Cloudflare Worker** (`wrangler deploy --env beta`), runs Beta D1 migrations, uploads `difficulty-index-vX.Y.Z-beta.N.json` to Beta D1, and posts a quiet note to **`#beta-testing` Discord** (never `#announcements`, never Nexus Mods, never `docs/site/latest.json`).
- **Stable (`release` branch — Production):**
  - Unchanged gated flow (`PR master → release` + `release-pr-gate` + isolated reviewer subagent).
  - Promotes to GitHub Latest Release (`prerelease: false`), deploys production Worker, updates Compendium, uploads to Nexus Mods, posts to `#announcements`.
- **Hotfixes (`hotfix/*` off `release` → `release` → `master` → `development`):**
  - Cut `hotfix/<slug>` off `release`, fix & verify without pulling in Beta (`master`) work.
  - Run `bin/d2r-release prepare-hotfix patch` on `hotfix/*` → bumps Stable patch version, stages Draft Release, opens `PR hotfix/* → release`.
  - After merging to `release`, back-merge `release → master` (keeping `master`'s Beta `mod_config.json` version and preserving the hotfix's `CHANGELOG.md` section) via `bin/d2r-release sync-back` or an auto back-merge PR. Never cherry-pick alone, so `release` remains a true git ancestor of `master`.
  - Pushing the back-merge to `master` automatically triggers `.github/workflows/sync-development.yml` (`master → development`), propagating the hotfix to Alpha automatically.

---

## 3. Deep Dive: Stage-by-Stage Isolation

### Stage 1: Alpha (100% Local Isolation for Dev)
1. **Isolated D2R Mod Directory (`mods/castalia-alpha/`):**
   - Add `--mod-name castalia-alpha` (or `CASTALIA_MOD_NAME=castalia-alpha`) to `bin/d2r-build-mod.py` and `bin/d2r-class`.
   - Builds into `game/Diablo II Resurrected/mods/castalia-alpha/castalia-alpha.mpq/` instead of touching `mods/castalia/`.
   - D2R automatically isolates saves under `Saved Games/Diablo II Resurrected/mods/castalia-alpha/`.
   - **Result:** Work mid-surgery on `v1.2` in `castalia-alpha` while still joining a `v1.0.15` Stable co-op night or `v1.1.0-beta.1` playtest with **zero rebuilds and zero save conflicts**.
2. **Isolated Launcher Instance (`bin/d2r-launcher --alpha`):**
   - Automatically uses:
     - `--data-dir ~/.local/share/castalia-hub-alpha` (separate `config.json`, `campaigns.db`, `tokens.json`, `profiles/`)
     - `--port 8798` (UI) and local SQLite API on `127.0.0.1:8797`
     - Launches D2R with `-mod castalia-alpha -txt`
     - Visual purple **`ALPHA LOCAL`** banner in the Launcher header.
   - **100% Local Telemetry & Campaigns:** Alpha never sends any telemetry or campaign traffic to the cloud (`127.0.0.1:8797` only), keeping a strict, zero-leak boundary between Alpha experiments and cloud Beta/Stable data.

### Stage 2: Beta (Opt-In Cloud Testing)
1. **Deliberate Multi-Click Opt-In (Zero Accidental Entry):**
   - Hidden inside **Settings → Advanced / Release Channel** (collapsed by default):
     1. Click **"Advanced / Beta Testing"** expander.
     2. Toggle **"Enable Beta Channel (Opt-In)"** → opens a confirmation modal explaining that Beta has upcoming changes/bugs, Stable characters stay safe in isolated profiles, and switching back is 1 click.
     3. Require clicking **"I Understand — Switch to Beta"**.
   - While in Beta mode, display an amber **`BETA CHANNEL (v1.1.0-beta.1)`** pill in the top bar with a 1-click **"Return to Stable"** button.
2. **Save & Campaign Isolation:**
   - **Solo Beta Saves:** Stored in `profiles/solo_beta/` and `profiles/solo_beta_expedition/`, plus a 1-click **"Clone a Stable character into Beta"** button.
   - **Co-Op Beta Campaigns:** Routed to `[env.beta]` (`castalia-campaign-hub-beta.d2rcastalia.workers.dev`), so Beta campaigns never clutter the Stable Campaign Browser or ping Stable Discord channels.
3. **Cloudflare Worker `[env.beta]` (`worker/wrangler.toml`, $0 extra):**
   - Second Worker environment + `castalia-campaigns-beta` D1 database (Cloudflare bills on total account usage, not per Worker/DB).
   - Lets you deploy and battle-test **Worker API changes, D1 migrations (like `difficulty_index_snapshots`), and Telemetry Dashboard charts** in Beta before touching Production.
   - Beta Telemetry Dashboard lives at `https://castalia-campaign-hub-beta.d2rcastalia.workers.dev/admin/telemetry`.
4. **GitHub Pre-Releases (`prerelease: true`):**
   - `list_github_releases()` in `castalia_hub/core.py` filters `prerelease == False` in Stable mode, and includes `prerelease == True` in Beta mode.
   - Switching between Beta and Stable hot-swaps `mods/castalia/` from the Launcher's `versions/` cache in <2 seconds.

### Stage 3: Stable (`release`)
- Default for 100% of users; auto-updates only from `prerelease: false` releases (`docs/site/latest.json`).
- Uses `mods/castalia/`, `~/.local/share/castalia-hub/`, and production `castalia-campaign-hub.d2rcastalia.workers.dev`.

---

## 4. Phased Implementation Checklist

1. **Phase 1 — Alpha Local Isolation & `development` Branch:**
   - Create `development` branch from `master` + add `bin/d2r-release reset-dev` + `.github/workflows/sync-development.yml` (`master → development` auto-sync).
   - Add `bin/d2r-release prepare-hotfix` + `sync-back` for `hotfix/* → release → master → development`.
   - Add `--mod-name` support to `bin/d2r-build-mod.py` (`mods/castalia-alpha/`).
   - Add `--alpha` mode to `bin/d2r-launcher` (`~/.local/share/castalia-hub-alpha/`, port `8798`, local-only API `8797`, `-mod castalia-alpha`, purple `ALPHA LOCAL` header badge).
2. **Phase 2 — Cloud Beta Infrastructure (`master` → `[env.beta]`):**
   - Add `[env.beta]` to `worker/wrangler.toml` + provision `castalia-campaigns-beta` D1 + set secrets.
   - Add `bin/d2r-release prepare-beta <X.Y.Z-beta.N>` and `.github/workflows/beta-publish.yml` (publishes GitHub Pre-Release, deploys `[env.beta]` Worker, uploads `difficulty-index`, posts to `#beta-testing` webhook).
3. **Phase 3 — Launcher Opt-In Beta Channel UX:**
   - Add `release_channel` (`"stable" | "beta"`) in `castalia_hub/core.py` with isolated `solo_beta` / `solo_beta_expedition` profiles, 1-click "Clone Stable Char to Beta", prerelease-aware `list_github_releases()`, and multi-click confirmation modal in `castalia_hub/static/index.html`.
