# FILENAME: __init__.py
import importlib
import os
import sys

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
_EXCLUDED_DIRS = {
    "__pycache__",
    ".git",
    ".github",
    ".vscode",
    "web",
    "js",
    "assets",
    "docs",
    "tests",
}


def _import_submodule(dotted_name: str):
    if __package__:
        return importlib.import_module(f".{dotted_name}", package=__package__)

    parent_dir = os.path.dirname(_ROOT_DIR)
    pkg_name = os.path.basename(_ROOT_DIR)
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    return importlib.import_module(f"{pkg_name}.{dotted_name}")


def _register_from_module(module) -> int:
    class_mappings = getattr(module, "NODE_CLASS_MAPPINGS", None)
    display_mappings = getattr(module, "NODE_DISPLAY_NAME_MAPPINGS", None)
    added = 0

    if isinstance(class_mappings, dict):
        NODE_CLASS_MAPPINGS.update(class_mappings)
        added = len(class_mappings)

    if isinstance(display_mappings, dict):
        NODE_DISPLAY_NAME_MAPPINGS.update(display_mappings)

    return added


def _discover_nodes() -> None:
    if not os.path.isdir(_ROOT_DIR):
        return

    for entry in sorted(os.listdir(_ROOT_DIR)):
        if entry.startswith(".") or entry in _EXCLUDED_DIRS:
            continue

        subdir_path = os.path.join(_ROOT_DIR, entry)
        if not os.path.isdir(subdir_path):
            continue

        init_path = os.path.join(subdir_path, "__init__.py")
        registered_in_subdir = 0

        if os.path.isfile(init_path):
            try:
                pkg = _import_submodule(entry)
                registered_in_subdir += _register_from_module(pkg)
            except Exception as exc:
                print(f"[Titanus_Engine] Failed to load package '{entry}': {exc}")
                continue

        # Fallback if the subfolder has no __init__.py or defines mappings inside child .py files
        if registered_in_subdir == 0:
            for fname in sorted(os.listdir(subdir_path)):
                if not fname.endswith(".py") or fname.startswith("_"):
                    continue
                mod_name = fname[:-3]
                try:
                    mod = _import_submodule(f"{entry}.{mod_name}")
                    _register_from_module(mod)
                except Exception as exc:
                    print(
                        f"[Titanus_Engine] Failed to load module '{entry}.{mod_name}': {exc}"
                    )


_discover_nodes()

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]