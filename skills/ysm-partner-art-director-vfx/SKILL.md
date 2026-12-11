---
name: ysm-partner-art-director-vfx
description: >-
  Art Direction, Arknights: Endfield translucent two-layer VFX design, strict
  visual/mathematical QA auditing (4x face/skin RGB, 2-Bone IK grip, 60Hz Euler
  gimbal-flip scan, combo_full zero-leak gate), and multi-agent orchestration
  for Minecraft YSM / DragonCore / Bedrock character & combat VFX pipelines.
---

# YSM Partner Art Director, Endfield VFX & QA Audit Workflow

This skill defines the **Art Direction, Combat VFX Design, Visual & Mathematical QA Auditing, and Production Orchestration** workflow for Minecraft RPG character models (`Yes Steve Model` / `DragonCore` / `Bedrock .bbmodel` + independent `WorldFX` entities).

It pairs directly with [`ysm-partner-blender-bedrock`](../ysm-partner-blender-bedrock/SKILL.md):
- **`ysm-partner-art-director-vfx` (This Skill — Art Director & VFX/QA Lead)**: Owns character motion & VFX design books, *Arknights: Endfield*-style translucent two-layer VFX specifications, strict close-up visual & automated Python QA gates, multi-stage task orchestration, and versioned asset handoff.
- **`ysm-partner-blender-bedrock` (3D Modeling & Packaging Engine)**: Executes Blender voxel sculpting/painting, low-cube rotated/thin-plate `.bbmodel` conversion, 29-clip animation rigging/compression, native Blockbench round-trip, and DragonCore/Bedrock packaging.

---

## 1. Core Pipeline & Stage Gates

Every character progresses through **4 gated stages**. Never bypass a gate without explicit user approval:

```text
[Stage 0: Lock Authority]
  4-view turnaround (front/side or left+right/back/35°) + motion/VFX design book + gameplay contract
        │
        ▼
[Stage 1: Direct Low-Cube Static .bbmodel (Blender-Free Default)]  ──► PAUSE FOR USER APPROVAL
  • Pre-modeling 4-view blueprint & RGB palette extraction (16-slice width/depth + skin/eye/hair swatches)
  • Orthogonal stepped voxel face/hair + shared-edge rotated cubes (`bb_shared_edge.py`, seam error ≤ 0.03)
  • Articulated 5-finger hands (NEVER solid cube hands!), natural shoulder slope, 0px side boot-arch seal
  • World-continuous per-face YSM pixel texture (3–4 tone hair bands, folds, -18%~-28% AO, nearest padding)
  • Native headless Blockbench render (`render_bb_4view.cjs`) + 50% blue/green overlay self-audit
    (`compare_4view_fidelity.py`: IoU ≥ 0.80, MAE ≤ 0.035, 0px boot-arch holes, skin ΔRGB ≤ 18)
  • 7-bone facial rig with 0 px closed-eye sclera across front & ±45° (magenta positive test)
        │  (User approves static .bbmodel — zero conversion loss into Stage 2!)
        ▼
[Stage 2: 29 Clips (`combo_full`) + Endfield Two-Layer VFX on the SAME .bbmodel]
  • Directly animate & attach VFX on the approved static `.bbmodel` (no Blender→BB re-fitting!)
  • 29 core runtime clips (28 standard + mandatory seamless `combo_full` 4-hit chain) ≤ 3.5 MiB
  • Separate `story_pack.animation.json` + Blockbench native round-trip verified
  • Layer 1 caster aura + Layer 2 off-body translucent WorldFX (5-block target contrast ≥ 50%)
        │
        ▼
[Stage 3: Independent Visual + Mathematical QA Gate]
  • Close-up VFX-OFF combat choreography review (never approve from tiny wide shots!)
  • Close-up 2-Bone IK weapon grip (≤ 0.20 model units) & 4-angle hem clearance (0 leg pokes)
  • Automated 60 Hz Euler gimbal-flip scan (`scripts/scan_euler_gimbal_flips.py` — 0 "鬼畜" spikes!)
  • `combo_full` zero skill/ultimate VFX leak check (0 px in both actor animation & 3D gallery)
        │
        ▼
[Stage 4: Versioned Asset Handoff]
  • Standardized lowercase `<id>_<asset>_v01.<ext>` package (model, skin, emissive, front+side
    preview, VFX preview, DragonCore+WorldFX zip, Bedrock mcpack, story JSON, contract JSON,
    updated design spec, engineering handoff doc, and README version table)
  • Always distinguish offline verification from unrun live in-game/multiplayer acceptance
```

---

