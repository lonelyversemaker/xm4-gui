"""NVDM calibration backup for the WH-1000XM4.

Ported from tools/backup_nvdm.py of randwardatake/wh1000xm4-anc-optimizer
(GPL-3.0-or-later). The 512 KB Airoha NVDM store (per-unit acoustic trims, ANC
coefficients and pairing records) is read page by page over RACE after the MDR
FOTA handshake. The file is private: it contains pairing keys.
"""

from __future__ import annotations

import hashlib
import os
from collections import Counter
from contextlib import ExitStack
import socket
import struct
import time
from time import monotonic
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from xm4_optimizer.transport.rfcomm_socket import create_rfcomm_socket

from .bridge_counters import BridgeMonitor, open_monitored_bridge
from .events import Progress, Reporter
from .flash import MDR_CHANNEL, MDR_FOTA_OFF, MDR_FOTA_ON, MDR_INIT, RACE_CHANNEL

TOTAL_PEBS = 128
PAGES_PER_PEB = 16
PAGE_SIZE = 256
PEB_SIZE = PAGES_PER_PEB * PAGE_SIZE  # 4096 bytes
TOTAL_SIZE = TOTAL_PEBS * PEB_SIZE    # 524,288 bytes
FRAME_SIZE = 270                      # RACE read reply: 14 header bytes + 256 data bytes
PAUSE_NOTICE_S = 4.0
MAX_READ_PAUSE_S = 15.0


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackupResult:
    path: Path
    size: int
    sha256: str
    magic_valid: bool
    seconds: float


