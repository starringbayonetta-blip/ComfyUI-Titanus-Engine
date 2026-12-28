# FILENAME: prompt_weight_enforcer.py
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple


class PromptWeightEnforcer:
    """
    Compiles upstream telemetry from Nodes 1-9 (Rita, Lucy, Minnie, Mina, Arika,
    Archie, Rufus, Dubie, Brock) alongside the active frame's script beat.
    Applies mathematical conditioning weights ((token:weight)) clamped strictly
    within [1.05, 1.48] and builds a master negative suppression prompt against
    off-script hallucinations and unreached future beats.
    """

    MIN_WEIGHT = 1.05
    MAX_WEIGHT = 1.48

    NODE_SPECS: List[Tuple[str, List[str], float, str]] = [
        ("node_1_rita", ["rita", "node_1", "rita_packet", "identity_lock"], 1.38, "identity_lock"),
        ("node_2_lucy", ["lucy", "node_2", "lucy_packet", "proportional_scale", "cubic_scale"], 1.34, "proportional_cubic_scale"),
        ("node_3_minnie", ["minnie", "node_3", "minnie_packet", "wardrobe_state", "wardrobe"], 1.32, "exact_wardrobe_state"),
        ("node_4_mina", ["mina", "node_4", "mina_packet", "room_collisions", "collisions"], 1.26, "room_collisions"),
        ("node_5_arika", ["arika", "node_5", "arika_packet", "lighting_lock", "skin_luminance"], 1.24, "lighting_skin_luminance_lock"),
        ("node_6_archie", ["archie", "node_6", "archie_packet", "grounded_gravity", "gravity"], 1.28, "grounded_gravity"),
        ("node_7_rufus", ["rufus", "node_7", "rufus_packet", "room_damage", "persistent_damage"], 1.22, "persistent_room_damage"),
        ("node_8_dubie", ["dubie", "node_8", "dubie_packet", "continuity_lock", "physical_dynamics"], 1.20, "physical_continuity"),
        ("node_9_brock", ["brock", "node_9", "brock_gaze_packet", "gaze", "eye_line_gaze"], 1.30, "eye_line_gaze"),
    ]

    DEFAULT_OFF_SCRIPT_NEGATIVES = (
        "off-script action",
        "rushed transition",
        "skipped motion stage",
        "temporal drift",
        "hallucinated limbs",
        "identity morphing",
        "inconsistent cubic scale",
        "floating gravity",
        "missing contact shadows",
        "sudden lighting shift",
        "erased room damage",
        "broken eye-line gaze",
    )

    def __init__(
        self,
        min_weight: float = 1.05,
        max_weight: float = 1.48,
        verbatim_mode: bool = True,
    ) -> None:
        self.min_weight = max(self.MIN_WEIGHT, float(min_weight))
        self.max_weight = min(self.MAX_WEIGHT, max(self.min_weight, float(max_weight)))
        self.verbatim_mode = bool(verbatim_mode)

    def clamp_weight(self, weight: float) -> float:
        clamped = max(self.min_weight, min(self.max_weight, float(weight)))
        return round(clamped, 2)

    def format_weighted_token(self, token: str, weight: float) -> str:
        clean = (token or "").strip()
        if not clean:
            return ""
        safe_weight = self.clamp_weight(weight)
        # If token already has ComfyUI weighting syntax, re-clamp the numeric weight safely
        existing = re.match(r"^\(+(.+?):(\d+(?:\.\d+)?)\)+$", clean)
        if existing:
            inner = existing.group(1).strip()
            return f"(({inner}:{safe_weight:.2f}))"
        return f"(({clean}:{safe_weight:.2f}))"

    @staticmethod
    def _extract_node_text(payload: Any) -> str:
        if payload is None:
            return ""
        if isinstance(payload, str):
            return payload.strip()
        if isinstance(payload, dict):
            # Ordered priority to read exact verbatim state (especially Node 3 Minnie wardrobe state)
            for key in (
                "verbatim_state",
                "wardrobe_state",
                "exact_state",
                "gaze_prompt",
                "eye_line",
                "prompt_fragment",
                "lock_prompt",
                "description",
                "state",
                "summary",
                "text",
                "value",
            ):
                val = payload.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            # If nested telemetry dict contains descriptive string entries, join them cleanly
            parts: List[str] = []
            for k, v in payload.items():
                if k.startswith("_") or k in ("node_id", "timestamp", "frame", "fps", "version"):
                    continue
                if isinstance(v, str) and v.strip():
                    parts.append(v.strip())
                elif isinstance(v, (int, float)) and k in ("scale_factor", "cubic_scale", "luminance"):
                    parts.append(f"{k.replace('_', ' ')} {v}")
            return ", ".join(parts)
        return str(payload).strip()

    @staticmethod
    def _extract_node_weight(payload: Any, default_weight: float) -> float:
        if isinstance(payload, dict):
            for w_key in ("weight", "conditioning_weight", "lock_weight", "strength"):
                w_val = payload.get(w_key)
                if isinstance(w_val, (int, float)):
                    return float(w_val)
        return default_weight

    def _resolve_node_payload(self, telemetry: Dict[str, Any], aliases: List[str]) -> Any:
        lowered_map = {str(k).lower(): v for k, v in telemetry.items()}
        for alias in aliases:
            if alias.lower() in lowered_map:
                return lowered_map[alias.lower()]
        return None

    def compile_master_conditioning(
        self,
        balanced_beat_text: str,
        beat_schedule: Dict[str, Any],
        upstream_telemetry: Dict[str, Any] | None = None,
        user_negative_prompt: str = "",
        beat_weight: float = 1.40,
    ) -> Dict[str, Any]:
        telemetry = upstream_telemetry or {}
        prompt_segments: List[str] = []
        applied_weights: Dict[str, float] = {}
        telemetry_locks: Dict[str, str] = {}

        # 1. Active script beat gets primary physical-stage weight
        beat_text = (balanced_beat_text or "").strip()
        if beat_text:
            clamped_beat_w = self.clamp_weight(beat_weight)
            prompt_segments.append(self.format_weighted_token(beat_text, clamped_beat_w))
            applied_weights["active_beat"] = clamped_beat_w

        # 2. Enforce Nodes 1-9 physical states verbatim with clamped weights
        for canonical_key, aliases, default_w, lock_label in self.NODE_SPECS:
            payload = self._resolve_node_payload(telemetry, aliases)
            if payload is None:
                continue

            # Strictly read Node 3 (Minnie) wardrobe telemetry verbatim with zero hardcoded injection
            exact_text = self._extract_node_text(payload)
            if not exact_text:
                continue

            node_w = self.clamp_weight(self._extract_node_weight(payload, default_w))
            weighted_fragment = self.format_weighted_token(exact_text, node_w)
            prompt_segments.append(weighted_fragment)
            applied_weights[lock_label] = node_w
            telemetry_locks[canonical_key] = exact_text

        master_prompt = ", ".join(seg for seg in prompt_segments if seg)

        # 3. Compile master negative suppression prompt
        negative_segments: List[str] = []

        # Suppress unreached future script beats so the model executes strictly on beat
        future_terms = beat_schedule.get("future_suppression_terms") or []
        for term in future_terms:
            clean_term = str(term).strip()
            if clean_term:
                negative_segments.append(self.format_weighted_token(clean_term, 1.35))

        # Suppress off-script physical hallucinations
        for neg_default in self.DEFAULT_OFF_SCRIPT_NEGATIVES:
            negative_segments.append(self.format_weighted_token(neg_default, 1.25))

        # Preserve any upstream negative directives (e.g. from Brock or upstream nodes)
        upstream_neg = telemetry.get("negative_prompt") or telemetry.get("negative_directives")
        if isinstance(upstream_neg, str) and upstream_neg.strip():
            negative_segments.append(upstream_neg.strip())
        elif isinstance(upstream_neg, list):
            for item in upstream_neg:
                if str(item).strip():
                    negative_segments.append(str(item).strip())

        # Preserve user negative prompt verbatim
        if user_negative_prompt and user_negative_prompt.strip():
            negative_segments.append(user_negative_prompt.strip())

        master_negative_prompt = ", ".join(seg for seg in negative_segments if seg)

        return {
            "master_prompt": master_prompt,
            "negative_prompt": master_negative_prompt,
            "applied_weights": applied_weights,
            "telemetry_locks": telemetry_locks,
            "weight_bounds": [self.min_weight, self.max_weight],
            "verbatim_mode": self.verbatim_mode,
        }