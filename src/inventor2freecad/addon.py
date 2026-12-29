"""Find FreeCAD and prepare a private, patched copy of InventorLoader."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

REPOSITORY = "https://github.com/jmplonka/InventorLoader.git"
COMMIT = "e94bdf5"
PACKAGES = ["olefile==0.47", "ezdxf==1.4.5", "fonttools", "pyparsing", "typing_extensions", "xlrd==1.2.0", "xlwt==1.3.0", "xlutils==2.0.0"]


def find_freecad(given: str | None) -> Path:
    """Return the bin folder of FreeCAD."""
    if given:
        path = Path(given)
        candidates = [path, path / "bin", path.parent]
    else:
        candidates = [Path(p).parent for p in (shutil.which("freecadcmd"), shutil.which("FreeCADCmd")) if p]
        for root in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA"))):
            candidates += [p / "bin" for base in (Path(root), Path(root) / "Programs") for p in sorted(base.glob("FreeCAD*"), reverse=True)]
    for folder in candidates:
        if executable(folder, "freecadcmd"):
            return folder
    raise SystemExit("FreeCAD was not found. Pass its folder with --freecad.")


def executable(folder: Path, name: str) -> Path | None:
    """Path of a FreeCAD program, whatever its spelling on this platform."""
    for option in (name, {"freecadcmd": "FreeCADCmd", "freecad": "FreeCAD"}.get(name, name)):
        for suffix in (".exe", ""):
            if (folder / (option + suffix)).is_file():
                return folder / (option + suffix)
    return None


def prepare(cache: Path, freecad: Path) -> tuple[Path, Path]:
    """Download InventorLoader and its packages once. Returns (addon folder, package folder)."""
    addon, packages = cache / f"InventorLoader-{COMMIT}", cache / "packages"
    cache.mkdir(parents=True, exist_ok=True)
    if not (addon / ".ready").exists():
        print(f"Downloading InventorLoader ({COMMIT}) ...")
        if addon.exists():
            raise SystemExit(f"Incomplete download, please delete it and try again: {addon}")
        patch = Path(__file__).with_name("inventorloader.patch")
        run = lambda *args: subprocess.run(["git", "-c", "core.autocrlf=false", *args], check=True)  # noqa: E731
        run("clone", "--quiet", REPOSITORY, str(addon))
        run("-C", str(addon), "checkout", "--quiet", COMMIT)
        run("-C", str(addon), "apply", "--ignore-whitespace", str(patch))
        (addon / ".ready").touch()
    if not (packages / ".ready").exists():
        print("Installing Python packages for InventorLoader ...")
        python = executable(freecad, "python") or executable(freecad, "python3")
        if not python:
            raise SystemExit(f"No Python interpreter next to FreeCAD in {freecad}")
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", "--upgrade", "--target", str(packages), *PACKAGES], check=True)
        (packages / ".ready").touch()
    return addon, packages
