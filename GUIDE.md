# First animation · 首次动画

[English overview](README.md) · [中文介绍](README.zh-CN.md)

## Setup

Use the [release ZIP](https://github.com/KirijyunSuya/COD-Facial-Studio/releases/download/v0.4.3/COD-Facial-Studio-0.4.3.zip) with Blender 5.2 LTS. In Preferences → Add-ons → Install from Disk, select the ZIP and enable COD Facial Studio. Start in Object Mode on a saved copy of an imported character with a neutral, weighted facial rig. Do not apply object scale just to run this tool.

1. Select the armature. Open the 3D Viewport sidebar with N and choose **COD Face**.
2. Run **自动适配 / 重算** before generating controls, especially with reduced heads. Esc cancels between candidates. Read **兼容性诊断**. Full and Adapted channels are usable. Experimental channels need review and may have a temporary preview. Exit previews with Esc or Enter. Unavailable channels stay disabled.
3. Choose **生成面部控制器**, then **打开二维控制板**. Toggle **左右对称** for matched edits. **双眼联动** links gaze separately. Drag the title to move the board or press Esc to close it.

## Key a blink

On frame 1, right-click an eyelid handle to reset it. Hover and press I. On frame 4, drag down to close and press I. On frame 8, reset and key it again. Scrub the timeline. Dragging above neutral widens the eye. For a wink, disable symmetry. The sidebar also provides numeric controls, per-group and global reset and keying. Reset changes the current values, so key the new values if the channel is animated.

## Upgrade or remove

Back up your file. Disable the older add-on, install the new ZIP over it and restart Blender. On a copy, use **升级控制器** if offered. Existing 0.4.x controllers retain their driver graphs. For the new jaw mapping, run adaptation on a fresh neutral copy without a controller, then generate. Removing a controller preserves its active action separately. Regeneration does not automatically reconnect that action.

Adaptation results are stored locally with the armature when the scene is saved. After a skin, LOD, scale or binding change, use **清缓存 · 默认** before generation and rerun adaptation. If a test is blocked, check the modifier stack, rest pose and existing animation before trying again. Revert to a backup if needed.

## 中文操作

- 在 Blender 5.2 LTS 从磁盘安装发布附件并启用。另存已导入角色的中性副本，在物体模式选骨架，按 N 打开 COD Face。无需强制应用缩放。
- 先运行「自动适配 / 重算」，可在候选之间按 Esc 取消。诊断中 Full 和 Adapted 可用，Experimental 待确认，部分可临时预览，按 Esc 或回车退出。Unavailable 禁用。
- 生成控制器，打开二维板。拖动标题移动面板，Esc 关闭。对称编辑和双眼视线联动分别开关。
- 眨眼示例：第 1 帧右键重置眼睑，悬停按 I。第 4 帧向下拖闭眼并插帧。第 8 帧复位再插帧。向上拖可睁大眼睛。单眼操作前关闭对称。已动画化的参数重置后需要重新插帧。
- 升级前备份，停用旧版，覆盖安装并重启 Blender。旧 0.4.x 控制器升级会保留原驱动。要启用新的张嘴映射，请使用尚未生成控制器的中性副本重新适配。移除会单独保留活动动作，新控制器不会自动重新关联它。
- 适配缓存随骨架保存在本地工程中。更换皮肤、LOD、缩放或绑定后，在生成前清缓存并重新适配。若适配停止，先检查已有动画、目标骨骼姿态及修改器。
