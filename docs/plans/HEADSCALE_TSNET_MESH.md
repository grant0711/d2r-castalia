# Zero-Config P2P Co-Op Mesh (`d2r-castalia.org` + `tsnet` Sidecar + Headscale)

> **Status:** Implementation Plan (Ready to Build — replaces `playit.gg` ~150–200 ms relay latency with ~40–55 ms direct P2P WireGuard UDP, with zero player setup).

---

## 1. Goal & Domain Architecture

Replace manual router port-forwarding and `playit.gg` (~150–200 ms Anycast TCP relay hops) with **zero-configuration direct P2P WireGuard UDP** (~40–55 ms) built directly into the Castalia Launcher.

Both **Hosts** and **Joiners** click **Launch Co-Op** with **zero setup**:
- No VPN client installation, no TUN/TAP driver, no Windows UAC/admin prompts, and no third-party accounts.
- End-to-end WireGuard encryption (`ChaCha20-Poly1305`) with strict per-campaign ACL isolation (`tag:camp-<id>` → TCP `4000` only).
- **Ephemeral per-session nodes** minted on launch and automatically torn down on exit (zero stale keys on disk, instant revocation on game exit or campaign kick).
- Seamless **Pilgrimage Host Rotation** and automatic fallback to `playit.gg` / Direct TCP `4000` if Headscale is unreachable.

### Domain Plan: `d2r-castalia.org` (Cloudflare Registrar)
Register **`d2r-castalia.org`** on Cloudflare Registrar (~`$10.11/yr` wholesale, free WHOIS privacy) and unify Castalia's public endpoints:

| Hostname | Target | Cloudflare Proxy | Purpose |
|---|---|---|---|
| `d2r-castalia.org` (`www` → apex) | GitHub Pages (`CNAME`) | DNS-only (GitHub HTTPS) | Public website, docs, Hall of Heroes, install guide |
| `api.d2r-castalia.org` | Cloudflare Worker (`castalia-campaign-hub`) | **Orange-cloud (Proxied)** | Campaign Hub REST API + D1 (existing `*.workers.dev` kept active for older Launchers) |
| `mesh.d2r-castalia.org` | 24/7 Headscale + Caddy VPS (`A` record) | **Gray-cloud (DNS-ONLY!)** | WireGuard control plane & NAT traversal broker |

> [!CAUTION]
> **NEVER enable Cloudflare orange-cloud proxy or `cloudflared` tunnel on `mesh.d2r-castalia.org`!**
> Cloudflare's HTTP proxy strips `Upgrade: tailscale-control-protocol` on `POST /ts2021`, breaking the Tailscale/Headscale Noise handshake. `mesh.d2r-castalia.org` **must** remain a DNS-only (gray-cloud) `A` record pointing directly at the VPS's static IPv4.

### Why Keep the Campaign Hub on Cloudflare Workers + D1 (Split from the VPS)
- **Blast-Radius Isolation:** If the Headscale VPS reboots or goes down, Campaigns, Pilgrimage SHA-256 verification, Hall of Heroes, Discord webhooks, and Telemetry remain 100% online on Cloudflare's `$0` edge, and the Launcher gracefully falls back to `playit.gg` / Direct TCP.
- **Zero Migration Risk:** Existing D1 data and older Launchers continue working uninterrupted while new Launchers adopt `api.d2r-castalia.org`.
- **Single-Purpose VPS:** The VPS runs only Headscale (~30 MB RAM) + Caddy (~20 MB RAM) and can be rebuilt or migrated between providers (Hetzner / DigitalOcean / Vultr / Oracle Always Free) in 5 minutes by copying one SQLite file and updating the `mesh.d2r-castalia.org` `A` record.

---

## 2. System Architecture, Security & Reliability Diagrams

### 2.1 Component Topology & Trust Boundaries
Shows how the 4 isolated zones fit together — **no game traffic ever touches the Cloudflare Worker or Headscale VPS**, and neither player exposes any OS port or LAN device.

