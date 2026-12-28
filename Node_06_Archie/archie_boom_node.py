# FILENAME: archie_boom_node.py
"""
Titanus Engine — Node 6: 'Archie Boom' (Lighting & Shadow Flicker Fixer)
Accepts ARIKA_PACING_PACKET from Node 5 ('Arika Mercure'), locks fixed 3D lighting,
computes dynamic body-mass shadow occlusion, enforces melanin-luminance skin locking,
preserves all upstream keys (Rita + Lucy + Minnie + Mina + Arika), and outputs a
synchronized ARCHIE_LIGHTING_PACKET for Node 7 ('Rufus Luma').
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

import torch

try:
    from .light_source_anchor import LIGHT_PRESET_RIGS, LightSourceAnchor
    from .skin_tone_luminance_lock import SkinToneLuminanceLock
except ImportError:
    from light_source_anchor import LIGHT_PRESET_RIGS, LightSourceAnchor
    from skin_tone_luminance_lock import SkinToneLuminanceLock


def _safe_clone_packet(obj: Any) -> Any:
    """
    Deep-clone Python containers (dicts, lists, tuples) while keeping PyTorch tensors
    lightweight so upstream VRAM is never duplicated unnecessarily.
    """
    if isinstance(obj, torch.Tensor):
        return obj
    if isinstance(obj, dict):
        return {k: _safe_clone_packet(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_safe_clone_packet(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_safe_clone_packet(v) for v in obj)
    return copy.deepcopy(obj)


def _deep_find_value(packet: Dict[str, Any], candidate_keys: Tuple[str, ...]) -> Any:
    """Search top-level and known upstream namespaces for the first non-empty match."""
    for key in candidate_keys:
        if key in packet and packet[key] not in (None, "", []):
            return packet[key]

    search_namespaces = (
        "rita",
        "lucy",
        "minnie",
        "mina",
        "arika",
        "arika_mercure",
        "identity",
        "character",
        "telemetry",
        "pacing",
        "anatomy",
        "morph",
        "scene",
    )
    for ns in search_namespaces:
        sub = packet.get(ns)
        if isinstance(sub, dict):
            for key in candidate_keys:
                if key in sub and sub[key] not in (None, "", []):
                    return sub[key]
    return None


def _extract_skin_tone_hex(packet: Dict[str, Any], override: str = "") -> str:
    if override and override.strip():
        return override.strip()
    found = _deep_find_value(
        packet,
        ("skin_tone_hex", "skin_hex", "melanin_hex", "skin_color_hex", "skin_color"),
    )
    if isinstance(found, str) and found.strip():
        return found.strip()
    return "#8D5524"


def _extract_body_mass_series(packet: Dict[str, Any], num_frames: int) -> List[float]:
    """
    Extract per-frame body mass / expansion curve from upstream Minnie/Mina/Arika
    telemetry, interpolating or padding cleanly to match num_frames.
    """
    series = _deep_find_value(
        packet,
        (
            "body_mass_curve",
            "mass_curve",
            "expansion_curve",
            "weight_curve",
            "body_mass_series",
            "morph_curve",
        ),
    )
    if isinstance(series, (list, tuple)) and len(series) > 0:
        vals = [float(v) for v in series]
        if len(vals) == num_frames:
            return vals
        if len(vals) == 1:
            return vals * num_frames
        resampled: List[float] = []
        for i in range(num_frames):
            pos = i * (len(vals) - 1) / max(1, num_frames - 1)
            lo = int(pos)
            hi = min(len(vals) - 1, lo + 1)
            frac = pos - lo
            resampled.append(vals[lo] * (1.0 - frac) + vals[hi] * frac)
        return resampled

    scalar_mass = _deep_find_value(
        packet,
        ("body_mass_scale", "expansion_factor", "body_scale", "mass_scale", "weight_multiplier"),
    )
    end_mass = float(scalar_mass) if scalar_mass is not None else 1.0
    start_mass = _deep_find_value(packet, ("initial_body_mass_scale", "base_body_mass_scale"))
    begin_mass = float(start_mass) if start_mass is not None else 1.0

    if num_frames <= 1 or abs(end_mass - begin_mass) < 1e-4:
        return [end_mass] * max(1, num_frames)

    return [
        begin_mass + (end_mass - begin_mass) * (i / max(1, num_frames - 1))
        for i in range(num_frames)
    ]


def _extract_frame_count(packet: Dict[str, Any], images: Optional[torch.Tensor]) -> int:
    if isinstance(images, torch.Tensor) and images.ndim == 4:
        return int(images.shape[0])
    for key in ("frame_count", "num_frames", "total_frames", "batch_size"):
        val = _deep_find_value(packet, (key,))
        if isinstance(val, (int, float)) and int(val) > 0:
            return int(val)
    return 1


class ArchieBoomNode:
    """
    ComfyUI Node 6 ('Archie Boom') — Lighting & Shadow Flicker Fixer.
    Bridges Node 5 ('Arika Mercure') -> Node 7 ('Rufus Luma').
    """

    PRESET_CHOICES = list(LIGHT_PRESET_RIGS.keys()) + ["custom_3d"]

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "arika_pacing_packet": ("ARIKA_PACING_PACKET",),
                "light_preset": (cls.PRESET_CHOICES, {"default": "indoor_overhead_bulb"}),
                "color_temp_kelvin": ("INT", {"default": 2900, "min": 1800, "max": 10000, "step": 50}),
                "flicker_damping": ("FLOAT", {"default": 0.85, "min": 0.0, "max": 1.0, "step": 0.05}),
                "occlusion_strength": ("FLOAT", {"default": 0.75, "min": 0.0, "max": 1.5, "step": 0.05}),
                "skin_lock_strength": ("FLOAT", {"default": 0.90, "min": 0.0, "max": 1.0, "step": 0.05}),
            },
            "optional": {
                "images": ("IMAGE",),
                "character_mask": ("MASK",),
                "custom_light_x": ("FLOAT", {"default": 0.0, "min": -10.0, "max": 10.0, "step": 0.1}),
                "custom_light_y": ("FLOAT", {"default": 2.5, "min": 0.1, "max": 10.0, "step": 0.1}),
                "custom_light_z": ("FLOAT", {"default": 0.6, "min": -10.0, "max": 10.0, "step": 0.1}),
                "shadow_softness": ("FLOAT", {"default": 0.45, "min": 0.05, "max": 1.0, "step": 0.05}),
                "skin_tone_hex_override": ("STRING", {"default": "", "multiline": False}),
            },
        }

    RETURN_TYPES = ("ARCHIE_LIGHTING_PACKET", "IMAGE", "STRING")
    RETURN_NAMES = ("ARCHIE_LIGHTING_PACKET", "stabilized_images", "lighting_prompt_directive")
    FUNCTION = "process_lighting_and_skin"
    CATEGORY = "Titanus Engine/Node 6 - Archie Boom"

    def process_lighting_and_skin(
        self,
        arika_pacing_packet: Dict[str, Any],
        light_preset: str,
        color_temp_kelvin: int,
        flicker_damping: float,
        occlusion_strength: float,
        skin_lock_strength: float,
        images: Optional[torch.Tensor] = None,
        character_mask: Optional[torch.Tensor] = None,
        custom_light_x: float = 0.0,
        custom_light_y: float = 2.5,
        custom_light_z: float = 0.6,
        shadow_softness: float = 0.45,
        skin_tone_hex_override: str = "",
    ) -> Tuple[Dict[str, Any], torch.Tensor, str]:
        if not isinstance(arika_pacing_packet, dict):
            raise TypeError(
                f"Expected ARIKA_PACING_PACKET dict from Node 5 ('Arika Mercure'), got {type(arika_pacing_packet)}"
            )

        # 1. Preserve and forward ALL upstream keys (Rita + Lucy + Minnie + Mina + Arika)
        packet: Dict[str, Any] = _safe_clone_packet(arika_pacing_packet)

        active_images = images
        packet_image_key: Optional[str] = None
        if active_images is None:
            for candidate in ("images", "frames", "video_frames", "rendered_frames"):
                val = packet.get(candidate)
                if isinstance(val, torch.Tensor) and val.ndim == 4:
                    active_images = val
                    packet_image_key = candidate
                    break

        num_frames = _extract_frame_count(packet, active_images)
        skin_tone_hex = _extract_skin_tone_hex(packet, override=skin_tone_hex_override)
        body_mass_series = _extract_body_mass_series(packet, num_frames=num_frames)

        char_center = _deep_find_value(packet, ("character_center_xyz", "subject_position_xyz"))
        if isinstance(char_center, (list, tuple)) and len(char_center) == 3:
            center_xyz = (float(char_center[0]), float(char_center[1]), float(char_center[2]))
        else:
            center_xyz = (0.0, 1.0, 0.0)

        # 2. Anchor 3D directional lighting & dynamic body-mass shadow occlusion
        light_anchor = LightSourceAnchor(
            preset=light_preset,
            kelvin_override=color_temp_kelvin,
            custom_xyz=(custom_light_x, custom_light_y, custom_light_z),
            shadow_softness=shadow_softness,
            occlusion_strength=occlusion_strength,
            flicker_damping=flicker_damping,
        )
        lighting_trajectory = light_anchor.compute_sequence_trajectory(
            body_mass_series=body_mass_series,
            character_center_xyz=center_xyz,
        )

        # 3. Build strict melanin-luminance & hue-histogram skin lock
        skin_lock = SkinToneLuminanceLock(
            skin_tone_hex=skin_tone_hex,
            lock_strength=skin_lock_strength,
        )

        lighting_metrics: Dict[str, Any] = {"applied": False, "reason": "no_image_tensor_provided"}
        skin_metrics: Dict[str, Any] = {"applied": False, "reason": "no_image_tensor_provided"}
        shadow_map_tensor: Optional[torch.Tensor] = None

        if isinstance(active_images, torch.Tensor) and active_images.ndim == 4:
            lit_images, shadow_map_tensor, lighting_metrics = light_anchor.apply_lighting_and_shadow_anchor(
                images=active_images,
                trajectory=lighting_trajectory,
                foreground_mask=character_mask,
            )
            stabilized_images, skin_metrics = skin_lock.apply_skin_tone_lock(
                images=lit_images,
                foreground_mask=character_mask,
            )
            if packet_image_key is not None:
                packet[packet_image_key] = stabilized_images
            else:
                packet["images"] = stabilized_images
        else:
            stabilized_images = torch.zeros((1, 64, 64, 3), dtype=torch.float32)

        # 4. Build unified conditioning directives for Node 7 ('Rufus Luma')
        light_prompt = light_anchor.build_lighting_conditioning_text(lighting_trajectory)
        skin_prompt = skin_lock.build_skin_conditioning_text()
        combined_directive = f"{light_prompt} | {skin_prompt}"

        archie_payload: Dict[str, Any] = {
            "node_id": 6,
            "node_name": "Archie Boom",
            "role": "Lighting & Shadow Flicker Fixer",
            "frame_count": num_frames,
            "light_source_anchor": lighting_trajectory,
            "skin_tone_luminance_lock": {
                "skin_tone_hex": skin_lock.target.skin_tone_hex,
                "target": skin_metrics.get("target")
                if skin_metrics.get("applied")
                else {
                    "skin_tone_hex": skin_lock.target.skin_tone_hex,
                    "lab_l": skin_lock.target.lab_l,
                    "lab_a": skin_lock.target.lab_a,
                    "lab_b": skin_lock.target.lab_b,
                    "luminance_floor": skin_lock.target.luminance_floor,
                    "luminance_ceiling": skin_lock.target.luminance_ceiling,
                    "hue_angle_deg": skin_lock.target.hue_angle_deg,
                },
                "lock_strength": skin_lock_strength,
                "metrics": skin_metrics,
            },
            "lighting_stabilization_metrics": lighting_metrics,
            "shadow_occlusion_map": shadow_map_tensor,
            "lighting_prompt_directive": combined_directive,
        }

        packet["archie"] = archie_payload
        packet["archie_boom"] = archie_payload
        packet["lighting_prompt_directive"] = combined_directive
        packet["skin_tone_hex"] = skin_lock.target.skin_tone_hex

        existing_chain = packet.get("titanus_node_chain")
        if isinstance(existing_chain, list):
            packet["titanus_node_chain"] = existing_chain + ["Node 6: Archie Boom"]
        else:
            packet["titanus_node_chain"] = ["Node 6: Archie Boom"]

        if isinstance(packet.get("prompt"), str) and packet["prompt"].strip():
            packet["prompt"] = f"{packet['prompt'].strip()}, {combined_directive}"

        return (packet, stabilized_images, combined_directive)


NODE_CLASS_MAPPINGS = {
    "TitanusArchieBoomNode": ArchieBoomNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "TitanusArchieBoomNode": "Node 6: Archie Boom (Lighting & Shadow Flicker Fixer)",
}