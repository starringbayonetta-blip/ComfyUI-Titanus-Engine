import os
import json
from datetime import datetime


class TitanusAssetPackager:
    def __init__(self, export_directory="exports"):
        if not os.path.isabs(export_directory):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.export_dir = os.path.join(base_dir, export_directory)
        else:
            self.export_dir = export_directory
        self.ensure_export_channel_exists()

    def ensure_export_channel_exists(self):
        os.makedirs(self.export_dir, exist_ok=True)

    @staticmethod
    def _json_safe(obj):
        if isinstance(obj, (str, int, float, bool)) or obj is None:
            return obj
        if isinstance(obj, dict):
            return {str(k): TitanusAssetPackager._json_safe(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [TitanusAssetPackager._json_safe(v) for v in obj]
        if hasattr(obj, "shape"):
            return f"<Tensor shape={tuple(int(d) for d in obj.shape)}>"
        return str(obj)

    def compile_production_package(
        self,
        session_state_dict,
        current_frame_index,
        active_resolution,
        total_sequence_frames=1000,
        identity_hash=None,
    ):
        """
        Gathers active telemetry matrices and packages them into an enterprise JSON delivery manifest.
        """
        self.ensure_export_channel_exists()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        export_filename = f"manifest_delivery_{timestamp}.json"
        target_path = os.path.join(self.export_dir, export_filename)

        production_manifest_payload = {
            "metadata": {
                "engine_version": "v5.0-Alpha",
                "compilation_timestamp": timestamp,
                "target_resolution_profile": active_resolution,
                "identity_lock_hash": identity_hash,
            },
            "timeline_anchor": {
                "last_scrubbed_frame": int(current_frame_index),
                "total_sequence_frames": int(total_sequence_frames),
            },
            "calibrated_telemetry_matrices": self._json_safe(session_state_dict),
        }

        try:
            with open(target_path, "w", encoding="utf-8") as manifest_file:
                json.dump(production_manifest_payload, manifest_file, indent=4)
            print(f"📦 [PACKAGER] Production bundle cleanly compiled to disk: {target_path}")
            return {
                "status": "COMPILED",
                "filepath": target_path,
                "filename": export_filename,
                "log_message": f"✅ [EXPORT SUCCESS] Manifest container bundle sealed: {export_filename}",
            }
        except Exception as write_error:
            print(f"🚨 [PACKAGER FAILURE] Failed compiling output payload package: {write_error}")
            return {"status": "FAILED", "filepath": "", "filename": "", "log_message": str(write_error)}