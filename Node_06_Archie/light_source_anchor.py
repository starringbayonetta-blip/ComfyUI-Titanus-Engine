# FILENAME: light_source_anchor.py
"""
Titanus Engine — Node 6 ('Archie Boom') Module A: Light Source Anchor
Locks fixed 3D directional light coordinates, Kelvin color temperature, and
dynamic body-mass occlusion shadow trajectories across sequential frames to
eliminate random shadow jumping ("disco flicker").
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple

import torch


@dataclass(frozen=True)
class LightSourceSpec:
    """Immutable 3D specification for a locked scene light source."""
    name: str
    category: str
    position_xyz: Tuple[float, float, float]
    target_xyz: Tuple[float, float, float]
    kelvin: int
    intensity: float
    physical_radius_m: float
    cast_shadows: bool = True
    ambient_fill: float = 0.18

    def direction_vector(self) -> Tuple[float, float, float]:
        """Unit vector pointing from target toward the light source."""
        dx = self.position_xyz[0] - self.target_xyz[0]
        dy = self.position_xyz[1] - self.target_xyz[1]
        dz = self.position_xyz[2] - self.target_xyz[2]
        mag = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-8
        return (dx / mag, dy / mag, dz / mag)

    def distance_to_target(self) -> float:
        dx = self.position_xyz[0] - self.target_xyz[0]
        dy = self.position_xyz[1] - self.target_xyz[1]
        dz = self.position_xyz[2] - self.target_xyz[2]
        return math.sqrt(dx * dx + dy * dy + dz * dz)


@dataclass
class FrameLightingState:
    """Resolved per-frame lighting and occlusion telemetry."""
    frame_index: int
    body_mass_scale: float
    occlusion_ratio: float
    effective_intensity: float
    shadow_azimuth_deg: float
    shadow_elevation_deg: float
    shadow_length_ratio: float
    penumbra_softness: float
    kelvin: int
    light_rgb: Tuple[float, float, float]
    stabilized_luma_gain: float


# Fixed canonical presets anchored in right-handed 3D meter space:
# X: -left / +right, Y: +up (floor at 0.0), Z: +toward camera / -into background.
LIGHT_PRESET_RIGS: Dict[str, List[LightSourceSpec]] = {
    "indoor_overhead_bulb": [
        LightSourceSpec(
            name="ceiling_primary_bulb",
            category="indoor_overhead_bulb",
            position_xyz=(0.0, 2.55, 0.35),
            target_xyz=(0.0, 1.05, 0.0),
            kelvin=2900,
            intensity=1.00,
            physical_radius_m=0.14,
            cast_shadows=True,
            ambient_fill=0.20,
        ),
    ],
    "bedside_floor_lamp": [
        LightSourceSpec(
            name="practical_bedside_lamp",
            category="bedside_floor_lamp",
            position_xyz=(-1.35, 1.15, 0.75),
            target_xyz=(0.0, 1.00, 0.0),
            kelvin=2500,
            intensity=0.92,
            physical_radius_m=0.22,
            cast_shadows=True,
            ambient_fill=0.16,
        ),
    ],
    "natural_window_light": [
        LightSourceSpec(
            name="north_window_sky_key",
            category="natural_window_light",
            position_xyz=(2.60, 1.75, 1.10),
            target_xyz=(0.0, 1.05, 0.0),
            kelvin=5600,
            intensity=1.05,
            physical_radius_m=0.85,
            cast_shadows=True,
            ambient_fill=0.28,
        ),
    ],
    "streetlamp": [
        LightSourceSpec(
            name="exterior_streetlamp_pole",
            category="streetlamp",
            position_xyz=(-2.10, 3.40, -1.40),
            target_xyz=(0.0, 1.05, 0.0),
            kelvin=2200,
            intensity=0.85,
            physical_radius_m=0.28,
            cast_shadows=True,
            ambient_fill=0.12,
        ),
    ],
    "mixed_indoor_evening": [
        LightSourceSpec(
            name="ceiling_warm_fixture",
            category="indoor_overhead_bulb",
            position_xyz=(0.25, 2.50, 0.45),
            target_xyz=(0.0, 1.05, 0.0),
            kelvin=3000,
            intensity=0.72,
            physical_radius_m=0.18,
            cast_shadows=True,
            ambient_fill=0.18,
        ),
        LightSourceSpec(
            name="corner_floor_lamp",
            category="bedside_floor_lamp",
            position_xyz=(-1.55, 1.45, 0.65),
            target_xyz=(0.0, 1.00, 0.0),
            kelvin=2400,
            intensity=0.48,
            physical_radius_m=0.26,
            cast_shadows=False,
            ambient_fill=0.14,
        ),
    ],
}


def kelvin_to_rgb(kelvin: int) -> Tuple[float, float, float]:
    """
    Convert correlated color temperature (1000K - 12000K) to normalized sRGB [0, 1].
    Uses Tanner Helland Planckian locus approximation with energy normalization.
    """
    temp = max(1000.0, min(12000.0, float(kelvin))) / 100.0

    if temp <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(temp) - 161.1195681661
        if temp <= 19.0:
            b = 0.0
        else:
            b = 138.5177312231 * math.log(temp - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((temp - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((temp - 60.0) ** -0.0755148492)
        b = 255.0

    rgb = [max(0.0, min(255.0, c)) / 255.0 for c in (r, g, b)]
    peak = max(rgb) + 1e-8
    return (round(rgb[0] / peak, 4), round(rgb[1] / peak, 4), round(rgb[2] / peak, 4))


class LightSourceAnchor:
    """
    Locks fixed 3D scene illumination and computes physically continuous,
    flicker-free shadow casting and light occlusion as character body mass expands.
    """

    def __init__(
        self,
        preset: str = "indoor_overhead_bulb",
        kelvin_override: Optional[int] = None,
        custom_xyz: Optional[Tuple[float, float, float]] = None,
        shadow_softness: float = 0.45,
        occlusion_strength: float = 0.75,
        flicker_damping: float = 0.85,
    ) -> None:
        self.preset = preset
        self.shadow_softness = max(0.05, min(1.0, float(shadow_softness)))
        self.occlusion_strength = max(0.0, min(1.5, float(occlusion_strength)))
        self.flicker_damping = max(0.0, min(1.0, float(flicker_damping)))
        self.lights = self._resolve_lights(preset, kelvin_override, custom_xyz)

    def _resolve_lights(
        self,
        preset: str,
        kelvin_override: Optional[int],
        custom_xyz: Optional[Tuple[float, float, float]],
    ) -> List[LightSourceSpec]:
        if preset == "custom_3d" and custom_xyz is not None:
            k = int(kelvin_override) if kelvin_override else 3000
            return [
                LightSourceSpec(
                    name="custom_locked_key",
                    category="custom_3d",
                    position_xyz=(float(custom_xyz[0]), float(custom_xyz[1]), float(custom_xyz[2])),
                    target_xyz=(0.0, 1.05, 0.0),
                    kelvin=k,
                    intensity=1.0,
                    physical_radius_m=max(0.08, self.shadow_softness * 0.45),
                    cast_shadows=True,
                    ambient_fill=0.18,
                )
            ]

        base_lights = LIGHT_PRESET_RIGS.get(preset, LIGHT_PRESET_RIGS["indoor_overhead_bulb"])
        resolved: List[LightSourceSpec] = []
        for idx, spec in enumerate(base_lights):
            k = int(kelvin_override) if (kelvin_override and idx == 0) else spec.kelvin
            pos = custom_xyz if (custom_xyz is not None and preset == "custom_3d" and idx == 0) else spec.position_xyz
            resolved.append(
                LightSourceSpec(
                    name=spec.name,
                    category=spec.category,
                    position_xyz=pos,
                    target_xyz=spec.target_xyz,
                    kelvin=k,
                    intensity=spec.intensity,
                    physical_radius_m=max(spec.physical_radius_m, self.shadow_softness * 0.35),
                    cast_shadows=spec.cast_shadows,
                    ambient_fill=spec.ambient_fill,
                )
            )
        return resolved

    def _compute_single_frame_occlusion(
        self,
        primary: LightSourceSpec,
        body_mass_scale: float,
        character_center_xyz: Tuple[float, float, float] = (0.0, 1.0, 0.0),
    ) -> Tuple[float, float, float, float, float]:
        """
        Compute analytic solid-angle light occlusion and floor/wall shadow projection
        from an expanding volumetric ellipsoid centered on the character.
        """
        mass = max(0.25, float(body_mass_scale))
        effective_radius_m = 0.28 * (mass ** (1.0 / 3.0))

        lx, ly, lz = primary.position_xyz
        cx, cy, cz = character_center_xyz
        vx, vy, vz = lx - cx, ly - cy, lz - cz
        dist = math.sqrt(vx * vx + vy * vy + vz * vz) + 1e-6

        sin_body = min(0.98, effective_radius_m / dist)
        solid_angle_fraction = (sin_body ** 2) * self.occlusion_strength
        proximity_boost = min(1.35, 1.8 / max(0.65, dist))
        occlusion_ratio = max(0.0, min(0.72, solid_angle_fraction * proximity_boost * 1.65))

        sx, sy, sz = -vx / dist, -vy / dist, -vz / dist
        azimuth_rad = math.atan2(sz, sx)
        azimuth_deg = (math.degrees(azimuth_rad) + 360.0) % 360.0

        horiz = math.sqrt(sx * sx + sz * sz) + 1e-6
        elevation_deg = math.degrees(math.atan2(abs(sy), horiz))

        tan_elev = max(0.22, math.tan(math.radians(max(12.0, elevation_deg))))
        shadow_length_ratio = min(3.2, (effective_radius_m / 0.28) / tan_elev)

        penumbra = min(
            1.0,
            max(0.08, self.shadow_softness * 0.65 + (primary.physical_radius_m / dist) * 0.85),
        )
        return occlusion_ratio, azimuth_deg, elevation_deg, shadow_length_ratio, penumbra

    def compute_sequence_trajectory(
        self,
        body_mass_series: List[float],
        character_center_xyz: Tuple[float, float, float] = (0.0, 1.0, 0.0),
    ) -> Dict[str, Any]:
        """
        Generate temporally locked, damped per-frame lighting & shadow states.
        """
        if not body_mass_series:
            body_mass_series = [1.0]

        primary = self.lights[0]
        raw_states: List[FrameLightingState] = []

        total_weight = sum(l.intensity for l in self.lights) + 1e-8
        avg_kelvin = int(round(sum(l.kelvin * l.intensity for l in self.lights) / total_weight))
        blended_rgb = kelvin_to_rgb(avg_kelvin)

        for idx, mass in enumerate(body_mass_series):
            occ, az, el, sh_len, penumbra = self._compute_single_frame_occlusion(
                primary, mass, character_center_xyz
            )
            eff_intensity = max(primary.ambient_fill, primary.intensity * (1.0 - occ))
            raw_states.append(
                FrameLightingState(
                    frame_index=idx,
                    body_mass_scale=round(float(mass), 4),
                    occlusion_ratio=round(occ, 4),
                    effective_intensity=round(eff_intensity, 4),
                    shadow_azimuth_deg=round(az, 2),
                    shadow_elevation_deg=round(el, 2),
                    shadow_length_ratio=round(sh_len, 4),
                    penumbra_softness=round(penumbra, 4),
                    kelvin=avg_kelvin,
                    light_rgb=blended_rgb,
                    stabilized_luma_gain=round(eff_intensity / max(1e-4, primary.intensity), 4),
                )
            )

        smoothed_states = self._smooth_trajectory(raw_states)
        return {
            "preset": self.preset,
            "locked_lights": [
                {
                    **asdict(spec),
                    "direction_xyz": tuple(round(v, 4) for v in spec.direction_vector()),
                    "kelvin_rgb": kelvin_to_rgb(spec.kelvin),
                }
                for spec in self.lights
            ],
            "blended_kelvin": avg_kelvin,
            "blended_rgb": blended_rgb,
            "flicker_damping": self.flicker_damping,
            "occlusion_strength": self.occlusion_strength,
            "frame_states": [asdict(s) for s in smoothed_states],
        }

    def _smooth_trajectory(self, states: List[FrameLightingState]) -> List[FrameLightingState]:
        if len(states) <= 1 or self.flicker_damping <= 0.0:
            return states

        alpha = max(0.08, 1.0 - 0.88 * self.flicker_damping)

        def ema_bidir(vals: List[float]) -> List[float]:
            fwd = [vals[0]]
            for v in vals[1:]:
                fwd.append(alpha * v + (1.0 - alpha) * fwd[-1])
            bwd = [fwd[-1]]
            for v in reversed(fwd[:-1]):
                bwd.append(alpha * v + (1.0 - alpha) * bwd[-1])
            bwd.reverse()
            return bwd

        occ_s = ema_bidir([s.occlusion_ratio for s in states])
        int_s = ema_bidir([s.effective_intensity for s in states])
        len_s = ema_bidir([s.shadow_length_ratio for s in states])
        pen_s = ema_bidir([s.penumbra_softness for s in states])
        gain_s = ema_bidir([s.stabilized_luma_gain for s in states])

        out: List[FrameLightingState] = []
        for i, s in enumerate(states):
            out.append(
                FrameLightingState(
                    frame_index=s.frame_index,
                    body_mass_scale=s.body_mass_scale,
                    occlusion_ratio=round(occ_s[i], 4),
                    effective_intensity=round(int_s[i], 4),
                    shadow_azimuth_deg=s.shadow_azimuth_deg,
                    shadow_elevation_deg=s.shadow_elevation_deg,
                    shadow_length_ratio=round(len_s[i], 4),
                    penumbra_softness=round(pen_s[i], 4),
                    kelvin=s.kelvin,
                    light_rgb=s.light_rgb,
                    stabilized_luma_gain=round(gain_s[i], 4),
                )
            )
        return out

    def apply_lighting_and_shadow_anchor(
        self,
        images: torch.Tensor,
        trajectory: Dict[str, Any],
        foreground_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor, Dict[str, Any]]:
        """
        Stabilize frame-to-frame luminance/chromaticity flicker on a ComfyUI IMAGE tensor
        (B, H, W, C in [0, 1]) and apply physically consistent directional lighting/shadowing.
        """
        if images.ndim != 4:
            raise ValueError(f"Expected 4D ComfyUI IMAGE tensor (B, H, W, C), got shape {tuple(images.shape)}")

        device = images.device
        dtype = images.dtype
        work = images.to(torch.float32).clamp(0.0, 1.0)
        B, H, W, _ = work.shape
        frame_states = trajectory["frame_states"]

        luma_weights = torch.tensor([0.2126, 0.7152, 0.0722], device=device, dtype=torch.float32)
        frame_luma = (work[..., :3] * luma_weights).sum(dim=-1)
        per_frame_mean_luma = frame_luma.mean(dim=(1, 2))

        base_luma = per_frame_mean_luma.median() if B > 2 else per_frame_mean_luma[0]
        base_occ = max(1e-4, frame_states[0]["stabilized_luma_gain"])

        expected_gains = torch.tensor(
            [
                frame_states[min(i, len(frame_states) - 1)]["stabilized_luma_gain"] / base_occ
                for i in range(B)
            ],
            device=device,
            dtype=torch.float32,
        )
        target_frame_luma = (base_luma * expected_gains).clamp(0.05, 0.92)

        raw_ratio = (target_frame_luma / (per_frame_mean_luma + 1e-5)).clamp(0.65, 1.45)
        damped_ratio = 1.0 + self.flicker_damping * (raw_ratio - 1.0)
        work = (work * damped_ratio.view(B, 1, 1, 1)).clamp(0.0, 1.0)

        # Temporal chromaticity & Kelvin white-balance anchor
        kelvin_rgb = torch.tensor(trajectory["blended_rgb"], device=device, dtype=torch.float32)
        wb_strength = 0.18 * self.flicker_damping
        frame_mean_rgb = work[..., :3].mean(dim=(1, 2), keepdim=True)
        seq_mean_rgb = frame_mean_rgb.mean(dim=0, keepdim=True)
        chroma_correction = (seq_mean_rgb / (frame_mean_rgb + 1e-4)).clamp(0.85, 1.18)
        kelvin_bias = kelvin_rgb.view(1, 1, 1, 3) / (kelvin_rgb.mean() + 1e-5)
        blended_chroma = (1.0 - wb_strength) * 1.0 + wb_strength * (0.75 * chroma_correction + 0.25 * kelvin_bias)
        work[..., :3] = (work[..., :3] * blended_chroma).clamp(0.0, 1.0)

        # Directional 2D light gradient & dynamic shadow occlusion map
        primary = self.lights[0]
        dx, dy, _ = primary.direction_vector()
        yy = torch.linspace(-1.0, 1.0, H, device=device, dtype=torch.float32).view(1, H, 1)
        xx = torch.linspace(-1.0, 1.0, W, device=device, dtype=torch.float32).view(1, 1, W)

        dir_dot = (xx * dx - yy * dy).clamp(-1.0, 1.0)
        directional_gain = 1.0 + 0.08 * self.flicker_damping * dir_dot

        shadow_maps = []
        for i in range(B):
            st = frame_states[min(i, len(frame_states) - 1)]
            occ = st["occlusion_ratio"]
            sh_len = st["shadow_length_ratio"]
            penumbra = st["penumbra_softness"]

            sh_cx = -dx * 0.22 * sh_len
            sh_cy = 0.35 + max(0.0, dy) * 0.28
            sigma_x = 0.28 + 0.14 * st["body_mass_scale"] ** (1.0 / 3.0) + 0.18 * penumbra
            sigma_y = 0.22 + 0.12 * sh_len + 0.16 * penumbra

            dist_sq = ((xx - sh_cx) / sigma_x) ** 2 + ((yy - sh_cy) / sigma_y) ** 2
            shadow_blob = torch.exp(-0.5 * dist_sq.squeeze(0))

            if foreground_mask is not None:
                fg = foreground_mask[min(i, foreground_mask.shape[0] - 1)].to(device=device, dtype=torch.float32)
                if fg.shape != (H, W):
                    fg = torch.nn.functional.interpolate(
                        fg.unsqueeze(0).unsqueeze(0), size=(H, W), mode="bilinear", align_corners=False
                    ).squeeze(0).squeeze(0)
                bg_weight = 1.0 - 0.72 * fg.clamp(0.0, 1.0)
            else:
                bg_weight = 1.0

            attenuation = 1.0 - (occ * 0.38 * shadow_blob * bg_weight)
            shadow_maps.append(attenuation.clamp(0.45, 1.0))

        shadow_tensor = torch.stack(shadow_maps, dim=0)
        combined_modulation = (directional_gain * shadow_tensor).unsqueeze(-1)
        work[..., :3] = (work[..., :3] * combined_modulation).clamp(0.0, 1.0)

        post_luma = (work[..., :3] * luma_weights).sum(dim=-1).mean(dim=(1, 2))
        pre_std = float(per_frame_mean_luma.std().item()) if B > 1 else 0.0
        post_std = float(post_luma.std().item()) if B > 1 else 0.0

        metrics = {
            "frames_processed": B,
            "pre_luma_temporal_std": round(pre_std, 5),
            "post_luma_temporal_std": round(post_std, 5),
            "flicker_reduction_ratio": round(1.0 - (post_std / (pre_std + 1e-6)), 4) if pre_std > 1e-6 else 1.0,
        }
        return work.to(dtype), shadow_tensor, metrics

    def build_lighting_conditioning_text(self, trajectory: Dict[str, Any]) -> str:
        """Build deterministic prompt conditioning text for Node 7 ('Rufus Luma')."""
        primary = trajectory["locked_lights"][0]
        states = trajectory["frame_states"]
        start_st = states[0]
        end_st = states[-1]

        px, py, pz = primary["position_xyz"]
        return (
            f"[ARCHIE_BOOM_LIGHT_LOCK] fixed_3d_key={primary['category']} "
            f"coords=({px:.2f},{py:.2f},{pz:.2f})m kelvin={trajectory['blended_kelvin']}K "
            f"shadow_azimuth={start_st['shadow_azimuth_deg']:.0f}deg "
            f"shadow_softness={end_st['penumbra_softness']:.2f} "
            f"occlusion_ramp={start_st['occlusion_ratio']:.2f}->{end_st['occlusion_ratio']:.2f} "
            f"zero_shadow_flicker, locked_practical_lighting, continuous_body_mass_occlusion"
        )