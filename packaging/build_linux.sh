#!/bin/sh
# Build the portable directory and preserve its executable bits and Qt symlinks in a tarball.
set -eu
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
version=$("$PY" -c 'from xm4gui import __version__; print(__version__)')
"$PY" -m PyInstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller packaging/xm4gui.spec
archive="dist/XM4-Controls-$version-Linux-$(uname -m).tar.gz"
tar -czf "$archive" -C dist xm4gui
echo "Built $archive"

if command -v appimagetool >/dev/null 2>&1; then
    appdir=$(mktemp -d "$PWD/build/xm4-appdir.XXXXXX")
    trap 'rm -rf "$appdir"' EXIT
    mkdir -p "$appdir/usr/bin"
    cp -a dist/xm4gui/. "$appdir/usr/bin/"
    cat > "$appdir/AppRun" <<'RUN'
#!/bin/sh
exec "$(dirname "$0")/usr/bin/xm4gui" "$@"
RUN
    chmod +x "$appdir/AppRun"
    cat > "$appdir/xm4gui.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=XM4 Controls
Exec=xm4gui
Icon=xm4gui
Categories=AudioVideo;Utility;
DESKTOP
    cp xm4gui/ui/resources/icon.png "$appdir/xm4gui.png"
    ARCH="$(uname -m)" appimagetool "$appdir" "dist/XM4-Controls-$version-Linux-$(uname -m).AppImage"
fi
