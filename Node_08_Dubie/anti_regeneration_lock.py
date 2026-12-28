# FILENAME: anti_regeneration_lock.py
"""
Titanus Engine — Node 8 ('Dubie Love')
Module: anti_regeneration_lock.py

Prevents AI object amnesia across sequential frames and 6-8s micro-segments by
locking destroyed/deformed prop states into permanent conditioning masks and
negative-prompt suppression directives so crushed furniture, cracked floors,
and bowed walls never auto-heal or reset to intact states.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

try:
    import torch
except ImportError:  # pragma: no cover - ComfyUI always ships with PyTorch
    torch = None  # type: ignore

try:
    from .prop_damage_ledger import PropDamageLedger, PropDamageRecord
except ImportError:
    from prop_damage_ledger import PropDamageLedger, PropDamageRecord


STATE_LOCK_WEIGHTS: Dict[str, float] = {
    "intact": 0.00,
    "bowed": 0.38,
    "cracked": 0.62,
    "splintered": 0.84,
    "crushed_flat": 1.00,
}

# RGB visualization colors (0..1) per damage severity for preview inspection
STATE_DEBUG_COLORS: Dict[str, Tuple[float, float, float]] = {
    "bowed": (0.95, 0.78, 0.15),         # amber
    "cracked": (0.98, 0.45, 0.10),       # orange
    "splintered": (0.92, 0.14, 0.20),    # crimson
    "crushed_flat": (0.85, 0.12, 0.88),  # magenta
}

POSITIVE_DAMAGE_TEMPLATES: Dict[str, Dict[str, str]] = {
    "chairs": {
        "bowed": "warped bowed chair frame with strained bent legs",
        "cracked": "cracked wooden chair with split backrest and fractured joints",
        "splintered": "splintered broken chair fragments and jagged wood shards",
        "crushed_flat": "crushed-flat collapsed chair wreckage flattened onto the floor",
    },
    "tables": {
        "bowed": "sagging bowed tabletop buckling under heavy impact",
        "cracked": "deeply cracked split table surface and fractured support legs",
        "splintered": "splintered ruined table collapsed into jagged timber pieces",
        "crushed_flat": "crushed-flat pulverized table debris pile lying flat on concrete",
    },
    "bedframes": {
        "bowed": "bent bowed bedframe rails sagging inward from structural stress",
        "cracked": "cracked broken bedframe headboard and snapped side slats",
        "splintered": "splintered shattered bedframe wreckage collapsed to floor level",
        "crushed_flat": "crushed-flat flattened bedframe ruins and snapped frame debris",
    },
    "drywall": {
        "bowed": "visibly bowed warped drywall wall buckling inward with crease lines",
        "cracked": "cracked fractured drywall surface with spiderweb plaster fissures",
        "splintered": "splintered punctured drywall exposing broken studs and gypsum rubble",
        "crushed_flat": "caved-in demolished drywall wall reduced to crushed plaster rubble",
    },
    "ceilings": {
        "bowed": "sagging bowed ceiling plaster bulging downward under strain",
        "cracked": "cracked ceiling beams with long jagged plaster fractures",
        "splintered": "splintered ruptured ceiling exposing broken rafters and hanging debris",
        "crushed_flat": "collapsed caved-in ceiling wreckage and fallen plaster chunks",
    },
    "concrete_floor_imprints": {
        "bowed": "dented depressed concrete floor impact impression",
        "cracked": "permanent cracked concrete floor crater with radial fracture lines",
        "splintered": "shattered pulverized concrete floor impact crater with loose rubble",
        "crushed_flat": "deep crushed concrete floor impact depression and fractured slab pit",
    },
    "shattered_glass": {
        "bowed": "stressed warped glass pane ready to fracture",
        "cracked": "spiderweb cracked glass pane with sharp internal fracture lines",
        "splintered": "shattered broken glass shards scattered permanently across the room",
        "crushed_flat": "completely pulverized glass dust and jagged shards littering the floor",
    },
}

NEGATIVE_SUPPRESSION_TEMPLATES: Dict[str, List[str]] = {
    "chairs": [
        "intact chair",
        "upright undamaged chair",
        "pristine unbroken furniture",
        "self-healing wood",
    ],
    "tables": [
        "intact table",
        "level unbroken tabletop",
        "undamaged dining table",
        "repaired wooden furniture",
    ],
    "bedframes": [
        "intact bedframe",
        "upright pristine bed",
        "unbroken headboard",
        "reconstructed bedframe",
    ],
    "drywall": [
        "smooth intact drywall",
        "flat unblemished wall",
        "repaired plaster wall",
        "undamaged wall paint",
    ],
    "ceilings": [
        "smooth intact ceiling",
        "unbroken overhead plaster",
        "repaired ceiling surface",
    ],
    "concrete_floor_imprints": [
        "smooth unbroken concrete floor",
        "clean unblemished slab",
        "filled-in floor crater",
        "self-healing concrete",
    ],
    "shattered_glass": [
        "intact glass window",
        "unbroken clear glass pane",
        "repaired glass sheet",
    ],
}

GLOBAL_ANTI_REGEN_NEGATIVES: Tuple[str, ...] = (
    "object regeneration",
    "auto-healing props",
    "restored intact room",
    "clean undamaged furniture",
    "spontaneous prop repair",
    "reset to intact state",
)


@dataclass
class LockedPropDirective:
    prop_id: str
    category: str
    state_name: str
    state_index: int
    lock_weight: float
    bbox_norm: List[float]
    first_damaged_frame: int
    positive_clause: str
    negative_clauses: List[str]


class AntiRegenerationLock:
    """
    Converts monotonic PropDamageLedger states into permanent temporal conditioning
    masks, prompt enforcement directives, and cross-segment carryover manifests.
    """

    def __init__(self, lock_strength: float = 0.90) -> None:
        self.lock_strength = max(0.0, min(1.0, float(lock_strength)))

    def _collect_directives(self, ledger: PropDamageLedger) -> List[LockedPropDirective]:
        directives: List[LockedPropDirective] = []
        for record in ledger.get_damaged_props():
            cat_pos = POSITIVE_DAMAGE_TEMPLATES.get(
                record.category, POSITIVE_DAMAGE_TEMPLATES["tables"]
            )
            pos_clause = cat_pos.get(record.state_name, cat_pos["cracked"])
            if record.category == "concrete_floor_imprints" and record.imprint_depth_mm > 0:
                pos_clause = f"{pos_clause} ({record.imprint_depth_mm:.0f}mm deep imprint)"

            neg_clauses = list(
                NEGATIVE_SUPPRESSION_TEMPLATES.get(
                    record.category, NEGATIVE_SUPPRESSION_TEMPLATES["tables"]
                )
            )
            weight = min(
                1.0,
                STATE_LOCK_WEIGHTS.get(record.state_name, 0.5) * max(0.1, self.lock_strength),
            )
            first_f = 0 if record.first_damaged_frame is None else int(record.first_damaged_frame)

            directives.append(
                LockedPropDirective(
                    prop_id=record.prop_id,
                    category=record.category,
                    state_name=record.state_name,
                    state_index=record.state_index,
                    lock_weight=round(weight, 4),
                    bbox_norm=list(record.bbox_norm),
                    first_damaged_frame=first_f,
                    positive_clause=pos_clause,
                    negative_clauses=neg_clauses,
                )
            )
        return directives

    def build_prompt_directives(
        self,
        ledger: PropDamageLedger,
        positive_base: str = "",
        negative_base: str = "",
    ) -> Tuple[str, str, List[LockedPropDirective]]:
        """
        Generates deterministic positive damage reinforcement and negative
        anti-regeneration prompt blocks.
        """
        directives = self._collect_directives(ledger)
        pos_tokens: List[str] = []
        neg_tokens: List[str] = []
        seen_pos = set()
        seen_neg = set()

        for d in directives:
            if d.positive_clause not in seen_pos:
                seen_pos.add(d.positive_clause)
                pos_tokens.append(d.positive_clause)
            for neg in d.negative_clauses:
                if neg not in seen_neg:
                    seen_neg.add(neg)
                    neg_tokens.append(neg)

        if directives:
            for global_neg in GLOBAL_ANTI_REGEN_NEGATIVES:
                if global_neg not in seen_neg:
                    seen_neg.add(global_neg)
                    neg_tokens.append(global_neg)

        pos_generated = ", ".join(pos_tokens)
        neg_generated = ", ".join(neg_tokens)

        pos_final = ", ".join(p for p in (positive_base.strip(), pos_generated) if p)
        neg_final = ", ".join(n for n in (negative_base.strip(), neg_generated) if n)
        return pos_final, neg_final, directives

    def _draw_region_mask(
        self,
        height: int,
        width: int,
        record: PropDamageRecord,
        weight: float,
    ):
        """Creates a soft-feathered 2D mask [H, W] tailored to the prop geometry."""
        assert torch is not None, "PyTorch is required to build ComfyUI MASK tensors."
        x1, y1, x2, y2 = record.bbox_norm
        px1 = max(0, min(width - 1, int(round(x1 * width))))
        py1 = max(0, min(height - 1, int(round(y1 * height))))
        px2 = max(px1 + 1, min(width, int(round(x2 * width))))
        py2 = max(py1 + 1, min(height, int(round(y2 * height))))

        mask = torch.zeros((height, width), dtype=torch.float32)

        if record.category == "concrete_floor_imprints":
            # Radial crater / impact imprint mask
            ys = torch.arange(py1, py2, dtype=torch.float32).unsqueeze(1)
            xs = torch.arange(px1, px2, dtype=torch.float32).unsqueeze(0)
            cy = (py1 + py2) * 0.5
            cx = (px1 + px2) * 0.5
            ry = max(1.0, (py2 - py1) * 0.5)
            rx = max(1.0, (px2 - px1) * 0.5)
            dist = torch.sqrt(((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2)
            radial = torch.clamp(1.0 - dist, min=0.0, max=1.0)
            # Sharpen core while feathering rim
            crater = torch.clamp(radial * 1.45, min=0.0, max=1.0) * weight
            mask[py1:py2, px1:px2] = crater
            return mask

        # Rectangular soft-feathered lock mask for furniture, drywall, ceilings, glass
        mask[py1:py2, px1:px2] = weight
        feather = max(2, min(12, min(px2 - px1, py2 - py1) // 6))
        if feather > 1:
            for step in range(feather):
                alpha = weight * ((step + 1) / float(feather + 1))
                if py1 + step < py2 - step:
                    mask[py1 + step, px1:px2] = torch.minimum(
                        mask[py1 + step, px1:px2], torch.tensor(alpha)
                    )
                    mask[py2 - 1 - step, px1:px2] = torch.minimum(
                        mask[py2 - 1 - step, px1:px2], torch.tensor(alpha)
                    )
                if px1 + step < px2 - step:
                    mask[py1:py2, px1 + step] = torch.minimum(
                        mask[py1:py2, px1 + step], torch.tensor(alpha)
                    )
                    mask[py1:py2, px2 - 1 - step] = torch.minimum(
                        mask[py1:py2, px2 - 1 - step], torch.tensor(alpha)
                    )
        return mask

    def build_conditioning_masks(
        self,
        ledger: PropDamageLedger,
        num_frames: int,
        height: int,
        width: int,
        global_frame_offset: int = 0,
    ) -> Tuple[Any, Any]:
        """
        Builds:
          - frame_masks: [num_frames, height, width] float32 conditioning MASK tensor
          - preview_image: [num_frames, height, width, 3] float32 visual debug IMAGE
        """
        assert torch is not None, "PyTorch is required to build ComfyUI MASK/IMAGE tensors."
        frames = max(1, int(num_frames))
        h = max(8, int(height))
        w = max(8, int(width))

        frame_masks = torch.zeros((frames, h, w), dtype=torch.float32)
        preview = torch.zeros((frames, h, w, 3), dtype=torch.float32)

        # Subtle dark slate background grid so empty damage preview stays readable
        preview[:, :, :, :] = 0.06

        damaged_records = ledger.get_damaged_props()
        if not damaged_records:
            return frame_masks, preview

        # Precompute 2D spatial mask and color per damaged prop
        cached_layers: List[Tuple[PropDamageRecord, Any, Tuple[float, float, float]]] = []
        for rec in damaged_records:
            weight = min(
                1.0,
                STATE_LOCK_WEIGHTS.get(rec.state_name, 0.5) * max(0.1, self.lock_strength),
            )
            spatial = self._draw_region_mask(h, w, rec, weight)
            color = STATE_DEBUG_COLORS.get(rec.state_name, (0.95, 0.5, 0.1))
            cached_layers.append((rec, spatial, color))

        for local_f in range(frames):
            global_f = global_frame_offset + local_f
            frame_lock = frame_masks[local_f]
            frame_rgb = preview[local_f]

            # Look up exact state at global_f if available in frame_ledger
            frame_info = ledger.frame_ledger.get(global_f, {})
            frame_locked_states = frame_info.get("locked_states", {})

            for rec, spatial, default_color in cached_layers:
                first_f = 0 if rec.first_damaged_frame is None else int(rec.first_damaged_frame)
                # Lock persists permanently on every frame >= first_damaged_frame
                if global_f < first_f:
                    continue

                # Respect intermediate state at earlier frames within the segment
                if rec.prop_id in frame_locked_states:
                    f_state = frame_locked_states[rec.prop_id]["state_name"]
                    f_weight = min(
                        1.0,
                        STATE_LOCK_WEIGHTS.get(f_state, 0.5) * max(0.1, self.lock_strength),
                    )
                    base_w = max(0.01, STATE_LOCK_WEIGHTS.get(rec.state_name, 0.5) * max(0.1, self.lock_strength))
                    scaled_spatial = torch.clamp(spatial * (f_weight / base_w), 0.0, 1.0)
                    color = STATE_DEBUG_COLORS.get(f_state, default_color)
                else:
                    scaled_spatial = spatial
                    color = default_color

                frame_lock = torch.maximum(frame_lock, scaled_spatial)
                for c_idx in range(3):
                    frame_rgb[:, :, c_idx] = torch.maximum(
                        frame_rgb[:, :, c_idx], scaled_spatial * color[c_idx]
                    )

            frame_masks[local_f] = torch.clamp(frame_lock, 0.0, 1.0)
            preview[local_f] = torch.clamp(frame_rgb, 0.0, 1.0)

        return frame_masks, preview

    def build_lock_manifest(
        self,
        ledger: PropDamageLedger,
        directives: List[LockedPropDirective],
        positive_prompt: str,
        negative_prompt: str,
        segment_index: int,
        global_frame_offset: int,
        num_frames: int,
    ) -> Dict[str, Any]:
        """Creates a deterministic continuity anchor payload for 6-8s micro-segments."""
        hash_payload = json.dumps(
            {
                "scene_id": ledger.scene_id,
                "locked": [
                    {
                        "id": d.prop_id,
                        "state": d.state_index,
                        "bbox": d.bbox_norm,
                        "weight": d.lock_weight,
                    }
                    for d in sorted(directives, key=lambda item: item.prop_id)
                ],
            },
            sort_keys=True,
        )
        continuity_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()[:16]

        return {
            "continuity_lock_hash": continuity_hash,
            "segment_index": int(segment_index),
            "global_frame_range": [
                int(global_frame_offset),
                int(global_frame_offset + max(1, num_frames) - 1),
            ],
            "locked_prop_count": len(directives),
            "lock_strength": self.lock_strength,
            "anti_regeneration_active": len(directives) > 0,
            "positive_damage_prompt": positive_prompt,
            "negative_suppression_prompt": negative_prompt,
            "locked_directives": [asdict(d) for d in directives],
        }