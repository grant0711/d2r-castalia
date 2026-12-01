"""
castalia_hub/tcp_guard.py — Lightweight asyncio TCP protocol guard for D2RLoader TCP/IP hosting.

Sits between playit.gg (e.g. 127.0.0.1:4001) and D2RLoader (127.0.0.1:4000).
Drops automated internet port scanners (TLS/HTTPS ClientHello 0x16 0x03, HTTP, SSH,
oversized non-D2R pre-greeting bursts, and connection-flood bursts) BEFORE they can
reach D2RLoader's TCP/IP packet parser and trigger `BC_ASSERT: size() > 0`.
"""
import asyncio
import collections
import logging
import socket
import sys
import threading
import time
from typing import Deque, Optional, Tuple

RESERVED_PUBLIC_PORT = 4000   # External TCP/IP ingress (playit.gg / router port-forward)
RESERVED_HOST_PORT = 4001     # Internal D2RLoader host game_port (localhost only)

SCANNER_PREFIXES = (
    b"\x16\x03",        # TLS ClientHello (SSL 3.0 / TLS 1.0-1.3)
    b"GET ",
    b"POST ",
    b"HEAD ",
    b"PUT ",
    b"DELETE ",
    b"OPTIONS ",
    b"CONNECT ",
    b"PATCH ",
    b"PRI * HTTP/",     # HTTP/2 preface
    b"SSH-",            # SSH banner
    b"EHLO ",           # SMTP
    b"HELO ",
    b"RTSP/",
    b"INVITE ",         # SIP
    b"*1\r\n",          # Redis RESP
    b"PING\r\n",
)


def is_scanner_payload(data: bytes) -> str:
    """Return a non-empty reason string if `data` is clearly non-D2R scanner traffic."""
    if not data:
        return ""
    for prefix in SCANNER_PREFIXES:
        if data.startswith(prefix):
            return f"matched scanner signature {prefix!r}"
    # SSLv2 ClientHello: 0x80 <len> 0x01 0x03
    if len(data) >= 4 and data[0] == 0x80 and data[2] == 0x01 and data[3] == 0x03:
        return "matched SSLv2 ClientHello"
    return ""


def parse_host_port(spec: str) -> Tuple[str, int]:
    host, port = spec.rsplit(":", 1)
    return host, int(port)


class D2RTcpGuard:
    def __init__(
        self,
        listen_host: str,
        listen_port: int,
        target_host: str,
        target_port: int,
        peek_ms: int = 120,
        max_conns: int = 16,
        burst_limit: int = 6,
        burst_window_s: float = 10.0,
    ) -> None:
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.target_host = target_host
        self.target_port = target_port
        self.peek_s = max(0.02, peek_ms / 1000.0)
        self.max_conns = max_conns
        self.burst_limit = burst_limit
        self.burst_window_s = burst_window_s
        self.active_conns = 0
        self.recent_accepts: Deque[float] = collections.deque()
        self.dropped_count = 0
        self.forwarded_count = 0

    def _check_burst(self) -> bool:
        now = time.monotonic()
        cutoff = now - self.burst_window_s
        while self.recent_accepts and self.recent_accepts[0] < cutoff:
            self.recent_accepts.popleft()
        if len(self.recent_accepts) >= self.burst_limit:
            return False
        self.recent_accepts.append(now)
        return True

    @staticmethod
    async def _pipe(
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        inspect_first: bool = False,
        peer: str = "",
    ) -> None:
        first = True
        try:
            while True:
                data = await reader.read(8192)
                if not data:
                    break
                if inspect_first and first:
                    first = False
                    reason = is_scanner_payload(data)
                    if reason:
                        logging.warning("DROPPED post-connect %s (%s, %d bytes)", peer, reason, len(data))
                        break
                writer.write(data)
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError, OSError):
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def handle_client(self, c_reader: asyncio.StreamReader, c_writer: asyncio.StreamWriter) -> None:
        peer_info = c_writer.get_extra_info("peername")
        peer = f"{peer_info[0]}:{peer_info[1]}" if peer_info else "unknown"

        if self.active_conns >= self.max_conns:
            self.dropped_count += 1
            logging.warning("DROPPED %s (max_conns=%d reached)", peer, self.max_conns)
            c_writer.close()
            return

        # 1. Pre-connect peek: real D2R clients wait for the host's 0xAF 0x00 greeting.
        initial_data = b""
        try:
            initial_data = await asyncio.wait_for(c_reader.read(2048), timeout=self.peek_s)
            if initial_data == b"":
                self.dropped_count += 1
                logging.info("DROPPED %s (empty TCP probe)", peer)
                c_writer.close()
                return
            reason = is_scanner_payload(initial_data)
            if not reason and len(initial_data) > 512:
                reason = f"oversized unsolicited pre-greeting payload ({len(initial_data)} bytes)"
            if reason:
                self.dropped_count += 1
                logging.warning("DROPPED %s (%s)", peer, reason)
                c_writer.close()
                return
        except asyncio.TimeoutError:
            pass
        except Exception:
            c_writer.close()
            return

        # 2. Connection-burst rate limit
        if not self._check_burst():
            self.dropped_count += 1
            logging.warning("DROPPED %s (burst limit %d/%gs exceeded)", peer, self.burst_limit, self.burst_window_s)
            c_writer.close()
            return

        # 3. Connect to local D2RLoader host
        try:
            u_reader, u_writer = await asyncio.wait_for(
                asyncio.open_connection(self.target_host, self.target_port),
                timeout=3.0,
            )
        except Exception as exc:
            logging.warning("Upstream %s:%d unreachable for %s (%s)", self.target_host, self.target_port, peer, exc)
            c_writer.close()
            return

        self.active_conns += 1
        self.forwarded_count += 1
        logging.info("FORWARD %s -> %s:%d (active=%d)", peer, self.target_host, self.target_port, self.active_conns)
        try:
            if initial_data:
                u_writer.write(initial_data)
                await u_writer.drain()
            t1 = asyncio.create_task(self._pipe(c_reader, u_writer, inspect_first=not bool(initial_data), peer=peer))
            t2 = asyncio.create_task(self._pipe(u_reader, c_writer, inspect_first=False, peer=peer))
            done, pending = await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        finally:
            self.active_conns -= 1
            for w in (u_writer, c_writer):
                try:
                    w.close()
                except Exception:
                    pass
            logging.info("CLOSED %s (active=%d)", peer, self.active_conns)


