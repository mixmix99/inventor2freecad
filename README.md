# inventor2freecad

Converts a folder of Autodesk Inventor parts (`.ipt`) and **assemblies** (`.iam`) to FreeCAD (`.FCStd`) and STEP. No Inventor installation is needed, and nothing is uploaded.

Part geometry is read with the FreeCAD addon [InventorLoader](https://github.com/jmplonka/InventorLoader). That addon does not support assemblies, so this tool reads the component positions from the `.iam` file itself and rebuilds the assembly.

> **Status: early.** So far it has been tested with three real projects (saved with Inventor 2013 to 2023, assemblies with up to 254 components) on Windows with FreeCAD 26.3. Always check the result before you manufacture anything from it.

## What you get

- Every part as an exact, closed solid in STEP format (not a mesh)
- Every assembly as `.FCStd` and `.step`, with all components in position
- `report.json` with volumes, sizes, replaced or missing files and errors

## What you do not get

- Sketches, features, parameters and assembly constraints. The parts are solids without history.
- Drawings (`.idw`, `.dwg`) and presentations (`.ipn`)
- Original colours. Components get distinct colours instead.
- Threads that are only cosmetic in Inventor

## Requirements

- [FreeCAD](https://www.freecad.org/)
- [uv](https://docs.astral.sh/uv/) or Python 3.10+
- Git and an internet connection for the first run

## Usage

```
uvx --from git+https://github.com/mixmix99/inventor2freecad inventor2freecad "C:\path\to\project" "C:\path\to\output"
```

The output folder must be new or empty. The input folder is never changed.

| Option | Meaning |
|---|---|
| `--freecad PATH` | FreeCAD folder, if it is not found automatically |
| `--cache PATH` | Where to keep the addon (default `~/.cache/inventor2freecad`) |
| `--jobs N` | Number of parallel FreeCAD processes |
| `--timeout N` | Seconds allowed per file (default 300) |
| `--old-versions` | Also convert Inventor's `OldVersions` backups |
| `--no-colors` | Do not colour the assemblies |

The exit code is 0 only if everything was converted and no component is missing.

## How it works

1. The first run downloads a fixed version of InventorLoader and its Python packages into the cache folder and applies [a small patch](src/inventor2freecad/inventorloader.patch). Your own FreeCAD setup and addons are not touched.
2. Each part is converted in its own FreeCAD process without a window, sewn into a closed solid and checked. A part with gaps is reported as an error, not exported.
3. For assemblies, each component is matched to its file by the id and file number stored in the `.iam` file. If the match is not clear, the assembly fails with an error instead of guessing. If several folders contain a file with the same name, the stored folder decides.
4. Missing DIN 7991 / CNS 4558 countersunk screws are replaced by simplified ones without thread. Other missing files are reported.

The patch fixes two errors in InventorLoader's STEP output: weighted spline curves were written with two extra values, and concave spheres with a negative radius.

## Known limits

- Assemblies inside assemblies are implemented but have not been tested with real files.
- Inventor versions other than 2013, 2017, 2020 and 2023 may store positions differently.
- With `--old-versions`, a backup assembly uses the current parts, because it refers to them by their normal names.
- Suppressed components, iParts/iAssemblies and flexible parts are untested.
- Linux and macOS are untested.

## Security

InventorLoader evaluates formulas stored in CAD files as Python code. This tool only lets plain arithmetic through. Still, treat CAD files from unknown sources with the same care as any other download.

## Licence and trademarks

GPL-2.0-or-later, see [LICENSE](LICENSE). InventorLoader is by Jens M. Plonka and is downloaded from its own repository under its own licence. The way positions are decoded follows its `Transformation3D` reader.

This is an independent project for interoperability. It contains no Autodesk code and is not affiliated with or endorsed by Autodesk. Autodesk and Inventor are trademarks of Autodesk, Inc. Only convert files you are allowed to use.
