# FILENAME: structural_resistance_force.py
import math
from typing import Any, Dict, Optional


class StructuralResistanceForceSolver:
    """
    Evaluates:
      1. Outward Growth Force vs. Structural Resistance (drywall, wood_framing,
         brick, glass, reinforced_steel) to produce progressive bowing, splintering,
         cracking, and wedged body compression (shoulder hunch / neck bend) with
         zero ghost-clipping or cartoon explosions.
      2. Ground Friction & Traction Grip (static/kinetic coefficients + mechanical
         imprint bite) across concrete, marble, asphalt, wood, and interior floors
         so heavy footsteps grip, bite, and fracture under shear load.
    """

    LBS_PER_SHORT_TON = 2000.0
    SQ_INCHES_PER_SQ_METER = 1550.0031

    # Structural barrier profiles (yield_psi = onset of permanent bowing/cracking,
    # ultimate_psi = localized structural failure; ductility controls flex vs. brittle snap)
    WALL_STRUCTURAL_PROFILES: Dict[str, Dict[str, Any]] = {
        "drywall": {
            "yield_psi": 32.0,
            "ultimate_psi": 68.0,
            "elastic_modulus_psi": 1800.0,
            "ductility": 0.35,
            "bow_tag": "gypsum_board_bowing",
            "crack_tag": "drywall_paper_tear_and_crack",
            "breach_tag": "localized_drywall_punch_through",
        },
        "wood_framing": {
            "yield_psi": 185.0,
            "ultimate_psi": 420.0,
            "elastic_modulus_psi": 14000.0,
            "ductility": 0.45,
            "bow_tag": "timber_stud_flexing",
            "crack_tag": "wood_stud_creak_and_splinter",
            "breach_tag": "localized_stud_snap_splinter",
        },
        "brick": {
            "yield_psi": 380.0,
            "ultimate_psi": 950.0,
            "elastic_modulus_psi": 42000.0,
            "ductility": 0.12,
            "bow_tag": "masonry_mortar_compression",
            "crack_tag": "stair_step_mortar_cracking",
            "breach_tag": "localized_brick_spall_collapse",
        },
        "glass": {
            "yield_psi": 55.0,
            "ultimate_psi": 95.0,
            "elastic_modulus_psi": 95000.0,
            "ductility": 0.05,
            "bow_tag": "tempered_pane_flex_distortion",
            "crack_tag": "radial_glass_stress_spiderweb",
            "breach_tag": "localized_tempered_shatter",
        },
        "reinforced_steel": {
            "yield_psi": 36000.0,
            "ultimate_psi": 58000.0,
            "elastic_modulus_psi": 2900000.0,
            "ductility": 0.65,
            "bow_tag": "steel_beam_micro_deflection",
            "crack_tag": "steel_bolt_groan_and_paint_flake",
            "breach_tag": "localized_steel_flange_buckle",
        },
    }

    # Foot-to-floor plantar friction database (barefoot/heavy-step grip vs surface)
    FLOOR_FRICTION_PROFILES: Dict[str, Dict[str, Any]] = {
        "concrete": {"mu_static": 0.88, "mu_kinetic": 0.72, "bite_gain": 0.48, "surface_class": "concrete"},
        "poured_concrete": {"mu_static": 0.88, "mu_kinetic": 0.72, "bite_gain": 0.48, "surface_class": "concrete"},
        "reinforced_concrete": {"mu_static": 0.90, "mu_kinetic": 0.74, "bite_gain": 0.50, "surface_class": "concrete"},
        "epoxy_garage_concrete": {"mu_static": 0.76, "mu_kinetic": 0.58, "bite_gain": 0.44, "surface_class": "concrete"},
        "marble": {"mu_static": 0.52, "mu_kinetic": 0.36, "bite_gain": 0.55, "surface_class": "marble"},
        "polished_marble": {"mu_static": 0.52, "mu_kinetic": 0.36, "bite_gain": 0.55, "surface_class": "marble"},
        "terrazzo_tile": {"mu_static": 0.58, "mu_kinetic": 0.42, "bite_gain": 0.52, "surface_class": "marble"},
        "asphalt": {"mu_static": 0.94, "mu_kinetic": 0.78, "bite_gain": 0.60, "surface_class": "asphalt"},
        "asphalt_road": {"mu_static": 0.94, "mu_kinetic": 0.78, "bite_gain": 0.60, "surface_class": "asphalt"},
        "wood": {"mu_static": 0.68, "mu_kinetic": 0.52, "bite_gain": 0.46, "surface_class": "wood"},
        "hardwood_floor": {"mu_static": 0.66, "mu_kinetic": 0.50, "bite_gain": 0.46, "surface_class": "wood"},
        "plush_carpet": {"mu_static": 0.82, "mu_kinetic": 0.68, "bite_gain": 0.35, "surface_class": "carpet"},
        "soft_turf": {"mu_static": 0.78, "mu_kinetic": 0.62, "bite_gain": 0.65, "surface_class": "turf"},
        "bedroom_mattress": {"mu_static": 0.85, "mu_kinetic": 0.70, "bite_gain": 0.40, "surface_class": "fabric"},
    }

    VENUE_DEFAULT_STRUCTURES: Dict[str, Dict[str, str]] = {
        "apartment_living_room": {"wall": "drywall", "ceiling": "drywall"},
        "bedroom": {"wall": "drywall", "ceiling": "drywall"},
        "hallway_corridor": {"wall": "drywall", "ceiling": "drywall"},
        "shopping_mall": {"wall": "glass", "ceiling": "reinforced_steel"},
        "museum_atrium": {"wall": "brick", "ceiling": "reinforced_steel"},
        "hotel_lobby": {"wall": "glass", "ceiling": "reinforced_steel"},
        "underground_parking_garage": {"wall": "brick", "ceiling": "reinforced_steel"},
        "commercial_gym": {"wall": "brick", "ceiling": "reinforced_steel"},
        "suburban_street": {"wall": "wood_framing", "ceiling": "reinforced_steel"},
        "custom_room": {"wall": "drywall", "ceiling": "drywall"},
    }

    def resolve_venue_structures(
        self,
        venue_key: str,
        wall_override: str = "auto_from_venue",
        ceiling_override: str = "auto_from_venue",
    ) -> Dict[str, str]:
        defaults = self.VENUE_DEFAULT_STRUCTURES.get(
            venue_key, {"wall": "drywall", "ceiling": "drywall"}
        )
        wall_mat = defaults["wall"] if wall_override == "auto_from_venue" else wall_override
        ceil_mat = defaults["ceiling"] if ceiling_override == "auto_from_venue" else ceiling_override
        if wall_mat not in self.WALL_STRUCTURAL_PROFILES:
            wall_mat = "drywall"
        if ceil_mat not in self.WALL_STRUCTURAL_PROFILES:
            ceil_mat = "drywall"
        return {"wall_material": wall_mat, "ceiling_material": ceil_mat}

    def _estimate_zone_contact_area_sq_in(
        self,
        zone_name: str,
        character_height_m: float,
        shoulder_width_m: float,
        torso_depth_m: float,
    ) -> float:
        if zone_name == "head":
            area_m2 = (shoulder_width_m * 0.24) * (torso_depth_m * 0.45)
        elif zone_name == "shoulders":
            area_m2 = (character_height_m * 0.14) * (torso_depth_m * 0.65)
        elif zone_name == "back":
            area_m2 = (shoulder_width_m * 0.70) * (character_height_m * 0.24)
        else:  # knees
            area_m2 = (shoulder_width_m * 0.35) * (character_height_m * 0.10)
        return max(4.0, area_m2 * self.SQ_INCHES_PER_SQ_METER)

    def evaluate_outward_growth_resistance(
        self,
        character_tonnage: float,
        character_height_m: float,
        shoulder_width_m: float,
        torso_depth_m: float,
        indoor_collision: Dict[str, Any],
        wall_material: str = "drywall",
        ceiling_material: str = "drywall",
        growth_expansion_rate: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Compares outward muscular/skeletal expansion push against structural yield
        across every colliding anatomical zone. Returns progressive bowing, splintering,
        cracking, and realistic wedged body compression (shoulder hunch & neck bend).
        """
        weight_lbs = max(10.0, float(character_tonnage) * self.LBS_PER_SHORT_TON)
        expansion_rate = max(0.1, float(growth_expansion_rate))
        # Outward musculoskeletal bracing/expansion capacity scales with body mass and expansion drive
        base_outward_force_lbf = weight_lbs * (0.65 + 0.35 * expansion_rate)

        zone_collisions = indoor_collision.get("zone_collisions", {})
        zone_results: Dict[str, Dict[str, Any]] = {}

        max_yield_ratio = 0.0
        dominant_state = "clear"
        total_shoulder_compression_m = 0.0
        total_neck_compression_m = 0.0

        state_severity_order = {
            "clear": 0,
            "flush_contact": 1,
            "progressive_bowing": 2,
            "splintering_and_cracking": 3,
            "localized_fracture_breach": 4,
        }

        for zone_name in ("head", "shoulders", "back", "knees"):
            z_data = zone_collisions.get(zone_name, {})
            is_colliding = bool(z_data.get("is_colliding", False))
            pen_m = float(z_data.get("max_penetration_m", 0.0))

            mat_key = ceiling_material if zone_name == "head" else wall_material
            profile = self.WALL_STRUCTURAL_PROFILES.get(
                mat_key, self.WALL_STRUCTURAL_PROFILES["drywall"]
            )

            if not is_colliding or pen_m <= 0.0:
                zone_results[zone_name] = {
                    "material": mat_key,
                    "is_colliding": False,
                    "outward_force_lbf": 0.0,
                    "applied_psi": 0.0,
                    "yield_psi": profile["yield_psi"],
                    "ultimate_psi": profile["ultimate_psi"],
                    "yield_ratio": 0.0,
                    "structural_state": "clear",
                    "material_effect": "none",
                    "wall_deflection_mm": 0.0,
                    "body_compression_m": 0.0,
                }
                continue

            # Zone leverage factor (shoulders/back exert highest braced push; knees/neck lower)
            leverage = {
                "shoulders": 0.85,
                "back": 0.90,
                "head": 0.55,
                "knees": 0.60,
            }[zone_name]

            # Progressive engagement ramp as penetration demand increases
            engagement = min(1.5, 0.45 + (pen_m / max(0.05, shoulder_width_m * 0.15)))
            zone_force_lbf = base_outward_force_lbf * leverage * engagement
            contact_area_sq_in = self._estimate_zone_contact_area_sq_in(
                zone_name, character_height_m, shoulder_width_m, torso_depth_m
            )
            applied_psi = zone_force_lbf / contact_area_sq_in
            yield_psi = float(profile["yield_psi"])
            ultimate_psi = float(profile["ultimate_psi"])
            yield_ratio = applied_psi / yield_psi

            if yield_ratio < 0.35:
                state = "flush_contact"
                effect = "surface_compression_brace"
                wall_give_ratio = 0.05
            elif yield_ratio < 0.85:
                state = "progressive_bowing"
                effect = profile["bow_tag"]
                wall_give_ratio = 0.18 + 0.15 * profile["ductility"]
            elif applied_psi < ultimate_psi:
                state = "splintering_and_cracking"
                effect = profile["crack_tag"]
                wall_give_ratio = 0.38 + 0.18 * profile["ductility"]
            else:
                state = "localized_fracture_breach"
                effect = profile["breach_tag"]
                # Localized fracture relieves part of the pinch, never an explosive house wipeout
                wall_give_ratio = 0.68

            # Prevent ghost-clipping: any unyielded overlap compresses the character's posture
            effective_wall_deflection_m = pen_m * min(0.85, wall_give_ratio)
            body_compression_m = max(0.0, pen_m - effective_wall_deflection_m)

            if zone_name == "shoulders":
                total_shoulder_compression_m += body_compression_m
            elif zone_name == "head":
                total_neck_compression_m += body_compression_m

            max_yield_ratio = max(max_yield_ratio, yield_ratio)
            if state_severity_order[state] > state_severity_order[dominant_state]:
                dominant_state = state

            zone_results[zone_name] = {
                "material": mat_key,
                "is_colliding": True,
                "outward_force_lbf": round(zone_force_lbf, 2),
                "contact_area_sq_in": round(contact_area_sq_in, 2),
                "applied_psi": round(applied_psi, 2),
                "yield_psi": yield_psi,
                "ultimate_psi": ultimate_psi,
                "yield_ratio": round(yield_ratio, 4),
                "structural_state": state,
                "material_effect": effect,
                "wall_deflection_mm": round(effective_wall_deflection_m * 1000.0, 2),
                "body_compression_m": round(body_compression_m, 4),
            }

        # Convert body compression into anatomical posture deformation metrics
        neck_length_m = max(0.08, character_height_m * 0.055)
        neck_bend_ratio = min(1.0, total_neck_compression_m / neck_length_m)
        neck_bend_deg = round(math.degrees(math.asin(min(0.95, neck_bend_ratio))), 2) if total_neck_compression_m > 0 else 0.0

        shoulder_ratio = min(0.35, total_shoulder_compression_m / max(0.2, shoulder_width_m))
        shoulder_hunch_deg = round(shoulder_ratio * 75.0, 2)

        is_wedged = (total_shoulder_compression_m > 0.005) or (total_neck_compression_m > 0.005)

        return {
            "wall_material": wall_material,
            "ceiling_material": ceiling_material,
            "growth_expansion_rate": round(expansion_rate, 3),
            "dominant_structural_state": dominant_state,
            "peak_yield_ratio": round(max_yield_ratio, 4),
            "ghost_clipping_prevented": True,
            "body_compression": {
                "is_wedged": is_wedged,
                "shoulder_inward_compression_m": round(total_shoulder_compression_m, 4),
                "shoulder_hunch_deg": shoulder_hunch_deg,
                "neck_vertical_compression_m": round(total_neck_compression_m, 4),
                "neck_bend_deg": neck_bend_deg,
                "posture_mode": (
                    "wedged_hunched_and_neck_bent"
                    if total_shoulder_compression_m > 0.005 and total_neck_compression_m > 0.005
                    else "wedged_neck_bent"
                    if total_neck_compression_m > 0.005
                    else "wedged_shoulder_hunch"
                    if total_shoulder_compression_m > 0.005
                    else "uncompressed_stance"
                ),
            },
            "zone_resistance": zone_results,
        }

    def evaluate_ground_traction(
        self,
        character_tonnage: float,
        floor_material: str,
        footprint_imprints: Dict[str, Any],
        dynamic_stride_multiplier: float = 1.35,
        stride_shear_ratio: float = 0.32,
    ) -> Dict[str, Any]:
        """
        Calculates static/kinetic foot-to-floor friction coefficients and mechanical
        imprint bite so heavy steps lock, grip, and fracture rather than sliding.
        """
        mat_key = str(floor_material).strip().lower()
        profile = self.FLOOR_FRICTION_PROFILES.get(
            mat_key, {"mu_static": 0.72, "mu_kinetic": 0.55, "bite_gain": 0.45, "surface_class": "generic"}
        )

        weight_lbs = max(10.0, float(character_tonnage) * self.LBS_PER_SHORT_TON)
        normal_force_lbf = weight_lbs * max(1.0, float(dynamic_stride_multiplier))

        imprint_depth_mm = float(footprint_imprints.get("imprint_depth_mm", 0.0))
        surface_fractured = bool(footprint_imprints.get("surface_fractured", False))
        overload_ratio = float(footprint_imprints.get("structural_overload_ratio", 0.0))

        base_mu_s = float(profile["mu_static"])
        base_mu_k = float(profile["mu_kinetic"])
        bite_gain = float(profile["bite_gain"])

        # Mechanical bite bonus: sunken footprints & fractured slab edges key into the sole/toes
        depth_bite = min(0.75, math.log1p(max(0.0, imprint_depth_mm)) * 0.16 * bite_gain)
        fracture_key_bonus = 0.28 * bite_gain if surface_fractured else 0.0
        mechanical_bite_bonus = depth_bite + fracture_key_bonus

        effective_mu_s = base_mu_s + mechanical_bite_bonus
        effective_mu_k = base_mu_k + (mechanical_bite_bonus * 0.75)

        max_static_grip_lbf = normal_force_lbf * effective_mu_s
        horizontal_push_lbf = normal_force_lbf * max(0.01, float(stride_shear_ratio))
        traction_safety_factor = max_static_grip_lbf / max(1e-3, horizontal_push_lbf)

        is_gripping = traction_safety_factor >= 1.0
        if surface_fractured and is_gripping:
            traction_state = "locked_fracture_bite_anchor"
        elif imprint_depth_mm > 1.0 and is_gripping:
            traction_state = "imprint_keyed_high_grip"
        elif is_gripping:
            traction_state = "static_surface_grip"
        else:
            traction_state = "micro_slip_into_edge_catch"

        # Shear spalling occurs when horizontal foot push tears cracked slab rims
        shear_fracture_spalling = surface_fractured and (overload_ratio >= 1.1 or horizontal_push_lbf > 1500.0)
        slip_risk_index = round(max(0.0, min(1.0, 1.0 - min(1.0, traction_safety_factor * 0.55))), 4)

        return {
            "floor_material": mat_key,
            "surface_class": profile["surface_class"],
            "base_mu_static": base_mu_s,
            "base_mu_kinetic": base_mu_k,
            "mechanical_bite_bonus": round(mechanical_bite_bonus, 4),
            "effective_mu_static": round(effective_mu_s, 4),
            "effective_mu_kinetic": round(effective_mu_k, 4),
            "normal_force_lbf": round(normal_force_lbf, 2),
            "horizontal_push_lbf": round(horizontal_push_lbf, 2),
            "max_static_grip_lbf": round(max_static_grip_lbf, 2),
            "traction_safety_factor": round(traction_safety_factor, 4),
            "foot_anchored": is_gripping,
            "traction_state": traction_state,
            "shear_fracture_spalling": shear_fracture_spalling,
            "slip_risk_index": slip_risk_index,
        }

    def solve(
        self,
        character_tonnage: float,
        character_height_m: float,
        shoulder_width_m: float,
        torso_depth_m: float,
        venue_key: str,
        floor_material: str,
        indoor_collision: Dict[str, Any],
        footprint_imprints: Dict[str, Any],
        wall_material_override: str = "auto_from_venue",
        ceiling_material_override: str = "auto_from_venue",
        growth_expansion_rate: float = 1.0,
        dynamic_stride_multiplier: float = 1.35,
        stride_shear_ratio: float = 0.32,
    ) -> Dict[str, Any]:
        structures = self.resolve_venue_structures(
            venue_key=venue_key,
            wall_override=wall_material_override,
            ceiling_override=ceiling_material_override,
        )
        outward_resistance = self.evaluate_outward_growth_resistance(
            character_tonnage=character_tonnage,
            character_height_m=character_height_m,
            shoulder_width_m=shoulder_width_m,
            torso_depth_m=torso_depth_m,
            indoor_collision=indoor_collision,
            wall_material=structures["wall_material"],
            ceiling_material=structures["ceiling_material"],
            growth_expansion_rate=growth_expansion_rate,
        )
        ground_traction = self.evaluate_ground_traction(
            character_tonnage=character_tonnage,
            floor_material=floor_material,
            footprint_imprints=footprint_imprints,
            dynamic_stride_multiplier=dynamic_stride_multiplier,
            stride_shear_ratio=stride_shear_ratio,
        )
        return {
            "outward_growth_vs_structure": outward_resistance,
            "ground_friction_and_traction": ground_traction,
        }