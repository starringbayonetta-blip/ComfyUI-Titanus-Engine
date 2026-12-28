# FILENAME: footprint_imprint_solver.py
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    from .material_density import MaterialDensityMatrix
except ImportError:
    from material_density import MaterialDensityMatrix


class FootprintImprintSolver:
    """
    Calculates downward PSI ground pressure from character tonnage and foot surface area,
    evaluates structural yield against MaterialDensityMatrix, and generates anatomically
    precise five-toed footprint imprints and concrete cracks wherever the character steps.
    """

    LBS_PER_SHORT_TON = 2000.0
    SQ_INCHES_PER_SQ_METER = 1550.0031

    def __init__(self, material_matrix: Optional[MaterialDensityMatrix] = None):
        self.material_matrix = material_matrix or MaterialDensityMatrix()

    @staticmethod
    def compute_foot_contact_area_sq_in(
        foot_length_m: float,
        foot_width_m: float,
        contact_fill_factor: float = 0.68,
    ) -> float:
        area_m2 = max(1e-5, foot_length_m * foot_width_m * contact_fill_factor)
        return area_m2 * FootprintImprintSolver.SQ_INCHES_PER_SQ_METER

    @staticmethod
    def generate_five_toe_anatomy(
        step_x_m: float,
        step_z_m: float,
        foot_length_m: float,
        foot_width_m: float,
        is_left_foot: bool,
        imprint_depth_mm: float,
        heading_deg: float = 0.0,
    ) -> Dict[str, Any]:
        side_sign = -1.0 if is_left_foot else 1.0
        rad = math.radians(heading_deg)
        cos_a, sin_a = math.cos(rad), math.sin(rad)

        def to_world(lx: float, lz: float) -> Tuple[float, float]:
            wx = step_x_m + (lx * cos_a - lz * sin_a)
            wz = step_z_m + (lx * sin_a + lz * cos_a)
            return (round(wx, 4), round(wz, 4))

        heel_center = to_world(0.0, -foot_length_m * 0.34)
        ball_center = to_world(0.0, foot_length_m * 0.18)

        toe_specs = [
            ("hallux_toe_1", -0.26 * side_sign, 0.43, 0.145, 1.00),
            ("index_toe_2",  -0.09 * side_sign, 0.44, 0.095, 0.90),
            ("middle_toe_3",  0.06 * side_sign, 0.41, 0.088, 0.84),
            ("ring_toe_4",    0.20 * side_sign, 0.37, 0.080, 0.78),
            ("pinky_toe_5",   0.33 * side_sign, 0.31, 0.072, 0.70),
        ]

        toes = []
        for name, x_norm, z_norm, rad_norm, pressure_weight in toe_specs:
            toes.append({
                "toe_name": name,
                "world_xz_m": to_world(x_norm * foot_width_m, z_norm * foot_length_m),
                "radius_m": round(rad_norm * foot_width_m, 4),
                "depth_mm": round(imprint_depth_mm * pressure_weight, 2),
            })

        return {
            "foot_side": "left" if is_left_foot else "right",
            "step_center_xz_m": (round(step_x_m, 4), round(step_z_m, 4)),
            "heading_deg": heading_deg,
            "foot_length_m": round(foot_length_m, 4),
            "foot_width_m": round(foot_width_m, 4),
            "heel_pad": {
                "world_xz_m": heel_center,
                "radius_m": round(foot_width_m * 0.34, 4),
                "depth_mm": round(imprint_depth_mm * 1.05, 2),
            },
            "metatarsal_ball": {
                "world_xz_m": ball_center,
                "width_m": round(foot_width_m * 0.88, 4),
                "depth_mm": round(imprint_depth_mm * 0.98, 2),
            },
            "arch_bridge_clearance_mm": round(max(0.0, imprint_depth_mm * 0.35), 2),
            "five_toes": toes,
        }

    def solve_step_imprints(
        self,
        character_tonnage: float,
        foot_length_m: float,
        foot_width_m: float,
        floor_material: str = "poured_concrete",
        yield_resistance_psi: Optional[float] = None,
        step_coordinates: Optional[List[Tuple[float, float, str]]] = None,
        dynamic_stride_multiplier: float = 1.35,
    ) -> Dict[str, Any]:
        total_weight_lbs = max(0.0, float(character_tonnage)) * self.LBS_PER_SHORT_TON
        single_foot_area_sq_in = self.compute_foot_contact_area_sq_in(foot_length_m, foot_width_m)

        static_single_foot_psi = total_weight_lbs / single_foot_area_sq_in
        peak_impact_psi = static_single_foot_psi * max(1.0, float(dynamic_stride_multiplier))

        failure_eval = self.material_matrix.evaluate_ground_failure(
            surface_type=floor_material,
            applied_pressure_psi=peak_impact_psi,
            yield_override_psi=yield_resistance_psi,
        )

        overload_ratio = failure_eval["overload_ratio"]
        surface_fractured = failure_eval["failed"]

        if overload_ratio < 0.25:
            imprint_depth_mm = 0.0
        elif overload_ratio < 1.0:
            imprint_depth_mm = (overload_ratio ** 2) * 6.5
        else:
            imprint_depth_mm = 6.5 + (math.log1p(overload_ratio - 1.0) * 42.0)

        crack_count = 0
        crack_radius_m = 0.0
        if surface_fractured:
            excess = overload_ratio - 1.0
            crack_count = min(24, 4 + int(excess * 5.0))
            crack_radius_m = round(foot_length_m * (0.65 + min(3.5, excess * 0.45)), 4)

        steps = step_coordinates or [
            (-foot_width_m * 0.75, 0.0, "left"),
            (foot_width_m * 0.75, foot_length_m * 1.1, "right"),
        ]

        imprints = []
        for x_m, z_m, side in steps:
            is_left = str(side).lower().startswith("l")
            anatomy = self.generate_five_toe_anatomy(
                step_x_m=float(x_m),
                step_z_m=float(z_m),
                foot_length_m=foot_length_m,
                foot_width_m=foot_width_m,
                is_left_foot=is_left,
                imprint_depth_mm=imprint_depth_mm,
            )
            anatomy["fracture_pattern"] = {
                "concrete_cracks_triggered": surface_fractured,
                "fracture_tag": failure_eval["effect"],
                "radial_crack_count": crack_count,
                "crack_spread_radius_m": crack_radius_m,
                "rim_buckling_mm": round(imprint_depth_mm * 0.28, 2) if surface_fractured else 0.0,
            }
            imprints.append(anatomy)

        return {
            "floor_material": failure_eval["surface_type"],
            "yield_resistance_psi": failure_eval["resistance_psi"],
            "character_tonnage": round(float(character_tonnage), 4),
            "character_weight_lbs": round(total_weight_lbs, 2),
            "single_foot_contact_area_sq_in": round(single_foot_area_sq_in, 2),
            "static_psi": round(static_single_foot_psi, 2),
            "peak_impact_psi": round(peak_impact_psi, 2),
            "structural_overload_ratio": overload_ratio,
            "surface_fractured": surface_fractured,
            "material_failure_evaluation": failure_eval,
            "imprint_depth_mm": round(imprint_depth_mm, 2),
            "step_imprints": imprints,
        }