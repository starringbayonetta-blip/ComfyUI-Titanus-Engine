# FILENAME: indoor_boundary_collision.py
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class RoomDimensions:
    """Fixed real-world architectural bounds in meters (Doll-House Effect invariant)."""
    width_m: float
    depth_m: float
    ceiling_height_m: float
    doorframe_width_m: float = 0.9144
    doorframe_height_m: float = 2.032
    room_name: str = "generic_interior"


class IndoorBoundaryCollisionSolver:
    """
    Enforces the Doll-House Effect (rooms stay at fixed 1.0x real-world scale)
    and calculates 3D bounding-box collisions when expanding head, shoulders,
    back, or knees press against walls, doorframes, and ceilings.
    """

    @staticmethod
    def room_from_venue_profile(
        venue_profile: Optional[Dict[str, Any]],
        override_dims: Optional[Dict[str, float]] = None,
    ) -> RoomDimensions:
        vp = venue_profile or {}
        od = override_dims or {}
        return RoomDimensions(
            width_m=float(od.get("width_m", vp.get("width_m", 4.5))),
            depth_m=float(od.get("depth_m", vp.get("depth_m", 5.5))),
            ceiling_height_m=float(od.get("ceiling_height_m", vp.get("ceiling_height_m", 2.44))),
            doorframe_width_m=float(od.get("doorframe_width_m", vp.get("doorframe_width_m", 0.81))),
            doorframe_height_m=float(od.get("doorframe_height_m", vp.get("doorframe_height_m", 2.03))),
            room_name=str(vp.get("venue_key", vp.get("display_name", "custom_room"))),
        )

    @staticmethod
    def _build_zone_aabb(
        center: Tuple[float, float, float],
        extents_whd: Tuple[float, float, float],
    ) -> Dict[str, Tuple[float, float, float]]:
        cx, cy, cz = center
        w, h, d = extents_whd
        hw, hh, hd = w * 0.5, h * 0.5, d * 0.5
        return {
            "min": (round(cx - hw, 4), round(cy - hh, 4), round(cz - hd, 4)),
            "max": (round(cx + hw, 4), round(cy + hh, 4), round(cz + hd, 4)),
        }

    def solve_collisions(
        self,
        character_height_m: float,
        shoulder_width_m: float,
        torso_depth_m: float,
        hip_depth_m: float,
        venue_profile: Optional[Dict[str, Any]] = None,
        character_pos_xz: Tuple[float, float] = (0.0, 0.0),
        passing_doorframe: bool = False,
        override_room_dims: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """
        Room coordinate convention:
          X in [-width_m / 2, +width_m / 2] (left/right walls)
          Y in [0.0, ceiling_height_m]       (floor to ceiling)
          Z in [-depth_m / 2, +depth_m / 2] (back/front walls)
        """
        room = self.room_from_venue_profile(venue_profile, override_room_dims)

        active_width = room.doorframe_width_m if passing_doorframe else room.width_m
        active_ceiling = room.doorframe_height_m if passing_doorframe else room.ceiling_height_m

        half_room_x = active_width * 0.5
        half_room_z = room.depth_m * 0.5
        pos_x, pos_z = character_pos_xz

        # Anatomical zone bounding boxes
        head_height = character_height_m * 0.13
        head_width = shoulder_width_m * 0.38
        head_depth = torso_depth_m * 0.72
        head_center_y = character_height_m - (head_height * 0.5)

        shoulder_height = character_height_m * 0.18
        shoulder_center_y = character_height_m * 0.78

        back_height = character_height_m * 0.30
        back_center_y = character_height_m * 0.65

        knee_width = shoulder_width_m * 0.65
        knee_height = character_height_m * 0.14
        knee_depth = hip_depth_m * 1.15
        knee_center_y = character_height_m * 0.28

        zones = {
            "head": self._build_zone_aabb(
                (pos_x, head_center_y, pos_z), (head_width, head_height, head_depth)
            ),
            "shoulders": self._build_zone_aabb(
                (pos_x, shoulder_center_y, pos_z), (shoulder_width_m, shoulder_height, torso_depth_m)
            ),
            "back": self._build_zone_aabb(
                (pos_x, back_center_y, pos_z - torso_depth_m * 0.25),
                (shoulder_width_m * 0.85, back_height, torso_depth_m * 0.5),
            ),
            "knees": self._build_zone_aabb(
                (pos_x, knee_center_y, pos_z + knee_depth * 0.15),
                (knee_width, knee_height, knee_depth),
            ),
        }

        collisions: Dict[str, Dict[str, Any]] = {}
        active_contacts: List[str] = []

        for zone_name, aabb in zones.items():
            min_x, _min_y, min_z = aabb["min"]
            max_x, max_y, max_z = aabb["max"]

            pen_left = max(0.0, (-half_room_x) - min_x)
            pen_right = max(0.0, max_x - half_room_x)
            pen_ceiling = max(0.0, max_y - active_ceiling)
            pen_back = max(0.0, (-half_room_z) - min_z)
            pen_front = max(0.0, max_z - half_room_z)

            surface_hits: Dict[str, float] = {}
            if pen_left > 0.0:
                surface_hits["doorframe_left" if passing_doorframe else "left_wall"] = round(pen_left, 4)
            if pen_right > 0.0:
                surface_hits["doorframe_right" if passing_doorframe else "right_wall"] = round(pen_right, 4)
            if pen_ceiling > 0.0:
                surface_hits["doorframe_header" if passing_doorframe else "ceiling"] = round(pen_ceiling, 4)
            if pen_back > 0.0:
                surface_hits["back_wall"] = round(pen_back, 4)
            if pen_front > 0.0:
                surface_hits["front_wall"] = round(pen_front, 4)

            if surface_hits:
                active_contacts.append(zone_name)

            collisions[zone_name] = {
                "aabb": aabb,
                "is_colliding": bool(surface_hits),
                "penetration_m": surface_hits,
                "max_penetration_m": round(max(surface_hits.values(), default=0.0), 4),
            }

        char_volume_m3 = shoulder_width_m * torso_depth_m * character_height_m
        room_volume_m3 = max(0.001, room.width_m * room.depth_m * room.ceiling_height_m)
        volume_occupancy = min(1.0, char_volume_m3 / room_volume_m3)

        height_ratio = character_height_m / max(0.001, active_ceiling)
        width_ratio = shoulder_width_m / max(0.001, active_width)
        claustrophobia_index = round(
            min(1.0, (0.45 * min(1.0, height_ratio)) + (0.35 * min(1.0, width_ratio)) + (0.20 * volume_occupancy)),
            4,
        )

        shoulder_hits = collisions["shoulders"]["penetration_m"]
        posture_constraints = {
            "forced_crouch": collisions["head"]["is_colliding"],
            "crouch_compression_m": collisions["head"]["max_penetration_m"],
            "shoulder_pinch": (
                ("left_wall" in shoulder_hits and "right_wall" in shoulder_hits)
                or ("doorframe_left" in shoulder_hits and "doorframe_right" in shoulder_hits)
            ),
            "back_wall_brace": collisions["back"]["is_colliding"],
            "knee_clearance_blocked": collisions["knees"]["is_colliding"],
        }

        return {
            "dollhouse_invariant_enforced": True,
            "fixed_room_dimensions_m": asdict(room),
            "passing_doorframe": passing_doorframe,
            "active_contact_zones": active_contacts,
            "zone_collisions": collisions,
            "posture_constraints": posture_constraints,
            "claustrophobia_index": claustrophobia_index,
            "volume_occupancy_ratio": round(volume_occupancy, 4),
        }