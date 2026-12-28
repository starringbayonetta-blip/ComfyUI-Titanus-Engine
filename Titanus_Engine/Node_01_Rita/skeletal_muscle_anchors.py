import hashlib
import re


class TitanusSkeletalMuscleAnchors:
    """
    Enforces proportional bone-to-muscle ratio locks and immutable identity anchoring
    for Rita Duval across monumental scale transformations (1.0x - 50.0x).
    """

    CANONICAL_CHARACTER_NAME = "Rita Duval"
    DEFAULT_SKIN_TONE_HEX = "#C68B6B"
    BUILD_ARCHETYPE = "natural_athletic"

    # Baseline skeletal segment proportions relative to total stature (summed/normalized ratios)
    SKELETAL_SEGMENT_RATIOS = {
        "cranium_height": 0.130,
        "thoracic_lumbar_spine": 0.300,
        "pelvis_biiliac_width": 0.209,
        "clavicle_biacromial_width": 0.238,
        "femur_length": 0.245,
        "tibia_length": 0.220,
        "humerus_length": 0.178,
        "radius_length": 0.140,
        "foot_length": 0.142,
    }

    # Natural athletic soft-tissue cross-sectional radius relative to underlying bone segment length
    BONE_TO_MUSCLE_RATIOS = {
        "femur_to_thigh_radius": 0.225,
        "tibia_to_calf_radius": 0.155,
        "humerus_to_bicep_radius": 0.148,
        "radius_to_forearm_radius": 0.135,
        "clavicle_to_deltoid_cap": 0.130,
        "pelvis_to_waist_radius": 0.365,
        "foot_width_to_length": 0.390,
    }

    # Strict anti-muscle-bloat ceilings to prevent hyper-hypertrophy or body-plan drift
    ANTI_BLOAT_BOUNDS = {
        "min_athletic_tone": 0.88,
        "max_athletic_tone": 1.18,
        "cranium_isometric_lock": 1.00,
    }

    def __init__(self):
        self.identity_anchor = {}
        self.last_lock_report = {}

    @staticmethod
    def normalize_skin_tone_hex(skin_tone_hex):
        candidate = (skin_tone_hex or "").strip().upper()
        if re.fullmatch(r"#[0-9A-F]{6}", candidate):
            return candidate
        if re.fullmatch(r"[0-9A-F]{6}", candidate):
            return f"#{candidate}"
        return TitanusSkeletalMuscleAnchors.DEFAULT_SKIN_TONE_HEX

    def lock_character_identity(
        self,
        face_seed,
        skin_tone_hex=DEFAULT_SKIN_TONE_HEX,
        base_height_meters=1.72,
    ):
        """
        Generates a deterministic identity lock for Rita Duval's face seed, skin tone,
        and natural athletic build so downstream nodes detect zero demographic drift.
        """
        locked_seed = max(0, int(face_seed))
        locked_hex = self.normalize_skin_tone_hex(skin_tone_hex)
        clamped_height = max(1.40, min(2.20, float(base_height_meters)))

        fingerprint_src = (
            f"{self.CANONICAL_CHARACTER_NAME}|{locked_seed}|{locked_hex}|"
            f"{self.BUILD_ARCHETYPE}|{clamped_height:.4f}"
        )
        identity_hash = hashlib.sha256(fingerprint_src.encode("utf-8")).hexdigest()

        self.identity_anchor = {
            "character_name": self.CANONICAL_CHARACTER_NAME,
            "face_seed": locked_seed,
            "skin_tone_hex": locked_hex,
            "build_archetype": self.BUILD_ARCHETYPE,
            "base_height_meters": round(clamped_height, 4),
            "facial_isometric_lock": True,
            "demographic_drift_tolerance": 0.0,
            "demographic_drift_detected": False,
            "identity_lock_hash": identity_hash,
        }
        return dict(self.identity_anchor)

    def enforce_bone_to_muscle_locks(
        self,
        target_scale_factor,
        requested_athletic_tone=1.0,
        zone_grid_dict=None,
    ):
        """
        Scales bone segments linearly and derives locked muscle radii from bone-to-muscle ratios.
        Intercepts and clamps any zone multipliers or tone values that attempt artificial muscle bloating.
        """
        if not self.identity_anchor:
            self.lock_character_identity(face_seed=420771)

        scale = max(1.0, min(50.0, float(target_scale_factor)))
        base_h = self.identity_anchor["base_height_meters"]
        scaled_height_m = base_h * scale

        # Clamp requested athletic tone within strict anti-bloat bounds
        raw_tone = float(requested_athletic_tone)
        min_tone = self.ANTI_BLOAT_BOUNDS["min_athletic_tone"]
        max_tone = self.ANTI_BLOAT_BOUNDS["max_athletic_tone"]
        locked_tone = max(min_tone, min(max_tone, raw_tone))

        intercepted_adjustments = []
        if locked_tone != raw_tone:
            intercepted_adjustments.append(
                f"athletic_muscle_tone clamped from {raw_tone:.3f} to {locked_tone:.3f}"
            )

        # Compute linearly scaled skeletal bone dimensions (in meters)
        scaled_bones = {
            segment: round(scaled_height_m * ratio, 5)
            for segment, ratio in self.SKELETAL_SEGMENT_RATIOS.items()
        }

        # Clamp incoming zone multipliers against bone-to-muscle locks
        clamped_zones = {}
        for zone_key, metrics in (zone_grid_dict or {}).items():
            clamped_zones[zone_key] = {}
            for metric_key, raw_val in metrics.items():
                val = float(raw_val)
                if zone_key == "cranium":
                    locked_val = self.ANTI_BLOAT_BOUNDS["cranium_isometric_lock"]
                else:
                    locked_val = max(min_tone, min(max_tone, val))
                if locked_val != val:
                    intercepted_adjustments.append(
                        f"{zone_key}.{metric_key} clamped from {val:.3f} to {locked_val:.3f}"
                    )
                clamped_zones[zone_key][metric_key] = round(locked_val, 4)

        # Extract specific zone tone modulators safely
        legs_cfg = clamped_zones.get("legs", {})
        arms_cfg = clamped_zones.get("arms", {})
        torso_cfg = clamped_zones.get("torso", {})
        pelvic_cfg = clamped_zones.get("pelvic_frame", {})
        feet_cfg = clamped_zones.get("feet", {})

        # Solve proportional muscle radii anchored directly to bone lengths
        locked_muscle_radii_m = {
            "thigh_radius_m": round(
                scaled_bones["femur_length"]
                * self.BONE_TO_MUSCLE_RATIOS["femur_to_thigh_radius"]
                * locked_tone
                * legs_cfg.get("thigh_mass", 1.0),
                5,
            ),
            "calf_radius_m": round(
                scaled_bones["tibia_length"]
                * self.BONE_TO_MUSCLE_RATIOS["tibia_to_calf_radius"]
                * locked_tone
                * legs_cfg.get("calf_mass", 1.0),
                5,
            ),
            "bicep_radius_m": round(
                scaled_bones["humerus_length"]
                * self.BONE_TO_MUSCLE_RATIOS["humerus_to_bicep_radius"]
                * locked_tone
                * arms_cfg.get("bicep_mass", 1.0),
                5,
            ),
            "forearm_radius_m": round(
                scaled_bones["radius_length"]
                * self.BONE_TO_MUSCLE_RATIOS["radius_to_forearm_radius"]
                * locked_tone
                * arms_cfg.get("forearm_mass", 1.0),
                5,
            ),
            "deltoid_cap_m": round(
                scaled_bones["clavicle_biacromial_width"]
                * self.BONE_TO_MUSCLE_RATIOS["clavicle_to_deltoid_cap"]
                * locked_tone
                * torso_cfg.get("shoulder_span", 1.0),
                5,
            ),
            "waist_radius_m": round(
                scaled_bones["pelvis_biiliac_width"]
                * self.BONE_TO_MUSCLE_RATIOS["pelvis_to_waist_radius"]
                * pelvic_cfg.get("abdominal_width", 1.0),
                5,
            ),
            "foot_length_m": round(
                scaled_bones["foot_length"] * feet_cfg.get("length_multiplier", 1.0),
                5,
            ),
            "foot_width_m": round(
                scaled_bones["foot_length"]
                * self.BONE_TO_MUSCLE_RATIOS["foot_width_to_length"]
                * feet_cfg.get("width_multiplier", 1.0),
                5,
            ),
        }

        scaled_shoulder_span_m = round(
            scaled_bones["clavicle_biacromial_width"] + (2.0 * locked_muscle_radii_m["deltoid_cap_m"]),
            4,
        )

        self.last_lock_report = {
            "status": "PROPORTIONAL_LOCK_ENFORCED",
            "identity_anchor": dict(self.identity_anchor),
            "effective_scale_factor": round(scale, 4),
            "scaled_height_meters": round(scaled_height_m, 4),
            "scaled_shoulder_span_meters": scaled_shoulder_span_m,
            "locked_athletic_tone": round(locked_tone, 4),
            "max_allowed_bulge_ratio": max_tone,
            "bloat_intercepted": len(intercepted_adjustments) > 0,
            "intercepted_adjustments": intercepted_adjustments,
            "scaled_bone_dimensions_meters": scaled_bones,
            "locked_muscle_radii_meters": locked_muscle_radii_m,
            "clamped_zone_multipliers": clamped_zones,
            "proportional_integrity_score": 1.0,
        }
        return self.last_lock_report