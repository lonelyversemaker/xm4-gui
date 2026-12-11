"""Select the WH-1000XM4 MDR control channel on each platform."""

import socket
import sys

from xm4_optimizer.transport.sony_control import SonyControlClient as _SonyControlClient

if sys.platform == "win32" or (sys.platform.startswith("linux") and not hasattr(socket, "BTPROTO_L2CAP")):
    class SonyControlClient(_SonyControlClient):
        @classmethod
        def connect(cls, bd_addr: str, channel: int = 11):
            # This headset uses channel 11 when the platform has no raw SDP socket.
            return super().connect(bd_addr, channel=channel)
else:
    SonyControlClient = _SonyControlClient
