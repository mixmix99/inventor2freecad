"""Command line: convert a folder of Inventor files."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath

from . import __version__
from .addon import executable, find_freecad, prepare
from .fasteners import countersunk_screw
from .iam import AssemblyError, read_assembly

SCRIPTS = Path(__file__).with_name("freecad_scripts")


class Runner:
    """Runs scripts inside FreeCAD, without a window and without the user's settings."""

    def __init__(self, freecad: Path, addon: Path, packages: Path, work: Path, timeout: int):
        self.freecad, self.work, self.timeout = freecad, work, timeout
        home = work / "home"
        home.mkdir()
        self.env = dict(os.environ, FREECAD_USER_HOME=str(home), QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", I2F_PATHS=os.pathsep.join([str(addon), str(packages)]))
        plugins = freecad.parent / "lib" / "qt6" / "plugins"
        if plugins.is_dir():
            self.env.update(QT_PLUGIN_PATH=str(plugins), QT_QPA_PLATFORM_PLUGIN_PATH=str(plugins / "platforms"))

    def run(self, script: str, key: str, job: dict, program: str = "freecadcmd") -> dict:
        """Run one job and return the result the script wrote."""
        source, target = self.work / f"{key}.job.json", self.work / f"{key}.result.json"
        source.write_text(json.dumps(dict(job, result=str(target))), encoding="utf-8")
        tool = executable(self.freecad, program)
        if not tool:
            return dict(error=f"{program} not found")
        try:
            done = subprocess.run([str(tool), str(SCRIPTS / script)], env=dict(self.env, I2F_JOB=str(source)), cwd=self.work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return dict(error=f"timed out after {self.timeout} s")
        if not target.exists():
            return dict(error=f"FreeCAD stopped without a result (exit code {done.returncode})")
        return json.loads(target.read_text(encoding="utf-8"))


def _shared_tail(file: Path, stored: str) -> int:
    """Number of equal path components, counted from the file name upwards."""
    count = 0
    for a, b in zip(reversed(file.parts), reversed(PureWindowsPath(stored).parts)):
        if a.lower() != b.lower():
            break
        count += 1
    return count


def find_file(name: str, folder: Path, root: Path, files: list[Path], stored: str = "") -> Path | None:
    """Locate a referenced file: by its stored folder, next to the assembly, in its parents, then anywhere if unique."""
    same = [f for f in files if f.name.lower() == name.lower()]
    # Different parts can have the same name in different folders
    if len(same) > 1 and stored:
        tails = [_shared_tail(f, stored) for f in same]
        if max(tails) > 1 and tails.count(max(tails)) == 1:
            return same[tails.index(max(tails))]
    while True:
        for file in same:
            if file.parent == folder:
                return file
        if folder == root or folder == folder.parent:
            break
        folder = folder.parent
    return same[0] if len(same) == 1 else None


def build_tree(path: Path, root: Path, files: list[Path], breps: dict[Path, str], notes: list[str], parents=()) -> list[dict]:
    """Resolve the components of an assembly, including nested assemblies."""
    if path in parents:
        raise AssemblyError(f"{path.name} contains itself")
    nodes = []
    for item in read_assembly(path):
        node = dict(label=item.name, matrix=item.matrix)
        file = find_file(item.file, path.parent, root, files, item.path)
        if not file:
            file = find_file(item.name + Path(item.file).suffix, path.parent, root, files)
            if file:
                notes.append(f"{item.file} not found, used {file.name} (name of the component)")
        if file and file.suffix.lower() == ".iam":
            node["children"] = build_tree(file, root, files, breps, notes, (*parents, path))
        elif file and file in breps:
            node["brep"] = breps[file]
        elif not file and (screw := countersunk_screw(Path(item.file).stem)):
            node["screw"] = screw
            notes.append(f"{item.file} not found, used a simplified screw without thread")
        else:
            notes.append(f"MISSING: {item.file} " + ("could not be converted" if file else "not found"))
            continue
        nodes.append(node)
    return nodes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="inventor2freecad", description="Convert Autodesk Inventor parts (.ipt) and assemblies (.iam) to FreeCAD and STEP. The input is never changed.")
    parser.add_argument("input", type=Path, help="folder with Inventor files")
    parser.add_argument("output", type=Path, help="new or empty folder for the result")
    parser.add_argument("--freecad", help="FreeCAD folder (default: search)")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "inventor2freecad", help="folder for the InventorLoader download")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)), help="parallel FreeCAD processes (default: %(default)s)")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per file (default: %(default)s)")
    parser.add_argument("--old-versions", action="store_true", help="also convert Inventor's OldVersions backups")
    parser.add_argument("--no-colors", action="store_true", help="skip colouring the assemblies")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    root, output = args.input.resolve(), args.output.resolve()
    if not root.is_dir():
        parser.error(f"not a folder: {root}")
    if output.exists() and any(output.iterdir()):
        parser.error(f"output folder is not empty: {output}")
    files = sorted(f for f in root.rglob("*") if f.suffix.lower() in (".ipt", ".iam") and f.is_file() and output not in f.parents)
    if not args.old_versions:
        files = [f for f in files if "oldversions" not in (p.lower() for p in f.relative_to(root).parts[:-1])]
    parts, assemblies = ([f for f in files if f.suffix.lower() == s] for s in (".ipt", ".iam"))
    if not files:
        parser.error("no .ipt or .iam files found")
    freecad = find_freecad(args.freecad)
    addon, packages = prepare(args.cache.resolve(), freecad)
    output.mkdir(parents=True, exist_ok=True)
    failed, report = 0, dict(version=__version__, parts={}, assemblies={})

    with tempfile.TemporaryDirectory(prefix="i2f_", ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        runner = Runner(freecad, addon, packages, work, args.timeout)

        def target(file: Path, suffix: str) -> Path:
            path = output / file.relative_to(root).with_suffix(suffix)
            path.parent.mkdir(parents=True, exist_ok=True)
            return path

        def convert_part(item) -> dict:
            index, file = item
            folder = work / f"p{index}"
            folder.mkdir()
            shutil.copyfile(file, folder / "part.ipt")  # InventorLoader writes next to its input
            return runner.run("i2f_part.py", f"p{index}", dict(source=str(folder / "part.ipt"), brep=str(folder / "part.brep"), step=str(target(file, ".step"))))

        def convert_assembly(item) -> dict:
            index, file = item
            notes: list[str] = []
            try:
                tree = build_tree(file, root, files, breps, notes)
            except (AssemblyError, OSError) as error:
                return dict(error=str(error), notes=notes)
            job = dict(name=file.stem, tree=tree, fcstd=str(target(file, ".FCStd")), step=str(target(file, ".step")))
            return dict(runner.run("i2f_assembly.py", f"a{index}", job), notes=sorted(set(notes)))

        with ThreadPoolExecutor(args.jobs) as pool:
            breps = {}
            print(f"Converting {len(parts)} parts and {len(assemblies)} assemblies ...")
            for (index, file), result in zip(enumerate(parts), pool.map(convert_part, enumerate(parts))):
                name = file.relative_to(root).as_posix()
                report["parts"][name] = result
                if "error" in result:
                    failed += 1
                    print(f"  FAILED {name}: {result['error']}")
                else:
                    breps[file] = str(work / f"p{index}" / "part.brep")
                    print(f"  ok     {name}")
            done = []
            for file, result in zip(assemblies, pool.map(convert_assembly, enumerate(assemblies))):
                name = file.relative_to(root).as_posix()
                report["assemblies"][name] = result
                incomplete = any(n.startswith("MISSING") for n in result["notes"])
                failed += "error" in result or incomplete
                print(f"  FAILED {name}: {result['error']}" if "error" in result else f"  {'PARTLY' if incomplete else 'ok    '} {name}: {result['components']} components")
                for note in result["notes"]:
                    print(f"         {note}")
                if "error" not in result:
                    done.append(target(file, ".FCStd"))
        if done and not args.no_colors:
            colored = runner.run("i2f_color.py", "color", dict(files=[str(f) for f in done]), "freecad")
            if "error" in colored:
                print(f"  Assemblies stay uncoloured: {colored['error']}")
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Done: {output}" + (f" ({failed} with problems, see above)" if failed else ""))
    return 1 if failed else 0
