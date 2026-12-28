# ComfyUI-Titanus-Engine

**Modular 10-Node Physics, Scale Continuity, and Environmental Collision Pipeline for ComfyUI.**

Built by **Skull Groove Studios**, `ComfyUI-Titanus-Engine` solves the biggest physical consistency failures in AI video and sequential image generation—including proportional body scaling, cumulative clothing strain and tear persistence, indoor ceiling/doorframe collisions, lighting flicker, cross-segment continuity, and script-locked conditioning.

> **Project Status:** Public Alpha / Community Release — Core 10-node architecture and physics math are complete and open for community testing, benchmarking, and pull requests on local GPUs and RunPod.

---

## 🧩 The 10-Node Modular Architecture

**ComfyUI-Titanus-Engine** chains 10 specialized physics, continuity, and conditioning nodes together into a single deterministic pipeline. Each node handles one physical law or continuity constraint and passes structured telemetry downstream to the final prompt compiler.

| Node | Specialist Name | Core Function | Upstream Wire (`Packet`) |
| :--- | :--- | :--- | :--- |
| **Node 01** | **Rita** | **Identity & Facial/Body Anchor Lock** — Locks character facial structure, skin tone, and physical build across sequential shots to prevent demographic or likeness drift. | `RITA_IDENTITY_PACKET` |
| **Node 02** | **Lucy** | **Cubic Scale, Mass & Tonnage Calculator** — Computes exact height, volumetric mass, and scale multipliers (from `1.0x` standard scale upward) with proportional weight physics. | `LUCY_SCALE_PACKET` |
| **Node 03** | **Minnie** | **Wardrobe & Static-Material Physics** — Enforces fixed-mesh fabric behavior, seam tension, and material stress/failure thresholds instead of elastic garment stretching. | `MINNIE_APPAREL_PACKET` |
| **Node 04** | **Mina** | **Anatomical Proportion & Muscle Guardian** — Prevents unnatural muscle inflation ("ballooning") and preserves grounded human anatomical ratios during dynamic movement. | `MINA_COLLISION_PACKET` |
| **Node 05** | **Arika** | **Pacing & Spatial Bounds Conductor** — Controls non-linear ease-in transformation pacing, segment continuity, and indoor spatial collision boundaries. | `ARIKA_PACING_PACKET` |
| **Node 06** | **Archie** | **Scene Lighting & Skin-Luminance Lock** — Stabilizes key-light direction, shadow falloff, and skin highlights to eliminate frame-to-frame lighting flicker. | `ARCHIE_LIGHTING_PACKET` |
| **Node 07** | **Rufus** | **Grounded Gravity & Footprint Physics** — Anchors character weight to surfaces with contact shadows, grounded footing, and surface displacement. | `RUFUS_GRAVITY_PACKET` |
| **Node 08** | **Dubie** | **Persistent Structural Damage Memory** — Tracks environmental wear, cracked surfaces, and debris across sequential video frames so damage persists realistically. | `DUBIE_DAMAGE_PACKET` |
| **Node 09** | **Rudy** | **Dynamic Eye-Line & Scale Gaze Controller** — Calculates exact eye-line angles between characters and scene anchors at any height or camera perspective. | `RUDY_GAZE_PACKET` |
| **Node 10** | **Roger** | **Script Enforcer & Master Conditioning Compiler** — Slices scripts into frame-locked 6–8s micro-beats, balances CLIP token lengths, suppresses unreached future beats, and compiles weighted positive/negative prompts (`verbatim_mode=True`). | `TITANUS_MASTER_PROMPT` & `TITANUS_NEGATIVE_PROMPT` |

### 🔄 How the Pipeline Connects
1. **Standard Consistency Mode (`1.0x` Scale):** Keep **Node 02 (Lucy)** at `1.0x` to stabilize character faces, outfits, lighting, room boundaries, and eye-lines across normal-scale comic panels or video shots.
2. **Dynamic Scaling & VFX Mode (`> 1.0x` Scale):** Increase scale in **Node 02 (Lucy)** and feed your story beats into **Node 10 (Roger)** to enforce slow-burn pacing, fabric tension, surface impact, and frame-locked prompt weights.

---

## ⚙️ Installation

1. Navigate to your ComfyUI `custom_nodes` directory:
   ```bash
   cd ComfyUI/custom_nodes/
   ```
2. Clone this repository:
   ```bash
   git clone https://github.com/starringbayonetta-blip/ComfyUI-Titanus-Engine.git

   ```
3. Install dependencies:
   ```bash
   cd ComfyUI-Titanus-Engine
   pip install -r requirements.txt
   ```
4. Restart ComfyUI.

---

## 🤝 Contributing & Community Testing

This project is shared freely with the open-source ComfyUI and AI VFX community. Feedback, GPU benchmark reports, workflow `.json` examples, and pull requests are welcome via GitHub Issues.

## 📜 License

Released under the **GNU General Public License v2.0 (GPL-2.0)**.
