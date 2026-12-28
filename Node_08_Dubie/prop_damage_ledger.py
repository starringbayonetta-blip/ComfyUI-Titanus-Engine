# FILENAME: prop_damage_ledger.py
"""
Titanus Engine — Node 8 ('Dubie Love')
Module: prop_damage_ledger.py

Maintains a persistent, strictly monotonic frame-by-frame damage registry per
room prop and architectural surface (chairs, tables, bedframes, drywall,
ceilings, concrete floor imprints, shattered glass). Damage states progress
one-way along: intact -> bowed -> cracked -> splintered -> crushed_flat.
"""

from __future__ import annotations

import copy
import json
import math
import threading
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

DAMAGE_STATES: Tuple[str, ...] = (
    "intact",
    "bowed",
    "cracked",
    "splintered",
    "crushed_flat",
)

STATE_TO_INDEX: Dict[str, int] = {state: idx for idx, state in enumerate(DAMAGE_STATES)}

# Upper bound on structural integrity for each monotonic damage state.
STATE_INTEGRITY_CEILING: Dict[int, float] = {
    0: 1.00,  # intact
    1: 0.78,  # bowed
    2: 0.52,  # cracked
    3: 0.25,  # splintered
    4: 0.00,  # crushed_flat
}

SUPPORTED_CATEGORIES: Tuple[str, ...] = (
    "chairs",
    "tables",
    "bedframes",
    "drywall",
    "ceilings",
    "concrete_floor_imprints",
    "shattered_glass",
)


@dataclass(frozen=True)
class MaterialDamageProfile:
    """Thresholds (kN) and cumulative stress scaling per prop/surface category."""

    category: str
    default_material: str
    bowed_threshold_kn: float
    cracked_threshold_kn: float
    splintered_threshold_kn: float
    crushed_threshold_kn: float
    stress_scale: float
    brittle_skip_bow: bool = False


CATEGORY_PROFILES: Dict[str, MaterialDamageProfile] = {
    "chairs": MaterialDamageProfile(
        category="chairs",
        default_material="hardwood_frame",
        bowed_threshold_kn=1.2,
        cracked_threshold_kn=2.8,
        splintered_threshold_kn=5.0,
        crushed_threshold_kn=8.5,
        stress_scale=1.15,
        brittle_skip_bow=False,
    ),
    "tables": MaterialDamageProfile(
        category="tables",
        default_material="oak_and_steel",
        bowed_threshold_kn=2.0,
        cracked_threshold_kn=4.5,
        splintered_threshold_kn=8.0,
        crushed_threshold_kn=13.0,
        stress_scale=1.00,
        brittle_skip_bow=False,
    ),
    "bedframes": MaterialDamageProfile(
        category="bedframes",
        default_material="timber_slats_and_rails",
        bowed_threshold_kn=2.5,
        cracked_threshold_kn=5.5,
        splintered_threshold_kn=9.5,
        crushed_threshold_kn=15.0,
        stress_scale=0.95,
        brittle_skip_bow=False,
    ),
    "drywall": MaterialDamageProfile(
        category="drywall",
        default_material="gypsum_plasterboard",
        bowed_threshold_kn=1.0,
        cracked_threshold_kn=2.4,
        splintered_threshold_kn=4.8,
        crushed_threshold_kn=9.0,
        stress_scale=1.20,
        brittle_skip_bow=False,
    ),
    "ceilings": MaterialDamageProfile(
        category="ceilings",
        default_material="lath_and_drywall_joists",
        bowed_threshold_kn=2.2,
        cracked_threshold_kn=4.8,
        splintered_threshold_kn=8.8,
        crushed_threshold_kn=14.5,
        stress_scale=0.90,
        brittle_skip_bow=False,
    ),
    "concrete_floor_imprints": MaterialDamageProfile(
        category="concrete_floor_imprints",
        default_material="poured_concrete_slab",
        bowed_threshold_kn=4.0,
        cracked_threshold_kn=7.5,
        splintered_threshold_kn=14.0,
        crushed_threshold_kn=24.0,
        stress_scale=0.80,
        brittle_skip_bow=True,
    ),
    "shattered_glass": MaterialDamageProfile(
        category="shattered_glass",
        default_material="tempered_pane_glass",
        bowed_threshold_kn=0.4,
        cracked_threshold_kn=0.8,
        splintered_threshold_kn=1.8,
        crushed_threshold_kn=3.8,
        stress_scale=1.60,
        brittle_skip_bow=True,
    ),
}


