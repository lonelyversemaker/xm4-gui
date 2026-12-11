param([string]$Python = ".venv\Scripts\python.exe")
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    $version = & $Python -c "from xm4gui import __version__; print(__version__)"
    if ($LASTEXITCODE -ne 0) { throw "Cannot read the project version" }
    $arch = & $Python -c "import platform; print(platform.machine().lower())"
    if ($LASTEXITCODE -ne 0 -or $arch -ne "amd64") { throw "Use x64 CPython to build the Windows x64 package" }
    & $Python -m PyInstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller packaging/xm4gui.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    $archive = "dist/XM4-Controls-$version-Windows-x64.zip"
    & $Python -m zipfile -c $archive dist/xm4gui
    if ($LASTEXITCODE -ne 0) { throw "Could not create ZIP archive" }
    Write-Output "Built $archive"
} finally {
    Pop-Location
}
