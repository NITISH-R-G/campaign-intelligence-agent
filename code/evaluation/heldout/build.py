"""Build the held-out dataset (code/evaluation/heldout/data) with the synthetic builder. Usage: python build.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "synthetic"))
import build as synbuild  # noqa: E402
sys.path.insert(0, str(HERE))
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location("heldout_tasks", HERE / "tasks.py")
ho = importlib.util.module_from_spec(_s)
_s.loader.exec_module(ho)


def build(dataset=HERE.parents[2] / "dataset", out=HERE / "data"):
    synbuild.TASKS, synbuild.BRIEF, synbuild.MEDIA_SOURCES = ho.TASKS, ho.BRIEF, ho.MEDIA_SOURCES
    return synbuild.build(Path(dataset), Path(out))


if __name__ == "__main__":
    print(build())
