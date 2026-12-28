# FILENAME: apparel_tension.py

import math
from typing import Dict, Optional, Tuple

try:
    from .fabric_library import FabricLibraryDatabase
except ImportError:
    from fabric_library import FabricLibraryDatabase


class ApparelTensionEngine:
    """
    Computes real-time fabric tensile strain, Hookean/yield stress,
    elastic energy density, and failure tags before and during tearing.
    """

    def __init__(self, fabric_db: Optional[FabricLibraryDatabase] = None):
        self.fabric_db = fabric_db if fabric_db is not None else FabricLibraryDatabase()

    def calculate_thread_strain(
        self,
        base_dimension: float,
        current_dimension: float,
        material_stretch_max: Optional[float] = None,
        garment_key: Optional[str] = None,
        sensitivity: float = 1.0,
    ) -> Dict:
        """
        Tracks real-time fabric stress-accumulation math before and after tearing occurs.
        Always returns a structured telemetry dictionary.
        """
        profile = self.fabric_db.fetch_material_limits(garment_key)
        resolved_max_stretch = (
            float(material_stretch_max)
            if material_stretch_max is not None
            else float(profile["max_stretch"])
        )
        resolved_max_stretch = max(1e-5, resolved_max_stretch)
        yield_ratio = float(profile.get("yield_ratio", 0.75))
        elastic_modulus = float(profile.get("elastic_modulus_mpa", 100.0))
        warning_tag = profile.get("warning_tag", "WHITEN_FIBER")
        failure_tag = profile.get("failure_tag", "STITCH_BURST")

        if base_dimension <= 0.0:
            return {
                "garment_key": profile["garment_key"],
                "status": "STABLE",
                "visual_tag": "NONE",
                "strain_ratio": 0.0,
                "true_strain": 0.0,
                "max_stretch": resolved_max_stretch,
                "utilization": 0.0,
                "utilization_pct": 0.0,
                "tensile_stress_mpa": 0.0,
                "elastic_energy_mj_cm3": 0.0,
                "safety_factor": 999.0,
            }

        raw_strain = (current_dimension - base_dimension) / base_dimension
        effective_strain = max(0.0, raw_strain) * max(0.01, float(sensitivity))

        stretch_ratio = max(1e-6, current_dimension / base_dimension)
        true_strain = max(0.0, math.log(stretch_ratio)) * max(0.01, float(sensitivity))

        # Piecewise tensile stress: linear Hookean up to yield point, softened plastic tangent beyond yield
        yield_strain = resolved_max_stretch * yield_ratio
        if effective_strain <= yield_strain:
            tensile_stress_mpa = elastic_modulus * effective_strain
        else:
            yield_stress = elastic_modulus * yield_strain
            plastic_excess = effective_strain - yield_strain
            tensile_stress_mpa = yield_stress + (0.25 * elastic_modulus * plastic_excess)

        elastic_energy = 0.5 * elastic_modulus * (min(effective_strain, yield_strain) ** 2)
        utilization = effective_strain / resolved_max_stretch
        safety_factor = (
            resolved_max_stretch / effective_strain if effective_strain > 1e-6 else 999.0
        )

        if effective_strain >= resolved_max_stretch:
            status = "FAILED"
            visual_tag = failure_tag
        elif effective_strain >= yield_strain:
            status = "WARNING"
            visual_tag = warning_tag
        else:
            status = "STABLE"
            visual_tag = "NONE"

        return {
            "garment_key": profile["garment_key"],
            "status": status,
            "visual_tag": visual_tag,
            "strain_ratio": round(effective_strain, 6),
            "true_strain": round(true_strain, 6),
            "max_stretch": round(resolved_max_stretch, 6),
            "utilization": round(utilization, 6),
            "utilization_pct": round(utilization * 100.0, 2),
            "tensile_stress_mpa": round(tensile_stress_mpa, 4),
            "elastic_energy_mj_cm3": round(elastic_energy, 6),
            "safety_factor": round(min(999.0, safety_factor), 4),
        }

    def calculate_biaxial_strain(
        self,
        base_dims: Tuple[float, float],
        current_dims: Tuple[float, float],
        garment_key: Optional[str] = None,
        axis_weights: Tuple[float, float] = (0.5, 0.5),
        sensitivity: float = 1.0,
    ) -> Dict:
        """
        Computes coupled biaxial tensile strain (e.g. length + width, or waist + hip)
        using weighted Euclidean strain composition against the material's limits.
        """
        base_x, base_y = base_dims
        curr_x, curr_y = current_dims
        wx, wy = axis_weights
        weight_norm = max(1e-6, wx + wy)
        wx /= weight_norm
        wy /= weight_norm

        strain_x = max(0.0, (curr_x - base_x) / base_x) if base_x > 0 else 0.0
        strain_y = max(0.0, (curr_y - base_y) / base_y) if base_y > 0 else 0.0

        # Coupled effective strain respects dominant principal axis while incorporating transverse tension
        coupled_strain = math.sqrt(
            (wx * (strain_x ** 2)) + (wy * (strain_y ** 2)) + (0.5 * strain_x * strain_y)
        )
        synthetic_current = 1.0 + coupled_strain
        result = self.calculate_thread_strain(
            base_dimension=1.0,
            current_dimension=synthetic_current,
            garment_key=garment_key,
            sensitivity=sensitivity,
        )
        result["axis_strains"] = {
            "primary_axis": round(strain_x, 6),
            "secondary_axis": round(strain_y, 6),
        }
        return result