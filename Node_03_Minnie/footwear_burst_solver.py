# FILENAME: footwear_burst_solver.py

import math
from typing import Dict, List, Optional

try:
    from .fabric_library import FabricLibraryDatabase
    from .apparel_tension import ApparelTensionEngine
    from .tear_persistence_lock import TearPersistenceLock
except ImportError:
    from fabric_library import FabricLibraryDatabase
    from apparel_tension import ApparelTensionEngine
    from tear_persistence_lock import TearPersistenceLock


class FootwearBurstSolver:
    """
    Calculates coupled tensile snap thresholds for shoes, laces, and socks
    splitting open and bursting off as foot length and width expand.
    """

    def __init__(
        self,
        fabric_db: Optional[FabricLibraryDatabase] = None,
        tension_engine: Optional[ApparelTensionEngine] = None,
        persistence_lock: Optional[TearPersistenceLock] = None,
    ):
        self.fabric_db = fabric_db if fabric_db is not None else FabricLibraryDatabase()
        self.tension_engine = tension_engine if tension_engine is not None else ApparelTensionEngine(self.fabric_db)
        self.persistence_lock = persistence_lock if persistence_lock is not None else TearPersistenceLock()

    @staticmethod
    def _approx_foot_girth(length_cm: float, width_cm: float) -> float:
        """
        Approximates instep/forefoot bounding perimeter using semi-axes ellipse approximation.
        """
        a = max(0.1, length_cm * 0.5)
        b = max(0.1, width_cm * 0.5)
        return math.pi * (3.0 * (a + b) - math.sqrt(max(1e-6, (3.0 * a + b) * (a + 3.0 * b))))

    def solve_footwear_burst(
        self,
        sequence_id: str,
        frame_index: int,
        base_foot_length: float,
        base_foot_width: float,
        current_foot_length: float,
        current_foot_width: float,
        shoe_key: str = "sneakers",
        sock_key: str = "socks",
        lace_key: str = "shoe_laces",
        has_laces: bool = True,
        sensitivity: float = 1.0,
    ) -> Dict:
        """
        Evaluates layered tensile failure across socks -> laces -> shoe upper/sole.
        Locks all burst/snap states into TearPersistenceLock.
        """
        base_l = max(1.0, float(base_foot_length))
        base_w = max(0.5, float(base_foot_width))
        curr_l = max(0.1, float(current_foot_length))
        curr_w = max(0.1, float(current_foot_width))

        length_strain = max(0.0, (curr_l - base_l) / base_l)
        width_strain = max(0.0, (curr_w - base_w) / base_w)
        base_girth = self._approx_foot_girth(base_l, base_w)
        curr_girth = self._approx_foot_girth(curr_l, curr_w)
        girth_strain = max(0.0, (curr_girth - base_girth) / base_girth)
        area_expansion = (curr_l * curr_w) / (base_l * base_w)

        active_tags: List[str] = []

        # 1. Evaluate Socks (high knit elasticity, sheer factor, eventual toe/heel burst)
        sock_tension = self.tension_engine.calculate_biaxial_strain(
            base_dims=(base_l, base_w),
            current_dims=(curr_l, curr_w),
            garment_key=sock_key,
            axis_weights=(0.45, 0.55),
            sensitivity=sensitivity,
        )
        sock_lock = self.persistence_lock.commit_frame_state(
            sequence_id=sequence_id,
            frame_index=frame_index,
            garment_key=f"footwear::{sock_key}",
            tension_result=sock_tension,
        )
        knit_sheer_factor = round(min(1.0, sock_tension["utilization"] * 0.85), 4)
        if sock_lock["active_visual_tag"] != "NONE":
            active_tags.append(sock_lock["active_visual_tag"])

        if (shoe_key or "").strip().lower() == "barefoot":
            return {
                "footwear_mode": "barefoot",
                "foot_metrics": {
                    "base_length_cm": round(base_l, 2),
                    "base_width_cm": round(base_w, 2),
                    "current_length_cm": round(curr_l, 2),
                    "current_width_cm": round(curr_w, 2),
                    "length_strain": round(length_strain, 6),
                    "width_strain": round(width_strain, 6),
                    "girth_strain": round(girth_strain, 6),
                    "area_expansion_ratio": round(area_expansion, 4),
                },
                "socks": {
                    "tension": sock_tension,
                    "persistence": sock_lock,
                    "knit_sheer_factor": knit_sheer_factor,
                },
                "laces": {"present": False, "snapped": False, "stage": "NONE"},
                "shoes": {"present": False, "burst_stage": "BAREFOOT", "detached": False},
                "active_tags": sorted(set(active_tags)),
            }

        # 2. Evaluate Laces (transverse width + instep girth concentrates eyelet tension)
        if has_laces:
            lace_effective_curr = base_w * (1.0 + (0.75 * width_strain) + (0.45 * girth_strain))
            lace_tension = self.tension_engine.calculate_thread_strain(
                base_dimension=base_w,
                current_dimension=lace_effective_curr,
                garment_key=lace_key,
                sensitivity=sensitivity,
            )
            lace_lock = self.persistence_lock.commit_frame_state(
                sequence_id=sequence_id,
                frame_index=frame_index,
                garment_key=f"footwear::{lace_key}",
                tension_result=lace_tension,
            )
            laces_snapped = lace_lock["is_permanently_torn"]
            if lace_lock["active_visual_tag"] != "NONE":
                active_tags.append(lace_lock["active_visual_tag"])
        else:
            lace_tension = None
            lace_lock = None
            laces_snapped = False

        # 3. Evaluate Shoe Upper, Toe-Box & Sole Burst
        # Width expansion splits sidewalls/eyelet stays faster than pure axial length;
        # once laces snap, vamp loses retention and accelerates full shoe explosion.
        lace_loss_multiplier = 1.18 if laces_snapped else 1.0
        shoe_tension = self.tension_engine.calculate_biaxial_strain(
            base_dims=(base_l, base_w),
            current_dims=(curr_l, curr_w),
            garment_key=shoe_key,
            axis_weights=(0.40, 0.60),
            sensitivity=sensitivity * lace_loss_multiplier,
        )
        shoe_lock = self.persistence_lock.commit_frame_state(
            sequence_id=sequence_id,
            frame_index=frame_index,
            garment_key=f"footwear::{shoe_key}",
            tension_result=shoe_tension,
        )

        if shoe_lock["active_visual_tag"] != "NONE":
            active_tags.append(shoe_lock["active_visual_tag"])

        # Determine granular burst stage and physics impulse hint for Node 4 (Mina Wong)
        shoe_util = shoe_tension["utilization"]
        if shoe_lock["locked_stage"] == "DETACHED" or shoe_util >= 1.35:
            burst_stage = "SHOE_EXPLOSION_DETACHED"
            shoe_detached = True
        elif shoe_lock["is_permanently_torn"]:
            burst_stage = "SHOE_SPLIT_OPEN"
            shoe_detached = False
        elif laces_snapped:
            burst_stage = "LACES_SNAPPED_VAMP_OPEN"
            shoe_detached = False
        elif shoe_tension["status"] == "WARNING":
            burst_stage = "BULGING_SEAMS_STRAINED"
            shoe_detached = False
        else:
            burst_stage = "INTACT"
            shoe_detached = False

        # Estimated radial burst impulse (Newtons proxy) for downstream physics/debris
        burst_impulse_n = round(
            max(0.0, shoe_tension["tensile_stress_mpa"] * (curr_w * curr_l * 0.15))
            if shoe_lock["is_permanently_torn"]
            else 0.0,
            2,
        )

        return {
            "footwear_mode": shoe_key,
            "foot_metrics": {
                "base_length_cm": round(base_l, 2),
                "base_width_cm": round(base_w, 2),
                "current_length_cm": round(curr_l, 2),
                "current_width_cm": round(curr_w, 2),
                "length_strain": round(length_strain, 6),
                "width_strain": round(width_strain, 6),
                "girth_strain": round(girth_strain, 6),
                "area_expansion_ratio": round(area_expansion, 4),
            },
            "socks": {
                "tension": sock_tension,
                "persistence": sock_lock,
                "knit_sheer_factor": knit_sheer_factor,
            },
            "laces": {
                "present": has_laces,
                "snapped": laces_snapped,
                "tension": lace_tension,
                "persistence": lace_lock,
            },
            "shoes": {
                "present": True,
                "burst_stage": burst_stage,
                "detached": shoe_detached,
                "tension": shoe_tension,
                "persistence": shoe_lock,
                "burst_impulse_n": burst_impulse_n,
                "ejection_vector_hint": {
                    "lateral_spread": round(width_strain, 4),
                    "forward_toe_thrust": round(length_strain, 4),
                    "vertical_lift": round(0.35 * girth_strain, 4),
                } if shoe_detached else {"lateral_spread": 0.0, "forward_toe_thrust": 0.0, "vertical_lift": 0.0},
            },
            "active_tags": sorted(set(active_tags)),
        }