## 2. Mandatory Stage 1 & Stage 2 Dispatch Principles

### Stage 1 (`4-View → Direct .bbmodel`) Blender-Free High-Fidelity Mandate
By default, **skip Blender completely** and instruct the modeling worker to author the final low-cube, bone-structured static `.bbmodel` directly from the 4-view turnaround (using Blender only when explicitly requested or continuing an existing `.blend`):
1. **Measure & Sample First**: Extract 16-slice normalized width/depth landmarks and median/p75 RGB swatches (skin, iris 3-tier, brows, hair zones, outfit, boots) directly from the 4-view turnaround — never eyeball proportions or skin RGB.
2. **Low-Cube Shared-Edge Construction**: Use clean orthogonal stepped voxels for face/hair and `bb_shared_edge.py` for curved hair strands, sleeves, skirts, and trims (seam error `≤ 0.03`); NO small-block stacking.
3. **World-Continuous YSM Pixel Texture**: Paint consistent-density `Nearest` per-face UV textures with 3–4 tone hair highlight bands, cloth folds, `-18% ~ -28%` collar/belt/hem AO, and metallic/boot trim accents — zero flat solid-color slabs.
4. **Native Headless Blockbench Self-Loop**: Render crisp views via `render_bb_4view.cjs` and pass `compare_4view_fidelity.py` (`4-view IoU ≥ 0.80`, `16-slice MAE ≤ 0.035`, `boot-arch holes = 0 px`, `skin ΔRGB ≤ 18`), submitting `stage1_fidelity_report.json`, `stage1_fidelity_sheet.jpg` (with **50% blue/green contour overlay** + 4× head/hair/eyes + boots close-up), shared-edge audit JSON, 5-finger hand close-ups, and ±45° magenta blink `0 px` proof.

### Optional Blender → `.bbmodel` Conversion Principle (Legacy `.blend` Assets Only)

Whenever transitioning an approved Blender master (`.blend`) into a Bedrock Blockbench model (`.bbmodel`), instruct the modeling engine explicitly:

> “先核对模型衣服外观与参考图细节，再开始转 `.bbmodel`：不要使用小块堆砌，善用旋转、薄片等来实现，在有限的 cubes 范围内最大程度还原造型效果（基岩版模型没有过多旋转限制）。”

### Non-Negotiable Modeling & Texture Rules
1. **Articulated 5-Finger Hands**: Every partner's left and right hands MUST have a separate palm, independent thumb, and 4 articulated fingers (preserving glove/fingerless layers). Single-cube mitten hands are immediately rejected.
2. **Orthogonal Voxel Sculpting for Face & Hair**: Avoid messy slanted/rotated hair slabs that create jagged clipping and muddy seams. Use clean, mostly orthogonal stepped voxel clusters with 4-tier pixel shading, crisp forehead brow windows, cheek-framing side locks, and expressive iris proportions (75%–80% of eye socket width to avoid lifeless wide-white stare).
3. **Refined YSM Texture**: Never bake uniform flat solid-color voxel slabs. Paint multi-tone cloth fold gradients, weave/seam accents, soft AO under lapels/shawls/belts, and crisp metallic bevel highlights.
4. **Natural Shoulder Slope & Sealed Geometry**: Shoulders must slope downward naturally from collar to upper arm with zero bright armpit slit; boots must have solid midfoot vamp-to-heel overlap with zero hollow background see-through from the side view.

---

## 3. *Arknights: Endfield* Translucent Two-Layer VFX Standard

Combat VFX is a core deliverable of this workflow. See [`references/endfield-vfx-guide.md`](references/endfield-vfx-guide.md) for the complete specification. Core rules:

- **Two-Layer Spatial Split**:
  - **Layer 1 (Body-Attached, `0–1.5m`)**: Cast circles, weapon edge glow, brief slash arcs, wrist/rune flashes. Must be `0 px` during `idle`, `walk`, and `run`.
  - **Layer 2 (Independent Off-Body WorldFX, `3–12m+`)**: Detached world-space entities (`worldfx/<entity>/`) for projectiles, drones, ground fields, domes, blades, and arena ultimates. Strict **`post_release_invariant`** (moving/turning the caster after release produces `0` matrix drift on spawned WorldFX).
- **Three-Tier Optical Alpha Hierarchy** (Never solid opaque plastic blocks!):
  - Outer glow / shields / walls / domes / feathered trails: **`alpha 0.16–0.42`** (directional fade, `depth_write: false`, `depth_test: true`, `translucent`/`additive`);
  - Geometric industrial wireframes / compass rings / rune ticks / hex edges: **`alpha 0.68–0.88`**;
  - Razor-thin white-hot cores & sparse floating embers/sparks: **`alpha 0.90–1.00`**.
