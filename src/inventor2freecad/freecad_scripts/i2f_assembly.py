"""Runs inside FreeCAD: component tree -> .FCStd and .step."""
import json
import math
import os
import traceback

import FreeCAD
import Part

job = json.load(open(os.environ["I2F_JOB"], encoding="utf-8"))
count = 0


def make_screw(p):
    """Countersunk socket screw without thread, top of the head at the origin."""
    origin, axis = FreeCAD.Vector(), FreeCAD.Vector(*p["axis"])
    radius, corner = p["d"] / 2, p["hexagon"] / math.sqrt(3)
    body = Part.makeCone(p["head"] / 2, radius, p["height"], origin, axis).fuse(Part.makeCylinder(radius, p["length"] - p["height"], axis * p["height"], axis))
    points = [FreeCAD.Vector(corner * math.cos(math.radians(60 * i)), corner * math.sin(math.radians(60 * i)), 0) for i in range(7)]
    socket = Part.Face(Part.makePolygon(points))
    socket.Placement = FreeCAD.Placement(origin, FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), axis))
    return body.cut(socket.extrude(axis * p["depth"])).removeSplitter()


def add(doc, parent, nodes):
    global count
    for node in nodes:
        if "children" in node:
            item = doc.addObject("App::Part", "Assembly")
            add(doc, item, node["children"])
        else:
            item = doc.addObject("Part::Feature", "Component")
            if "screw" in node:
                item.Shape = make_screw(node["screw"])
            else:
                shape = Part.Shape()
                shape.importBrep(node["brep"])
                item.Shape = shape
            count += 1
        item.Label = node["label"]
        item.Placement = FreeCAD.Placement(FreeCAD.Matrix(*node["matrix"]))
        parent.addObject(item)


try:
    doc = FreeCAD.newDocument("Assembly")
    doc.Label = job["name"]
    root = doc.addObject("App::Part", "Assembly")
    root.Label = job["name"]
    add(doc, root, job["tree"])
    if not count:
        raise ValueError("no component available")
    doc.recompute()
    doc.saveAs(job["fcstd"])
    import Import
    Import.export([root], job["step"])
    box = Part.getShape(root).BoundBox
    result = dict(components=count, size_mm=[round(v, 2) for v in (box.XLength, box.YLength, box.ZLength)])
except Exception as error:
    result = dict(error=str(error) or repr(error), trace=traceback.format_exc()[-2000:])
json.dump(result, open(job["result"], "w", encoding="utf-8"))
