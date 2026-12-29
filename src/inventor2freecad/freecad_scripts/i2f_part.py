"""Runs inside FreeCAD: one .ipt -> closed solid as BREP and STEP."""
import builtins
import json
import os
import re
import sys
import traceback

job = json.load(open(os.environ["I2F_JOB"], encoding="utf-8"))
sys.path[:0] = os.environ["I2F_PATHS"].split(os.pathsep)

SAFE_BUILTINS = {"abs", "min", "max", "set"}


def is_plain_formula(text):
    """InventorLoader evaluates formulas from the file as Python: allow arithmetic and plain calls only."""
    if re.search(r"""['"\[\]{}\\:;=@]|__|\.\s*[A-Za-z_]""", re.sub(r"[<>]=", "", text)):
        return False
    return not any(hasattr(builtins, word) and word not in SAFE_BUILTINS for word in re.findall(r"[A-Za-z_]\w*", text))


def load(source):
    """Read the exact geometry with InventorLoader; returns one shape per ACIS model."""
    from PySide import QtWidgets
    global app
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import FreeCADGui
    FreeCADGui.setupWithoutGUI()
    import Part
    import importerUtils
    importerUtils.setStrategy(importerUtils.STRATEGY_STEP)
    import Import_IPT
    Import_IPT.chooseImportStrategy = lambda: importerUtils.STRATEGY_STEP
    import Acis
    import importerSAT
    from Acis2Step import export
    from importerClasses import getModel
    evaluate = Acis.Law.evaluate
    Acis.Law.evaluate = lambda self, x: evaluate(self, x) if is_plain_formula(self.eq) else None
    ole = Import_IPT.checkVersion(source)
    if not ole:
        raise ValueError("unsupported Inventor version")
    Import_IPT.read(ole)
    shapes = []
    for index, model in enumerate(getModel().getBRep().AcisList):
        bodies = importerSAT.resolveNodes(model.SAT)
        shape = Part.Shape()
        shape.read(export("model_%d" % index, model.SAT.header, bodies))
        shapes.append(shape)
    return shapes


def to_solids(shape):
    """Sew the faces to closed solids; returns None if a gap remains."""
    import Part
    if len(shape.Faces) == 1 and isinstance(shape.Faces[0].Surface, Part.Toroid):
        torus = shape.Faces[0].Surface
        return [Part.makeTorus(torus.MajorRadius, torus.MinorRadius, torus.Center, torus.Axis)]
    for tolerance in (1e-4, 1e-3, 1e-2, 5e-2):
        sewn = Part.makeCompound(shape.Faces).copy()
        sewn.sewShape(tolerance)
        shells = [s for s in sewn.Shells if s.isClosed()]
        if shells and sum(len(s.Faces) for s in shells) == len(shape.Faces):
            break
    else:
        return None
    solids = []
    for shell in shells:
        solid = Part.makeSolid(shell)
        if solid.Volume < 0:
            solid.reverse()
        solids.append(solid)
    solids.sort(key=lambda s: -s.Volume)
    result = []
    for solid in solids:  # a closed shell inside another one is a cavity
        for index, outer in enumerate(result):
            if outer.isInside(solid.Vertexes[0].Point if solid.Vertexes else solid.CenterOfMass, 1e-6, False):
                result[index] = outer.cut(solid)
                break
        else:
            result.append(solid)
    return result


try:
    import Part
    shapes = [s for s in load(job["source"]) if s.Faces]
    if not shapes:
        raise ValueError("no 3D geometry found")
    solids = []
    for shape in shapes:
        closed = to_solids(shape)
        if closed is None:
            raise ValueError("the surface has gaps, no closed solid possible")
        solids += closed
    final = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if not final.isValid():
        raise ValueError("FreeCAD reports invalid geometry")
    final.exportBrep(job["brep"])
    final.exportStep(job["step"])
    result = dict(solids=len(solids), faces=len(final.Faces), volume_mm3=round(final.Volume, 3))
except Exception as error:
    result = dict(error=str(error) or repr(error), trace=traceback.format_exc()[-2000:])
json.dump(result, open(job["result"], "w", encoding="utf-8"))
