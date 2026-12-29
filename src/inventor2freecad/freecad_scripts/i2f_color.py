"""Runs inside FreeCAD's off-screen interface: gives every kind of component its own colour."""
import json
import os
import re
import shutil
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

job = json.load(open(os.environ["I2F_JOB"], encoding="utf-8"))
PALETTE = [(0.80, 0.80, 0.80), (0.85, 0.20, 0.20), (0.20, 0.65, 0.85), (0.60, 0.40, 0.90), (0.90, 0.60, 0.25), (0.35, 0.70, 0.40), (0.55, 0.60, 0.70), (0.85, 0.75, 0.30), (0.80, 0.45, 0.65), (0.45, 0.45, 0.45)]


def run():
    try:
        for index, path in enumerate(job["files"]):
            copy = os.path.join(os.path.dirname(job["result"]), "color%d.FCStd" % index)  # keeps backups out of the output
            shutil.copyfile(path, copy)
            doc, kinds = FreeCAD.openDocument(copy), {}
            for item in doc.Objects:
                if item.isDerivedFrom("Part::Feature"):
                    kind = re.sub(r"(:\d+|\d{3})$", "", item.Label)
                    item.ViewObject.ShapeColor = PALETTE[kinds.setdefault(kind, len(kinds)) % len(PALETTE)]
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            shutil.copyfile(copy, path)
        result = {}
    except Exception as error:
        result = dict(error=str(error) or repr(error), trace=traceback.format_exc()[-2000:])
    json.dump(result, open(job["result"], "w", encoding="utf-8"))
    FreeCADGui.getMainWindow().close()
    QtCore.QCoreApplication.quit()


QtCore.QTimer.singleShot(1000, run)
