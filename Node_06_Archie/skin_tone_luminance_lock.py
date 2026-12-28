# FILENAME: skin_tone_luminance_lock.py
"""
Titanus Engine — Node 6 ('Archie Boom') Module B: Skin Tone & Luminance Lock
Reads locked skin_tone_hex from upstream identity telemetry and enforces strict
melanin-luminance and color-histogram clamping across sequential frames so rich
skin tones never randomly wash out, brighten, or shift hue under changing occlusion.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional, Tuple

import torch


_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


@dataclass
class SkinLockTarget:
    """Perceptual melanin & chromaticity anchor derived from skin_tone_hex."""
    skin_tone_hex: str
    srgb: Tuple[float, float, float]
    lab_l: float
    lab_a: float
    lab_b: float
    chroma_ab: float
    hue_angle_deg: float
    luminance_floor: float
    luminance_ceiling: float
    chroma_tolerance: float
    hue_tolerance_deg: float


def parse_hex_to_srgb(skin_tone_hex: str, fallback: str = "#8D5524") -> Tuple[str, Tuple[float, float, float]]:
    """Validate and convert #RRGGBB hex string into normalized sRGB [0, 1]."""
    candidate = (skin_tone_hex or "").strip()
    match = _HEX_RE.match(candidate)
    if not match:
        match = _HEX_RE.match(fallback)
    hex_digits = match.group(1).upper()
    r = int(hex_digits[0:2], 16) / 255.0
    g = int(hex_digits[2:4], 16) / 255.0
    b = int(hex_digits[4:6], 16) / 255.0
    return f"#{hex_digits}", (r, g, b)


def srgb_to_linear(rgb: torch.Tensor) -> torch.Tensor:
    rgb = rgb.clamp(0.0, 1.0)
    return torch.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(lin: torch.Tensor) -> torch.Tensor:
    lin = lin.clamp(0.0, 1.0)
    return torch.where(lin <= 0.0031308, lin * 12.92, 1.055 * (lin ** (1.0 / 2.4)) - 0.055)


def srgb_to_lab(rgb: torch.Tensor) -> torch.Tensor:
    """
    Convert sRGB tensor (..., 3) in [0, 1] to CIE L*a*b* (D65).
    L* in [0, 100], a* and b* roughly in [-128, 127].
    """
    lin = srgb_to_linear(rgb)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]

    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b) / 1.00000
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    delta = 6.0 / 29.0
    thresh = delta ** 3
    slope = 1.0 / (3.0 * (delta ** 2))
    offset = 4.0 / 29.0

    def f(t: torch.Tensor) -> torch.Tensor:
        t_safe = t.clamp(min=0.0)
        return torch.where(t_safe > thresh, t_safe.clamp(min=1e-8) ** (1.0 / 3.0), slope * t_safe + offset)

    fx, fy, fz = f(x), f(y), f(z)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b_ch = 200.0 * (fy - fz)
    return torch.stack([L, a, b_ch], dim=-1)


def lab_to_srgb(lab: torch.Tensor) -> torch.Tensor:
    """Convert CIE L*a*b* (D65) tensor (..., 3) back to sRGB [0, 1]."""
    L, a, b_ch = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16.0) / 116.0
    fx = a / 500.0 + fy
    fz = fy - b_ch / 200.0

    delta = 6.0 / 29.0
    coeff = 3.0 * (delta ** 2)
    offset = 4.0 / 29.0

    def f_inv(t: torch.Tensor) -> torch.Tensor:
        return torch.where(t > delta, t ** 3, coeff * (t - offset))

    x = 0.95047 * f_inv(fx)
    y = 1.00000 * f_inv(fy)
    z = 1.08883 * f_inv(fz)

    r_lin = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
    g_lin = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
    b_lin = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z

    lin = torch.stack([r_lin, g_lin, b_lin], dim=-1)
    return linear_to_srgb(lin)


