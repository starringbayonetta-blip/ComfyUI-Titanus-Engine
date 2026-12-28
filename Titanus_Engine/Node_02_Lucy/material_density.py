# FILENAME: material_density.py
from __future__ import annotations
from typing import Any, Dict, Optional


class MaterialDensityMatrix:
    """
    Tracks surface shear/compressive yield thresholds (PSI) and computes
    ground failure severity, stress ratios, and fracture effect tags.
    """

    DROPDOWN_SURFACE_MAP = {
        0: "concrete",
        1: "asphalt_road",
        2: "reinforced_concrete",
        3: "soft_turf",
        4: "bedroom_mattress",
    }

    def __init__(self, preset_data: Optional[Dict[str, Any]] = None) -> None:
        # Database tracking ground resistance values before structural fracture happens
        self.density_profiles: Dict[str, Dict[str, Any]] = {
            "soft_turf": {"resistance_psi": 15.0, "fracture_tag": "dirt_crater"},
            "bedroom_mattress": {"resistance_psi": 5.0, "fracture_tag": "spring_collapse"},
            "concrete": {"resistance_psi": 3500.0, "fracture_tag": "concrete_slab_fracture"},
            "asphalt_road": {"resistance_psi": 3000.0, "fracture_tag": "tarmac_shatter"},
            "reinforced_concrete": {"resistance_psi": 5000.0, "fracture_tag": "bedrock_crack"},
        }
        if preset_data:
            self.apply_user_presets(preset_data)

    def apply_user_presets(self, preset_data: Dict[str, Any]) -> None:
        location = str(preset_data.get("location_name", "")).strip().lower()
        surface_yield = preset_data.get("surface_yield")
        if location and surface_yield is not None:
            existing = self.density_profiles.get(
                location, {"resistance_psi": float(surface_yield), "fracture_tag": f"{location}_fracture"}
            )
            self.density_profiles[location] = {
                "resistance_psi": max(0.1, float(surface_yield)),
                "fracture_tag": existing["fracture_tag"],
            }

    def resolve_surface_from_dropdown(self, dropdown_index: int, fallback: str = "concrete") -> str:
        return self.DROPDOWN_SURFACE_MAP.get(int(dropdown_index), fallback)

    def evaluate_ground_failure(
        self,
        surface_type: str,
        applied_pressure_psi: float,
        custom_yield_psi: Optional[float] = None,
    ) -> Dict[str, Any]:
        key = str(surface_type).strip().lower()
        profile = self.density_profiles.get(
            key, {"resistance_psi": 100.0, "fracture_tag": "rubble"}
        )
        resistance_psi = (
            max(0.1, float(custom_yield_psi))
            if custom_yield_psi is not None and custom_yield_psi > 0
            else max(0.1, float(profile["resistance_psi"]))
        )
        pressure = max(0.0, float(applied_pressure_psi))
        stress_ratio = pressure / resistance_psi
        failed = pressure > resistance_psi
        fracture_severity = max(0.0, min(10.0, (stress_ratio - 1.0) if failed else 0.0))

        return {
            "failed": failed,
            "effect": profile["fracture_tag"] if failed else "none",
            "surface_type": key,
            "resistance_psi": round(resistance_psi, 4),
            "applied_pressure_psi": round(pressure, 4),
            "stress_ratio": round(stress_ratio, 4),
            "fracture_severity": round(fracture_severity, 4),
            "margin_psi": round(resistance_psi - pressure, 4),
        }