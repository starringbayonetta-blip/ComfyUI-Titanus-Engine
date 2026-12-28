# FILENAME: physics_core.py
from __future__ import annotations
import math
from typing import Any, Dict, Optional

try:
    from .cubic_volume_scaler import CubicVolumeScaler
    from .gravitational_weight_calc import GravitationalWeightCalculator
    from .material_density import MaterialDensityMatrix
except ImportError:
    from cubic_volume_scaler import CubicVolumeScaler
    from gravitational_weight_calc import GravitationalWeightCalculator
    from material_density import MaterialDensityMatrix


class PhysicsCore:
    """
    Unified CPU-only physics solver protecting the 6GB VRAM line while
    coupling cubic volume, gravitational tonnage, footprint pressure, and ground yield.
    """

    def __init__(
        self,
        base_height_feet: float = 5.583,
        base_weight_lbs: float = 127.0,
        tissue_density_kg_m3: float = 985.0,
        preset_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.volume_scaler = CubicVolumeScaler(
            base_height_feet=base_height_feet,
            base_weight_lbs=base_weight_lbs,
            tissue_density_kg_m3=tissue_density_kg_m3,
        )
        self.weight_calc = GravitationalWeightCalculator(
            default_tissue_density_kg_m3=tissue_density_kg_m3
        )
        self.material_matrix = MaterialDensityMatrix(preset_data=preset_data)

    def calculate_square_cube_mass(self, base_weight_lbs: float, scale_factor: float) -> float:
        """
        Computes true exponential mass scaling strictly on the CPU to protect the 6GB VRAM line.
        """
        if scale_factor <= 0:
            return float(base_weight_lbs)
        return float(base_weight_lbs) * math.pow(float(scale_factor), 3)

    def calculate_surface_pressure(self, mass_lbs: float, foot_area_sq_in: float) -> float:
        if foot_area_sq_in <= 0:
            return 0.0
        return float(mass_lbs) / float(foot_area_sq_in)

    def compute_cpu_physics_frame(
        self,
        target_height_feet: float,
        previous_height_feet: Optional[float] = None,
        base_height_feet: float = 5.583,
        base_weight_lbs: float = 127.0,
        tissue_density_kg_m3: float = 985.0,
        zone_multipliers: Optional[Dict[str, float]] = None,
        arousal_multiplier: float = 1.0,
        toe_splay: float = 96.0,
        sole_thick: float = 77.0,
        finger_mass: float = 70.0,
        surface_type: str = "concrete",
        custom_yield_psi: Optional[float] = None,
        impact_multiplier: float = 1.0,
        fps: float = 24.0,
    ) -> Dict[str, Any]:
        """
        Runs the complete CPU mass, cubic volume, PSI contact pressure, and ground
        fracture simulation for a single synchronized timeline frame.
        """
        prev_vol_ft3: Optional[float] = None
        prev_weight_lbs: Optional[float] = None
        if previous_height_feet is not None:
            prev_vol_data = self.volume_scaler.calculate_proportional_volume(
                target_height_feet=previous_height_feet,
                base_height_feet=base_height_feet,
                base_weight_lbs=base_weight_lbs,
                tissue_density_kg_m3=tissue_density_kg_m3,
                zone_multipliers=zone_multipliers,
                arousal_multiplier=arousal_multiplier,
                toe_splay=toe_splay,
                sole_thick=sole_thick,
                finger_mass=finger_mass,
            )
            prev_vol_ft3 = prev_vol_data["scaled_volume_ft3"]
            prev_weight_data = self.weight_calc.calculate_weight_from_volume(
                volume_ft3=prev_vol_ft3,
                tissue_density_kg_m3=tissue_density_kg_m3,
                fps=fps,
            )
            prev_weight_lbs = prev_weight_data["static_weight_lbs"]

        volume_data = self.volume_scaler.calculate_proportional_volume(
            target_height_feet=target_height_feet,
            base_height_feet=base_height_feet,
            base_weight_lbs=base_weight_lbs,
            tissue_density_kg_m3=tissue_density_kg_m3,
            zone_multipliers=zone_multipliers,
            arousal_multiplier=arousal_multiplier,
            toe_splay=toe_splay,
            sole_thick=sole_thick,
            finger_mass=finger_mass,
            previous_volume_ft3=prev_vol_ft3,
        )

        weight_data = self.weight_calc.calculate_weight_from_volume(
            volume_ft3=volume_data["scaled_volume_ft3"],
            tissue_density_kg_m3=tissue_density_kg_m3,
            impact_multiplier=impact_multiplier,
            previous_weight_lbs=prev_weight_lbs,
            fps=fps,
        )

        stance_pressure_psi = self.calculate_surface_pressure(
            weight_data["dynamic_load_lbs"], volume_data["stance_area_sq_in"]
        )
        single_foot_pressure_psi = self.calculate_surface_pressure(
            weight_data["dynamic_load_lbs"], volume_data["single_foot_area_sq_in"]
        )

        # Evaluate ground yield under peak single-foot load (walking/stepping worst case)
        # while also reporting distributed stance pressure.
        ground_eval = self.material_matrix.evaluate_ground_failure(
            surface_type=surface_type,
            applied_pressure_psi=single_foot_pressure_psi,
            custom_yield_psi=custom_yield_psi,
        )

        return {
            "execution_device": "CPU_ONLY_VRAM_SAFE",
            "volume": volume_data,
            "weight": weight_data,
            "pressure": {
                "stance_pressure_psi": round(stance_pressure_psi, 4),
                "single_foot_peak_psi": round(single_foot_pressure_psi, 4),
                "impact_multiplier": round(float(impact_multiplier), 4),
            },
            "ground_fracture": ground_eval,
        }