def check_port_available(host: str, port: int) -> None:
    """Verify (host, port) is not actively bound; raise OSError if already in use."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        elif hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((host, int(port)))
    finally:
        sock.close()


class TcpGuardThread:
    """
    Runs D2RTcpGuard in a background daemon thread with its own asyncio event loop.
    Explicitly reserves both `listen_port` (public ingress, default 4000) and `target_port`
    (internal D2RLoader host port, default 4001), failing loudly if either port is unavailable.
    """

    def __init__(
        self,
        listen_host: str = "0.0.0.0",
        listen_port: int = RESERVED_PUBLIC_PORT,
        target_host: str = "127.0.0.1",
        target_port: int = RESERVED_HOST_PORT,
    ) -> None:
        self.listen_host = listen_host
        self.listen_port = int(listen_port)
        self.target_host = target_host
        self.target_port = int(target_port)
        self.guard = D2RTcpGuard(
            listen_host=self.listen_host,
            listen_port=self.listen_port,
            target_host=self.target_host,
            target_port=self.target_port,
        )
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Optional[asyncio.AbstractServer] = None
        self._stop_evt: Optional[asyncio.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._start_err: Optional[BaseException] = None

    def start(self, timeout: float = 3.0) -> None:
        # 1. Verify internal D2RLoader host port is free before binding public port
        try:
            check_port_available(self.target_host, self.target_port)
        except OSError as exc:
            raise RuntimeError(
                f"Port {self.target_port} (reserved for D2RLoader host) is already in use ({exc}). "
                f"Close any other D2R or proxy process using port {self.target_port} and retry."
            ) from exc

        # 2. Bind public TCP Guard listener on dedicated asyncio thread
        self._ready.clear()
        self._start_err = None

        def _runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            try:
                loop.run_until_complete(self._serve())
            except BaseException as exc:
                if not self._ready.is_set():
                    self._start_err = exc
                    self._ready.set()
            finally:
                try:
                    loop.close()
                except Exception:
                    pass

        self._thread = threading.Thread(target=_runner, name="castalia-tcp-guard", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=timeout):
            self.stop()
            raise RuntimeError(f"Timed out starting Castalia TCP Guard on {self.listen_host}:{self.listen_port}.")
        if self._start_err is not None:
            err = self._start_err
            self.stop()
            raise RuntimeError(
                f"Port {self.listen_port} (reserved for Castalia TCP Guard) is already in use ({err}). "
                f"Close any standalone d2r-tcp-guard or other process using port {self.listen_port} and retry."
            ) from err

    async def _serve(self) -> None:
        self._stop_evt = asyncio.Event()
        server = await asyncio.start_server(
            self.guard.handle_client,
            self.listen_host,
            self.listen_port,
            reuse_address=(sys.platform != "win32"),
        )
        self._server = server
        self._ready.set()
        try:
            await self._stop_evt.wait()
        finally:
            server.close()
            try:
                await server.wait_closed()
            except Exception:
                pass

    def stop(self, timeout: float = 2.0) -> None:
        loop = self._loop
        stop_evt = self._stop_evt
        if loop is not None and stop_evt is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(stop_evt.set)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None
        self._server = None
        self._loop = None
        self._stop_evt = None
