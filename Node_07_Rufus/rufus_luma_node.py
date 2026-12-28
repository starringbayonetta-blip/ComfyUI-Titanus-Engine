# FILENAME: rufus_luma_node.py
"""
ComfyUI Node 7 ('Rufus Luma' — Gravity & Heavyweight Impact Fixer)
for the modular Titanus Engine.

Accepts ARCHIE_LIGHTING_PACKET from Node 6 ('Archie Boom'), enforces downward
center-of-gravity grounding vectors and sole-to-floor contact locks, computes
footstep kinetic impact shockwaves + damped camera micro-shake (and optional
PyTorch IMAGE batch shake/stabilization), preserves all upstream keys
(Rita + Lucy + Minnie + Mina + Arika + Archie), and outputs a synchronized
RUFUS_GRAVITY_PACKET ready for Node 8 ('Dubie Love').
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Optional, Tuple

import torch

from .gravitational_anchor_lock import (
    GROUND_COMPLIANCE_PROFILES,
    GravitationalAnchorLock,
)
from .heavy_impact_shaker import HeavyImpactShaker


UPSTREAM_NODE_MARKERS: Tuple[str, ...] = (
    "rita",
    "lucy",
    "minnie",
    "mina",
    "arika",
    "archie",
)


class RufusLumaGravityNode:
    """
    Titanus Engine — Node 7: Rufus Luma (Gravity & Heavyweight Impact Fixer).
    """

    NODE_NAME = "RufusLumaGravityNode"
    DISPLAY_NAME = "Node 07: Rufus Luma (Gravity & Impact Fixer)"

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "archie_lighting_packet": ("ARCHIE_LIGHTING_PACKET",),
                "gravity_multiplier": (
                    "FLOAT",
                    {
                        "default": 1.0,
                        "min": 0.25,
                        "max": 4.0,
                        "step": 0.05,
                        "display": "number",
                    },
                ),
                "sole_lock_strictness": (
                    "FLOAT",
                    {
                        "default": 0.95,
                        "min": 0.0,
                        "max": 1.0,
                        "step": 0.01,
                        "display": "slider",
                    },
                ),
                "ground_compliance": (
                    list(GROUND_COMPLIANCE_PROFILES.keys()),
                    {"default": "asphalt_concrete"},
                ),
                "movement_velocity_mps": (
                    "FLOAT",
                    {
                        "default": 3.5,
                        "min": 0.0,
                        "max": 40.0,
                        "step": 0.1,
                        "display": "number",
                    },
                ),
                "impact_shake_mode": (
                    [
                        "simulate_impact_shake",
                        "stabilize_excess_jitter",
                        "metadata_only",
                    ],
                    {"default": "simulate_impact_shake"},
                ),
                "shake_intensity": (
                    "FLOAT",
                    {
                        "default": 1.0,
                        "min": 0.0,
                        "max": 3.0,
                        "step": 0.05,
                        "display": "number",
                    },
                ),
                "damping_factor": (
                    "FLOAT",
                    {
                        "default": 0.85,
                        "min": 0.1,
                        "max": 2.0,
                        "step": 0.05,
                        "display": "number",
                    },
                ),
                "fps": (
                    "FLOAT",
                    {
                        "default": 24.0,
                        "min": 8.0,
                        "max": 120.0,
                        "step": 1.0,
                        "display": "number",
                    },
                ),
            },
            "optional": {
                "image": ("IMAGE",),
                "tonnage_override": (
                    "FLOAT",
                    {
                        "default": 0.0,
                        "min": 0.0,
                        "max": 500000.0,
                        "step": 1.0,
                        "display": "number",
                    },
                ),
                "height_override_m": (
                    "FLOAT",
                    {
                        "default": 0.0,
                        "min": 0.0,
                        "max": 500.0,
                        "step": 0.1,
                        "display": "number",
                    },
                ),
            },
        }

    RETURN_TYPES = ("RUFUS_GRAVITY_PACKET", "IMAGE", "STRING")
    RETURN_NAMES = ("rufus_gravity_packet", "image", "telemetry_report")
    FUNCTION = "process_gravity_and_impact"
    CATEGORY = "Titanus Engine/Node 07 - Rufus Luma"

    def _clone_upstream_packet(self, packet: Any) -> Dict[str, Any]:
        """
        Safely deep-copy the incoming ARCHIE_LIGHTING_PACKET so every upstream
        key from Rita, Lucy, Minnie, Mina, Arika, and Archie is preserved intact.
        """
        if isinstance(packet, dict):
            try:
                return copy.deepcopy(packet)
            except Exception:
                # Fallback shallow-to-dict copy if unpicklable tensors exist in packet
                cloned: Dict[str, Any] = {}
                for k, v in packet.items():
                    if isinstance(v, torch.Tensor):
                        cloned[k] = v.clone()
                    elif isinstance(v, dict):
                        cloned[k] = self._clone_upstream_packet(v)
                    else:
                        cloned[k] = copy.copy(v)
                return cloned
        return {"upstream_raw_payload": packet}

    def _resolve_frame_count(
        self,
        packet: Dict[str, Any],
        image: Optional[torch.Tensor],
        fps: float,
    ) -> int:
        if isinstance(image, torch.Tensor) and image.ndim == 4 and image.shape[0] > 0:
            return int(image.shape[0])

        for candidate in ("frame_count", "num_frames", "total_frames", "batch_size"):
            val = packet.get(candidate)
            if isinstance(val, int) and val > 0:
                return val

        return max(16, int(round(fps)))

    def process_gravity_and_impact(
        self,
        archie_lighting_packet: Dict[str, Any],
        gravity_multiplier: float,
        sole_lock_strictness: float,
        ground_compliance: str,
        movement_velocity_mps: float,
        impact_shake_mode: str,
        shake_intensity: float,
        damping_factor: float,
        fps: float,
        image: Optional[torch.Tensor] = None,
        tonnage_override: float = 0.0,
        height_override_m: float = 0.0,
    ) -> Tuple[Dict[str, Any], torch.Tensor, str]:
        rufus_packet = self._clone_upstream_packet(archie_lighting_packet)
        frame_count = self._resolve_frame_count(rufus_packet, image, fps)

        # 1. Gravitational Anchor Lock
        anchor_solver = GravitationalAnchorLock(
            gravity_multiplier=gravity_multiplier,
            sole_lock_strictness=sole_lock_strictness,
            ground_compliance=ground_compliance,
        )
        anchor_report = anchor_solver.solve(
            packet=rufus_packet,
            frame_count=frame_count,
            fps=fps,
            velocity_mps=movement_velocity_mps,
            tonnage_override=tonnage_override,
            height_override_m=height_override_m,
        )

        # 2. Heavy Impact Shaker
        impact_solver = HeavyImpactShaker(
            shake_intensity=shake_intensity,
            damping_factor=damping_factor,
            ground_compliance=ground_compliance,
        )
        impact_report = impact_solver.compute_impacts(
            anchor_report=anchor_report,
            frame_count=frame_count,
            fps=fps,
            movement_velocity_mps=movement_velocity_mps,
            shake_mode=impact_shake_mode,
        )

        # 3. Optional PyTorch IMAGE batch camera shake / stabilization
        if image is not None and isinstance(image, torch.Tensor):
            processed_image = impact_solver.apply_camera_impact_shake(
                images=image,
                impact_report=impact_report,
                shake_mode=impact_shake_mode,
            )
            image_applied = True
        else:
            # Provide a valid blank ComfyUI IMAGE tensor so downstream IMAGE pins never crash
            processed_image = torch.zeros((1, 64, 64, 3), dtype=torch.float32)
            image_applied = False

        # 4. Track preserved upstream nodes & synchronize RUFUS_GRAVITY_PACKET for Node 8 ('Dubie Love')
        existing_chain = rufus_packet.get("titanus_node_chain")
        if isinstance(existing_chain, list):
            node_chain = list(existing_chain)
        else:
            node_chain = [
                name for name in UPSTREAM_NODE_MARKERS
                if any(name in str(k).lower() for k in rufus_packet.keys())
            ]
        if "rufus_luma" not in node_chain:
            node_chain.append("rufus_luma")

        rufus_payload: Dict[str, Any] = {
            "node_id": 7,
            "node_name": "Rufus Luma",
            "role": "Gravity & Heavyweight Impact Fixer",
            "next_node": "Node 8: Dubie Love",
            "frame_count": frame_count,
            "fps": float(fps),
            "image_batch_processed": image_applied,
            "gravitational_anchor_lock": anchor_report.to_dict(),
            "heavy_impact_shaker": impact_report.to_dict(),
            "synchronized_prompts": {
                "positive_physics_directives": (
                    f"{anchor_report.grounding_prompt_directives} "
                    f"{impact_report.impact_prompt_directives}"
                ),
                "negative_anti_float_directives": anchor_report.negative_anti_float_tokens,
            },
        }

        rufus_packet["titanus_node_chain"] = node_chain
        rufus_packet["active_packet_type"] = "RUFUS_GRAVITY_PACKET"
        rufus_packet["rufus_luma"] = rufus_payload
        rufus_packet["rufus_gravity_data"] = rufus_payload

        telemetry_report = (
            f"=== TITANUS ENGINE | NODE 7: RUFUS LUMA ===\n"
            f"Mass / Tonnage     : {anchor_report.total_tonnage:,.2f} t ({anchor_report.mass_kg:,.0f} kg)\n"
            f"Character Height   : {anchor_report.character_height_m:.2f} m | CoG Height: {anchor_report.cog_height_m:.2f} m\n"
            f"Grounding Vector   : {anchor_report.grounding_vector} | Sole Lock: {anchor_report.sole_lock_strictness:.2f}\n"
            f"Ground Surface     : {anchor_report.ground_compliance} (Sink: {anchor_report.estimated_ground_sink_mm:.2f} mm)\n"
            f"Anti-Hover Clamp   : {anchor_report.anti_hover_clamp_mm:.2f} mm | Damping Ratio: {anchor_report.damping_ratio:.2f}\n"
            f"Movement Velocity  : {impact_report.movement_velocity_mps:.2f} m/s | Cadence: {anchor_report.stride_cadence_hz:.2f} Hz\n"
            f"Footstep Energy    : {impact_report.footstep_kinetic_energy_kj:,.2f} kJ | Peak Force: {impact_report.peak_impact_force_newtons / 1e6:,.2f} MN\n"
            f"Seismic Shockwave  : Radius {impact_report.shockwave_radius_m:.1f} m | PPV@5m: {impact_report.seismic_ppv_at_5m_mm_s:.1f} mm/s\n"
            f"Dust / Plaster     : Dust={impact_report.dust_plume_density:.2f} | Plaster={impact_report.plaster_spall_intensity:.2f}\n"
            f"Camera Micro-Shake : Mode={impact_shake_mode} | Max Disp={impact_report.max_camera_displacement_px:.2f} px\n"
            f"Image Tensor Shake : {'Applied to batch' if image_applied else 'No IMAGE input (metadata synchronized)'}\n"
            f"Upstream Chain     : {' -> '.join(node_chain)} -> Dubie Love"
        )

        return (rufus_packet, processed_image, telemetry_report)