```mermaid
flowchart TB
    subgraph CF["Cloudflare Edge ($0 Global — Always Online)"]
        GHP["d2r-castalia.org (GitHub Pages)"]
        API["api.d2r-castalia.org (Cloudflare Worker)"]
        D1["D1 Database (Campaigns, RSVPs, live_mesh_ip only)"]
        API <--> D1
    end

    subgraph VPS["Headscale VPS (Single-Purpose Appliance, ~50 MB RAM)"]
        CADDY["Caddy TLS :443 (mesh.d2r-castalia.org, Gray-Cloud DNS-Only)"]
        GATE["Admin API Gate (/api/v1/* requires X-Castalia-Worker-Secret + Bearer)"]
        HS["Headscale Control Plane (SQLite + Dynamic ACLs, Ephemeral Nodes)"]
        CADDY -- "Noise /ts2021" --> HS
        CADDY -- "/api/v1/*" --> GATE
        GATE --> HS
    end

    subgraph DERP["Tailscale Public DERP Relays ($0 Fallback)"]
        RELAY["Regional Encrypted Relays (Chicago, Dallas, NYC, etc.)"]
    end

    subgraph HOST["Host PC (Zero UAC / Userspace Only)"]
        HL["Castalia Launcher"]
        HM["castalia-mesh.exe (Host Mode, tsnet :4000)"]
        GUARD["D2RTcpGuard (127.0.0.1:4000 -> 4001)"]
        HD2R["D2RLoader + D2R (127.0.0.1:4001)"]
        HL -- "spawns + env auth_key" --> HM
        HM -- "loopback TCP only" --> GUARD
        GUARD -- "rate/slot guard" --> HD2R
    end

    subgraph JOIN["Joiner PC (Zero UAC / Userspace Only)"]
        JL["Castalia Launcher"]
        JM["castalia-mesh.exe (Join Mode, No Mesh Listener)"]
        JD2R["D2RLoader + D2R (Connects 127.0.0.1:4000)"]
        JL -- "spawns + env auth_key" --> JM
        JD2R -- "loopback TCP 127.0.0.1:4000" --> JM
    end

    HL -- "HTTPS: host_token, live_mesh_ip 100.64.x.y" --> API
    JL -- "HTTPS: rsvp_token, fetch live_mesh_ip" --> API
    API -- "HTTPS: mint 5m ephemeral key + sync ACL" --> CADDY

    HM -. "Control / NAT discovery (KB only)" .-> CADDY
    JM -. "Control / NAT discovery (KB only)" .-> CADDY

    JM <== "Direct WireGuard UDP (~40-55 ms, E2E ChaCha20-Poly1305)" ==> HM
    JM -. "Auto Fallback on Double-CGNAT (E2E Encrypted)" .-> RELAY
    RELAY -. "E2E Encrypted (Relay Cannot Decrypt)" .-> HM
```

---

### 2.2 Security & Defense-in-Depth Layers
Every packet from a Joiner to the Host's D2R server passes through **5 independent security gates** — and OS/LAN pivoting is impossible by construction.

```mermaid
flowchart LR
    subgraph OTHER["Unrelated Players / Internet"]
        SCAN["Public Internet Scanners"]
        CAMPB["Campaign B Player (tag:camp-B)"]
    end

    subgraph CAMPA["Campaign A Joiner (tag:camp-A)"]
        JNODE["Ephemeral tsnet Node (5m single-use key, wiped on exit)"]
    end

    subgraph GATES["5-Layer Security Pipeline"]
        G1["Gate 1: No Open Router Port (Outbound UDP Hole-Punch Only)"]
        G2["Gate 2: Headscale ACL (Allow ONLY tag:camp-A -> tag:camp-A:4000)"]
        G3["Gate 3: WireGuard E2E Encryption (ChaCha20-Poly1305)"]
        G4["Gate 4: Userspace tsnet Hardcoded Forward (ONLY 127.0.0.1:4000)"]
        G5["Gate 5: D2RTcpGuard + Pilgrimage Session Password"]
    end

    subgraph TARGET["Host PC"]
        D2R["D2RLoader Game Server (127.0.0.1:4001)"]
        OS["Host OS Ports (SMB/RDP/SSH) & Home LAN"]
    end

    SCAN -. "DROPPED (No Open Port)" .-> G1
    CAMPB -. "DROPPED at WireGuard ACL" .-> G2
    JNODE --> G1 --> G2 --> G3 --> G4 --> G5 --> D2R
    G4 -. "UNREACHABLE (No OS TUN / No Routes)" .-> OS
```

---

### 2.3 Reliability, NAT Traversal & Automatic Fallback
Even if a player is behind strict CGNAT (Starlink/5G/dorm) or the Headscale VPS reboots mid-day, **Co-Op hosting and Campaign Hub services degrade gracefully without blocking play**.

