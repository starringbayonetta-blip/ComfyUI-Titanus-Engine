import math


class TitanusAnatomicalSolverCore:
    def __init__(self):
        # Establish baseline scale coordinates for bone array nodes
        self.expansion_coefficient_multiplier = 1.0  # Isometric 1:1 baseline (no forced bloat)
        self.max_expansion_coefficient = 1.15
        self.active_vertex_solve_count = 0
        self.initialize_progressive_scale_tracking()

    def initialize_progressive_scale_tracking(self):
        """Sets the baseline 100% factory scale and hard-caps skeletal growth expansion boundaries."""
        self.current_scale = 1.0         # Starts at baseline 1.0x scale mapping
        self.min_allowed_scale = 1.0     # Prevents shrinking below baseline factory scale
        self.max_allowed_scale = 50.0    # Direct 50x skeletal height cap boundary limit

    def sync_target_scale(self, target_scale):
        """Synchronizes progressive scale tracker directly to a node slider target within bounds."""
        clamped = max(self.min_allowed_scale, min(self.max_allowed_scale, float(target_scale)))
        is_capped = clamped != float(target_scale)
        self.current_scale = clamped
        return {
            "status": "CAPPED" if is_capped else "SYNCED",
            "scale": round(self.current_scale, 4),
            "msg": "SKELETAL_CAPPING_LIMIT_REACHED" if is_capped else "SCALE_SYNCHRONIZED",
        }

    def calculate_macro_skeletal_expansion(
        self,
        base_dimension_value,
        slider_input_ratio,
        global_scale_factor,
        height_meters=1.72,
    ):
        """
        Calculates localized volumetric expansion tracking arrays for skeletal soft-body structures
        using proportional isometric scaling.
        """
        self.active_vertex_solve_count += 1

        # Proportional scale factor clamped safely between 1.0x and 50.0x
        scale_mod = max(self.min_allowed_scale, min(self.max_allowed_scale, float(global_scale_factor)))
        # Proportional ratio lock (clamped to prevent extreme radial distortion)
        input_mod = max(0.85, min(self.max_expansion_coefficient, float(slider_input_ratio)))

        # Solve proportional linear radius expansion and 3D mass displacement
        calculated_volumetric_expansion = (
            float(base_dimension_value) * scale_mod * input_mod * self.expansion_coefficient_multiplier
        )
        cross_sectional_area = math.pi * (calculated_volumetric_expansion ** 2)
        scaled_height = float(height_meters) * scale_mod
        # Cylindrical anatomical mass approximation (cubic units)
        calculated_mass_displacement_volume = cross_sectional_area * scaled_height

        return {
            "status": "SOLVED",
            "vertex_pass_id": self.active_vertex_solve_count,
            "effective_scale_factor": round(scale_mod, 4),
            "solved_radius_units": round(calculated_volumetric_expansion, 4),
            "cross_sectional_area_sq_units": round(cross_sectional_area, 4),
            "displacement_volume_cubic_units": round(calculated_mass_displacement_volume, 2),
        }

    def accumulate_volumetric_growth_step(self, dial_input_value):
        """Accumulates progressive scale changes frame-by-frame instead of jumping numbers raw."""
        growth_multiplier = max(0.05, 1.0 + (float(dial_input_value) * 0.02))
        target_scale = self.current_scale * growth_multiplier

        if target_scale > self.max_allowed_scale:
            self.current_scale = self.max_allowed_scale
            return {"status": "CAPPED", "scale": self.current_scale, "msg": "SKELETAL_CAPPING_LIMIT_REACHED"}

        if target_scale < self.min_allowed_scale:
            self.current_scale = self.min_allowed_scale
            return {"status": "FLOOR_LOCKED", "scale": self.current_scale, "msg": "BASELINE_SCALE_FLOOR_REACHED"}

        self.current_scale = target_scale
        return {"status": "GROWING", "scale": self.current_scale, "msg": "VOLUMETRIC_MASS_ACCUMULATED"}