# FILENAME: mina_wong_node.py
from copy import deepcopy
import json
from typing import Any, Dict, List, Optional, Tuple

try:
    from .environment_library import VenueEnvironmentLibrary
    from .environment_scale import EnvironmentScaleEngine
    from .camera_matrix import CameraMatrixEngine
    from .material_density import MaterialDensityMatrix
    from .indoor_boundary_collision import IndoorBoundaryCollisionSolver
    from .footprint_imprint_solver import FootprintImprintSolver
    from .structural_resistance_force import StructuralResistanceForceSolver
except ImportError:
    from environment_library import VenueEnvironmentLibrary
    from environment_scale import EnvironmentScaleEngine
    from camera_matrix import CameraMatrixEngine
    from material_density import MaterialDensityMatrix
    from indoor_boundary_collision import IndoorBoundaryCollisionSolver
    from footprint_imprint_solver import FootprintImprintSolver
    from structural_resistance_force import StructuralResistanceForceSolver


class MinaWongRoomCollisionNode:
    """
    Node 4 ('Mina Wong' — The Room Collision, Structural Resistance & Footprint Imprint Node)
    Consumes MINNIE_APPAREL_PACKET from Node 3 ('Minnie Parker'), enforces the
    Doll-House Effect across any library or custom venue, solves 3D room collisions,
    outward growth vs. structural resistance, ground friction/traction bite,
    camera DoF/framing, and five-toed floor fracture imprints, then forwards ALL
    incoming keys inside MINA_COLLISION_PACKET to Node 5 ('Arika Mercure').
    """

    METERS_PER_FOOT = 0.3048
    TONS_PER_LB = 1.0 / 2000.0
    TONS_PER_KG = 1.0 / 907.18474

    _library = VenueEnvironmentLibrary()
    _material_matrix = MaterialDensityMatrix()

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        venue_choices = cls._library.list_venue_keys()
        material_choices = ["from_venue"] + cls._material_matrix.list_materials()
        structure_choices = [
            "auto_from_venue",
            "drywall",
            "wood_framing",
            "brick",
            "glass",
            "reinforced_steel",
        ]
        return {
            "required": {
                "minnie_apparel_packet": ("MINNIE_APPAREL_PACKET",),
                "venue_key": (venue_choices, {"default": "apartment_living_room"}),
                "passing_doorframe": ("BOOLEAN", {"default": False}),
                "character_pos_x_m": ("FLOAT", {"default": 0.0, "min": -50.0, "max": 50.0, "step": 0.05}),
                "character_pos_z_m": ("FLOAT", {"default": 0.0, "min": -50.0, "max": 50.0, "step": 0.05}),
                "focal_length_mm": ("FLOAT", {"default": 35.0, "min": 12.0, "max": 200.0, "step": 1.0}),
                "camera_distance_m": ("FLOAT", {"default": 3.5, "min": 0.25, "max": 50.0, "step": 0.1}),
                "dynamic_stride_multiplier": ("FLOAT", {"default": 1.35, "min": 1.0, "max": 3.0, "step": 0.05}),
            },
            "optional": {
                "wall_structure_material": (structure_choices, {"default": "auto_from_venue"}),
                "ceiling_structure_material": (structure_choices, {"default": "auto_from_venue"}),
                "growth_expansion_rate": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 5.0, "step": 0.1}),
                "stride_shear_ratio": ("FLOAT", {"default": 0.32, "min": 0.05, "max": 1.0, "step": 0.02}),
                "custom_width_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 200.0, "step": 0.1}),
                "custom_depth_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 200.0, "step": 0.1}),
                "custom_ceiling_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100.0, "step": 0.05}),
                "custom_door_width_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 20.0, "step": 0.05}),
                "custom_door_height_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 20.0, "step": 0.05}),
                "custom_floor_material": (material_choices, {"default": "from_venue"}),
                "custom_yield_psi": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 50000.0, "step": 50.0}),
                "character_height_override_m": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 200.0, "step": 0.05}),
                "character_tonnage_override": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.1}),
                "step_coordinates_json": ("STRING", {"default": "", "multiline": False}),
            },
        }

    RETURN_TYPES = ("MINA_COLLISION_PACKET", "STRING", "FLOAT", "FLOAT")
    RETURN_NAMES = ("mina_collision_packet", "spatial_summary", "claustrophobia_index", "peak_impact_psi")
    FUNCTION = "process_room_collision"
    CATEGORY = "Titanus Engine/Node 4 - Spatial & Collision"

    def __init__(self):
        self.venue_library = VenueEnvironmentLibrary()
        self.scale_engine = EnvironmentScaleEngine()
        self.camera_engine = CameraMatrixEngine()
        self.material_matrix = MaterialDensityMatrix()
        self.collision_solver = IndoorBoundaryCollisionSolver()
        self.footprint_solver = FootprintImprintSolver(material_matrix=self.material_matrix)
        self.structural_solver = StructuralResistanceForceSolver()

    @staticmethod
    def _deep_lookup(data: Dict[str, Any], candidate_keys: Tuple[str, ...]) -> Optional[float]:
        for key in candidate_keys:
            if key in data and isinstance(data[key], (int, float)):
                return float(data[key])
        for value in data.values():
            if isinstance(value, dict):
                found = MinaWongRoomCollisionNode._deep_lookup(value, candidate_keys)
                if found is not None:
                    return found
        return None

    def _extract_character_metrics(
        self,
        packet: Dict[str, Any],
        height_override_m: float,
        tonnage_override: float,
    ) -> Dict[str, float]:
        height_m = height_override_m if height_override_m > 0.0 else None
        if height_m is None:
            height_m = self._deep_lookup(
                packet, ("character_height_m", "height_m", "target_height_m", "current_height_m")
            )
        if height_m is None:
            height_ft = self._deep_lookup(
                packet, ("character_height_ft", "height_ft", "target_height_ft", "current_height_ft")
            )
            if height_ft is not None:
                height_m = height_ft * self.METERS_PER_FOOT
        if height_m is None:
            scale_mult = self._deep_lookup(packet, ("scale_multiplier", "height_multiplier", "growth_multiplier"))
            if scale_mult is not None:
                height_m = 1.70 * scale_mult
        if height_m is None:
            height_m = 2.60

        height_m = max(0.2, float(height_m))

        shoulder_w = self._deep_lookup(packet, ("shoulder_width_m", "biacromial_width_m"))
        if shoulder_w is None:
            sw_ft = self._deep_lookup(packet, ("shoulder_width_ft",))
            shoulder_w = (sw_ft * self.METERS_PER_FOOT) if sw_ft is not None else (height_m * 0.255)

        torso_d = self._deep_lookup(packet, ("torso_depth_m", "chest_depth_m"))
        if torso_d is None:
            torso_d = height_m * 0.15

        hip_d = self._deep_lookup(packet, ("hip_depth_m", "glute_depth_m"))
        if hip_d is None:
            hip_d = height_m * 0.165

        foot_l = self._deep_lookup(packet, ("foot_length_m",))
        if foot_l is None:
            fl_ft = self._deep_lookup(packet, ("foot_length_ft",))
            foot_l = (fl_ft * self.METERS_PER_FOOT) if fl_ft is not None else (height_m * 0.152)

        foot_w = self._deep_lookup(packet, ("foot_width_m",))
        if foot_w is None:
            foot_w = foot_l * 0.39

        tonnage = tonnage_override if tonnage_override > 0.0 else None
        if tonnage is None:
            tonnage = self._deep_lookup(packet, ("character_tonnage", "tonnage", "weight_tons"))
        if tonnage is None:
            weight_lbs = self._deep_lookup(packet, ("weight_lbs", "mass_lbs"))
            if weight_lbs is not None:
                tonnage = weight_lbs * self.TONS_PER_LB
        if tonnage is None:
            weight_kg = self._deep_lookup(packet, ("weight_kg", "mass_kg"))
            if weight_kg is not None:
                tonnage = weight_kg * self.TONS_PER_KG
        if tonnage is None:
            scale_ratio = height_m / 1.70
            est_kg = 65.0 * (scale_ratio ** 3)
            tonnage = est_kg * self.TONS_PER_KG

        return {
            "height_m": round(height_m, 4),
            "shoulder_width_m": round(max(0.1, shoulder_w), 4),
            "torso_depth_m": round(max(0.1, torso_d), 4),
            "hip_depth_m": round(max(0.1, hip_d), 4),
            "foot_length_m": round(max(0.05, foot_l), 4),
            "foot_width_m": round(max(0.02, foot_w), 4),
            "tonnage": round(max(0.01, tonnage), 4),
        }

    @staticmethod
    def _parse_step_coordinates(step_coordinates_json: str) -> Optional[List[Tuple[float, float, str]]]:
        raw = step_coordinates_json.strip()
        if not raw:
            return None
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            return None
        coords: List[Tuple[float, float, str]] = []
        for item in parsed:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                x = float(item[0])
                z = float(item[1])
                side = str(item[2]) if len(item) >= 3 else ("left" if len(coords) % 2 == 0 else "right")
                coords.append((x, z, side))
        return coords or None

    def process_room_collision(
        self,
        minnie_apparel_packet: Dict[str, Any],
        venue_key: str,
        passing_doorframe: bool,
        character_pos_x_m: float,
        character_pos_z_m: float,
        focal_length_mm: float,
        camera_distance_m: float,
        dynamic_stride_multiplier: float,
        wall_structure_material: str = "auto_from_venue",
        ceiling_structure_material: str = "auto_from_venue",
        growth_expansion_rate: float = 1.0,
        stride_shear_ratio: float = 0.32,
        custom_width_m: float = 0.0,
        custom_depth_m: float = 0.0,
        custom_ceiling_m: float = 0.0,
        custom_door_width_m: float = 0.0,
        custom_door_height_m: float = 0.0,
        custom_floor_material: str = "from_venue",
        custom_yield_psi: float = 0.0,
        character_height_override_m: float = 0.0,
        character_tonnage_override: float = 0.0,
        step_coordinates_json: str = "",
    ) -> Tuple[Dict[str, Any], str, float, float]:
        incoming = minnie_apparel_packet if isinstance(minnie_apparel_packet, dict) else {}
        out_packet: Dict[str, Any] = deepcopy(incoming)

        metrics = self._extract_character_metrics(
            packet=incoming,
            height_override_m=character_height_override_m,
            tonnage_override=character_tonnage_override,
        )

        custom_overrides = {
            "width_m": custom_width_m if custom_width_m > 0.0 else None,
            "depth_m": custom_depth_m if custom_depth_m > 0.0 else None,
            "ceiling_height_m": custom_ceiling_m if custom_ceiling_m > 0.0 else None,
            "doorframe_width_m": custom_door_width_m if custom_door_width_m > 0.0 else None,
            "doorframe_height_m": custom_door_height_m if custom_door_height_m > 0.0 else None,
            "floor_material": custom_floor_material,
            "yield_resistance_psi": custom_yield_psi if custom_yield_psi > 0.0 else None,
        }
        venue_profile = self.venue_library.get_venue_profile(venue_key, custom_overrides=custom_overrides)

        dollhouse_scale = self.scale_engine.compute_dollhouse_metrics(
            character_height_m=metrics["height_m"],
            shoulder_width_m=metrics["shoulder_width_m"],
            torso_depth_m=metrics["torso_depth_m"],
            venue_profile=venue_profile,
            passing_doorframe=passing_doorframe,
        )

        indoor_collision = self.collision_solver.solve_collisions(
            character_height_m=metrics["height_m"],
            shoulder_width_m=metrics["shoulder_width_m"],
            torso_depth_m=metrics["torso_depth_m"],
            hip_depth_m=metrics["hip_depth_m"],
            venue_profile=venue_profile,
            character_pos_xz=(character_pos_x_m, character_pos_z_m),
            passing_doorframe=passing_doorframe,
        )

        camera_matrix = self.camera_engine.solve_spatial_camera_matrix(
            character_height_m=metrics["height_m"],
            requested_distance_m=camera_distance_m,
            room_depth_m=venue_profile["depth_m"],
            room_ceiling_m=venue_profile["ceiling_height_m"],
            character_pos_z_m=character_pos_z_m,
            focal_length_mm=focal_length_mm,
        )

        step_coords = self._parse_step_coordinates(step_coordinates_json)
        footprint_imprints = self.footprint_solver.solve_step_imprints(
            character_tonnage=metrics["tonnage"],
            foot_length_m=metrics["foot_length_m"],
            foot_width_m=metrics["foot_width_m"],
            floor_material=venue_profile["floor_material"],
            yield_resistance_psi=venue_profile["yield_resistance_psi"],
            step_coordinates=step_coords,
            dynamic_stride_multiplier=dynamic_stride_multiplier,
        )

        structural_resistance = self.structural_solver.solve(
            character_tonnage=metrics["tonnage"],
            character_height_m=metrics["height_m"],
            shoulder_width_m=metrics["shoulder_width_m"],
            torso_depth_m=metrics["torso_depth_m"],
            venue_key=venue_profile["venue_key"],
            floor_material=footprint_imprints["floor_material"],
            indoor_collision=indoor_collision,
            footprint_imprints=footprint_imprints,
            wall_material_override=wall_structure_material,
            ceiling_material_override=ceiling_structure_material,
            growth_expansion_rate=growth_expansion_rate,
            dynamic_stride_multiplier=dynamic_stride_multiplier,
            stride_shear_ratio=stride_shear_ratio,
        )

        material_eval = footprint_imprints["material_failure_evaluation"]

        node4_payload = {
            "node_name": "Mina Wong",
            "node_index": 4,
            "resolved_character_metrics": metrics,
            "environment_profile": venue_profile,
            "dollhouse_scale": dollhouse_scale,
            "camera_matrix": camera_matrix,
            "material_density": material_eval,
            "indoor_collision": indoor_collision,
            "footprint_imprints": footprint_imprints,
            "structural_resistance_force": structural_resistance,
        }
        out_packet["node_4_mina_wong"] = node4_payload
        out_packet["environment_profile"] = venue_profile
        out_packet["dollhouse_scale"] = dollhouse_scale
        out_packet["camera_matrix"] = camera_matrix
        out_packet["indoor_collision"] = indoor_collision
        out_packet["footprint_imprints"] = footprint_imprints
        out_packet["structural_resistance_force"] = structural_resistance

        history = list(out_packet.get("pipeline_history", []))
        history.append("Node4_MinaWong")
        out_packet["pipeline_history"] = history

        claustrophobia_idx = float(indoor_collision["claustrophobia_index"])
        peak_psi = float(footprint_imprints["peak_impact_psi"])

        growth_vs_struct = structural_resistance["outward_growth_vs_structure"]
        body_comp = growth_vs_struct["body_compression"]
        traction = structural_resistance["ground_friction_and_traction"]

        summary = (
            f"[Mina Wong | {venue_profile['display_name']}] "
            f"CharH={metrics['height_m']}m ({dollhouse_scale['character_scale_multiplier']}x) | "
            f"Contacts={indoor_collision['active_contact_zones'] or ['none']} | "
            f"StructState={growth_vs_struct['dominant_structural_state']} "
            f"(NeckBend={body_comp['neck_bend_deg']}deg, ShoulderHunch={body_comp['shoulder_hunch_deg']}deg) | "
            f"Traction={traction['traction_state']} (mu_s={traction['effective_mu_static']}) | "
            f"Floor={footprint_imprints['floor_material']} "
            f"({peak_psi:.1f}/{footprint_imprints['yield_resistance_psi']:.1f} PSI, "
            f"Imprint={footprint_imprints['imprint_depth_mm']}mm)"
        )

        return (out_packet, summary, claustrophobia_idx, peak_psi)