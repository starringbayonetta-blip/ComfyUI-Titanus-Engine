class TitanusSkeletalConstraints:
    def __init__(self):
        # Define biological joint threshold safety degree ceilings for rigging anchors
        self.maximum_allowable_splay_angle_degrees = 45.0
        self.minimum_allowable_splay_angle_degrees = 0.0
        self.configure_spatial_room_boundaries()

    def enforce_skeletal_joint_boundaries(self, calculated_raw_angle_degrees):
        """
        Intercepts raw bone rotation computations and clamps metrics within strict safety vectors.
        """
        raw_val = float(calculated_raw_angle_degrees)
        clamped_angle = max(
            self.minimum_allowable_splay_angle_degrees,
            min(self.maximum_allowable_splay_angle_degrees, raw_val),
        )

        is_constrained = clamped_angle != raw_val

        if is_constrained:
            print(f"🦴 [CONSTRAINT HOOK] Clamped anomalous joint angle from {raw_val}° to {clamped_angle}°")
            return {
                "status": "CONSTRAINED_SAFE",
                "final_angle_degrees": clamped_angle,
                "log_message": "⚠️ [JOINT LIMIT MET] Biomechanical safety buffer threshold enforced.",
            }

        return {
            "status": "NOMINAL",
            "final_angle_degrees": clamped_angle,
            "log_message": "✅ [JOINT OK] Skeletal structure operating within nominal boundary limits.",
        }

    def configure_spatial_room_boundaries(self, width_x=15.0, depth_y=15.0, ceiling_z=6.0):
        """Sets strict physical boundaries (The Room Box) in meters for local workspace checks."""
        self.room_dimensions = {
            "width_x": max(1.0, float(width_x)),       # Total room lateral span
            "depth_y": max(1.0, float(depth_y)),       # Total room front/back span
            "ceiling_z": max(1.0, float(ceiling_z)),   # Strict ceiling height
        }
        print("🧱 [SPATIAL MATRIX] Room Box boundaries successfully mapped to internal constraint grid.")

    def check_room_geometry_intersections(self, current_height_meters, current_width_meters, current_depth_meters=0.0):
        """Tracks spatial boundary breaches against localized structural geometry to prevent mesh clipping."""
        breach_report = {
            "breached": False,
            "tags": [],
            "room_dimensions_meters": dict(self.room_dimensions),
            "ceiling_clearance_meters": round(self.room_dimensions["ceiling_z"] - float(current_height_meters), 3),
            "lateral_clearance_meters": round(
                (self.room_dimensions["width_x"] / 2.0) - (float(current_width_meters) / 2.0), 3
            ),
        }

        if float(current_height_meters) >= self.room_dimensions["ceiling_z"]:
            breach_report["breached"] = True
            breach_report["tags"].append("CEILING_BREACH_BURST")

        if (float(current_width_meters) / 2.0) >= (self.room_dimensions["width_x"] / 2.0):
            breach_report["breached"] = True
            breach_report["tags"].append("WALL_COLLISION_CRUSH")

        if (float(current_depth_meters) / 2.0) >= (self.room_dimensions["depth_y"] / 2.0):
            breach_report["breached"] = True
            breach_report["tags"].append("DEPTH_BOUNDARY_BREACH")

        return breach_report