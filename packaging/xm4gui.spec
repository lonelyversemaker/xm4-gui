# PyInstaller spec: pyinstaller packaging/xm4gui.spec (run from the repo root via build_macos.sh / build_linux.sh)
import os
import sys
import runpy

block_cipher = None
root = os.path.abspath(os.path.join(SPECPATH, ".."))
version = runpy.run_path(os.path.join(root, "xm4gui", "__init__.py"))["__version__"]
bridge = os.environ.get("XM4_PREBUILT_BRIDGE")
# "universal2" needs a universal2 Python (python.org installer) and universal2 wheels.
target_arch = os.environ.get("XM4_TARGET_ARCH") or None
# xm4_optimizer may be an editable install, which PyInstaller cannot discover on its own.
import xm4_optimizer
from PyInstaller.utils.hooks import collect_submodules
xm4_root = os.path.dirname(os.path.dirname(xm4_optimizer.__file__))
icon = os.path.join(root, "xm4gui", "ui", "resources", "icon.png")

a = Analysis(
    [os.path.join(root, "packaging", "launcher.py")],
    pathex=[root, xm4_root],
    binaries=[(bridge, ".")] if bridge else [],
    datas=[(icon, "xm4gui/ui/resources")],
    # Only the transport and firmware table are needed; the DSP code (numpy) is left out.
    hiddenimports=["xm4gui.ui.main_window", "xm4_optimizer.firmware"] + collect_submodules("xm4_optimizer.transport"),
    excludes=["tkinter", "numpy", "PySide6.Qt3DCore", "PySide6.QtWebEngineCore", "PySide6.QtQuick", "PySide6.QtQml"],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="xm4gui", console=False, icon=icon,
          target_arch=target_arch)
coll = COLLECT(exe, a.binaries, a.datas, name="xm4gui")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="XM4 Controls.app",
        icon=icon,
        bundle_identifier="local.xm4gui.controls",
        info_plist={
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSBluetoothAlwaysUsageDescription": "XM4 Controls talks to your Sony WH-1000XM4 over Bluetooth to read its status, back up its calibration and install firmware.",
            "NSHighResolutionCapable": True,
        },
    )
