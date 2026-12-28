# FILENAME: gravitational_anchor_lock.py
"""
Gravitational Anchor Lock Module for Titanus Engine — Node 7 ('Rufus Luma').

Enforces downward center-of-gravity (CoG) grounding vectors and sole-to-floor
contact locks derived from incoming character height and tonnage/mass so that
heavyweight and colossal figures remain planted, weighted, and immune to AI
floating, gliding, or balloon-like hovering.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple


STANDARD_GRAVITY_MPS2: float = 9.80665

GROUND_COMPLIANCE_PROFILES: Dict[str, Dict[str, float]] = {
    "bedrock_rigid": {
        "youngs_modulus_mpa": 35000.0,
        "sink_coefficient": 0.0004,
        "restitution": 0.04,
        "traction_mu": 0.92,
    },
    "asphalt_concrete": {
        "youngs_modulus_mpa": 18000.0,
        "sink_coefficient": 0.0018,
        "restitution": 0.03,
        "traction_mu": 0.88,
    },
    "packed_earth": {
        "youngs_modulus_mpa": 450.0,
        "sink_coefficient": 0.014,
        "restitution": 0.015,
        "traction_mu": 0.76,
    },
    "soft_mud_sand": {
        "youngs_modulus_mpa": 45.0,
        "sink_coefficient": 0.055,
        "restitution": 0.005,
        "traction_mu": 0.58,
    },
}


@dataclass
class SoleContactState:
    frame_index: int
    time_sec: float
    left_sole_locked: bool
    right_sole_locked: bool
    left_contact_pressure_kpa: float
    right_contact_pressure_kpa: float
    cog_height_m: float
    vertical_sink_mm: float
    horizontal_slip_allowance_mm: float
    grounding_vector: Tuple[float, float, float]


@dataclass
class GravitationalAnchorReport:
    mass_kg: float
    total_tonnage: float
    character_height_m: float
    effective_gravity_mps2: float
    static_weight_newtons: float
    cog_height_m: float
    cog_drop_bias_m: float
    grounding_vector: Tuple[float, float, float]
    sole_lock_strictness: float
    ground_compliance: str
    vertical_stiffness_n_per_m: float
    damping_ratio: float
    anti_hover_clamp_mm: float
    double_support_ratio: float
    foot_area_m2: float
    static_footprint_pressure_kpa: float
    estimated_ground_sink_mm: float
    stride_cadence_hz: float
    frame_contacts: List[Dict[str, Any]]
    grounding_prompt_directives: str
    negative_anti_float_tokens: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _deep_find_numeric(
    data: Any,
    candidate_keys: Tuple[str, ...],
    max_depth: int = 5,
) -> Optional[float]:
    """Recursively search nested dicts for the first valid numeric key match."""
    if max_depth < 0 or not isinstance(data, dict):
        return None

    for key in candidate_keys:
        if key in data and data[key] is not None:
            val = data[key]
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                if math.isfinite(float(val)) and float(val) > 0.0:
                    return float(val)
            elif isinstance(val, str):
                try:
                    parsed = float(val.strip())
                    if math.isfinite(parsed) and parsed > 0.0:
                        return parsed
                except ValueError:
                    pass

    for value in data.values():
        if isinstance(value, dict):
            found = _deep_find_numeric(value, candidate_keys, max_depth - 1)
            if found is not None:
                return found
    return None


def extract_mass_and_height(
    packet: Dict[str, Any],
    tonnage_override: float = 0.0,
    height_override_m: float = 0.0,
) -> Tuple[float, float, float]:
    """
    Resolve (mass_kg, total_tonnage, character_height_m) from upstream Titanus
    packets (Rita / Lucy / Minnie / Mina / Arika / Archie) or explicit overrides.
    """
    mass_kg: Optional[float] = None
    total_tonnage: Optional[float] = None

    if tonnage_override > 0.0:
        total_tonnage = float(tonnage_override)
        mass_kg = total_tonnage * 1000.0
    else:
        found_mass = _deep_find_numeric(
            packet,
            ("mass_kg", "character_mass_kg", "body_mass_kg", "weight_kg"),
        )
        found_tonnage = _deep_find_numeric(
            packet,
            ("total_tonnage", "tonnage", "mass_tons", "weight_tons", "metric_tons"),
        )
        if found_tonnage is not None:
            total_tonnage = found_tonnage
            mass_kg = found_mass if found_mass is not None else total_tonnage * 1000.0
        elif found_mass is not None:
            mass_kg = found_mass
            total_tonnage = mass_kg / 1000.0
        else:
            # Sensible heavyweight fallback if upstream metadata omitted mass
            total_tonnage = 120.0
            mass_kg = 120000.0

    if height_override_m > 0.0:
        height_m = float(height_override_m)
    else:
        found_height_m = _deep_find_numeric(
            packet,
            ("character_height_m", "height_m", "stature_m", "scale_height_m"),
        )
        if found_height_m is not None:
            height_m = found_height_m
        else:
            found_height_ft = _deep_find_numeric(
                packet,
                ("character_height_ft", "height_ft"),
            )
            if found_height_ft is not None:
                height_m = found_height_ft * 0.3048
            else:
                # Cube-root scaling heuristic relative to a 1.8m / 80kg baseline
                height_m = max(1.6, 1.8 * ((mass_kg / 80.0) ** (1.0 / 3.0)))

    return float(mass_kg), float(total_tonnage), float(height_m)


class GravitationalAnchorLock:
    """
    Computes downward center-of-gravity grounding vectors, overdamped vertical
    anchor constraints, and per-frame sole-to-floor contact locks.
    """

    def __init__(
        self,
        gravity_multiplier: float = 1.0,
        sole_lock_strictness: float = 0.95,
        ground_compliance: str = "asphalt_concrete",
    ) -> None:
        self.gravity_multiplier = max(0.25, float(gravity_multiplier))
        self.sole_lock_strictness = min(1.0, max(0.0, float(sole_lock_strictness)))
        if ground_compliance not in GROUND_COMPLIANCE_PROFILES:
            ground_compliance = "asphalt_concrete"
        self.ground_compliance = ground_compliance
        self.ground_profile = GROUND_COMPLIANCE_PROFILES[ground_compliance]

    def solve(
        self,
        packet: Dict[str, Any],
        frame_count: int = 24,
        fps: float = 24.0,
        velocity_mps: float = 3.5,
        tonnage_override: float = 0.0,
        height_override_m: float = 0.0,
    ) -> GravitationalAnchorReport:
        mass_kg, total_tonnage, height_m = extract_mass_and_height(
            packet=packet,
            tonnage_override=tonnage_override,
            height_override_m=height_override_m,
        )

        frame_count = max(1, int(frame_count))
        fps = max(1.0, float(fps))
        velocity_mps = max(0.0, float(velocity_mps))

        eff_g = STANDARD_GRAVITY_MPS2 * self.gravity_multiplier
        static_weight_n = mass_kg * eff_g

        # Heavyweight stance lowers normalized CoG slightly (~51-54% of height)
        tonnage_factor = min(1.0, math.log10(max(1.0, total_tonnage + 1.0)) / 5.0)
        base_cog_ratio = 0.54 - (0.045 * tonnage_factor)
        cog_height_m = height_m * base_cog_ratio

        # Downward gravitational pull bias increases with strictness & tonnage
        cog_drop_bias_m = height_m * (0.015 + 0.025 * self.sole_lock_strictness)

        # Estimate sole footprint area scaling geometrically with height^2
        # Baseline human ~1.8m has single-foot area ~0.026 m^2
        single_foot_area_m2 = 0.026 * ((height_m / 1.8) ** 2.0) * (1.0 + 0.35 * tonnage_factor)
        single_foot_area_m2 = max(0.015, single_foot_area_m2)
        static_pressure_kpa = (static_weight_n / (2.0 * single_foot_area_m2)) / 1000.0

        # Ground sink depth in mm under static load
        sink_coeff = self.ground_profile["sink_coefficient"]
        estimated_sink_mm = min(
            height_m * 180.0,
            sink_coeff * (static_pressure_kpa ** 0.72),
        )

        # Overdamped spring-damper parameters to kill bounce/float
        # Critical damping >= 1.15 ensures zero upward overshoot
        stiffness_n_m = static_weight_n / max(0.002, estimated_sink_mm / 1000.0)
        damping_ratio = 1.15 + (0.65 * self.sole_lock_strictness)

        # Anti-hover clamp: heavier characters tolerate almost zero unplanted float
        anti_hover_clamp_mm = max(
            0.05,
            (1.0 - self.sole_lock_strictness) * 18.0 + (2.5 / max(1.0, total_tonnage ** 0.35)),
        )

        # Stride cadence slows down naturally with limb length (Froude number scaling)
        if velocity_mps <= 0.02:
            stride_cadence_hz = 0.0
            double_support_ratio = 1.0
        else:
            natural_stride_length_m = max(0.65, height_m * 0.68)
            stride_cadence_hz = min(4.0, velocity_mps / natural_stride_length_m)
            # Heavyweight locomotion spends longer in double-support stance
            froude_num = (velocity_mps ** 2) / (eff_g * max(0.5, height_m * 0.53))
            double_support_ratio = max(0.18, min(0.75, 0.55 - 0.18 * math.sqrt(froude_num) + 0.15 * tonnage_factor))

        # Downward CoG vector normalized with slight forward lean proportional to velocity
        forward_lean = min(0.22, velocity_mps / max(8.0, height_m * 1.5)) * (1.0 - 0.3 * tonnage_factor)
        norm = math.sqrt(1.0 + forward_lean ** 2)
        grounding_vector = (0.0, round(-1.0 / norm, 6), round(forward_lean / norm, 6))

        # Per-frame sole-to-floor contact lock schedule
        frame_contacts: List[Dict[str, Any]] = []
        slip_allowance_mm = max(
            0.0,
            (1.0 - self.sole_lock_strictness) * 12.0 * (1.0 - 0.5 * self.ground_profile["traction_mu"]),
        )

        for idx in range(frame_count):
            t = idx / fps
            if stride_cadence_hz <= 0.0:
                left_locked = True
                right_locked = True
                left_load_share = 0.5
                right_load_share = 0.5
                cog_osc_m = 0.0
            else:
                # 1 full stride cycle = 2 steps (left + right)
                cycle_phase = (t * stride_cadence_hz * 0.5) % 1.0
                stance_fraction = 0.5 + (0.5 * double_support_ratio)

                # Left foot stance spans [0, stance_fraction]
                left_locked = cycle_phase <= stance_fraction
                # Right foot stance shifted by 0.5 phase
                right_phase = (cycle_phase + 0.5) % 1.0
                right_locked = right_phase <= stance_fraction

                if left_locked and right_locked:
                    left_load_share = 0.55
                    right_load_share = 0.45
                elif left_locked:
                    left_load_share = 1.18  # Dynamic heel-strike overload
                    right_load_share = 0.0
                elif right_locked:
                    left_load_share = 0.0
                    right_load_share = 1.18
                else:
                    # Extremely heavy entities are forced to retain at least one sole lock
                    left_locked = True
                    left_load_share = 1.05
                    right_load_share = 0.0

                # CoG dips downward on impact rather than floating upward
                step_phase = (t * stride_cadence_hz) % 1.0
                cog_osc_m = -cog_drop_bias_m * math.sin(math.pi * step_phase)

            left_kpa = (static_weight_n * left_load_share / single_foot_area_m2) / 1000.0
            right_kpa = (static_weight_n * right_load_share / single_foot_area_m2) / 1000.0
            active_sink_mm = estimated_sink_mm * max(left_load_share, right_load_share, 0.5)

            frame_contacts.append(
                asdict(
                    SoleContactState(
                        frame_index=idx,
                        time_sec=round(t, 4),
                        left_sole_locked=left_locked,
                        right_sole_locked=right_locked,
                        left_contact_pressure_kpa=round(left_kpa, 2),
                        right_contact_pressure_kpa=round(right_kpa, 2),
                        cog_height_m=round(cog_height_m + cog_osc_m, 4),
                        vertical_sink_mm=round(active_sink_mm, 3),
                        horizontal_slip_allowance_mm=round(slip_allowance_mm, 3),
                        grounding_vector=grounding_vector,
                    )
                )
            )

        grounding_prompt_directives = (
            f"EXTREME GRAVITATIONAL WEIGHT ({total_tonnage:.1f} tons / {mass_kg:,.0f} kg, "
            f"{height_m:.2f}m tall): soles flatly planted and compressed into {self.ground_compliance.replace('_', ' ')} "
            f"({estimated_sink_mm:.1f}mm ground depression), zero foot-sliding, low heavy center of gravity, "
            f"slow massive inertia, compressed knee and ankle suspension on every footstep."
        )
        negative_anti_float_tokens = (
            "floating feet, hovering, moon-walking, ice skating glide, weightless jump, "
            "balloon buoyancy, detached shadow, sliding soles, jittery light footsteps"
        )

        return GravitationalAnchorReport(
            mass_kg=round(mass_kg, 2),
            total_tonnage=round(total_tonnage, 4),
            character_height_m=round(height_m, 3),
            effective_gravity_mps2=round(eff_g, 4),
            static_weight_newtons=round(static_weight_n, 2),
            cog_height_m=round(cog_height_m, 4),
            cog_drop_bias_m=round(cog_drop_bias_m, 4),
            grounding_vector=grounding_vector,
            sole_lock_strictness=round(self.sole_lock_strictness, 3),
            ground_compliance=self.ground_compliance,
            vertical_stiffness_n_per_m=round(stiffness_n_m, 2),
            damping_ratio=round(damping_ratio, 3),
            anti_hover_clamp_mm=round(anti_hover_clamp_mm, 3),
            double_support_ratio=round(double_support_ratio, 3),
            foot_area_m2=round(single_foot_area_m2, 4),
            static_footprint_pressure_kpa=round(static_pressure_kpa, 2),
            estimated_ground_sink_mm=round(estimated_sink_mm, 3),
            stride_cadence_hz=round(stride_cadence_hz, 4),
            frame_contacts=frame_contacts,
            grounding_prompt_directives=grounding_prompt_directives,
            negative_anti_float_tokens=negative_anti_float_tokens,
        )