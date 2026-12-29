"""Recognise countersunk socket screws whose Content Center file is missing."""
from __future__ import annotations

import re

# d: (head diameter, head height, hexagon size, hexagon depth), nominal DIN 7991 values
_COUNTERSUNK = {3: (6, 1.7, 2, 1.2), 4: (8, 2.3, 2.5, 1.8), 5: (10, 2.8, 3, 2.3), 6: (12, 3.3, 4, 2.5), 8: (16, 4.4, 5, 3.5), 10: (20, 5.5, 6, 4.4)}
# insertion axis of the head-to-tip direction in the Content Center part
_AXES = {"DIN 7991": (0, 0, -1), "CNS 4558": (1, 0, 0)}


def countersunk_screw(name: str) -> dict | None:
    """Dimensions of a simplified screw for a Content Center name, or None if unknown."""
    match = re.match(r"(DIN 7991|CNS 4558)\b.*?M(\d+)(?:\s*x\s*[\d.,]+)??\s*x\s*(\d+)(?:\.ipt)?$", name, re.IGNORECASE)
    if not match or int(match[2]) not in _COUNTERSUNK:
        return None
    head, height, hexagon, depth = _COUNTERSUNK[int(match[2])]
    return dict(d=int(match[2]), length=int(match[3]), head=head, height=height, hexagon=hexagon, depth=depth, axis=_AXES[match[1].upper()])
