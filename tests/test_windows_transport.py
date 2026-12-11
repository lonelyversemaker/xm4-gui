"""Check the Windows ABI and control transport without requiring a Bluetooth radio."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Bluetooth API")


def test_win64_bluetooth_abi():
    import ctypes
    import socket
    from xm4gui.engine.windows_devices import DeviceInfo, SearchParams

    assert ctypes.sizeof(DeviceInfo) == 560
    assert DeviceInfo.szName.offset == 64
    assert ctypes.sizeof(SearchParams) == 40
    assert socket.AF_BLUETOOTH and socket.BTPROTO_RFCOMM
    api = ctypes.WinDLL("bthprops.cpl")
    assert api.BluetoothFindFirstDevice and api.BluetoothFindNextDevice and api.BluetoothFindDeviceClose


def test_settings_and_status_use_windows_control_channel(monkeypatch):
    from xm4_optimizer.transport.sony_control import SonyControlClient as Base
    from xm4gui.engine.device import SonyControlClient
    from xm4gui.engine.settings_restore import SettingsClient

    monkeypatch.setattr(Base, "connect", classmethod(lambda cls, addr, channel: (cls, addr, channel)))
    for client in (SonyControlClient, SettingsClient):
        assert client.connect("headset") == (client, "headset", 11)
