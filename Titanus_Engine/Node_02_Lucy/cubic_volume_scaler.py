# FILENAME: cubic_volume_scaler.py
from __future__ import annotations
from typing import Dict, Optional


class CubicVolumeScaler:
    """
    Calculates true proportional cubic volume expansion (V ∝ H^3) per height increment
    so character mass and limb proportions grow thick and solid without ballooning.
    """

    DEFAULT_BASE_HEIGHT_FT = 5.583
    DEFAULT_BASE_WEIGHT_LBS = 127.0
    DEFAULT_BASE_SINGLE_FOOT_AREA_SQ_IN = 36.0
    DEFAULT_TISSUE_DENSITY_KG_M3 = 985.0
    KG_M3_TO_LBS_FT3 = 0.0624279606
    FT3_TO_M3 = 0.0283168466
    FT3_TO_IN3 = 1728.0

    def __init__(
        self,
        base_height_feet: float = DEFAULT_BASE_HEIGHT_FT,
        base_weight_lbs: float = DEFAULT_BASE_WEIGHT_LBS,
        base_single_foot_area_sq_in: float = DEFAULT_BASE_SINGLE_FOOT_AREA_SQ_IN,
        tissue_density_kg_m3: float = DEFAULT_TISSUE_DENSITY_KG_M3,
    ) -> None:
        self.base_height_feet = max(0.1, float(base_height_feet))
        self.base_weight_lbs = max(1.0, float(base_weight_lbs))
        self.base_single_foot_area_sq_in = max(1.0, float(base_single_foot_area_sq_in))
        self.tissue_density_kg_m3 = max(100.0, float(tissue_density_kg_m3))

    def calculate_base_volume_ft3(
        self,
        base_weight_lbs: Optional[float] = None,
        tissue_density_kg_m3: Optional[float] = None,
    ) -> float:
        weight = self.base_weight_lbs if base_weight_lbs is None else max(1.0, float(base_weight_lbs))
        density_kg_m3 = (
            self.tissue_density_kg_m3
            if tissue_density_kg_m3 is None
            else max(100.0, float(tissue_density_kg_m3))
        )
        density_lbs_ft3 = density_kg_m3 * self.KG_M3_TO_LBS_FT3
        return weight / density_lbs_ft3

    def calculate_scaled_foot_area(
        self,
        scale_factor: float,
        toe_splay: float = 96.0,
        sole_thick: float = 77.0,
        stance_feet: int = 2,
    ) -> Dict[str, float]:
        """
        Surface contact area scales quadratically (S^2) while respecting toe splay
        and sole thickness ergonomics from user presets.
        """
        s = max(0.01, float(scale_factor))
        splay_factor = 0.85 + (max(0.0, min(200.0, float(toe_splay))) / 100.0) * 0.30
        sole_factor = 0.90 + (max(0.0, min(200.0, float(sole_thick))) / 100.0) * 0.20

        single_foot_sq_in = self.base_single_foot_area_sq_in * (s ** 2) * splay_factor * sole_factor
        stance_sq_in = single_foot_sq_in * max(1, int(stance_feet))
        return {
            "single_foot_area_sq_in": round(single_foot_sq_in, 4),
            "stance_area_sq_in": round(stance_sq_in, 4),
            "splay_factor": round(splay_factor, 4),
            "sole_factor": round(sole_factor, 4),
        }

    def calculate_proportional_volume(
        self,
        target_height_feet: float,
        base_height_feet: Optional[float] = None,
        base_weight_lbs: Optional[float] = None,
        tissue_density_kg_m3: Optional[float] = None,
        zone_multipliers: Optional[Dict[str, float]] = None,
        arousal_multiplier: float = 1.0,
        toe_splay: float = 96.0,
        sole_thick: float = 77.0,
        finger_mass: float = 70.0,
        previous_volume_ft3: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Computes strict cubic volume expansion (V ∝ H^3) with dampened anatomical
        zone distribution so limbs retain solid structural density without ballooning.
        """
        h0 = self.base_height_feet if base_height_feet is None else max(0.1, float(base_height_feet))
        h_target = max(0.05, float(target_height_feet))
        scale_factor = h_target / h0

        base_volume_ft3 = self.calculate_base_volume_ft3(base_weight_lbs, tissue_density_kg_m3)
        core_cubic_volume_ft3 = base_volume_ft3 * (scale_factor ** 3)

        # Dampened volumetric zone adjustment preserves solid anatomical proportions
        zone_vol_mod = 1.0
        if zone_multipliers:
            zone_delta_sum = sum((float(v) - 1.0) * 0.15 for v in zone_multipliers.values())
            zone_vol_mod = max(0.6, min(2.5, 1.0 + zone_delta_sum))

        arousal_mod = max(0.85, min(1.35, 1.0 + (float(arousal_multiplier) - 1.0) * 0.10))
        finger_mass_mod = max(0.85, min(1.25, 1.0 + (float(finger_mass) - 70.0) / 1000.0))

        scaled_volume_ft3 = core_cubic_volume_ft3 * zone_vol_mod * arousal_mod * finger_mass_mod
        scaled_volume_m3 = scaled_volume_ft3 * self.FT3_TO_M3
        scaled_volume_in3 = scaled_volume_ft3 * self.FT3_TO_IN3

        delta_volume_ft3 = (
            scaled_volume_ft3 - float(previous_volume_ft3)
            if previous_volume_ft3 is not None
            else 0.0
        )

        foot_metrics = self.calculate_scaled_foot_area(
            scale_factor=scale_factor,
            toe_splay=toe_splay,
            sole_thick=sole_thick,
            stance_feet=2,
        )

        return {
            "scale_factor": round(scale_factor, 6),
            "base_height_feet": round(h0, 4),
            "target_height_feet": round(h_target, 4),
            "base_volume_ft3": round(base_volume_ft3, 6),
            "core_cubic_volume_ft3": round(core_cubic_volume_ft3, 6),
            "scaled_volume_ft3": round(scaled_volume_ft3, 6),
            "scaled_volume_m3": round(scaled_volume_m3, 6),
            "scaled_volume_in3": round(scaled_volume_in3, 4),
            "delta_volume_ft3": round(delta_volume_ft3, 6),
            "cross_section_area_scale": round(scale_factor ** 2, 6),
            "structural_zone_modifier": round(zone_vol_mod * arousal_mod * finger_mass_mod, 6),
            **foot_metrics,
        }