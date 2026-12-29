"""Read component references and placements from Inventor assembly files (.iam).

The placement encoding (a value/sign mask followed by the non-trivial doubles)
follows the Transformation3D reader of InventorLoader by Jens M. Plonka.
"""
from __future__ import annotations

import math
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import PureWindowsPath

import olefile

_COMPRESSED = re.compile(rb"\x1f\x8b\x08|\x78[\x01\x9c\xda\x5e]")
# Second form: files saved by Inventor 2013 and probably other old versions
_PLACEMENT = re.compile(rb"(?:\x27\x00\x00\x00\x00|\x25\x00\x00\x00)\x07\x01\x00")
# Distance of the file number before the component name: current versions, Inventor 2013
_NUMBER_OFFSETS = (275, 273)
_OCCURRENCE = re.compile(rb"\x01\x05\x01\x00\x00\x00\x05(....)", re.DOTALL)
_ID_TAG = b"\x01\x03\x01\x00\x00\x00\x03"
_TEXT = re.compile(rb"(?:[\x20-\x7e\x80-\xff]\x00|[\x00-\xff][\x01-\x04]){4,}")
_FILE = re.compile(r"^(.*?\.(?:ipt|iam))", re.IGNORECASE)


class AssemblyError(Exception):
    """The assembly could not be decoded reliably."""


@dataclass
class Reference:
    """One file used by an assembly."""

    path: str
    number: int
    file_id: bytes


@dataclass
class Occurrence:
    """One placed component of an assembly."""

    name: str
    file: str
    matrix: list[float]  # 4x4, row-major, translation in mm
    path: str = ""  # full path as stored by Inventor, usually from another computer


def decode_matrix(data: bytes, pos: int) -> list[float]:
    """Decode one masked 4x4 matrix (row-major, translation in cm)."""
    mask1, mask2 = struct.unpack_from("<HH", data, pos)
    pos += 4
    matrix = []
    for index in range(16):
        bit = 1 << index
        if mask2 & bit:
            matrix.append(-1.0 if mask1 & bit else 0.0)
        elif mask1 & bit:
            matrix.append(1.0)
        else:
            matrix.append(struct.unpack_from("<d", data, pos)[0])
            pos += 8
    return matrix


def is_rigid(matrix: list[float]) -> bool:
    """True if the matrix is a plausible rotation (or mirror) plus translation."""
    if matrix[12:] != [0.0, 0.0, 0.0, 1.0] or not all(math.isfinite(v) and abs(v) < 1e6 for v in matrix):
        return False
    rows = [matrix[0:3], matrix[4:7], matrix[8:11]]
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))  # noqa: E731
    return all(abs(dot(r, r) - 1) < 1e-8 for r in rows) and all(abs(dot(rows[a], rows[b])) < 1e-8 for a, b in ((0, 1), (0, 2), (1, 2)))


def find_placements(data: bytes) -> list[list[float]]:
    """All component placements of a decompressed segment, in component order."""
    found = []
    for marker in _PLACEMENT.finditer(data):
        for pos in range(marker.end() + 8, marker.end() + 30):
            if data[pos : pos + 4] == b"\0\0\0\0":
                continue
            try:
                matrix = decode_matrix(data, pos)
            except struct.error:
                continue
            if is_rigid(matrix):
                found.append(matrix)
                break
    return found


def _parse_reference(data: bytes, path: str, pos: int) -> Reference | None:
    """Parse the fields behind a referenced path: type, two optional names, two ids, file number."""
    try:
        pos += 4
        for skip in (2, 8):
            length = struct.unpack_from("<I", data, pos)[0]
            if length > 260:
                return None
            pos += 4 + 2 * length + skip
        number = struct.unpack_from("<I", data, pos + 32)[0]
    except struct.error:
        return None
    return Reference(path, number, data[pos : pos + 16])


def read_references(data: bytes) -> tuple[list[Reference], list[tuple[str, int, bytes]]]:
    """Return the referenced files and (name, file number, record) per component of UFRxDoc."""
    references, end = [], 0
    for text in _TEXT.finditer(data):
        path = _FILE.match(text.group().decode("utf-16le", "ignore"))
        if path:
            reference = _parse_reference(data, path.group(1), text.start() + 2 * len(path.group(1)))
            if reference and any(reference.file_id):
                references.append(reference)
                end = text.end()
    known = {reference.number for reference in references}
    occurrences, previous = [], end
    for marker in _OCCURRENCE.finditer(data, end):
        length = struct.unpack("<I", marker.group(1))[0]
        if not 0 < length < 260:
            continue
        name = data[marker.end() : marker.end() + 2 * length].decode("utf-16le", "replace")
        numbers = [struct.unpack_from("<I", data, marker.start() - o)[0] for o in _NUMBER_OFFSETS if marker.start() >= o]
        number = next((n for n in numbers if n in known), 0)
        occurrences.append((name, number, data[previous : marker.start()]))
        previous = marker.end() + 2 * length
    return references, occurrences


def match_reference(name: str, number: int, record: bytes, references: list[Reference]) -> Reference:
    """Find the file of a component. Copied parts share their id, so the file number decides."""
    same_id = [r for r in references if _ID_TAG + r.file_id in record]
    exact = [r for r in same_id if r.number == number]
    named = [r for r in same_id if PureWindowsPath(r.path).stem.lower() == name.lower()]
    for matches in (exact, same_id, named):
        if len(matches) == 1:
            return matches[0]
    raise AssemblyError(f"component '{name}' cannot be matched to one file ({len(same_id)} candidates)")


def read_assembly(path) -> list[Occurrence]:
    """Read all placed components. Raises AssemblyError instead of guessing."""
    with olefile.OleFileIO(str(path)) as ole:
        if not ole.exists("UFRxDoc"):
            raise AssemblyError("no UFRxDoc stream, not an Inventor assembly?")
        references, records = read_references(ole.openstream("UFRxDoc").read())
        if not records:
            raise AssemblyError("no components found")
        candidates = []
        for entry in ole.listdir():
            if len(entry) != 2 or entry[0] != "RSeStorage" or not entry[1].startswith("B"):
                continue
            raw = ole.openstream(entry).read()
            start = _COMPRESSED.search(raw)
            if not start:
                continue
            try:
                candidates.append(find_placements(zlib.decompressobj(47).decompress(raw[start.start() :])))
            except zlib.error:
                continue
    placements = next((c for c in candidates if len(c) == len(records)), None)
    if placements is None:
        raise AssemblyError(f"{len(records)} components, but the position lists have {sorted({len(c) for c in candidates if c})} entries")
    result = []
    for (name, number, record), matrix in zip(records, placements):
        reference = match_reference(name, number, record, references)
        scaled = [v * 10 if i in (3, 7, 11) else v for i, v in enumerate(matrix)]
        result.append(Occurrence(name, PureWindowsPath(reference.path).name, scaled, reference.path))
    return result
