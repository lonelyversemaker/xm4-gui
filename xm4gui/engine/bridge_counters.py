"""Read host-only telemetry for one macOS RACE connection."""

from __future__ import annotations

import os
import socket
import struct
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager

from xm4_optimizer.transport import macos_bridge

_RECORD = struct.Struct("<14Q")
_CLOSE_REASONS = {
    1: "app socket EOF", 2: "app socket read failed", 3: "Bluetooth write failed",
    4: "app socket write failed", 5: "Bluetooth channel closed",
}


class BridgeMonitor:
    def __init__(self, file, process):
        self.file = file
        self.process = process

    def snapshot(self, app_received: int) -> str:
        exit_code = self.process.poll()
        process_state = "running" if exit_code is None else f"exited({exit_code})"
        try:
            record = os.pread(self.file.fileno(), _RECORD.size, 0)
        except OSError as exc:
            return f"counters unavailable ({exc}), helper={process_state}, app_rx={app_received} B"
        if len(record) != _RECORD.size:
            return f"counters unavailable, helper={process_state}, app_rx={app_received} B"
        (version, state, mtu, bt_rx, app_tx, from_app, to_bt, calls, size, last_rx,
         last_forward, last_send, reason, error) = _RECORD.unpack(record)
        if version != 1:
            return f"unsupported counter version {version}, helper={process_state}, app_rx={app_received} B"

        now = time.clock_gettime_ns(time.CLOCK_MONOTONIC)

        def age(stamp):
            return f"{(now - stamp) / 1e9:.2f}s" if stamp else "none"

        channel_state = {0: "opening", 1: "open", 2: "closed"}.get(state, "unknown")
        closed = f", reason={_CLOSE_REASONS.get(reason, reason)}, code=0x{error:08X}" if reason else ""
        return (f"bt_rx={bt_rx} B, bridge_to_app={app_tx} B, app_rx={app_received} B; "
                f"app_to_bridge={from_app} B, bridge_to_bt={to_bt} B; "
                f"bt_callbacks={calls}, last_chunk={size} B; "
                f"last_bt_rx_ago={age(last_rx)}, last_forward_ago={age(last_forward)}, "
                f"last_bt_send_ago={age(last_send)}; mtu={mtu}, "
                f"last_channel_state={channel_state}, helper={process_state}{closed}")


@contextmanager
def open_monitored_bridge(executable, address, channel, timeout_s):
    # Same socketpair and opening handshake as the upstream transport. Only the
    # diagnostic helper gets the additional private descriptor for its counters.
    with tempfile.TemporaryFile() as stats, _socket_pair() as pair:
        ours, theirs = pair
        proc = subprocess.Popen(
            [executable, "connect", address, str(channel), str(theirs.fileno()), str(stats.fileno())],
            pass_fds=(theirs.fileno(), stats.fileno()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        )
        theirs.close()
        try:
            status = macos_bridge._read_status_line(proc, max(timeout_s, macos_bridge.CONNECT_TIMEOUT_S))
            if not status.startswith("OK "):
                raise macos_bridge.MacBridgeError(f"RFCOMM channel {channel}: {status or 'no helper response'}")
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            proc.stdout.close()

        ours.settimeout(timeout_s)
        try:
            yield ours, BridgeMonitor(stats, proc)
        finally:
            ours.close()
            threading.Thread(target=proc.wait, daemon=True).start()


@contextmanager
def _socket_pair():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        yield ours, theirs