def normalize_category(raw_category: str) -> str:
    """Maps singular/aliased prop categories onto canonical ledger categories."""
    cleaned = (raw_category or "").strip().lower().replace("-", "_").replace(" ", "_")
    alias_map = {
        "chair": "chairs",
        "chairs": "chairs",
        "stool": "chairs",
        "armchair": "chairs",
        "table": "tables",
        "tables": "tables",
        "desk": "tables",
        "bed": "bedframes",
        "bedframe": "bedframes",
        "bedframes": "bedframes",
        "wall": "drywall",
        "walls": "drywall",
        "drywall": "drywall",
        "partition": "drywall",
        "ceiling": "ceilings",
        "ceilings": "ceilings",
        "floor": "concrete_floor_imprints",
        "concrete": "concrete_floor_imprints",
        "concrete_floor": "concrete_floor_imprints",
        "floor_imprint": "concrete_floor_imprints",
        "concrete_floor_imprints": "concrete_floor_imprints",
        "glass": "shattered_glass",
        "window": "shattered_glass",
        "mirror": "shattered_glass",
        "shattered_glass": "shattered_glass",
    }
    return alias_map.get(cleaned, "chairs" if "chair" in cleaned else "tables")


@dataclass
class ImpactEvent:
    """Normalized physical collision or footstep impact event from upstream nodes."""

    frame_idx: int
    source: str = "collision"
    force_kn: float = 0.0
    impulse_ns: float = 0.0
    position_norm: Tuple[float, float, float] = (0.5, 0.5, 0.0)
    radius_norm: float = 0.10
    target_prop_id: Optional[str] = None
    category_hint: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def effective_force_kn(self) -> float:
        """Combines peak impact force and impulse energy into effective kN load."""
        impulse_equiv_kn = max(0.0, float(self.impulse_ns)) / 250.0
        return max(0.0, float(self.force_kn), impulse_equiv_kn)


@dataclass
class PropDamageRecord:
    """Persistent monotonic damage state for an individual prop or room surface."""

    prop_id: str
    label: str
    category: str
    material: str
    bbox_norm: List[float]
    elevation_z: float = 0.0
    state_index: int = 0
    state_name: str = "intact"
    integrity: float = 1.0
    cumulative_stress: float = 0.0
    peak_force_kn: float = 0.0
    imprint_depth_mm: float = 0.0
    first_damaged_frame: Optional[int] = None
    last_impact_frame: Optional[int] = None
    locked: bool = False
    impact_count: int = 0
    impact_history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PropDamageRecord":
        state_idx = max(0, min(len(DAMAGE_STATES) - 1, int(data.get("state_index", 0))))
        return cls(
            prop_id=str(data["prop_id"]),
            label=str(data.get("label", data["prop_id"])),
            category=normalize_category(str(data.get("category", "tables"))),
            material=str(data.get("material", "generic_composite")),
            bbox_norm=[float(v) for v in data.get("bbox_norm", [0.4, 0.4, 0.6, 0.6])],
            elevation_z=float(data.get("elevation_z", 0.0)),
            state_index=state_idx,
            state_name=DAMAGE_STATES[state_idx],
            integrity=float(data.get("integrity", STATE_INTEGRITY_CEILING[state_idx])),
            cumulative_stress=float(data.get("cumulative_stress", 0.0)),
            peak_force_kn=float(data.get("peak_force_kn", 0.0)),
            imprint_depth_mm=float(data.get("imprint_depth_mm", 0.0)),
            first_damaged_frame=data.get("first_damaged_frame"),
            last_impact_frame=data.get("last_impact_frame"),
            locked=bool(data.get("locked", state_idx > 0)),
            impact_count=int(data.get("impact_count", 0)),
            impact_history=list(data.get("impact_history", [])),
        )


