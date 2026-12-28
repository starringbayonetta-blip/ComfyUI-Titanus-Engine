# FILENAME: gravitational_weight_calc.py
from __future__ import annotations
from typing import Dict, Optional


class GravitationalWeightCalculator:
    """
    Converts cubic tissue volume and density into realistic tonnage, Newtons,
    and per-frame weight accumulation strictly on CPU.
    """

    KG_M3_TO_LBS_FT3 = 0.0624279606
    LBS_TO_KG = 0.45359237
    LBS_PER_SHORT_TON = 2000.0
    KG_PER_METRIC_TONNE = 1000.0
    STANDARD_GRAVITY_MS2 = 9.80665

    def __init__(self, default_tissue_density_kg_m3: float = 985.0) -> None:
        self.default_tissue_density_kg_m3 = max(100.0, float(default_tissue_density_kg_m3))

    def calculate_weight_from_volume(
        self,
        volume_ft3: float,
        tissue_density_kg_m3: Optional[float] = None,
        structural_density_boost: float = 1.0,
        gravity_g: float = 1.0,
        impact_multiplier: float = 1.0,
        previous_weight_lbs: Optional[float] = None,
        fps: float = 24.0,
    ) -> Dict[str, float]:
        """
        Computes static mass, dynamic impact load, US short tons, metric tonnes,
        downward force (Newtons), and per-frame accumulation deltas.
        """
        vol = max(0.0, float(volume_ft3))
        density_kg_m3 = (
            self.default_tissue_density_kg_m3
            if tissue_density_kg_m3 is None
            else max(100.0, float(tissue_density_kg_m3))
        )
        density_lbs_ft3 = density_kg_m3 * self.KG_M3_TO_LBS_FT3 * max(0.1, float(structural_density_boost))

        g_mult = max(0.01, float(gravity_g))
        dyn_mult = max(0.1, float(impact_multiplier))
        safe_fps = max(1.0, float(fps))

        static_weight_lbs = vol * density_lbs_ft3 * g_mult
        dynamic_load_lbs = static_weight_lbs * dyn_mult

        static_mass_kg = static_weight_lbs * self.LBS_TO_KG
        dynamic_load_kg = dynamic_load_lbs * self.LBS_TO_KG

        static_short_tons = static_weight_lbs / self.LBS_PER_SHORT_TON
        dynamic_short_tons = dynamic_load_lbs / self.LBS_PER_SHORT_TON
        static_metric_tonnes = static_mass_kg / self.KG_PER_METRIC_TONNE
        dynamic_metric_tonnes = dynamic_load_kg / self.KG_PER_METRIC_TONNE

        downward_force_newtons = dynamic_load_kg * self.STANDARD_GRAVITY_MS2

        delta_weight_lbs = (
            static_weight_lbs - float(previous_weight_lbs)
            if previous_weight_lbs is not None
            else 0.0
        )
        delta_short_tons = delta_weight_lbs / self.LBS_PER_SHORT_TON
        accumulation_rate_lbs_per_sec = delta_weight_lbs * safe_fps

        return {
            "tissue_density_kg_m3": round(density_kg_m3, 3),
            "tissue_density_lbs_ft3": round(density_lbs_ft3, 4),
            "static_weight_lbs": round(static_weight_lbs, 4),
            "dynamic_load_lbs": round(dynamic_load_lbs, 4),
            "static_mass_kg": round(static_mass_kg, 4),
            "dynamic_load_kg": round(dynamic_load_kg, 4),
            "weight_short_tons": round(static_short_tons, 6),
            "dynamic_short_tons": round(dynamic_short_tons, 6),
            "weight_metric_tonnes": round(static_metric_tonnes, 6),
            "dynamic_metric_tonnes": round(dynamic_metric_tonnes, 6),
            "downward_force_newtons": round(downward_force_newtons, 4),
            "delta_weight_lbs_per_frame": round(delta_weight_lbs, 4),
            "delta_tons_per_frame": round(delta_short_tons, 6),
            "accumulation_rate_lbs_per_sec": round(accumulation_rate_lbs_per_sec, 4),
        }