- **Legibility Gate (5-Block Target Contrast ≥ 50%)**: Measured directly on the real EffectModel geometry/UV/alpha over a fixed 5-block wireframe target — every valid overlapping frame must retain **≥ 50% contrast**.
- **Flagship / High-Rarity Arena Spectacle**: Large ultimate circles must never have an empty black floor interior. Layer radial floor cracks/runes + floating zero-gravity debris/crystals + perimeter blades/spires + rising ember clusters while keeping a clear sightline to the 5-block target.
- **Tangible 3D Skill Entities**: High-impact ranged/slash skills should combine solid 3D geometric projectiles (e.g., glowing obsidian/magma blades, wind talismans, star-ring bolts) with ground plow/scorch tracks and shattering impact shards — never bare thin 2D lines.

---

## 4. Mandatory 29-Clip Runtime Contract & Seamless `combo_full`

- **29 Core Runtime Clips**: `idle`, `combat_idle`, `walk`, `run`, `dash`, `jump_air`, `land`, `combat_equip`, `combat_stow`, `combo_1`, `combo_2`, `combo_3`, `combo_4`, **`combo_full`**, `skill`, `ultimate`, `hurt_light`, `hurt_heavy`, `downed`, `revive`, `nodding`, `social_signature`, `face_blink`, `gaze_dart`, `face_focus`, `face_happy`, `face_angry`, `face_worry`, `face_talk`.
- **Seamless `combo_full` (`attack_combo` / `4combo` alias)**: Connects `combo_1 → combo_2 → combo_3 → combo_4` into one continuous chain with smooth `0.15–0.16s` blend windows, preserved release/impact event clocks, zero snap/teleport jumps, and **zero skill/ultimate VFX leakage**.
- **Lean Budget**: Compressed runtime `.bbmodel` **`≤ 3.5 MiB`** via RDP tolerance (`0.15°` rot / `0.02` pos) + midpoint linear-Euler interpolation error check; narrative/social animations split into `<partner>_story_pack.animation.json`.

---

## 5. Independent Visual & Mathematical QA Audit (Never Approve on Metrics Alone!)

Always run BOTH visual inspection and automated verification before signing off any deliverable. See [`references/qa-audit-checklist.md`](references/qa-audit-checklist.md) for the full defect table and run:

```bash
python3 scripts/scan_euler_gimbal_flips.py path/to/partner_runpack.zip
```

**Mandatory Gates**:
1. **4× Face/Hair & Skin RGB Check** (Stage 1): Crop reference vs model face side-by-side at 4× zoom and measure rendered skin median RGB against the reference turnaround.
2. **Close-Up VFX-OFF Choreography Check**: Inspect character-only close-ups of all 6 combat moves (`combo_1..4`, `skill`, `ultimate`) plus 1× VFX-OFF GIF — catch stiff mannequin/T-Pose poses, detached weapon grips (`≤ 0.20` model units via 2-Bone IK), and arm-torso clips.
3. **4-Angle Hem & Cloth Clearance**: Inspect `walk`, `run`, `dash`, and combat moves from front, side, 3/4, and rear — never trust coarse OBB=0 alone.
4. **7-Bone Facial Rig Check**: Verify `face_angry` visually `\ /`, `face_worry` visually `/ \`, and `face_blink` `0 px` sclera across front & ±45° (magenta positive control).
5. **60 Hz Euler Gimbal-Flip Scan**: Scan the exported `animation.json` at 60 Hz to ensure `0` gimbal-lock arm/weapon spikes (`> 45°` per 60 Hz frame / `> 1,000 °/s` causing "鬼畜" arm jitter in Bedrock linear Euler interpolation).
6. **`combo_full` Zero Skill/Ultimate Residue**: Verify that EVERY non-combo WorldFX root and skill/ultimate FX bone has explicit `scale: [0, 0, 0]` in `combo_full` (both inside `animation.json` and inside any Three.js exhibition viewer that resets bone scale to `(1, 1, 1)` each frame).

---

## 6. Hard Operational Guardrails

- **Never overwrite original source folders**: Always write builds/upgrades into clean dated output directories.
- **Never commit/push to Git without explicit user authorization**.
- **Always separate offline verification from live in-game verification** in every report and handoff document.
- **Orchestration cadence**: When driving an external modeling worker (e.g., Codex) asynchronously, dispatch one self-contained task with a valid hex UUID `request_id` and poll on a **5-minute (`300s`)** background timer instead of tight loops.
