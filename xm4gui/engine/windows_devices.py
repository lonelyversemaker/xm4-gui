"""Enumerate connected classic Bluetooth devices through the Windows Bluetooth API."""

import ctypes
from ctypes import wintypes


class SearchParams(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("fReturnAuthenticated", wintypes.BOOL),
        ("fReturnRemembered", wintypes.BOOL),
        ("fReturnUnknown", wintypes.BOOL),
        ("fReturnConnected", wintypes.BOOL),
        ("fIssueInquiry", wintypes.BOOL),
        ("cTimeoutMultiplier", wintypes.BYTE),
        ("hRadio", wintypes.HANDLE),
    ]


class DeviceInfo(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("address", ctypes.c_uint64),
        ("ulClassofDevice", wintypes.ULONG),
        ("fConnected", wintypes.BOOL),
        ("fRemembered", wintypes.BOOL),
        ("fAuthenticated", wintypes.BOOL),
        ("stLastSeen", wintypes.WORD * 8),
        ("stLastUsed", wintypes.WORD * 8),
        ("szName", wintypes.WCHAR * 248),
    ]


def list_connected_devices() -> list[tuple[str, str]]:
    api = ctypes.WinDLL("bthprops.cpl", use_last_error=True)
    api.BluetoothFindFirstDevice.argtypes = [ctypes.POINTER(SearchParams), ctypes.POINTER(DeviceInfo)]
    api.BluetoothFindFirstDevice.restype = wintypes.HANDLE
    api.BluetoothFindNextDevice.argtypes = [wintypes.HANDLE, ctypes.POINTER(DeviceInfo)]
    api.BluetoothFindNextDevice.restype = wintypes.BOOL
    api.BluetoothFindDeviceClose.argtypes = [wintypes.HANDLE]
    api.BluetoothFindDeviceClose.restype = wintypes.BOOL

    params = SearchParams(dwSize=ctypes.sizeof(SearchParams), fReturnConnected=True)
    device = DeviceInfo(dwSize=ctypes.sizeof(DeviceInfo))
    handle = api.BluetoothFindFirstDevice(ctypes.byref(params), ctypes.byref(device))
    if not handle:
        error = ctypes.get_last_error()
        if error == 259:  # ERROR_NO_MORE_ITEMS
            return []
        raise ctypes.WinError(error)
    devices = []
    try:
        while True:
            if device.fConnected:
                address = device.address.to_bytes(8, "big")[-6:].hex(":").upper()
                devices.append((address, device.szName))
            if not api.BluetoothFindNextDevice(handle, ctypes.byref(device)):
                error = ctypes.get_last_error()
                if error != 259:
                    raise ctypes.WinError(error)
                return devices
    finally:
        api.BluetoothFindDeviceClose(handle)


def is_device_connected(address: str) -> bool:
    return any(mac == address.upper() for mac, _ in list_connected_devices())
