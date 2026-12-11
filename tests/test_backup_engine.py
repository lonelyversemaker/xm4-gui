import hashlib
import struct
import threading

import pytest

from xm4gui.engine import backup
from xm4gui.engine.events import Cancelled, Reporter

MAC = "00:11:22:33:44:55"


class FakeRace:
    """Answers individual RACE page reads with 270-byte frames holding a deterministic pattern."""

    def __init__(self, error_at=None):
        self.pending = bytearray()
        self.error_at = error_at
        self.timeout = backup.PAUSE_NOTICE_S

    def settimeout(self, seconds):
        self.timeout = seconds

    def sendall(self, data):
        assert len(data) == 12, "one request per send"
        assert not self.pending, "next request arrived before the full reply was consumed"
        addr = struct.unpack_from("<I", data, 8)[0]
        code = 1 if addr == self.error_at else 0
        self.pending += bytes([0x05, 0x5B, 0x0A, 0x01, 0x03, 0x04, code]) + struct.pack("<BHI", 1, 1, addr) + page(addr)

    def recv(self, size):
        out, self.pending = bytes(self.pending[:size]), self.pending[size:]
        return out

    def close(self):
        pass


class FakeMdr:
    def __init__(self):
        self.sent = []

    def recv(self, _size):
        return b"\x00"

    def sendall(self, data):
        self.sent.append(bytes(data))

    def close(self):
        pass


def page(addr):
    head = b"NVDM" if addr == 0 else b""
    return (head + bytes([(addr >> 8) & 0xFF]) * 256)[:256]


@pytest.fixture
def sockets(monkeypatch):
    made = {}

    def factory(_mac, channel, timeout_s=5.0):
        made[channel] = FakeMdr() if channel == backup.MDR_CHANNEL else made.get("race") or FakeRace()
        return made[channel]

    monkeypatch.setattr(backup, "create_rfcomm_socket", factory)
    return made


def test_backup_writes_file_and_sidecar(sockets, tmp_path):
    events = []
    out = tmp_path / "nvdm.bin"
    result = backup.backup_nvdm(MAC, out, Reporter(progress=events.append), peb_count=3)

    data = out.read_bytes()
    assert len(data) == 3 * backup.PEB_SIZE == result.size
    assert data == b"".join(page(a) for a in range(0, 3 * backup.PEB_SIZE, backup.PAGE_SIZE))
    assert result.magic_valid
    assert result.sha256 == hashlib.sha256(data).hexdigest()
    assert (tmp_path / "nvdm.bin.sha256").read_text() == f"{result.sha256}  nvdm.bin\n"
    assert [e.done for e in events if e.stage == "backup"] == [1, 2, 3]
    assert sockets[backup.MDR_CHANNEL].sent[-1] == backup.MDR_FOTA_OFF


def test_read_error_is_reported(sockets, monkeypatch):
    sockets["race"] = FakeRace(error_at=backup.PEB_SIZE + 2 * backup.PAGE_SIZE)
    with pytest.raises(backup.BackupError, match="Block 2/2, response 3/16: RACE read error, status=0x01"):
        backup.read_nvdm(MAC, peb_count=2)


@pytest.mark.parametrize("block,received,position", [
    (1, 0, "response 1/16: waiting for header (0/7"),
    (2, 275, "response 2/16: waiting for header/status (5/7 bytes, declared length=266"),
    (3, 4319, "response 16/16: waiting for body (269/270"),
    (16, 4050, "response 16/16: waiting for header (0/7"),
    (32, 3240, "response 13/16: waiting for header (0/7"),
    (32, 3510, "response 14/16: waiting for header (0/7"),
])
def test_read_timeout_reports_block_and_byte_counts(sockets, tmp_path, monkeypatch, block, received, position):
    now = 0.0
    monkeypatch.setattr(backup, "monotonic", lambda: now)
    stalled_request = (block - 1) * 16 + received // 270 + 1
    class StallingRace(FakeRace):
        requests = 0

        def sendall(self, data):
            super().sendall(data)
            self.requests += 1
            if self.requests == stalled_request:
                del self.pending[received % 270:]

        def recv(self, size):
            nonlocal now
            if not self.pending:
                now += self.timeout
                raise TimeoutError("timed out")
            return super().recv(min(size, 200))

    sockets["race"] = StallingRace()
    out = tmp_path / "nvdm.bin"
    logs = []
    count = max(3, block)
    with pytest.raises(backup.BackupError) as error:
        backup.backup_nvdm(MAC, out, Reporter(log=logs.append), peb_count=count)
    assert now == 15.0
    message = str(error.value)
    assert f"waiting for data for block {block} of {count}" in message
    assert f"address 0x{(stalled_request - 1) * 256:08X}" in message
    assert f"missing (no complete reply)=[{received // 270 + 1}]" in message
    assert position in message
    assert position in next(line for line in logs if "no data" in line)
    assert sockets["race"].requests == stalled_request
    assert f"{received}/4320" in message
    assert f"{(block - 1) * 4096}/{count * 4096}" in message
    assert not out.exists()
    assert sockets[backup.MDR_CHANNEL].sent[-1] == backup.MDR_FOTA_OFF


