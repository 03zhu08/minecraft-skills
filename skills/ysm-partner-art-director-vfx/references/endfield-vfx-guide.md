# *Arknights: Endfield* Translucent Two-Layer VFX Guide (Minecraft YSM / DragonCore)

This guide documents the battle-tested visual design and technical engineering standard for producing crisp, translucent, high-impact combat VFX in Minecraft Bedrock/DragonCore/YSM without opaque "solid plastic block" artifacts or target occlusion.

---

## 1. Two-Layer Architecture (`Layer 1` + `Layer 2`)

Never weld far-field ground arenas, projectiles, or domes rigidly onto the character's root bone (which causes the entire battlefield VFX to spin and slide whenever the character moves or turns!).

| Layer | Attachment & Space | Range | Typical Elements | Hard Constraints |
|---|---|---|---|---|
| **Layer 1 (On-Actor)** | Attached to actor / weapon / socket bones | `0 – 1.5` blocks | Cast compass under feet, muzzle/staff crown flash, blade edge-glow, brief swing trail, rune circle around wrist | Must be **`0 px` visible** across `idle`, `walk`, `run`, and terminal frames |
| **Layer 2 (WorldFX)** | Independent detached Bedrock/DragonCore entity (`worldfx/<id>/`) spawned via `integration_contract.json` | `3 – 24` blocks | Projectiles (arrows, star bolts, 3D obsidian blades), flying drones/shuttles, ground fields, healing corridors, hex shield domes, ultimate arena rings | Strict **`post_release_invariant`**: moving or rotating the caster after release causes **`0.0` matrix change** on spawned WorldFX |

---

## 2. Three-Tier Optical Alpha Hierarchy (Anti-"Solid Plastic Block" Law)

Opaque voxel cubes (`alpha = 1.0`) destroy spatial readability in Minecraft. Separate every VFX texture atlas into **three explicit optical tiers** with `depth_write: false`, `depth_test: true`, and fullbright/unlit rendering:

1. **Tier 1 — Outer Glow, Volumetric Walls, Shields, Domes & Feathered Trails (`alpha = 0.16 – 0.42`)**
   - Always use smooth **directional alpha gradients**: e.g., vertical walls/flames/tornados brighter near the ground and feathering cleanly to `alpha = 0.0` at the top; slash arcs and projectile trails fading smoothly from leading edge to tail.
   - Use thin intersecting double-offset planes or hollow rings instead of thick solid pillars.
2. **Tier 2 — Industrial Geometric Wireframes, Runes & Calibration Ticks (`alpha = 0.68 – 0.88`)**
   - Thin, razor-sharp compass spokes, counter-rotating broken arcs, hex-grid edges, and coordinate tick marks.
   - Gives *Arknights: Endfield*'s signature tactical/industrial precision even when outer glow alpha is kept low for legibility.
3. **Tier 3 — White-Hot Cores & Sparse Sparks/Embers (`alpha = 0.90 – 1.00`)**
   - Restricted strictly to **1–2 px razor-thin blade cores**, central cross-flares, and small rising sparks/embers.
   - High local luminance contrast makes the entire effect feel intensely luminous while keeping 85%+ of the screen area see-through.

---

## 3. Legibility & Contrast Gate (Fixed 5-Block Wireframe Target)

Every combat skill and ultimate must be audited on a standardized **0–9 block isometric floor grid** with a **fixed 5-block wireframe target**:

- Measure contrast retention directly from the real `EffectModel` transformed vertices, UVs, and texture alpha across every 60 Hz frame where the VFX overlaps the target.
- **Hard Threshold**: Every valid overlapping frame MUST retain **≥ 50% target contrast** (target sweet spot: **`55% – 75%`**).
- **How to Fix Contrast Dips (`< 50%`) Without Making VFX Weak**:
  - Narrow the white-hot highlight strictly to the spine/core and molten rock edges;
  - Move floating shards, phantom blades, and tall pillars slightly off the central sightline axis between camera and the 5-block target;
  - Feather outer tail/vortex textures onto a dedicated soft-gradient alpha tile (`peak alpha ≤ 0.38`) while keeping crisp Tier-2 wireframes intact.

---

## 4. High-Impact Recipes (Flagship / 6-Star & Tangible Entities)

### A. Tangible 3D Skill Projectiles (Never Bare Thin 2D Lines!)
For signature damage skills (e.g., blade volleys, heavy elemental blasts):
- **3D Solid Core Entities**: Build multi-part 3D geometry (beveled dark obsidian/metallic blade body + glowing molten/elemental spine + trailing translucent gradient ribbon) rather than a single flat plane.
- **Ground Interaction**: Add faint translucent floor plow/scorch tracks beneath fast low-flying projectiles to anchor speed and weight in 3D space.
- **Staggered Impact Feedback**: Trigger diagonal cross-slashes + 8–16 outward-bursting 3D shards/crystals at each staggered hit timestamp (`t1 / t2 / t3`) with rapid fade-out and **`0 px` terminal residue**.

### B. 6-Star / Flagship Ultimate Arena Density (Never Empty Black Floor!)
A giant perimeter fire wall or outer ring with an empty dark interior looks hollow. Always compose a flagship ultimate in **4 vertical & radial strata**:
1. **Ground Stratum (`y = 0.02 – 0.10`)**: Radial cracks/runes (6–8 spokes with white-hot core + warm/cool feathered edge) + dual counter-rotating calibration rings.
2. **Mid-Air Zero-Gravity Stratum (`y = 0.4 – 2.8`)**: 16–22 angular floating rock/crystal shards with glowing edges that burst upward, decelerate into slow mid-air spin, then drop/shatter before the end frame.
3. **Vertical Punctuation Stratum**: 5–8 tilted phantom blades, wind-blade pillars, or flame spires arranged asymmetrically around the arena (never blocking the 5m target centerline).
4. **Atmospheric Afterglow**: 20–28 sparse rising ember/wind-mote clusters + optional caster echo silhouette (`50–60` bone translucent echo) that cleanly dissipates to `0` visible vertices on the final frame.

---

## 5. `integration_contract.json` & Zero-Leak Checklist

Every WorldFX bundle MUST ship a machine-readable `integration_contract.json` alongside its models/animations/textures:
- `runtime_actor`: geometry, animation, texture paths, and `animations_count: 29`.
- `action_cues`: exact release seconds (`at_s`), clip names, spawn/impact operations, anchor types (`socket_muzzle_snapshot`, `cast_ground_snapshot`, `collision_world_position`), `followSeconds: 0` for detached entities, and visual reference impact timestamps (explicitly noting that gameplay collision & damage remain server-authoritative).
- `combo_full`: exact total length, 3 blend windows (`[t_start, t_end]`), per-stage cast offsets, and legacy aliases (`attack_combo`, `4combo`).
- **Zero-Leak Verification**:
  - Terminal frame of `skill` and `ultimate`: **`0 px` diff** vs VFX-OFF render (and `0` visible EffectModel vertices).
  - Daily clips (`idle`, `walk`, `run`): **`0 px`** combat VFX residue.
  - **`combo_full`**: EVERY non-combo WorldFX root (`fx_world_skill_root`, `fx_world_ultimate_root`, etc.) and skill/ultimate-only actor FX bone MUST have explicit `scale: [0, 0, 0]` tracks — verified at 60 Hz across mid-frame and end-frame (`0 px` residue) with a positive control on `ultimate` proving the detector works!
