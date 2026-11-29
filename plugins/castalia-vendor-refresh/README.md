# Castalia Vendor Stock Refresh (Pinned Upstream Adapter)

Pinned integration of **[RuffDood/RuffnecKk-D2RLoader-Suite](https://github.com/RuffDood/RuffnecKk-D2RLoader-Suite)** (`plugins/vendor-stock-refresh`, MIT License) for Castalia co-op and Expedition Mode.

## What Castalia Adds
- **5-second cooldown (`cooldown_5s.patch`)** enforced on both client and server for normal Town Vendor stock refreshes (leaving Gambling Refresh instant).
- Allows co-op parties planning in Town to cycle Charsi / Akara / Drognan / Ormus / Larzuk inventory without forcing every player to leave Town.

## Attribution & License
Upstream code is Copyright (c) 2026 RuffnecKk and contributors, licensed under the MIT License (`LICENSE_UPSTREAM_MIT`). Upstream source is never vendored into Castalia; it is fetched at the exact SHA pinned in `UPSTREAM_PIN.json` during CI builds.