def test_header_logged_once_as_soon_as_status_arrives():
    logs = []
    responses = backup._BlockResponses(32, 128, Reporter(log=logs.append))
    header = bytes.fromhex("05 5B 0A 01 03 04 00")
    body = bytes(263)
    for byte in header[:-1]:
        responses.feed(bytes([byte]))
        assert not logs
    responses.feed(header[-1:])
    assert logs == ["Block 32/128, response 1/16: length=266, frame=270, "
                    "kind=0x5B, command=0x0403, status=0x00."]
    responses.feed(body + (header + body) * 2 + header[:2])
    assert len(logs) == 3
    assert "response 2/16" in logs[1] and "response 3/16" in logs[2]
    assert "response 4/16: waiting for header (2/7" in responses.waiting_for()


@pytest.mark.parametrize("header,logged,error", [
    ("05 5B 03 00 03 04 02", "status=0x02", "RACE read error"),
    ("05 5B 03 00 03 04 00", "status=0x00", "expected a 270-byte page reply"),
    ("05 5B 02 00 03 04", "status=missing", "status=missing"),
    ("05 5B 03 00 FF 04 11", "status=unknown", "unexpected message"),
])
def test_short_or_unexpected_reply_logs_header_immediately(header, logged, error):
    logs = []
    responses = backup._BlockResponses(1, 128, Reporter(log=logs.append))
    with pytest.raises(backup.BackupError, match=error):
        responses.feed(bytes.fromhex(header))
    assert len(logs) == 1 and logged in logs[0]


def test_send_timeout_before_read(sockets):
    class SendTimeout(FakeRace):
        def sendall(self, data):
            raise TimeoutError("timed out")

    sockets["race"] = SendTimeout()
    with pytest.raises(backup.BackupError) as error:
        backup.read_nvdm(MAC, peb_count=1)
    assert "sending the request for block 1 of 1" in str(error.value)
    assert "0/4320" in str(error.value)


def test_late_data_resumes_same_request_and_resets_idle_timer(sockets, monkeypatch):
    now = 0.0
    monkeypatch.setattr(backup, "monotonic", lambda: now)
    logs = []

    class DelayedRace(FakeRace):
        requests = 0
        arrivals = iter([(0.0, 7), (12.5, 7), (27.4, 256)])
        next_arrival = None

        def sendall(self, data):
            self.requests += 1
            super().sendall(data)

        def recv(self, size):
            nonlocal now
            if self.next_arrival is None:
                self.next_arrival = next(self.arrivals, (now, size))
            at, length = self.next_arrival
            if at - now > self.timeout:
                now += self.timeout
                raise TimeoutError("timed out")
            now = at
            self.next_arrival = None
            return super().recv(min(length, size))

    channel = DelayedRace()
    sockets["race"] = channel
    data = backup.read_nvdm(MAC, Reporter(log=lambda s: logs.append((now, s))), peb_count=2)
    assert data == b"".join(page(a) for a in range(0, 8192, 256))
    assert channel.requests == 32
    assert channel.timeout == 4.0
    assert [t for t, s in logs if "no data" in s] == [4.0, 16.5]
    assert [s for _, s in logs if "resumed" in s] == [
        "Block 1/2: data resumed after 12.5 s (7 response bytes).",
        "Block 1/2: data resumed after 14.9 s (256 response bytes).",
    ]


def test_cancel_stops_without_writing(sockets, tmp_path):
    cancel = threading.Event()

    def progress(p):
        if p.stage == "backup":
            cancel.set()

    out = tmp_path / "nvdm.bin"
    with pytest.raises(Cancelled):
        backup.backup_nvdm(MAC, out, Reporter(progress=progress, cancel=cancel), peb_count=4)
    assert not out.exists()
    assert sockets[backup.MDR_CHANNEL].sent[-1] == backup.MDR_FOTA_OFF


