"""Unit tests for Castalia's bundled Host TCP Guard (ports 4000 -> 4001)."""
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from castalia_hub.core import CastaliaHub
from castalia_hub.tcp_guard import RESERVED_HOST_PORT, RESERVED_PUBLIC_PORT, TcpGuardThread


def _pick_free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


class TestTcpGuard(unittest.TestCase):
    def test_tcp_guard_forwards_d2r_and_drops_scanners_and_releases_port(self):
        pub_port = _pick_free_port()
        host_port = _pick_free_port()

        guard = TcpGuardThread(
            listen_host="127.0.0.1",
            listen_port=pub_port,
            target_host="127.0.0.1",
            target_port=host_port,
        )
        guard.start()
        try:
            # Spin up a fake D2RLoader host server on host_port that sends 0xAF 0x00 greeting
            upstream_hits = []
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", host_port))
            srv.listen(4)
            srv.settimeout(2.0)

            def _accept_loop():
                try:
                    conn, _ = srv.accept()
                    upstream_hits.append(True)
                    conn.sendall(b"\xaf\x00")
                    conn.close()
                except OSError:
                    pass

            t = threading.Thread(target=_accept_loop, daemon=True)
            t.start()

            # 1. TLS ClientHello scanner must be dropped BEFORE reaching upstream
            s_scan = socket.create_connection(("127.0.0.1", pub_port), timeout=2.0)
            s_scan.sendall(b"\x16\x03\x01\x00\x20scanner")
            self.assertEqual(s_scan.recv(64), b"")
            s_scan.close()
            self.assertEqual(len(upstream_hits), 0)
            self.assertGreaterEqual(guard.guard.dropped_count, 1)

            # 2. Real D2R client (waits for 0xAF 0x00 greeting) gets forwarded cleanly
            s_d2r = socket.create_connection(("127.0.0.1", pub_port), timeout=2.0)
            s_d2r.settimeout(2.0)
            greeting = s_d2r.recv(16)
            s_d2r.close()
            t.join(timeout=2.0)
            srv.close()
            self.assertEqual(greeting, b"\xaf\x00")
            self.assertEqual(len(upstream_hits), 1)
        finally:
            guard.stop()

        # Port must be cleanly released after stop()
        from castalia_hub.tcp_guard import check_port_available
        check_port_available("127.0.0.1", pub_port)

    def test_tcp_guard_fails_loudly_when_either_reserved_port_is_busy(self):
        pub_port = _pick_free_port()
        host_port = _pick_free_port()

        # Case A: internal host port is occupied -> must fail loudly before binding pub_port
        blocker_host = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker_host.bind(("127.0.0.1", host_port))
        blocker_host.listen(1)
        try:
            g = TcpGuardThread("127.0.0.1", pub_port, "127.0.0.1", host_port)
            with self.assertRaises(RuntimeError) as ctx:
                g.start()
            self.assertIn(str(host_port), str(ctx.exception))
        finally:
            blocker_host.close()

        # Case B: public guard port is occupied -> must fail loudly
        blocker_pub = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker_pub.bind(("127.0.0.1", pub_port))
        blocker_pub.listen(1)
        try:
            g = TcpGuardThread("127.0.0.1", pub_port, "127.0.0.1", host_port)
            with self.assertRaises(RuntimeError) as ctx:
                g.start()
            self.assertIn(str(pub_port), str(ctx.exception))
        finally:
            blocker_pub.close()

    def test_apply_launch_rules_uses_reserved_4001_for_host_and_4000_for_joiner(self):
        tmp = tempfile.mkdtemp(prefix="castalia_guard_test_")
        try:
            gdir = os.path.join(tmp, "d2r")
            sdir = os.path.join(tmp, "saves")
            hdir = os.path.join(tmp, "hub")
            toml_dir = os.path.join(gdir, "mods", "castalia", "d2rloader", "config")
            os.makedirs(toml_dir, exist_ok=True)
            os.makedirs(sdir, exist_ok=True)
            toml_path = os.path.join(toml_dir, "d2rloader.toml")
            with open(toml_path, "w", encoding="utf-8") as f:
                f.write("[d2rloader.advanced]\ngame_port = 4000\n")

            hub = CastaliaHub(data_dir=hdir, d2r_game_dir=gdir, d2r_save_dir=sdir)
            snap_host = hub.apply_launch_rules({"campaign_mode": "open"}, is_host=True, persist_to_active_profile=False)
            with open(toml_path, "r", encoding="utf-8") as f:
                self.assertIn(f"game_port = {RESERVED_HOST_PORT}", f.read())
            hub.restore_launch_rules(snap_host)

            snap_join = hub.apply_launch_rules({"campaign_mode": "open"}, is_host=False, join_port=None, persist_to_active_profile=False)
            with open(toml_path, "r", encoding="utf-8") as f:
                self.assertIn(f"game_port = {RESERVED_PUBLIC_PORT}", f.read())
            hub.restore_launch_rules(snap_join)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
