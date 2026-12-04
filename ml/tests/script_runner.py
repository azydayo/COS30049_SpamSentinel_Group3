"""Run a pipeline script's main() inside a test, with its output folders pointed at a temporary path.

The scripts in ml/scripts write to fixed folders (models/, results/, dataset/), which is right for
people running them but would overwrite the shipped model during a test. Each script imports those
folder paths into its own module namespace, so replacing them on the loaded module redirects every
file it writes.
"""

from __future__ import annotations

import importlib.util
import sys
from itertools import count
from pathlib import Path
from types import ModuleType

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))  # the scripts import their siblings (_common, run_lodo, ...) by name

_ids = count()


def load_script(name: str) -> ModuleType:
    """Import ml/scripts/<name>.py as a fresh module, so patches never leak between tests."""
    spec = importlib.util.spec_from_file_location(f"_script_{name}_{next(_ids)}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    # Registered before running, as a normal import would be: dataclasses look their module up there.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run_main(module: ModuleType, argv: list[str], monkeypatch, **paths: Path) -> None:
    """Call module.main() with these command-line arguments and these module-level paths replaced."""
    for name, value in paths.items():
        if not hasattr(module, name):
            raise AttributeError(f"{module.__name__} has no {name} to redirect")  # a typo would write to the real folder
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(sys, "argv", [module.__file__, *argv])
    module.main()
