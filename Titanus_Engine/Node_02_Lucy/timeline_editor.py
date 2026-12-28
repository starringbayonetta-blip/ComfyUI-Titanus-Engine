# FILENAME: timeline_editor.py
# ==============================================================================
# TITANUS ENGINE v5.0 - NON-DESTRUCTIVE SEGMENTED STORY TIMELINE EDITOR
# Copyright (C) 2026 Darrio Dunbar (GrandmaCyn) | Skull Groove Multiversal
# All Rights Reserved.
# ==============================================================================

from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class InterpolationCurve(str, Enum):
    LINEAR = "linear"
    EASE_IN_OUT = "ease_in_out"
    STEPPED = "stepped"


@dataclass
class Keyframe:
    """Locks localized parameter states and asymmetric growth variations at a specific frame index."""
    frame_index: int
    target_height_feet: float = 5.583
    scale_factor: float = 1.0
    arousal_multiplier: float = 1.0
    asymmetric_active: bool = False
    zone_multipliers: Dict[str, float] = field(default_factory=dict)
    interpolation_curve: InterpolationCurve = InterpolationCurve.EASE_IN_OUT

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame": self.frame_index,
            "frame_index": self.frame_index,
            "target_height_feet": round(float(self.target_height_feet), 4),
            "scale_factor": round(float(self.scale_factor), 6),
            "arousal_multiplier": round(float(self.arousal_multiplier), 6),
            "asymmetric_active": bool(self.asymmetric_active),
            "zone_multipliers": dict(self.zone_multipliers),
            "interpolation_curve": self.interpolation_curve.value,
        }


class TitanusTimelineEditor:
    """Manages long-form story segments, bidirectional scaling keyframes, and character seed tracking blocks."""

    def __init__(self, project_name: str = "Titanus_Project", base_height_feet: float = 5.583) -> None:
        self.project_name = project_name
        self.base_height_feet = max(0.1, float(base_height_feet))
        self.keyframes: List[Keyframe] = []

    def add_keyframe(self, kf: Keyframe, sync_scale_to_height: bool = True) -> None:
        """Appends or replaces a tracking keyframe block in chronological sequence order."""
        if sync_scale_to_height:
            kf.scale_factor = float(kf.target_height_feet) / self.base_height_feet
        self.keyframes = [existing for existing in self.keyframes if existing.frame_index != kf.frame_index]
        self.keyframes.append(kf)
        self.keyframes.sort(key=lambda x: x.frame_index)

    def load_keyframes_from_json(self, raw_json: str) -> int:
        """Parses a JSON array of keyframe dictionaries into chronological timeline blocks."""
        if not raw_json or not raw_json.strip():
            return 0
        payload = json.loads(raw_json)
        if not isinstance(payload, list):
            return 0
        loaded = 0
        for item in payload:
            if not isinstance(item, dict) or "frame_index" not in item:
                continue
            curve_val = str(item.get("interpolation_curve", InterpolationCurve.EASE_IN_OUT.value))
            try:
                curve = InterpolationCurve(curve_val)
            except ValueError:
                curve = InterpolationCurve.EASE_IN_OUT
            height_ft = float(item.get("target_height_feet", self.base_height_feet))
            scale_val = float(item.get("scale_factor", height_ft / self.base_height_feet))
            kf = Keyframe(
                frame_index=int(item["frame_index"]),
                target_height_feet=height_ft,
                scale_factor=scale_val,
                arousal_multiplier=float(item.get("arousal_multiplier", 1.0)),
                asymmetric_active=bool(item.get("asymmetric_active", False)),
                zone_multipliers={
                    str(k): float(v) for k, v in dict(item.get("zone_multipliers", {})).items()
                },
                interpolation_curve=curve,
            )
            self.add_keyframe(kf, sync_scale_to_height=("scale_factor" not in item))
            loaded += 1
        return loaded

    def _apply_curve(self, t: float, curve: InterpolationCurve) -> float:
        t = max(0.0, min(1.0, float(t)))
        if curve == InterpolationCurve.LINEAR:
            return t
        elif curve == InterpolationCurve.EASE_IN_OUT:
            return 2.0 * t * t if t < 0.5 else 1.0 - (-2.0 * t + 2.0) ** 2 / 2.0
        elif curve == InterpolationCurve.STEPPED:
            return 0.0 if t < 1.0 else 1.0
        return t

    def interpolate_timeline_state(self, current_frame: int) -> Dict[str, Any]:
        """Derives consistent parameter alignments across the project runtime timeline blocks."""
        frame = int(current_frame)
        if not self.keyframes:
            return {
                "frame": frame,
                "frame_index": frame,
                "target_height_feet": round(self.base_height_feet, 4),
                "scale_factor": 1.0,
                "arousal_multiplier": 1.0,
                "asymmetric_active": False,
                "zone_multipliers": {},
                "interpolation_curve": InterpolationCurve.EASE_IN_OUT.value,
            }

        # Handle boundary extensions safely with unified key schema
        if frame <= self.keyframes[0].frame_index:
            state = self.keyframes[0].to_dict()
            state["frame"] = frame
            state["frame_index"] = frame
            return state
        if frame >= self.keyframes[-1].frame_index:
            state = self.keyframes[-1].to_dict()
            state["frame"] = frame
            state["frame_index"] = frame
            return state

        # Isolate bounding bracket frames
        kf_a = self.keyframes[0]
        kf_b = self.keyframes[-1]
        for i in range(len(self.keyframes) - 1):
            if self.keyframes[i].frame_index <= frame <= self.keyframes[i + 1].frame_index:
                kf_a = self.keyframes[i]
                kf_b = self.keyframes[i + 1]
                break

        span = kf_b.frame_index - kf_a.frame_index
        t_raw = 1.0 if span <= 0 else (frame - kf_a.frame_index) / span
        t = self._apply_curve(t_raw, kf_a.interpolation_curve)

        height = kf_a.target_height_feet + (kf_b.target_height_feet - kf_a.target_height_feet) * t
        scale = kf_a.scale_factor + (kf_b.scale_factor - kf_a.scale_factor) * t
        arousal = kf_a.arousal_multiplier + (kf_b.arousal_multiplier - kf_a.arousal_multiplier) * t

        all_zones = set(kf_a.zone_multipliers.keys()) | set(kf_b.zone_multipliers.keys())
        interp_zones: Dict[str, float] = {}
        for zone in sorted(all_zones):
            v_a = kf_a.zone_multipliers.get(zone, 1.0)
            v_b = kf_b.zone_multipliers.get(zone, 1.0)
            interp_zones[zone] = round(v_a + (v_b - v_a) * t, 4)

        return {
            "frame": frame,
            "frame_index": frame,
            "target_height_feet": round(height, 4),
            "scale_factor": round(scale, 6),
            "arousal_multiplier": round(arousal, 6),
            "asymmetric_active": bool(kf_a.asymmetric_active or kf_b.asymmetric_active),
            "zone_multipliers": interp_zones,
            "interpolation_curve": kf_a.interpolation_curve.value,
        }

    def compute_timeline_signature(self, state: Optional[Dict[str, Any]] = None) -> str:
        payload = state if state is not None else [kf.to_dict() for kf in self.keyframes]
        encoded = json.dumps({"project": self.project_name, "state": payload}, sort_keys=True).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()[:16]