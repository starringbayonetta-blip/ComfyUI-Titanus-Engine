# FILENAME: dubie_love_node.py
"""
Titanus Engine — Node 8 ('Dubie Love' — Prop & Room Damage Memory)
Module: dubie_love_node.py

ComfyUI custom node wiring PropDamageLedger and AntiRegenerationLock together.
Accepts RUFUS_GRAVITY_PACKET from Node 7 ('Rufus Luma'), preserves and forwards
all upstream keys (Rita + Lucy + Minnie + Mina + Arika + Archie + Rufus), and
outputs a synchronized DUBIE_DAMAGE_PACKET ready for Node 9 ('Rudy Child').
"""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional, Tuple

try:
    import torch
except ImportError:  # pragma: no cover
    torch = None  # type: ignore

try:
    from .anti_regeneration_lock import AntiRegenerationLock
    from .prop_damage_ledger import (
        ImpactEvent,
        PersistentLedgerRegistry,
        PropDamageLedger,
    )
except ImportError:
    from anti_regeneration_lock import AntiRegenerationLock
    from prop_damage_ledger import (
        ImpactEvent,
        PersistentLedgerRegistry,
        PropDamageLedger,
    )


def _safe_clone_value(val: Any) -> Any:
    """Clones nested dicts/lists cleanly while safely handling PyTorch tensors."""
    if torch is not None and isinstance(val, torch.Tensor):
        return val.clone()
    if isinstance(val, dict):
        return {k: _safe_clone_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_safe_clone_value(v) for v in val]
    if isinstance(val, tuple):
        return tuple(_safe_clone_value(v) for v in val)
    try:
        return copy.deepcopy(val)
    except Exception:
        return val


def _extract_num_frames(packet: Dict[str, Any]) -> int:
    """Inspects upstream packet namespaces (Rita..Rufus) for frame count."""
    candidate_keys = ("num_frames", "frame_count", "total_frames", "frames_in_segment")
    for key in candidate_keys:
        if key in packet and isinstance(packet[key], (int, float)) and int(packet[key]) > 0:
            return int(packet[key])

    for ns in ("rufus", "rufus_luma", "archie", "arika", "mina", "minnie", "lucy", "rita"):
        sub = packet.get(ns)
        if isinstance(sub, dict):
            for key in candidate_keys:
                if key in sub and isinstance(sub[key], (int, float)) and int(sub[key]) > 0:
                    return int(sub[key])
            if isinstance(sub.get("frames"), list) and len(sub["frames"]) > 0:
                return len(sub["frames"])

    return 16


def _normalize_coord(
    raw_pos: Any,
    width: int,
    height: int,
) -> Tuple[float, float, float]:
    if not isinstance(raw_pos, (list, tuple)) or len(raw_pos) < 2:
        return (0.5, 0.72, 0.0)
    x = float(raw_pos[0])
    y = float(raw_pos[1])
    z = float(raw_pos[2]) if len(raw_pos) >= 3 else 0.0
    if x > 1.0:
        x = x / max(1.0, float(width))
    if y > 1.0:
        y = y / max(1.0, float(height))
    if z > 1.0:
        z = min(1.0, z / 3.0)
    return (max(0.0, min(1.0, x)), max(0.0, min(1.0, y)), max(0.0, min(1.0, z)))


def _parse_single_impact(
    raw: Dict[str, Any],
    default_source: str,
    width: int,
    height: int,
) -> Optional[ImpactEvent]:
    if not isinstance(raw, dict):
        return None

    frame_idx = int(raw.get("frame", raw.get("frame_idx", raw.get("local_frame", 0))))
    force_kn = raw.get("force_kn")
    if force_kn is None:
        if "force_n" in raw:
            force_kn = float(raw["force_n"]) / 1000.0
        elif "peak_force_n" in raw:
            force_kn = float(raw["peak_force_n"]) / 1000.0
        elif "impact_force" in raw:
            val = float(raw["impact_force"])
            force_kn = val / 1000.0 if val > 100.0 else val
        else:
            force_kn = 0.0

    impulse_ns = float(raw.get("impulse_ns", raw.get("impulse", 0.0)))
    pos = raw.get("position_norm") or raw.get("position") or raw.get("coords") or raw.get("xy")
    if pos is None and ("x" in raw or "y" in raw):
        pos = [raw.get("x", 0.5), raw.get("y", 0.72), raw.get("z", 0.0)]

    pos_norm = _normalize_coord(pos, width, height)
    radius_norm = float(raw.get("radius_norm", raw.get("radius", 0.11)))
    if radius_norm > 1.0:
        radius_norm = radius_norm / max(1.0, float(max(width, height)))

    return ImpactEvent(
        frame_idx=max(0, frame_idx),
        source=str(raw.get("source", default_source)),
        force_kn=float(force_kn),
        impulse_ns=impulse_ns,
        position_norm=pos_norm,
        radius_norm=max(0.02, min(0.5, radius_norm)),
        target_prop_id=raw.get("target_prop_id") or raw.get("prop_id"),
        category_hint=raw.get("category") or raw.get("surface_type"),
        metadata={k: v for k, v in raw.items() if k not in ("position", "coords")},
    )