@pytest.fixture(scope="module")
def native_bridge_fixture(tmp_path_factory):
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    if sys.platform != "darwin" or not shutil.which("swiftc"):
        pytest.skip("native bridge fixture needs macOS and swiftc")
    root = Path(__file__).resolve().parents[1]
    fixture = tmp_path_factory.mktemp("bridge") / "rfcomm_fixture"
    subprocess.run(["swiftc", root / "tests/bridge_fixture/main.swift",
                    root / "packaging/macos/Bridge.swift", root / "packaging/macos/BridgeCounters.swift",
                    "-o", fixture], check=True)
    return fixture


def test_native_bridge_snapshot_across_real_timeout(native_bridge_fixture, sockets, monkeypatch):
    logs = []
    monkeypatch.setenv("XM4_BACKUP_BRIDGE_BIN", str(native_bridge_fixture))
    with pytest.raises(backup.BackupError, match="Timed out after 15 s"):
        backup.read_nvdm("stall", Reporter(log=logs.append), peb_count=1)
    snapshots = [s for s in logs if s.startswith("Bridge [")]
    assert len(snapshots) == 2
    assert "Bridge [pause]" in snapshots[0] and "Bridge [timeout]" in snapshots[1]
    for s in snapshots:
        assert "bt_rx=3510 B, bridge_to_app=3510 B, app_rx=3510 B" in s
        assert "app_to_bridge=168 B, bridge_to_bt=168 B" in s
        assert "bt_callbacks=13, last_chunk=270 B" in s
        assert "last_channel_state=open, helper=running" in s
    import re
    ages = [float(re.search(r"last_bt_rx_ago=([.\d]+)s", s)[1]) for s in snapshots]
    assert 3.8 <= ages[0] < 6 and 14.8 <= ages[1] < 17


def test_native_bridge_blocked_forward_and_channel_close(native_bridge_fixture):
    import time
    from xm4gui.engine.bridge_counters import open_monitored_bridge

    size = 512 * 1024
    with open_monitored_bridge(native_bridge_fixture, "blocked", 21, 4) as (sock, monitor):
        # Wait until the callback has counted the entire input but cannot finish its write.
        deadline = time.monotonic() + 3
        while True:
            snapshot = monitor.snapshot(0)
            if f"bt_rx={size} B" in snapshot:
                break
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert f"bridge_to_app={size} B" not in snapshot
        received = 0
        while chunk := sock.recv(65536):
            received += len(chunk)
        assert received == size
        final = monitor.snapshot(received)
        assert f"bt_rx={size} B, bridge_to_app={size} B, app_rx={size} B" in final
        assert "last_channel_state=closed" in final
        assert "reason=Bluetooth channel closed" in final


def test_all_2048_single_requests_are_ordered_and_verified(sockets):
    class Serial(FakeRace):
        sent = []

        def sendall(self, data):
            super().sendall(data)
            self.sent.append(struct.unpack_from("<I", data, 8)[0])

        def recv(self, size):
            return super().recv(min(size, 113))

    race = Serial()
    sockets["race"] = race
    logs = []
    data = backup.read_nvdm(MAC, Reporter(log=logs.append))
    expected = list(range(0, backup.TOTAL_SIZE, 256))
    assert race.sent == expected
    assert data == b"".join(page(addr) for addr in expected)
    assert logs.count("Verified response 256: address 0x0000FF00.") == 1


@pytest.mark.parametrize("address,label", [
    (0, "duplicates=[1 x2]"),
    (1, "unexpected(0x00000001)"),
    (4096, "unexpected(0x00001000)"),
    (512, "arrival=[1, 3]"),
])
def test_bad_address_stops_before_next_request(sockets, tmp_path, address, label):
    class BadAddress(FakeRace):
        sent = []

        def sendall(self, data):
            super().sendall(data)
            self.sent.append(struct.unpack_from("<I", data, 8)[0])
            if len(self.sent) == 2:
                struct.pack_into("<I", self.pending, 10, address)

    race = BadAddress()
    sockets["race"] = race
    out = tmp_path / "invalid.bin"
    with pytest.raises(backup.BackupError) as error:
        backup.backup_nvdm(MAC, out, peb_count=1)
    assert "expected address 0x00000100" in str(error.value)
    assert "missing (no complete reply)=[2]" in str(error.value)
    assert label in str(error.value)
    assert race.sent == [0, 256]
    assert not out.exists() and not out.with_name("invalid.bin.sha256").exists()
