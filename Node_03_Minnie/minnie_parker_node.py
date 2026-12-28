# FILENAME: minnie_parker_node.py

from typing import Any, Dict, List, Tuple

try:
    from .fabric_library import FabricLibraryDatabase
    from .apparel_tension import ApparelTensionEngine
    from .tear_persistence_lock import TearPersistenceLock
    from .footwear_burst_solver import FootwearBurstSolver
    from .app_skin_styles import (
        generate_titanus_premium_skin_sheet,
        get_node_theme_metadata,
        get_tension_status_color,
    )
except ImportError:
    from fabric_library import FabricLibraryDatabase
    from apparel_tension import ApparelTensionEngine
    from tear_persistence_lock import TearPersistenceLock
    from footwear_burst_solver import FootwearBurstSolver
    from app_skin_styles import (
        generate_titanus_premium_skin_sheet,
        get_node_theme_metadata,
        get_tension_status_color,
    )


# Shared module-level persistence lock ensures frame-by-frame tear state survives across ComfyUI queue steps
_GLOBAL_TEAR_LEDGER = TearPersistenceLock()


class MinnieParkerNode:
    """
    Node 3 ('Minnie Parker') — The Fabric Tension & Static-Material Node.
    Consumes LUCY_SCALE_PACKET from Node 2 ('Lucy Heart'), enforces the Static-Material Law,
    solves tensile stress & footwear burst thresholds, locks permanent frame-by-frame tears,
    and outputs MINNIE_APPAREL_PACKET for Node 4 ('Mina Wong').
    """

    CATEGORY = "Titanus Engine/Node 3 - Minnie Parker"
    FUNCTION = "evaluate_apparel_tension"
    RETURN_TYPES = ("MINNIE_APPAREL_PACKET", "STRING", "STRING")
    RETURN_NAMES = ("MINNIE_APPAREL_PACKET", "prompt_tags", "telemetry_report")

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Dict[str, Any]]:
        db = FabricLibraryDatabase()
        garment_choices = db.list_materials("garment") or ["denim_shorts", "cotton_tshirt", "spandex_activewear"]
        footwear_choices = ["sneakers", "leather_boots", "canvas_shoes", "barefoot"]

        return {
            "required": {
                "lucy_scale_packet": ("LUCY_SCALE_PACKET",),
                "upper_garment": (garment_choices, {"default": "cotton_tshirt"}),
                "lower_garment": (garment_choices, {"default": "denim_shorts"}),
                "footwear_type": (footwear_choices, {"default": "sneakers"}),
                "has_belt": ("BOOLEAN", {"default": True}),
                "has_rivets_and_zipper": ("BOOLEAN", {"default": True}),
                "has_laces": ("BOOLEAN", {"default": True}),
                "static_material_law": ("BOOLEAN", {"default": True}),
                "frame_index": ("INT", {"default": 0, "min": 0, "max": 999999, "step": 1}),
            },
            "optional": {
                "sequence_id": ("STRING", {"default": "titanus_seq_01"}),
                "reset_tear_ledger": ("BOOLEAN", {"default": False}),
                "strain_sensitivity": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 5.0, "step": 0.05}),
                "base_chest_cm": ("FLOAT", {"default": 90.0, "min": 40.0, "max": 300.0, "step": 0.5}),
                "base_waist_cm": ("FLOAT", {"default": 72.0, "min": 30.0, "max": 300.0, "step": 0.5}),
                "base_hip_cm": ("FLOAT", {"default": 96.0, "min": 40.0, "max": 300.0, "step": 0.5}),
                "base_foot_length_cm": ("FLOAT", {"default": 24.5, "min": 10.0, "max": 100.0, "step": 0.1}),
                "base_foot_width_cm": ("FLOAT", {"default": 9.5, "min": 4.0, "max": 50.0, "step": 0.1}),
            },
        }

    def __init__(self):
        self.fabric_db = FabricLibraryDatabase()
        self.tension_engine = ApparelTensionEngine(self.fabric_db)
        self.persistence_lock = _GLOBAL_TEAR_LEDGER
        self.footwear_solver = FootwearBurstSolver(
            fabric_db=self.fabric_db,
            tension_engine=self.tension_engine,
            persistence_lock=self.persistence_lock,
        )

    @staticmethod
    def _extract_lucy_scales(lucy_scale_packet: Any, fallback_frame: int, fallback_seq: str) -> Dict[str, Any]:
        """
        Safely normalizes LUCY_SCALE_PACKET regardless of whether Lucy Heart emits flat or nested keys.
        """
        pkt = lucy_scale_packet if isinstance(lucy_scale_packet, dict) else {}
        body = pkt.get("anatomical_scales", pkt.get("body_scales", pkt))
        foot = pkt.get("foot_scales", pkt)

        overall = float(
            pkt.get(
                "scale_factor",
                pkt.get("global_scale", pkt.get("overall_scale", pkt.get("height_scale", pkt.get("scale", 1.0)))),
            )
        )
        overall = max(0.1, overall)

        waist_scale = float(body.get("waist_scale", body.get("torso_scale", overall)))
        chest_scale = float(body.get("chest_scale", body.get("bust_scale", body.get("torso_scale", overall))))
        hip_scale = float(body.get("hip_scale", body.get("pelvis_scale", overall)))
        foot_len_scale = float(foot.get("foot_length_scale", body.get("foot_scale", overall)))
        foot_wid_scale = float(foot.get("foot_width_scale", body.get("foot_scale", foot_len_scale)))

        resolved_frame = int(pkt.get("frame_index", pkt.get("frame", fallback_frame)))
        if fallback_frame > 0 and pkt.get("frame_index") is None and pkt.get("frame") is None:
            resolved_frame = fallback_frame

        resolved_seq = str(pkt.get("sequence_id", pkt.get("session_id", fallback_seq)) or fallback_seq)

        return {
            "overall_scale": overall,
            "chest_scale": max(0.1, chest_scale),
            "waist_scale": max(0.1, waist_scale),
            "hip_scale": max(0.1, hip_scale),
            "foot_length_scale": max(0.1, foot_len_scale),
            "foot_width_scale": max(0.1, foot_wid_scale),
            "frame_index": max(0, resolved_frame),
            "sequence_id": resolved_seq,
        }

    @staticmethod
    def _build_prompt_directives(
        garment_results: Dict[str, Dict],
        footwear_result: Dict,
        static_law_enforced: bool,
    ) -> Tuple[List[str], str]:
        tags: List[str] = []
        descriptors: List[str] = []

        if static_law_enforced:
            descriptors.append("static-scale clothing struggling against expanded body")

        for zone_name, data in garment_results.items():
            tag = data["persistence"]["active_visual_tag"]
            stage = data["persistence"]["locked_stage"]
            if tag and tag != "NONE":
                tags.append(tag)
            if stage in {"TORN", "SHREDDED", "DETACHED"}:
                descriptors.append(f"{zone_name.replace('_', ' ')} {stage.lower()} ({tag.lower().replace('_', ' ')})")
            elif stage in {"STRAINED", "FRAYED"}:
                descriptors.append(f"tightly stretched {zone_name.replace('_', ' ')} ({tag.lower().replace('_', ' ')})")

        for f_tag in footwear_result.get("active_tags", []):
            tags.append(f_tag)

        shoe_info = footwear_result.get("shoes", {})
        if shoe_info.get("present"):
            b_stage = shoe_info.get("burst_stage", "INTACT")
            if b_stage != "INTACT":
                descriptors.append(b_stage.lower().replace("_", " "))

        sock_info = footwear_result.get("socks", {})
        if sock_info.get("persistence", {}).get("is_permanently_torn"):
            descriptors.append("socks split open at toes")
        elif sock_info.get("knit_sheer_factor", 0.0) >= 0.45:
            descriptors.append("sheer overstretched socks")

        deduped_tags = sorted(set(tags))
        prompt_string = ", ".join(descriptors) if descriptors else "intact fitted apparel"
        return deduped_tags, prompt_string

    def evaluate_apparel_tension(
        self,
        lucy_scale_packet: Any,
        upper_garment: str,
        lower_garment: str,
        footwear_type: str,
        has_belt: bool,
        has_rivets_and_zipper: bool,
        has_laces: bool,
        static_material_law: bool,
        frame_index: int,
        sequence_id: str = "titanus_seq_01",
        reset_tear_ledger: bool = False,
        strain_sensitivity: float = 1.0,
        base_chest_cm: float = 90.0,
        base_waist_cm: float = 72.0,
        base_hip_cm: float = 96.0,
        base_foot_length_cm: float = 24.5,
        base_foot_width_cm: float = 9.5,
    ) -> Tuple[Dict, str, str]:
        scales = self._extract_lucy_scales(lucy_scale_packet, frame_index, sequence_id)
        seq_id = scales["sequence_id"]
        curr_frame = scales["frame_index"]

        if reset_tear_ledger:
            self.persistence_lock.reset_sequence(seq_id)

        # Compute current expanded anatomical dimensions from Lucy's scale packet
        curr_chest = base_chest_cm * scales["chest_scale"]
        curr_waist = base_waist_cm * scales["waist_scale"]
        curr_hip = base_hip_cm * scales["hip_scale"]
        curr_foot_len = base_foot_length_cm * scales["foot_length_scale"]
        curr_foot_wid = base_foot_width_cm * scales["foot_width_scale"]

        # 1. Enforce Static-Material Law (clothing mesh scale remains locked at 1.0)
        static_law_report = self.persistence_lock.enforce_static_material_law(
            base_dimensions={
                "chest_cm": base_chest_cm,
                "waist_cm": base_waist_cm,
                "hip_cm": base_hip_cm,
                "foot_length_cm": base_foot_length_cm,
                "foot_width_cm": base_foot_width_cm,
            },
            current_body_dimensions={
                "chest_cm": curr_chest,
                "waist_cm": curr_waist,
                "hip_cm": curr_hip,
                "foot_length_cm": curr_foot_len,
                "foot_width_cm": curr_foot_wid,
            },
            enforce_law=static_material_law,
        )

        # 2. Evaluate Garments & Hardware under Tensile Strain + Monotonic Tear Lock
        garment_results: Dict[str, Dict] = {}

        upper_tension = self.tension_engine.calculate_biaxial_strain(
            base_dims=(base_chest_cm, base_waist_cm),
            current_dims=(curr_chest, curr_waist),
            garment_key=upper_garment,
            axis_weights=(0.65, 0.35),
            sensitivity=strain_sensitivity,
        )
        garment_results["upper_garment"] = {
            "tension": upper_tension,
            "persistence": self.persistence_lock.commit_frame_state(
                seq_id, curr_frame, f"upper::{upper_garment}", upper_tension
            ),
        }

        lower_tension = self.tension_engine.calculate_biaxial_strain(
            base_dims=(base_hip_cm, base_waist_cm),
            current_dims=(curr_hip, curr_waist),
            garment_key=lower_garment,
            axis_weights=(0.60, 0.40),
            sensitivity=strain_sensitivity,
        )
        garment_results["lower_garment"] = {
            "tension": lower_tension,
            "persistence": self.persistence_lock.commit_frame_state(
                seq_id, curr_frame, f"lower::{lower_garment}", lower_tension
            ),
        }

        if has_belt:
            belt_tension = self.tension_engine.calculate_thread_strain(
                base_dimension=base_waist_cm,
                current_dimension=curr_waist,
                garment_key="heavy_leather_belt",
                sensitivity=strain_sensitivity,
            )
            garment_results["heavy_leather_belt"] = {
                "tension": belt_tension,
                "persistence": self.persistence_lock.commit_frame_state(
                    seq_id, curr_frame, "accessory::heavy_leather_belt", belt_tension
                ),
            }

        if has_rivets_and_zipper:
            rivet_tension = self.tension_engine.calculate_thread_strain(
                base_dimension=base_hip_cm,
                current_dimension=curr_hip,
                garment_key="metal_denim_rivets",
                sensitivity=strain_sensitivity,
            )
            garment_results["metal_denim_rivets"] = {
                "tension": rivet_tension,
                "persistence": self.persistence_lock.commit_frame_state(
                    seq_id, curr_frame, "hardware::metal_denim_rivets", rivet_tension
                ),
            }

            zipper_tension = self.tension_engine.calculate_thread_strain(
                base_dimension=base_waist_cm,
                current_dimension=curr_waist,
                garment_key="zipper_rails",
                sensitivity=strain_sensitivity,
            )
            garment_results["zipper_rails"] = {
                "tension": zipper_tension,
                "persistence": self.persistence_lock.commit_frame_state(
                    seq_id, curr_frame, "hardware::zipper_rails", zipper_tension
                ),
            }

        # 3. Solve Footwear Burst Thresholds (Socks, Laces, Shoes)
        footwear_result = self.footwear_solver.solve_footwear_burst(
            sequence_id=seq_id,
            frame_index=curr_frame,
            base_foot_length=base_foot_length_cm,
            base_foot_width=base_foot_width_cm,
            current_foot_length=curr_foot_len,
            current_foot_width=curr_foot_wid,
            shoe_key=footwear_type,
            sock_key="socks",
            lace_key="shoe_laces",
            has_laces=has_laces,
            sensitivity=strain_sensitivity,
        )

        # 4. Aggregate overall node severity, tags, and UI styling
        active_failure_tags, prompt_tags = self._build_prompt_directives(
            garment_results=garment_results,
            footwear_result=footwear_result,
            static_law_enforced=static_material_law,
        )

        worst_status = "STABLE"
        for g in garment_results.values():
            st = g["persistence"]["effective_status"]
            if st == "FAILED":
                worst_status = "FAILED"
                break
            if st == "WARNING":
                worst_status = "WARNING"

        if worst_status != "FAILED":
            shoe_st = footwear_result.get("shoes", {}).get("persistence", {}).get("effective_status", "STABLE")
            sock_st = footwear_result.get("socks", {}).get("persistence", {}).get("effective_status", "STABLE")
            if "FAILED" in (shoe_st, sock_st):
                worst_status = "FAILED"
            elif "WARNING" in (shoe_st, sock_st):
                worst_status = "WARNING"

        # 5. Assemble MINNIE_APPAREL_PACKET for Node 4 ('Mina Wong')
        minnie_apparel_packet: Dict[str, Any] = {
            "node": "MinnieParker",
            "node_index": 3,
            "target_downstream_node": "MinaWong",
            "sequence_id": seq_id,
            "frame_index": curr_frame,
            "overall_status": worst_status,
            "source_lucy_scale": scales,
            "static_material_law": static_law_report,
            "garment_states": garment_results,
            "footwear_state": footwear_result,
            "active_failure_tags": active_failure_tags,
            "prompt_directives": prompt_tags,
            "tear_ledger_snapshot": self.persistence_lock.get_sequence_ledger(seq_id)["garments"],
            "ui_skin": {
                "theme": get_node_theme_metadata(),
                "status_hex": get_tension_status_color(worst_status),
                "qss_available": bool(generate_titanus_premium_skin_sheet()),
            },
        }

        # Build concise telemetry report string
        report_lines = [
            f"[MINNIE PARKER // NODE 3] Seq={seq_id} Frame={curr_frame} Status={worst_status}",
            f"Static-Material Law: {'LOCKED (Mesh 1.0x)' if static_material_law else 'UNLOCKED'} | Overall Body Scale={scales['overall_scale']:.2f}x",
        ]
        for z_name, z_data in garment_results.items():
            t = z_data["tension"]
            p = z_data["persistence"]
            report_lines.append(
                f"  - {z_name}: {p['locked_stage']} | Strain={t['strain_ratio']*100:.1f}%/{t['max_stretch']*100:.1f}% "
                f"| Stress={t['tensile_stress_mpa']:.2f} MPa | Tag={p['active_visual_tag']}"
            )
        shoe_summary = footwear_result["shoes"]
        report_lines.append(
            f"  - footwear ({footwear_result['footwear_mode']}): {shoe_summary.get('burst_stage')} "
            f"| LacesSnapped={footwear_result['laces'].get('snapped')} "
            f"| Tags={footwear_result['active_tags']}"
        )

        return (minnie_apparel_packet, prompt_tags, "\n".join(report_lines))


NODE_CLASS_MAPPINGS = {
    "MinnieParkerTensionNode": MinnieParkerNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MinnieParkerTensionNode": "Minnie Parker (Fabric Tension & Static-Material)",
}