def _collect_impact_events(
    packet: Dict[str, Any],
    manual_impact_json: str,
    width: int,
    height: int,
) -> Dict[int, List[ImpactEvent]]:
    """Extracts collision & footstep impact forces from Rufus + upstream packets."""
    events_by_frame: Dict[int, List[ImpactEvent]] = {}

    def _add(evt: Optional[ImpactEvent]) -> None:
        if evt is None:
            return
        events_by_frame.setdefault(evt.frame_idx, []).append(evt)

    # Scan Rufus Luma & upstream namespaces for collision / footstep lists
    search_roots: List[Tuple[str, Dict[str, Any]]] = [("upstream", packet)]
    for ns in ("rufus", "rufus_luma", "archie", "arika"):
        sub = packet.get(ns)
        if isinstance(sub, dict):
            search_roots.append((ns, sub))

    list_keys = (
        ("footstep_impacts", "footstep"),
        ("footstep_forces", "footstep"),
        ("ground_reaction_forces", "footstep"),
        ("collision_events", "collision"),
        ("collision_impacts", "collision"),
        ("impact_events", "collision"),
        ("impacts", "collision"),
        ("collisions", "collision"),
    )

    for root_name, root_dict in search_roots:
        for key, default_src in list_keys:
            items = root_dict.get(key)
            if isinstance(items, list):
                for idx, item in enumerate(items):
                    if isinstance(item, dict):
                        _add(_parse_single_impact(item, f"{root_name}_{default_src}", width, height))
                    elif isinstance(item, (int, float)) and float(item) > 0:
                        val = float(item)
                        force_kn = val / 1000.0 if val > 100.0 else val
                        _add(
                            ImpactEvent(
                                frame_idx=idx,
                                source=f"{root_name}_{default_src}",
                                force_kn=force_kn,
                                position_norm=(0.5, 0.78, 0.0),
                            )
                        )

    # Optional manual override / test JSON events
    if manual_impact_json and manual_impact_json.strip():
        try:
            parsed = json.loads(manual_impact_json)
            if isinstance(parsed, dict):
                parsed = [parsed]
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict):
                        _add(_parse_single_impact(item, "manual_trigger", width, height))
        except (ValueError, TypeError):
            pass

    return events_by_frame


def _extract_prop_layout(
    packet: Dict[str, Any],
    prop_layout_json: str,
) -> List[Dict[str, Any]]:
    """Collects optional prop/surface layout definitions from JSON or upstream packet."""
    layout: List[Dict[str, Any]] = []

    for container in (
        packet,
        packet.get("rufus") if isinstance(packet.get("rufus"), dict) else {},
        packet.get("rita") if isinstance(packet.get("rita"), dict) else {},
        packet.get("lucy") if isinstance(packet.get("lucy"), dict) else {},
    ):
        for key in ("room_props", "prop_layout", "props", "scene_objects"):
            items = container.get(key)
            if isinstance(items, list):
                layout.extend(item for item in items if isinstance(item, dict))

    if prop_layout_json and prop_layout_json.strip():
        try:
            parsed = json.loads(prop_layout_json)
            if isinstance(parsed, dict) and isinstance(parsed.get("props"), list):
                layout.extend(item for item in parsed["props"] if isinstance(item, dict))
            elif isinstance(parsed, list):
                layout.extend(item for item in parsed if isinstance(item, dict))
        except (ValueError, TypeError):
            pass

    return layout


