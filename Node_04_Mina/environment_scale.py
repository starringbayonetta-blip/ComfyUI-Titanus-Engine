# FILENAME: environment_scale.py
from typing import Any, Dict, Optional


class EnvironmentScaleEngine:
    """
    Dedicated Doll-House Effect scaling engine.
    Locks room architecture and reference props at 1.0x real-world scale regardless of
    character growth multiplier, then computes dynamic character-to-room fill ratios
    and prop scale disparities.
    """

    DOLLHOUSE_ARCHITECTURE_SCALE = 1.0
    BASELINE_HUMAN_HEIGHT_M = 1.70

    def compute_dollhouse_metrics(
        self,
        character_height_m: float,
        shoulder_width_m: float,
        torso_depth_m: float,
        venue_profile: Dict[str, Any],
        passing_doorframe: bool = False,
        baseline_height_m: Optional[float] = None,
    ) -> Dict[str, Any]:
        char_h = max(0.05, float(character_height_m))
        char_w = max(0.05, float(shoulder_width_m))
        char_d = max(0.05, float(torso_depth_m))
        base_h = max(0.5, float(baseline_height_m or self.BASELINE_HUMAN_HEIGHT_M))

        # Fixed 1.0x architectural dimensions
        room_w = max(0.1, float(venue_profile["width_m"]) * self.DOLLHOUSE_ARCHITECTURE_SCALE)
        room_d = max(0.1, float(venue_profile["depth_m"]) * self.DOLLHOUSE_ARCHITECTURE_SCALE)
        room_h = max(0.1, float(venue_profile["ceiling_height_m"]) * self.DOLLHOUSE_ARCHITECTURE_SCALE)
        door_w = max(0.1, float(venue_profile["doorframe_width_m"]) * self.DOLLHOUSE_ARCHITECTURE_SCALE)
        door_h = max(0.1, float(venue_profile["doorframe_height_m"]) * self.DOLLHOUSE_ARCHITECTURE_SCALE)

        active_w = door_w if passing_doorframe else room_w
        active_h = door_h if passing_doorframe else room_h

        # Positive = remaining clearance; Negative = overlap / compression required
        head_to_ceiling_clearance_m = room_h - char_h
        shoulder_to_wall_clearance_m = room_w - char_w
        door_height_clearance_m = door_h - char_h
        door_width_clearance_m = door_w - char_w

        height_fill_ratio = char_h / active_h
        width_fill_ratio = char_w / active_w
        depth_fill_ratio = char_d / room_d

        char_bbox_volume_m3 = char_h * char_w * char_d
        room_volume_m3 = room_w * room_d * room_h
        volume_fill_ratio = char_bbox_volume_m3 / room_volume_m3

        # Prop scale ratios (character height vs fixed 1.0x reference props)
        prop_ratios: Dict[str, Dict[str, float]] = {}
        raw_refs = venue_profile.get("scale_references", {})
        if isinstance(raw_refs, dict):
            for prop_name, prop_height_m in raw_refs.items():
                p_h = max(0.01, float(prop_height_m) * self.DOLLHOUSE_ARCHITECTURE_SCALE)
                prop_ratios[prop_name] = {
                    "prop_real_height_m": round(p_h, 4),
                    "prop_scale_lock": self.DOLLHOUSE_ARCHITECTURE_SCALE,
                    "character_to_prop_ratio": round(char_h / p_h, 4),
                    "prop_to_character_ratio": round(p_h / char_h, 4),
                }
        elif isinstance(raw_refs, list):
            for prop_name in raw_refs:
                prop_ratios[str(prop_name)] = {
                    "prop_real_height_m": 1.0,
                    "prop_scale_lock": self.DOLLHOUSE_ARCHITECTURE_SCALE,
                    "character_to_prop_ratio": round(char_h, 4),
                    "prop_to_character_ratio": round(1.0 / char_h, 4),
                }

        return {
            "architecture_scale_lock": self.DOLLHOUSE_ARCHITECTURE_SCALE,
            "character_height_m": round(char_h, 4),
            "character_scale_multiplier": round(char_h / base_h, 4),
            "clearances_m": {
                "head_to_ceiling": round(head_to_ceiling_clearance_m, 4),
                "shoulder_to_wall_total": round(shoulder_to_wall_clearance_m, 4),
                "shoulder_per_side_centered": round(shoulder_to_wall_clearance_m * 0.5, 4),
                "doorframe_height": round(door_height_clearance_m, 4),
                "doorframe_width": round(door_width_clearance_m, 4),
            },
            "fill_ratios": {
                "height_fill_ratio": round(height_fill_ratio, 4),
                "width_fill_ratio": round(width_fill_ratio, 4),
                "depth_fill_ratio": round(depth_fill_ratio, 4),
                "volume_fill_ratio": round(volume_fill_ratio, 4),
            },
            "dollhouse_intensity_score": round(
                min(1.0, max(height_fill_ratio, width_fill_ratio) * 0.85), 4
            ),
            "prop_scale_ratios": prop_ratios,
        }