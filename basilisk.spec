# PyInstaller build for the Basilisk deck. Build with:  pyinstaller --noconfirm basilisk.spec
# Output: dist/Basilisk(.exe) on Linux/Windows, dist/Basilisk.app on macOS. Bundles the Meridian firm pack
# (synthetic) and the recorded demo takes so replay works with no keys. Never bundles .env or basilisk.ini.
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
datas = [(str(ROOT / "firm-packs" / "meridian"), "firm-packs/meridian"),
         (str(ROOT / "eval" / "replays"), "eval/replays")]

a = Analysis([str(ROOT / "scripts" / "basilisk_app.py")], pathex=[str(ROOT / "src")], datas=datas,
             hiddenimports=["openpyxl", "docx", "pdfplumber"], excludes=["pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="Basilisk", console=False, upx=False)
if sys.platform == "darwin":
    app = BUNDLE(exe, name="Basilisk.app", bundle_identifier="org.cobaltbasilisk.deck")
