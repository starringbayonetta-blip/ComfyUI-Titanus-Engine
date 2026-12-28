# FILENAME: environment_library.py
from copy import deepcopy
from typing import Any, Dict, List, Optional


class VenueEnvironmentLibrary:
    """
    Extensible venue database covering indoor, semi-enclosed, and custom_room settings
    with fixed real-world architectural bounds, floor materials, yield resistance (PSI),
    and reference prop dimensions for Doll-House Effect scaling.
    """

    def __init__(self):
        self.venue_profiles: Dict[str, Dict[str, Any]] = {
            "museum_atrium": {
                "display_name": "Museum Grand Atrium",
                "category": "indoor",
                "width_m": 18.0,
                "depth_m": 24.0,
                "ceiling_height_m": 9.5,
                "doorframe_width_m": 2.4,
                "doorframe_height_m": 3.2,
                "floor_material": "polished_marble",
                "yield_resistance_psi": 8000.0,
                "scale_references": {
                    "velvet_stanchion": 0.95,
                    "display_pedestal": 1.25,
                    "marble_column": 8.5,
                    "security_bench": 0.45,
                },
            },
            "hotel_lobby": {
                "display_name": "Luxury Hotel Lobby",
                "category": "indoor",
                "width_m": 14.0,
                "depth_m": 16.0,
                "ceiling_height_m": 5.2,
                "doorframe_width_m": 2.1,
                "doorframe_height_m": 2.6,
                "floor_material": "terrazzo_tile",
                "yield_resistance_psi": 6500.0,
                "scale_references": {
                    "reception_desk": 1.10,
                    "revolving_door": 2.60,
                    "chandelier_drop": 3.80,
                    "lounge_armchair": 0.80,
                },
            },
            "underground_parking_garage": {
                "display_name": "Underground Parking Garage",
                "category": "semi_enclosed",
                "width_m": 16.0,
                "depth_m": 28.0,
                "ceiling_height_m": 2.55,
                "doorframe_width_m": 3.0,
                "doorframe_height_m": 2.25,
                "floor_material": "epoxy_garage_concrete",
                "yield_resistance_psi": 4500.0,
                "scale_references": {
                    "parked_sedan": 1.45,
                    "concrete_pillar": 2.55,
                    "overhead_clearance_bar": 2.15,
                    "wheel_stop_curb": 0.15,
                },
            },
            "apartment_living_room": {
                "display_name": "Apartment Living Room",
                "category": "indoor",
                "width_m": 4.5,
                "depth_m": 5.5,
                "ceiling_height_m": 2.44,
                "doorframe_width_m": 0.81,
                "doorframe_height_m": 2.03,
                "floor_material": "hardwood_floor",
                "yield_resistance_psi": 1200.0,
                "scale_references": {
                    "sofa": 0.85,
                    "coffee_table": 0.45,
                    "standard_door": 2.03,
                    "floor_lamp": 1.65,
                },
            },
            "bedroom": {
                "display_name": "Residential Bedroom",
                "category": "indoor",
                "width_m": 3.6,
                "depth_m": 4.2,
                "ceiling_height_m": 2.44,
                "doorframe_width_m": 0.76,
                "doorframe_height_m": 2.03,
                "floor_material": "plush_carpet",
                "yield_resistance_psi": 350.0,
                "scale_references": {
                    "queen_bed": 0.65,
                    "nightstand": 0.60,
                    "bedroom_door": 2.03,
                    "dresser": 1.15,
                },
            },
            "commercial_gym": {
                "display_name": "Commercial Gym",
                "category": "indoor",
                "width_m": 14.0,
                "depth_m": 20.0,
                "ceiling_height_m": 4.8,
                "doorframe_width_m": 1.83,
                "doorframe_height_m": 2.44,
                "floor_material": "poured_concrete",
                "yield_resistance_psi": 5000.0,
                "scale_references": {
                    "squat_rack": 2.25,
                    "rubber_mat_stack": 0.03,
                    "steel_ceiling_truss": 4.30,
                    "dumbbell_rack": 0.85,
                },
            },
            "shopping_mall": {
                "display_name": "Shopping Mall Concourse",
                "category": "indoor",
                "width_m": 12.0,
                "depth_m": 22.0,
                "ceiling_height_m": 4.2,
                "doorframe_width_m": 2.4,
                "doorframe_height_m": 2.8,
                "floor_material": "polished_marble",
                "yield_resistance_psi": 8000.0,
                "scale_references": {
                    "escalator": 4.20,
                    "zara_storefront": 3.40,
                    "glass_balcony_rail": 1.10,
                    "mall_bench": 0.45,
                },
            },
            "hallway_corridor": {
                "display_name": "Narrow Interior Hallway",
                "category": "indoor",
                "width_m": 1.52,
                "depth_m": 9.0,
                "ceiling_height_m": 2.44,
                "doorframe_width_m": 0.81,
                "doorframe_height_m": 2.03,
                "floor_material": "hardwood_floor",
                "yield_resistance_psi": 1200.0,
                "scale_references": {
                    "wall_sconce": 1.75,
                    "hallway_door": 2.03,
                    "baseboard_trim": 0.14,
                    "fire_extinguisher_box": 1.20,
                },
            },
            "suburban_street": {
                "display_name": "Suburban Street (Semi-Enclosed Block)",
                "category": "semi_enclosed",
                "width_m": 16.0,
                "depth_m": 32.0,
                "ceiling_height_m": 12.0,
                "doorframe_width_m": 3.5,
                "doorframe_height_m": 4.0,
                "floor_material": "asphalt_road",
                "yield_resistance_psi": 3000.0,
                "scale_references": {
                    "two_story_house": 7.60,
                    "parked_sedan": 1.45,
                    "streetlight": 6.10,
                    "mailbox": 1.10,
                },
            },
            "custom_room": {
                "display_name": "Custom User-Defined Room",
                "category": "indoor",
                "width_m": 5.0,
                "depth_m": 6.0,
                "ceiling_height_m": 2.7,
                "doorframe_width_m": 0.9144,
                "doorframe_height_m": 2.032,
                "floor_material": "poured_concrete",
                "yield_resistance_psi": 4000.0,
                "scale_references": {
                    "standard_door": 2.032,
                    "standard_chair": 0.46,
                },
            },
        }

    def list_venue_keys(self) -> List[str]:
        return list(self.venue_profiles.keys())

    def register_venue(self, venue_key: str, profile: Dict[str, Any]) -> None:
        required = {
            "width_m",
            "depth_m",
            "ceiling_height_m",
            "doorframe_width_m",
            "doorframe_height_m",
            "floor_material",
            "yield_resistance_psi",
        }
        missing = required - set(profile.keys())
        if missing:
            raise ValueError(f"Venue '{venue_key}' missing required keys: {sorted(missing)}")
        self.venue_profiles[venue_key] = deepcopy(profile)

    def get_venue_profile(
        self,
        venue_key: str,
        custom_overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        base_key = venue_key if venue_key in self.venue_profiles else "custom_room"
        profile = deepcopy(self.venue_profiles[base_key])
        profile["venue_key"] = venue_key if venue_key in self.venue_profiles else "custom_room"
        profile["used_fallback"] = venue_key not in self.venue_profiles

        if custom_overrides:
            for numeric_key in (
                "width_m",
                "depth_m",
                "ceiling_height_m",
                "doorframe_width_m",
                "doorframe_height_m",
                "yield_resistance_psi",
            ):
                val = custom_overrides.get(numeric_key)
                if val is not None and float(val) > 0.0:
                    profile[numeric_key] = float(val)

            floor_override = custom_overrides.get("floor_material")
            if floor_override and floor_override != "from_venue":
                profile["floor_material"] = str(floor_override)

            if isinstance(custom_overrides.get("scale_references"), dict):
                profile["scale_references"].update(custom_overrides["scale_references"])

        return profile

    def fetch_setting_profile(self, location_key: str) -> Dict[str, Any]:
        """Backward-compatible alias matching legacy env_registry.py callers."""
        return self.get_venue_profile(location_key)