"""Compare committed NVDM values by (group, name) across two snapshots."""

from dataclasses import dataclass
import hashlib
from pathlib import Path

from xm4_optimizer.nvdm.item import DATA_ITEM_HEADER_SIZE, DataItemStatus, parse_item_header
from xm4_optimizer.nvdm.peb import PEB_DATA_START_OFFSET, PEB_SIZE
from xm4_optimizer.nvdm.parser import parse_nvdm_image

from .backup import TOTAL_SIZE, read_nvdm
from .events import Reporter


@dataclass(frozen=True)
class Comparison:
    reference: Path
    unchanged: int
    added: list[tuple[str, str]]
    removed: list[tuple[str, str]]
    changed: list[tuple[str, str]]


def active_values(data: bytes, *, hardware_only: bool = False) -> dict[tuple[str, str], bytes]:
    if len(data) != TOTAL_SIZE or data[:4] != b"NVDM":
        raise ValueError("Expected a 512 KiB WH-1000XM4 NVDM backup.")
    # The dependency's strict reader can stop silently on an overlong record.
    # Require complete hardware blocks for a restore source or verification.
    for start in range(0, TOTAL_SIZE, PEB_SIZE):
        block = data[start:start + PEB_SIZE]
        if not hardware_only and block == b"\xff" * PEB_SIZE:
            continue
        if block[:4] != b"NVDM":
            raise ValueError(f"Missing NVDM header in block {start // PEB_SIZE + 1}")
        pos = PEB_DATA_START_OFFSET
        while pos < PEB_SIZE:
            if block[pos] == 0xff and block[pos:] == b"\xff" * (PEB_SIZE - pos):
                break
            if block[pos] not in (DataItemStatus.VALID, DataItemStatus.DELETE, DataItemStatus.WRITING):
                raise ValueError(f"Unexpected record in block {start // PEB_SIZE + 1} at {pos}")
            header = parse_item_header(block[pos:pos + DATA_ITEM_HEADER_SIZE])
            pos += header.total_record_size
            if pos > PEB_SIZE:
                raise ValueError(f"Truncated record in block {start // PEB_SIZE + 1}")
            aligned = (pos + 3) & ~3
            if aligned < PEB_SIZE and block[aligned] in (DataItemStatus.VALID, DataItemStatus.DELETE, DataItemStatus.WRITING):
                pos = aligned
    parsed = parse_nvdm_image(data, strict=True)
    if parsed.corrupted_items or not parsed.active_items:
        raise ValueError("Cannot verify the active records in this NVDM image.")
    return {key: item.value for key, item in parsed.active_items.items()}


def read_reference(reference: Path) -> bytes:
    with reference.open("rb") as file:
        data = file.read(TOTAL_SIZE + 1)
    sidecar = reference.with_name(reference.name + ".sha256")
    if sidecar.exists():
        fields = sidecar.read_text(encoding="utf-8").split()
        if not fields or fields[0].lower() != hashlib.sha256(data).hexdigest():
            raise ValueError("Backup file does not match its SHA-256 sidecar.")
    return data


@dataclass(frozen=True)
class BackupReference:
    path: Path
    records: dict[tuple[str, str], bytes]
    hardware_layout: bool

    @classmethod
    def load(cls, path: Path) -> "BackupReference":
        data = read_reference(path)
        records = active_values(data)
        hardware_layout = all(data[pos:pos + 4] == b"NVDM" for pos in range(0, len(data), PEB_SIZE))
        return cls(path, records, hardware_layout)


def compare_backup(mac: str, reference: Path | BackupReference, report: Reporter) -> Comparison:
    if isinstance(reference, Path):
        reference = BackupReference.load(reference)
    before = reference.records
    report.check_cancel()
    current = active_values(read_nvdm(mac, report))
    report.check_cancel()
    common = before.keys() & current.keys()
    changed = sorted(key for key in common if before[key] != current[key])
    return Comparison(reference.path, len(common) - len(changed), sorted(current.keys() - before.keys()),
                      sorted(before.keys() - current.keys()), changed)
