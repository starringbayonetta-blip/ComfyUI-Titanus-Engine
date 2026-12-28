# FILENAME: camera_matrix.py
from __future__ import annotations
import math
from typing import Any, Dict


class CameraMatrixEngine:
    """
    Computes focal distance, hyperfocal DoF blur intensity, vertical framing
    coverage, and low-angle pitch compensation for macro/giantess scale shots.
    """

    def __init__(self, sensor_height_mm: float = 24.0, eye_level_ft: float = 5.5) -> None:
        self.active_focal_distance: float = 0.0
        self.sensor_height_mm = max(1.0, float(sensor_height_mm))
        self.eye_level_ft = max(0.5, float(eye_level_ft))

    def calculate_depth_of_field(
        self,
        character_height_ft: float,
        distance_to_lens_ft: float,
        focal_length_mm: float = 50.0,
        aperture_f_stop: float = 2.8,
    ) -> Dict[str, Any]:
        """
        Calculates a consistent Focal Distance Map and perspective framing metrics
        to smoothly blur background architecture as subject volume grows.
        """
        h_ft = max(0.05, float(character_height_ft))
        dist_ft = float(distance_to_lens_ft)
        focal_mm = max(8.0, float(focal_length_mm))
        f_stop = max(0.95, float(aperture_f_stop))

        if dist_ft <= 0.0:
            self.active_focal_distance = 0.0
            return {
                "focal_anchor": "INFINITE_FOCUS",
                "active_focal_distance_ft": 0.0,
                "blur_intensity": 0.0,
                "hyperfocal_distance_ft": 0.0,
                "vertical_frame_fill": 1.0,
                "recommended_focal_length_mm": round(focal_mm, 2),
                "camera_pitch_deg": 0.0,
            }

        self.active_focal_distance = dist_ft

        # Thin-lens vertical framing (target ~75% frame fill for full-body clearance)
        visible_height_at_dist_ft = (self.sensor_height_mm * dist_ft) / focal_mm
        vertical_frame_fill = h_ft / max(0.01, visible_height_at_dist_ft)
        recommended_focal_mm = max(10.0, min(400.0, (0.75 * self.sensor_height_mm * dist_ft) / h_ft))

        # Camera pitch toward vertical midpoint of the subject from human eye level
        subject_midpoint_ft = h_ft * 0.5
        camera_pitch_deg = math.degrees(math.atan2(subject_midpoint_ft - self.eye_level_ft, dist_ft))

        # Hyperfocal distance (CoC = 0.03 mm for 35mm full frame) converted to feet
        coc_mm = 0.03
        hyperfocal_mm = (focal_mm ** 2) / (f_stop * coc_mm) + focal_mm
        hyperfocal_ft = hyperfocal_mm / 304.8

        # Combine optical proximity and subject-to-lens scale into bounded DoF blur
        optical_blur = min(1.0, (h_ft / dist_ft) * (focal_mm / (50.0 * f_stop)) * 0.35)

        return {
            "focal_anchor": "FOREGROUND",
            "active_focal_distance_ft": round(self.active_focal_distance, 4),
            "blur_intensity": round(max(0.0, min(1.0, optical_blur)), 4),
            "hyperfocal_distance_ft": round(hyperfocal_ft, 4),
            "vertical_frame_fill": round(vertical_frame_fill, 4),
            "recommended_focal_length_mm": round(recommended_focal_mm, 2),
            "camera_pitch_deg": round(camera_pitch_deg, 2),
        }