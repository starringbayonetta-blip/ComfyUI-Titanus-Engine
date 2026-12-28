# FILENAME: audio_synthesis.py
import os


class AudioSynthesisEngine:
    def __init__(self, audio_root="audio/cues"):
        self.audio_root = audio_root
        # Maps failure/collision states from the accessory & collision database to sound keys
        self.audio_registry = {
            "STITCH_BURST": "fabric_rip_high_pitch.wav",
            "STRAP_POST_BLOWOUT": "leather_snap_heavy.wav",
            "SHOE_EXPLOSION": "rubber_sole_crack.wav",
            "METAL_SNAP": "metal_ping_resonance.wav",
            "DOORFRAME_WEDGE": "wood_frame_groan_tight.wav",
            "SHOULDER_WEDGE": "structural_creak_pressure.wav",
            "FLOORBOARD_GROAN": "subfloor_stress_creak.wav",
            "HEARTBEAT_SURGE": "sub_bass_pulse_swell.wav",
        }

    def resolve_failure_tag(self, event_dict):
        if not isinstance(event_dict, dict):
            return str(event_dict or "DEFAULT").upper()

        for key in ("failure_state_tag", "failure_type", "event_type", "tag", "type", "state"):
            val = event_dict.get(key)
            if val:
                normalized = str(val).strip().upper().replace(" ", "_")
                if normalized in self.audio_registry:
                    return normalized
                if "SHOE" in normalized or "SOLE" in normalized:
                    return "SHOE_EXPLOSION"
                if "STRAP" in normalized or "LEATHER" in normalized or "BELT" in normalized:
                    return "STRAP_POST_BLOWOUT"
                if "STITCH" in normalized or "SEAM" in normalized or "FABRIC" in normalized:
                    return "STITCH_BURST"
                if "METAL" in normalized or "BUCKLE" in normalized or "ZIPPER" in normalized:
                    return "METAL_SNAP"
                if "DOOR" in normalized or "FRAME" in normalized:
                    return "DOORFRAME_WEDGE"
                if "SHOULDER" in normalized or "WEDGE" in normalized:
                    return "SHOULDER_WEDGE"
                return normalized
        return "DEFAULT"

    def get_sound_cue(self, failure_state_tag, volume_multiplier=1.0, frame_index=None, timestamp_sec=None):
        """
        Retrieves the exact sound file mapping for an accessory blowout or collision cue,
        including optional synchronized frame and timestamp anchors.
        """
        tag = str(failure_state_tag or "DEFAULT").strip().upper()
        base_file = self.audio_registry.get(tag, "default_thud.wav")
        cue = {
            "failure_state_tag": tag,
            "file_path": os.path.join(self.audio_root, base_file).replace("\\", "/"),
            "filename": base_file,
            "playback_volume": round(min(max(float(volume_multiplier), 0.0), 1.0), 4),
        }
        if frame_index is not None:
            cue["paced_frame_index"] = int(frame_index)
        if timestamp_sec is not None:
            cue["timestamp_sec"] = round(float(timestamp_sec), 6)
        return cue

    def build_synced_cue_sheet(self, collision_events, paced_timeline_result, fps=24.0, base_volume=1.0):
        """
        Aligns collision and accessory failure cues to the POST-PACING timeline
        so frame holds delay subsequent audio triggers identically to the visual frame lock.
        """
        fps = max(float(fps), 1.0)
        timeline = paced_timeline_result.get("timeline", [])
        source_map = paced_timeline_result.get("source_to_paced_map", {})
        total_paced_frames = len(timeline)

        cues = []
        seen_keys = set()

        for idx, event in enumerate(collision_events or []):
            tag = self.resolve_failure_tag(event)
            raw_frame = int(
                event.get("source_frame", event.get("frame", event.get("frame_index", 0)))
                if isinstance(event, dict)
                else 0
            )
            paced_frame = int(source_map.get(raw_frame, min(raw_frame, max(total_paced_frames - 1, 0))))
            timestamp_sec = paced_frame / fps

            intensity = float(event.get("intensity", event.get("strain", 0.85))) if isinstance(event, dict) else 0.85
            vol = min(max(float(base_volume) * (0.65 + 0.35 * min(max(intensity, 0.0), 1.0)), 0.0), 1.0)

            dedupe_key = (tag, paced_frame)
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            cue = self.get_sound_cue(
                tag,
                volume_multiplier=vol,
                frame_index=paced_frame,
                timestamp_sec=timestamp_sec,
            )
            cue["cue_id"] = f"cue_{idx:03d}_{tag.lower()}"
            cue["source_frame_index"] = raw_frame
            cue["is_during_frame_hold"] = bool(
                0 <= paced_frame < total_paced_frames and timeline[paced_frame].get("is_held_frame", False)
            )
            cues.append(cue)

        # Ensure every peak-strain hold window has an accompanying acoustic anchor
        for hold_idx, hold_win in enumerate(paced_timeline_result.get("hold_windows", [])):
            hold_start = int(hold_win.get("paced_start_frame", 0))
            hold_reason = str(hold_win.get("reason", "PEAK_STRAIN_HOLD"))
            hold_tag = self.resolve_failure_tag({"event_type": hold_reason})
            if (hold_tag, hold_start) not in seen_keys:
                seen_keys.add((hold_tag, hold_start))
                cue = self.get_sound_cue(
                    hold_tag,
                    volume_multiplier=min(max(float(base_volume), 0.0), 1.0),
                    frame_index=hold_start,
                    timestamp_sec=hold_start / fps,
                )
                cue["cue_id"] = f"hold_cue_{hold_idx:03d}_{hold_tag.lower()}"
                cue["source_frame_index"] = int(hold_win.get("source_frame", hold_start))
                cue["is_during_frame_hold"] = True
                cues.append(cue)

        cues.sort(key=lambda item: (item.get("paced_frame_index", 0), item.get("cue_id", "")))
        return cues