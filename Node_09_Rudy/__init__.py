# FILENAME: __init__.py
"""
__init__.py
ComfyUI Titanus Engine — Node 9 ('Rudy Child' — Eye-Line & Gaze Tracker)
"""

try:
    from .rudy_child_node import (
        RudyChildNode,
        NODE_CLASS_MAPPINGS,
        NODE_DISPLAY_NAME_MAPPINGS,
    )
    from .gaze_angle_calculator import (
        AnatomicalGazeConstraints,
        GazeAngleCalculator,
        GazeAngleFrameResult,
    )
    from .focal_target_lock import (
        FocalTarget,
        FocalTargetLock,
        LockedGazeFrame,
    )
except ImportError:
    from rudy_child_node import (
        RudyChildNode,
        NODE_CLASS_MAPPINGS,
        NODE_DISPLAY_NAME_MAPPINGS,
    )
    from gaze_angle_calculator import (
        AnatomicalGazeConstraints,
        GazeAngleCalculator,
        GazeAngleFrameResult,
    )
    from focal_target_lock import (
        FocalTarget,
        FocalTargetLock,
        LockedGazeFrame,
    )

__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "RudyChildNode",
    "AnatomicalGazeConstraints",
    "GazeAngleCalculator",
    "GazeAngleFrameResult",
    "FocalTarget",
    "FocalTargetLock",
    "LockedGazeFrame",
]