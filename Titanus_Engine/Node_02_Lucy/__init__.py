# FILENAME: __init__.py
try:
    from .lucy_heart_node import LucyHeartMassScaleTracker
except ImportError:
    from lucy_heart_node import LucyHeartMassScaleTracker

NODE_CLASS_MAPPINGS = {
    "LucyHeartMassScaleTracker": LucyHeartMassScaleTracker,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "LucyHeartMassScaleTracker": "Lucy Heart - Mass & Scale Tracker (Titanus Node 2)",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]