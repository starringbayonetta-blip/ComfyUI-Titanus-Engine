class TitanusSkeletalMeshDeformer:
    def __init__(self):
        # Establish surface skin weighting constraints for multi-layered polygon vertices
        self.maximum_allowable_mesh_displacement = 500.0
        self.base_skin_weight_coefficient = 0.85
        self.natural_athletic_bulge_ceiling = 1.18

    def compute_outer_surface_skin_displacement(
        self,
        muscle_bulge_multiplier,
        structural_radius_units,
        max_allowed_bulge_ratio=None,
    ):
        """
        Translates internal tissue flexing thickness parameters into outer skin vertex displacement maps
        while honoring bone-to-muscle anti-bloat limits.
        """
        bulge_ceiling = (
            float(max_allowed_bulge_ratio)
            if max_allowed_bulge_ratio is not None
            else self.natural_athletic_bulge_ceiling
        )
        raw_bulge = max(0.5, float(muscle_bulge_multiplier))
        clamped_bulge = min(raw_bulge, bulge_ceiling)
        bloat_prevented = clamped_bulge != raw_bulge

        safe_radius = max(0.0, float(structural_radius_units))
        raw_displacement = clamped_bulge * self.base_skin_weight_coefficient

        # Calculate dynamic surface deformation scaling factor
        surface_tension_index = raw_displacement * (safe_radius * 0.01)

        # Enforce safety ceiling constraints to guard against geometry tearing artifacts
        clamped_displacement_tension = min(self.maximum_allowable_mesh_displacement, surface_tension_index)
        is_max_tension_breached = clamped_displacement_tension >= self.maximum_allowable_mesh_displacement

        return {
            "status": "TOPOLOGY_DEFORMED",
            "clamped_bulge_multiplier": round(clamped_bulge, 4),
            "bloat_prevented": bloat_prevented,
            "surface_tension_load_index": round(clamped_displacement_tension, 3),
            "maximum_tension_limit_reached": is_max_tension_breached,
            "log_message": (
                f"🕸️ [MESH DEFORMER] Topology Tension Index: {clamped_displacement_tension:.2f} units"
                + (" (Anti-Bloat Lock Applied)" if bloat_prevented else "")
            ),
        }