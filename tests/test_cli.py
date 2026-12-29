from pathlib import Path

from inventor2freecad.cli import find_file

ROOT = Path("project")
MAIN, EXTENSION = ROOT / "beam.ipt", ROOT / "extension" / "beam.ipt"
FILES = [MAIN, EXTENSION, ROOT / "extension" / "post.ipt"]


def test_same_name_in_two_folders_uses_the_stored_folder():
    assert find_file("beam.ipt", ROOT, ROOT, FILES, r"D:\cad\project\extension\beam.ipt") == EXTENSION
    assert find_file("beam.ipt", ROOT, ROOT, FILES, r"D:\cad\project\beam.ipt") == MAIN


def test_unknown_folder_falls_back_to_the_assembly_folder():
    assert find_file("beam.ipt", ROOT, ROOT, FILES, r"D:\other\beam.ipt") == MAIN
    assert find_file("post.ipt", ROOT, ROOT, FILES) == FILES[2]
