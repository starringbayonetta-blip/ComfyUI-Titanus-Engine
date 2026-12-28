# FILENAME: __init__.py
try:
    from .mina_wong_node import MinaWongRoomCollisionNode
except ImportError:
    from mina_wong_node import MinaWongRoomCollisionNode

NODE_CLASS_MAPPINGS = {
    "MinaWongRoomCollisionNode": MinaWongRoomCollisionNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MinaWongRoomCollisionNode": "Titanus Node 4: Mina Wong (Room Collision & Imprints)",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]