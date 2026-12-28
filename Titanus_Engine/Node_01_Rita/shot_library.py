import math


class ShotLibraryCatalog:
    def __init__(self):
        # Precise perspective layout vectors used to sell giant height
        self.cinematic_angles = {
            "worms_eye": {
                "lens_fov_mm": 15,
                "camera_height_plane": "GROUND_LEVEL",
                "tilt_angle_deg": 45.0,
            },
            "bystander_perspective": {
                "lens_fov_mm": 35,
                "camera_height_plane": "WAIST_LEVEL",
                "tilt_angle_deg": 30.0,
            },
            "drone_flyover": {
                "lens_fov_mm": 24,
                "camera_height_plane": "HIGH_ALTITUDE",
                "tilt_angle_deg": -90.0,
            },
            "eye_level": {
                "lens_fov_mm": 35,
                "camera_height_plane": "EYE_LEVEL",
                "tilt_angle_deg": 0.0,
            },
        }
        self._sensor_height_mm = 24.0  # Full-frame 35mm sensor vertical height

    def fetch_shot_coordinates(self, angle_key):
        return dict(
            self.cinematic_angles.get(
                angle_key,
                {
                    "lens_fov_mm": 35,
                    "camera_height_plane": "EYE_LEVEL",
                    "tilt_angle_deg": 0.0,
                },
            )
        )

    def compute_scale_compensated_shot(self, angle_key, subject_height_meters):
        """
        Calculates camera standoff distance and elevation offset in meters so monumental
        scale remains properly framed for the selected focal length.
        """
        coords = self.fetch_shot_coordinates(angle_key)
        focal_mm = float(coords["lens_fov_mm"])
        height_m = max(0.5, float(subject_height_meters))

        # Approximate vertical field of view from 35mm full-frame sensor
        vfov_rad = 2.0 * math.atan(self._sensor_height_mm / (2.0 * focal_mm))
        # Target subject occupying ~80% of vertical frame
        standoff_distance_m = (height_m / 0.80) / (2.0 * math.tan(vfov_rad / 2.0))

        plane = coords["camera_height_plane"]
        if plane == "GROUND_LEVEL":
            cam_elevation_m = 0.25
        elif plane == "WAIST_LEVEL":
            cam_elevation_m = 1.05  # Human bystander reference height
        elif plane == "HIGH_ALTITUDE":
            cam_elevation_m = height_m * 1.35
        else:
            cam_elevation_m = height_m * 0.92

        coords["recommended_standoff_meters"] = round(standoff_distance_m, 2)
        coords["camera_elevation_meters"] = round(cam_elevation_m, 2)
        coords["vertical_fov_degrees"] = round(math.degrees(vfov_rad), 2)
        return coords