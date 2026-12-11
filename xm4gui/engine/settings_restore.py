"""Restore selected WH-1000XM4 settings and verify them against a fresh snapshot."""

from dataclasses import dataclass, field
from pathlib import Path
import re
import time

from xm4_optimizer.transport.sony_control import SonyControlError

from .backup import read_nvdm
from .control import SonyControlClient
from .compare import BackupReference, active_values
from .events import Cancelled, Progress, Reporter

SERIAL = ("production", "model_serial")
SERIAL_ITEM = b"\x0aproduction\x0cmodel_serial"
READ_PREFIX = bytes.fromhex("ff 06 00 01 00 00 01")
WRITE_PREFIX = bytes.fromhex("ff 06 00 01 00 00 03")
READ_REPLY = bytes.fromhex("ff 06 01 00 02 00 02")
WRITE_STATUS_PREFIX = bytes.fromhex("ff 01 01 00 02 00")
READBACK_WINDOW_S = 20.0
READBACK_INTERVAL_S = 2.0

FLAG = rb"[01]"
CURVE = rb"-?[0-9]{1,2}(:-?[0-9]{1,2}){5}"
# Only user settings from the stock 3.0.1 table. Apply profiles before their
# selectors, and do potentially connection-changing settings last.
FORMATS = {
    "beep_guidance": FLAG,
    "assignable_btn": rb"[0-8]", "assignable_btn_remote": rb"[0-8]",
    "eq_manual": CURVE, "eq_custom1": CURVE, "eq_custom2": CURVE, "eq_preset": rb"[0-9]{1,2}",
    "nc_asm_step": rb"[0-9]{1,2}", "nc_asm_mode": rb"[0-9]",
    "dsee": FLAG, "touch_panel_disabled": FLAG, "auto_playback_stop": FLAG,
    "stc_sense_mode": rb"[0-9]", "stc_enable": FLAG, "sound_quality": FLAG, "multi_device": FLAG,
}


def supported(key: str, value: bytes) -> bool:
    return key in FORMATS and len(value) <= 24 and re.fullmatch(FORMATS[key], value) is not None


def item_name(key: str) -> bytes:
    if key not in FORMATS:
        raise ValueError(f"Unsupported setting: {key}")
    name = key.encode("ascii")
    return b"\x06config" + bytes([len(name)]) + name


@dataclass(frozen=True)
class SettingsBackup:
    path: Path
    values: dict[str, bytes]
    serial: bytes | None


    @classmethod
    def from_reference(cls, reference: BackupReference) -> "SettingsBackup | None":
        if not reference.hardware_layout:
            return None
        records = reference.records
        values = {key: records["config", key] for key in FORMATS if ("config", key) in records}
        if not any(supported(k, v) for k, v in values.items()):
            return None
        return cls(reference.path, values, records.get(SERIAL))


def load_settings(path: Path) -> SettingsBackup:
    backup = SettingsBackup.from_reference(BackupReference.load(path))
    if backup is None:
        raise ValueError("No supported settings in this backup")
    return backup


@dataclass
class SettingsResult:
    entries: dict[str, str] = field(default_factory=dict)


class SettingsClient(SonyControlClient):
    def _read_named(self, name: bytes, deadline: float | None = None) -> bytes:
        self._send(READ_PREFIX + name)
        prefix = READ_REPLY + name
        until = time.monotonic() + self._timeout_s
        for reply in self._receive(min(until, deadline) if deadline is not None else until):
            if not reply.startswith(prefix):
                continue
            if len(reply) >= len(prefix) + 2:
                length = int.from_bytes(reply[len(prefix):len(prefix) + 2], "big")
                value = reply[len(prefix) + 2:]
                if len(value) == length:
                    return value
            raise ValueError("Unexpected NVDM value length")
        raise TimeoutError("Headset did not return this setting")

    def get_setting(self, key: str, deadline: float | None = None) -> bytes:
        value = self._read_named(item_name(key), deadline)
        if not supported(key, value):
            raise ValueError(f"Unsupported value format on headset for {key}")
        return value

    def check_device(self, serial: bytes | None) -> None:
        if self.get_firmware_version() != "3.0.1":
            raise ValueError("Expected headset firmware 3.0.1")
        if serial is not None and self._read_named(SERIAL_ITEM) != serial:
            raise ValueError("Headset identity differs from reference backup")

    def set_setting(self, key: str, value: bytes) -> bytes | None:
        if not supported(key, value):
            raise ValueError(f"Unsupported setting or value: {key}")
        self._send(WRITE_PREFIX + item_name(key) + len(value).to_bytes(2, "big") + value)
        for reply in self._receive(time.monotonic() + self._timeout_s):
            if len(reply) == len(WRITE_STATUS_PREFIX) + 1 and reply.startswith(WRITE_STATUS_PREFIX):
                return reply
        return None


