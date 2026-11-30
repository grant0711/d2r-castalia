# Castalia Vendor Stock Refresh (Pinned Upstream Adapter)

Pinned integration of **[RuffDood/RuffnecKk-D2RLoader-Suite](https://github.com/RuffDood/RuffnecKk-D2RLoader-Suite)** (`plugins/vendor-stock-refresh`, MIT License) for Castalia co-op and Expedition Mode.

## What Castalia Adapts
- Patches `ValidateCompanion()` (`cooldown_5s.patch`) to load layouts/sprites directly from Castalia's bundled `castalia.mpq` (no separate sidecar `.mpq` required) and removes the strict `apiVersion` gate for D2RCore 1.3.1-beta compatibility.
- Normal Town Vendor stock refreshes are **instant** (no cooldown), letting co-op parties planning in Town cycle Charsi / Akara / Drognan / Ormus / Larzuk inventory without forcing everyone to leave Town.

## Attribution & License
Upstream code is Copyright (c) 2026 RuffnecKk and contributors, licensed under the MIT License (`LICENSE_UPSTREAM_MIT`). Upstream source is never vendored into Castalia; it is fetched at the exact SHA pinned in `UPSTREAM_PIN.json` during CI builds.
