# FILENAME: rudy_child_node.py
"""
rudy_child_node.py
Node 9 ('Rudy Child' — Eye-Line & Gaze Tracker) — Modular ComfyUI Titanus Engine

Accepts DUBIE_DAMAGE_PACKET from Node 8 ('Dubie Love'), preserves and forwards all
upstream keys (Rita + Lucy + Minnie + Mina + Arika + Archie + Rufus + Dubie),
tracks exact 3D gaze angles and focal target locks across height expansion frames,
and outputs a synchronized RUDY_GAZE_PACKET ready for Node 10 ('Roger').
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

try:
    from .gaze_angle_calculator import AnatomicalGazeConstraints, GazeAngleCalculator
    from .focal_target_lock import FocalTarget, FocalTargetLock, _coerce_xyz, _get_ci
except ImportError:
    from gaze_angle_calculator import AnatomicalGazeConstraints, GazeAngleCalculator
    from focal_target_lock import FocalTarget, FocalTargetLock, _coerce_xyz, _get_ci


UPSTREAM_NODE_KEYS = (
    "rita",
    "lucy",
    "minnie",
    "mina",
    "arika",
    "archie",
    "rufus",
    "dubie",
)


def _extract_height_timeline(
    packet: Dict[str, Any],
    fallback_height_m: float,
    override_frame_count: int = 0,
) -> Tuple[List[float], List[Tuple[float, float, float]]]:
    """
    Extract per-frame character heights (meters) and root XYZ positions from upstream
    Titanus Engine packets, supporting flexible dict/list schemas across nodes.
    """
    heights: List[float] = []
    roots: List[Tuple[float, float, float]] = []

    candidate_containers: List[Any] = [packet]
    for key in ("timeline", "frames", "frame_timeline", "dubie", "rufus", "archie", "rita", "lucy"):
        sub = _get_ci(packet, key)
        if sub is not None:
            candidate_containers.append(sub)

    for container in candidate_containers:
        if isinstance(container, list) and container:
            extracted_h: List[float] = []
            extracted_r: List[Tuple[float, float, float]] = []
            for item in container:
                if isinstance(item, (int, float)):
                    extracted_h.append(max(0.1, float(item)))
                    extracted_r.append((0.0, 0.0, 0.0))
                elif isinstance(item, dict):
                    h_val = _get_ci(
                        item,
                        "height_m",
                        "character_height_m",
                        "current_height_m",
                        "height",
                        "scale_height_m",
                    )
                    if h_val is not None:
                        try:
                            extracted_h.append(max(0.1, float(h_val)))
                            r_xyz = _coerce_xyz(
                                _get_ci(item, "root_xyz", "character_xyz", "position", "root_position")
                            )
                            extracted_r.append(r_xyz if r_xyz is not None else (0.0, 0.0, 0.0))
                        except (TypeError, ValueError):
                            pass
            if extracted_h:
                heights = extracted_h
                roots = extracted_r
                break

        if isinstance(container, dict):
            h_list = _get_ci(container, "heights_m", "height_curve", "height_timeline", "heights")
            if isinstance(h_list, list) and h_list:
                try:
                    heights = [max(0.1, float(v)) for v in h_list]
                    roots = [(0.0, 0.0, 0.0)] * len(heights)
                    break
                except (TypeError, ValueError):
                    pass

            frames_list = _get_ci(container, "frames", "timeline", "frame_states")
            if isinstance(frames_list, list) and frames_list:
                extracted_h = []
                extracted_r = []
                for item in frames_list:
                    if isinstance(item, dict):
                        h_val = _get_ci(item, "height_m", "character_height_m", "current_height_m", "height")
                        if h_val is not None:
                            try:
                                extracted_h.append(max(0.1, float(h_val)))
                                r_xyz = _coerce_xyz(_get_ci(item, "root_xyz", "character_xyz", "position"))
                                extracted_r.append(r_xyz if r_xyz is not None else (0.0, 0.0, 0.0))
                            except (TypeError, ValueError):
                                pass
                if extracted_h:
                    heights = extracted_h
                    roots = extracted_r
                    break

    if not heights:
        start_h: Optional[float] = None
        end_h: Optional[float] = None
        frame_count = override_frame_count if override_frame_count > 0 else 0

        for container in candidate_containers:
            if isinstance(container, dict):
                if start_h is None:
                    raw_s = _get_ci(container, "start_height_m", "initial_height_m", "base_height_m", "height_m")
                    if raw_s is not None:
                        try:
                            start_h = max(0.1, float(raw_s))
                        except (TypeError, ValueError):
                            pass
                if end_h is None:
                    raw_e = _get_ci(container, "end_height_m", "target_height_m", "final_height_m", "max_height_m")
                    if raw_e is not None:
                        try:
                            end_h = max(0.1, float(raw_e))
                        except (TypeError, ValueError):
                            pass
                if frame_count <= 0:
                    raw_fc = _get_ci(container, "frame_count", "total_frames", "num_frames")
                    if raw_fc is not None:
                        try:
                            frame_count = max(1, int(raw_fc))
                        except (TypeError, ValueError):
                            pass

        if start_h is None:
            start_h = max(0.1, float(fallback_height_m))
        if end_h is None:
            end_h = start_h
        if frame_count <= 0:
            frame_count = 16

        if frame_count == 1:
            heights = [end_h]
        else:
            heights = [
                round(start_h + (end_h - start_h) * (i / (frame_count - 1)), 4)
                for i in range(frame_count)
            ]
        roots = [(0.0, 0.0, 0.0)] * len(heights)

    if override_frame_count > 0 and len(heights) != override_frame_count:
        src_len = len(heights)
        if override_frame_count == 1:
            heights = [heights[-1]]
            roots = [roots[-1]]
        else:
            resampled_h: List[float] = []
            resampled_r: List[Tuple[float, float, float]] = []
            for i in range(override_frame_count):
                pos = (i / (override_frame_count - 1)) * (src_len - 1)
                lo = int(pos)
                hi = min(src_len - 1, lo + 1)
                frac = pos - lo
                h_interp = heights[lo] + frac * (heights[hi] - heights[lo])
                rx = roots[lo][0] + frac * (roots[hi][0] - roots[lo][0])
                ry = roots[lo][1] + frac * (roots[hi][1] - roots[lo][1])
                rz = roots[lo][2] + frac * (roots[hi][2] - roots[lo][2])
                resampled_h.append(round(h_interp, 4))
                resampled_r.append((round(rx, 4), round(ry, 4), round(rz, 4)))
            heights = resampled_h
            roots = resampled_r

    return heights, roots


class RudyChildNode:
    """
    ComfyUI Node 9: 'Rudy Child' — Eye-Line & Gaze Tracker.

    Prevents blank, rolled-back, or wandering AI stares during Titanus height
    expansion by computing exact 3D eye-line trigonometry and locking pupils/eyelids
    onto grounded scene targets.
    """

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "dubie_damage_packet": ("DUBIE_DAMAGE_PACKET",),
                "target_mode": (
                    [
                        "auto_priority",
                        "camera_lens",
                        "floor_bystander",
                        "dubie_damage_footprint",
                        "dubie_crushed_furniture",
                        "doorway_exit",
                        "custom_target",
                    ],
                    {"default": "auto_priority"},
                ),
                "neck_tilt_share": (
                    "FLOAT",
                    {"default": 0.62, "min": 0.20, "max": 0.85, "step": 0.01},
                ),
                "eyelid_tension_base": (
                    "FLOAT",
                    {"default": 0.35, "min": 0.0, "max": 1.0, "step": 0.05},
                ),
                "saccade_smoothing": (
                    "FLOAT",
                    {"default": 0.35, "min": 0.0, "max": 0.95, "step": 0.05},
                ),
                "min_lock_dwell_frames": (
                    "INT",
                    {"default": 8, "min": 1, "max": 240, "step": 1},
                ),
            },
            "optional": {
                "fallback_height_m": (
                    "FLOAT",
                    {"default": 3.5, "min": 0.5, "max": 500.0, "step": 0.25},
                ),
                "eye_height_ratio": (
                    "FLOAT",
                    {"default": 0.935, "min": 0.80, "max": 0.98, "step": 0.005},
                ),
                "interpupillary_distance_m": (
                    "FLOAT",
                    {"default": 0.064, "min": 0.04, "max": 1.50, "step": 0.002},
                ),
                "enable_micro_stabilization": ("BOOLEAN", {"default": True}),
                "override_frame_count": (
                    "INT",
                    {"default": 0, "min": 0, "max": 10000, "step": 1},
                ),
                "custom_target_x": ("FLOAT", {"default": 0.0, "min": -500.0, "max": 500.0, "step": 0.1}),
                "custom_target_y": ("FLOAT", {"default": 1.2, "min": -50.0, "max": 500.0, "step": 0.1}),
                "custom_target_z": ("FLOAT", {"default": 3.5, "min": -500.0, "max": 500.0, "step": 0.1}),
                "camera_x": ("FLOAT", {"default": 0.0, "min": -500.0, "max": 500.0, "step": 0.1}),
                "camera_y": ("FLOAT", {"default": 1.65, "min": -50.0, "max": 500.0, "step": 0.1}),
                "camera_z": ("FLOAT", {"default": 5.5, "min": -500.0, "max": 500.0, "step": 0.1}),
                "bystander_x": ("FLOAT", {"default": -1.1, "min": -500.0, "max": 500.0, "step": 0.1}),
                "bystander_y": ("FLOAT", {"default": 1.55, "min": -50.0, "max": 500.0, "step": 0.1}),
                "bystander_z": ("FLOAT", {"default": 4.2, "min": -500.0, "max": 500.0, "step": 0.1}),
                "doorway_x": ("FLOAT", {"default": 2.4, "min": -500.0, "max": 500.0, "step": 0.1}),
                "doorway_y": ("FLOAT", {"default": 1.85, "min": -50.0, "max": 500.0, "step": 0.1}),
                "doorway_z": ("FLOAT", {"default": 6.0, "min": -500.0, "max": 500.0, "step": 0.1}),
            },
        }

    RETURN_TYPES = ("RUDY_GAZE_PACKET", "STRING", "STRING")
    RETURN_NAMES = ("RUDY_GAZE_PACKET", "gaze_summary", "roger_gaze_directives")
    FUNCTION = "track_gaze"
    CATEGORY = "Titanus Engine/Node 09 - Rudy Child"

    def track_gaze(
        self,
        dubie_damage_packet: Dict[str, Any],
        target_mode: str = "auto_priority",
        neck_tilt_share: float = 0.62,
        eyelid_tension_base: float = 0.35,
        saccade_smoothing: float = 0.35,
        min_lock_dwell_frames: int = 8,
        fallback_height_m: float = 3.5,
        eye_height_ratio: float = 0.935,
        interpupillary_distance_m: float = 0.064,
        enable_micro_stabilization: bool = True,
        override_frame_count: int = 0,
        custom_target_x: float = 0.0,
        custom_target_y: float = 1.2,
        custom_target_z: float = 3.5,
        camera_x: float = 0.0,
        camera_y: float = 1.65,
        camera_z: float = 5.5,
        bystander_x: float = -1.1,
        bystander_y: float = 1.55,
        bystander_z: float = 4.2,
        doorway_x: float = 2.4,
        doorway_y: float = 1.85,
        doorway_z: float = 6.0,
    ) -> Tuple[Dict[str, Any], str, str]:
        if not isinstance(dubie_damage_packet, dict):
            raise TypeError(
                f"RudyChildNode expected dict for DUBIE_DAMAGE_PACKET, got {type(dubie_damage_packet).__name__}"
            )

        # Preserve and forward ALL upstream keys (Rita+Lucy+Minnie+Mina+Arika+Archie+Rufus+Dubie)
        output_packet: Dict[str, Any] = copy.deepcopy(dubie_damage_packet)

        lower_keys = {str(k).lower() for k in output_packet.keys()}
        upstream_presence = {
            name: (name in lower_keys or any(k.startswith(name) for k in lower_keys))
            for name in UPSTREAM_NODE_KEYS
        }

        heights_m, roots_xyz = _extract_height_timeline(
            packet=output_packet,
            fallback_height_m=fallback_height_m,
            override_frame_count=override_frame_count,
        )

        constraints = AnatomicalGazeConstraints(
            neck_share_ratio=float(neck_tilt_share),
            interpupillary_distance_m=float(interpupillary_distance_m),
        )
        calculator = GazeAngleCalculator(constraints=constraints)
        tracker = FocalTargetLock(
            gaze_calculator=calculator,
            min_lock_dwell_frames=int(min_lock_dwell_frames),
            saccade_smoothing=float(saccade_smoothing),
            eyelid_tension_base=float(eyelid_tension_base),
            enable_micro_stabilization=bool(enable_micro_stabilization),
        )

        targets = tracker.extract_targets_from_packet(
            packet=output_packet,
            fallback_bystander_xyz=(float(bystander_x), float(bystander_y), float(bystander_z)),
            fallback_doorway_xyz=(float(doorway_x), float(doorway_y), float(doorway_z)),
            fallback_camera_xyz=(float(camera_x), float(camera_y), float(camera_z)),
        )

        targets.append(
            FocalTarget(
                target_id="custom_user_target",
                category="custom_target",
                position_xyz=(float(custom_target_x), float(custom_target_y), float(custom_target_z)),
                priority=9.0 if target_mode == "custom_target" else 4.0,
                active_frame_start=0,
                base_eyelid_tension=float(eyelid_tension_base),
                description=f"Custom focal target at ({custom_target_x}, {custom_target_y}, {custom_target_z})",
            )
        )

        locked_frames = tracker.track_sequence(
            heights_m=heights_m,
            targets=targets,
            target_mode=target_mode,
            roots_xyz=roots_xyz,
            eye_height_ratio=float(eye_height_ratio),
            neck_share_override=float(neck_tilt_share),
            ipd_override_m=float(interpupillary_distance_m),
        )

        frame_dicts = [lf.to_dict() for lf in locked_frames]
        directives_list = [lf.frame_directive for lf in locked_frames]
        roger_gaze_directives = "\n".join(directives_list)

        if locked_frames:
            min_pitch = min(lf.gaze_math["total_pitch_deg"] for lf in locked_frames)
            max_pitch = max(lf.gaze_math["total_pitch_deg"] for lf in locked_frames)
            min_eye_y = min(lf.gaze_math["eye_position_xyz"][1] for lf in locked_frames)
            max_eye_y = max(lf.gaze_math["eye_position_xyz"][1] for lf in locked_frames)
            torso_frames = sum(1 for lf in locked_frames if abs(lf.gaze_math["torso_lean_pitch_deg"]) > 0.1)
            saccade_count = sum(1 for lf in locked_frames if lf.is_saccade_transition)
            unique_locks: List[str] = []
            for lf in locked_frames:
                if lf.locked_target_id not in unique_locks:
                    unique_locks.append(lf.locked_target_id)
        else:
            min_pitch = max_pitch = min_eye_y = max_eye_y = 0.0
            torso_frames = saccade_count = 0
            unique_locks = []

        gaze_summary = (
            f"Node 9 ('Rudy Child') | Frames: {len(locked_frames)} | Mode: {target_mode} | "
            f"Eye Elevation: {min_eye_y:.2f}m -> {max_eye_y:.2f}m | "
            f"Total Pitch Range: {min_pitch:+.1f}° to {max_pitch:+.1f}° | "
            f"Torso-Lean Compensated Frames: {torso_frames} | "
            f"Saccade Transitions: {saccade_count} | "
            f"Locked Targets: {', '.join(unique_locks) if unique_locks else 'none'}"
        )

        rudy_payload: Dict[str, Any] = {
            "node_id": 9,
            "node_name": "Rudy Child",
            "role": "Eye-Line & Gaze Tracker",
            "target_mode": target_mode,
            "frame_count": len(locked_frames),
            "height_range_m": [round(min(heights_m), 4), round(max(heights_m), 4)] if heights_m else [0.0, 0.0],
            "eye_elevation_range_m": [round(min_eye_y, 4), round(max_eye_y, 4)],
            "anatomical_constraints": {
                "neck_tilt_share": float(neck_tilt_share),
                "max_neck_pitch_down_deg": constraints.max_neck_pitch_down_deg,
                "max_eye_pitch_down_deg": constraints.max_eye_pitch_down_deg,
                "soft_eye_pitch_down_deg": constraints.soft_eye_pitch_down_deg,
                "interpupillary_distance_m": float(interpupillary_distance_m),
            },
            "locked_targets_catalog": [
                {
                    "target_id": t.target_id,
                    "category": t.category,
                    "position_xyz": t.position_xyz,
                    "priority": t.priority,
                    "active_frame_start": t.active_frame_start,
                    "active_frame_end": t.active_frame_end,
                    "description": t.description,
                }
                for t in targets
            ],
            "gaze_timeline": frame_dicts,
            "roger_gaze_directives": directives_list,
            "summary": gaze_summary,
            "upstream_chain_detected": upstream_presence,
            "ready_for_node": "Node 10 (Roger)",
        }

        output_packet["rudy"] = rudy_payload
        output_packet["rudy_child"] = rudy_payload
        output_packet["packet_type"] = "RUDY_GAZE_PACKET"

        return (output_packet, gaze_summary, roger_gaze_directives)


NODE_CLASS_MAPPINGS = {
    "TitanusRudyChildNode": RudyChildNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "TitanusRudyChildNode": "Node 9: Rudy Child (Eye-Line & Gaze Tracker)",
}