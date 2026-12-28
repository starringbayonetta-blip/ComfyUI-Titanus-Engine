# FILENAME: fabric_library.py

from copy import deepcopy
from typing import Dict, List, Optional


class FabricLibraryDatabase:
    """
    Comprehensive registry tracking material elasticity, yield limits,
    and accessory/garment blowout tags under the Static-Material Law.
    """

    def __init__(self):
        # Backwards-compatible registry + full tensile elasticity parameters
        self.accessory_thresholds: Dict[str, Dict] = {
            "heavy_leather_belt": {
                "max_stretch": 0.05,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 450.0,
                "seam_strength_mpa": 28.0,
                "warning_tag": "LEATHER_CREASING_STRESS",
                "failure_tag": "STRAP_POST_BLOWOUT",
                "category": "accessory",
                "static_material": True,
            },
            "metal_denim_rivets": {
                "max_stretch": 0.01,
                "yield_ratio": 0.70,
                "elastic_modulus_mpa": 110000.0,
                "seam_strength_mpa": 220.0,
                "warning_tag": "RIVET_SHEAR_STRAIN",
                "failure_tag": "METAL_SNAP",
                "category": "hardware",
                "static_material": True,
            },
            "zipper_rails": {
                "max_stretch": 0.02,
                "yield_ratio": 0.72,
                "elastic_modulus_mpa": 68000.0,
                "seam_strength_mpa": 45.0,
                "warning_tag": "ZIPPER_TEETH_SEPARATION",
                "failure_tag": "STITCH_BURST",
                "category": "hardware",
                "static_material": True,
            },
            "socks": {
                "max_stretch": 2.00,
                "yield_ratio": 0.80,
                "elastic_modulus_mpa": 1.8,
                "seam_strength_mpa": 4.5,
                "warning_tag": "SHEER_KNIT_STRETCH",
                "failure_tag": "SOCK_TOE_BURST",
                "category": "footwear",
                "static_material": True,
            },
            "sneakers": {
                "max_stretch": 0.15,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 35.0,
                "seam_strength_mpa": 12.0,
                "warning_tag": "UPPER_VAMP_BULGE",
                "failure_tag": "SHOE_EXPLOSION",
                "category": "footwear",
                "static_material": True,
            },
            "shoe_laces": {
                "max_stretch": 0.04,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 1200.0,
                "seam_strength_mpa": 65.0,
                "warning_tag": "TAUT_EYELET_LACING",
                "failure_tag": "LACE_SNAP",
                "category": "footwear",
                "static_material": True,
            },
            "leather_boots": {
                "max_stretch": 0.08,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 320.0,
                "seam_strength_mpa": 22.0,
                "warning_tag": "BOOT_SEAM_SPLIT",
                "failure_tag": "SHOE_EXPLOSION",
                "category": "footwear",
                "static_material": True,
            },
            "canvas_shoes": {
                "max_stretch": 0.10,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 95.0,
                "seam_strength_mpa": 10.0,
                "warning_tag": "CANVAS_SIDEWALL_RIP",
                "failure_tag": "SHOE_EXPLOSION",
                "category": "footwear",
                "static_material": True,
            },
            "denim_shorts": {
                "max_stretch": 0.12,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 280.0,
                "seam_strength_mpa": 18.0,
                "warning_tag": "WHITEN_FIBER",
                "failure_tag": "DENIM_SEAM_SHRED",
                "category": "garment",
                "static_material": True,
            },
            "cotton_tshirt": {
                "max_stretch": 0.35,
                "yield_ratio": 0.75,
                "elastic_modulus_mpa": 45.0,
                "seam_strength_mpa": 8.5,
                "warning_tag": "WHITEN_FIBER",
                "failure_tag": "FABRIC_RIP_TEAR",
                "category": "garment",
                "static_material": True,
            },
            "spandex_activewear": {
                "max_stretch": 1.40,
                "yield_ratio": 0.80,
                "elastic_modulus_mpa": 4.5,
                "seam_strength_mpa": 9.0,
                "warning_tag": "HIGH_GLOSS_SHEER",
                "failure_tag": "ELASTIC_SNAP_SHRED",
                "category": "garment",
                "static_material": True,
            },
        }

        self._default_profile: Dict = {
            "max_stretch": 0.10,
            "yield_ratio": 0.75,
            "elastic_modulus_mpa": 100.0,
            "seam_strength_mpa": 12.0,
            "warning_tag": "WHITEN_FIBER",
            "failure_tag": "STITCH_BURST",
            "category": "garment",
            "static_material": True,
        }

    def fetch_material_limits(self, garment_key: Optional[str]) -> Dict:
        """
        Fetches a copy of the material limit profile for the requested garment_key.
        """
        normalized_key = (garment_key or "").strip().lower()
        profile = self.accessory_thresholds.get(normalized_key, self._default_profile)
        result = deepcopy(profile)
        result["garment_key"] = normalized_key if normalized_key in self.accessory_thresholds else "default_fabric"
        return result

    def register_custom_material(self, garment_key: str, profile: Dict) -> None:
        """
        Registers or overrides a material profile in the runtime database.
        """
        normalized_key = garment_key.strip().lower()
        merged = deepcopy(self._default_profile)
        merged.update(profile)
        self.accessory_thresholds[normalized_key] = merged

    def list_materials(self, category: Optional[str] = None) -> List[str]:
        """
        Returns registered material keys, optionally filtered by category.
        """
        if not category:
            return sorted(self.accessory_thresholds.keys())
        cat = category.strip().lower()
        return sorted(
            key for key, val in self.accessory_thresholds.items()
            if val.get("category", "").lower() == cat
        )