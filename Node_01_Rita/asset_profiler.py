import os
import json


class TitanusAssetProfiler:
    def __init__(self, target_directory="exports"):
        if not os.path.isabs(target_directory):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.target_dir = os.path.join(base_dir, target_directory)
        else:
            self.target_dir = target_directory
        self.profile_registry = {}

    def auto_scan_and_profile_manifests(self):
        """
        Scans local hard drive exports, parses metadata steps, and compiles a clean asset registry.
        """
        if not os.path.exists(self.target_dir):
            return self.profile_registry

        self.profile_registry.clear()
        all_files = sorted(os.listdir(self.target_dir))
        json_manifests = [f for f in all_files if f.startswith("manifest_delivery_") and f.endswith(".json")]

        print(f"📊 [PROFILER] Analyzing {len(json_manifests)} local export containers on disk...")

        for manifest_name in json_manifests:
            full_path = os.path.join(self.target_dir, manifest_name)
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                metadata = data.get("metadata", {})
                timeline = data.get("timeline_anchor", {})

                res_profile = metadata.get("target_resolution_profile", "UNKNOWN")
                last_frame = int(timeline.get("last_scrubbed_frame", 0))

                self.profile_registry[manifest_name] = {
                    "resolution": res_profile,
                    "scrubbed_depth": f"Frame {last_frame:04d}",
                    "file_bytes": os.path.getsize(full_path),
                    "engine_version": metadata.get("engine_version", "UNKNOWN"),
                    "identity_lock_hash": metadata.get("identity_lock_hash"),
                }
            except Exception as read_error:
                print(f"🚨 [PROFILER FAULT] Skipped processing broken container {manifest_name}: {read_error}")

        print(f"✅ [PROFILER SUCCESS] Master asset categorization matrix compiled for {len(self.profile_registry)} keys.")
        return self.profile_registry

    def get_latest_manifest_summary(self):
        if not self.profile_registry:
            self.auto_scan_and_profile_manifests()
        if not self.profile_registry:
            return None
        latest_key = sorted(self.profile_registry.keys())[-1]
        return {"filename": latest_key, **self.profile_registry[latest_key]}