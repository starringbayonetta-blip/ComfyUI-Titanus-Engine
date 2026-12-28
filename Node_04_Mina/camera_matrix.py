# FILENAME: camera_matrix.py
import math
from typing import Any, Dict


class CameraMatrixEngine:
    """
    Spatial camera & Depth-of-Field engine for fixed-room framing.
    Fixes inconsistent return types, tracks active_focal_distance, clamps camera
    placement within real room boundaries, and calculates vertical FOV, pitch tilt,
    and Doll-House macro DoF planes.
    """

    FEET_PER_METER = 3.280839895

    def __init__(self, sensor_height_mm: float = 24.0, circle_of_confusion_mm: float = 0.03):
        self.active_focal_distance = 0.0  # in feet
        self.sensor_height_mm = sensor_height_mm
        self.circle_of_confusion_mm = circle_of_confusion_mm

    def calculate_depth_of_field(
        self,
        character_height_ft: float,
        distance_to_lens_ft: float,
        focal_length_mm: float = 35.0,
        f_stop: float = 2.8,
    ) -> Dict[str, Any]:
        """
        Calculates a consistent Focal Distance & Depth-of-Field dictionary.
        """
        dist_ft = float(distance_to_lens_ft)
        char_ft = max(0.1, float(character_height_ft))

        if dist_ft <= 0.0:
            self.active_focal_distance = 0.0
            return {
                "focus_mode": "INFINITE_FOCUS",
                "focal_anchor": "INFINITY",
                "focal_distance_ft": 0.0,
                "blur_intensity": 0.0,
                "dof_near_ft": 0.0,
                "dof_far_ft": float("inf"),
                "hyperfocal_ft": 0.0,
            }

        self.active_focal_distance = round(dist_ft, 4)

        # Standard optical hyperfocal & DoF bounds (converted from mm to ft)
        hyperfocal_mm = (focal_length_mm ** 2) / (f_stop * self.circle_of_confusion_mm) + focal_length_mm
        hyperfocal_ft = (hyperfocal_mm / 1000.0) * self.FEET_PER_METER
        dist_mm = (dist_ft / self.FEET_PER_METER) * 1000.0

        near_mm = (dist_mm * (hyperfocal_mm - focal_length_mm)) / max(
            1e-6, (hyperfocal_mm + dist_mm - 2.0 * focal_length_mm)
        )
        denom_far = hyperfocal_mm - dist_mm
        if denom_far <= 0.0:
            far_ft = float("inf")
        else:
            far_mm = (dist_mm * (hyperfocal_mm - focal_length_mm)) / denom_far
            far_ft = round((far_mm / 1000.0) * self.FEET_PER_METER, 4)

        near_ft = round(max(0.0, (near_mm / 1000.0) * self.FEET_PER_METER), 4)
        blur_factor = char_ft / dist_ft

        return {
            "focus_mode": "FOREGROUND_LOCKED",
            "focal_anchor": "FOREGROUND",
            "focal_distance_ft": self.active_focal_distance,
            "blur_intensity": round(min(blur_factor * 0.1, 1.0), 4),
            "dof_near_ft": near_ft,
            "dof_far_ft": far_ft,
            "hyperfocal_ft": round(hyperfocal_ft, 4),
        }

    def solve_spatial_camera_matrix(
        self,
        character_height_m: float,
        requested_distance_m: float,
        room_depth_m: float,
        room_ceiling_m: float,
        character_pos_z_m: float = 0.0,
        focal_length_mm: float = 35.0,
        camera_height_m: float = 1.60,
        f_stop: float = 2.8,
    ) -> Dict[str, Any]:
        """
        Places the camera inside the physical room depth, computes vertical FOV,
        upward pitch angle for towering characters, frame fill ratio, and DoF.
        """
        half_depth = max(0.25, room_depth_m * 0.5)
        # Keep camera at least 0.15m inside the front wall boundary
        max_available_dist_m = max(0.25, (half_depth - character_pos_z_m) - 0.15)
        clamped_dist_m = min(max(0.25, float(requested_distance_m)), max_available_dist_m)
        wall_clamped = clamped_dist_m < float(requested_distance_m)

        effective_cam_y = min(max(0.2, camera_height_m), max(0.3, room_ceiling_m - 0.15))
        vfov_rad = 2.0 * math.atan(self.sensor_height_mm / (2.0 * max(1.0, focal_length_mm)))
        vfov_deg = math.degrees(vfov_rad)

        # Vertical framing span at subject distance
        visible_height_at_subject_m = 2.0 * clamped_dist_m * math.tan(vfov_rad * 0.5)
        target_mid_y = character_height_m * 0.55
        pitch_angle_deg = math.degrees(math.atan2(target_mid_y - effective_cam_y, clamped_dist_m))

        char_height_ft = character_height_m * self.FEET_PER_METER
        dist_ft = clamped_dist_m * self.FEET_PER_METER
        dof_data = self.calculate_depth_of_field(
            character_height_ft=char_height_ft,
            distance_to_lens_ft=dist_ft,
            focal_length_mm=focal_length_mm,
            f_stop=f_stop,
        )

        return {
            "focal_length_mm": round(focal_length_mm, 2),
            "vertical_fov_deg": round(vfov_deg, 2),
            "requested_distance_m": round(float(requested_distance_m), 4),
            "clamped_distance_m": round(clamped_dist_m, 4),
            "wall_clamped": wall_clamped,
            "camera_height_m": round(effective_cam_y, 4),
            "camera_pitch_deg": round(pitch_angle_deg, 2),
            "visible_vertical_span_m": round(visible_height_at_subject_m, 4),
            "vertical_frame_fill_ratio": round(
                character_height_m / max(0.01, visible_height_at_subject_m), 4
            ),
            "subject_exceeds_frame": character_height_m > visible_height_at_subject_m,
            "depth_of_field": dof_data,
        }