```mermaid
flowchart TD
    START["Player Clicks Launch Co-Op"] --> CHECK_OVERRIDE{"Host Enabled Advanced Hide-IP Override?"}
    CHECK_OVERRIDE -- "Yes (playit.gg / Direct)" --> LEGACY["Use Configured host_connect_address (IP Hidden via playit.gg)"]
    CHECK_OVERRIDE -- "No (Default: Zero-Config Mesh)" --> PROV["POST api.d2r-castalia.org /mesh/provision"]

    PROV --> WORKER_OK{"Headscale VPS Reachable?"}
    WORKER_OK -- "No (503 / Timeout)" --> FALLBACK["Graceful Fallback: Use host_connect_address if set (Hub & Pilgrimage Stay 100% Online)"]
    WORKER_OK -- "Yes (5m Ephemeral Key)" --> START_MESH["Spawn castalia-mesh.exe (Userspace tsnet)"]

    START_MESH --> NAT{"UDP Hole-Punch Direct P2P?"}
    NAT -- "Success (~90%+ of pairs, Home + Single CGNAT)" --> DIRECT["Direct WireGuard UDP (~40-55 ms, Launcher Badge: P2P Direct)"]
    NAT -- "Blocked (Double-CGNAT / Strict Corporate Firewall)" --> DERP_FB["Auto Tailscale DERP Relay (~75-100 ms, Still E2E Encrypted & Zero Setup)"]

    DIRECT --> EXIT["Game Closes -> SIGTERM -> Ephemeral Node Auto-Deleted"]
    DERP_FB --> EXIT
    LEGACY --> EXIT
```

---

### 2.4 End-to-End Session Sequence

```mermaid
sequenceDiagram
    autonumber
    participant HostL as Host Launcher
    participant HostM as castalia-mesh Host
    participant Worker as api.d2r-castalia.org
    participant HS as mesh.d2r-castalia.org
    participant JoinL as Joiner Launcher
    participant JoinM as castalia-mesh Joiner

    Note over HostL,JoinM: 1. Host Clicks Launch Co-Op (Zero Setup)
    HostL->>Worker: POST /api/campaigns/id/mesh/provision (host_token)
    Worker->>HS: Create ephemeral preauthkey (tag camp-ID, 5m TTL) + ensure ACL
    HS-->>Worker: preauthkey
    Worker-->>HostL: control_url, auth_key, hostname
    HostL->>HostM: spawn --mode host --local-port 4000 (auth_key via env)
    HostM->>HS: Noise /ts2021 register (userspace tsnet)
    HS-->>HostM: Assigned 100.64.x.y
    HostM-->>HostL: stdout JSON event ready, mesh_ip 100.64.x.y
    HostL->>Worker: POST /api/campaigns/id/go-live (live_mesh_ip 100.64.x.y)

    Note over HostL,JoinM: 2. Joiner Clicks Launch Co-Op (Zero Setup)
    JoinL->>Worker: GET /api/campaigns/id (receives live_mesh_ip)
    JoinL->>Worker: POST /api/campaigns/id/mesh/provision (rsvp_token)
    Worker->>HS: Create ephemeral preauthkey (tag camp-ID, 5m TTL)
    HS-->>Worker: preauthkey
    Worker-->>JoinL: control_url, auth_key, hostname
    JoinL->>JoinM: spawn --mode join --target-mesh-ip 100.64.x.y --local-port 4000
    JoinM->>HS: Register and discover Host endpoints
    JoinM-->>JoinL: stdout JSON event ready, mesh_ip 100.64.a.b
    JoinL->>JoinL: Write castalia_launch_intent.json and state.json (127.0.0.1:4000)

    Note over HostM,JoinM: 3. Direct WireGuard UDP Tunnel (TCP 4000 Only)
    JoinM->>HostM: Direct WireGuard UDP (~40-55 ms, auto-DERP fallback on symmetric NAT)
    HostM-->>JoinM: Encrypted D2R TCP 4000 Stream (ChaCha20-Poly1305)

    Note over HostL,JoinM: 4. Game Exit
    HostL->>HostM: SIGTERM (ephemeral node auto-removed)
    JoinL->>JoinM: SIGTERM (ephemeral node auto-removed)
```

