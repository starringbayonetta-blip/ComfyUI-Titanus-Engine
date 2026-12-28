# FILENAME: ease_in_pacing_curve.py
import math


class EaseInPacingCurve:
    """
    Enforces non-linear slow-burn expansion curves (holding subtle, tight increments
    early to build claustrophobic suspense before triggering mass surges) and injects
    claustrophobic frame holds on peak-strain moments (bursting shoes, doorframe wedges).
    """

    SUPPORTED_MODES = (
        "slow_burn_cubic",
        "claustrophobic_exponential",
        "quartic_surge",
        "stepped_ratchet",
    )

    PEAK_STRAIN_KEYWORDS = (
        "SHOE_EXPLOSION",
        "DOORFRAME_WEDGE",
        "SHOULDER_WEDGE",
        "STRAP_POST_BLOWOUT",
        "STITCH_BURST",
        "METAL_SNAP",
        "PEAK_STRAIN",
        "COLLISION_LOCK",
    )

    def __init__(
        self,
        inflection_point=0.62,
        early_ceiling=0.18,
        surge_power=3.2,
        hold_threshold=0.78,
        default_hold_frames=12,
    ):
        self.inflection_point = min(max(float(inflection_point), 0.15), 0.90)
        self.early_ceiling = min(max(float(early_ceiling), 0.03), 0.48)
        self.surge_power = max(float(surge_power), 1.5)
        self.hold_threshold = min(max(float(hold_threshold), 0.40), 0.98)
        self.default_hold_frames = max(int(default_hold_frames), 1)

    def evaluate_curve(self, u, mode="slow_burn_cubic"):
        """
        Maps normalized source progress u in [0, 1] -> paced expansion intensity in [0, 1].
        """
        u = min(max(float(u), 0.0), 1.0)
        mode = mode if mode in self.SUPPORTED_MODES else "slow_burn_cubic"
        p = self.inflection_point
        c = self.early_ceiling

        if mode == "slow_burn_cubic":
            if u <= p:
                local_u = u / p
                return c * (local_u ** 3.0)
            local_u = (u - p) / max(1.0 - p, 1e-6)
            return c + (1.0 - c) * (local_u ** 2.2)

        if mode == "claustrophobic_exponential":
            if u <= p:
                local_u = u / p
                denom = math.exp(3.5) - 1.0
                return c * ((math.exp(3.5 * local_u) - 1.0) / denom)
            local_u = (u - p) / max(1.0 - p, 1e-6)
            return c + (1.0 - c) * (1.0 - (1.0 - local_u) ** 1.35) * (local_u ** 0.75)

        if mode == "quartic_surge":
            if u <= p:
                local_u = u / p
                return c * (local_u ** 4.0)
            local_u = (u - p) / max(1.0 - p, 1e-6)
            return c + (1.0 - c) * (local_u ** self.surge_power)

        # stepped_ratchet: tight micro-ratchet holds during early buildup before surge
        if u <= p:
            steps = 6.0
            local_u = u / p
            quantized = math.floor(local_u * steps) / steps
            micro_creep = (local_u - quantized) * 0.25
            return min(c, c * ((quantized + micro_creep) ** 2.0))
        local_u = (u - p) / max(1.0 - p, 1e-6)
        return c + (1.0 - c) * (local_u ** 2.4)

    def _classify_phase(self, u, paced_val, is_held):
        if is_held:
            return "PEAK_STRAIN_HOLD"
        if u <= self.inflection_point:
            return "CLAUSTROPHOBIC_CREEP"
        if paced_val >= 0.92:
            return "PEAK_BURST_SURGE"
        return "MASS_SURGE"

    def _extract_hold_anchors(self, total_source_frames, collision_events, hold_frames_override=None):
        """
        Identifies source frames requiring claustrophobic frame holds based on explicit
        collision/failure events (bursting shoes, shoulders wedged in doorframes, etc.).
        """
        hold_map = {}
        default_hold = max(int(hold_frames_override or self.default_hold_frames), 1)

        for event in collision_events or []:
            if not isinstance(event, dict):
                continue
            src_frame = int(event.get("source_frame", event.get("frame", event.get("frame_index", -1))))
            if src_frame < 0 or src_frame >= total_source_frames:
                continue

            event_tag = str(
                event.get("failure_state_tag")
                or event.get("failure_type")
                or event.get("event_type")
                or event.get("tag")
                or "PEAK_STRAIN"
            ).upper()
            severity = float(event.get("severity", event.get("intensity", event.get("strain", 0.85))))
            explicit_hold = event.get("hold_frames")

            is_peak_keyword = any(kw in event_tag for kw in self.PEAK_STRAIN_KEYWORDS)
            if is_peak_keyword or severity >= self.hold_threshold or explicit_hold:
                hold_len = int(explicit_hold) if explicit_hold else max(int(round(default_hold * (0.75 + 0.5 * severity))), 2)
                if src_frame not in hold_map or hold_len > hold_map[src_frame]["hold_frames"]:
                    hold_map[src_frame] = {
                        "hold_frames": hold_len,
                        "reason": event_tag,
                        "severity": min(max(severity, 0.0), 1.0),
                    }

        return hold_map

    def generate_paced_timeline(
        self,
        total_source_frames,
        fps=24.0,
        collision_events=None,
        base_strain=0.05,
        target_strain=1.0,
        mode="slow_burn_cubic",
        hold_frames_override=None,
    ):
        """
        Generates a synchronized frame-by-frame timeline combining non-linear slow-burn
        pacing curves with injected claustrophobic frame holds on peak-strain events.
        """
        total_source_frames = max(int(total_source_frames), 1)
        fps = max(float(fps), 1.0)
        base_strain = min(max(float(base_strain), 0.0), 0.99)
        target_strain = min(max(float(target_strain), base_strain + 0.01), 1.0)

        hold_anchors = self._extract_hold_anchors(
            total_source_frames, collision_events, hold_frames_override=hold_frames_override
        )

        # Guarantee at least one peak-strain hold near the climax if none were injected
        if not hold_anchors and total_source_frames >= 12:
            climax_frame = min(int(round(total_source_frames * 0.84)), total_source_frames - 1)
            hold_anchors[climax_frame] = {
                "hold_frames": max(int(hold_frames_override or self.default_hold_frames), 2),
                "reason": "PEAK_STRAIN_CLIMAX_LOCK",
                "severity": 0.95,
            }

        timeline = []
        source_to_paced_map = {}
        hold_windows = []
        paced_idx = 0
        prev_intensity = base_strain
        peak_intensity = 0.0
        peak_strain_frame = 0

        for src_idx in range(total_source_frames):
            u = src_idx / float(max(total_source_frames - 1, 1))
            curve_val = self.evaluate_curve(u, mode=mode)
            scaled_intensity = base_strain + (target_strain - base_strain) * curve_val

            source_to_paced_map[src_idx] = paced_idx
            hold_info = hold_anchors.get(src_idx)

            if hold_info:
                hold_count = hold_info["hold_frames"]
                hold_start = paced_idx
                for h in range(hold_count):
                    # Subtle claustrophobic micro-tremor without advancing expansion
                    tremor = 0.0025 * math.sin((h / max(hold_count, 1)) * math.pi * 4.0)
                    held_val = min(max(scaled_intensity + tremor, 0.0), 1.0)
                    delta = held_val - prev_intensity
                    prev_intensity = held_val

                    if held_val >= peak_intensity:
                        peak_intensity = held_val
                        peak_strain_frame = paced_idx

                    timeline.append(
                        {
                            "paced_frame_index": paced_idx,
                            "source_frame_index": src_idx,
                            "source_normalized_t": round(u, 6),
                            "paced_intensity": round(held_val, 6),
                            "delta_intensity": round(delta, 6),
                            "is_held_frame": True,
                            "hold_step": h + 1,
                            "hold_total": hold_count,
                            "hold_reason": hold_info["reason"],
                            "phase": "PEAK_STRAIN_HOLD",
                            "timestamp_sec": round(paced_idx / fps, 6),
                        }
                    )
                    paced_idx += 1

                hold_windows.append(
                    {
                        "source_frame": src_idx,
                        "paced_start_frame": hold_start,
                        "paced_end_frame": paced_idx - 1,
                        "hold_frames": hold_count,
                        "hold_duration_sec": round(hold_count / fps, 4),
                        "reason": hold_info["reason"],
                        "severity": hold_info["severity"],
                    }
                )
            else:
                delta = scaled_intensity - prev_intensity
                prev_intensity = scaled_intensity

                if scaled_intensity >= peak_intensity:
                    peak_intensity = scaled_intensity
                    peak_strain_frame = paced_idx

                timeline.append(
                    {
                        "paced_frame_index": paced_idx,
                        "source_frame_index": src_idx,
                        "source_normalized_t": round(u, 6),
                        "paced_intensity": round(scaled_intensity, 6),
                        "delta_intensity": round(delta, 6),
                        "is_held_frame": False,
                        "hold_step": 0,
                        "hold_total": 0,
                        "hold_reason": "",
                        "phase": self._classify_phase(u, curve_val, False),
                        "timestamp_sec": round(paced_idx / fps, 6),
                    }
                )
                paced_idx += 1

        total_paced = len(timeline)
        return {
            "mode": mode,
            "fps": fps,
            "total_source_frames": total_source_frames,
            "total_paced_frames": total_paced,
            "total_duration_sec": round(total_paced / fps, 4),
            "inflection_point": self.inflection_point,
            "early_ceiling": self.early_ceiling,
            "peak_strain_frame": peak_strain_frame,
            "peak_intensity": round(peak_intensity, 6),
            "hold_windows": hold_windows,
            "source_to_paced_map": source_to_paced_map,
            "timeline": timeline,
        }