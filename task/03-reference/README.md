# 03-reference · 斟隙便携手冲杯 8 秒产品介绍动画（参考成品）

## 怎么运行

- 双击 `index.html`，或
- 起本地服务：`python -m http.server 4173 --directory 03-reference`，再打开 `http://127.0.0.1:4173/`

页面零构建、零外链：只加载同目录下的 `src/timeline-data.js` 与 `src/scene.js`，不发任何外部请求。打开后自动从头播放。

## 页面上的操作

| 操作 | 效果 |
|---|---|
| 打开页面 | 自动从头播放 |
| 点「播放 / 暂停」 | 播放或暂停。播放从当前帧继续；播到第 239 帧自动停下，再点播放从头开始 |
| 拖动时间轴 | 暂停，并停在拖到的那一帧；脚本只派发 `change` 事件时同样生效 |
| 播完 | 停在第 239 帧（纯黑），按钮回到「播放」，读数显示「已播完」 |
| 右侧读数 | 当前帧号与时间，如 `帧 120 / 239 · 4.00 s`；播完后是 `帧 239 / 239 · 7.97 s · 已播完` |

## 逐帧渲染入口

`window.renderFrame(n)`：暂停播放并把画面定格在第 n 帧（n 取整后夹到 0–239），返回实际渲染的帧号。画面只取决于帧号，同一帧号每次渲染的像素完全一样。导出脚本与判定脚本都只通过这个入口取帧。

## 怎么导出 MP4

`python 03-reference/export.py`

脚本用 Playwright（无头 Chromium）打开 `index.html`，依次调用 `renderFrame(0)`–`renderFrame(239)`，对画布逐帧截图（PNG），通过管道交给 imageio-ffmpeg 自带的 ffmpeg 编码成 H.264 MP4，写到 `out/product_intro.mp4`（8 秒、1280×720、30 fps、240 帧，无音轨）。

依赖：`pip install playwright imageio-ffmpeg`，再 `playwright install chromium`。

## 文件

| 文件 | 内容 |
|---|---|
| `index.html` | 页面骨架与样式：画布、播放按钮、时间轴、帧读数 |
| `src/timeline-data.js` | 由 `tools/gen_data.py` 从两份 CSV 生成的时间轴与卖点数据 |
| `src/scene.js` | Canvas 2D 逐帧绘制与播放控制 |
| `export.py` | 逐帧截图并编码 MP4 |
| `out/product_intro.mp4` | 导出的成片 |
