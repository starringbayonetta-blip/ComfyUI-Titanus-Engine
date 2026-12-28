class AnatomicalZonesGrid:
    def __init__(self):
        # Master tracking multipliers for isolated body growth choices
        self.active_zones = {
            "feet": {"length_multiplier": 1.0, "width_multiplier": 1.0, "toe_splay": 1.0},
            "legs": {"calf_mass": 1.0, "thigh_mass": 1.0},
            "pelvic_frame": {"abdominal_width": 1.0, "explicit_volume": 1.0},
            "torso": {"ribcage_width": 1.0, "shoulder_span": 1.0},
            "arms": {"bicep_mass": 1.0, "forearm_mass": 1.0},
            "cranium": {"cranial_proportion_lock": 1.0},
        }
        self.zone_bounds = {
            "default": (0.88, 1.18),
            "cranium": (1.0, 1.0),  # Strictly locked so face geometry never drifts
        }

    def update_isolated_zone_mass(self, zone_key, metric_key, input_value):
        if zone_key in self.active_zones and metric_key in self.active_zones[zone_key]:
            min_b, max_b = self.zone_bounds.get(zone_key, self.zone_bounds["default"])
            clamped_val = max(min_b, min(max_b, float(input_value)))
            self.active_zones[zone_key][metric_key] = round(clamped_val, 4)
            return True
        return False

    def batch_update_zones(self, updates_dict):
        """Applies a nested dict of zone updates safely with proportional bounds."""
        results = {}
        for zone_key, metrics in (updates_dict or {}).items():
            if not isinstance(metrics, dict):
                continue
            for metric_key, val in metrics.items():
                results[f"{zone_key}.{metric_key}"] = self.update_isolated_zone_mass(zone_key, metric_key, val)
        return results

    def apply_proportional_clamps(self, anchor_clamped_zones):
        """Syncs internal zones directly to validated bone-to-muscle anchor output."""
        for zone_key, metrics in (anchor_clamped_zones or {}).items():
            if zone_key in self.active_zones and isinstance(metrics, dict):
                for metric_key, val in metrics.items():
                    if metric_key in self.active_zones[zone_key]:
                        self.active_zones[zone_key][metric_key] = float(val)

    def get_zone_snapshot(self):
        return {zone: dict(metrics) for zone, metrics in self.active_zones.items()}