class SkinToneLuminanceLock:
    """
    Enforces melanin-luminance preservation and perceptual color-histogram clamping
    anchored to upstream identity `skin_tone_hex`.
    """

    def __init__(
        self,
        skin_tone_hex: str,
        lock_strength: float = 0.90,
        allow_shadow_depth: float = 18.0,
        allow_highlight_headroom: float = 9.0,
    ) -> None:
        self.lock_strength = max(0.0, min(1.0, float(lock_strength)))
        self.allow_shadow_depth = max(4.0, float(allow_shadow_depth))
        self.allow_highlight_headroom = max(2.0, float(allow_highlight_headroom))
        self.target = self._build_target(skin_tone_hex)

    def _build_target(self, skin_tone_hex: str) -> SkinLockTarget:
        norm_hex, srgb = parse_hex_to_srgb(skin_tone_hex)
        rgb_t = torch.tensor(srgb, dtype=torch.float32).view(1, 3)
        lab = srgb_to_lab(rgb_t).squeeze(0)
        L_val = float(lab[0].item())
        a_val = float(lab[1].item())
        b_val = float(lab[2].item())

        chroma = math.sqrt(a_val * a_val + b_val * b_val)
        hue_deg = (math.degrees(math.atan2(b_val, a_val)) + 360.0) % 360.0

        melanin_richness = max(0.0, min(1.0, (70.0 - L_val) / 45.0))
        headroom = self.allow_highlight_headroom * (1.0 - 0.35 * melanin_richness)
        floor_l = max(5.0, L_val - self.allow_shadow_depth)
        ceil_l = min(92.0, L_val + headroom)

        return SkinLockTarget(
            skin_tone_hex=norm_hex,
            srgb=tuple(round(c, 4) for c in srgb),
            lab_l=round(L_val, 3),
            lab_a=round(a_val, 3),
            lab_b=round(b_val, 3),
            chroma_ab=round(chroma, 3),
            hue_angle_deg=round(hue_deg, 2),
            luminance_floor=round(floor_l, 3),
            luminance_ceiling=round(ceil_l, 3),
            chroma_tolerance=round(max(6.0, chroma * 0.28), 3),
            hue_tolerance_deg=14.0,
        )

    def estimate_skin_mask(
        self,
        lab: torch.Tensor,
        srgb: torch.Tensor,
        foreground_mask: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:
        """
        Compute soft skin probability mask (B, H, W) in [0, 1] combining perceptual
        Lab distance to the target skin tone and YCbCr skin-locus gating.
        """
        B, H, W, _ = lab.shape
        device = lab.device

        da = lab[..., 1] - self.target.lab_a
        db = lab[..., 2] - self.target.lab_b
        dL = lab[..., 0] - self.target.lab_l

        dist_ab = torch.sqrt(da * da + db * db + 1e-6)
        dist_l = torch.abs(dL)
        chroma_gate = torch.exp(-0.5 * (dist_ab / max(12.0, self.target.chroma_tolerance * 1.4)) ** 2)
        luma_gate = torch.exp(-0.5 * (dist_l / 28.0) ** 2)

        r, g, b = srgb[..., 0] * 255.0, srgb[..., 1] * 255.0, srgb[..., 2] * 255.0
        cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
        cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b
        cb_ok = torch.exp(-0.5 * ((cb - 105.0).clamp(min=0.0) / 14.0) ** 2) * torch.exp(
            -0.5 * ((72.0 - cb).clamp(min=0.0) / 14.0) ** 2
        )
        cr_ok = torch.exp(-0.5 * ((cr - 175.0).clamp(min=0.0) / 14.0) ** 2) * torch.exp(
            -0.5 * ((130.0 - cr).clamp(min=0.0) / 14.0) ** 2
        )

        mask = (chroma_gate * luma_gate * cb_ok * cr_ok).clamp(0.0, 1.0)

        if foreground_mask is not None:
            fg = foreground_mask.to(device=device, dtype=torch.float32)
            if fg.ndim == 2:
                fg = fg.unsqueeze(0)
            if fg.shape[1:] != (H, W):
                fg = torch.nn.functional.interpolate(
                    fg.unsqueeze(1), size=(H, W), mode="bilinear", align_corners=False
                ).squeeze(1)
            if fg.shape[0] == 1 and B > 1:
                fg = fg.expand(B, -1, -1)
            mask = mask * fg.clamp(0.0, 1.0)

        return mask

    def _soft_clamp_band(
        self,
        values: torch.Tensor,
        low: float,
        high: float,
        knee: float = 3.0,
    ) -> torch.Tensor:
        """Smoothly compress values outside [low, high] without harsh posterization."""
        above = values > high
        below = values < low
        clamped_high = high + knee * torch.tanh((values - high) / knee)
        clamped_low = low - knee * torch.tanh((low - values) / knee)
        out = torch.where(above, clamped_high, values)
        out = torch.where(below, clamped_low, out)
        return out

    def apply_skin_tone_lock(
        self,
        images: torch.Tensor,
        foreground_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, Dict[str, Any]]:
        """
        Clamp skin luminance and align perceptual a*/b* color histograms across frames
        in (B, H, W, C) image tensor.
        """
        if images.ndim != 4:
            raise ValueError(f"Expected 4D ComfyUI IMAGE tensor (B, H, W, C), got shape {tuple(images.shape)}")

        if self.lock_strength <= 0.0:
            return images, {"applied": False, "reason": "lock_strength=0"}

        dtype = images.dtype
        work = images.to(torch.float32).clamp(0.0, 1.0)
        rgb = work[..., :3]
        lab = srgb_to_lab(rgb)
        skin_mask = self.estimate_skin_mask(lab, rgb, foreground_mask=foreground_mask)

        B = work.shape[0]
        target_L = self.target.lab_l
        target_a = self.target.lab_a
        target_b = self.target.lab_b
        target_hue_rad = math.radians(self.target.hue_angle_deg)
        hue_tol_rad = math.radians(self.target.hue_tolerance_deg)

        locked_lab = lab.clone()
        frame_l_means = []
        frame_l_locked = []
        frame_hue_drifts = []

        for i in range(B):
            m = skin_mask[i]
            weight_sum = float(m.sum().item())
            L_i = lab[i, :, :, 0]
            a_i = lab[i, :, :, 1]
            b_i = lab[i, :, :, 2]

            if weight_sum < 16.0:
                frame_l_means.append(round(target_L, 2))
                frame_l_locked.append(round(target_L, 2))
                frame_hue_drifts.append(0.0)
                continue

            m_norm = m / (weight_sum + 1e-8)
            mean_L = float((L_i * m_norm).sum().item())
            mean_a = float((a_i * m_norm).sum().item())
            mean_b = float((b_i * m_norm).sum().item())
            frame_l_means.append(round(mean_L, 2))

            l_shift = (target_L - mean_L) * (0.65 * self.lock_strength)
            L_adj = L_i + l_shift
            L_clamped = self._soft_clamp_band(
                L_adj,
                low=self.target.luminance_floor,
                high=self.target.luminance_ceiling,
                knee=2.5,
            )

            var_a = float((((a_i - mean_a) ** 2) * m_norm).sum().item())
            var_b = float((((b_i - mean_b) ** 2) * m_norm).sum().item())
            std_a = math.sqrt(max(1e-4, var_a))
            std_b = math.sqrt(max(1e-4, var_b))

            target_std = max(3.5, min(11.0, self.target.chroma_ab * 0.25))
            scale_a = max(0.75, min(1.25, target_std / std_a))
            scale_b = max(0.75, min(1.25, target_std / std_b))

            a_hist = target_a + (a_i - mean_a) * (1.0 + 0.5 * (scale_a - 1.0))
            b_hist = target_b + (b_i - mean_b) * (1.0 + 0.5 * (scale_b - 1.0))

            chroma = torch.sqrt(a_hist * a_hist + b_hist * b_hist + 1e-6)
            hue = torch.atan2(b_hist, a_hist)
            hue_diff = torch.atan2(torch.sin(hue - target_hue_rad), torch.cos(hue - target_hue_rad))
            hue_diff_clamped = self._soft_clamp_band(hue_diff, -hue_tol_rad, hue_tol_rad, knee=0.06)
            hue_final = target_hue_rad + hue_diff_clamped

            chroma_clamped = self._soft_clamp_band(
                chroma,
                low=max(2.0, self.target.chroma_ab - self.target.chroma_tolerance),
                high=self.target.chroma_ab + self.target.chroma_tolerance,
                knee=2.5,
            )

            a_final = chroma_clamped * torch.cos(hue_final)
            b_final = chroma_clamped * torch.sin(hue_final)

            blend = (m * self.lock_strength).unsqueeze(-1)
            candidate_lab = torch.stack([L_clamped, a_final, b_final], dim=-1)
            locked_lab[i] = lab[i] * (1.0 - blend) + candidate_lab * blend

            new_mean_L = float((locked_lab[i, :, :, 0] * m_norm).sum().item())
            raw_hue_deg = (math.degrees(math.atan2(mean_b, mean_a)) + 360.0) % 360.0
            ang_err = ((raw_hue_deg - self.target.hue_angle_deg + 180.0) % 360.0) - 180.0
            frame_l_locked.append(round(new_mean_L, 2))
            frame_hue_drifts.append(round(abs(ang_err), 2))

        if B > 1 and self.lock_strength > 0.1:
            seq_mean_L = locked_lab[..., 0].mean(dim=0, keepdim=True)
            temporal_w = 0.25 * self.lock_strength * skin_mask.unsqueeze(-1)
            locked_lab[..., 0:1] = locked_lab[..., 0:1] * (1.0 - temporal_w) + seq_mean_L.unsqueeze(-1) * temporal_w

        out_rgb = lab_to_srgb(locked_lab).clamp(0.0, 1.0)
        if work.shape[-1] > 3:
            out = torch.cat([out_rgb, work[..., 3:]], dim=-1)
        else:
            out = out_rgb

        telemetry = {
            "applied": True,
            "target": asdict(self.target),
            "lock_strength": self.lock_strength,
            "pre_skin_L_means": frame_l_means,
            "post_skin_L_means": frame_l_locked,
            "detected_hue_drift_deg": frame_hue_drifts,
        }
        return out.to(dtype), telemetry

    def build_skin_conditioning_text(self) -> str:
        """Emit explicit melanin-lock tokens for Node 7 ('Rufus Luma')."""
        t = self.target
        return (
            f"[SKIN_MELANIN_LOCK] hex={t.skin_tone_hex} "
            f"Lab=({t.lab_l:.1f},{t.lab_a:.1f},{t.lab_b:.1f}) "
            f"L_band=[{t.luminance_floor:.1f},{t.luminance_ceiling:.1f}] "
            f"hue={t.hue_angle_deg:.1f}deg preserve_melanin_richness, no_skin_washout"
        )