# FILENAME: segment_continuity_relay.py
import copy


class SegmentContinuityRelay:
    """
    Splits long sequences into overlapping 6-8 second micro-segments without jarring
    camera cuts — locking the exact final frame, anatomical hand-to-body contact points,
    and rising arousal/strain intensity curve of Segment A as the starting initialization
    state of Segment B.
    """

    MIN_SEGMENT_SEC = 6.0
    MAX_SEGMENT_SEC = 8.0

    def __init__(self, default_segment_sec=7.0, default_overlap_sec=1.0):
        self.default_segment_sec = self._clamp_duration(default_segment_sec)
        self.default_overlap_sec = max(float(default_overlap_sec), 0.25)

    def _clamp_duration(self, duration_sec):
        return min(max(float(duration_sec), self.MIN_SEGMENT_SEC), self.MAX_SEGMENT_SEC)

    def extract_anatomical_contacts(self, upstream_packet):
        """
        Collects and normalizes hand-to-body contact points and collision anchors from
        upstream Rita / Lucy / Minnie / Mina packets without dropping fields.
        """
        packet = upstream_packet if isinstance(upstream_packet, dict) else {}
        contacts = []

        candidate_containers = [
            packet,
            packet.get("mina", {}),
            packet.get("minnie", {}),
            packet.get("lucy", {}),
            packet.get("rita", {}),
        ]
        candidate_keys = (
            "hand_to_body_contacts",
            "anatomical_contacts",
            "contact_points",
            "grip_anchors",
            "collision_zones",
        )

        for container in candidate_containers:
            if not isinstance(container, dict):
                continue
            for key in candidate_keys:
                raw_val = container.get(key)
                if isinstance(raw_val, list):
                    for item in raw_val:
                        if isinstance(item, dict):
                            contacts.append(copy.deepcopy(item))
                        else:
                            contacts.append({"anchor": str(item), "contact_locked": True})
                elif isinstance(raw_val, dict):
                    for anchor_name, anchor_data in raw_val.items():
                        entry = {"anchor": str(anchor_name), "contact_locked": True}
                        if isinstance(anchor_data, dict):
                            entry.update(copy.deepcopy(anchor_data))
                        else:
                            entry["value"] = anchor_data
                        contacts.append(entry)

        if not contacts:
            contacts.append(
                {
                    "anchor": "primary_hand_to_torso_contact",
                    "zone": "ribcage_lateral_brace",
                    "uv": [0.52, 0.48],
                    "pressure_weight": 1.0,
                    "contact_locked": True,
                }
            )

        return contacts

    def extract_camera_lock(self, upstream_packet):
        packet = upstream_packet if isinstance(upstream_packet, dict) else {}
        cam = (
            packet.get("camera_lock")
            or packet.get("camera")
            or (packet.get("lucy", {}).get("camera") if isinstance(packet.get("lucy"), dict) else None)
            or {}
        )
        if not isinstance(cam, dict):
            cam = {}

        return {
            "cut_policy": "LOCKED_CONTINUOUS_NO_CUT",
            "focal_length_mm": float(cam.get("focal_length_mm", 35.0)),
            "azimuth_deg": float(cam.get("azimuth_deg", 0.0)),
            "elevation_deg": float(cam.get("elevation_deg", 0.0)),
            "dolly_distance_m": float(cam.get("dolly_distance_m", 1.8)),
            "stabilization_lock": True,
        }

    def _compute_arousal_strain_state(self, timeline_entry, fps):
        strain = float(timeline_entry.get("paced_intensity", 0.0))
        delta_per_frame = float(timeline_entry.get("delta_intensity", 0.0))
        velocity_per_sec = delta_per_frame * float(fps)
        # Rising arousal curve tracks strain monotonically with heightened surge sensitivity
        arousal = min(max((strain ** 0.88) * 0.96 + (0.04 if delta_per_frame >= 0 else 0.0), 0.0), 1.0)
        return {
            "strain_intensity": round(strain, 6),
            "arousal_intensity": round(arousal, 6),
            "strain_velocity_per_sec": round(velocity_per_sec, 6),
            "phase": str(timeline_entry.get("phase", "CLAUSTROPHOBIC_CREEP")),
            "is_held_frame": bool(timeline_entry.get("is_held_frame", False)),
        }

    def _evolve_contacts_for_frame(self, base_contacts, strain_intensity):
        evolved = []
        for contact in base_contacts:
            c = copy.deepcopy(contact)
            base_pressure = float(c.get("pressure_weight", 0.75))
            c["pressure_weight"] = round(min(max(base_pressure * (0.65 + 0.55 * strain_intensity), 0.0), 1.0), 4)
            c["contact_locked"] = True
            evolved.append(c)
        return evolved

    def build_micro_segments(
        self,
        paced_timeline_result,
        fps=24.0,
        upstream_packet=None,
        segment_duration_sec=None,
        overlap_sec=None,
        image_frames=None,
    ):
        """
        Partitions the paced timeline into overlapping 6-8 second micro-segments with exact
        frame, anatomical contact, camera, and rising strain/arousal handoff locks.
        """
        fps = max(float(fps), 1.0)
        timeline = paced_timeline_result.get("timeline", [])
        total_frames = len(timeline)

        if total_frames == 0:
            return {
                "segment_count": 0,
                "segment_duration_target_sec": self._clamp_duration(segment_duration_sec or self.default_segment_sec),
                "overlap_sec": 0.0,
                "segments": [],
                "continuity_handoff_locks": [],
            }

        seg_sec = self._clamp_duration(segment_duration_sec or self.default_segment_sec)
        ov_sec = min(max(float(overlap_sec if overlap_sec is not None else self.default_overlap_sec), 0.25), seg_sec * 0.4)

        min_seg_frames = max(int(round(self.MIN_SEGMENT_SEC * fps)), 1)
        max_seg_frames = max(int(round(self.MAX_SEGMENT_SEC * fps)), min_seg_frames)
        target_seg_frames = min(max(int(round(seg_sec * fps)), min_seg_frames), max_seg_frames)
        overlap_frames = min(max(int(round(ov_sec * fps)), 1), max(target_seg_frames // 2, 1))

        base_contacts = self.extract_anatomical_contacts(upstream_packet)
        camera_lock = self.extract_camera_lock(upstream_packet)

        has_tensor_frames = image_frames is not None and hasattr(image_frames, "shape") and len(image_frames.shape) >= 1
        tensor_frame_count = int(image_frames.shape[0]) if has_tensor_frames else 0

        segments = []
        handoff_locks = []
        start_idx = 0
        seg_idx = 0
        prev_terminal_lock = None

        while start_idx < total_frames:
            raw_end_idx = min(start_idx + target_seg_frames - 1, total_frames - 1)

            # Avoid severing inside an active peak-strain hold when possible within [6s, 8s]
            if raw_end_idx < total_frames - 1 and timeline[raw_end_idx].get("is_held_frame", False):
                probe = raw_end_idx
                max_allowed_end = min(start_idx + max_seg_frames - 1, total_frames - 1)
                while probe < max_allowed_end and timeline[probe].get("is_held_frame", False):
                    probe += 1
                if not timeline[probe].get("is_held_frame", False):
                    raw_end_idx = probe

            end_idx = raw_end_idx
            start_entry = timeline[start_idx]
            end_entry = timeline[end_idx]

            # Lock Segment B's starting state strictly to Segment A's terminal handoff state
            if prev_terminal_lock is not None:
                init_state = copy.deepcopy(prev_terminal_lock)
                init_state["linked_from_segment_id"] = segments[-1]["segment_id"]
            else:
                init_arousal = self._compute_arousal_strain_state(start_entry, fps)
                init_state = {
                    "locked_frame_index": start_idx,
                    "source_frame_index": int(start_entry.get("source_frame_index", start_idx)),
                    "anatomical_contacts": self._evolve_contacts_for_frame(
                        base_contacts, init_arousal["strain_intensity"]
                    ),
                    "arousal_strain_state": init_arousal,
                    "camera_lock": copy.deepcopy(camera_lock),
                }
                if has_tensor_frames:
                    src_i = min(init_state["source_frame_index"], max(tensor_frame_count - 1, 0))
                    init_state["locked_tensor_frame_ref"] = f"source_images[{src_i}]"

            term_arousal = self._compute_arousal_strain_state(end_entry, fps)
            terminal_state = {
                "locked_frame_index": end_idx,
                "source_frame_index": int(end_entry.get("source_frame_index", end_idx)),
                "anatomical_contacts": self._evolve_contacts_for_frame(
                    base_contacts, term_arousal["strain_intensity"]
                ),
                "arousal_strain_state": term_arousal,
                "camera_lock": copy.deepcopy(camera_lock),
            }
            if has_tensor_frames:
                src_e = min(terminal_state["source_frame_index"], max(tensor_frame_count - 1, 0))
                terminal_state["locked_tensor_frame_ref"] = f"source_images[{src_e}]"

            seg_frame_count = (end_idx - start_idx) + 1
            overlap_in_frames = overlap_frames if seg_idx > 0 else 0
            segment_record = {
                "segment_id": f"seg_{seg_idx:03d}",
                "segment_index": seg_idx,
                "start_frame": start_idx,
                "end_frame": end_idx,
                "frame_count": seg_frame_count,
                "duration_sec": round(seg_frame_count / fps, 4),
                "overlap_in_frames": overlap_in_frames,
                "overlap_in_sec": round(overlap_in_frames / fps, 4),
                "init_state": init_state,
                "terminal_state": terminal_state,
                "camera_lock": copy.deepcopy(camera_lock),
            }
            segments.append(segment_record)

            if end_idx >= total_frames - 1:
                break

            # Advance next segment with exact overlap window locked to Segment A's terminal frame
            next_start = max(end_idx - overlap_frames + 1, start_idx + 1)
            overlap_end = end_idx

            # Carry Segment A's exact terminal lock into Segment B's init_state
            prev_terminal_lock = copy.deepcopy(terminal_state)

            handoff_locks.append(
                {
                    "from_segment": segment_record["segment_id"],
                    "to_segment": f"seg_{seg_idx + 1:03d}",
                    "overlap_start_frame": next_start,
                    "overlap_end_frame": overlap_end,
                    "overlap_frames": (overlap_end - next_start) + 1,
                    "locked_final_frame_index": end_idx,
                    "locked_strain": terminal_state["arousal_strain_state"]["strain_intensity"],
                    "locked_arousal": terminal_state["arousal_strain_state"]["arousal_intensity"],
                    "locked_contact_count": len(terminal_state["anatomical_contacts"]),
                    "camera_cut_prevented": True,
                }
            )

            start_idx = next_start
            seg_idx += 1

        return {
            "segment_count": len(segments),
            "segment_duration_target_sec": seg_sec,
            "overlap_sec": ov_sec,
            "fps": fps,
            "segments": segments,
            "continuity_handoff_locks": handoff_locks,
        }