# Minecraft YSM / DragonCore 角色建模与战斗 VFX 双端协作 Skills

一套经过实产打磨的双 Agent 协作 Skill，用于生产 Minecraft RPG 角色模型（`Yes Steve Model` / `DragonCore` / `Bedrock .bbmodel`）、29 条标准战斗与剧情动作（含无缝四连 `combo_full`），以及《明日方舟：终末地》风格的半透明双层战斗 VFX（本体近身光效 + 独立离体 WorldFX）。

---

## Gemini 与 ChatGPT（Codex）具体分工

这套工作流由 **两个 Agent 各司其职、互相制衡**，避免“既当运动员又当裁判”：

| 端侧 | 装载 Skill | 角色定位 | 具体负责内容 |
|---|---|---|---|
| **Gemini 端**<br>（Antigravity / Gemini CLI） | [`skills/ysm-partner-art-director-vfx/`](./skills/ysm-partner-art-director-vfx/) | **美术总监 / VFX 规范制定 / 独立 QA / 排单总控** | 1. **定标准与设计书**：锁定四视图母图、编写角色动作与《终末地》半透明双层 VFX 设计书（三层光学透明度分级、5 格目标对比度 ≥ 50%、3D 实体打击物、六星大招四层空间密度）。<br>2. **分阶段排单与门禁把控**：按阶段向 Codex 下发可执行指令，阶段一完成后强制暂停交由人工审图。<br>3. **独立视觉 + 数学 QA 严审**：亲自做 4× 脸发/眼神放大对照、肤色中位 RGB 校准、近景无特效武打审阅、2-Bone IK 握持与 4 视角衣摆检查；运行 `scan_euler_gimbal_flips.py` 抓 60 Hz 欧拉万向锁“鬼畜”抖动与 `combo_full` 技能残留；不达标直接打回返工。<br>4. **最终交付收口**：核对版本包（`v01` 齐套资产）、更新设计说明书与工程交接单。 |
| **ChatGPT / Codex 端**<br>（Codex CLI / Agent） | [`skills/ysm-partner-blender-bedrock/`](./skills/ysm-partner-blender-bedrock/) | **3D 建模 / 转基岩 / 绑定动画 / 打包执行引擎** | 1. **阶段一（Blender 母版）**：按四视图用封闭长方体与旋转薄片建体素白模与上色母版；制作五指分指双手、自然斜肩、封实短靴与 7 骨 0 px 闭眼表情；执行 `audit_whitebox.py` 保证白模与上色 100% 几何一致。<br>2. **阶段二（低块数基岩转换）**：用旋转立方体与薄片拟合轮廓（禁用小块堆砌），六面逐面烘焙精致手绘纹理，经原生 Blockbench 导出再导入复核。<br>3. **动作与双层 VFX 实现**：实现 29 条常驻动作（含无缝 `combo_full`）、4 类步态、7 骨表情与双层 WorldFX；执行 60 Hz 欧拉解缠去抖和 `combo_full` 零残留归零轨。<br>4. **压缩与双端打包**：用 `compress_bb_animations.py` 压到 `≤ 3.5 MiB` 并拆出 `story_pack.animation.json`，输出 DragonCore / Bedrock 双端运行包与自检报告。 |

---

## 双端四阶段协同流程

```text
[Stage 0 · Gemini 锁定输入]
  最新 YSM 四视图 + 角色动作/VFX 设计书 + 玩法契约
        │
        ▼
[Stage 1 · Codex 建模]
  Blender 体素白模 + 上色母版（五指分指、0px ±45° 闭眼、白模↔上色同拓扑）
        │
        ▼
[Gate 1 · Gemini 视觉初审 + 人工拍板]  ◄── 未通过则打回 Codex 返修
  4× 脸/发/眼神放大对照、肤色 RGB 校准、斜肩与短靴封缝核验
        │
        ▼
[Stage 2 · Codex 转基岩 + 动画 + VFX]
  低块数旋转/薄片 .bbmodel + 29 条动作（含 combo_full）+ 终末地双层 WorldFX + ≤3.5 MiB 压缩
        │
        ▼
[Gate 2 · Gemini 独立 QA 严审]  ◄── 未通过则打回 Codex 返修
  近景无特效武打 + 2-Bone IK 握持 + 4 视角衣摆 + ≥50% 目标对比度
  + 60Hz 欧拉万向锁扫描 + combo_full 零技能残留核验
        │
        ▼
[Stage 4 · Gemini 整理交付]
  标准化版本资产包（.bbmodel / 贴图 / 预览图 / WorldFX zip / mcpack / story JSON / 契约 / 设计与交接文档）
```

---

## 快速安装

将本仓库克隆到本机或远程服务器后，按端侧软链或复制到对应 Skill 目录即可：

```bash
git clone https://github.com/03zhu08/minecraft-skills.git

# ChatGPT / Codex 端（3D 执行）
mkdir -p ~/.codex/skills
cp -r minecraft-skills/skills/ysm-partner-blender-bedrock ~/.codex/skills/

# Gemini 端（美术总监 + VFX 规范 + QA 严审）
# Gemini CLI 使用 ~/.gemini/skills/；Antigravity 使用 ~/.gemini/config/skills/
mkdir -p ~/.gemini/skills
cp -r minecraft-skills/skills/ysm-partner-art-director-vfx ~/.gemini/skills/
```

### 服务器运行环境简要要求

- **共用工作目录**：建议 Gemini 与 Codex 挂载/读写同一项目根目录，通过 `codex exec`（或 MCP Bridge）异步派单。
- **核心工具**：`Blender 4.2 LTS / 5.0+`（无头模式）、`Python 3.10+`（`numpy`、`pillow`、`imageio`）、`Node.js 20+`（`playwright` + Chromium，用于离线 Blockbench 原生导出复核）。
- **Linux 无头环境注意**：安装 `fonts-noto-cjk`（中文预览图字体）与 `xvfb`/Mesa 图形库，并配置 `PLAYWRIGHT_MODULE` 与离线 `BLOCKBENCH_WEB_ROOT`。

---

## 常用独立脚本

```bash
# 1. Blender 白模合规 & 白模↔上色拓扑一致性核验（Codex 端）
blender -b whitebox.blend --python-exit-code 1 -P skills/ysm-partner-blender-bedrock/scripts/audit_whitebox.py -- --pair painted.blend

# 2. 阶段一四视图保真度自检（IoU / 16 切片轮廓 / 侧视靴弓封实 / 肤色 ΔRGB / 4× 诊断拼图）
python3 skills/ysm-partner-blender-bedrock/scripts/compare_4view_fidelity.py --ref-strip turnaround_4view.png --ren-strip blender_4view.png --out-dir ./stage1_fidelity_audit

# 3. 压缩 .bbmodel 至 29 条常驻动作（含 combo_full）并拆分剧情包（Codex 端）
python3 skills/ysm-partner-blender-bedrock/scripts/compress_bb_animations.py input.bbmodel --out ./out_dir --split-story --contract contract.json

# 4. 独立扫描 60 Hz 欧拉万向锁抖动 & combo_full 技能特效残留（Gemini QA 端）
python3 skills/ysm-partner-art-director-vfx/scripts/scan_euler_gimbal_flips.py path/to/runpack.zip
```