def _restore_one(client: SettingsClient, key: str, target: bytes, report: Reporter) -> str:
    before = client.get_setting(key)
    report.log(f"config/{key}: headset={before.decode()}, backup={target.decode()}")
    if before == target:
        return "already_matches"
    report.check_cancel()
    started = time.monotonic()
    report.log(f"config/{key}: requesting MDR write {before.decode()} -> {target.decode()}")
    response = client.set_setting(key, target)
    report.log(f"config/{key}: write response={response.hex() if response else 'none'}")
    deadline = started + READBACK_WINDOW_S
    while time.monotonic() < deadline:
        try:
            after = client.get_setting(key, deadline)
        except TimeoutError:
            report.log(f"config/{key}: readback timed out", "warning")
        else:
            report.log(f"config/{key}: MDR readback={after.decode()} ({time.monotonic() - started:.1f} s)")
            if after == target:
                return "restored"
        time.sleep(max(0.0, min(READBACK_INTERVAL_S, deadline - time.monotonic())))
    return "unconfirmed"


def _selection(backup: SettingsBackup, selected: tuple[str, ...]) -> list[str]:
    chosen = set(selected)
    if not chosen or not all(supported(k, backup.values.get(k, b"")) for k in chosen):
        raise ValueError("Select supported settings present in the backup")
    return [k for k in FORMATS if k in chosen]


def restore_settings(mac: str, backup: SettingsBackup, selected: tuple[str, ...], report: Reporter) -> SettingsResult:
    keys = _selection(backup, selected)
    result = SettingsResult()
    report.check_cancel()
    with SettingsClient.connect(mac) as client:
        client.check_device(backup.serial)
        for i, key in enumerate(keys):
            report.progress(Progress("settings_restore", i, len(keys)))
            try:
                report.check_cancel()
                status = _restore_one(client, key, backup.values[key], report)
            except Cancelled:
                result.entries.update(dict.fromkeys(keys[i:], "not_attempted"))
                break
            except (TimeoutError, ValueError) as error:
                report.log(f"config/{key}: {error}", "warning")
                status = "unconfirmed"
            except (SonyControlError, OSError) as error:
                report.log(f"config/{key}: connection interrupted ({error})", "error")
                result.entries[key] = "unconfirmed"
                result.entries.update(dict.fromkeys(keys[i + 1:], "not_attempted"))
                break
            result.entries[key] = status
            report.log(f"config/{key}: {status}", "warning" if status == "unconfirmed" else "info")
        else:
            report.progress(Progress("settings_restore", len(keys), len(keys)))
    return result


def verify_settings(mac: str, backup: SettingsBackup, selected: tuple[str, ...], report: Reporter) -> SettingsResult:
    keys = _selection(backup, selected)
    live = {}
    report.check_cancel()
    with SettingsClient.connect(mac) as client:
        client.check_device(backup.serial)
        for key in keys:
            report.check_cancel()
            try:
                live[key] = client.get_setting(key)
            except (ValueError, TimeoutError) as error:
                report.log(f"config/{key}: {error}", "warning")
    records = active_values(read_nvdm(mac, report), hardware_only=True)
    if backup.serial is not None and records.get(SERIAL) != backup.serial:
        raise ValueError("Headset identity differs from reference backup")
    result = SettingsResult()
    for key in keys:
        stored = records.get(("config", key))
        target = backup.values[key]
        if key not in live or stored is None:
            status = "unconfirmed"
        else:
            status = "verified" if live[key] == stored == target else "differs"
        result.entries[key] = status
        report.log(f"config/{key}: backup={target.decode()}, MDR={live.get(key, b'?').decode()}, "
                   f"NVDM={(stored or b'?').decode('ascii', 'backslashreplace')} — {status}",
                   "success" if status == "verified" else "warning")
    return result
