import os
import sys
from datetime import datetime, timezone

# Support both package-relative imports (ComfyUI custom_nodes) and direct execution
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

try:
    from .anatomical_solver_core import TitanusAnatomicalSolverCore
    from .anatomical_zones import AnatomicalZonesGrid
    from .skeletal_muscle_anchors import TitanusSkeletalMuscleAnchors
    from .skeletal_mesh_deformer import TitanusSkeletalMeshDeformer
    from .internal_skeletal_constraints import TitanusSkeletalConstraints
    from .shot_library import ShotLibraryCatalog
    from .asset_validator import TitanusAssetValidator
    from .config_manager import ProfileConfigManager
    from .asset_packager import TitanusAssetPackager
    from .asset_profiler import TitanusAssetProfiler
    from .dist_asset_packager import TitanusDistributionAssetPackager
except ImportError:
    from anatomical_solver_core import TitanusAnatomicalSolverCore
    from anatomical_zones import AnatomicalZonesGrid
    from skeletal_muscle_anchors import TitanusSkeletalMuscleAnchors
    from skeletal_mesh_deformer import TitanusSkeletalMeshDeformer
    from internal_skeletal_constraints import TitanusSkeletalConstraints
    from shot_library import ShotLibraryCatalog
    from asset_validator import TitanusAssetValidator
    from config_manager import ProfileConfigManager
    from asset_packager import TitanusAssetPackager
    from asset_profiler import TitanusAssetProfiler
    from dist_asset_packager import TitanusDistributionAssetPackager


