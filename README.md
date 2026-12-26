# 斟隙便携手冲杯 · 8 秒产品介绍动画

一道「Visual Coding 代码生成视频」题（场景：产品介绍，难度：中等）：虚构产品「斟隙便携手冲杯」的 8 秒产品介绍动画——标题、三条卖点、规格与价格条、行动号召四段镜头，网页逐帧绘制，再导出 MP4。品牌、产品、卖点、规格与价格都是虚构的，不含真实品牌与人物。

## 目录

```
task/
  01-brief/需求原文.md       原始需求（自拟委托），需求条目 R1–R7
  02-inputs/分镜脚本.md       分镜与版面
  02-inputs/时间轴.csv        四段镜头的起止秒与缓动
  02-inputs/卖点.csv          三条卖点与入场秒
  03-reference/              参考成品：网页、导出脚本与 MP4
  04-rubric/rubric.md        验收 rubric：视觉 3 条、功能 4 条、定量 3 条
  04-rubric/check.py         逐条判定脚本
  05-licenses/来源与授权.md   逐文件来源与许可
  tools/gen_data.py          两份 CSV → 03-reference/src/timeline-data.js
```

## 运行

以下命令都在 `task/` 下执行：

- 看动画：双击 `03-reference/index.html`，或 `python -m http.server 4173 --directory 03-reference`，再打开 `http://127.0.0.1:4173/`
- 导出 MP4：`python 03-reference/export.py`
- 判定：`python 04-rubric/check.py`（逐条输出 PASS / FAIL 与实测值，全部通过时退出码为 0）
- 重新生成时间轴数据：`python tools/gen_data.py`

## 依赖

Python 3、Playwright（`pip install playwright`，再 `playwright install chromium`）、imageio-ffmpeg（`pip install imageio-ffmpeg`）。网页本身零构建、零外链。

## 许可

见 `task/05-licenses/来源与授权.md`。