### Security Properties
- **Zero OS/LAN Exposure:** `tsnet` runs purely in userspace — no OS network adapter, no routing table edits, no UAC/admin privileges. Host only listens on `:4000` inside the mesh and forwards strictly to `127.0.0.1:4000` (`D2RTcpGuard` → `4001` D2RLoader). Joiner never listens on the mesh at all and binds strictly to `127.0.0.1:4000`.
- **End-to-End Encrypted:** D2RLoader's plaintext TCP `4000` traffic is wrapped in WireGuard (`ChaCha20-Poly1305`) directly between Host and Joiner.
- **Per-Campaign Isolation:** Headscale ACLs (`tag:camp-<id>`) drop packets from unrelated Castalia players at the WireGuard layer before a single byte reaches `castalia-mesh` or `D2RTcpGuard`.
- **IP Privacy Trade-off:** Direct P2P UDP exchanges public IPs between players *inside the same campaign party* (never exposed to the public internet). Streamers or public LFG hosts who want to hide their IP from party members can still opt into `host_connect_address` (`playit.gg`) under **Settings → Advanced: Legacy / Hide-IP Override**.

---

## 3. Proposed Changes

### Component 1: Domain & DNS Cutover (`d2r-castalia.org`)
- Register `d2r-castalia.org` on Cloudflare Registrar.
- **GitHub Pages:** Add `docs/CNAME` (or `pages.yml` CNAME step) containing `d2r-castalia.org`, configure `A` records (`185.199.108-111.153`) + `www` CNAME → `grant0711.github.io`, and enable *Enforce HTTPS*.
- **Worker Custom Domain:** Add `routes = [{ pattern = "api.d2r-castalia.org", custom_domain = true }]` in `worker/wrangler.toml`, and update default `api_url` in `castalia_hub/core.py` to `https://api.d2r-castalia.org` (existing `*.workers.dev` remains active indefinitely).
- **Headscale DNS:** Add gray-cloud (DNS-only) `A` record `mesh.d2r-castalia.org` → `<vps-ipv4>`.

---

### Component 2: Headscale Control Plane & Reverse Proxy (`infra/headscale/`)

