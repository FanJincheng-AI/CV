"""Load existing numerical code as a private package, without importing the old platform."""
import importlib
import importlib.util
from hashlib import sha256
from pathlib import Path
import sys


def module(root, name):
    root = Path(root).resolve(strict=True)
    package = "_cv_legacy_" + sha256(str(root).encode()).hexdigest()[:16]
    if package not in sys.modules:
        spec = importlib.util.spec_from_file_location(package, root / "__init__.py", submodule_search_locations=[str(root)])
        loaded = importlib.util.module_from_spec(spec)
        sys.modules[package] = loaded
        spec.loader.exec_module(loaded)
    return importlib.import_module(package + "." + name)
