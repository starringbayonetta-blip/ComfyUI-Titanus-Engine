# FILENAME: focal_target_lock.py
"""
focal_target_lock.py
Node 9 ('Rudy Child' — Eye-Line & Gaze Tracker) — Modular ComfyUI Titanus Engine

Locks pupil orientation and eyelid tension onto specific 3D focal targets:
  - floor bystanders
  - crushed furniture / footprints from Dubie's damage ledger
  - doorway exits
  - camera lens
Prevents dead, wandering AI stares across sequential frames using deterministic
target hysteresis, saccadic transition damping, and physiological eyelid tension.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    from .gaze_angle_calculator import (
        GazeAngleCalculator,
        GazeAngleFrameResult,
    )
except ImportError:
    from gaze_angle_calculator import (
        GazeAngleCalculator,
        GazeAngleFrameResult,
    )


VALID_TARGET_CATEGORIES = (
    "floor_bystander",
    "dubie_damage_footprint",
    "dubie_crushed_furniture",
    "doorway_exit",
    "camera_lens",
    "custom_target",
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _coerce_xyz(raw: Any) -> Optional[Tuple[float, float, float]]:
    """Attempt to extract a 3D (x, y, z) coordinate tuple from varied dict/list shapes."""
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)) and len(raw) >= 3:
        try:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
        except (TypeError, ValueError):
            return None
    if isinstance(raw, dict):
        for xk, yk, zk in (
            ("x", "y", "z"),
            ("world_x", "world_y", "world_z"),
            ("pos_x", "pos_y", "pos_z"),
            ("target_x", "target_y", "target_z"),
        ):
            if xk in raw and yk in raw and zk in raw:
                try:
                    return (float(raw[xk]), float(raw[yk]), float(raw[zk]))
                except (TypeError, ValueError):
                    pass
        for nested_key in ("position", "coords", "coordinates", "xyz", "location", "impact_point", "point"):
            if nested_key in raw:
                found = _coerce_xyz(raw[nested_key])
                if found is not None:
                    return found
    return None


def _get_ci(mapping: Dict[str, Any], *keys: str) -> Any:
    """Case-insensitive dictionary lookup supporting multiple candidate key names."""
    if not isinstance(mapping, dict):
        return None
    lower_map = {str(k).lower(): v for k, v in mapping.items()}
    for key in keys:
        if key.lower() in lower_map:
            return lower_map[key.lower()]
    return None


@dataclass
class FocalTarget:
    """Represents a trackable 3D focal point in scene space."""

    target_id: str
    category: str
    position_xyz: Tuple[float, float, float]
    priority: float = 5.0
    active_frame_start: int = 0
    active_frame_end: Optional[int] = None
    base_eyelid_tension: float = 0.35
    description: str = ""

    def is_active_at(self, frame_index: int) -> bool:
        if frame_index < self.active_frame_start:
            return False
        if self.active_frame_end is not None and frame_index > self.active_frame_end:
            return False
        return True


@dataclass
class LockedGazeFrame:
    """Per-frame synchronized output combining target lock state and anatomical gaze."""

    frame_index: int
    locked_target_id: str
    target_category: str
    target_description: str
    dwell_frames: int
    is_saccade_transition: bool
    lock_confidence: float
    eyelid_tension: float
    focus_squint: float
    pupil_lock_stability: float

    smoothed_neck_pitch_deg: float
    smoothed_neck_yaw_deg: float
    smoothed_eye_pitch_deg: float
    smoothed_eye_yaw_deg: float

    gaze_math: Dict[str, Any]
    frame_directive: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FocalTargetLock:
    """
    Deterministic multi-frame focal target tracker and eyelid-tension controller.

    Ensures continuous pupil fixation across height expansion frames and prevents
    wandering/vacant AI eye motion.
    """

    def __init__(
        self,
        gaze_calculator: Optional[GazeAngleCalculator] = None,
        min_lock_dwell_frames: int = 8,
        saccade_smoothing: float = 0.35,
        eyelid_tension_base: float = 0.35,
        enable_micro_stabilization: bool = True,
    ) -> None:
        self.calculator = gaze_calculator or GazeAngleCalculator()
        self.min_lock_dwell_frames = max(1, int(min_lock_dwell_frames))
        self.saccade_smoothing = _clamp(float(saccade_smoothing), 0.0, 0.95)
        self.eyelid_tension_base = _clamp(float(eyelid_tension_base), 0.0, 1.0)
        self.enable_micro_stabilization = bool(enable_micro_stabilization)

    @staticmethod
    def extract_targets_from_packet(
        packet: Dict[str, Any],
        fallback_bystander_xyz: Tuple[float, float, float] = (-1.1, 1.55, 4.2),
        fallback_doorway_xyz: Tuple[float, float, float] = (2.4, 1.85, 6.0),
        fallback_camera_xyz: Tuple[float, float, float] = (0.0, 1.65, 5.5),
        fallback_damage_xyz: Tuple[float, float, float] = (0.45, 0.15, 2.2),
    ) -> List[FocalTarget]:
        """
        Harvest focal targets from upstream packets (especially Node 8 Dubie's damage
        ledger, footprints, crushed furniture, plus camera/bystander/doorway metadata)
        and populate clean defaults when upstream fields are sparse.
        """
        targets: List[FocalTarget] = []

        # 1. Inspect Dubie's damage ledger (Node 8)
        dubie_block = _get_ci(packet, "dubie", "dubie_love", "dubie_damage", "damage_state")
        if isinstance(dubie_block, dict):
            ledger_candidates: List[Tuple[str, Any]] = []
            for key_name in (
                "damage_ledger",
                "ledger",
                "events",
                "impacts",
                "footprints",
                "crushed_furniture",
                "debris",
                "destroyed_objects",
            ):
                val = _get_ci(dubie_block, key_name)
                if isinstance(val, list):
                    for item in val:
                        ledger_candidates.append((key_name, item))
                elif isinstance(val, dict):
                    for sub_k, sub_v in val.items():
                        ledger_candidates.append((f"{key_name}:{sub_k}", sub_v))

            for idx, (source_key, entry) in enumerate(ledger_candidates):
                xyz = _coerce_xyz(entry)
                if xyz is None:
                    continue
                entry_dict = entry if isinstance(entry, dict) else {}
                label = str(
                    _get_ci(entry_dict, "label", "name", "type", "object", "kind") or source_key
                ).lower()

                if "footprint" in label or "step" in label or "heel" in label or "boot" in label:
                    cat = "dubie_damage_footprint"
                    prio = 8.4
                    tension = 0.50
                else:
                    cat = "dubie_crushed_furniture"
                    prio = 8.0
                    tension = 0.45

                frame_start = int(_get_ci(entry_dict, "frame", "frame_index", "start_frame") or 0)
                frame_end_raw = _get_ci(entry_dict, "end_frame", "frame_end")
                frame_end = int(frame_end_raw) if frame_end_raw is not None else None

                targets.append(
                    FocalTarget(
                        target_id=f"dubie_{cat}_{idx}",
                        category=cat,
                        position_xyz=xyz,
                        priority=prio,
                        active_frame_start=max(0, frame_start),
                        active_frame_end=frame_end,
                        base_eyelid_tension=tension,
                        description=f"Dubie ledger target ({label}) at {xyz}",
                    )
                )

        top_ledger = _get_ci(packet, "damage_ledger", "dubie_damage_ledger")
        if isinstance(top_ledger, list):
            for idx, entry in enumerate(top_ledger):
                xyz = _coerce_xyz(entry)
                if xyz is None:
                    continue
                entry_dict = entry if isinstance(entry, dict) else {}
                label = str(_get_ci(entry_dict, "type", "kind", "label", "object") or "debris").lower()
                cat = (
                    "dubie_damage_footprint"
                    if ("footprint" in label or "step" in label)
                    else "dubie_crushed_furniture"
                )
                frame_start = int(_get_ci(entry_dict, "frame", "frame_index", "start_frame") or 0)
                targets.append(
                    FocalTarget(
                        target_id=f"top_dubie_{idx}",
                        category=cat,
                        position_xyz=xyz,
                        priority=8.2,
                        active_frame_start=max(0, frame_start),
                        base_eyelid_tension=0.48,
                        description=f"Dubie ledger {label} at {xyz}",
                    )
                )

        # 2. Inspect upstream camera position (Archie / Rufus / camera keys)
        cam_xyz: Optional[Tuple[float, float, float]] = None
        for upstream_key in ("camera", "camera_rig", "rufus", "archie", "lucy", "rita"):
            block = _get_ci(packet, upstream_key)
            if isinstance(block, dict):
                cam_candidate = _get_ci(block, "camera_xyz", "camera_position", "lens_xyz", "camera")
                cam_xyz = _coerce_xyz(cam_candidate) or _coerce_xyz(
                    block if upstream_key.startswith("camera") else None
                )
                if cam_xyz is not None:
                    break
        if cam_xyz is None:
            cam_xyz = fallback_camera_xyz

        targets.append(
            FocalTarget(
                target_id="camera_lens_primary",
                category="camera_lens",
                position_xyz=cam_xyz,
                priority=7.2,
                active_frame_start=0,
                base_eyelid_tension=0.32,
                description=f"Primary camera lens lock at {cam_xyz}",
            )
        )

        # 3. Inspect upstream floor bystanders
        bystander_xyz: Optional[Tuple[float, float, float]] = None
        for upstream_key in ("bystanders", "floor_bystanders", "mina", "minnie", "arika", "rita"):
            block = _get_ci(packet, upstream_key)
            if isinstance(block, list) and block:
                bystander_xyz = _coerce_xyz(block[0])
            elif isinstance(block, dict):
                cand = _get_ci(block, "bystander_xyz", "floor_bystander", "bystanders")
                if isinstance(cand, list) and cand:
                    bystander_xyz = _coerce_xyz(cand[0])
                else:
                    bystander_xyz = _coerce_xyz(cand)
            if bystander_xyz is not None:
                break
        if bystander_xyz is None:
            bystander_xyz = fallback_bystander_xyz

        targets.append(
            FocalTarget(
                target_id="floor_bystander_primary",
                category="floor_bystander",
                position_xyz=bystander_xyz,
                priority=7.8,
                active_frame_start=0,
                base_eyelid_tension=0.44,
                description=f"Floor bystander eye-line lock at {bystander_xyz}",
            )
        )

        # 4. Inspect doorway exit coordinates
        doorway_xyz: Optional[Tuple[float, float, float]] = None
        for upstream_key in ("doorway", "doorway_exit", "scene", "environment", "archie", "dubie"):
            block = _get_ci(packet, upstream_key)
            if isinstance(block, dict):
                cand = _get_ci(block, "doorway_xyz", "doorway_exit", "exit_xyz", "doorway")
                doorway_xyz = _coerce_xyz(cand)
                if doorway_xyz is not None:
                    break
        if doorway_xyz is None:
            doorway_xyz = fallback_doorway_xyz

        targets.append(
            FocalTarget(
                target_id="doorway_exit_primary",
                category="doorway_exit",
                position_xyz=doorway_xyz,
                priority=6.8,
                active_frame_start=0,
                base_eyelid_tension=0.28,
                description=f"Doorway exit frame lock at {doorway_xyz}",
            )
        )

        # 5. Ensure at least one Dubie damage footprint & crushed furniture reference exists
        has_footprint = any(t.category == "dubie_damage_footprint" for t in targets)
        has_furniture = any(t.category == "dubie_crushed_furniture" for t in targets)
        if not has_footprint:
            targets.append(
                FocalTarget(
                    target_id="dubie_footprint_fallback",
                    category="dubie_damage_footprint",
                    position_xyz=fallback_damage_xyz,
                    priority=7.6,
                    active_frame_start=0,
                    base_eyelid_tension=0.50,
                    description=f"Dubie footprint damage reference at {fallback_damage_xyz}",
                )
            )
        if not has_furniture:
            furn_xyz = (
                round(fallback_damage_xyz[0] + 0.55, 4),
                round(max(0.10, fallback_damage_xyz[1] + 0.20), 4),
                round(fallback_damage_xyz[2] + 0.35, 4),
            )
            targets.append(
                FocalTarget(
                    target_id="dubie_crushed_furniture_fallback",
                    category="dubie_crushed_furniture",
                    position_xyz=furn_xyz,
                    priority=7.4,
                    active_frame_start=0,
                    base_eyelid_tension=0.46,
                    description=f"Dubie crushed furniture reference at {furn_xyz}",
                )
            )

        return targets

    def _select_target_for_frame(
        self,
        frame_index: int,
        targets: List[FocalTarget],
        target_mode: str,
        current_target: Optional[FocalTarget],
        dwell_counter: int,
    ) -> FocalTarget:
        """Select active focal target for a frame while respecting dwell hysteresis."""
        if not targets:
            raise ValueError("FocalTargetLock requires at least one FocalTarget.")

        active = [t for t in targets if t.is_active_at(frame_index)]
        if not active:
            active = targets

        if target_mode != "auto_priority":
            matching = [t for t in active if t.category == target_mode]
            if matching:
                matching.sort(key=lambda t: (t.active_frame_start, t.priority), reverse=True)
                best = matching[0]
                if (
                    current_target is not None
                    and current_target.category == target_mode
                    and current_target in active
                    and dwell_counter < self.min_lock_dwell_frames
                    and best.active_frame_start < frame_index
                ):
                    return current_target
                return best

        active_sorted = sorted(
            active,
            key=lambda t: (
                t.priority + (1.25 if t.active_frame_start == frame_index and frame_index > 0 else 0.0),
                t.active_frame_start,
            ),
            reverse=True,
        )
        best = active_sorted[0]

        if current_target is not None and current_target in active:
            fresh_impact = best.active_frame_start == frame_index and best.target_id != current_target.target_id
            if dwell_counter < self.min_lock_dwell_frames and not fresh_impact:
                return current_target

        return best

    @staticmethod
    def _build_frame_directive(
        target: FocalTarget,
        gaze: GazeAngleFrameResult,
        eyelid_tension: float,
        is_saccade: bool,
    ) -> str:
        """Generate precise anatomical eye-line cue for downstream prompt/pose nodes."""
        pitch_dir = (
            "downward" if gaze.total_pitch_deg < -1.0 else ("upward" if gaze.total_pitch_deg > 1.0 else "level")
        )
        yaw_dir = (
            "right"
            if gaze.total_yaw_deg > 2.0
            else ("left" if gaze.total_yaw_deg < -2.0 else "center")
        )
        tension_desc = (
            "narrowed intense focus"
            if eyelid_tension >= 0.60
            else ("controlled engaged lids" if eyelid_tension >= 0.35 else "relaxed open gaze")
        )
        torso_note = (
            f", upper-torso lean {gaze.torso_lean_pitch_deg:+.1f}°"
            if abs(gaze.torso_lean_pitch_deg) > 0.2
            else ""
        )
        saccade_note = " [saccade shift]" if is_saccade else " [locked fixation]"
        return (
            f"F{gaze.frame_index:03d} ({gaze.character_height_m:.2f}m): "
            f"lock={target.category}{saccade_note} | "
            f"gaze {pitch_dir} {yaw_dir} (total pitch {gaze.total_pitch_deg:+.1f}°, yaw {gaze.total_yaw_deg:+.1f}°) -> "
            f"neck {gaze.neck_pitch_deg:+.1f}°/{gaze.neck_yaw_deg:+.1f}°, "
            f"pupils {gaze.eye_pitch_deg:+.1f}°/{gaze.eye_yaw_deg:+.1f}°{torso_note}; "
            f"{tension_desc} (upper-lid drop {gaze.upper_eyelid_drop:.2f}, pupil vis {gaze.pupil_visibility_score:.2f})"
        )

    def track_sequence(
        self,
        heights_m: List[float],
        targets: Iterable[FocalTarget],
        target_mode: str = "auto_priority",
        roots_xyz: Optional[List[Tuple[float, float, float]]] = None,
        eye_height_ratio: float = 0.935,
        neck_share_override: Optional[float] = None,
        ipd_override_m: Optional[float] = None,
    ) -> List[LockedGazeFrame]:
        """Track target locks, gaze angles, and eyelid tension across every frame."""
        target_list = list(targets)
        if not heights_m:
            return []

        locked_frames: List[LockedGazeFrame] = []
        current_target: Optional[FocalTarget] = None
        dwell_counter = 0

        prev_neck_pitch = 0.0
        prev_neck_yaw = 0.0
        prev_eye_pitch = 0.0
        prev_eye_yaw = 0.0

        for idx, height_m in enumerate(heights_m):
            selected = self._select_target_for_frame(
                frame_index=idx,
                targets=target_list,
                target_mode=target_mode,
                current_target=current_target,
                dwell_counter=dwell_counter,
            )

            is_saccade = current_target is not None and selected.target_id != current_target.target_id
            if is_saccade or current_target is None:
                current_target = selected
                dwell_counter = 1
            else:
                dwell_counter += 1

            root = roots_xyz[idx] if (roots_xyz and idx < len(roots_xyz)) else (0.0, 0.0, 0.0)
            gaze = self.calculator.compute_frame_gaze(
                frame_index=idx,
                character_height_m=height_m,
                target_xyz=selected.position_xyz,
                root_xyz=root,
                eye_height_ratio=eye_height_ratio,
                neck_share_override=neck_share_override,
                ipd_override_m=ipd_override_m,
            )

            if idx == 0:
                sm_neck_p = gaze.neck_pitch_deg
                sm_neck_y = gaze.neck_yaw_deg
                sm_eye_p = gaze.eye_pitch_deg
                sm_eye_y = gaze.eye_yaw_deg
            else:
                neck_alpha = 1.0 - _clamp(self.saccade_smoothing * 1.05, 0.0, 0.96)
                eye_alpha = 1.0 - _clamp(self.saccade_smoothing * (0.55 if is_saccade else 0.20), 0.0, 0.90)

                sm_neck_p = prev_neck_pitch + neck_alpha * (gaze.neck_pitch_deg - prev_neck_pitch)
                sm_neck_y = prev_neck_yaw + neck_alpha * (gaze.neck_yaw_deg - prev_neck_yaw)
                sm_eye_p = prev_eye_pitch + eye_alpha * (gaze.eye_pitch_deg - prev_eye_pitch)
                sm_eye_y = prev_eye_yaw + eye_alpha * (gaze.eye_yaw_deg - prev_eye_yaw)

            if self.enable_micro_stabilization and not is_saccade:
                micro_p = 0.12 * math.sin(idx * 0.73)
                micro_y = 0.15 * math.cos(idx * 0.51)
                sm_eye_p = _clamp(
                    sm_eye_p + micro_p,
                    -self.calculator.constraints.max_eye_pitch_down_deg,
                    self.calculator.constraints.max_eye_pitch_up_deg,
                )
                sm_eye_y = _clamp(
                    sm_eye_y + micro_y,
                    -self.calculator.constraints.max_eye_yaw_deg,
                    self.calculator.constraints.max_eye_yaw_deg,
                )

            prev_neck_pitch, prev_neck_yaw = sm_neck_p, sm_neck_y
            prev_eye_pitch, prev_eye_yaw = sm_eye_p, sm_eye_y

            elevation_factor = _clamp((height_m - 2.0) / 25.0, 0.0, 0.25)
            downward_strain = _clamp(abs(min(0.0, gaze.eye_pitch_deg)) / 27.0, 0.0, 1.0) * 0.15
            eyelid_tension = _clamp(
                0.5 * self.eyelid_tension_base + 0.5 * selected.base_eyelid_tension + elevation_factor + downward_strain,
                0.0,
                1.0,
            )
            focus_squint = _clamp(eyelid_tension * 0.65 + elevation_factor * 0.5, 0.0, 0.85)

            lock_confidence = _clamp(
                (0.84 if is_saccade else 0.96) - 0.04 * (abs(gaze.torso_lean_pitch_deg) > 0.0),
                0.50,
                1.0,
            )
            pupil_stability = _clamp(1.0 - (0.14 if is_saccade else 0.02), 0.70, 1.0)

            directive = self._build_frame_directive(
                target=selected,
                gaze=gaze,
                eyelid_tension=eyelid_tension,
                is_saccade=is_saccade,
            )

            locked_frames.append(
                LockedGazeFrame(
                    frame_index=idx,
                    locked_target_id=selected.target_id,
                    target_category=selected.category,
                    target_description=selected.description,
                    dwell_frames=dwell_counter,
                    is_saccade_transition=is_saccade,
                    lock_confidence=round(lock_confidence, 4),
                    eyelid_tension=round(eyelid_tension, 4),
                    focus_squint=round(focus_squint, 4),
                    pupil_lock_stability=round(pupil_stability, 4),
                    smoothed_neck_pitch_deg=round(sm_neck_p, 3),
                    smoothed_neck_yaw_deg=round(sm_neck_y, 3),
                    smoothed_eye_pitch_deg=round(sm_eye_p, 3),
                    smoothed_eye_yaw_deg=round(sm_eye_y, 3),
                    gaze_math=gaze.to_dict(),
                    frame_directive=directive,
                )
            )

        return locked_frames