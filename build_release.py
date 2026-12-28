r"""Build a single-file Windows release with 64-bit Python 3.12.

    py -3.12 -m venv .venv-build
    .venv-build\Scripts\python -m pip install pyinstaller==6.22.3 pillow==13.0.0
    .venv-build\Scripts\python build_release.py
"""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import sysconfig
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "OMSI-DDU-BCP-Installer"
VERSION = "1.0.0"


def build():
    if sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Use Windows x64 Python to build the release.")
    subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=ROOT, check=True)
    BUILD.mkdir(exist_ok=True)
    version = tuple(map(int, VERSION.split("."))) + (0,)
    info = BUILD / "version.txt"
    info.write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={version}, prodvers={version}, mask=0x3f,
                      flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('FileDescription', 'OMSI 2 DDU / BCP Installer'),
        StringStruct('FileVersion', '{VERSION}'),
        StringStruct('ProductName', 'OMSI 2 DDU / BCP Installer'),
        StringStruct('ProductVersion', '{VERSION}'),
        StringStruct('OriginalFilename', '{NAME}.exe'),
        StringStruct('LegalCopyright', 'Copyright (c) 2026 mizuki')
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])""", encoding="utf-8")
    runtime = Path(sys.base_prefix)
    notices = {
        "LICENSE": ROOT / "LICENSE",
        "assets/NOTICE.md": ROOT / "assets/NOTICE.md",
        "licenses/Python.txt": runtime / "LICENSE.txt",
        "licenses/Tk.txt": runtime / "tcl/tk8.6/license.terms",
    }
    files = {**notices, **{f"assets/{p.name}": p for p in (ROOT / "assets").glob("*.png")}}
    data = []
    for path, src in files.items():
        data.extend(["--add-data", f"{src}:{Path(path).parent}"])
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
        "--noupx", "--name", NAME, "--specpath", str(BUILD), "--version-file", str(info),
        "--icon", str(ROOT / "assets/octopus-icon.png"), *data, str(ROOT / "installer_gui.pyw"),
    ], cwd=ROOT, check=True)

    exe = DIST / f"{NAME}.exe"
    archive = DIST / f"{NAME}-{VERSION}-win-x64.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        z.write(exe, exe.name)
        for path, src in notices.items():
            z.write(src, path)
        for guide in [*ROOT.glob("README*.md"), *ROOT.glob("docs/installer*.png")]:
            z.write(guide, guide.relative_to(ROOT))
    with (DIST / "SHA256SUMS.txt").open("w", encoding="ascii", newline="\n") as sums:
        for item in (exe, archive):
            sums.write(f"{sha256(item.read_bytes()).hexdigest()}  {item.name}\n")
            print(item)


if __name__ == "__main__":
    build()
