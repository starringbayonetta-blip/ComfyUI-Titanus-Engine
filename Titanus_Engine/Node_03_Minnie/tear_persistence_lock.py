# FILENAME: tear_persistence_lock.py

from copy import deepcopy
from typing import Dict, List, Optional, Tuple


TEAR_STAGE_ORDER: Dict[str, int] = {
    "INTACT": 0,
    "STRAINED": 1,
    "FRAYED": 2,
    "TORN": 3,
    "SHREDDED": 4,
    "DETACHED": 5,
}

ORDER_TO_STAGE: Dict[int, str] = {v: k for k, v in TEAR_STAGE_ORDER.items()}

PERMANENT_FAILURE_TAGS = {
    "SHOE_EXPLOSION",
    "LACE_SNAP",
    "STRAP_POST_BLOWOUT",
    "METAL_SNAP",
}


class TearPersistenceLock:
    """
    Enforces the Static-Material Law (clothing mesh never scales up with character growth)
    and maintains a permanent, monotonic frame-by-frame tear state ledger so ripped
    garments or burst accessories never auto-heal in later frames.
    """

    def __init__(self):
        # Structure: {sequence_id: {"garments": {...}, "frames": {...}, "last_frame": int}}
        self._ledger: Dict[str, Dict] = {}

    def enforce_static_material_law(
        self,
        base_dimensions: Dict[str, float],
        current_body_dimensions: Dict[str, float],
        enforce_law: bool = True,
    ) -> Dict:
        """
        Locks garment asset scale to (1.0, 1.0, 1.0) regardless of Lucy's body growth.
        Computes physical overflow deltas that must manifest as tension/tearing.
        """
        overflow_ratios: Dict[str, float] = {}
        overflow_deltas: Dict[str, float] = {}

        for axis, base_val in base_dimensions.items():
            curr_val = float(current_body_dimensions.get(axis, base_val))
            if base_val > 0:
                overflow_ratios[axis] = round(curr_val / base_val, 6)
                overflow_deltas[axis] = round(max(0.0, curr_val - base_val), 4)
            else:
                overflow_ratios[axis] = 1.0
                overflow_deltas[axis] = 0.0

        return {
            "static_material_law_enforced": bool(enforce_law),
            "clothing_mesh_scale": {"x": 1.0, "y": 1.0, "z": 1.0} if enforce_law else {
                "x": max(overflow_ratios.values(), default=1.0),
                "y": max(overflow_ratios.values(), default=1.0),
                "z": max(overflow_ratios.values(), default=1.0),
            },
            "scale_inheritance_blocked": bool(enforce_law),
            "body_overflow_ratios": overflow_ratios,
            "body_overflow_deltas": overflow_deltas,
        }

    def _ensure_sequence(self, sequence_id: str) -> Dict:
        seq_key = (sequence_id or "default_sequence").strip()
        if seq_key not in self._ledger:
            self._ledger[seq_key] = {
                "garments": {},
                "frames": {},
                "last_frame": -1,
            }
        return self._ledger[seq_key]

    @staticmethod
    def _classify_candidate_stage(tension_result: Dict) -> int:
        status = tension_result.get("status", "STABLE")
        utilization = float(tension_result.get("utilization", 0.0))
        visual_tag = tension_result.get("visual_tag", "NONE")

        if status == "STABLE":
            return TEAR_STAGE_ORDER["INTACT"]
        if status == "WARNING":
            return TEAR_STAGE_ORDER["FRAYED"] if utilization >= 0.90 else TEAR_STAGE_ORDER["STRAINED"]

        # status == "FAILED"
        if visual_tag in PERMANENT_FAILURE_TAGS or utilization >= 2.0:
            return TEAR_STAGE_ORDER["DETACHED"]
        if utilization >= 1.35:
            return TEAR_STAGE_ORDER["SHREDDED"]
        return TEAR_STAGE_ORDER["TORN"]

    def commit_frame_state(
        self,
        sequence_id: str,
        frame_index: int,
        garment_key: str,
        tension_result: Dict,
    ) -> Dict:
        """
        Applies monotonic damage locking for the given garment at frame_index.
        Once torn/shredded/detached, the garment can never revert to an undamaged state.
        """
        seq = self._ensure_sequence(sequence_id)
        frame_idx = max(0, int(frame_index))
        g_key = garment_key.strip().lower()

        garment_rec = seq["garments"].setdefault(
            g_key,
            {
                "garment_key": g_key,
                "locked_stage_rank": 0,
                "locked_stage": "INTACT",
                "is_permanently_torn": False,
                "first_tear_frame": None,
                "peak_strain": 0.0,
                "peak_stress_mpa": 0.0,
                "peak_utilization": 0.0,
                "locked_failure_tags": [],
                "last_updated_frame": -1,
            },
        )

        candidate_rank = self._classify_candidate_stage(tension_result)
        prev_rank = garment_rec["locked_stage_rank"]

        # Monotonic lock: irreversible once damaged beyond FRAYED (>= TORN) or even STRAINED
        # Prevent healing: never allow rank to drop below previous locked rank
        if prev_rank >= TEAR_STAGE_ORDER["TORN"]:
            locked_rank = max(prev_rank, candidate_rank)
            auto_heal_blocked = candidate_rank < prev_rank
        else:
            # Elastic recovery only permitted prior to irreversible fiber rupture;
            # once ruptured (>= TORN), damage is permanently locked.
            locked_rank = max(prev_rank, candidate_rank) if frame_idx >= garment_rec["last_updated_frame"] else prev_rank
            auto_heal_blocked = candidate_rank < prev_rank and prev_rank >= TEAR_STAGE_ORDER["TORN"]

        locked_stage = ORDER_TO_STAGE[locked_rank]
        garment_rec["locked_stage_rank"] = locked_rank
        garment_rec["locked_stage"] = locked_stage
        garment_rec["last_updated_frame"] = max(garment_rec["last_updated_frame"], frame_idx)

        if locked_rank >= TEAR_STAGE_ORDER["TORN"]:
            garment_rec["is_permanently_torn"] = True
            if garment_rec["first_tear_frame"] is None:
                garment_rec["first_tear_frame"] = frame_idx

        garment_rec["peak_strain"] = round(
            max(garment_rec["peak_strain"], float(tension_result.get("strain_ratio", 0.0))), 6
        )
        garment_rec["peak_stress_mpa"] = round(
            max(garment_rec["peak_stress_mpa"], float(tension_result.get("tensile_stress_mpa", 0.0))), 4
        )
        garment_rec["peak_utilization"] = round(
            max(garment_rec["peak_utilization"], float(tension_result.get("utilization", 0.0))), 6
        )

        visual_tag = tension_result.get("visual_tag", "NONE")
        if visual_tag and visual_tag != "NONE":
            if locked_rank >= TEAR_STAGE_ORDER["TORN"] or tension_result.get("status") == "FAILED":
                if visual_tag not in garment_rec["locked_failure_tags"]:
                    garment_rec["locked_failure_tags"].append(visual_tag)

        # Effective status reflects permanent lock even if instantaneous strain dips
        effective_status = tension_result.get("status", "STABLE")
        if garment_rec["is_permanently_torn"]:
            effective_status = "FAILED"

        frame_bucket = seq["frames"].setdefault(frame_idx, {})
        record_snapshot = {
            "garment_key": g_key,
            "frame_index": frame_idx,
            "instantaneous_status": tension_result.get("status", "STABLE"),
            "effective_status": effective_status,
            "locked_stage": locked_stage,
            "locked_stage_rank": locked_rank,
            "is_permanently_torn": garment_rec["is_permanently_torn"],
            "first_tear_frame": garment_rec["first_tear_frame"],
            "auto_heal_blocked": auto_heal_blocked,
            "locked_failure_tags": list(garment_rec["locked_failure_tags"]),
            "active_visual_tag": (
                garment_rec["locked_failure_tags"][-1]
                if garment_rec["is_permanently_torn"] and garment_rec["locked_failure_tags"]
                else visual_tag
            ),
            "peak_strain": garment_rec["peak_strain"],
            "peak_stress_mpa": garment_rec["peak_stress_mpa"],
        }
        frame_bucket[g_key] = record_snapshot
        seq["last_frame"] = max(seq["last_frame"], frame_idx)

        return deepcopy(record_snapshot)

    def get_sequence_ledger(self, sequence_id: str) -> Dict:
        seq = self._ensure_sequence(sequence_id)
        return deepcopy(seq)

    def reset_sequence(self, sequence_id: Optional[str] = None) -> None:
        if sequence_id is None:
            self._ledger.clear()
        else:
            self._ledger.pop(sequence_id.strip(), None)