#### [NEW] `infra/headscale/config.yaml.example`
- Headscale v0.23+ configuration:
  - `server_url: https://mesh.d2r-castalia.org`
  - `listen_addr: 127.0.0.1:8080`
  - `prefixes.v4: 100.64.0.0/10`
  - `derp.urls: ["https://controlplane.tailscale.com/derpmap/default"]` (free public Tailscale DERP fallback for strict symmetric NAT — `$0` relay bandwidth).
  - `ephemeral_node_inactivity_timeout: 5m` (auto-reaps crashed clients even if `SIGTERM` never ran).
  - `policy.mode: database` (enables dynamic per-campaign ACL sync via Headscale's REST API without restarting Headscale).

#### [NEW] `infra/headscale/Caddyfile.example`
- Automatic Let's Encrypt HTTPS on `mesh.d2r-castalia.org:443` → `127.0.0.1:8080`.
- **Admin API Gate:** Rejects all requests to `/api/v1/*` unless header `X-Castalia-Worker-Secret` matches a private env secret (defense-in-depth on top of Headscale's `Authorization: Bearer` API key).

#### [NEW] `infra/headscale/README.md`
- Systemd setup (`headscale.service` + `caddy.service`), firewall rules (TCP `80`/`443` + SSH only), creating the `castalia` Headscale user, minting the Worker API key, and 5-minute VPS migration steps.

---

### Component 3: `castalia-mesh` Go Userspace Sidecar (`tools/castalia-mesh/`)
A minimal, auditable (~180-line) Go binary wrapping `tailscale.com/tsnet`.

#### [NEW] `tools/castalia-mesh/go.mod`
- Pinned `tailscale.com/tsnet` matching the deployed Headscale version.

#### [NEW] `tools/castalia-mesh/main.go`
- **CLI Flags:**
  - `--mode` (`host` | `join`)
  - `--control-url` (default `https://mesh.d2r-castalia.org`)
  - `--hostname` (e.g. `host-<short_id>` or `join-<short_id>`)
  - `--target-mesh-ip` (required in `join` mode; validated strictly inside `100.64.0.0/10`)
  - `--local-port` (default `4000`; hardcoded `127.0.0.1` only — **never** `0.0.0.0` or arbitrary IPs)
  - `--state-dir` (temp dir created and deleted per session by Launcher)
  - Auth key passed **only** via `CASTALIA_MESH_AUTH_KEY` env var (never in CLI argv / Task Manager).
- **Host Mode:** `srv.Listen("tcp", ":4000")` → bidirectional `io.Copy` strictly to `127.0.0.1:<local-port>` (`D2RTcpGuard`).
- **Joiner Mode:** `net.Listen("tcp", "127.0.0.1:<local-port>")` → dials `srv.Dial(ctx, "tcp", net.JoinHostPort(targetMeshIP, "4000"))`.
- **Structured Stdout JSON-Line IPC:**
  ```json
  {"event":"ready","mesh_ip":"100.64.0.12"}
  {"event":"peer_status","peer_ip":"100.64.0.7","direct":true,"derp_region":"","rtt_ms":46}
  {"event":"error","message":"control server unreachable"}
  ```
- **Graceful Teardown:** Handles `SIGINT`/`SIGTERM` and stdin EOF (when parent Launcher exits/crashes) to call `srv.Close()` cleanly.

#### [NEW] `tools/castalia-mesh/versioninfo.json`
- Windows PE metadata (`ProductName: "Castalia Mesh Sidecar"`, `CompanyName: "Castalia D2R Mod"`, version, icon) via `goversioninfo` to minimize Windows Defender heuristic false positives.

#### [NEW] `tools/castalia-mesh/main_test.go`
- Unit tests verifying CGNAT IP validation, strict `127.0.0.1` loopback binding, and env-var auth key handling.

---

### Component 4: Cloudflare Worker Campaign Hub (`worker/`)

#### [MODIFY] `worker/schema.sql`
- Add `live_mesh_ip TEXT` column to `campaigns` (plus `ALTER TABLE campaigns ADD COLUMN live_mesh_ip TEXT;` migration on live D1).

#### [MODIFY] `worker/wrangler.toml`
- Add custom domain route `api.d2r-castalia.org`.

#### [MODIFY] `worker/src/index.js`
- **Worker Secrets (`wrangler secret put`):**
  - `HEADSCALE_URL` (`https://mesh.d2r-castalia.org`)
  - `HEADSCALE_API_KEY`
  - `HEADSCALE_WORKER_SECRET`
  - `HEADSCALE_USER_ID`
- **New Endpoint: `POST /api/campaigns/:id/mesh/provision`**
  - Auth: Valid `host_token`, confirmed `rsvp_token` for `:id`, OR `campaign_mode = 'open'` while `status = 'live'`.
  - Returns `503 { error: "mesh_unavailable" }` if `HEADSCALE_URL` is unset or unreachable.
  - Ensures Headscale ACL policy includes:
    ```json
    { "action": "accept", "src": ["tag:camp-<id>"], "dst": ["tag:camp-<id>:4000"] }
    ```
  - Calls `POST ${HEADSCALE_URL}/api/v1/preauthkey` (`reusable: false, ephemeral: true, expiration: +5m, aclTags: ["tag:camp-<id>"]`).
  - Returns `{ control_url, auth_key, hostname, expires_at }`.
- **Update `go-live`, `end-session`, `complete`, `sanitizeCampaign()`, and 15-min Cron:**
  - Store/clear `live_mesh_ip` alongside `live_join_info`, gate `live_mesh_ip` behind `canSeeLive`, and prune `tag:camp-<id>` ACL rules for archived/completed campaigns on the 15-min cron.

---

### Component 5: Castalia Launcher Core & UI (`castalia_hub/`)

#### [NEW] `castalia_hub/mesh.py`
- `MeshSidecar` subprocess manager: locates `castalia-mesh(.exe)`, creates/cleans temp state dir, spawns with `CASTALIA_MESH_AUTH_KEY` in env (`CREATE_NO_WINDOW` on Windows), parses stdout JSON readiness (`10s` timeout) + live `peer_status`, and guarantees teardown in `stop()`.

#### [MODIFY] `castalia_hub/core.py`
- Update default `api_url` to `https://api.d2r-castalia.org`.
- Add `provision_mesh(campaign_id)` and `live_mesh_ip` parameter on `go_live(...)`.
- Update `launch()` (lines 4332–4498):
  - **Host:** Unless user enabled *"Force Legacy Transport"*, call `provision_mesh()` → start `MeshSidecar(mode="host")` → bind `TcpGuardThread` on `127.0.0.1:4000` (or `0.0.0.0:4000` if fallback address is also set) → `go_live(..., live_mesh_ip=mesh_ip)`. Fall back automatically to `host_connect_address` (`playit.gg`/Direct) if mesh fails.
  - **Joiner:** If `campaign.get("live_mesh_ip")` is set and `castalia-mesh` exists, call `provision_mesh()` → start `MeshSidecar(mode="join", target_mesh_ip=...)` → write `127.0.0.1:4000` into `castalia_launch_intent.json` & `d2rloader/data/state.json` (`directJoinAddress = "127.0.0.1"`). Fall back seamlessly to `live_join_info` if mesh fails.
  - **Cleanup (`finally:`):** Always stop `mesh_sidecar` alongside `tcp_guard`.

#### [MODIFY] `castalia_hub/ui_server.py` & `castalia_hub/static/index.html`
- Expose live mesh status (`active`, `mode`, `direct`, `rtt_ms`, `derp_region`) on `/local/status` and display a compact badge (`Mesh P2P Direct ~46 ms` / `Mesh Relay (DERP)`).
- Remove the scary yellow *"No Co-Op Host Address configured"* warning when `castalia-mesh` is available.
- Move `host_connect_address` (`playit.gg` / Direct) into a collapsible **"Advanced: Legacy / Hide-IP Transport Override"** section in Settings.

---

### Component 6: Pinned CI Build & Windows Packaging (`.github/workflows/`)
Protects Windows Defender reputation by pinning `castalia-mesh.exe` across Launcher releases (never recompiling a fresh hash on unrelated mod releases).

#### [NEW] `.github/workflows/build-castalia-mesh.yml`
- Manual (`workflow_dispatch`) or `mesh-v*` tag trigger.
- Builds static `castalia-mesh.exe` (Windows x64, `CGO_ENABLED=0`, **no UPX**, embedded `versioninfo.json`) + `castalia-mesh-linux-amd64` + `castalia-mesh.sha256` and publishes a pinned release (`mesh-v1.0.0`) for one-time submission to Microsoft's Developer False Positive Portal.

#### [MODIFY] `.github/workflows/build-launcher.yml`
- Download pinned `castalia-mesh.exe`, verify SHA-256, and place in `$stage\bin\castalia-mesh.exe` (bundled into both `castalia-launcher-win64.zip` and `CastaliaLauncher-Setup.exe`).
- Add `castalia-mesh.exe` to Inno Setup `CloseApplicationsFilter=pythonw.exe,python.exe,castalia-mesh.exe`.

---

## 4. Verification Plan

### Automated Tests
1. **Go Sidecar Unit Tests:**
   ```bash
   cd tools/castalia-mesh && go test -v ./...
   ```
2. **Python Mesh & Launcher Integration Tests (`tests/test_mesh_sidecar.py`):**
   - Readiness JSON handshake, peer status parsing, timeout & crash cleanup.
   - Mocked Host/Joiner `launch()` flows (`live_mesh_ip` publishing, `127.0.0.1:4000` intent injection, and `503` graceful fallback to `live_join_info`).
   ```bash
   pytest tests/test_mesh_sidecar.py tests/
   ```

### Manual Verification
1. **Domain & Control Plane Smoke Test:** Verify `https://d2r-castalia.org`, `https://api.d2r-castalia.org/api/campaigns`, `https://mesh.d2r-castalia.org/health`, and confirm `/api/v1/preauthkey` rejects requests missing `X-Castalia-Worker-Secret`.
2. **Local 2-Process Loopback Test:** Run `castalia-mesh --mode host` + `--mode join` against `mesh.d2r-castalia.org`, verify TCP echo over WireGuard, and verify ephemeral nodes vanish from `headscale nodes list` after `SIGTERM`.
3. **Cross-Campaign ACL Isolation Test:** Provision two nodes with `tag:camp-A` and `tag:camp-B` and confirm TCP `4000` between them is blocked.
4. **Live Cross-Border Co-Op Playtest (Kansas ↔ Ontario):**
   - Launch with **empty** `host_connect_address` (zero config), confirm `Mesh P2P Direct` badge and ping drop (~200 ms → ~45–55 ms), test **Pilgrimage Host Rotation**, and verify fallback when Headscale is stopped.
