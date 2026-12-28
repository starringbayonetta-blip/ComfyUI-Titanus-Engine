# FILENAME: __init__.py
"""
ComfyUI Registration for Titanus Engine — Node 7 ('Rufus Luma').
"""

from .rufus_luma_node import RufusLumaGravityNode

NODE_CLASS_MAPPINGS = {
    "RufusLumaGravityNode": RufusLumaGravityNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "RufusLumaGravityNode": "Titanus Node 07: Rufus Luma (Gravity & Impact Fixer)",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]