# FILENAME: lucy_heart_node.py
from __future__ import annotations
import json
import os
from typing import Any, Dict, Optional, Tuple

try:
    from .camera_matrix import CameraMatrixEngine
    from .frame_buffer import HighSpeedVideoFrameBuffer
    from .physics_core import PhysicsCore
    from .timeline_editor import InterpolationCurve, Keyframe, TitanusTimelineEditor
except ImportError:
    from camera_matrix import CameraMatrixEngine
    from frame_buffer import HighSpeedVideoFrameBuffer
    from physics_core import PhysicsCore
    from timeline_editor import InterpolationCurve, Keyframe, TitanusTimelineEditor


def _load_user_presets() -> Dict[str, Any]:
    preset_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_presets.json")
    if not os.path.isfile(preset_path):
        return {}
    try:
        with open(preset_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


class LucyHeartMassScaleTracker:
    """
    Titanus Engine Node 2 ('Lucy Heart' — The Mass & Scale Tracker).
    Consumes RITA_IDENTITY_PACKET from Node 1 ('Rita Duval') and outputs a
    synchronized LUCY_SCALE_PACKET for Node 3 ('Minnie Parker').
    """

    CATEGORY = "Titanus Engine/Node 2 - Mass & Scale"
    FUNCTION = "track_mass_and_scale"
    RETURN_TYPES = ("LUCY_SCALE_PACKET", "FLOAT", "FLOAT", "FLOAT", "STRING")
    RETURN_NAMES = (
        "lucy_scale_packet",
        "scale_factor",
        "weight_short_tons",
        "surface_pressure_psi",
        "telemetry_summary",
    )

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "rita_identity_packet": ("RITA_IDENTITY_PACKET",),
                "current_frame": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 1}),
                "start_height_feet": ("FLOAT", {"default": 5.583, "min": 0.1, "max": 10000.0, "step": 0.1}),
                "end_height_feet": ("FLOAT", {"default": 50.0, "min": 0.1, "max": 10000.0, "step": 0.5}),
                "end_frame": ("INT", {"default": 100, "min": 1, "max": 100000, "step": 1}),
                "surface_type": (
                    ["concrete", "reinforced_concrete", "asphalt_road", "soft_turf", "bedroom_mattress"],
                    {"default": "concrete"},
                ),
                "distance_to_lens_ft": ("FLOAT", {"default": 15.0, "min": 0.1, "max": 50000.0, "step": 0.5}),
            },
            "optional": {
                "interpolation_curve": (["ease_in_out", "linear", "stepped"], {"default": "ease_in_out"}),
                "base_height_feet": ("FLOAT", {"default": 5.583, "min": 0.5, "max": 20.0, "step": 0.01}),
                "base_weight_lbs": ("FLOAT", {"default": 127.0, "min": 1.0, "max": 1000.0, "step": 1.0}),
                "fps": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 240.0, "step": 1.0}),
                "tissue_density_kg_m3": ("FLOAT", {"default": 985.0, "min": 100.0, "max": 5000.0, "step": 5.0}),
                "impact_multiplier": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 10.0, "step": 0.1}),
                "focal_length_mm": ("FLOAT", {"default": 50.0, "min": 10.0, "max": 400.0, "step": 1.0}),
                "aperture_f_stop": ("FLOAT", {"default": 2.8, "min": 1.0, "max": 22.0, "step": 0.1}),
                "use_user_presets": ("BOOLEAN", {"default": True}),
                "keyframe_json": ("STRING", {"default": "", "multiline": True}),
                "video_frames": ("IMAGE",),
            },
        }

    def __init__(self) -> None:
        self.frame_buffer = HighSpeedVideoFrameBuffer()
        self.camera_matrix = CameraMatrixEngine()

    def track_mass_and_scale(
        self,
        rita_identity_packet: Optional[Dict[str, Any]],
        current_frame: int,
        start_height_feet: float,
        end_height_feet: float,
        end_frame: int,
        surface_type: str,
        distance_to_lens_ft: float,
        interpolation_curve: str = "ease_in_out",
        base_height_feet: float = 5.583,
        base_weight_lbs: float = 127.0,
        fps: float = 24.0,
        tissue_density_kg_m3: float = 985.0,
        impact_multiplier: float = 1.0,
        focal_length_mm: float = 50.0,
        aperture_f_stop: float = 2.8,
        use_user_presets: bool = True,
        keyframe_json: str = "",
        video_frames: Any = None,
    ) -> Tuple[Dict[str, Any], float, float, float, str]:
        # 1. Extract Node 1 ('Rita Duval') identity anchors safely
        rita_pkt = dict(rita_identity_packet) if isinstance(rita_identity_packet, dict) else {}
        presets = _load_user_presets() if use_user_presets else {}

        resolved_base_height = float(rita_pkt.get("base_height_feet", base_height_feet))
        resolved_base_weight = float(
            rita_pkt.get("base_weight_lbs", presets.get("mass_load", base_weight_lbs))
        )
        rita_arousal = float(rita_pkt.get("arousal_multiplier", 1.0))
        rita_zones = dict(rita_pkt.get("zone_multipliers", {}))
        rita_asymmetric = bool(rita_pkt.get("asymmetric_active", False))

        toe_splay = float(presets.get("toe_splay", 96.0))
        sole_thick = float(presets.get("sole_thick", 77.0))
        finger_mass = float(presets.get("finger_mass", 70.0))
        preset_yield_psi = float(presets["surface_yield"]) if "surface_yield" in presets else None

        # Resolve surface selection (allow preset location_name if matching dropdown_index)
        active_surface = surface_type
        if use_user_presets and presets.get("location_name") and surface_type == "concrete":
            active_surface = str(presets["location_name"])

        # 2. Build non-destructive timeline and interpolate current & previous frames
        project_name = str(rita_pkt.get("project_name", "Titanus_Project"))
        timeline = TitanusTimelineEditor(
            project_name=project_name,
            base_height_feet=resolved_base_height,
        )

        loaded_count = timeline.load_keyframes_from_json(keyframe_json)
        if loaded_count == 0:
            try:
                curve_enum = InterpolationCurve(interpolation_curve)
            except ValueError:
                curve_enum = InterpolationCurve.EASE_IN_OUT

            timeline.add_keyframe(
                Keyframe(
                    frame_index=0,
                    target_height_feet=start_height_feet,
                    arousal_multiplier=rita_arousal,
                    asymmetric_active=rita_asymmetric,
                    zone_multipliers=rita_zones,
                    interpolation_curve=curve_enum,
                )
            )
            timeline.add_keyframe(
                Keyframe(
                    frame_index=max(1, int(end_frame)),
                    target_height_feet=end_height_feet,
                    arousal_multiplier=rita_arousal,
                    asymmetric_active=rita_asymmetric,
                    zone_multipliers=rita_zones,
                    interpolation_curve=curve_enum,
                )
            )

        timeline_state = timeline.interpolate_timeline_state(current_frame)
        prev_timeline_state = (
            timeline.interpolate_timeline_state(current_frame - 1) if current_frame > 0 else None
        )
        prev_height = (
            float(prev_timeline_state["target_height_feet"])
            if prev_timeline_state is not None
            else None
        )

        # 3. CPU-only cubic volume, tonnage accumulation, pressure, and ground failure
        physics = PhysicsCore(
            base_height_feet=resolved_base_height,
            base_weight_lbs=resolved_base_weight,
            tissue_density_kg_m3=tissue_density_kg_m3,
            preset_data=presets if use_user_presets else None,
        )

        custom_yield = (
            preset_yield_psi
            if (use_user_presets and active_surface == str(presets.get("location_name", "")).lower())
            else None
        )
        physics_frame = physics.compute_cpu_physics_frame(
            target_height_feet=float(timeline_state["target_height_feet"]),
            previous_height_feet=prev_height,
            base_height_feet=resolved_base_height,
            base_weight_lbs=resolved_base_weight,
            tissue_density_kg_m3=tissue_density_kg_m3,
            zone_multipliers=timeline_state.get("zone_multipliers", rita_zones),
            arousal_multiplier=float(timeline_state.get("arousal_multiplier", rita_arousal)),
            toe_splay=toe_splay,
            sole_thick=sole_thick,
            finger_mass=finger_mass,
            surface_type=active_surface,
            custom_yield_psi=custom_yield,
            impact_multiplier=impact_multiplier,
            fps=fps,
        )

        # 4. Update Camera Matrix Engine (DoF, focal framing, and pitch angle)
        camera_state = self.camera_matrix.calculate_depth_of_field(
            character_height_ft=float(timeline_state["target_height_feet"]),
            distance_to_lens_ft=distance_to_lens_ft,
            focal_length_mm=focal_length_mm,
            aperture_f_stop=aperture_f_stop,
        )

        # 5. Cache video frame batch into CPU RAM (protecting 6GB VRAM)
        if video_frames is not None:
            self.frame_buffer.prime_from_batch("Node1_Rita_Batch", video_frames)
        elif not self.frame_buffer.is_buffer_primed:
            self.frame_buffer.allocate_high_speed_ram_slots(
                source_filename=str(rita_pkt.get("source_video", "virtual_timeline")),
                preallocate_zeros=False,
            )

        cached_slice = self.frame_buffer.fetch_cached_pixel_slice(current_frame)
        buffer_status = {
            "is_primed": self.frame_buffer.is_buffer_primed,
            "total_frames": self.frame_buffer.total_frames,
            "has_cached_frame": cached_slice is not None,
            "cached_shape": list(cached_slice.shape) if cached_slice is not None else list(self.frame_buffer.frame_shape),
            "ram_usage_mb": self.frame_buffer.get_ram_usage_mb(),
        }

        # 6. Assemble synchronized LUCY_SCALE_PACKET for Node 3 ('Minnie Parker')
        scale_factor = float(physics_frame["volume"]["scale_factor"])
        weight_short_tons = float(physics_frame["weight"]["weight_short_tons"])
        surface_pressure_psi = float(physics_frame["pressure"]["single_foot_peak_psi"])

        lucy_scale_packet: Dict[str, Any] = {
            "engine": "Titanus_Engine_v5.0",
            "source_node": "LucyHeart_Node2",
            "target_node": "MinnieParker_Node3",
            "packet_signature": timeline.compute_timeline_signature(timeline_state),
            "rita_identity": rita_pkt,
            "timeline": timeline_state,
            "volume": physics_frame["volume"],
            "weight": physics_frame["weight"],
            "pressure": physics_frame["pressure"],
            "ground_fracture": physics_frame["ground_fracture"],
            "camera": camera_state,
            "frame_buffer": buffer_status,
            "presets_applied": presets if use_user_presets else {},
        }

        fracture = physics_frame["ground_fracture"]
        telemetry_summary = (
            f"[Lucy Heart | Frame {current_frame}] "
            f"Height: {timeline_state['target_height_feet']:.2f} ft ({scale_factor:.2f}x) | "
            f"Vol: {physics_frame['volume']['scaled_volume_ft3']:.2f} ft^3 | "
            f"Mass: {physics_frame['weight']['static_weight_lbs']:,.1f} lbs "
            f"({weight_short_tons:,.3f} US tons, delta {physics_frame['weight']['delta_weight_lbs_per_frame']:+.1f} lbs/f) | "
            f"Peak PSI: {surface_pressure_psi:,.1f} vs {fracture['surface_type']} "
            f"({fracture['resistance_psi']:.0f} psi) -> Failed: {fracture['failed']} ({fracture['effect']}) | "
            f"Cam Blur: {camera_state['blur_intensity']:.2f}, Pitch: {camera_state['camera_pitch_deg']:.1f} deg"
        )

        return (
            lucy_scale_packet,
            scale_factor,
            weight_short_tons,
            surface_pressure_psi,
            telemetry_summary,
        )