class DubieLoveNode:
    """
    ComfyUI Node 8 ('Dubie Love' — Prop & Room Damage Memory) for the Titanus Engine.
    Maintains monotonic damage persistence and anti-regeneration conditioning locks
    across sequential frames and 6-8s micro-segments.
    """

    CATEGORY = "Titanus Engine/Node 8 - Dubie Love"
    FUNCTION = "process_damage_memory"
    RETURN_TYPES = (
        "DUBIE_DAMAGE_PACKET",
        "MASK",
        "STRING",
        "STRING",
        "STRING",
        "IMAGE",
    )
    RETURN_NAMES = (
        "dubie_damage_packet",
        "damage_lock_mask",
        "positive_damage_prompt",
        "negative_suppression_prompt",
        "ledger_state_json",
        "damage_overlay_preview",
    )

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Any]:
        return {
            "required": {
                "rufus_gravity_packet": ("RUFUS_GRAVITY_PACKET",),
                "scene_id": ("STRING", {"default": "titanus_room_01", "multiline": False}),
                "segment_index": ("INT", {"default": 0, "min": 0, "max": 9999, "step": 1}),
                "mask_width": ("INT", {"default": 512, "min": 64, "max": 4096, "step": 8}),
                "mask_height": ("INT", {"default": 512, "min": 64, "max": 4096, "step": 8}),
                "damage_sensitivity": (
                    "FLOAT",
                    {"default": 1.0, "min": 0.1, "max": 5.0, "step": 0.05},
                ),
                "lock_strength": (
                    "FLOAT",
                    {"default": 0.90, "min": 0.0, "max": 1.0, "step": 0.05},
                ),
                "reset_damage_memory": ("BOOLEAN", {"default": False}),
            },
            "optional": {
                "prop_layout_json": ("STRING", {"default": "", "multiline": True}),
                "manual_impact_json": ("STRING", {"default": "", "multiline": True}),
                "existing_ledger_json": ("STRING", {"default": "", "multiline": True}),
                "positive_prompt_base": ("STRING", {"default": "", "multiline": True}),
                "negative_prompt_base": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def process_damage_memory(
        self,
        rufus_gravity_packet: Dict[str, Any],
        scene_id: str,
        segment_index: int,
        mask_width: int,
        mask_height: int,
        damage_sensitivity: float,
        lock_strength: float,
        reset_damage_memory: bool,
        prop_layout_json: str = "",
        manual_impact_json: str = "",
        existing_ledger_json: str = "",
        positive_prompt_base: str = "",
        negative_prompt_base: str = "",
    ) -> Tuple[Dict[str, Any], Any, str, str, str, Any]:
        incoming = rufus_gravity_packet if isinstance(rufus_gravity_packet, dict) else {}

        # Preserve every upstream key (Rita + Lucy + Minnie + Mina + Arika + Archie + Rufus)
        dubie_packet: Dict[str, Any] = _safe_clone_value(incoming)

        clean_scene_id = (scene_id or "titanus_room_01").strip()
        seed_json = existing_ledger_json.strip()

        # Also honor serialized Dubie state if passed inside an upstream loop
        if not seed_json and isinstance(incoming.get("dubie"), dict):
            prior_ledger_dict = incoming["dubie"].get("ledger")
            if isinstance(prior_ledger_dict, dict):
                seed_json = json.dumps(prior_ledger_dict)

        ledger: PropDamageLedger = PersistentLedgerRegistry.acquire(
            scene_id=clean_scene_id,
            reset=bool(reset_damage_memory),
            seed_json=seed_json,
        )

        # Register any room props or architectural surfaces
        layout_defs = _extract_prop_layout(incoming, prop_layout_json)
        if layout_defs:
            ledger.load_layout(layout_defs)

        num_frames = _extract_num_frames(incoming)
        global_frame_offset = int(
            incoming.get(
                "frame_offset",
                incoming.get("start_frame", max(0, int(segment_index)) * num_frames),
            )
        )

        events_by_frame = _collect_impact_events(
            incoming,
            manual_impact_json=manual_impact_json,
            width=mask_width,
            height=mask_height,
        )

        frame_summaries = ledger.step_frames(
            num_frames=num_frames,
            events_by_frame=events_by_frame,
            sensitivity=damage_sensitivity,
            global_frame_offset=global_frame_offset,
        )
        PersistentLedgerRegistry.commit(ledger)

        anti_regen = AntiRegenerationLock(lock_strength=lock_strength)
        positive_prompt, negative_prompt, directives = anti_regen.build_prompt_directives(
            ledger=ledger,
            positive_base=positive_prompt_base,
            negative_base=negative_prompt_base,
        )
        damage_lock_mask, damage_overlay_preview = anti_regen.build_conditioning_masks(
            ledger=ledger,
            num_frames=num_frames,
            height=mask_height,
            width=mask_width,
            global_frame_offset=global_frame_offset,
        )
        lock_manifest = anti_regen.build_lock_manifest(
            ledger=ledger,
            directives=directives,
            positive_prompt=positive_prompt,
            negative_prompt=negative_prompt,
            segment_index=segment_index,
            global_frame_offset=global_frame_offset,
            num_frames=num_frames,
        )

        ledger_json = ledger.to_json()

        # Attach synchronized Node 8 ('Dubie Love') payload for Node 9 ('Rudy Child')
        dubie_payload = {
            "node_id": "node_08_dubie_love",
            "scene_id": clean_scene_id,
            "segment_index": int(segment_index),
            "num_frames": num_frames,
            "global_frame_offset": global_frame_offset,
            "ledger": ledger.to_dict(),
            "frame_timeline": frame_summaries,
            "anti_regeneration_lock": lock_manifest,
            "damage_lock_mask": damage_lock_mask,
            "damage_overlay_preview": damage_overlay_preview,
        }

        dubie_packet["dubie"] = dubie_payload
        dubie_packet["dubie_love"] = dubie_payload

        existing_chain = dubie_packet.get("titanus_chain")
        if isinstance(existing_chain, list):
            if "Dubie Love" not in existing_chain:
                dubie_packet["titanus_chain"] = existing_chain + ["Dubie Love"]
        else:
            dubie_packet["titanus_chain"] = [
                "Rita",
                "Lucy",
                "Minnie",
                "Mina",
                "Arika",
                "Archie",
                "Rufus",
                "Dubie Love",
            ]

        return (
            dubie_packet,
            damage_lock_mask,
            positive_prompt,
            negative_prompt,
            ledger_json,
            damage_overlay_preview,
        )