# FILENAME: test_titanus_wireup.py
"""
1-Click Self-Test & Wire-Up Smoke Test for ComfyUI Titanus Engine (Nodes 1-10).
Verifies:
  1. Top-level __init__.py syntax & NODE_CLASS_MAPPINGS registration for all 10 nodes.
  2. Package importability across flat or subfolder layouts (Nodes 1..10).
  3. Socket type compatibility across every link from Node 1 -> Node 10.
  4. Roger (Node 10) verbatim_mode=True default.
  5. Live execution of a synthetic packet from Node 1 (Rita) through Node 10 (Roger).
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import py_compile
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type


ENGINE_ROOT = Path(__file__).resolve().parent

NODE_SPECS = [
    (1, "rita_duval_node", "TitanusRitaDuvalNode"),
    (2, "lucy_heart_node", "LucyHeartMassScaleTracker"),
    (3, "minnie_parker_node", "MinnieParkerNode"),
    (4, "mina_wong_node", "MinaWongRoomCollisionNode"),
    (5, "arika_mercure_node", "ArikaMercurePacingConductor"),
    (6, "archie_boom_node", "ArchieBoomNode"),
    (7, "rufus_luma_node", "RufusLumaGravityNode"),
    (8, "dubie_love_node", "DubieLoveNode"),
    (9, "rudy_child_node", "RudyChildNode"),
    (10, "roger_script_enforcer_node", "RogerScriptEnforcerNode"),
]


def _ensure_engine_parent_on_syspath() -> str:
    parent_dir = str(ENGINE_ROOT.parent)
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    if str(ENGINE_ROOT) not in sys.path:
        sys.path.insert(0, str(ENGINE_ROOT))
    return ENGINE_ROOT.name


def _find_module_import_name(pkg_name: str, module_stem: str) -> Optional[str]:
    """
    Locate `<module_stem>.py` either directly in ENGINE_ROOT or inside one of its
    immediate node subfolders, returning a dotted import path rooted at `pkg_name`.
    """
    direct_file = ENGINE_ROOT / f"{module_stem}.py"
    if direct_file.is_file():
        return f"{pkg_name}.{module_stem}"

    for entry in sorted(ENGINE_ROOT.iterdir()):
        if entry.is_dir() and not entry.name.startswith((".", "__")):
            candidate = entry / f"{module_stem}.py"
            if candidate.is_file():
                return f"{pkg_name}.{entry.name}.{module_stem}"
    return None


def _import_node_class(pkg_name: str, module_stem: str, class_name: str) -> Type[Any]:
    dotted = _find_module_import_name(pkg_name, module_stem)
    if dotted is None:
        raise FileNotFoundError(
            f"Could not find {module_stem}.py in {ENGINE_ROOT} or any subfolder."
        )
    mod = importlib.import_module(dotted)
    if not hasattr(mod, class_name):
        raise AttributeError(f"Module {dotted} does not define {class_name}")
    return getattr(mod, class_name)


def check_init_registration(pkg_name: str) -> Dict[str, Any]:
    init_file = ENGINE_ROOT / "__init__.py"
    if not init_file.is_file():
        raise FileNotFoundError(f"Missing top-level {init_file}")

    py_compile.compile(str(init_file), doraise=True)
    pkg = importlib.import_module(pkg_name)
    mappings = getattr(pkg, "NODE_CLASS_MAPPINGS", None)
    if not isinstance(mappings, dict) or not mappings:
        raise RuntimeError(f"{pkg_name}.__init__.py has empty or missing NODE_CLASS_MAPPINGS")

    registered_classes = {cls.__name__ for cls in mappings.values() if isinstance(cls, type)}
    missing = [cls_name for _, _, cls_name in NODE_SPECS if cls_name not in registered_classes]
    if missing:
        raise RuntimeError(
            f"__init__.py NODE_CLASS_MAPPINGS is missing nodes: {missing}. "
            f"Found: {sorted(registered_classes)}"
        )
    return mappings


def check_socket_wiring(node_classes: Dict[int, Type[Any]]) -> None:
    expected_hops: List[Tuple[int, int, str, str]] = [
        (1, 2, "rita_identity_packet", "RITA_IDENTITY_PACKET"),
        (2, 3, "lucy_scale_packet", "LUCY_SCALE_PACKET"),
        (3, 4, "minnie_apparel_packet", "MINNIE_APPAREL_PACKET"),
        (4, 5, "mina_collision_packet", "MINA_COLLISION_PACKET"),
        (5, 6, "arika_pacing_packet", "ARIKA_PACING_PACKET"),
        (6, 7, "archie_lighting_packet", "ARCHIE_LIGHTING_PACKET"),
        (7, 8, "rufus_gravity_packet", "RUFUS_GRAVITY_PACKET"),
        (8, 9, "dubie_damage_packet", "DUBIE_DAMAGE_PACKET"),
        (9, 10, "rudy_gaze_packet", "RUDY_GAZE_PACKET"),
    ]
    for src_idx, dst_idx, dst_input_key, expected_type in expected_hops:
        src_ret = node_classes[src_idx].RETURN_TYPES[0]
        dst_req = node_classes[dst_idx].INPUT_TYPES()["required"]
        if dst_input_key not in dst_req:
            raise KeyError(
                f"Node {dst_idx} missing required input '{dst_input_key}' "
                f"(found {list(dst_req.keys())})"
            )
        dst_type = dst_req[dst_input_key][0]
        if src_ret != expected_type or dst_type != expected_type:
            raise TypeError(
                f"Wire mismatch Node {src_idx} -> Node {dst_idx}: "
                f"src RETURN_TYPES[0]={src_ret!r}, dst INPUT={dst_type!r}, expected={expected_type!r}"
            )


def check_roger_verbatim_default(roger_cls: Type[Any]) -> None:
    opt = roger_cls.INPUT_TYPES().get("optional", {})
    if "verbatim_mode" not in opt:
        raise KeyError("RogerScriptEnforcerNode missing optional 'verbatim_mode' input.")
    default_val = opt["verbatim_mode"][1].get("default")
    if default_val is not True:
        raise AssertionError(f"Roger verbatim_mode default is {default_val!r}, expected True.")


def run_end_to_end_pipeline(node_classes: Dict[int, Type[Any]]) -> None:
    # Node 1: Rita Duval
    rita = node_classes[1]()
    rita_pkt, rita_summary, _ = getattr(rita, node_classes[1].FUNCTION)(
        face_seed=420771,
        skin_tone_hex="#C68B6B",
        target_scale_factor=2.5,
        base_height_meters=1.72,
        athletic_muscle_tone=1.05,
        joint_splay_angle_deg=12.0,
        shot_perspective="worms_eye",
        target_resolution="4K_UHD",
        frame_index=0,
        export_manifest=False,
        save_preset=False,
    )
    assert isinstance(rita_pkt, dict), "Node 1 did not return a dict packet"
    print(f"[PASS] Node 1  (Rita Duval)    -> {rita_summary[:80]}...")

    # Node 2: Lucy Heart
    lucy = node_classes[2]()
    lucy_pkt, scale_f, tons, psi, lucy_summary = getattr(lucy, node_classes[2].FUNCTION)(
        rita_identity_packet=rita_pkt,
        current_frame=12,
        start_height_feet=5.64,
        end_height_feet=18.0,
        end_frame=100,
        surface_type="concrete",
        distance_to_lens_ft=15.0,
        use_user_presets=False,
    )
    assert isinstance(lucy_pkt, dict), "Node 2 did not return a dict packet"
    print(f"[PASS] Node 2  (Lucy Heart)    -> scale={scale_f:.2f}x, {tons:.3f}t, {psi:.1f}psi")

    # Node 3: Minnie Parker
    minnie = node_classes[3]()
    minnie_pkt, minnie_tags, _ = getattr(minnie, node_classes[3].FUNCTION)(
        lucy_scale_packet=lucy_pkt,
        upper_garment="cotton_tshirt",
        lower_garment="denim_shorts",
        footwear_type="sneakers",
        has_belt=True,
        has_rivets_and_zipper=True,
        has_laces=True,
        static_material_law=True,
        frame_index=12,
        reset_tear_ledger=True,
    )
    assert isinstance(minnie_pkt, dict), "Node 3 did not return a dict packet"
    print(f"[PASS] Node 3  (Minnie Parker) -> tags={minnie_tags[:70]}")

    # Node 4: Mina Wong
    mina = node_classes[4]()
    mina_pkt, mina_summary, claustro, peak_psi = getattr(mina, node_classes[4].FUNCTION)(
        minnie_apparel_packet=minnie_pkt,
        venue_key="apartment_living_room",
        passing_doorframe=False,
        character_pos_x_m=0.0,
        character_pos_z_m=0.0,
        focal_length_mm=35.0,
        camera_distance_m=3.5,
        dynamic_stride_multiplier=1.35,
    )
    assert isinstance(mina_pkt, dict), "Node 4 did not return a dict packet"
    print(f"[PASS] Node 4  (Mina Wong)     -> claustrophobia={claustro:.2f}, peak_psi={peak_psi:.1f}")

    # Node 5: Arika Mercure
    arika = node_classes[5]()
    arika_pkt, arika_summary, paced_frames, duration_s = getattr(arika, node_classes[5].FUNCTION)(
        mina_collision_packet=mina_pkt,
        curve_mode="slow_burn_cubic",
        segment_duration_sec=7.0,
        overlap_sec=1.0,
        peak_hold_frames=12,
        fps=24.0,
    )
    assert isinstance(arika_pkt, dict), "Node 5 did not return a dict packet"
    print(f"[PASS] Node 5  (Arika Mercure) -> {paced_frames} frames ({duration_s:.2f}s)")

    # Node 6: Archie Boom
    archie = node_classes[6]()
    archie_pkt, archie_img, archie_dir = getattr(archie, node_classes[6].FUNCTION)(
        arika_pacing_packet=arika_pkt,
        light_preset="indoor_overhead_bulb",
        color_temp_kelvin=2900,
        flicker_damping=0.85,
        occlusion_strength=0.75,
        skin_lock_strength=0.90,
    )
    assert isinstance(archie_pkt, dict), "Node 6 did not return a dict packet"
    print(f"[PASS] Node 6  (Archie Boom)   -> directive={archie_dir[:70]}...")

    # Node 7: Rufus Luma
    rufus = node_classes[7]()
    rufus_pkt, rufus_img, _ = getattr(rufus, node_classes[7].FUNCTION)(
        archie_lighting_packet=archie_pkt,
        gravity_multiplier=1.0,
        sole_lock_strictness=0.95,
        ground_compliance="asphalt_concrete",
        movement_velocity_mps=3.5,
        impact_shake_mode="metadata_only",
        shake_intensity=1.0,
        damping_factor=0.85,
        fps=24.0,
        image=archie_img,
    )
    assert isinstance(rufus_pkt, dict), "Node 7 did not return a dict packet"
    print("[PASS] Node 7  (Rufus Luma)    -> gravity & impact packet synchronized")

    # Node 8: Dubie Love
    dubie = node_classes[8]()
    dubie_pkt, dmg_mask, pos_dmg, neg_dmg, ledger_json, dmg_preview = getattr(
        dubie, node_classes[8].FUNCTION
    )(
        rufus_gravity_packet=rufus_pkt,
        scene_id="smoke_test_room_01",
        segment_index=0,
        mask_width=256,
        mask_height=256,
        damage_sensitivity=1.0,
        lock_strength=0.90,
        reset_damage_memory=True,
    )
    assert isinstance(dubie_pkt, dict), "Node 8 did not return a dict packet"
    print(f"[PASS] Node 8  (Dubie Love)    -> ledger bytes={len(ledger_json)}")

    # Node 9: Rudy Child
    rudy = node_classes[9]()
    rudy_pkt, gaze_summary, roger_gaze_dir = getattr(rudy, node_classes[9].FUNCTION)(
        dubie_damage_packet=dubie_pkt,
        target_mode="auto_priority",
        neck_tilt_share=0.62,
        eyelid_tension_base=0.35,
        saccade_smoothing=0.35,
        min_lock_dwell_frames=8,
    )
    assert isinstance(rudy_pkt, dict), "Node 9 did not return a dict packet"
    assert rudy_pkt.get("packet_type") == "RUDY_GAZE_PACKET"
    print(f"[PASS] Node 9  (Rudy Child)    -> {gaze_summary[:75]}...")

    # Node 10: Roger
    roger = node_classes[10]()
    sample_script = (
        "[00:00] She stands barefoot in the living room as her shoulders brush the ceiling plaster. "
        "[00:07] Her sneakers split along the seams while floorboards splinter beneath her heels."
    )
    master_prompt, neg_prompt, beat_schedule, complete_pkt = getattr(
        roger, node_classes[10].FUNCTION
    )(
        rudy_gaze_packet=rudy_pkt,
        story_script=sample_script,
        fps=24.0,
        total_frames=168,
        current_frame=12,
    )
    assert isinstance(master_prompt, str) and master_prompt.strip(), "Empty TITANUS_MASTER_PROMPT"
    assert isinstance(neg_prompt, str), "Invalid TITANUS_NEGATIVE_PROMPT"
    assert isinstance(beat_schedule, dict), "Invalid ROGER_BEAT_SCHEDULE"
    assert isinstance(complete_pkt, dict) and complete_pkt.get("verbatim_mode") is True
    assert "She stands barefoot in the living room" in master_prompt or "sneakers split" in master_prompt
    print(f"[PASS] Node 10 (Roger)         -> prompt_len={len(master_prompt)}, verbatim_mode=True")


def main() -> int:
    pkg_name = _ensure_engine_parent_on_syspath()
    print(f"=== TITANUS ENGINE WIRE-UP SELF-TEST ({ENGINE_ROOT}) ===")

    try:
        mappings = check_init_registration(pkg_name)
        print(f"[PASS] __init__.py compiled & registered {len(mappings)} node classes.")

        node_classes: Dict[int, Type[Any]] = {}
        for idx, mod_stem, cls_name in NODE_SPECS:
            node_classes[idx] = _import_node_class(pkg_name, mod_stem, cls_name)
        print("[PASS] All 10 node classes imported cleanly.")

        check_socket_wiring(node_classes)
        print("[PASS] All 9 inter-node socket type contracts verified (Node 1 -> Node 10).")

        check_roger_verbatim_default(node_classes[10])
        print("[PASS] Node 10 (Roger) verbatim_mode defaults to True.")

        run_end_to_end_pipeline(node_classes)
        print("\nALL CHECKS PASSED: Titanus Engine Nodes 1 -> 10 wired and firing cleanly.")
        return 0
    except Exception as exc:
        print(f"\n[FAIL] {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())