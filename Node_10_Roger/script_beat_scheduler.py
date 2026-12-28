# FILENAME: script_beat_scheduler.py
from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


@dataclass
class ScheduledMicroBeat:
    beat_index: int
    beat_id: str
    raw_text: str
    physical_action: str
    start_frame: int
    end_frame: int
    start_time_sec: float
    end_time_sec: float
    duration_sec: float
    status: str  # "completed" | "active" | "future"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ScriptBeatScheduler:
    """
    Partitions normalized story micro-beats into deterministic [start_frame, end_frame]
    ranges calibrated to 6.0-8.0 second micro-segments based on FPS.
    Prevents temporal rushing or stage skipping by isolating the active beat and
    placing unreached future beats into negative suppression.
    """

    def __init__(
        self,
        target_segment_seconds: float = 7.0,
        min_segment_seconds: float = 6.0,
        max_segment_seconds: float = 8.0,
        verbatim_mode: bool = True,
    ) -> None:
        self.min_segment_seconds = max(6.0, float(min_segment_seconds))
        self.max_segment_seconds = min(8.0, max(self.min_segment_seconds, float(max_segment_seconds)))
        self.target_segment_seconds = min(
            self.max_segment_seconds,
            max(self.min_segment_seconds, float(target_segment_seconds)),
        )
        self.verbatim_mode = bool(verbatim_mode)

    @staticmethod
    def _extract_beat_text(beat: Any) -> str:
        if isinstance(beat, dict):
            return str(beat.get("physical_action") or beat.get("raw_text") or "").strip()
        return str(beat or "").strip()

    @staticmethod
    def _extract_raw_text(beat: Any) -> str:
        if isinstance(beat, dict):
            return str(beat.get("raw_text") or beat.get("physical_action") or "").strip()
        return str(beat or "").strip()

    def _compute_segment_frames(self, num_beats: int, total_frames: int, fps: float) -> List[int]:
        """
        Deterministically computes frame allocations per beat.
        Aims for 6.0-8.0 second segments at the configured FPS while ensuring
        every beat receives an exact contiguous [start_frame, end_frame] block
        spanning total_frames when aligned to the timeline.
        """
        safe_fps = max(1.0, float(fps))
        safe_total_frames = max(1, int(total_frames))
        safe_num_beats = max(1, int(num_beats))

        min_frames = max(1, int(round(self.min_segment_seconds * safe_fps)))
        max_frames = max(min_frames, int(round(self.max_segment_seconds * safe_fps)))
        target_frames = max(min_frames, min(max_frames, int(round(self.target_segment_seconds * safe_fps))))

        if safe_num_beats == 1:
            return [safe_total_frames]

        ideal_per_beat = safe_total_frames / safe_num_beats

        # If ideal partitioning naturally sits within the 6.0-8.0s window, distribute evenly.
        if min_frames <= ideal_per_beat <= max_frames:
            base = safe_total_frames // safe_num_beats
            remainder = safe_total_frames % safe_num_beats
            return [base + (1 if i < remainder else 0) for i in range(safe_num_beats)]

        # If timeline is shorter than num_beats * min_frames, clamp cleanly across available frames
        # while preserving deterministic beat boundaries.
        if safe_total_frames < safe_num_beats * min_frames:
            if safe_total_frames >= safe_num_beats:
                base = safe_total_frames // safe_num_beats
                remainder = safe_total_frames % safe_num_beats
                return [base + (1 if i < remainder else 0) for i in range(safe_num_beats)]
            return [1 for _ in range(safe_num_beats)]

        # If timeline exceeds num_beats * max_frames, lock each beat to target_frames (6.0-8.0s)
        # and extend the final hold or distribute up to max_frames so beats stay locked to 6-8s pacing.
        allocations = [target_frames for _ in range(safe_num_beats)]
        allocated_sum = sum(allocations)
        remaining = safe_total_frames - allocated_sum

        if remaining > 0:
            idx = 0
            while remaining > 0 and any(a < max_frames for a in allocations):
                if allocations[idx] < max_frames:
                    allocations[idx] += 1
                    remaining -= 1
                idx = (idx + 1) % safe_num_beats

            # If total_frames still exceeds max 8.0s per beat, assign remaining hold to the last beat
            # so prior beats remain strictly locked inside 6.0-8.0s micro-segments.
            if remaining > 0:
                allocations[-1] += remaining

        return allocations

    def schedule_beats(
        self,
        normalized_beats: List[Any],
        total_frames: int,
        fps: float,
        current_frame: int,
    ) -> Dict[str, Any]:
        safe_fps = max(1.0, float(fps))
        safe_total_frames = max(1, int(total_frames))
        safe_current_frame = max(0, min(safe_total_frames - 1, int(current_frame)))

        cleaned_beats = [b for b in (normalized_beats or []) if self._extract_beat_text(b)]
        if not cleaned_beats:
            cleaned_beats = [{"beat_index": 0, "raw_text": "", "physical_action": ""}]

        frame_allocations = self._compute_segment_frames(
            num_beats=len(cleaned_beats),
            total_frames=safe_total_frames,
            fps=safe_fps,
        )

        scheduled_beats: List[ScheduledMicroBeat] = []
        cursor = 0
        active_beat: Optional[ScheduledMicroBeat] = None

        for idx, beat in enumerate(cleaned_beats):
            raw_text = self._extract_raw_text(beat)
            physical_action = self._extract_beat_text(beat)
            span = frame_allocations[idx]
            start_f = cursor
            end_f = cursor + span - 1
            cursor = end_f + 1

            start_t = round(start_f / safe_fps, 3)
            end_t = round((end_f + 1) / safe_fps, 3)
            dur_t = round((end_f - start_f + 1) / safe_fps, 3)

            if safe_current_frame < start_f:
                status = "future"
            elif start_f <= safe_current_frame <= end_f:
                status = "active"
            else:
                status = "completed"

            item = ScheduledMicroBeat(
                beat_index=idx,
                beat_id=f"beat_{idx + 1:02d}",
                raw_text=raw_text,
                physical_action=physical_action,
                start_frame=start_f,
                end_frame=end_f,
                start_time_sec=start_t,
                end_time_sec=end_t,
                duration_sec=dur_t,
                status=status,
            )
            scheduled_beats.append(item)
            if status == "active":
                active_beat = item

        if active_beat is None:
            # Fallback to nearest last beat if timeline spans beyond allocated cursor
            active_beat = scheduled_beats[-1]
            active_beat.status = "active"

        completed_beats = [b for b in scheduled_beats if b.beat_index < active_beat.beat_index]
        future_beats = [b for b in scheduled_beats if b.beat_index > active_beat.beat_index]

        # Place unreached future beat descriptors verbatim into negative suppression
        future_suppression_terms: List[str] = []
        for fb in future_beats:
            text = fb.physical_action.strip()
            if text:
                future_suppression_terms.append(text)

        beat_span = max(1, active_beat.end_frame - active_beat.start_frame + 1)
        beat_progress = round((safe_current_frame - active_beat.start_frame) / max(1, beat_span - 1), 4) if beat_span > 1 else 1.0

        return {
            "fps": safe_fps,
            "total_frames": safe_total_frames,
            "current_frame": safe_current_frame,
            "segment_window_seconds": [self.min_segment_seconds, self.max_segment_seconds],
            "target_segment_seconds": self.target_segment_seconds,
            "verbatim_mode": self.verbatim_mode,
            "total_beats": len(scheduled_beats),
            "active_beat_index": active_beat.beat_index,
            "active_beat_progress": beat_progress,
            "active_beat": active_beat.to_dict(),
            "completed_beats": [b.to_dict() for b in completed_beats],
            "future_beats": [b.to_dict() for b in future_beats],
            "future_suppression_terms": future_suppression_terms,
            "timeline": [b.to_dict() for b in scheduled_beats],
        }