# FILENAME: production_delivery_pipeline.py
import json
import os
from datetime import datetime, timezone


class TitanusProductionDeliveryPipeline:
    def __init__(self, delivery_root="exports/delivery_packages"):
        self.delivery_root = delivery_root
        self.ensure_pipeline_paths_exist()

    def ensure_pipeline_paths_exist(self):
        if self.delivery_root and not os.path.exists(self.delivery_root):
            os.makedirs(self.delivery_root, exist_ok=True)

    @staticmethod
    def _normalize_resolution(target_res):
        if isinstance(target_res, dict):
            w = int(target_res.get("width", target_res.get("w", 1280)))
            h = int(target_res.get("height", target_res.get("h", 720)))
            return f"{w}x{h}"
        if isinstance(target_res, (tuple, list)) and len(target_res) >= 2:
            return f"{int(target_res[0])}x{int(target_res[1])}"
        return str(target_res or "1280x720")

    def execute_master_pipeline_batch_bake(
        self,
        active_session_id,
        current_tension_load,
        target_res,
        pacing_manifest=None,
        segments=None,
        audio_cues=None,
        write_manifest=True,
    ):
        """
        Coordinates final pipeline data assembly, writes a verifiable delivery manifest,
        and verifies deployment readiness for cloud rendering.
        """
        self.ensure_pipeline_paths_exist()
        safe_session = str(active_session_id or "default_session").strip().replace(" ", "_")
        tension_val = float(current_tension_load)
        res_lock = self._normalize_resolution(target_res)

        print(f"🎬 [PIPELINE] Initializing master delivery batch bake for session: {safe_session}")

        is_pipeline_clear = tension_val < 1000.0
        delivery_status = "READY_FOR_DEPLOYMENT" if is_pipeline_clear else "STRESS_CRITICAL_RECALIBRATE"

        package_name = f"production_delivery_bundle_{safe_session}.pkg"
        final_delivery_path = os.path.join(self.delivery_root, package_name)

        manifest_payload = {
            "session_id": safe_session,
            "baked_at_utc": datetime.now(timezone.utc).isoformat(),
            "pipeline_status": delivery_status,
            "tension_load": tension_val,
            "resolution_lock": res_lock,
            "pacing_summary": pacing_manifest or {},
            "segment_count": len(segments or []),
            "segments": segments or [],
            "audio_cue_count": len(audio_cues or []),
            "audio_cues": audio_cues or [],
        }

        if write_manifest:
            with open(final_delivery_path, "w", encoding="utf-8") as fh:
                json.dump(manifest_payload, fh, indent=2)

        log_msg = (
            f"🚀 [PIPELINE SUCCESS] Master bundle baked and cleared for cloud execution: {package_name}"
            if is_pipeline_clear
            else f"⚠️ [PIPELINE HOLD] Tension load ({tension_val}) exceeded threshold; recalibration required."
        )

        return {
            "pipeline_status": delivery_status,
            "package_target_path": final_delivery_path.replace("\\", "/"),
            "package_filename": package_name,
            "resolution_lock": res_lock,
            "tension_load": tension_val,
            "manifest_written": bool(write_manifest),
            "segment_count": len(segments or []),
            "audio_cue_count": len(audio_cues or []),
            "log_message": log_msg,
        }