import hashlib

import pytest
from xm4_optimizer.nvdm.parser import serialize_nvdm_partition

from xm4gui.engine import compare
from xm4gui.engine.events import Reporter


def image(items):
    return serialize_nvdm_partition(items).ljust(compare.TOTAL_SIZE, b"\xff")


def test_compare_reads_headset_and_returns_names(tmp_path, monkeypatch):
    reference = tmp_path / "before.bin"
    baseline = image([("config", "keep", b"A"), ("config", "edit", b"B"), ("BT", "remove", b"C")])
    reference.write_bytes(baseline)
    reference.with_suffix(".bin.sha256").write_text(hashlib.sha256(baseline).hexdigest())
    current = image([("config", "keep", b"A"), ("config", "edit", b"private-test-value"),
                     ("config", "new", b"D")])
    calls = []
    def read(mac, report):
        calls.append(mac)
        return current
    monkeypatch.setattr(compare, "read_nvdm", read)
    result = compare.compare_backup("headset", reference, Reporter())
    assert calls == ["headset"]
    assert result.unchanged == 1
    assert result.changed == [("config", "edit")]
    assert result.removed == [("BT", "remove")]
    assert result.added == [("config", "new")]
    assert "private-test-value" not in repr(result)
    assert reference.read_bytes() == baseline


@pytest.mark.parametrize("bad_sidecar", [True, False])
def test_bad_reference_fails_before_connect(tmp_path, monkeypatch, bad_sidecar):
    reference = tmp_path / "bad.bin"
    reference.write_bytes(image([("config", "eq", b"A")]) if bad_sidecar else b"firmware")
    if bad_sidecar:
        reference.with_suffix(".bin.sha256").write_text("0" * 64)
    monkeypatch.setattr(compare, "read_nvdm", lambda *args: pytest.fail("unexpected Bluetooth read"))
    with pytest.raises(ValueError):
        compare.compare_backup("headset", reference, Reporter())


def test_reindex_is_not_a_value_change(tmp_path, monkeypatch):
    from xm4_optimizer.nvdm.item import serialize_item_record
    from xm4_optimizer.nvdm.peb import PEB_DATA_START_OFFSET

    def snapshot(index_high):
        raw = bytearray(image([("config", "keep", b"A")]))
        record = serialize_item_record("config", "keep", b"A", 0, PEB_DATA_START_OFFSET, 1,
                                       index=8, data_type=index_high)
        raw[PEB_DATA_START_OFFSET:PEB_DATA_START_OFFSET + len(record)] = record
        return bytes(raw)

    reference = tmp_path / "before.bin"
    reference.write_bytes(snapshot(1))
    monkeypatch.setattr(compare, "read_nvdm", lambda *args: snapshot(2))
    result = compare.compare_backup("headset", reference, Reporter())
    assert result.unchanged == 1
    assert not result.changed


def test_overlong_following_record_is_rejected():
    from xm4_optimizer.nvdm.item import serialize_item_record
    from xm4_optimizer.nvdm.peb import PEB_DATA_START_OFFSET

    record = serialize_item_record("config", "good", b"A", 0, PEB_DATA_START_OFFSET, 1)
    raw = bytearray(image([("config", "good", b"A")]))
    raw[PEB_DATA_START_OFFSET + len(record)] = 0xfc
    with pytest.raises(ValueError, match="Truncated record"):
        compare.active_values(bytes(raw))
