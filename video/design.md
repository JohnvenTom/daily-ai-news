# 像素 AI 日报 — Design System

## Brand

- 名称：PIXEL AI DAILY / 像素 AI 日报
- 一句话：把每天 AI 世界的大事，压成一场彩色像素晨报。
- 气质：8-bit 游戏机、掌机屏幕、老式新闻台字幕，彩色、硬边、有电子噪点，但不脏。
- 受众：中文科技爱好者，横屏观看（B 站 / YouTube）。

## Palette

Ground
- `--bg`: `#0d0f26` 深靛蓝画布
- `--bg2`: `#151a3c` 面板底色
- `--bg3`: `#1d2450` 抬升面板
- `--outline`: `#050614` 像素描边

Ink
- `--ink`: `#f4f1ff` 主文字
- `--dim`: `#9d98c7` 次要文字

Accents（每条新闻轮换一个主色）
- `--yellow`: `#ffd93d`
- `--cyan`: `#4de8ff`
- `--magenta`: `#ff5bd0`
- `--lime`: `#a8ff5b`
- `--orange`: `#ff9a4d`
- `--purple`: `#9d8cff`
- `--red`: `#ff5d6c`

每个场景最多 2 个强调色同时出现；描边统一用 `--outline`，绝不使用半透明细线。

## Typography

- 唯一字体：Fusion Pixel（`fonts/fusion-pixel-zh-hans.woff2`，OFL 1.1）
- 字号只用 12 的倍数，保证像素锐利：`24 / 36 / 48 / 72 / 96 / 132`
- 标题 96–132，正文 36–48，标签 24，底部字幕 40
- 数字一律 `font-variant-numeric: tabular-nums`
- 中文标题手动控制换行（用容器宽度，不用 `<br>`），最多 3 行

## Shape & Texture

- 圆角永远为 0；边框 4px 实色；硬投影 `8px 8px 0`（描边色或强调色）
- 禁止平滑渐变：背景纹理只用硬台阶条纹、棋盘抖动（dither）与纯色块
- 背景必须有纹理层：24px 棋盘 / 12px 网点 / 大幅出血像素字，三者至少其一
- 装饰性扫描线透明度 6–10%，只做全屏覆盖，不做大面积渐变
- 像素图标：16×16 网格的方块拼合 SVG，`shape-rendering: crispEdges`

## Motion

- 动作带“档位感”：入场用 `steps(4–6)` 或 `power4.out`，禁止大量同款淡入
- 每场景至少 3 种缓动、3 个入场方向；首个动画延迟 0.15–0.3s
- 背景元素有低频呼吸/闪烁（挂到可 seek 的 timeline，有限 repeat）
- 转场固定为像素风：网格溶解（段落切换）与横向百叶（条目切换）

## Composition Rules

- 1920×1080 横屏，安全边距左右 96px、上下 72px
- 每条新闻：左文右图，两个焦点；标题 60–80% 帧宽
- 底部结构：字幕带（y≈880）+ 进度条 + 台标信息条（y≈1000）
- 每屏 8–10 个可见元素：背景纹理、面板、编号、标题、要点、来源、图标、进度、台标

## Avoid

- 圆角、玻璃拟态、柔和阴影、1px 细线、平滑渐变
- 纯黑 `#000` / 纯白 `#fff`
- Inter / Roboto / Noto Sans 等常规无衬线；任何非像素字体
