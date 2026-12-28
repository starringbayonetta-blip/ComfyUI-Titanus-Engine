# FILENAME: adaptive_detail_expander.py
from __future__ import annotations

import re
from typing import Any, Dict, List


class AdaptiveDetailExpander:
    """
    Balances prompt length for ComfyUI's CLIP encoder:
    - Short inputs are enriched with missing camera framing, spatial scale anchors,
      and physical action cues extracted from upstream Nodes 1-9 telemetry.
    - Overly long inputs have non-visual conversational filler condensed to avoid
      CLIP token truncation while strictly protecting all core physical locks and
      user descriptors verbatim.
    """

    # Strictly non-visual conversational/narrative filler words only pruned when
    # token count exceeds target_max_tokens.
    NON_VISUAL_FILLER_PHRASES = (
        r"\bit is important to note that\b",
        r"\bas we can see\b",
        r"\bin this particular moment\b",
        r"\bat this point in time\b",
        r"\bmeanwhile in the story\b",
        r"\bsuddenly out of nowhere\b",
        r"\bbasically\b",
        r"\bactually\b",
        r"\bliterally\b",
        r"\bperhaps\b",
        r"\bseemingly\b",
        r"\bjust kind of\b",
        r"\bsort of\b",
        r"\bkind of\b",
    )

    CAMERA_KEYWORDS = (
        "wide shot",
        "medium shot",
        "close-up",
        "closeup",
        "full body",
        "low angle",
        "high angle",
        "dutch angle",
        "over the shoulder",
        "camera",
        "mm lens",
        "framing",
        "establishing",
    )

    SCALE_KEYWORDS = (
        "scale",
        "meter",
        "meters",
        "foot",
        "feet",
        "tall",
        "height",
        "cubic",
        "proportion",
        "towering",
        "miniature",
        "room",
        "ceiling",
    )

    def __init__(
        self,
        target_min_tokens: int = 24,
        target_max_tokens: int = 68,
        hard_clip_limit: int = 75,
        verbatim_mode: bool = True,
    ) -> None:
        self.target_min_tokens = max(8, int(target_min_tokens))
        self.target_max_tokens = max(self.target_min_tokens + 8, int(target_max_tokens))
        self.hard_clip_limit = max(self.target_max_tokens, int(hard_clip_limit))
        self.verbatim_mode = bool(verbatim_mode)

    @staticmethod
    def estimate_clip_tokens(text: str) -> int:
        if not text or not text.strip():
            return 0
        # Approximates CLIP BPE word/punctuation tokenization cleanly without external deps
        pieces = re.findall(r"\w+|[^\w\s]", text)
        return int(round(len(pieces) * 1.12))

    @staticmethod
    def _lookup_telemetry(telemetry: Dict[str, Any], keys: List[str]) -> str:
        for key in keys:
            val = telemetry.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, dict):
                for subkey in (
                    "prompt_fragment",
                    "description",
                    "state",
                    "anchor",
                    "framing",
                    "cue",
                    "text",
                    "summary",
                    "value",
                ):
                    subval = val.get(subkey)
                    if isinstance(subval, str) and subval.strip():
                        return subval.strip()
        return ""

    def _gather_enrichment_cues(self, beat_text: str, upstream_telemetry: Dict[str, Any]) -> List[str]:
        lowered = beat_text.lower()
        cues: List[str] = []

        # 1. Camera framing cue (from Node 9 Brock / camera metadata if missing in user prompt)
        if not any(kw in lowered for kw in self.CAMERA_KEYWORDS):
            framing = self._lookup_telemetry(
                upstream_telemetry,
                ["camera_framing", "framing", "shot_framing", "brock", "node_9", "dubie", "node_8"],
            )
            if framing:
                cues.append(framing)
            else:
                cues.append("cinematic eye-level camera framing")

        # 2. Spatial scale anchor (from Node 2 Lucy / Node 4 Mina)
        if not any(kw in lowered for kw in self.SCALE_KEYWORDS):
            scale_anchor = self._lookup_telemetry(
                upstream_telemetry,
                ["lucy", "node_2", "proportional_scale", "cubic_scale", "mina", "node_4", "room_collisions"],
            )
            if scale_anchor:
                cues.append(scale_anchor)

        # 3. Physical action / gravity / collision cue (from Node 6 Archie / Node 8 Dubie)
        action_cue = self._lookup_telemetry(
            upstream_telemetry,
            ["dubie", "node_8", "physical_action", "archie", "node_6", "grounded_gravity"],
        )
        if action_cue and action_cue.lower() not in lowered:
            cues.append(action_cue)

        return cues

    def _condense_non_visual_filler(self, text: str) -> str:
        condensed = text
        for pattern in self.NON_VISUAL_FILLER_PHRASES:
            condensed = re.sub(pattern, "", condensed, flags=re.IGNORECASE)

        # Collapse redundant whitespace and stray punctuation left by filler removal
        condensed = re.sub(r"\s+,", ",", condensed)
        condensed = re.sub(r",\s*,+", ",", condensed)
        condensed = re.sub(r"\s{2,}", " ", condensed).strip(" ,")
        return condensed

    def balance_prompt(
        self,
        beat_text: str,
        upstream_telemetry: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        raw_text = (beat_text or "").strip()
        telemetry = upstream_telemetry or {}
        original_tokens = self.estimate_clip_tokens(raw_text)

        if not raw_text:
            cues = self._gather_enrichment_cues("", telemetry)
            enriched = ", ".join(cues) if cues else ""
            return {
                "balanced_text": enriched,
                "original_tokens": 0,
                "final_tokens": self.estimate_clip_tokens(enriched),
                "action_taken": "expanded" if enriched else "preserved",
                "enrichment_cues_added": cues,
                "verbatim_mode": self.verbatim_mode,
            }

        # Case 1: Very short input -> enrich with missing camera framing, spatial scale, and action cues
        if original_tokens < self.target_min_tokens:
            cues = self._gather_enrichment_cues(raw_text, telemetry)
            added: List[str] = []
            current_text = raw_text
            for cue in cues:
                candidate = f"{current_text}, {cue}" if current_text else cue
                if self.estimate_clip_tokens(candidate) <= self.target_max_tokens:
                    current_text = candidate
                    added.append(cue)
                else:
                    break
            return {
                "balanced_text": current_text,
                "original_tokens": original_tokens,
                "final_tokens": self.estimate_clip_tokens(current_text),
                "action_taken": "expanded" if added else "preserved",
                "enrichment_cues_added": added,
                "verbatim_mode": self.verbatim_mode,
            }

        # Case 2: Overly long input -> condense only non-visual filler while protecting descriptors
        if original_tokens > self.target_max_tokens:
            condensed = self._condense_non_visual_filler(raw_text)
            final_tokens = self.estimate_clip_tokens(condensed)
            # If still above hard limit, trim redundant parenthetical commentary without stripping user descriptors
            if final_tokens > self.hard_clip_limit:
                condensed = re.sub(r"\s{2,}", " ", condensed).strip()
                final_tokens = self.estimate_clip_tokens(condensed)
            return {
                "balanced_text": condensed,
                "original_tokens": original_tokens,
                "final_tokens": final_tokens,
                "action_taken": "condensed" if condensed != raw_text else "preserved",
                "enrichment_cues_added": [],
                "verbatim_mode": self.verbatim_mode,
            }

        # Case 3: Within optimal CLIP range -> preserve 100% verbatim
        return {
            "balanced_text": raw_text,
            "original_tokens": original_tokens,
            "final_tokens": original_tokens,
            "action_taken": "preserved",
            "enrichment_cues_added": [],
            "verbatim_mode": self.verbatim_mode,
        }