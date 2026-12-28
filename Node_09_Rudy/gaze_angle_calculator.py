# FILENAME: gaze_angle_calculator.py
"""
gaze_angle_calculator.py
Node 9 ('Rudy Child' — Eye-Line & Gaze Tracker) — Modular ComfyUI Titanus Engine

Computes exact 3D trigonometric eye-pitch and yaw angles (including arctan(ΔY / ΔZ))
per frame as the character's eye elevation rises with height expansion, splitting total
downward/lateral gaze smoothly between anatomical cervical/head tilt and pupil rotation
so eyes never roll back, detach, or look blank.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class AnatomicalGazeConstraints:
    """Anatomical limits for cervical (neck/head) and ocular (eyeball/pupil) rotation."""

    max_neck_pitch_down_deg: float = 40.0
    max_neck_pitch_up_deg: float = 32.0
    max_neck_yaw_deg: float = 62.0

    # Soft ocular thresholds protect against excessive sclera exposure / blank stares;
    # hard limits prevent eyeballs from rolling back into sockets.
    soft_eye_pitch_down_deg: float = 19.0
    max_eye_pitch_down_deg: float = 27.0
    soft_eye_pitch_up_deg: float = 15.0
    max_eye_pitch_up_deg: float = 22.0
    soft_eye_yaw_deg: float = 24.0
    max_eye_yaw_deg: float = 34.0

    # Preferred baseline ratio of total gaze angle absorbed by neck/head tilt (0.0 - 1.0)
    neck_share_ratio: float = 0.62

    # Interpupillary distance (meters) used for binocular vergence calculation
    interpupillary_distance_m: float = 0.064


@dataclass
class GazeAngleFrameResult:
    """Complete trigonometric and anatomical gaze solution for a single frame."""

    frame_index: int
    character_height_m: float
    eye_position_xyz: Tuple[float, float, float]
    target_position_xyz: Tuple[float, float, float]

    delta_x_m: float
    delta_y_m: float
    delta_z_m: float
    horizontal_distance_m: float
    euclidean_distance_m: float

    # Raw required 3D angles (negative pitch = downward, positive yaw = right/+X)
    planar_pitch_atan_dy_dz_deg: float
    total_pitch_deg: float
    total_yaw_deg: float

    # Anatomical split between neck/head and eyeball/pupil
    neck_pitch_deg: float
    neck_yaw_deg: float
    eye_pitch_deg: float
    eye_yaw_deg: float

    # Residual overflow routed to upper-torso lean/turn when target exceeds combined limits
    torso_lean_pitch_deg: float
    torso_turn_yaw_deg: float

    # Eyelid tracking & binocular convergence to avoid dead/blank AI eyes
    upper_eyelid_drop: float
    lower_eyelid_raise: float
    vergence_angle_deg: float
    pupil_visibility_score: float
    roll_back_prevented: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class GazeAngleCalculator:
    """
    3D trigonometric eye-line and anatomical gaze splitter.

    Coordinate convention (right-handed Y-up scene):
      +X : Subject's right
      +Y : Vertical elevation (upward height expansion)
      +Z : Forward depth axis toward scene front / camera
    """

    def __init__(self, constraints: Optional[AnatomicalGazeConstraints] = None) -> None:
        self.constraints = constraints or AnatomicalGazeConstraints()

    @staticmethod
    def compute_eye_position(
        character_height_m: float,
        root_xyz: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        eye_height_ratio: float = 0.935,
        forward_eye_offset_m: float = 0.0,
    ) -> Tuple[float, float, float]:
        """Derive 3D eye world coordinates from character height and root origin."""
        safe_height = max(0.1, float(character_height_m))
        safe_ratio = _clamp(float(eye_height_ratio), 0.70, 0.99)
        rx, ry, rz = float(root_xyz[0]), float(root_xyz[1]), float(root_xyz[2])
        eye_y = ry + safe_height * safe_ratio
        eye_z = rz + float(forward_eye_offset_m)
        return (round(rx, 6), round(eye_y, 6), round(eye_z, 6))

    @staticmethod
    def compute_raw_angles(
        eye_xyz: Tuple[float, float, float],
        target_xyz: Tuple[float, float, float],
    ) -> Dict[str, float]:
        """
        Compute exact 3D deltas and trigonometric pitch/yaw angles.

        Includes both:
          - planar_pitch_atan_dy_dz_deg: exact arctan(ΔY / ΔZ) in the vertical-depth plane
          - total_pitch_deg: spherical elevation pitch atan2(ΔY, hypot(ΔX, ΔZ))
          - total_yaw_deg: horizontal azimuth atan2(ΔX, ΔZ)
        """
        ex, ey, ez = float(eye_xyz[0]), float(eye_xyz[1]), float(eye_xyz[2])
        tx, ty, tz = float(target_xyz[0]), float(target_xyz[1]), float(target_xyz[2])

        dx = tx - ex
        dy = ty - ey
        dz = tz - ez

        horizontal_dist = math.hypot(dx, dz)
        euclidean_dist = math.sqrt(dx * dx + dy * dy + dz * dz)

        eps = 1e-6
        if abs(dz) > eps:
            planar_pitch_rad = math.atan(dy / abs(dz))
        else:
            if abs(dy) <= eps:
                planar_pitch_rad = 0.0
            else:
                planar_pitch_rad = math.copysign(math.pi / 2.0, dy)

        if horizontal_dist > eps:
            spherical_pitch_rad = math.atan2(dy, horizontal_dist)
        else:
            spherical_pitch_rad = 0.0 if abs(dy) <= eps else math.copysign(math.pi / 2.0, dy)

        yaw_rad = math.atan2(dx, dz) if (abs(dx) > eps or abs(dz) > eps) else 0.0

        return {
            "delta_x_m": dx,
            "delta_y_m": dy,
            "delta_z_m": dz,
            "horizontal_distance_m": horizontal_dist,
            "euclidean_distance_m": euclidean_dist,
            "planar_pitch_atan_dy_dz_deg": math.degrees(planar_pitch_rad),
            "total_pitch_deg": math.degrees(spherical_pitch_rad),
            "total_yaw_deg": math.degrees(yaw_rad),
        }

    def _split_axis(
        self,
        total_deg: float,
        neck_share: float,
        max_neck_neg: float,
        max_neck_pos: float,
        soft_eye_neg: float,
        soft_eye_pos: float,
        max_eye_neg: float,
        max_eye_pos: float,
    ) -> Tuple[float, float, float]:
        """
        Split an angular demand across neck tilt, pupil rotation, and torso compensation.

        Strategy:
          1. Start with anatomical baseline split (neck_share vs. 1 - neck_share).
          2. If eye angle exceeds the soft comfort zone (where sclera/lid mismatch starts),
             transfer the excess into remaining neck headroom first.
          3. Clamp neck to hard cervical limits; route leftover demand to eye up to hard
             ocular limits.
          4. Any extreme remaining angle becomes torso lean/turn compensation.
        """
        share = _clamp(neck_share, 0.0, 1.0)
        desired_neck = total_deg * share
        desired_eye = total_deg - desired_neck

        if desired_eye < -soft_eye_neg:
            excess = desired_eye + soft_eye_neg
            desired_neck += excess
            desired_eye = -soft_eye_neg
        elif desired_eye > soft_eye_pos:
            excess = desired_eye - soft_eye_pos
            desired_neck += excess
            desired_eye = soft_eye_pos

        neck_deg = _clamp(desired_neck, -max_neck_neg, max_neck_pos)
        remaining_for_eye = total_deg - neck_deg
        eye_deg = _clamp(remaining_for_eye, -max_eye_neg, max_eye_pos)

        torso_deg = total_deg - (neck_deg + eye_deg)
        if abs(torso_deg) < 1e-5:
            torso_deg = 0.0

        return neck_deg, eye_deg, torso_deg

    def compute_frame_gaze(
        self,
        frame_index: int,
        character_height_m: float,
        target_xyz: Tuple[float, float, float],
        root_xyz: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        eye_height_ratio: float = 0.935,
        neck_share_override: Optional[float] = None,
        ipd_override_m: Optional[float] = None,
    ) -> GazeAngleFrameResult:
        """Compute full 3D gaze angle split and eyelid tracking for a single frame."""
        c = self.constraints
        neck_share = c.neck_share_ratio if neck_share_override is None else float(neck_share_override)
        ipd_m = c.interpupillary_distance_m if ipd_override_m is None else max(0.02, float(ipd_override_m))

        eye_xyz = self.compute_eye_position(
            character_height_m=character_height_m,
            root_xyz=root_xyz,
            eye_height_ratio=eye_height_ratio,
        )
        raw = self.compute_raw_angles(eye_xyz=eye_xyz, target_xyz=target_xyz)

        total_pitch = raw["total_pitch_deg"]
        total_yaw = raw["total_yaw_deg"]

        neck_pitch, eye_pitch, torso_pitch = self._split_axis(
            total_deg=total_pitch,
            neck_share=neck_share,
            max_neck_neg=c.max_neck_pitch_down_deg,
            max_neck_pos=c.max_neck_pitch_up_deg,
            soft_eye_neg=c.soft_eye_pitch_down_deg,
            soft_eye_pos=c.soft_eye_pitch_up_deg,
            max_eye_neg=c.max_eye_pitch_down_deg,
            max_eye_pos=c.max_eye_pitch_up_deg,
        )

        neck_yaw, eye_yaw, torso_yaw = self._split_axis(
            total_deg=total_yaw,
            neck_share=neck_share,
            max_neck_neg=c.max_neck_yaw_deg,
            max_neck_pos=c.max_neck_yaw_deg,
            soft_eye_neg=c.soft_eye_yaw_deg,
            soft_eye_pos=c.soft_eye_yaw_deg,
            max_eye_neg=c.max_eye_yaw_deg,
            max_eye_pos=c.max_eye_yaw_deg,
        )

        if eye_pitch < 0.0:
            down_ratio = abs(eye_pitch) / max(c.max_eye_pitch_down_deg, 1e-5)
            upper_eyelid_drop = _clamp(0.10 + 0.68 * down_ratio, 0.0, 0.85)
            lower_eyelid_raise = _clamp(0.05 + 0.18 * down_ratio, 0.0, 0.35)
        elif eye_pitch > 0.0:
            up_ratio = eye_pitch / max(c.max_eye_pitch_up_deg, 1e-5)
            upper_eyelid_drop = _clamp(0.08 - 0.08 * up_ratio, 0.0, 0.20)
            lower_eyelid_raise = _clamp(0.04 + 0.14 * up_ratio, 0.0, 0.25)
        else:
            upper_eyelid_drop = 0.10
            lower_eyelid_raise = 0.05

        dist = max(raw["euclidean_distance_m"], 0.15)
        vergence_deg = math.degrees(2.0 * math.atan(ipd_m / (2.0 * dist)))

        pitch_load = abs(eye_pitch) / max(
            c.max_eye_pitch_down_deg if eye_pitch < 0 else c.max_eye_pitch_up_deg,
            1e-5,
        )
        yaw_load = abs(eye_yaw) / max(c.max_eye_yaw_deg, 1e-5)
        pupil_visibility = _clamp(1.0 - 0.14 * (pitch_load ** 2) - 0.08 * (yaw_load ** 2), 0.72, 1.0)

        roll_back_prevented = (
            abs(total_pitch) > (c.soft_eye_pitch_down_deg if total_pitch < 0 else c.soft_eye_pitch_up_deg)
            or abs(torso_pitch) > 0.0
            or abs(torso_yaw) > 0.0
        )

        return GazeAngleFrameResult(
            frame_index=int(frame_index),
            character_height_m=round(float(character_height_m), 4),
            eye_position_xyz=eye_xyz,
            target_position_xyz=(
                round(float(target_xyz[0]), 4),
                round(float(target_xyz[1]), 4),
                round(float(target_xyz[2]), 4),
            ),
            delta_x_m=round(raw["delta_x_m"], 4),
            delta_y_m=round(raw["delta_y_m"], 4),
            delta_z_m=round(raw["delta_z_m"], 4),
            horizontal_distance_m=round(raw["horizontal_distance_m"], 4),
            euclidean_distance_m=round(raw["euclidean_distance_m"], 4),
            planar_pitch_atan_dy_dz_deg=round(raw["planar_pitch_atan_dy_dz_deg"], 3),
            total_pitch_deg=round(total_pitch, 3),
            total_yaw_deg=round(total_yaw, 3),
            neck_pitch_deg=round(neck_pitch, 3),
            neck_yaw_deg=round(neck_yaw, 3),
            eye_pitch_deg=round(eye_pitch, 3),
            eye_yaw_deg=round(eye_yaw, 3),
            torso_lean_pitch_deg=round(torso_pitch, 3),
            torso_turn_yaw_deg=round(torso_yaw, 3),
            upper_eyelid_drop=round(upper_eyelid_drop, 4),
            lower_eyelid_raise=round(lower_eyelid_raise, 4),
            vergence_angle_deg=round(vergence_deg, 4),
            pupil_visibility_score=round(pupil_visibility, 4),
            roll_back_prevented=bool(roll_back_prevented),
        )

    def compute_trajectory(
        self,
        heights_m: List[float],
        targets_xyz: List[Tuple[float, float, float]],
        roots_xyz: Optional[List[Tuple[float, float, float]]] = None,
        eye_height_ratio: float = 0.935,
        neck_share_override: Optional[float] = None,
        ipd_override_m: Optional[float] = None,
    ) -> List[GazeAngleFrameResult]:
        """Compute frame-by-frame gaze angles across a height expansion sequence."""
        n = min(len(heights_m), len(targets_xyz))
        results: List[GazeAngleFrameResult] = []
        for idx in range(n):
            root = roots_xyz[idx] if (roots_xyz and idx < len(roots_xyz)) else (0.0, 0.0, 0.0)
            results.append(
                self.compute_frame_gaze(
                    frame_index=idx,
                    character_height_m=heights_m[idx],
                    target_xyz=targets_xyz[idx],
                    root_xyz=root,
                    eye_height_ratio=eye_height_ratio,
                    neck_share_override=neck_share_override,
                    ipd_override_m=ipd_override_m,
                )
            )
        return results