class TitanusRitaDuvalNode:
    """
    Node 1 ('Rita Duval' — The Identity Gatekeeper) for the Modular ComfyUI Titanus Engine.
    Locks face seed, skin tone, and natural athletic bone-to-muscle ratios across monumental scale
    and emits a synchronized RITA_IDENTITY_PACKET for Node 2 ('Lucy Heart').
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "face_seed": ("INT", {"default": 420771, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "skin_tone_hex": ("STRING", {"default": "#C68B6B", "multiline": False}),
                "target_scale_factor": ("FLOAT", {"default": 1.0, "min": 1.0, "max": 50.0, "step": 0.1}),
                "base_height_meters": ("FLOAT", {"default": 1.72, "min": 1.40, "max": 2.20, "step": 0.01}),
                "athletic_muscle_tone": ("FLOAT", {"default": 1.0, "min": 0.80, "max": 1.50, "step": 0.01}),
                "joint_splay_angle_deg": ("FLOAT", {"default": 12.0, "min": 0.0, "max": 90.0, "step": 0.5}),
                "shot_perspective": (
                    ["worms_eye", "bystander_perspective", "drone_flyover", "eye_level"],
                    {"default": "worms_eye"},
                ),
                "target_resolution": (["1080p", "4K_UHD", "IMAX_DCI"], {"default": "4K_UHD"}),
                "frame_index": ("INT", {"default": 0, "min": 0, "max": 100000}),
            },
            "optional": {
                "reference_image": ("IMAGE",),
                "reference_asset_path": ("STRING", {"default": "", "multiline": False}),
                "feet_length_mult": ("FLOAT", {"default": 1.0, "min": 0.70, "max": 1.50, "step": 0.01}),
                "feet_width_mult": ("FLOAT", {"default": 1.0, "min": 0.70, "max": 1.50, "step": 0.01}),
                "calf_mass_mult": ("FLOAT", {"default": 1.0, "min": 0.70, "max": 1.50, "step": 0.01}),
                "thigh_mass_mult": ("FLOAT", {"default": 1.0, "min": 0.70, "max": 1.50, "step": 0.01}),
                "pelvic_width_mult": ("FLOAT", {"default": 1.0, "min": 0.70, "max": 1.50, "step": 0.01}),
                "room_ceiling_meters": ("FLOAT", {"default": 6.0, "min": 2.5, "max": 500.0, "step": 0.5}),
                "room_width_meters": ("FLOAT", {"default": 15.0, "min": 3.0, "max": 500.0, "step": 0.5}),
                "export_manifest": ("BOOLEAN", {"default": True}),
                "save_preset": ("BOOLEAN", {"default": False}),
                "preset_name": ("STRING", {"default": "rita_duval_default", "multiline": False}),
            },
        }

    RETURN_TYPES = ("RITA_IDENTITY_PACKET", "STRING", "STRING")
    RETURN_NAMES = ("rita_identity_packet", "telemetry_summary", "manifest_filepath")
    FUNCTION = "execute_identity_gatekeeper"
    CATEGORY = "Titanus Engine/Node 1 - Rita Duval"
    OUTPUT_NODE = True

    def __init__(self):
        self.solver_core = TitanusAnatomicalSolverCore()
        self.zones_grid = AnatomicalZonesGrid()
        self.muscle_anchors = TitanusSkeletalMuscleAnchors()
        self.mesh_deformer = TitanusSkeletalMeshDeformer()
        self.skeletal_constraints = TitanusSkeletalConstraints()
        self.shot_catalog = ShotLibraryCatalog()
        self.asset_validator = TitanusAssetValidator()
        self.config_manager = ProfileConfigManager()
        self.asset_packager = TitanusAssetPackager()
        self.asset_profiler = TitanusAssetProfiler()
        self.dist_packager = TitanusDistributionAssetPackager()

    def execute_identity_gatekeeper(
        self,
        face_seed,
        skin_tone_hex,
        target_scale_factor,
        base_height_meters,
        athletic_muscle_tone,
        joint_splay_angle_deg,
        shot_perspective,
        target_resolution,
        frame_index,
        reference_image=None,
        reference_asset_path="",
        feet_length_mult=1.0,
        feet_width_mult=1.0,
        calf_mass_mult=1.0,
        thigh_mass_mult=1.0,
        pelvic_width_mult=1.0,
        room_ceiling_meters=6.0,
        room_width_meters=15.0,
        export_manifest=True,
        save_preset=False,
        preset_name="rita_duval_default",
    ):
        # 1. Security & Asset Validation (image tensor / local image or video path)
        asset_validation = self.asset_validator.validate_identity_reference_asset(
            asset_path=reference_asset_path,
            image_tensor=reference_image,
        )
        if not asset_validation["is_valid"]:
            raise ValueError(asset_validation["log_message"])

        # 2. Identity Anchoring (locks face seed, skin tone, and natural athletic archetype)
        identity_lock = self.muscle_anchors.lock_character_identity(
            face_seed=face_seed,
            skin_tone_hex=skin_tone_hex,
            base_height_meters=base_height_meters,
        )

        # 3. Zone Grid Updates & Bone-to-Muscle Proportional Locks
        self.zones_grid.batch_update_zones(
            {
                "feet": {
                    "length_multiplier": feet_length_mult,
                    "width_multiplier": feet_width_mult,
                    "toe_splay": 1.0,
                },
                "legs": {
                    "calf_mass": calf_mass_mult,
                    "thigh_mass": thigh_mass_mult,
                },
                "pelvic_frame": {
                    "abdominal_width": pelvic_width_mult,
                    "explicit_volume": 1.0,
                },
            }
        )

        anchor_lock_report = self.muscle_anchors.enforce_bone_to_muscle_locks(
            target_scale_factor=target_scale_factor,
            requested_athletic_tone=athletic_muscle_tone,
            zone_grid_dict=self.zones_grid.get_zone_snapshot(),
        )
        self.zones_grid.apply_proportional_clamps(anchor_lock_report["clamped_zone_multipliers"])

        # 4. Macro Skeletal Expansion & Scale Sync
        scale_sync = self.solver_core.sync_target_scale(target_scale_factor)
        thigh_radius_cm = anchor_lock_report["locked_muscle_radii_meters"]["thigh_radius_m"] * 100.0
        macro_expansion = self.solver_core.calculate_macro_skeletal_expansion(
            base_dimension_value=anchor_lock_report["scaled_bone_dimensions_meters"]["femur_length"]
            * self.muscle_anchors.BONE_TO_MUSCLE_RATIOS["femur_to_thigh_radius"]
            / max(1.0, float(target_scale_factor)),
            slider_input_ratio=anchor_lock_report["locked_athletic_tone"],
            global_scale_factor=target_scale_factor,
            height_meters=base_height_meters,
        )

        # 5. Surface Skin Deformation (Anti-bloat locked)
        skin_displacement = self.mesh_deformer.compute_outer_surface_skin_displacement(
            muscle_bulge_multiplier=athletic_muscle_tone,
            structural_radius_units=thigh_radius_cm,
            max_allowed_bulge_ratio=anchor_lock_report["max_allowed_bulge_ratio"],
        )

        # 6. Joint & Spatial Room Constraints
        joint_constraints = self.skeletal_constraints.enforce_skeletal_joint_boundaries(joint_splay_angle_deg)
        self.skeletal_constraints.configure_spatial_room_boundaries(
            width_x=room_width_meters,
            depth_y=room_width_meters,
            ceiling_z=room_ceiling_meters,
        )
        room_intersections = self.skeletal_constraints.check_room_geometry_intersections(
            current_height_meters=anchor_lock_report["scaled_height_meters"],
            current_width_meters=anchor_lock_report["scaled_shoulder_span_meters"],
            current_depth_meters=anchor_lock_report["locked_muscle_radii_meters"]["foot_length_m"],
        )

        # 7. Scale-Compensated Cinematography
        camera_framing = self.shot_catalog.compute_scale_compensated_shot(
            angle_key=shot_perspective,
            subject_height_meters=anchor_lock_report["scaled_height_meters"],
        )

        # 8. Optional Config Preset Serialization
        preset_payload = {
            "face_seed": identity_lock["face_seed"],
            "skin_tone_hex": identity_lock["skin_tone_hex"],
            "base_height_meters": identity_lock["base_height_meters"],
            "target_scale_factor": scale_sync["scale"],
            "locked_athletic_tone": anchor_lock_report["locked_athletic_tone"],
            "shot_perspective": shot_perspective,
            "target_resolution": target_resolution,
        }
        preset_saved = False
        if save_preset:
            preset_saved = self.config_manager.save_named_preset(preset_name, preset_payload)

        # 9. Synchronized Packet Assembly (Ready for Node 2: 'Lucy Heart')
        serializable_telemetry = {
            "identity_lock": identity_lock,
            "scale_sync": scale_sync,
            "macro_expansion": macro_expansion,
            "proportional_anchors": anchor_lock_report,
            "zones_snapshot": self.zones_grid.get_zone_snapshot(),
            "skin_displacement": skin_displacement,
            "joint_constraints": joint_constraints,
            "room_intersections": room_intersections,
            "cinematography": {
                "shot_perspective": shot_perspective,
                "target_resolution": target_resolution,
                "frame_index": int(frame_index),
                "camera_framing": camera_framing,
            },
            "asset_validation": asset_validation,
        }

        manifest_result = {"status": "SKIPPED", "filepath": "", "filename": "", "log_message": "Manifest export disabled."}
        if export_manifest:
            manifest_result = self.asset_packager.compile_production_package(
                session_state_dict=serializable_telemetry,
                current_frame_index=frame_index,
                active_resolution=target_resolution,
                identity_hash=identity_lock["identity_lock_hash"],
            )

        export_registry = self.asset_profiler.auto_scan_and_profile_manifests()
        dist_manifest_path = self.dist_packager.compile_standalone_distribution_manifest()

        rita_identity_packet = {
            "packet_version": "1.0.0",
            "node_origin": "Node_1_Rita_Duval_Identity_Gatekeeper",
            "next_target_node": "Node_2_Lucy_Heart",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "identity_lock": {
                **identity_lock,
                "reference_image_tensor": reference_image,
                "asset_validation": asset_validation,
            },
            "scale_and_solver": {
                "target_scale_factor": scale_sync["scale"],
                "solved_height_meters": anchor_lock_report["scaled_height_meters"],
                "solved_shoulder_span_meters": anchor_lock_report["scaled_shoulder_span_meters"],
                "scale_sync": scale_sync,
                "macro_expansion_telemetry": macro_expansion,
            },
            "proportional_anchors": anchor_lock_report,
            "zones_snapshot": self.zones_grid.get_zone_snapshot(),
            "mesh_and_constraints": {
                "skin_displacement": skin_displacement,
                "joint_constraints": joint_constraints,
                "room_intersections": room_intersections,
            },
            "cinematography": serializable_telemetry["cinematography"],
            "pipeline_artifacts": {
                "manifest_export": manifest_result,
                "export_registry_count": len(export_registry),
                "latest_manifest": self.asset_profiler.get_latest_manifest_summary(),
                "distribution_manifest_path": dist_manifest_path,
                "preset_saved": preset_saved,
            },
        }

        breach_tags = ", ".join(room_intersections["tags"]) if room_intersections["breached"] else "NONE"
        telemetry_summary = (
            f"[RITA DUVAL GATEKEEPER] Seed={identity_lock['face_seed']} | "
            f"Skin={identity_lock['skin_tone_hex']} | "
            f"Scale={scale_sync['scale']}x ({anchor_lock_report['scaled_height_meters']}m) | "
            f"Tone={anchor_lock_report['locked_athletic_tone']} "
            f"(BloatIntercepted={anchor_lock_report['bloat_intercepted']}) | "
            f"Joint={joint_constraints['final_angle_degrees']}deg | "
            f"RoomBreaches={breach_tags} | "
            f"CamDist={camera_framing['recommended_standoff_meters']}m | "
            f"Hash={identity_lock['identity_lock_hash'][:12]}"
        )

        return (rita_identity_packet, telemetry_summary, manifest_result["filepath"])


NODE_CLASS_MAPPINGS = {
    "TitanusRitaDuvalNode": TitanusRitaDuvalNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "TitanusRitaDuvalNode": "Titanus Node 1: Rita Duval (Identity Gatekeeper)",
}