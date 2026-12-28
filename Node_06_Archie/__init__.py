# FILENAME: __init__.py
"""
Titanus Engine — Node 6 ('Archie Boom') ComfyUI Custom Node Package
Exposes NODE_CLASS_MAPPINGS and NODE_DISPLAY_NAME_MAPPINGS for ComfyUI auto-loading.
"""

from .archie_boom_node import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]