class _BlockResponses:
    """Track complete frames separately from headers already reported to the GUI."""

    def __init__(self, block: int, count: int, report: Reporter, monitor: BridgeMonitor | None = None):
        self.label = f"Block {block}/{count}"
        self.report = report
        self.monitor = monitor
        self.base_address = (block - 1) * PEB_SIZE
        self.requested = 0
        self.addresses: list[int] = []
        self.previous_bytes = (block - 1) * PAGES_PER_PEB * FRAME_SIZE
        self.raw = bytearray()
        self.offset = 0
        self.completed = 0
        self.frame_size = None

    def _page_label(self, address: int) -> str:
        relative = address - self.base_address
        if 0 <= relative < PEB_SIZE and relative % PAGE_SIZE == 0:
            return str(relative // PAGE_SIZE + 1)
        return f"unexpected(0x{address:08X})"

    def expected_addresses(self) -> range:
        return range(self.base_address, self.base_address + PEB_SIZE, PAGE_SIZE)

    def page_summary(self) -> str:
        expected = self.expected_addresses()
        counts = Counter(self.addresses)
        # Compare first occurrences against each other. A gap by itself is not a reorder.
        first = [addr for addr in counts if addr in expected]
        reordered = set()
        for index, address in enumerate(first):
            for later in first[index + 1:]:
                if later < address:
                    reordered.update((address, later))

        def labels(addresses):
            return ", ".join(self._page_label(addr) for addr in addresses) or "none"

        duplicates = ", ".join(f"{self._page_label(addr)} x{count}"
                               for addr, count in counts.items() if count > 1)
        summary = (f"Page check {self.label} (base=0x{self.base_address:08X}, pages 1-16): "
                   f"missing (no complete reply)=[{labels(a for a in expected[:self.requested] if a not in counts)}], "
                   f"duplicates=[{duplicates or 'none'}], out_of_order=[{labels(sorted(reordered))}], "
                   f"arrival=[{labels(self.addresses)}], requests_sent={self.requested}/{PAGES_PER_PEB}.")
        partial = len(self.raw) - self.offset
        if partial:
            address = "unknown"
            if self.frame_size is not None and partial >= 14:
                address = self._page_label(struct.unpack_from("<I", self.raw, self.offset + 10)[0])
            summary += f" Partial frame: page={address}, bytes={partial}/{FRAME_SIZE}."
        return summary

    def log_bridge(self, phase: str) -> None:
        if self.monitor is not None:
            snapshot = self.monitor.snapshot(self.previous_bytes + len(self.raw))
            self.report.log(f"Bridge [{phase}] {self.label}: {snapshot}", "warning" if phase == "pause" else "error")

    @property
    def position(self) -> str:
        return f"{self.label}, response {self.completed + 1}/{PAGES_PER_PEB}"

    def waiting_for(self) -> str:
        available = len(self.raw) - self.offset
        if self.frame_size is not None:
            return f"{self.position}: waiting for body ({available}/{self.frame_size} frame bytes)."
        if available < 4:
            return f"{self.position}: waiting for header ({available}/7 bytes)."
        length = struct.unpack_from("<H", self.raw, self.offset + 2)[0]
        return (f"{self.position}: waiting for header/status ({available}/7 bytes, "
                f"declared length={length}).")

    def feed(self, chunk: bytes) -> None:
        self.raw.extend(chunk)
        while self.offset < len(self.raw):
            available = len(self.raw) - self.offset
            if self.frame_size is None:
                if available < 4:
                    return
                length = struct.unpack_from("<H", self.raw, self.offset + 2)[0]
                if length < 3:
                    msg = f"{self.position}: length={length}, frame={4 + length}, status=missing."
                    self.report.log(msg, "error")
                    raise BackupError(msg)
                if available < 7:
                    return
                kind = self.raw[self.offset + 1]
                command = struct.unpack_from("<H", self.raw, self.offset + 4)[0]
                status = self.raw[self.offset + 6]
                size = length + 4
                header = (f"{self.position}: length={length}, frame={size}, "
                          f"kind=0x{kind:02X}, command=0x{command:04X}")
                if command != 0x0403 or kind not in (0x5B, 0x5D):
                    msg = f"{header}, status=unknown (unexpected message)."
                    self.report.log(msg, "error")
                    raise BackupError(msg)
                self.report.log(f"{header}, status=0x{status:02X}.", "error" if status or size != FRAME_SIZE else "info")
                if status:
                    raise BackupError(f"{self.position}: RACE read error, status=0x{status:02X}.")
                if size != FRAME_SIZE:
                    raise BackupError(f"{self.position}: expected a {FRAME_SIZE}-byte page reply, got length={length} (frame={size}).")
                self.frame_size = size
            if available < self.frame_size:
                return
            self.addresses.append(struct.unpack_from("<I", self.raw, self.offset + 10)[0])
            self.offset += self.frame_size
            self.completed += 1
            self.frame_size = None


def _receive_chunk(channel: socket.socket, remaining: int, responses: _BlockResponses,
                   report: Reporter) -> bytes:
    start = monotonic()
    try:
        return channel.recv(remaining)
    except TimeoutError:
        elapsed = monotonic() - start
        report.log(f"{responses.label}: no data for {elapsed:.1f} s; "
                   f"waiting on the same connection (limit {MAX_READ_PAUSE_S:g} s). {responses.waiting_for()}", "warning")

    responses.log_bridge("pause")
    try:
        while True:
            report.check_cancel()
            time_left = MAX_READ_PAUSE_S - (monotonic() - start)
            if time_left <= 0:
                raise TimeoutError(f"No response bytes for {MAX_READ_PAUSE_S:g} s")
            channel.settimeout(min(time_left, 1.0))
            try:
                chunk = channel.recv(remaining)
            except TimeoutError:
                continue
            if chunk:
                report.log(f"{responses.label}: data resumed after "
                           f"{monotonic() - start:.1f} s ({len(chunk)} response bytes).", "success")
            return chunk
    finally:
        channel.settimeout(PAUSE_NOTICE_S)


def read_nvdm(bd_addr: str, report: Optional[Reporter] = None, peb_count: int = TOTAL_PEBS) -> bytes:
    report = report or Reporter()
    log = report.log
    report.check_cancel()
    report.progress(Progress("connect", 0, 1))
    log(f"Connecting to MDR on RFCOMM channel {MDR_CHANNEL}...")
    s_mdr = None
    race_resources = ExitStack()
    monitor = None
    try:
        try:
            s_mdr = create_rfcomm_socket(bd_addr, MDR_CHANNEL, timeout_s=5.0)
            try:
                s_mdr.recv(1024)
            except Exception:
                pass
            s_mdr.sendall(MDR_INIT)
            s_mdr.sendall(MDR_FOTA_ON)
            try:
                s_mdr.recv(1024)
            except Exception:
                pass
            log("Headset switched to update mode.")
        except Exception as e:
            log(f"Warning: MDR handshake failed ({e}); trying RACE directly", "warning")

        log(f"Connecting to RACE on RFCOMM channel {RACE_CHANNEL}...")
        bridge = os.environ.get("XM4_BACKUP_BRIDGE_BIN")
        if bridge:
            s_race, monitor = race_resources.enter_context(
                open_monitored_bridge(bridge, bd_addr, RACE_CHANNEL, PAUSE_NOTICE_S))
            log("RACE bridge counters enabled (bytes since connection opened).")
        else:
            s_race = create_rfcomm_socket(bd_addr, RACE_CHANNEL, timeout_s=PAUSE_NOTICE_S)
            race_resources.callback(s_race.close)
        report.progress(Progress("connect", 1, 1))

        log("Sequential backup: one outstanding page request; verifying each reply address.")
        dump = bytearray()
        t0 = time.time()
        for peb_idx in range(peb_count):
            responses = _BlockResponses(peb_idx + 1, peb_count, report, monitor)
            expected = PAGES_PER_PEB * FRAME_SIZE
            try:
                for pg, addr in enumerate(responses.expected_addresses(), start=1):
                    report.check_cancel()
                    payload = struct.pack("<BBI", 1, 1, addr)
                    request = struct.pack("<BBHH", 0x05, 0x5A, 2 + len(payload), 0x0403) + payload
                    operation = "sending the request"
                    s_race.sendall(request)
                    responses.requested = pg
                    operation = f"after {MAX_READ_PAUSE_S:g} s waiting for data"
                    while responses.completed < pg:
                        remaining = pg * FRAME_SIZE - len(responses.raw)
                        chunk = _receive_chunk(s_race, remaining, responses, report)
                        if not chunk:
                            raise ConnectionResetError(f"RACE connection closed by headset. {responses.waiting_for()}")
                        responses.feed(chunk)

                    received = responses.addresses[-1]
                    if received != addr:
                        summary = responses.page_summary()
                        log(summary, "error")
                        raise BackupError(
                            f"{responses.label}, page {pg}: expected address 0x{addr:08X}, "
                            f"received 0x{received:08X}. {summary}")
                    if peb_idx * PAGES_PER_PEB + pg == 256:
                        log(f"Verified response 256: address 0x{addr:08X}.", "success")

            except TimeoutError as exc:
                responses.log_bridge("timeout")
                position = f"{responses.waiting_for()}\n" if operation != "sending the request" else ""
                page_summary = responses.page_summary()
                log(page_summary, "error")
                raise BackupError(
                    f"Timed out {operation} for block {peb_idx + 1} of {peb_count}, "
                    f"page {pg}, address 0x{addr:08X}.\n{position}"
                    f"Response bytes received for this block (including headers): {len(responses.raw)}/{expected}.\n"
                    f"Backup data from completed blocks: {len(dump)}/{peb_count * PEB_SIZE} bytes.\n{page_summary}"
                ) from exc
            except OSError:
                responses.log_bridge("connection error")
                raise

            for start in range(0, expected, FRAME_SIZE):
                dump.extend(responses.raw[start + 14:start + FRAME_SIZE])

            elapsed = max(time.time() - t0, 0.001)
            report.progress(Progress("backup", peb_idx + 1, peb_count, len(dump) / elapsed))
        log(f"Read {len(dump) // 1024} KB in {time.time() - t0:.1f}s", "success")
        return bytes(dump)
    finally:
        try:
            race_resources.close()
        except OSError:
            pass
        if s_mdr is not None:
            try:
                s_mdr.sendall(MDR_FOTA_OFF)
                s_mdr.close()
            except Exception:
                pass


def backup_nvdm(bd_addr: str, output_path: Path, report: Optional[Reporter] = None,
                peb_count: int = TOTAL_PEBS) -> BackupResult:
    """Dumps NVDM to output_path and writes a .sha256 file next to it."""
    report = report or Reporter()
    t0 = time.time()
    data = read_nvdm(bd_addr, report, peb_count)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    sha256 = hashlib.sha256(data).hexdigest()
    output_path.with_name(output_path.name + ".sha256").write_text(f"{sha256}  {output_path.name}\n", encoding="utf-8")
    magic_valid = data[:4] == b"NVDM"
    report.log(f"Saved {output_path} (SHA-256 {sha256}); header {'NVDM' if magic_valid else 'UNKNOWN'}",
               "success" if magic_valid else "warning")
    return BackupResult(output_path, len(data), sha256, magic_valid, time.time() - t0)
