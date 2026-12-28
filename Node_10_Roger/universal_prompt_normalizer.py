# FILENAME: universal_prompt_normalizer.py
from __future__ import annotations

import re
from typing import Any, Dict, List


class UniversalPromptNormalizer:
    """
    Detects creator writing styles (short_terse, story_prose, technical_detailed,
    or bracketed_beats) and partitions any length or style into standardized
    physical micro-beats while preserving all user descriptors verbatim.
    """

    BRACKET_BEAT_PATTERN = re.compile(
        r"(?:\[(?:beat|shot|scene|stage|cue|frame|t)?\s*[^\]]{1,40}\])",
        flags=re.IGNORECASE,
    )
    WEIGHTED_TOKEN_PATTERN = re.compile(r"\([^\(\):]+:\s*\d+(?:\.\d+)?\)")
    TECHNICAL_MARKERS = (
        "fps",
        "mm",
        "keyframe",
        "camera",
        "lens",
        "fov",
        "lighting",
        "aspect",
        "scale",
        "depth",
        "angle",
        "rig",
        "shot",
        "frame",
        "luminance",
    )

    def __init__(self, verbatim_mode: bool = True) -> None:
        self.verbatim_mode = bool(verbatim_mode)

    def detect_style(self, raw_script: str) -> str:
        text = (raw_script or "").strip()
        if not text:
            return "short_terse"

        # 1. Bracketed beats detection: explicit [Beat ...] / [00:00] / [Shot 1] headers
        bracket_matches = self.BRACKET_BEAT_PATTERN.findall(text)
        if len(bracket_matches) >= 1 and (len(bracket_matches) >= 2 or text.lstrip().startswith("[")):
            return "bracketed_beats"

        # 2. Technical detailed detection: weighting syntax, pipe/semicolon delimiters, or camera/VFX jargon
        lowered = text.lower()
        tech_hits = sum(1 for marker in self.TECHNICAL_MARKERS if re.search(rf"\b{re.escape(marker)}\b", lowered))
        has_weights = bool(self.WEIGHTED_TOKEN_PATTERN.search(text))
        has_pipe_or_semi = ("|" in text) or (";" in text)
        comma_density = text.count(",") / max(1, len(text.split()))
        if has_weights or has_pipe_or_semi or tech_hits >= 2 or comma_density >= 0.22:
            return "technical_detailed"

        # 3. Short terse detection: brief single-idea prompts
        words = text.split()
        sentence_breaks = len(re.findall(r"[.!?]+", text))
        if len(words) <= 24 and sentence_breaks <= 1:
            return "short_terse"

        # 4. Default to story prose
        return "story_prose"

    @staticmethod
    def _clean_whitespace(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    def _split_bracketed_beats(self, text: str) -> List[Dict[str, Any]]:
        beats: List[Dict[str, Any]] = []
        matches = list(self.BRACKET_BEAT_PATTERN.finditer(text))
        if not matches:
            cleaned = self._clean_whitespace(text)
            if cleaned:
                beats.append({"raw_text": cleaned, "physical_action": cleaned, "beat_tag": ""})
            return beats

        # Capture any prefix text before the first bracket marker
        if matches[0].start() > 0:
            prefix = self._clean_whitespace(text[: matches[0].start()])
            if prefix:
                beats.append({"raw_text": prefix, "physical_action": prefix, "beat_tag": ""})

        for idx, match in enumerate(matches):
            tag = match.group(0).strip()
            body_start = match.end()
            body_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            body = self._clean_whitespace(text[body_start:body_end].lstrip(":- \n\t"))
            if body:
                beats.append(
                    {
                        "raw_text": f"{tag} {body}".strip(),
                        "physical_action": body,
                        "beat_tag": tag,
                    }
                )
        return beats

    def _split_technical_detailed(self, text: str) -> List[Dict[str, Any]]:
        # Split on explicit structural boundaries (newlines, pipes, semicolons, numbered cues)
        if "|" in text:
            chunks = [c.strip() for c in text.split("|")]
        elif ";" in text:
            chunks = [c.strip() for c in text.split(";")]
        elif "\n" in text:
            chunks = [c.strip() for c in text.splitlines()]
        else:
            # Split long comma-delimited technical tags into balanced chunks (~14-18 tokens each)
            clauses = [c.strip() for c in text.split(",") if c.strip()]
            if len(clauses) <= 6:
                chunks = [self._clean_whitespace(text)]
            else:
                chunks = []
                current: List[str] = []
                current_words = 0
                for clause in clauses:
                    w = len(clause.split())
                    if current and current_words + w > 18:
                        chunks.append(", ".join(current))
                        current = [clause]
                        current_words = w
                    else:
                        current.append(clause)
                        current_words += w
                if current:
                    chunks.append(", ".join(current))

        beats: List[Dict[str, Any]] = []
        for chunk in chunks:
            cleaned = self._clean_whitespace(chunk)
            if cleaned:
                beats.append({"raw_text": cleaned, "physical_action": cleaned, "beat_tag": ""})
        return beats

    def _split_story_prose(self, text: str) -> List[Dict[str, Any]]:
        # Split prose into sentences while preserving every word verbatim
        raw_paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
        sentences: List[str] = []
        for para in raw_paragraphs:
            parts = re.split(r"(?<=[.!?])\s+", para)
            for p in parts:
                cleaned = self._clean_whitespace(p)
                if cleaned:
                    sentences.append(cleaned)

        if not sentences:
            return []

        # Group very short adjacent sentences so each micro-beat represents a coherent 6-8s stage
        beats: List[Dict[str, Any]] = []
        buffer: List[str] = []
        buffer_words = 0
        for sent in sentences:
            w = len(sent.split())
            if buffer and (buffer_words + w > 28):
                combined = " ".join(buffer)
                beats.append({"raw_text": combined, "physical_action": combined, "beat_tag": ""})
                buffer = [sent]
                buffer_words = w
            else:
                buffer.append(sent)
                buffer_words += w
        if buffer:
            combined = " ".join(buffer)
            beats.append({"raw_text": combined, "physical_action": combined, "beat_tag": ""})

        return beats

    def _split_short_terse(self, text: str) -> List[Dict[str, Any]]:
        cleaned = self._clean_whitespace(text)
        if not cleaned:
            return []
        # Check if user chained multiple terse actions via '->' or 'then'
        if "->" in cleaned:
            parts = [self._clean_whitespace(p) for p in cleaned.split("->") if self._clean_whitespace(p)]
            return [{"raw_text": p, "physical_action": p, "beat_tag": ""} for p in parts]
        return [{"raw_text": cleaned, "physical_action": cleaned, "beat_tag": ""}]

    def normalize(self, raw_script: str) -> Dict[str, Any]:
        text = raw_script or ""
        style = self.detect_style(text)

        if style == "bracketed_beats":
            raw_beats = self._split_bracketed_beats(text)
        elif style == "technical_detailed":
            raw_beats = self._split_technical_detailed(text)
        elif style == "short_terse":
            raw_beats = self._split_short_terse(text)
        else:
            raw_beats = self._split_story_prose(text)

        standardized_beats: List[Dict[str, Any]] = []
        for idx, beat in enumerate(raw_beats):
            standardized_beats.append(
                {
                    "beat_index": idx,
                    "beat_id": f"beat_{idx + 1:02d}",
                    "source_style": style,
                    "beat_tag": beat.get("beat_tag", ""),
                    "raw_text": beat["raw_text"],
                    "physical_action": beat["physical_action"],
                    "verbatim_preserved": self.verbatim_mode,
                }
            )

        return {
            "detected_style": style,
            "verbatim_mode": self.verbatim_mode,
            "beat_count": len(standardized_beats),
            "beats": standardized_beats,
        }