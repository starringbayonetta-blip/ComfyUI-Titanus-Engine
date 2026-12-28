# FILENAME: heavy_impact_shaker.py
"""
Heavy Impact Shaker Module for Titanus Engine — Node 7 ('Rufus Luma').

Calculates footstep kinetic impact energy from character tonnage and movement
velocity to drive realistic floor shockwaves, dust/plaster vibration, and
damped camera micro-shake—including PyTorch tensor frame-shake simulation
or stabilization when an optional IMAGE batch is provided.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn.functional as F

from .gravitational_anchor_lock import (
    GROUND_COMPLIANCE_PROFILES,
    GravitationalAnchorReport,
)


@dataclass
class FrameImpactTelemetry:
    frame_index: int
    time_sec: float
    is_impact_strike: bool
    impact_foot: str
    kinetic_energy_joules: float
    peak_impact_force_newtons: float
    shockwave_radius_m: float
    ground_ppv_mm_s: float
    dust_plume_intensity: float
    plaster_vibration_intensity: float
    camera_dx_px: float
    camera_dy_px: float
    camera_roll_deg: float
    camera_zoom_pulse: float


@dataclass
class HeavyImpactReport:
    mass_kg: float
    total_tonnage: float
    movement_velocity_mps: float
    vertical_strike_velocity_mps: float
    effective_struck_mass_kg: float
    footstep_kinetic_energy_joules: float
    footstep_kinetic_energy_kj: float
    peak_impact_force_newtons: float
    seismic_ppv_at_5m_mm_s: float
    shockwave_radius_m: float
    dust_plume_density: float
    plaster_spall_intensity: float
    sub_bass_rumble_hz: float
    shake_mode: str
    shake_intensity: float
    damping_factor: float
    max_camera_displacement_px: float
    frame_telemetry: List[Dict[str, Any]]
    impact_prompt_directives: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class HeavyImpactShaker:
    """
    Computes footstep kinetic impact shockwaves, environmental dust/plaster
    vibration metrics, and damped camera micro-shake transforms.
    """

    def __init__(
        self,
        shake_intensity: float = 1.0,
        damping_factor: float = 0.85,
        ground_compliance: str = "asphalt_concrete",
    ) -> None:
        self.shake_intensity = max(0.0, float(shake_intensity))
        self.damping_factor = max(0.1, float(damping_factor))
        if ground_compliance not in GROUND_COMPLIANCE_PROFILES:
            ground_compliance = "asphalt_concrete"
        self.ground_compliance = ground_compliance
        self.ground_profile = GROUND_COMPLIANCE_PROFILES[ground_compliance]

    def compute_impacts(
        self,
        anchor_report: GravitationalAnchorReport,
        frame_count: int = 24,
        fps: float = 24.0,
        movement_velocity_mps: float = 3.5,
        shake_mode: str = "simulate_impact_shake",
    ) -> HeavyImpactReport:
        frame_count = max(1, int(frame_count))
        fps = max(1.0, float(fps))
        v_horiz = max(0.0, float(movement_velocity_mps))

        mass_kg = anchor_report.mass_kg
        tonnage = anchor_report.total_tonnage
        height_m = anchor_report.character_height_m
        cadence_hz = anchor_report.stride_cadence_hz

        # Effective mass decelerated on each heel-strike (~28% of body mass + downward drop)
        effective_mass_kg = mass_kg * 0.28

        # Vertical heel-strike descent velocity scales with height, gravity, and stride speed
        if v_horiz <= 0.02:
            v_vert = 0.0
        else:
            step_drop_m = max(0.04, height_m * 0.055)
            v_vert = math.sqrt(2.0 * anchor_report.effective_gravity_mps2 * step_drop_m) + (0.28 * v_horiz)

        v_impact_total = math.sqrt((0.35 * v_horiz) ** 2 + (v_vert ** 2))
        kinetic_energy_j = 0.5 * effective_mass_kg * (v_impact_total ** 2)
        kinetic_energy_kj = kinetic_energy_j / 1000.0

        # Stopping distance determined by ground sink + soft-tissue/sole compression
        stopping_dist_m = max(
            0.012,
            (anchor_report.estimated_ground_sink_mm / 1000.0) + (height_m * 0.008),
        )
        # Peak dynamic impact force (static weight transfer + kinetic deceleration)
        peak_force_n = (mass_kg * anchor_report.effective_gravity_mps2 * 1.15) + (
            kinetic_energy_j / stopping_dist_m
        )

        # Ground Peak Particle Velocity (PPV mm/s) empirical scaled-distance law at 5m
        # PPV = k * (D / sqrt(E_kJ))^(-1.6)
        distance_m = max(2.5, height_m * 0.85)
        if kinetic_energy_kj > 0.01:
            scaled_dist = distance_m / math.sqrt(kinetic_energy_kj)
            ppv_mm_s = min(450.0, 22.0 * (max(0.08, scaled_dist) ** -1.35))
        else:
            ppv_mm_s = 0.0

        # Rigid surfaces transmit seismic waves farther; soft soil absorbs locally
        transmissibility = min(1.5, max(0.45, math.log10(self.ground_profile["youngs_modulus_mpa"]) / 3.2))
        ppv_mm_s *= transmissibility

        # Shockwave perceptible radius (threshold ~2.5 mm/s structural tremor)
        if ppv_mm_s > 0.5:
            shockwave_radius_m = min(650.0, distance_m * ((ppv_mm_s / 2.5) ** (1.0 / 1.35)))
        else:
            shockwave_radius_m = 0.0

        # Environmental dust & plaster vibration normalized 0..1
        dust_plume_density = min(
            1.0,
            (ppv_mm_s / 65.0) * (0.65 + 4.5 * self.ground_profile["sink_coefficient"]),
        )
        plaster_spall_intensity = min(1.0, ppv_mm_s / 55.0)

        # Heavy footsteps resonate lower in sub-bass frequencies (16 Hz – 48 Hz)
        sub_bass_hz = max(14.0, min(55.0, 48.0 - 7.5 * math.log10(max(1.0, tonnage + 1.0))))

        # Detect strike frames from stride cadence
        strike_times: List[Tuple[float, str]] = []
        if cadence_hz > 0.0 and v_horiz > 0.02:
            step_interval = 1.0 / cadence_hz
            duration = frame_count / fps
            # First heel-strike early in the shot so impact physics are immediately visible
            t_strike = min(0.08, step_interval * 0.15)
            step_idx = 0
            while t_strike <= duration + 1e-6:
                foot = "left" if (step_idx % 2 == 0) else "right"
                strike_times.append((t_strike, foot))
                t_strike += step_interval
                step_idx += 1

        # Damped oscillator parameters for camera micro-shake
        omega = 2.0 * math.pi * min(14.0, max(5.5, 11.0 - 1.2 * math.log10(max(1.0, tonnage + 1.0))))
        decay_rate = 6.5 * self.damping_factor

        # Base shake amplitude in pixels (calibrated for ~1080p equivalent visual scale)
        raw_amp_px = min(22.0, (ppv_mm_s ** 0.52) * 1.45) * self.shake_intensity
        if shake_mode == "stabilize_excess_jitter":
            raw_amp_px *= 0.25
        elif shake_mode == "metadata_only":
            raw_amp_px *= 1.0

        frame_telemetry: List[Dict[str, Any]] = []
        max_disp_px = 0.0

        for idx in range(frame_count):
            t = idx / fps
            dx_total = 0.0
            dy_total = 0.0
            roll_total = 0.0
            zoom_total = 0.0
            is_strike = False
            strike_foot = "none"
            local_dust = 0.0
            local_plaster = 0.0

            for s_time, foot in strike_times:
                dt = t - s_time
                if 0.0 <= dt < (1.5 / max(0.3, self.damping_factor)):
                    if dt < (1.0 / fps) * 1.05:
                        is_strike = True
                        strike_foot = foot

                    envelope = math.exp(-decay_rate * dt)
                    # Downward initial jolt followed by heavily damped vertical/lateral tremor
                    foot_sign = -1.0 if foot == "left" else 1.0
                    dy_total += raw_amp_px * envelope * (
                        0.75 * math.cos(omega * dt) + 0.35 * math.sin(omega * 1.85 * dt)
                    )
                    dx_total += (raw_amp_px * 0.42 * foot_sign) * envelope * math.sin(omega * 1.3 * dt)
                    roll_total += (0.045 * raw_amp_px * foot_sign) * envelope * math.sin(omega * 0.95 * dt)
                    zoom_total += (0.0008 * raw_amp_px) * envelope * math.exp(-3.0 * dt)

                    local_dust = max(local_dust, dust_plume_density * math.exp(-1.8 * dt))
                    local_plaster = max(local_plaster, plaster_spall_intensity * math.exp(-3.2 * dt))

            disp_mag = math.hypot(dx_total, dy_total)
            max_disp_px = max(max_disp_px, disp_mag)

            frame_telemetry.append(
                asdict(
                    FrameImpactTelemetry(
                        frame_index=idx,
                        time_sec=round(t, 4),
                        is_impact_strike=is_strike,
                        impact_foot=strike_foot,
                        kinetic_energy_joules=round(kinetic_energy_j if is_strike else 0.0, 2),
                        peak_impact_force_newtons=round(peak_force_n if is_strike else 0.0, 2),
                        shockwave_radius_m=round(shockwave_radius_m, 2),
                        ground_ppv_mm_s=round(ppv_mm_s * (local_plaster / max(1e-5, plaster_spall_intensity)) if plaster_spall_intensity > 0 else 0.0, 3),
                        dust_plume_intensity=round(local_dust, 4),
                        plaster_vibration_intensity=round(local_plaster, 4),
                        camera_dx_px=round(dx_total, 3),
                        camera_dy_px=round(dy_total, 3),
                        camera_roll_deg=round(roll_total, 4),
                        camera_zoom_pulse=round(zoom_total, 6),
                    )
                )
            )

        impact_prompt_directives = (
            f"SEISMIC FOOTSTEP IMPACT ({kinetic_energy_kj:,.1f} kJ per step, {peak_force_n / 1e6:.2f} MN peak load, "
            f"{ppv_mm_s:.1f} mm/s ground PPV): radiating floor shockwave within {shockwave_radius_m:.1f}m, "
            f"kicked-up ground dust burst (intensity {dust_plume_density:.2f}), ceiling plaster/debris micro-vibration "
            f"(intensity {plaster_spall_intensity:.2f}), damped sub-bass ({sub_bass_hz:.0f} Hz) camera impact tremor."
        )

        return HeavyImpactReport(
            mass_kg=round(mass_kg, 2),
            total_tonnage=round(tonnage, 4),
            movement_velocity_mps=round(v_horiz, 3),
            vertical_strike_velocity_mps=round(v_vert, 3),
            effective_struck_mass_kg=round(effective_mass_kg, 2),
            footstep_kinetic_energy_joules=round(kinetic_energy_j, 2),
            footstep_kinetic_energy_kj=round(kinetic_energy_kj, 3),
            peak_impact_force_newtons=round(peak_force_n, 2),
            seismic_ppv_at_5m_mm_s=round(ppv_mm_s, 3),
            shockwave_radius_m=round(shockwave_radius_m, 2),
            dust_plume_density=round(dust_plume_density, 4),
            plaster_spall_intensity=round(plaster_spall_intensity, 4),
            sub_bass_rumble_hz=round(sub_bass_hz, 2),
            shake_mode=shake_mode,
            shake_intensity=round(self.shake_intensity, 3),
            damping_factor=round(self.damping_factor, 3),
            max_camera_displacement_px=round(max_disp_px, 3),
            frame_telemetry=frame_telemetry,
            impact_prompt_directives=impact_prompt_directives,
        )

    @torch.no_grad()
    def apply_camera_impact_shake(
        self,
        images: Optional[torch.Tensor],
        impact_report: HeavyImpactReport,
        shake_mode: str = "simulate_impact_shake",
    ) -> Optional[torch.Tensor]:
        """
        Applies physically damped camera micro-shake (or gentle temporal stabilization)
        to a ComfyUI IMAGE tensor of shape [B, H, W, C] in float32 [0, 1].
        Uses reflection padding so edges never expose black bars.
        """
        if images is None or shake_mode == "metadata_only":
            return images

        if not isinstance(images, torch.Tensor) or images.ndim != 4:
            return images

        batch, height, width, channels = images.shape
        if batch == 0 or height < 4 or width < 4:
            return images

        device = images.device
        dtype = images.dtype
        work = images.to(dtype=torch.float32)

        if shake_mode == "stabilize_excess_jitter" and batch >= 3:
            # Temporal 3-tap weighted stabilization to calm high-frequency AI camera jitter
            # while retaining heavy low-frequency impact thuds.
            prev_frames = torch.cat([work[:1], work[:-1]], dim=0)
            next_frames = torch.cat([work[1:], work[-1:]], dim=0)
            stabilized = (0.20 * prev_frames) + (0.60 * work) + (0.20 * next_frames)
            work = stabilized

        # Convert [B, H, W, C] -> [B, C, H, W] for affine_grid / grid_sample
        nchw = work.permute(0, 3, 1, 2).contiguous()

        # Scale pixel shake relative to 1080p reference resolution
        res_scale = max(height, width) / 1080.0
        telemetry = impact_report.frame_telemetry

        theta = torch.zeros((batch, 2, 3), device=device, dtype=torch.float32)
        for b in range(batch):
            t_entry = telemetry[b % len(telemetry)]
            dx_px = float(t_entry["camera_dx_px"]) * res_scale
            dy_px = float(t_entry["camera_dy_px"]) * res_scale
            roll_rad = math.radians(float(t_entry["camera_roll_deg"]))
            zoom_pulse = float(t_entry["camera_zoom_pulse"])

            # Slight overscan crop (1 + small margin) + zoom pulse hides edge motion
            scale = 1.0 / (1.0 + max(0.002, zoom_pulse + (0.0015 * self.shake_intensity)))
            cos_r = math.cos(roll_rad) * scale
            sin_r = math.sin(roll_rad) * scale

            # Normalized coordinates in [-1, 1] => 2 pixels per width/height
            tx = (2.0 * dx_px) / max(1.0, float(width))
            ty = (2.0 * dy_px) / max(1.0, float(height))

            theta[b, 0, 0] = cos_r
            theta[b, 0, 1] = -sin_r
            theta[b, 0, 2] = tx
            theta[b, 1, 0] = sin_r
            theta[b, 1, 1] = cos_r
            theta[b, 1, 2] = ty

        grid = F.affine_grid(theta, size=nchw.size(), align_corners=False)
        warped = F.grid_sample(
            nchw,
            grid,
            mode="bilinear",
            padding_mode="reflection",
            align_corners=False,
        )

        out = warped.permute(0, 2, 3, 1).clamp(0.0, 1.0).to(dtype=dtype)
        return out