def default_room_prop_definitions() -> List[Dict[str, Any]]:
    """Baseline architectural surfaces & furniture props for a standard Titanus room."""
    return [
        {
            "prop_id": "floor_concrete_slab_main",
            "label": "Main Concrete Floor Slab",
            "category": "concrete_floor_imprints",
            "bbox_norm": [0.0, 0.62, 1.0, 1.0],
            "elevation_z": 0.0,
        },
        {
            "prop_id": "wall_drywall_back",
            "label": "Rear Drywall Partition",
            "category": "drywall",
            "bbox_norm": [0.05, 0.12, 0.95, 0.65],
            "elevation_z": 0.45,
        },
        {
            "prop_id": "ceiling_plaster_overhead",
            "label": "Overhead Plaster Ceiling",
            "category": "ceilings",
            "bbox_norm": [0.0, 0.0, 1.0, 0.15],
            "elevation_z": 0.95,
        },
        {
            "prop_id": "window_glass_left",
            "label": "Left Window Glass Pane",
            "category": "shattered_glass",
            "bbox_norm": [0.08, 0.18, 0.28, 0.50],
            "elevation_z": 0.55,
        },
        {
            "prop_id": "chair_dining_01",
            "label": "Wooden Dining Chair",
            "category": "chairs",
            "bbox_norm": [0.24, 0.52, 0.38, 0.78],
            "elevation_z": 0.15,
        },
        {
            "prop_id": "table_center_01",
            "label": "Center Timber Table",
            "category": "tables",
            "bbox_norm": [0.39, 0.50, 0.63, 0.76],
            "elevation_z": 0.25,
        },
        {
            "prop_id": "bedframe_corner_01",
            "label": "Heavy Corner Bedframe",
            "category": "bedframes",
            "bbox_norm": [0.66, 0.48, 0.94, 0.84],
            "elevation_z": 0.20,
        },
    ]


