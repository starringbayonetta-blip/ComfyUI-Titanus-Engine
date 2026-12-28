# FILENAME: material_density.py
from typing import Any, Dict, List, Optional


class MaterialDensityMatrix:
    """
    Ground yield-resistance and structural failure evaluator.
    Synchronized with environment_library.py floor materials and supports PSI overrides.
    """

    def __init__(self):
        self.density_profiles: Dict[str, Dict[str, Any]] = {
            "bedroom_mattress": {"resistance_psi": 5.0, "fracture_tag": "spring_collapse"},
            "soft_turf": {"resistance_psi": 15.0, "fracture_tag": "dirt_crater"},
            "plush_carpet": {"resistance_psi": 350.0, "fracture_tag": "subfloor_joist_snap"},
            "hardwood_floor": {"resistance_psi": 1200.0, "fracture_tag": "plank_splinter_cave"},
            "asphalt_road": {"resistance_psi": 3000.0, "fracture_tag": "tarmac_shatter"},
            "epoxy_garage_concrete": {"resistance_psi": 4500.0, "fracture_tag": "slab_spiderweb_fracture"},
            "poured_concrete": {"resistance_psi": 5000.0, "fracture_tag": "slab_crater_crack"},
            "reinforced_concrete": {"resistance_psi": 5000.0, "fracture_tag": "bedrock_crack"},
            "terrazzo_tile": {"resistance_psi": 6500.0, "fracture_tag": "terrazzo_tile_shatter"},
            "polished_marble": {"resistance_psi": 8000.0, "fracture_tag": "marble_slab_cleave"},
        }
        self.material_aliases: Dict[str, str] = {
            "asphalt": "asphalt_road",
            "concrete": "poured_concrete",
            "marble": "polished_marble",
            "wood": "hardwood_floor",
            "carpet": "plush_carpet",
        }

    def list_materials(self) -> List[str]:
        return list(self.density_profiles.keys())

    def resolve_material_key(self, surface_type: str) -> str:
        key = str(surface_type).strip().lower()
        return self.material_aliases.get(key, key)

    def get_surface_profile(
        self,
        surface_type: str,
        yield_override_psi: Optional[float] = None,
    ) -> Dict[str, Any]:
        resolved = self.resolve_material_key(surface_type)
        used_fallback = resolved not in self.density_profiles
        profile = self.density_profiles.get(
            resolved, {"resistance_psi": 100.0, "fracture_tag": "rubble"}
        ).copy()
        if yield_override_psi is not None and float(yield_override_psi) > 0.0:
            profile["resistance_psi"] = float(yield_override_psi)
        profile["requested_surface"] = surface_type
        profile["resolved_surface"] = resolved
        profile["used_fallback_default"] = used_fallback
        return profile

    def evaluate_ground_failure(
        self,
        surface_type: str,
        applied_pressure_psi: float,
        yield_override_psi: Optional[float] = None,
    ) -> Dict[str, Any]:
        profile = self.get_surface_profile(surface_type, yield_override_psi=yield_override_psi)
        resistance_psi = max(0.1, float(profile["resistance_psi"]))
        applied = max(0.0, float(applied_pressure_psi))
        overload_ratio = applied / resistance_psi
        failed = applied >= resistance_psi

        if not failed:
            severity = "intact" if overload_ratio < 0.5 else "micro_stress"
        elif overload_ratio < 1.5:
            severity = "surface_cracking"
        elif overload_ratio < 3.0:
            severity = "deep_structural_fracture"
        else:
            severity = "catastrophic_cratering"

        return {
            "failed": failed,
            "effect": profile["fracture_tag"] if failed else "none",
            "severity_tier": severity,
            "surface_type": profile["resolved_surface"],
            "resistance_psi": round(resistance_psi, 2),
            "applied_pressure_psi": round(applied, 2),
            "overload_ratio": round(overload_ratio, 4),
            "safety_margin_psi": round(resistance_psi - applied, 2),
            "used_fallback_default": profile["used_fallback_default"],
        }