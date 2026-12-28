# FILENAME: roger_script_enforcer_node.py
from __future__ import annotations

import copy
from typing import Any, Dict, Tuple

try:
    from .adaptive_detail_expander import AdaptiveDetailExpander
    from .prompt_weight_enforcer import PromptWeightEnforcer
    from .script_beat_scheduler import ScriptBeatScheduler
    from .universal_prompt_normalizer import UniversalPromptNormalizer
except ImportError:
    from adaptive_detail_expander import AdaptiveDetailExpander
    from prompt_weight_enforcer import PromptWeightEnforcer
    from script_beat_scheduler import ScriptBeatScheduler
    from universal_prompt_normalizer import UniversalPromptNormalizer


class RogerScriptEnforcerNode:
    """
    Node 10 ('Roger' — The Script Enforcer & Master Conditioning Compiler)
    for the modular ComfyUI Titanus Engine.

    Ingests RUDY_GAZE_PACKET from Node 9 ('Rudy Child') alongside upstream
    telemetry from Nodes 1-9, schedules deterministic 6.0-8.0s micro-beats,
    normalizes and CLIP-balances the active beat while preserving verbatim
    descriptors, and compiles weighted positive/negative conditioning strings.
    """

    CATEGORY = "Titanus Engine/Node 10 - Roger"
    FUNCTION = "enforce_and_compile"
    RETURN_TYPES = ("STRING", "STRING", "DICT", "TITANUS_COMPLETE_PACKET")
    RETURN_NAMES = (
        "TITANUS_MASTER_PROMPT",
        "TITANUS_NEGATIVE_PROMPT",
        "ROGER_BEAT_SCHEDULE",
        "TITANUS_COMPLETE_PACKET",
    )
    OUTPUT_NODE = False

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "rudy_gaze_packet": ("RUDY_GAZE_PACKET",),
                "story_script": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "placeholder": "Enter story script (short_terse, story_prose, technical_detailed, or [Bracketed Beats])...",
                    },
                ),
                "fps": (
                    "FLOAT",
                    {
                        "default": 24.0,
                        "min": 1.0,
                        "max": 120.0,
                        "step": 0.5,
                    },
                ),
                "total_frames": (
                    "INT",
                    {
                        "default": 168,
                        "min": 1,
                        "max": 100000,
                        "step": 1,
                    },
                ),
                "current_frame": (
                    "INT",
                    {
                        "default": 0,
                        "min": 0,
                        "max": 100000,
                        "step": 1,
                    },
                ),
            },
            "optional": {
                "target_segment_seconds": (
                    "FLOAT",
                    {
                        "default": 7.0,
                        "min": 6.0,
                        "max": 8.0,
                        "step": 0.1,
                    },
                ),
                "active_beat_weight": (
                    "FLOAT",
                    {
                        "default": 1.40,
                        "min": 1.05,
                        "max": 1.48,
                        "step": 0.01,
                    },
                ),
                "user_negative_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "placeholder": "Optional extra negative suppression tokens...",
                    },
                ),
                "upstream_telemetry_override": ("DICT",),
                "verbatim_mode": (
                    "BOOLEAN",
                    {
                        "default": True,
                    },
                ),
            },
        }

    @staticmethod
    def _merge_upstream_telemetry(
        rudy_gaze_packet: Any,
        upstream_telemetry_override: Any = None,
    ) -> Dict[str, Any]:
        """
        Extracts and preserves all upstream telemetry from Nodes 1-9 without
        mutating or overriding Minnie's wardrobe state or other node descriptors.
        """
        merged: Dict[str, Any] = {}

        if isinstance(rudy_gaze_packet, dict):
            # Pull nested upstream packet if Node 9 carried Nodes 1-8 forward
            for container_key in (
                "upstream_telemetry",
                "titanus_telemetry",
                "nodes_1_to_9",
                "nodes",
                "telemetry",
            ):
                nested = rudy_gaze_packet.get(container_key)
                if isinstance(nested, dict):
                    merged.update(copy.deepcopy(nested))

            # Preserve all top-level keys from Rudy's packet
            for k, v in rudy_gaze_packet.items():
                if k not in (
                    "upstream_telemetry",
                    "titanus_telemetry",
                    "nodes_1_to_9",
                ):
                    merged[k] = copy.deepcopy(v)

            # Ensure Rudy's gaze telemetry is always addressable under node_9 / rudy
            if "rudy" not in merged and "rudy_child" not in merged and "node_9" not in merged:
                merged["rudy"] = copy.deepcopy(rudy_gaze_packet)
        elif rudy_gaze_packet is not None:
            merged["rudy"] = rudy_gaze_packet

        if isinstance(upstream_telemetry_override, dict):
            for k, v in upstream_telemetry_override.items():
                merged[k] = copy.deepcopy(v)

        return merged

    def enforce_and_compile(
        self,
        rudy_gaze_packet: Any,
        story_script: str,
        fps: float,
        total_frames: int,
        current_frame: int,
        target_segment_seconds: float = 7.0,
        active_beat_weight: float = 1.40,
        user_negative_prompt: str = "",
        upstream_telemetry_override: Dict[str, Any] | None = None,
        verbatim_mode: bool = True,
    ) -> Tuple[str, str, Dict[str, Any], Dict[str, Any]]:
        # Strictly enforce verbatim_mode=True by default
        use_verbatim = True if verbatim_mode is None else bool(verbatim_mode)

        # 1. Consolidate & preserve upstream Nodes 1-9 telemetry
        upstream_telemetry = self._merge_upstream_telemetry(
            rudy_gaze_packet=rudy_gaze_packet,
            upstream_telemetry_override=upstream_telemetry_override,
        )

        # 2. Normalize script style into physical micro-beats verbatim
        normalizer = UniversalPromptNormalizer(verbatim_mode=use_verbatim)
        normalized_result = normalizer.normalize(story_script)

        # 3. Schedule deterministic 6.0-8.0s frame-locked beats
        scheduler = ScriptBeatScheduler(
            target_segment_seconds=target_segment_seconds,
            min_segment_seconds=6.0,
            max_segment_seconds=8.0,
            verbatim_mode=use_verbatim,
        )
        beat_schedule = scheduler.schedule_beats(
            normalized_beats=normalized_result["beats"],
            total_frames=total_frames,
            fps=fps,
            current_frame=current_frame,
        )
        beat_schedule["detected_style"] = normalized_result["detected_style"]

        # 4. Adaptively balance active beat for ComfyUI CLIP encoder
        active_beat_text = beat_schedule["active_beat"]["physical_action"]
        expander = AdaptiveDetailExpander(verbatim_mode=use_verbatim)
        balanced_result = expander.balance_prompt(
            beat_text=active_beat_text,
            upstream_telemetry=upstream_telemetry,
        )

        # 5. Enforce Nodes 1-9 physical locks with clamped ((token:weight)) conditioning
        enforcer = PromptWeightEnforcer(
            min_weight=1.05,
            max_weight=1.48,
            verbatim_mode=use_verbatim,
        )
        compiled = enforcer.compile_master_conditioning(
            balanced_beat_text=balanced_result["balanced_text"],
            beat_schedule=beat_schedule,
            upstream_telemetry=upstream_telemetry,
            user_negative_prompt=user_negative_prompt,
            beat_weight=active_beat_weight,
        )

        master_prompt: str = compiled["master_prompt"]
        negative_prompt: str = compiled["negative_prompt"]

        # 6. Assemble TITANUS_COMPLETE_PACKET preserving Nodes 1-9 + Roger Node 10 state
        complete_packet: Dict[str, Any] = {
            "engine": "Titanus Engine",
            "active_node": "Node 10 - Roger",
            "verbatim_mode": use_verbatim,
            "upstream_telemetry": upstream_telemetry,
            "rudy_gaze_packet": copy.deepcopy(rudy_gaze_packet),
            "roger_node_10": {
                "detected_style": normalized_result["detected_style"],
                "beat_schedule": beat_schedule,
                "clip_balancing": balanced_result,
                "applied_weights": compiled["applied_weights"],
                "telemetry_locks": compiled["telemetry_locks"],
                "weight_bounds": compiled["weight_bounds"],
                "master_prompt": master_prompt,
                "negative_prompt": negative_prompt,
            },
        }

        return (
            master_prompt,
            negative_prompt,
            beat_schedule,
            complete_packet,
        )


NODE_CLASS_MAPPINGS = {
    "RogerScriptEnforcerNode": RogerScriptEnforcerNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "RogerScriptEnforcerNode": "Node 10: Roger (Script Enforcer & Master Conditioning Compiler)",
}