from types import SimpleNamespace

import pytest
from xm4_optimizer.nvdm.parser import serialize_nvdm_partition
from xm4_optimizer.nvdm.peb import PEB_DATA_START_OFFSET, PEB_SIZE

from xm4gui.engine import settings_restore as engine
from xm4gui.engine.events import Reporter

TARGET = {key: b"1" for key in engine.FORMATS}
TARGET.update(eq_manual=b"10:0:0:2:4:6", eq_custom1=b"0:5:0:4:3:7", eq_custom2=b"3:0:0:2:4:6",
              eq_preset=b"2", nc_asm_step=b"19", assignable_btn=b"2")


def snapshot(values):
    data = bytearray(serialize_nvdm_partition([("config", key, value) for key, value in values.items()]
                                               + [("production", "model_serial", b"fixture")]))
    for off in range(PEB_SIZE, len(data), PEB_SIZE):
        data[off:off + PEB_DATA_START_OFFSET] = data[:PEB_DATA_START_OFFSET]
    return bytes(data)


class Headset(engine.SettingsClient):
    def __init__(self):
        self.stored = {k: (b"0:0:0:0:0:0" if k in ("eq_manual", "eq_custom1", "eq_custom2") else b"0")
                       for k in TARGET}
        self.serial = b"fixture"
        self.version = "3.0.1"
        self.writes = []
        self.pending = []
        self.write_status = bytes.fromhex("ff010100020000")
        self.deferred = {}
        self.apply_at = 0
        self._timeout_s = 1

    def _send(self, payload):
        read = bytes.fromhex("ff060001000001")
        write = bytes.fromhex("ff060001000003")
        field = payload[7:]
        n = 1 + field[0]
        end = n + 1 + field[n]
        key = field[n + 1:end].decode()
        if payload.startswith(read):
            assert field[end:] == b""
            if key in self.deferred and engine.time.monotonic() >= self.apply_at:
                self.stored[key] = self.deferred.pop(key)
            value = self.serial if key == "model_serial" else self.stored[key]
            self.pending = [bytes.fromhex("ff060100020002") + field + len(value).to_bytes(2, "big") + value]
        else:
            assert payload.startswith(write) and field.startswith(b"\x06config") and key in TARGET
            value = field[end+2:]
            assert field[end:end+2] == len(value).to_bytes(2, "big")
            self.writes.append(key)
            self.deferred[key] = value
            self.pending = [] if self.write_status is None else [self.write_status]

    def _receive(self, deadline):
        yield from self.pending

    def get_firmware_version(self):
        return self.version

    def close(self):
        pass


@pytest.fixture
def setup_headset(tmp_path, monkeypatch):
    path = tmp_path / "reference.bin"
    path.write_bytes(snapshot(TARGET))
    headset = Headset()
    monkeypatch.setattr(engine.SettingsClient, "connect", lambda mac: headset)
    monkeypatch.setattr(engine, "read_nvdm", lambda mac, report: snapshot(headset.stored))
    return headset, engine.load_settings(path)


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    def advance(seconds):
        now[0] += seconds
    monkeypatch.setattr(engine, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=advance))
    return now


def test_restore_all_skip_and_verify(setup_headset, monkeypatch):
    headset, backup = setup_headset
    headset.stored["eq_custom1"] = TARGET["eq_custom1"]
    keys = tuple(reversed(TARGET))
    first = engine.restore_settings("xm4", backup, keys, Reporter())
    assert first.entries.pop("eq_custom1") == "already_matches"
    assert set(first.entries.values()) == {"restored"}
    assert headset.writes == [k for k in TARGET if k != "eq_custom1"]
    second = engine.restore_settings("xm4", backup, keys, Reporter())
    assert set(second.entries.values()) == {"already_matches"}
    assert len(headset.writes) == len(keys) - 1
    assert set(engine.verify_settings("xm4", backup, keys, Reporter()).entries.values()) == {"verified"}
    monkeypatch.setattr(engine, "read_nvdm", lambda *args: snapshot(dict(TARGET, eq_custom2=b"1:2:3:4:5:6")))
    result = engine.verify_settings("xm4", backup, ("eq_custom1", "eq_custom2"), Reporter())
    assert result.entries == {"eq_custom1": "verified", "eq_custom2": "differs"}


@pytest.mark.parametrize("response", [bytes.fromhex("ff010100020000"), None])
def test_delayed_confirmation(setup_headset, clock, response):
    headset, backup = setup_headset
    headset.write_status = response
    headset.apply_at = 10
    result = engine.restore_settings("xm4", backup, ("beep_guidance",), Reporter())
    assert result.entries == {"beep_guidance": "restored"}
    assert clock[0] == 10 and headset.writes == ["beep_guidance"]


@pytest.mark.parametrize("response", [bytes.fromhex("ff010100020000"), bytes.fromhex("ff010100020001"), None])
def test_unconfirmed_continues_without_resending(setup_headset, clock, response):
    headset, backup = setup_headset
    headset.write_status = response
    headset.apply_at = float("inf")
    headset.stored["dsee"] = TARGET["dsee"]
    result = engine.restore_settings("xm4", backup, ("beep_guidance", "dsee"), Reporter())
    assert result.entries == {"beep_guidance": "unconfirmed", "dsee": "already_matches"}
    assert clock[0] == engine.READBACK_WINDOW_S and headset.writes == ["beep_guidance"]


@pytest.mark.parametrize(("field", "value"), [("version", "2.5.0"), ("serial", b"different")])
def test_preflight_is_read_only_on_error(setup_headset, field, value):
    headset, backup = setup_headset
    setattr(headset, field, value)
    with pytest.raises(ValueError):
        engine.restore_settings("xm4", backup, ("dsee",), Reporter())
    assert not headset.writes


def test_missing_invalid_or_unlisted_reference(setup_headset):
    headset, backup = setup_headset
    backup.values.pop("eq_manual")
    backup.values["beep_guidance"] = b"\x01"
    for key in ("eq_manual", "beep_guidance", "boot_option"):
        with pytest.raises(ValueError):
            engine.restore_settings("xm4", backup, ("dsee", key), Reporter())
    assert not headset.writes


def test_lost_connection_marks_partial_result(setup_headset, monkeypatch):
    headset, backup = setup_headset
    read = headset.get_setting
    def flaky(key, deadline=None):
        if key == "eq_preset":
            raise ConnectionResetError("disconnected")
        return read(key, deadline)
    monkeypatch.setattr(headset, "get_setting", flaky)
    result = engine.restore_settings("xm4", backup, ("eq_manual", "eq_preset", "multi_device"), Reporter())
    assert result.entries == {"eq_manual": "restored", "eq_preset": "unconfirmed", "multi_device": "not_attempted"}
    assert headset.writes == ["eq_manual"]
