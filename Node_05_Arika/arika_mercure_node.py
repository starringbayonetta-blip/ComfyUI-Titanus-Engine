# FILENAME: arika_mercure_node.py
import copy

try:
    from .audio_synthesis import AudioSynthesisEngine
    from .ease_in_pacing_curve import EaseInPacingCurve
    from .inbound_media_syncer import TitanusInboundMediaSyncer
    from .production_delivery_pipeline import TitanusProductionDeliveryPipeline
    from .segment_continuity_relay import SegmentContinuityRelay
    from .video_ingestion import VideoIngestionAssetLoader
    from .video_playback_controls import VideoPlaybackControls
except ImportError:
    from audio_synthesis import AudioSynthesisEngine
    from ease_in_pacing_curve import EaseInPacingCurve
    from inbound_media_syncer import TitanusInboundMediaSyncer
    from production_delivery_pipeline import TitanusProductionDeliveryPipeline
    from segment_continuity_relay import SegmentContinuityRelay
    from video_ingestion import VideoIngestionAssetLoader
    from video_playback_controls import VideoPlaybackControls


class ArikaMercurePacingConductor:
    """
    Node 5 ('Arika Mercure' — The Pacing & Continuity Conductor) for the ComfyUI Titanus Engine.
    Accepts MINA_COLLISION_PACKET from Node 4 ('Mina Wong'), preserves all upstream keys
    (Rita + Lucy + Minnie + Mina), and emits ARIKA_PACING_PACKET for Node 6 ('Archie Boom').
    """

    CATEGORY = "Titanus Engine/Node 5 - Pacing & Continuity"
    FUNCTION = "conduct_pacing_and_continuity"
    RETURN_TYPES = ("ARIKA_PACING_PACKET", "STRING", "INT", "FLOAT")
    RETURN_NAMES = (
        "arika_pacing_packet",
        "continuity_summary",
        "total_paced_frames",
        "total_duration_sec",
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "mina_collision_packet": ("MINA_COLLISION_PACKET",),
                "curve_mode": (
                    [
                        "slow_burn_cubic",
                        "claustrophobic_exponential",
                        "quartic_surge",
                        "stepped_ratchet",
                    ],
                ),
                "segment_duration_sec": ("FLOAT", {"default": 7.0, "min": 6.0, "max": 8.0, "step": 0.25}),
                "overlap_sec": ("FLOAT", {"default": 1.0, "min": 0.25, "max": 2.0, "step": 0.25}),
                "peak_hold_frames": ("INT", {"default": 12, "min": 1, "max": 96, "step": 1}),
                "fps": ("FLOAT", {"default": 24.0, "min": 8.0, "max": 120.0, "step": 1.0}),
            },
            "optional": {
                "source_video_path": ("STRING", {"default": "", "multiline": False}),
                "source_images": ("IMAGE",),
                "inflection_point": ("FLOAT", {"default": 0.62, "min": 0.20, "max": 0.85, "step": 0.02}),
                "early_ceiling": ("FLOAT", {"default": 0.18, "min": 0.05, "max": 0.45, "step": 0.02}),
                "master_volume": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05}),
                "active_session_id": ("STRING", {"default": "titanus_session_001", "multiline": False}),
                "cloud_correlation_token": ("STRING", {"default": "", "multiline": False}),
                "playback_command": (["PLAY", "PAUSE", "STOP"],),
            },
        }

    def __init__(self):
        self.ingestion_loader = VideoIngestionAssetLoader()
        self.playback_controls = VideoPlaybackControls()
        self.audio_engine = AudioSynthesisEngine()
        self.delivery_pipeline = TitanusProductionDeliveryPipeline()
        self.inbound_syncer = TitanusInboundMediaSyncer()

    @staticmethod
    def _extract_collision_events(packet):
        events = []
        containers = [
            packet,
            packet.get("mina", {}),
            packet.get("minnie", {}),
            packet.get("lucy", {}),
            packet.get("rita", {}),
        ]
        for container in containers:
            if not isinstance(container, dict):
                continue
            for key in ("collision_events", "accessory_failures", "failure_events", "strain_peaks", "blowout_events"):
                val = container.get(key)
                if isinstance(val, list):
                    events.extend(val)
        return events

    @staticmethod
    def _extract_numeric_from_packet(packet, keys, default_val):
        containers = [packet, packet.get("mina", {}), packet.get("minnie", {}), packet.get("lucy", {}), packet.get("rita", {})]
        for container in containers:
            if not isinstance(container, dict):
                continue
            for key in keys:
                if key in container and container[key] is not None:
                    try:
                        return float(container[key])
                    except (TypeError, ValueError):
                        pass
        return float(default_val)

    @staticmethod
    def _extract_resolution(packet):
        for container in (packet, packet.get("lucy", {}), packet.get("rita", {}), packet.get("mina", {})):
            if isinstance(container, dict):
                for key in ("resolution", "target_res", "target_resolution"):
                    if key in container and container[key]:
                        return container[key]
        return "1280x720"

    def conduct_pacing_and_continuity(
        self,
        mina_collision_packet,
        curve_mode="slow_burn_cubic",
        segment_duration_sec=7.0,
        overlap_sec=1.0,
        peak_hold_frames=12,
        fps=24.0,
        source_video_path="",
        source_images=None,
        inflection_point=0.62,
        early_ceiling=0.18,
        master_volume=1.0,
        active_session_id="titanus_session_001",
        cloud_correlation_token="",
        playback_command="PLAY",
    ):
        # 1. Preserve ALL upstream keys from Node 1-4 (Rita + Lucy + Minnie + Mina)
        upstream = copy.deepcopy(mina_collision_packet) if isinstance(mina_collision_packet, dict) else {}

        # 2. Ingest source media (video file path and/or ComfyUI IMAGE tensor batch)
        fallback_frames = int(self._extract_numeric_from_packet(upstream, ("total_frames", "frame_count"), 168))
        video_meta = self.ingestion_loader.ingest_media_path(
            source_video_path, fallback_fps=fps, fallback_frames=fallback_frames
        )
        tensor_meta = self.ingestion_loader.ingest_tensor_batch(source_images, fps=fps)

        effective_fps = float(fps) if fps > 0 else float(video_meta.get("fps", 24.0))
        if tensor_meta.get("frame_count", 0) > 0:
            total_source_frames = tensor_meta["frame_count"]
        elif video_meta.get("frame_count", 0) > 0:
            total_source_frames = video_meta["frame_count"]
        else:
            total_source_frames = max(fallback_frames, 1)

        # 3. Run Ease-In Slow-Burn Curve + Claustrophobic Peak-Strain Frame Holds
        collision_events = self._extract_collision_events(upstream)
        base_strain = self._extract_numeric_from_packet(upstream, ("initial_strain", "base_strain"), 0.05)
        target_strain = self._extract_numeric_from_packet(upstream, ("peak_strain", "target_strain", "max_strain"), 1.0)

        pacing_curve = EaseInPacingCurve(
            inflection_point=inflection_point,
            early_ceiling=early_ceiling,
            default_hold_frames=peak_hold_frames,
        )
        paced_result = pacing_curve.generate_paced_timeline(
            total_source_frames=total_source_frames,
            fps=effective_fps,
            collision_events=collision_events,
            base_strain=base_strain,
            target_strain=target_strain,
            mode=curve_mode,
            hold_frames_override=peak_hold_frames,
        )

        # 4. Synchronize Playback Controls to the Paced Timeline
        total_paced_frames = paced_result["total_paced_frames"]
        self.playback_controls.configure_timeline(effective_fps, total_paced_frames)
        self.playback_controls.set_playback_state(playback_command)
        if paced_result["timeline"]:
            self.playback_controls.apply_pacing_step(paced_result["timeline"][0])
        playback_snapshot = self.playback_controls.get_playback_snapshot()

        # 5. Partition into Overlapping 6-8s Micro-Segments with Handoff Locks
        continuity_relay = SegmentContinuityRelay(
            default_segment_sec=segment_duration_sec,
            default_overlap_sec=overlap_sec,
        )
        continuity_result = continuity_relay.build_micro_segments(
            paced_timeline_result=paced_result,
            fps=effective_fps,
            upstream_packet=upstream,
            segment_duration_sec=segment_duration_sec,
            overlap_sec=overlap_sec,
            image_frames=source_images,
        )

        # 6. Align Audio Synthesis Cues onto Post-Hold Paced Frames
        audio_cues = self.audio_engine.build_synced_cue_sheet(
            collision_events=collision_events,
            paced_timeline_result=paced_result,
            fps=effective_fps,
            base_volume=master_volume,
        )

        # 7. Bake Production Delivery Manifest & Poll Cloud Sync State
        tension_load = self._extract_numeric_from_packet(
            upstream, ("current_tension_load", "tension_load", "strain_load"), 420.0
        )
        target_res = self._extract_resolution(upstream)
        if tensor_meta.get("width", 0) > 0 and tensor_meta.get("height", 0) > 0:
            target_res = f"{tensor_meta['width']}x{tensor_meta['height']}"

        delivery_receipt = self.delivery_pipeline.execute_master_pipeline_batch_bake(
            active_session_id=active_session_id,
            current_tension_load=tension_load,
            target_res=target_res,
            pacing_manifest={
                "mode": paced_result["mode"],
                "total_source_frames": paced_result["total_source_frames"],
                "total_paced_frames": total_paced_frames,
                "total_duration_sec": paced_result["total_duration_sec"],
                "hold_window_count": len(paced_result["hold_windows"]),
            },
            segments=continuity_result["segments"],
            audio_cues=audio_cues,
        )

        cloud_poll = self.inbound_syncer.polling_cloud_node_status(cloud_correlation_token)
        local_sync = self.inbound_syncer.execute_local_asset_sync(cloud_poll.get("download_url", ""))

        # 8. Assemble Synchronized ARIKA_PACING_PACKET (preserving all upstream keys)
        arika_namespace = {
            "conductor": "Arika Mercure",
            "node_index": 5,
            "ingestion": tensor_meta if tensor_meta.get("frame_count", 0) > 0 else video_meta,
            "playback_state": playback_snapshot,
            "pacing_curve": paced_result,
            "continuity_relay": continuity_result,
            "audio_cues": audio_cues,
            "delivery_pipeline": delivery_receipt,
            "inbound_sync": {
                "cloud_poll": cloud_poll,
                "local_sync": local_sync,
            },
        }

        arika_pacing_packet = copy.deepcopy(upstream)
        arika_pacing_packet["arika"] = arika_namespace
        arika_pacing_packet["arika_pacing"] = {
            "total_paced_frames": total_paced_frames,
            "total_duration_sec": paced_result["total_duration_sec"],
            "fps": effective_fps,
            "curve_mode": curve_mode,
            "hold_windows": paced_result["hold_windows"],
            "segment_count": continuity_result["segment_count"],
            "segments": continuity_result["segments"],
            "continuity_handoff_locks": continuity_result["continuity_handoff_locks"],
            "audio_cues": audio_cues,
            "delivery_receipt": delivery_receipt,
        }

        node_history = list(arika_pacing_packet.get("pipeline_node_history", []))
        if "Arika Mercure (Node 5)" not in node_history:
            node_history.append("Arika Mercure (Node 5)")
        arika_pacing_packet["pipeline_node_history"] = node_history

        summary = (
            f"Arika Mercure [Node 5] | Curve: {curve_mode} | "
            f"Source: {total_source_frames}f -> Paced: {total_paced_frames}f "
            f"({paced_result['total_duration_sec']:.2f}s @ {effective_fps:.1f}fps) | "
            f"Holds: {len(paced_result['hold_windows'])} | "
            f"Micro-Segments (6-8s): {continuity_result['segment_count']} | "
            f"Audio Cues: {len(audio_cues)} | "
            f"Pipeline: {delivery_receipt['pipeline_status']}"
        )

        return (
            arika_pacing_packet,
            summary,
            int(total_paced_frames),
            float(paced_result["total_duration_sec"]),
        )


NODE_CLASS_MAPPINGS = {
    "ArikaMercurePacingConductor": ArikaMercurePacingConductor,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ArikaMercurePacingConductor": "Arika Mercure — Pacing & Continuity Conductor (Node 5)",
}