"""The formula filter runs inside FreeCAD, so it is loaded from the source text here."""
import builtins
import re
from pathlib import Path

import pytest

SOURCE = (Path(__file__).parents[1] / "src/inventor2freecad/freecad_scripts/i2f_part.py").read_text(encoding="utf-8")
SCOPE = {"builtins": builtins, "re": re}
exec(SOURCE[SOURCE.index("SAFE_BUILTINS") : SOURCE.index("def load(")], SCOPE)


@pytest.mark.parametrize("text", ["2.5 * cos(X) + 1", "vec(X, sin(X), 0.5)", "abs(X) ** 2", "X <= 3"])
def test_maths_is_allowed(text):
    assert SCOPE["is_plain_formula"](text)


@pytest.mark.parametrize("text", ["__import__('os')", "os.system(1)", "open(X)", "eval(X)", "getattr(X, X)", "[X]", "().__class__", "exec(X)"])
def test_code_is_blocked(text):
    assert not SCOPE["is_plain_formula"](text)
