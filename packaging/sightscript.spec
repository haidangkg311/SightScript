# PyInstaller spec. Run it on the operating system it is built for: PyInstaller does not cross-compile.
#   pyinstaller --noconfirm packaging/sightscript.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
src = root / "src" / "sightscript"

ocr_datas, ocr_binaries, ocr_imports = collect_all("rapidocr")  # loads its parts by name and brings the model

a = Analysis(
    [str(root / "packaging" / "entry.py")],
    pathex=[str(root / "src")],
    datas=[(str(src / "i18n" / "*.json"), "sightscript/i18n"), *ocr_datas],
    binaries=ocr_binaries,
    hiddenimports=[*ocr_imports, "sightscript.ui.main"],
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="SightScript", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="SightScript")
