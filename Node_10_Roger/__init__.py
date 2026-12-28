# FILENAME: __init__.py
"""
Top-level ComfyUI entrypoint for Titanus_Engine.
Automatically scans all node subfolders inside Titanus_Engine and registers all
NODE_CLASS_MAPPINGS and NODE_DISPLAY_NAME_MAPPINGS (with safe fallback class
discovery for any *_node.py module that omits explicit mapping dicts).
"""

from __future__ import annotations

import importlib
import inspect
import os
import sys
from typing import Any, Dict

NODE_CLASS_MAPPINGS: Dict[str, Any] = {}
NODE_DISPLAY_NAME_MAPPINGS: Dict[str, str] = {}

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
_PACKAGE_NAME = __package__ or os.path.basename(_ROOT_DIR)

if not __package__:
    _PARENT_DIR = os.path.dirname(_ROOT_DIR)
    if _PARENT_DIR not in sys.path:
        sys.path.insert(0, _PARENT_DIR)


def _is_comfy_node_class(obj: Any) -> bool:
    return (
        inspect.isclass(obj)
        and hasattr(obj, "INPUT_TYPES")
        and hasattr(obj, "RETURN_TYPES")
        and hasattr(obj, "FUNCTION")
    )


def _register_from_module(module: Any, allow_class_fallback: bool = False) -> bool:
    registered = False

    class_map = getattr(module, "NODE_CLASS_MAPPINGS", None)
    display_map = getattr(module, "NODE_DISPLAY_NAME_MAPPINGS", None)

    if isinstance(class_map, dict) and class_map:
        NODE_CLASS_MAPPINGS.update(class_map)
        if isinstance(display_map, dict):
            NODE_DISPLAY_NAME_MAPPINGS.update(display_map)
        for key, cls in class_map.items():
            if key not in NODE_DISPLAY_NAME_MAPPINGS:
                NODE_DISPLAY_NAME_MAPPINGS[key] = getattr(cls, "DISPLAY_NAME", key)
        registered = True

    if not registered and allow_class_fallback:
        for _, obj in inspect.getmembers(module, _is_comfy_node_class):
            if obj.__module__ != module.__name__:
                continue
            node_key = getattr(obj, "NODE_NAME", obj.__name__)
            display_name = getattr(obj, "DISPLAY_NAME", obj.__name__)
            NODE_CLASS_MAPPINGS[node_key] = obj
            NODE_DISPLAY_NAME_MAPPINGS[node_key] = display_name
            registered = True

    return registered


def _discover_titanus_nodes() -> None:
    if not os.path.isdir(_ROOT_DIR):
        return

    subfolders = sorted(
        entry
        for entry in os.listdir(_ROOT_DIR)
        if os.path.isdir(os.path.join(_ROOT_DIR, entry))
        and not entry.startswith((".", "__"))
    )

    for folder in subfolders:
        folder_path = os.path.join(_ROOT_DIR, folder)
        pkg_prefix = f"{_PACKAGE_NAME}.{folder}"
        subfolder_registered = False

        # 1. If the subfolder provides its own __init__.py, register from it first
        init_file = os.path.join(folder_path, "__init__.py")
        if os.path.isfile(init_file):
            try:
                sub_pkg = importlib.import_module(pkg_prefix)
                subfolder_registered = _register_from_module(sub_pkg, allow_class_fallback=False)
            except Exception as exc:
                print(f"[Titanus Engine] Warning: failed to import package '{pkg_prefix}': {exc}")

        # 2. Scan *_node.py modules inside the subfolder if not yet registered
        if not subfolder_registered:
            py_files = sorted(
                fname
                for fname in os.listdir(folder_path)
                if fname.endswith("_node.py") and not fname.startswith((".", "__"))
            )
            for fname in py_files:
                mod_name = f"{pkg_prefix}.{fname[:-3]}"
                try:
                    mod = importlib.import_module(mod_name)
                    _register_from_module(mod, allow_class_fallback=True)
                except Exception as exc:
                    print(f"[Titanus Engine] Warning: failed to import node '{mod_name}': {exc}")


_discover_titanus_nodes()

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]