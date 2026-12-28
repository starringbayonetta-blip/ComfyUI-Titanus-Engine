import os
import json


class TitanusDistributionAssetPackager:
    def __init__(self, project_root=None):
        self.project_root = project_root if project_root else os.path.dirname(os.path.abspath(__file__))
        self.build_manifest_path = os.path.join(self.project_root, "build_manifest.json")

    def scan_and_map_runtime_dependencies(self):
        """Scans folder tracks to compile an asset and core engine module distribution index."""
        asset_map = {
            "interface_skins": [],
            "custom_fonts": [],
            "brand_icon_assets": [],
            "telemetry_profiles": [],
            "core_engine_modules": [],
        }

        assets_dir = os.path.join(self.project_root, "assets")
        os.makedirs(assets_dir, exist_ok=True)

        for category in ("interface_skins", "custom_fonts", "brand_icon_assets", "telemetry_profiles"):
            category_path = os.path.join(assets_dir, category)
            os.makedirs(category_path, exist_ok=True)

            for file in sorted(os.listdir(category_path)):
                if os.path.isfile(os.path.join(category_path, file)):
                    asset_map[category].append(os.path.join("assets", category, file))

        for file in sorted(os.listdir(self.project_root)):
            if file.endswith(".py") and os.path.isfile(os.path.join(self.project_root, file)):
                asset_map["core_engine_modules"].append(file)

        return asset_map

    def compile_standalone_distribution_manifest(self):
        """Compiles the explicit binary layout manifest for the standalone compiler."""
        print("📦 [ASSET PACKAGER] Tracking local visual skin and asset dependencies...")
        dependency_map = self.scan_and_map_runtime_dependencies()

        manifest_data = {
            "engine_version": "1.0.0-Beta-Phase20",
            "target_build_format": "STANDALONE_EXECUTABLE",
            "enforced_identity_shield": "ACTIVE",
            "included_assets": dependency_map,
        }

        with open(self.build_manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=4)

        total_files = sum(len(v) for v in dependency_map.values())
        log_msg = f"📦 [ASSET PACKAGER] Manifest compiled with {total_files} linked files."
        print(log_msg)
        return self.build_manifest_path


if __name__ == "__main__":
    packager = TitanusDistributionAssetPackager()
    packager.compile_standalone_distribution_manifest()