class PropDamageLedger:
    """
    Persistent, strictly monotonic frame-by-frame prop & room damage ledger.

    Once a prop or surface moves from intact -> bowed -> cracked -> splintered ->
    crushed_flat, its state_index can NEVER decrease and its integrity can NEVER
    increase within the active scene lifecycle.
    """

    def __init__(self, scene_id: str = "titanus_room_01") -> None:
        self.scene_id: str = scene_id
        self.props: Dict[str, PropDamageRecord] = {}
        self.frame_ledger: Dict[int, Dict[str, Any]] = {}
        self.last_processed_frame: int = -1
        self.total_impacts_recorded: int = 0
        self._dynamic_imprint_counter: int = 0

    def ensure_default_room(self) -> None:
        """Populates baseline room objects/surfaces if ledger is empty."""
        if not self.props:
            self.load_layout(default_room_prop_definitions())

    def load_layout(self, prop_definitions: List[Dict[str, Any]]) -> None:
        """
        Registers new props/surfaces while preserving any already-damaged state
        on matching prop_ids (monotonic safety).
        """
        for item in prop_definitions:
            prop_id = str(item.get("prop_id") or item.get("id") or "").strip()
            if not prop_id:
                continue
            category = normalize_category(str(item.get("category", "tables")))
            profile = CATEGORY_PROFILES[category]
            bbox = item.get("bbox_norm") or item.get("bbox") or [0.4, 0.4, 0.6, 0.6]
            clamped_bbox = [max(0.0, min(1.0, float(v))) for v in bbox[:4]]
            if len(clamped_bbox) < 4:
                clamped_bbox = [0.4, 0.4, 0.6, 0.6]

            if prop_id in self.props:
                existing = self.props[prop_id]
                # Only update spatial metadata if not already locked in crushed state
                if existing.state_index < STATE_TO_INDEX["crushed_flat"]:
                    existing.bbox_norm = clamped_bbox
                    existing.elevation_z = float(item.get("elevation_z", existing.elevation_z))
                continue

            self.props[prop_id] = PropDamageRecord(
                prop_id=prop_id,
                label=str(item.get("label", prop_id)),
                category=category,
                material=str(item.get("material", profile.default_material)),
                bbox_norm=clamped_bbox,
                elevation_z=float(item.get("elevation_z", 0.15)),
            )

    def _compute_target_state(
        self,
        record: PropDamageRecord,
        effective_force_kn: float,
        new_cumulative_stress: float,
    ) -> int:
        profile = CATEGORY_PROFILES[record.category]
        # Combine instantaneous peak load with accumulated structural fatigue
        combined_load = max(effective_force_kn, new_cumulative_stress * 0.65)

        if combined_load >= profile.crushed_threshold_kn:
            computed_idx = 4  # crushed_flat
        elif combined_load >= profile.splintered_threshold_kn:
            computed_idx = 3  # splintered
        elif combined_load >= profile.cracked_threshold_kn:
            computed_idx = 2  # cracked
        elif combined_load >= profile.bowed_threshold_kn:
            computed_idx = 2 if profile.brittle_skip_bow else 1
        else:
            computed_idx = 0

        # Strictly monotonic: never downgrade existing damage state
        return max(record.state_index, computed_idx)

    def _match_props(self, event: ImpactEvent) -> List[PropDamageRecord]:
        if event.target_prop_id and event.target_prop_id in self.props:
            return [self.props[event.target_prop_id]]

        ex, ey, ez = event.position_norm
        radius = max(0.02, float(event.radius_norm))
        matches: List[Tuple[float, PropDamageRecord]] = []

        for record in self.props.values():
            if event.category_hint:
                hinted = normalize_category(event.category_hint)
                if record.category != hinted:
                    continue

            x1, y1, x2, y2 = record.bbox_norm
            cx = max(x1, min(ex, x2))
            cy = max(y1, min(ey, y2))
            planar_dist = math.hypot(ex - cx, ey - cy)

            # Vertical gate so footstep impacts on floor don't accidentally smash ceiling
            z_diff = abs(ez - record.elevation_z)
            if record.category == "ceilings" and ez < 0.70:
                continue
            if record.category == "concrete_floor_imprints" and ez > 0.35 and event.source != "footstep":
                continue

            if planar_dist <= radius and z_diff <= 0.65:
                matches.append((planar_dist, record))

        matches.sort(key=lambda pair: pair[0])
        return [rec for _, rec in matches]

    def _maybe_spawn_floor_imprint(
        self,
        event: ImpactEvent,
        sensitivity: float,
    ) -> Optional[PropDamageRecord]:
        """
        Heavy footsteps or body-slam collisions onto the floor spawn localized,
        permanent concrete_floor_imprints records at the exact impact zone.
        """
        ex, ey, ez = event.position_norm
        is_floor_hit = event.source in ("footstep", "rufus_footstep", "ground_slam") or ez <= 0.20
        effective_force = event.effective_force_kn() * sensitivity
        if not is_floor_hit or effective_force < 3.5:
            return None

        # Reuse an existing localized floor imprint if one already overlaps closely
        for rec in self.props.values():
            if rec.category != "concrete_floor_imprints" or rec.prop_id == "floor_concrete_slab_main":
                continue
            x1, y1, x2, y2 = rec.bbox_norm
            rcx, rcy = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            if math.hypot(ex - rcx, ey - rcy) <= max(0.06, event.radius_norm):
                return rec

        self._dynamic_imprint_counter += 1
        imprint_id = f"floor_imprint_{self._dynamic_imprint_counter:03d}"
        half_r = max(0.035, min(0.14, event.radius_norm * 0.85))
        bbox = [
            max(0.0, ex - half_r),
            max(0.55, min(0.96, ey - half_r * 0.6)),
            min(1.0, ex + half_r),
            min(1.0, max(0.58, ey + half_r * 0.6)),
        ]
        record = PropDamageRecord(
            prop_id=imprint_id,
            label=f"Concrete Floor Imprint #{self._dynamic_imprint_counter}",
            category="concrete_floor_imprints",
            material="fractured_concrete_crater",
            bbox_norm=bbox,
            elevation_z=0.0,
        )
        self.props[imprint_id] = record
        return record

    def apply_impact(
        self,
        event: ImpactEvent,
        sensitivity: float = 1.0,
    ) -> List[Dict[str, Any]]:
        """Applies a single collision or footstep event monotonically to matching props."""
        self.ensure_default_room()
        sens = max(0.1, float(sensitivity))
        effective_force = event.effective_force_kn() * sens
        if effective_force <= 0.05:
            return []

        matched = self._match_props(event)
        spawned_imprint = self._maybe_spawn_floor_imprint(event, sens)
        if spawned_imprint is not None and spawned_imprint not in matched:
            matched.append(spawned_imprint)

        transitions: List[Dict[str, Any]] = []
        for record in matched:
            profile = CATEGORY_PROFILES[record.category]
            prev_state_idx = record.state_index
            prev_state_name = record.state_name

            stress_gain = effective_force * profile.stress_scale
            record.cumulative_stress = round(record.cumulative_stress + stress_gain, 4)
            record.peak_force_kn = round(max(record.peak_force_kn, effective_force), 4)
            record.impact_count += 1
            record.last_impact_frame = event.frame_idx

            next_state_idx = self._compute_target_state(
                record, effective_force, record.cumulative_stress
            )
            record.state_index = next_state_idx
            record.state_name = DAMAGE_STATES[next_state_idx]

            # Monotonic integrity decrease
            fatigue_drop = min(0.35, stress_gain / max(profile.crushed_threshold_kn, 1.0) * 0.45)
            candidate_integrity = max(0.0, record.integrity - fatigue_drop)
            capped_integrity = min(candidate_integrity, STATE_INTEGRITY_CEILING[next_state_idx])
            record.integrity = round(min(record.integrity, capped_integrity), 4)

            if record.category == "concrete_floor_imprints" and next_state_idx >= 1:
                depth_gain = effective_force * 1.35
                record.imprint_depth_mm = round(
                    max(record.imprint_depth_mm, min(140.0, record.imprint_depth_mm + depth_gain)),
                    2,
                )

            if next_state_idx > 0:
                record.locked = True
                if record.first_damaged_frame is None:
                    record.first_damaged_frame = event.frame_idx
                else:
                    record.first_damaged_frame = min(record.first_damaged_frame, event.frame_idx)

            if len(record.impact_history) < 24:
                record.impact_history.append(
                    {
                        "frame": event.frame_idx,
                        "source": event.source,
                        "force_kn": round(effective_force, 3),
                        "state_after": record.state_name,
                    }
                )

            self.total_impacts_recorded += 1
            if next_state_idx > prev_state_idx or next_state_idx > 0:
                transitions.append(
                    {
                        "frame": event.frame_idx,
                        "prop_id": record.prop_id,
                        "category": record.category,
                        "from_state": prev_state_name,
                        "to_state": record.state_name,
                        "escalated": next_state_idx > prev_state_idx,
                        "force_kn": round(effective_force, 3),
                        "integrity": record.integrity,
                    }
                )

        return transitions

    def step_frames(
        self,
        num_frames: int,
        events_by_frame: Dict[int, List[ImpactEvent]],
        sensitivity: float = 1.0,
        global_frame_offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Advances the ledger frame-by-frame across [0, num_frames - 1] and records
        immutable frame snapshots into frame_ledger.
        """
        self.ensure_default_room()
        frame_summaries: List[Dict[str, Any]] = []

        for local_f in range(max(1, int(num_frames))):
            global_f = global_frame_offset + local_f
            frame_events = events_by_frame.get(local_f, [])
            if global_f != local_f and global_f in events_by_frame:
                frame_events = list(frame_events) + list(events_by_frame[global_f])

            transitions: List[Dict[str, Any]] = []
            for evt in frame_events:
                scoped_evt = ImpactEvent(
                    frame_idx=global_f,
                    source=evt.source,
                    force_kn=evt.force_kn,
                    impulse_ns=evt.impulse_ns,
                    position_norm=evt.position_norm,
                    radius_norm=evt.radius_norm,
                    target_prop_id=evt.target_prop_id,
                    category_hint=evt.category_hint,
                    metadata=evt.metadata,
                )
                transitions.extend(self.apply_impact(scoped_evt, sensitivity=sensitivity))

            damaged_snapshot = {
                pid: {
                    "state_index": rec.state_index,
                    "state_name": rec.state_name,
                    "integrity": rec.integrity,
                    "locked": rec.locked,
                }
                for pid, rec in self.props.items()
                if rec.state_index > 0
            }

            summary = {
                "global_frame": global_f,
                "local_frame": local_f,
                "damaged_prop_count": len(damaged_snapshot),
                "transitions": transitions,
                "locked_states": damaged_snapshot,
            }
            self.frame_ledger[global_f] = summary
            self.last_processed_frame = max(self.last_processed_frame, global_f)
            frame_summaries.append(summary)

        return frame_summaries

    def get_damaged_props(self) -> List[PropDamageRecord]:
        return [rec for rec in self.props.values() if rec.state_index > 0]

    def get_stats(self) -> Dict[str, Any]:
        counts = {state: 0 for state in DAMAGE_STATES}
        for rec in self.props.values():
            counts[rec.state_name] = counts.get(rec.state_name, 0) + 1
        return {
            "scene_id": self.scene_id,
            "total_props": len(self.props),
            "damaged_props": sum(1 for r in self.props.values() if r.state_index > 0),
            "locked_props": sum(1 for r in self.props.values() if r.locked),
            "state_distribution": counts,
            "last_processed_frame": self.last_processed_frame,
            "total_impacts_recorded": self.total_impacts_recorded,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "last_processed_frame": self.last_processed_frame,
            "total_impacts_recorded": self.total_impacts_recorded,
            "dynamic_imprint_counter": self._dynamic_imprint_counter,
            "props": {pid: rec.to_dict() for pid, rec in self.props.items()},
            "stats": self.get_stats(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PropDamageLedger":
        ledger = cls(scene_id=str(data.get("scene_id", "titanus_room_01")))
        ledger.last_processed_frame = int(data.get("last_processed_frame", -1))
        ledger.total_impacts_recorded = int(data.get("total_impacts_recorded", 0))
        ledger._dynamic_imprint_counter = int(data.get("dynamic_imprint_counter", 0))
        raw_props = data.get("props", {})
        for pid, pdata in raw_props.items():
            ledger.props[pid] = PropDamageRecord.from_dict(pdata)
        return ledger

    @classmethod
    def from_json(cls, payload: str) -> "PropDamageLedger":
        data = json.loads(payload)
        return cls.from_dict(data)

    def merge_monotonic_from(self, prior: "PropDamageLedger") -> None:
        """
        Ensures every prop in `prior` retains at least its historical damage
        level in `self` (critical across 6-8s micro-segment handoffs).
        """
        self._dynamic_imprint_counter = max(
            self._dynamic_imprint_counter, prior._dynamic_imprint_counter
        )
        self.last_processed_frame = max(self.last_processed_frame, prior.last_processed_frame)
        self.total_impacts_recorded = max(
            self.total_impacts_recorded, prior.total_impacts_recorded
        )

        for pid, old_rec in prior.props.items():
            if pid not in self.props:
                self.props[pid] = copy.deepcopy(old_rec)
                continue
            cur = self.props[pid]
            if old_rec.state_index > cur.state_index:
                cur.state_index = old_rec.state_index
                cur.state_name = old_rec.state_name
            cur.integrity = min(cur.integrity, old_rec.integrity)
            cur.cumulative_stress = max(cur.cumulative_stress, old_rec.cumulative_stress)
            cur.peak_force_kn = max(cur.peak_force_kn, old_rec.peak_force_kn)
            cur.imprint_depth_mm = max(cur.imprint_depth_mm, old_rec.imprint_depth_mm)
            cur.locked = cur.locked or old_rec.locked or cur.state_index > 0
            if old_rec.first_damaged_frame is not None:
                if cur.first_damaged_frame is None:
                    cur.first_damaged_frame = old_rec.first_damaged_frame
                else:
                    cur.first_damaged_frame = min(cur.first_damaged_frame, old_rec.first_damaged_frame)


class PersistentLedgerRegistry:
    """Thread-safe in-memory session store keyed by scene_id across ComfyUI queues."""

    _lock = threading.RLock()
    _ledgers: Dict[str, PropDamageLedger] = {}

    @classmethod
    def acquire(
        cls,
        scene_id: str,
        reset: bool = False,
        seed_json: str = "",
    ) -> PropDamageLedger:
        with cls._lock:
            if reset or scene_id not in cls._ledgers:
                ledger = PropDamageLedger(scene_id=scene_id)
                ledger.ensure_default_room()
                cls._ledgers[scene_id] = ledger
            else:
                ledger = cls._ledgers[scene_id]

            if seed_json and seed_json.strip() and not reset:
                try:
                    external = PropDamageLedger.from_json(seed_json)
                    ledger.merge_monotonic_from(external)
                except (ValueError, KeyError, TypeError):
                    pass

            return ledger

    @classmethod
    def commit(cls, ledger: PropDamageLedger) -> None:
        with cls._lock:
            cls._ledgers[ledger.scene_id] = ledger