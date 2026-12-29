import struct

import pytest

from inventor2freecad.fasteners import countersunk_screw
from inventor2freecad.iam import _ID_TAG, AssemblyError, Reference, decode_matrix, find_placements, is_rigid, match_reference

IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def encode(matrix):
    """Counterpart of decode_matrix for test data."""
    mask1 = mask2 = 0
    values = b""
    for index, value in enumerate(matrix):
        if value == 0:
            mask2 |= 1 << index
        elif value == -1:
            mask1 |= 1 << index
            mask2 |= 1 << index
        elif value == 1:
            mask1 |= 1 << index
        else:
            values += struct.pack("<d", value)
    return struct.pack("<HH", mask1, mask2) + values


@pytest.mark.parametrize("translation", [(0, 0, 0), (1.5, 0, -2.25), (-1, 1, 7.5)])
def test_matrix_round_trip(translation):
    matrix = [0, -1, 0, translation[0], 0.6, 0, 0.8, translation[1], -0.8, 0, 0.6, translation[2], 0, 0, 0, 1]
    assert decode_matrix(encode(matrix), 0) == matrix
    assert is_rigid([float(v) for v in matrix])


def test_scaled_matrix_is_rejected():
    assert not is_rigid([2.0] + [float(v) for v in IDENTITY[1:]])


@pytest.mark.parametrize("marker", [b"\x27\0\0\0\0\x07\x01\0", b"\x25\0\0\0\x07\x01\0"])
def test_find_placements_keeps_the_order(marker):
    first, second = list(IDENTITY), list(IDENTITY)
    first[3], second[3] = 1.5, 2.5
    record = lambda m: marker + b"\0" * 13 + b"\x01\0\0\0" + encode(m)  # noqa: E731
    assert [m[3] for m in find_placements(record(first) + b"\0" * 9 + record(second))] == [1.5, 2.5]


def test_copied_parts_are_matched_by_file_number():
    shared = bytes(range(16))
    files = [Reference(r"C:\a\ring_a.ipt", 4, shared), Reference(r"C:\a\ring_b.ipt", 7, shared)]
    assert match_reference("renamed", 7, _ID_TAG + shared, files) is files[1]
    assert match_reference("ring_a", 0, _ID_TAG + shared, files) is files[0]
    with pytest.raises(AssemblyError):
        match_reference("renamed", 0, _ID_TAG + shared, files)


@pytest.mark.parametrize(("name", "size"), [("DIN 7991 - M4x8", (4, 8)), ("CNS 4558 - M5 x 0,8 x 16", (5, 16))])
def test_known_screws(name, size):
    screw = countersunk_screw(name)
    assert (screw["d"], screw["length"]) == size


def test_unknown_screws_are_not_guessed():
    assert countersunk_screw("ISO 4017 - M8 x 20") is None
