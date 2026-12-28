# FILENAME: __init__.py
"""
Titanus Engine — Node 8 ('Dubie Love' — Prop & Room Damage Memory)
ComfyUI Custom Node Registration
"""

try:
    from .dubie_love_node import DubieLoveNode
except ImportError:
    from dubie_love_node import DubieLoveNode

NODE_CLASS_MAPPINGS = {
    "DubieLoveNode": DubieLoveNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "DubieLoveNode": "Node 8: Dubie Love (Prop & Room Damage Memory)",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]