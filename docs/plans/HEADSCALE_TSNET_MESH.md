# Zero-Config P2P Co-Op Mesh (`tsnet` Sidecar + Self-Hosted Headscale)

> **Status:** Design Note (Future Launcher Networking Upgrade — replaces `playit.gg` ~150–200 ms relay latency with ~40–55 ms direct P2P WireGuard UDP, with zero player setup).

---

## 1. Why Replace `playit.gg` for Co-Op?
- Free `playit.gg` tunnels use Global Anycast TCP relays (`Peer → playit PoP → Host`), which can route cross-border players (e.g. Kansas ↔ Ontario) through distant or congested PoPs (~150–200 ms ping).
- Direct P2P WireGuard UDP hole-punching (`tsnet`) connects Host ↔ Joiner directly (~40–55 ms) and only falls back to Tailscale's public DERP relays when both peers sit behind strict symmetric NAT.

---

## 2. Architecture (Zero VPN Install, Zero UAC, Zero Third-Party Accounts)

```
[Joiner PC]                                                [Host PC]
D2RLoader ──TCP──> 127.0.0.1:4000                          127.0.0.1:4000 (D2RTcpGuard → 4001 D2RLoader)
                       │                                          ▲
               castalia-mesh.exe                          castalia-mesh.exe
               (Go tsnet sidecar)                         (Go tsnet sidecar)
                       │                                          │
                       └────────── Direct WireGuard UDP ──────────┘
                         (NAT traversal brokered by Headscale)
                                          │
                                 [Headscale Control]
                          (Home Box or ~$5/mo VPS, ~30 MB RAM)
                                          ▲
                              [Castalia Campaign Hub API]
                        (Issues per-campaign pre-auth keys & ACLs)
```

### Components
1. **Bundled `castalia-mesh` Sidecar (Go + `tailscale.com/tsnet`, ~12 MB):**
   - Runs purely in **userspace** (no TUN driver, no admin/UAC prompt, no conflict with an existing system Tailscale client).
   - State stored in `~/.local/share/castalia-hub/tsnet/` (`%LOCALAPPDATA%\CastaliaHub\tsnet\`).
   - **Host mode:** `tsnet.Server.Listen("tcp", ":4000")` → proxies bytes to `127.0.0.1:4000` (`D2RTcpGuard`).
   - **Joiner mode:** opens local `127.0.0.1:4000` → dials `<host-mesh-ip>:4000` via `tsnet.Server.Dial`. `castalia_launch_intent.json` simply points D2RLoader at `127.0.0.1:4000`.
   - Starts on Co-Op Launch, shuts down on game exit.
2. **Headscale Control Plane (Single Go Binary + SQLite, ~30 MB RAM):**
   - **Never carries game traffic** — only WireGuard key exchange and peer discovery.
   - Uses Tailscale's public DERP map for NAT-traversal fallback (zero relay bandwidth cost).
   - **Self-Hosting on Home Machine:**
     - Expose HTTPS (`443` + `80` for Let's Encrypt) via **Caddy** or **Nginx** with a DNS-only (gray-cloud) DDNS record.
     - **Critical Pitfall:** Do **NOT** put Headscale behind Cloudflare Tunnel (`cloudflared`) or orange-cloud Cloudflare Proxy — Cloudflare strips `Upgrade: tailscale-control-protocol` on HTTP `POST /ts2021`, breaking the Noise handshake. (A Layer-4 raw TCP tunnel works if avoiding router port `443`.)
     - **Migration:** Moving from a home box to a 24/7 $4–5/mo VPS (or Oracle Cloud Always Free VM) is copying one SQLite file and flipping DNS — zero launcher changes.
3. **Campaign Hub API Integration (`castalia_hub` + Cloudflare Worker):**
   - On `mesh/provision` (authenticated with existing Castalia Hub token), the Hub calls Headscale's local/private API to issue a scoped pre-auth key for the player and updates the Headscale ACL policy so **only members of the same `campaign_id` can reach each other on TCP `4000`**.
   - On **Go Live**, Host publishes its `100.x.y.z` mesh IP alongside (or instead of) its `playit.gg` / Direct endpoint; Joiners connect automatically with zero clicks, seamlessly supporting **Pilgrimage Host Rotation**.
   - Graceful fallback: if Headscale is unreachable, the launcher falls back to `playit.gg` or Direct TCP `4000`.
