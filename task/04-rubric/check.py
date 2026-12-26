#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""04-rubric/check.py —— 逐条判定 rubric.md 的 10 条判据与 9 项结构断言。

用法（在 task/ 下）：python 04-rubric/check.py

每条断言输出一行：[PASS] 或 [FAIL] + 编号 + 实测值。全部通过时退出码为 0，否则为 1。
只依赖 Python 标准库、Playwright（无头 Chromium）和 imageio-ffmpeg 自带的 ffmpeg。
输出里只有仓库内的相对路径和实测数值，没有时间戳与临时目录，同一份仓库重跑输出逐字节一致。
"""
import base64
import csv
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import imageio_ffmpeg
except ImportError:  # 只有判定 MP4 时才需要
    imageio_ffmpeg = None

# ---------- 路径 ----------
TASK = Path(__file__).resolve().parents[1]
REPO = TASK.parent
BRIEF = TASK / '01-brief' / '需求原文.md'
INPUTS = TASK / '02-inputs'
REF = TASK / '03-reference'
INDEX = REF / 'index.html'
DATA_JS = REF / 'src' / 'timeline-data.js'
MP4 = REF / 'out' / 'product_intro.mp4'
RUBRIC = TASK / '04-rubric' / 'rubric.md'
LICENSE = TASK / '05-licenses' / '来源与授权.md'
GEN_DATA = TASK / 'tools' / 'gen_data.py'
SHOT_CSV = INPUTS / '时间轴.csv'
POINT_CSV = INPUTS / '卖点.csv'

# ---------- 版式常量（判定时的期望值） ----------
CANVAS_W, CANVAS_H = 1280, 720
FPS, TOTAL_FRAMES, DURATION = 30, 240, 8.0
BG = (16, 20, 24)                       # #101418
CARD_W, CARD_H, CARD_GAP = 360, 120, 24
CARD_X0 = (CANVAS_W - (3 * CARD_W + 2 * CARD_GAP)) // 2
ROW_BYTES = CANVAS_W * 4

# ---------- 本单自定的判据阈值 ----------
VIEWPORT = (1440, 900)
TITLE_BAND = (0, 240)
CARD_BAND = (240, 410)
BAR_BAND = (410, 545)
CTA_BAND = (545, 720)
NON_EMPTY_MIN = 800
BG_SAMPLES = [(2, 2), (1277, 2), (2, 717), (1277, 717), (20, 120), (1260, 120),
              (640, 240), (448, 320), (832, 320), (640, 410), (640, 545)]
FADE_FRAMES = [210, 222, 225, 228, 231, 234, 237, 238, 239]
SHOT_SAMPLES = [24, 90, 180, 225]
SHOT_EXPECTED = [(True, 0, False, False), (True, 3, False, False), (True, 3, True, False), (True, 3, True, True)]
SPOT_FRAMES = [6, 54, 69, 83, 90, 129, 150, 188, 192, 196, 225]
TITLE_FADE_FRAMES = [0, 3, 6, 9, 12, 15, 18]
TITLE_FADE_SECONDS = 0.6
SLIDE_SECONDS = 0.4
TITLE_ALPHA_TOL = 0.03
SLIDE_PX_TOL = 2
ENTER_FROM_X_MIN = 880
# F4 抽帧：6（标题淡入）、54 / 69 / 83（三张卡片滑入末段，左缘正落在各自窄带里）、90（三张卡片到位）、
# 129（价格条滑入末段）、150（价格条到位）、188 / 192 / 196（号召区入场，按钮上移并淡入）、225（淡出中）。
# F4 的无文字区域（名称, x0, y0, x1, y1；左上角含、右下角不含）：换一种中文字体也不会变的像素范围。
# 画布四边的边带；卡片与价格条左边框两侧的窄带（边框外 6 px 底色 + 边框 + 框内 19 px 面板）；
# 号召按钮两侧的填充与上缘（按钮在 530–750 × 630–682，入场时整体下移最多 14 px）；
# 标题区的强调色短横线（604–676 × 212–216）。文字墨迹离这些区域至少 4 px。
TEXT_FREE_REGIONS = [
    ('上边带', 0, 0, CANVAS_W, 12),
    ('下边带', 0, CANVAS_H - 12, CANVAS_W, CANVAS_H),
    ('左边带', 0, 12, 12, CANVAS_H - 12),
    ('右边带', CANVAS_W - 12, 12, CANVAS_W, CANVAS_H - 12),
    ('卡片 1 左缘', CARD_X0 - 6, 266, CARD_X0 + 20, 374),
    ('卡片 2 左缘', CARD_X0 + CARD_W + CARD_GAP - 6, 266, CARD_X0 + CARD_W + CARD_GAP + 20, 374),
    ('卡片 3 左缘', CARD_X0 + 2 * (CARD_W + CARD_GAP) - 6, 266, CARD_X0 + 2 * (CARD_W + CARD_GAP) + 20, 374),
    ('价格条左缘', 70, 442, 96, 518),
    ('按钮左填充', 560, 650, 588, 676),
    ('按钮右填充', 692, 650, 720, 676),
    ('按钮上缘左', 556, 630, 588, 644),
    ('按钮上缘右', 692, 630, 724, 644),
    ('标题短横线', 596, 204, 684, 224),
]
VALUES_PER_FRAME = sum((x1 - x0) * (y1 - y0) * 3 for _, x0, y0, x1, y1 in TEXT_FREE_REGIONS)
REGION_MEAN_MAX = 3.5     # 每个区域的平均绝对误差（实测最大 2.28）
REGION_OVER16_MAX = 150   # 每帧差值超过 16 的像素值个数（实测最大 75：号召按钮上缘那一行）
REGION_DIFF_MAX = 100     # 每帧单通道最大差值（实测最大 43）
MP4_LAST_DIFF_MAX = 2
LIVE_LAG_MAX = 9          # 真实时钟取样窗口内，帧号最多落后页面时间这么多帧（300 ms 的一次调度停顿）

STRUCTURAL = [
    ('S1', '结构', '四部分与文件清单'),
    ('S2', '结构', 'R1–R7 与判据双向覆盖'),
    ('S3', '结构', '判据与断言一一对应'),
    ('S4', '结构', '来源与授权逐文件登记'),
    ('S5', '结构', '选题段与页面标题吻合'),
    ('S6', '结构', '输入数据与生成产物一致'),
    ('S7', '结构', '文本编码、换行与 .gitattributes'),
    ('S8', '结构', '仓库无外部素材文件'),
    ('S9', '结构', '两种打开方式无报错无外部请求'),
]
CRITERIA = [
    ('V1', '视觉', '1440×900 视口版式'),
    ('V2', '视觉', '4.5 秒帧分区与底色'),
    ('V3', '视觉', '结尾淡出到黑'),
    ('F1', '功能', '播放、暂停与时间轴'),
    ('F2', '功能', 'renderFrame 整帧重画'),
    ('F3', '功能', '四段镜头依次出现'),
    ('F4', '功能', '导出 MP4'),
    ('Q1', '定量', '同帧两次渲染一致'),
    ('Q2', '定量', '卡片尺寸与间距'),
    ('Q3', '定量', '入场缓动'),
]
PARTS = ['task/01-brief', 'task/02-inputs', 'task/03-reference', 'task/04-rubric']
REQUIRED_FILES = [
    'README.md',
    '.gitattributes',
    'task/01-brief/需求原文.md',
    'task/02-inputs/分镜脚本.md',
    'task/02-inputs/时间轴.csv',
    'task/02-inputs/卖点.csv',
    'task/03-reference/index.html',
    'task/03-reference/src/scene.js',
    'task/03-reference/src/timeline-data.js',
    'task/03-reference/export.py',
    'task/03-reference/README.md',
    'task/03-reference/out/product_intro.mp4',
    'task/04-rubric/rubric.md',
    'task/04-rubric/check.py',
    'task/05-licenses/来源与授权.md',
    'task/tools/gen_data.py',
]
TOOL_LICENSES = ['Apache-2.0', 'BSD-3-Clause', 'BSD-2-Clause']
ASSET_EXT = {
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.bmp',
    '.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac',
    '.ttf', '.otf', '.ttc', '.woff', '.woff2', '.eot',
    '.mov', '.avi', '.mkv', '.webm',
}


# ---------- 通用小工具 ----------
def rel(path):
    return path.relative_to(REPO).as_posix()


def read_text(path):
    return path.read_text(encoding='utf-8')


def repo_files():
    """仓库里的全部文件；.git 目录及其内容不参与结构断言。

    买家拿到仓库最自然的动作是 git clone 之后直接跑本脚本，.git 里是索引与松散对象
    （二进制、可能含 CR），不是交付的文本文件，不能算进 S7 / S8。
    """
    return sorted(path for path in REPO.rglob('*')
                  if path.is_file() and '.git' not in path.relative_to(REPO).parts)


def read_csv_rows(path):
    with path.open('r', encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def ease_out_cubic(p):
    return 1 - (1 - p) ** 3


def card_x_final(index):
    return CARD_X0 + index * (CARD_W + CARD_GAP)


# ---------- 像素工具 ----------
def px(data, x, y):
    start = y * ROW_BYTES + x * 4
    return (data[start], data[start + 1], data[start + 2])


def as_pixels(data):
    """把 RGBA 字节流看成每像素一个 32 位整数。"""
    return memoryview(data).cast('I')


def band_count(pix, band, bg):
    """横带内非底色像素的个数。"""
    total = 0
    for y in range(band[0], band[1]):
        vals = pix[y * CANVAS_W:(y + 1) * CANVAS_W].tolist()
        total += CANVAS_W - vals.count(bg)
    return total


def column_runs(pix, band, bg):
    """横带内有非底色像素的列，按连续段返回 [(起列, 止列), ...]（含两端）。"""
    cols = [False] * CANVAS_W
    for y in range(band[0], band[1]):
        vals = pix[y * CANVAS_W:(y + 1) * CANVAS_W].tolist()
        if vals.count(bg) == CANVAS_W:
            continue
        for x, value in enumerate(vals):
            if value != bg:
                cols[x] = True
    runs = []
    x = 0
    while x < CANVAS_W:
        if cols[x]:
            start = x
            while x < CANVAS_W and cols[x]:
                x += 1
            runs.append((start, x - 1))
        else:
            x += 1
    return runs


def run_bbox(pix, band, x0, x1, bg):
    """列区间 [x0, x1] 在横带内的上下边界，返回 (x0, 上, x1, 下)（含边界）；全为底色时返回 None。"""
    top = bottom = None
    for y in range(band[0], band[1]):
        vals = pix[y * CANVAS_W + x0:y * CANVAS_W + x1 + 1].tolist()
        if vals.count(bg) != len(vals):
            if top is None:
                top = y
            bottom = y
    if top is None:
        return None
    return (x0, top, x1, bottom)


def band_bbox(pix, band, bg):
    """横带内全部非底色像素的外接矩形 (x0, 上, x1, 下)（含边界）。"""
    runs = column_runs(pix, band, bg)
    if not runs:
        return None
    return run_bbox(pix, band, runs[0][0], runs[-1][1], bg)


def box_count(pix, box, bg):
    x0, y0, x1, y1 = box
    total = 0
    for y in range(y0, y1 + 1):
        vals = pix[y * CANVAS_W + x0:y * CANVAS_W + x1 + 1].tolist()
        total += len(vals) - vals.count(bg)
    return total


def boxes_intersect(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def mean_luma(data):
    count = CANVAS_W * CANVAS_H
    return (0.2126 * sum(data[0::4]) + 0.7152 * sum(data[1::4]) + 0.0722 * sum(data[2::4])) / count


def green_excess(data, pix, band, bg):
    """横带内像素相对底色的绿色通道增量之和，用来折算标题的淡入程度。"""
    total = 0
    for y in range(band[0], band[1]):
        vals = pix[y * CANVAS_W:(y + 1) * CANVAS_W].tolist()
        if vals.count(bg) == CANVAS_W:
            continue
        row = data[y * ROW_BYTES:(y + 1) * ROW_BYTES]
        for x, value in enumerate(vals):
            if value != bg:
                total += row[x * 4 + 1] - BG[1]
    return total


def card_boxes(data):
    """一帧里卖点区的卡片包围盒列表，以及像素视图和底色。"""
    pix = as_pixels(data)
    bg = pix[2 * CANVAS_W + 2]
    boxes = []
    for x0, x1 in column_runs(pix, CARD_BAND, bg):
        box = run_bbox(pix, CARD_BAND, x0, x1, bg)
        if box is not None and box_count(pix, box, bg) >= NON_EMPTY_MIN:
            boxes.append(box)
    return boxes, pix, bg


# ---------- 浏览器 ----------
READ_PIXELS_JS = """
(n) => {
  if (n !== null && n !== undefined) window.renderFrame(n);
  const c = document.getElementById('stage');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  const parts = [];
  const step = 0x8000;
  for (let i = 0; i < d.length; i += step) {
    parts.push(String.fromCharCode.apply(null, d.subarray(i, i + step)));
  }
  return btoa(parts.join(''));
}
"""

LAYOUT_JS = """
() => {
  const rect = (id) => {
    const b = document.getElementById(id).getBoundingClientRect();
    return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)];
  };
  const root = document.documentElement;
  return {
    scrollWidth: root.scrollWidth,
    clientWidth: root.clientWidth,
    viewport: [window.innerWidth, window.innerHeight],
    canvas: rect('stage'),
    toggle: rect('toggle'),
    seek: rect('seek')
  };
}
"""

# 可控时钟：替换 performance.now 与 requestAnimationFrame，让播放按测试给定的毫秒数推进。
FAKE_CLOCK_JS = """
(() => {
  let now = 1000;
  let seq = 0;
  const queue = new Map();
  window.requestAnimationFrame = (cb) => { const id = ++seq; queue.set(id, cb); return id; };
  window.cancelAnimationFrame = (id) => { queue.delete(id); };
  performance.now = () => now;
  window.__advance = (ms) => {
    now += ms;
    const batch = Array.from(queue.values());
    queue.clear();
    for (const cb of batch) cb(now);
  };
})();
"""

# 真实时钟下取样：页面内按 100 ms 间隔读 7 次帧号、按钮文字与页面时间（performance.now）。
LIVE_SAMPLE_JS = """
() => new Promise((resolve) => {
  const read = () => parseInt(document.getElementById('readout').textContent.match(/帧 (\\d+)/)[1], 10);
  const playing = () => document.getElementById('toggle').textContent === '暂停';
  const samples = [];
  const take = () => samples.push([read(), performance.now(), playing() ? 1 : 0]);
  take();
  const timer = setInterval(() => {
    take();
    if (samples.length >= 7) { clearInterval(timer); resolve(samples); }
  }, 100);
})
"""

# 点完按钮先等状态稳定：轮询到按钮文字已是「播放」、且帧号连续 3 次（间隔 30 ms）不变，再读数。
STABLE_JS = """
() => new Promise((resolve) => {
  const read = () => parseInt(document.getElementById('readout').textContent.match(/帧 (\\d+)/)[1], 10);
  const label = () => document.getElementById('toggle').textContent;
  const started = performance.now();
  let last = -1;
  let same = 0;
  const timer = setInterval(() => {
    const frame = read();
    const text = label();
    same = (text === '播放' && frame === last) ? same + 1 : 0;
    last = frame;
    if (same >= 3 || performance.now() - started > 5000) {
      clearInterval(timer);
      resolve({ frame, toggle: text, stable: same >= 3 });
    }
  }, 30);
})
"""

READ_STATE_JS = """
() => {
  const text = document.getElementById('readout').textContent;
  return { frame: parseInt(text.match(/帧 (\\d+)/)[1], 10), toggle: document.getElementById('toggle').textContent };
}
"""

# 点播放之后：等按钮变成「暂停」，再按 100 ms 间隔读 5 次帧号与页面时间。
RESUME_JS = """
() => new Promise((resolve) => {
  const read = () => parseInt(document.getElementById('readout').textContent.match(/帧 (\\d+)/)[1], 10);
  const label = () => document.getElementById('toggle').textContent;
  const started = performance.now();
  const samples = [];
  const timer = setInterval(() => {
    if (label() !== '暂停') {
      if (performance.now() - started > 5000) { clearInterval(timer); resolve({ ok: false, samples }); }
      return;
    }
    samples.push([read(), performance.now()]);
    if (samples.length >= 5) { clearInterval(timer); resolve({ ok: true, samples }); }
  }, 100);
})
"""

# 脚本只派发 change 事件（不派发 input）：时间轴的值变了，画布也要跟着动。
SEEK_CHANGE_JS = """
(n) => {
  const seek = document.getElementById('seek');
  seek.value = String(n);
  seek.dispatchEvent(new Event('change', { bubbles: true }));
}
"""


class Browser:
    """整个判定过程共用一个无头 Chromium。"""

    def __init__(self):
        self._pw = None
        self._browser = None

    def get(self):
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
        return self._browser

    def close(self):
        if self._browser is not None:
            self._browser.close()
            self._pw.stop()
            self._browser = None
            self._pw = None


class Stage:
    """一个打开页面的页签：记录控制台 error、页面异常与全部请求，能按帧号读像素。"""

    def __init__(self, browser, url, init_script=None):
        self.page = browser.new_page(viewport={'width': VIEWPORT[0], 'height': VIEWPORT[1]}, device_scale_factor=1)
        self.console_errors = []
        self.page_errors = []
        self.requests = []
        self.page.on('console', lambda msg: self.console_errors.append(msg.text) if msg.type == 'error' else None)
        self.page.on('pageerror', lambda err: self.page_errors.append(str(err)))
        self.page.on('request', lambda req: self.requests.append(req.url))
        if init_script:
            self.page.add_init_script(init_script)
        self.page.goto(url)
        self.page.wait_for_function('typeof window.renderFrame === "function"')

    def render(self, n):
        return self.page.evaluate('n => window.renderFrame(n)', n)

    def pixels(self, n=None):
        return base64.b64decode(self.page.evaluate(READ_PIXELS_JS, n))

    def frame(self):
        return int(re.search(r'帧 (\d+)', self.page.inner_text('#readout')).group(1))

    def close(self):
        self.page.close()


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REF), **kwargs)


class LocalServer:
    """在临时端口上起一个只读本地服务，目录是 03-reference。"""

    def __enter__(self):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return 'http://127.0.0.1:%d/' % self.httpd.server_address[1]

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()


class Env:
    def __init__(self):
        self.browser = Browser()
        self._stage = None
        self._cache = {}

    @property
    def stage(self):
        if self._stage is None:
            self._stage = Stage(self.browser.get(), INDEX.as_uri())
        return self._stage

    def pixels(self, n):
        if n not in self._cache:
            self._cache[n] = self.stage.pixels(n)
        return self._cache[n]

    def close(self):
        if self._stage is not None:
            self._stage.close()
        self.browser.close()


def drag_slider_to(stage, target):
    """用真实鼠标把时间轴拖到目标帧，再用方向键微调，返回时间轴的值。"""
    thumb = 16
    box = stage.page.locator('#seek').bounding_box()
    y = box['y'] + box['height'] / 2

    def x_for(value):
        return box['x'] + thumb / 2 + (box['width'] - thumb) * value / (TOTAL_FRAMES - 1)

    current = int(stage.page.locator('#seek').input_value())
    stage.page.mouse.move(x_for(current), y)
    stage.page.mouse.down()
    stage.page.mouse.move(x_for(target), y, steps=12)
    stage.page.mouse.up()
    for _ in range(8):
        value = int(stage.page.locator('#seek').input_value())
        if value == target:
            break
        stage.page.keyboard.press('ArrowRight' if value < target else 'ArrowLeft')
    return int(stage.page.locator('#seek').input_value())


# ---------- 文本解析 ----------
def parse_brief_requirements():
    return ['R' + n for n in re.findall(r'^### R(\d)\s', read_text(BRIEF), re.M)]


def parse_rubric():
    items = []
    for block in re.split(r'^### ', read_text(RUBRIC), flags=re.M)[1:]:
        head = block.split('\n', 1)[0]
        matched = re.match(r'([VFQ]\d)\s', head)
        if not matched:
            continue
        needs = re.search(r'^- 对应需求：(.*)$', block, re.M)
        assertion = re.search(r'^- 断言：(\S+)\s*$', block, re.M)
        items.append({
            'id': matched.group(1),
            'needs': re.findall(r'R\d', needs.group(1)) if needs else [],
            'assertion': assertion.group(1) if assertion else None,
        })
    return items


def parse_license_table():
    rows = {}
    for line in read_text(LICENSE).splitlines():
        if not line.startswith('|'):
            continue
        cells = [cell.strip().strip('`') for cell in line.strip().strip('|').split('|')]
        if len(cells) == 3:
            rows[cells[0]] = (cells[1], cells[2])
    return rows


# ---------- 结构断言 ----------
def check_s1(env):
    missing_dirs = [d for d in PARTS if not (REPO / d).is_dir()]
    missing_files = [f for f in REQUIRED_FILES if not (REPO / f).is_file()]
    detail = '四部分目录 %d/%d；文件清单 %d/%d' % (
        len(PARTS) - len(missing_dirs), len(PARTS),
        len(REQUIRED_FILES) - len(missing_files), len(REQUIRED_FILES))
    if missing_dirs or missing_files:
        detail += '；缺：' + '、'.join(missing_dirs + missing_files)
    return not missing_dirs and not missing_files, detail


def check_s2(env):
    needs = parse_brief_requirements()
    items = parse_rubric()
    ids = [item['id'] for item in items]
    counts = {group: sum(1 for cid in ids if cid[0] == group) for group in 'VFQ'}
    covered = set(need for item in items for need in item['needs'])
    uncovered = [need for need in needs if need not in covered]
    unknown = sorted(covered - set(needs))
    orphan = [item['id'] for item in items if not item['needs']]
    ok = (needs == ['R%d' % n for n in range(1, 8)] and counts == {'V': 3, 'F': 4, 'Q': 3}
          and not uncovered and not unknown and not orphan)
    detail = '需求条目 %d 条；判据 %d 条（视觉 %d / 功能 %d / 定量 %d）；无判据的需求 %s；引用了不存在的需求 %s；没写对应需求的判据 %s' % (
        len(needs), len(items), counts['V'], counts['F'], counts['Q'],
        '、'.join(uncovered) or '无', '、'.join(unknown) or '无', '、'.join(orphan) or '无')
    return ok, detail


def check_s3(env):
    items = parse_rubric()
    registry = [cid for cid, _, _ in CRITERIA]
    declared = [item['assertion'] for item in items]
    mismatched = [item['id'] for item in items if item['assertion'] != item['id']]
    ok = sorted(declared, key=str) == sorted(registry) and not mismatched
    detail = 'rubric 声明的断言 %d 条，check.py 注册表 %d 条；编号对不上的判据 %s' % (
        len(declared), len(registry), '、'.join(mismatched) or '无')
    return ok, detail


def check_s4(env):
    rows = parse_license_table()
    files = sorted(path for folder in ('02-inputs', '03-reference') for path in (TASK / folder).rglob('*') if path.is_file())
    missing = []
    for path in files:
        entry = rows.get(rel(path))
        if entry is None or not entry[1] or entry[1] in ('-', '无', '待补'):
            missing.append(rel(path))
    text = read_text(LICENSE)
    absent = [name for name in TOOL_LICENSES if name not in text]
    ok = not missing and not absent
    detail = '02-inputs 与 03-reference 共 %d 个文件，缺条目或许可证名的 %d 个%s；工具链许可证名 Apache-2.0 / BSD-3-Clause / BSD-2-Clause 缺 %d 个' % (
        len(files), len(missing), ('（' + '、'.join(missing) + '）') if missing else '', len(absent))
    return ok, detail


def check_s5(env):
    brief = read_text(BRIEF)
    section = re.search(r'^## 选题\s*$(.*?)^## ', brief, re.S | re.M)
    if not section:
        return False, '需求原文里找不到「选题」段'
    values = {}
    for key in ('场景', '题型', '难度'):
        found = re.search(key + r'：(.+)', section.group(1))
        values[key] = found.group(1).strip() if found else ''
    title = re.search(r'<title>(.*?)</title>', read_text(INDEX), re.S)
    title_text = title.group(1).strip() if title else ''
    ok = (values == {'场景': '产品介绍', '题型': 'Visual Coding 代码生成视频', '难度': '中等'}
          and all(value in title_text for value in values.values()))
    detail = '选题段：场景「%s」、题型「%s」、难度「%s」；页面标题「%s」' % (
        values['场景'], values['题型'], values['难度'], title_text)
    return ok, detail


def check_s6(env):
    shots = read_csv_rows(SHOT_CSV)
    points = read_csv_rows(POINT_CSV)
    problems = []
    starts = [float(row['起始秒']) for row in shots]
    ends = [float(row['结束秒']) for row in shots]
    enters = [float(row['入场秒']) for row in points]
    if len(shots) != 4:
        problems.append('镜头 %d 段（应为 4 段）' % len(shots))
    if starts and abs(starts[0]) > 1e-9:
        problems.append('首段从 %s 秒开始' % starts[0])
    for i in range(1, len(shots)):
        if abs(starts[i] - ends[i - 1]) > 1e-9:
            problems.append('第 %d 段与上一段不衔接' % (i + 1))
    if ends and abs(ends[-1] - DURATION) > 1e-9:
        problems.append('末段结束于 %s 秒' % ends[-1])
    if any(row['缓动'].strip() != 'easeOutCubic' for row in shots):
        problems.append('缓动不是 easeOutCubic')
    if len(points) != 3:
        problems.append('卖点 %d 条（应为 3 条）' % len(points))
    if any(not row['卖点标题'].strip() for row in points):
        problems.append('卖点标题为空')
    if any(b <= a for a, b in zip(enters, enters[1:])):
        problems.append('入场秒不是严格递增')

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'task'
        (root / '02-inputs').mkdir(parents=True)
        (root / 'tools').mkdir()
        shutil.copy2(SHOT_CSV, root / '02-inputs' / SHOT_CSV.name)
        shutil.copy2(POINT_CSV, root / '02-inputs' / POINT_CSV.name)
        shutil.copy2(GEN_DATA, root / 'tools' / GEN_DATA.name)
        proc = subprocess.run([sys.executable, str(root / 'tools' / GEN_DATA.name)],
                              capture_output=True, text=True, encoding='utf-8', errors='replace')
        produced = root / '03-reference' / 'src' / 'timeline-data.js'
        same = proc.returncode == 0 and produced.is_file() and produced.read_bytes() == DATA_JS.read_bytes()
    if not same:
        problems.append('重跑 gen_data.py 的产物与仓库里的 timeline-data.js 不一致')

    raw = DATA_JS.read_bytes()
    detail = '时间轴 %d 段（%s–%s 秒，缓动 easeOutCubic）；卖点 %d 条（入场 %s 秒）；timeline-data.js %d 字节，重跑产物%s（sha256 前 16 位 %s）' % (
        len(shots), starts[0] if starts else '?', ends[-1] if ends else '?', len(points),
        ' / '.join('%.1f' % value for value in enters), len(raw),
        '逐字节一致' if same else '不一致', sha256_hex(raw)[:16])
    if problems:
        detail += '；问题：' + '；'.join(problems)
    return not problems, detail


def check_s7(env):
    bad = []
    total = 0
    for path in repo_files():
        if path.suffix.lower() == '.mp4':
            continue
        total += 1
        raw = path.read_bytes()
        if raw.startswith(b'\xef\xbb\xbf'):
            bad.append(rel(path) + '（有 BOM）')
        elif b'\r' in raw:
            bad.append(rel(path) + '（含 CR）')
        else:
            try:
                raw.decode('utf-8')
            except UnicodeDecodeError:
                bad.append(rel(path) + '（不是 UTF-8）')
    attrs = read_text(REPO / '.gitattributes').splitlines() if (REPO / '.gitattributes').is_file() else []
    has_lf = '* text=auto eol=lf' in attrs
    has_bin = '*.mp4 binary' in attrs
    ok = not bad and has_lf and has_bin
    detail = '文本文件 %d 个，编码或换行不合规的 %d 个%s；.gitattributes 含 `* text=auto eol=lf`：%s，含 `*.mp4 binary`：%s' % (
        total, len(bad), ('（' + '、'.join(bad) + '）') if bad else '', '是' if has_lf else '否', '是' if has_bin else '否')
    return ok, detail


def check_s8(env):
    all_files = repo_files()
    assets = [rel(path) for path in all_files if path.suffix.lower() in ASSET_EXT]
    videos = [rel(path) for path in all_files if path.suffix.lower() == '.mp4']
    ok = not assets and videos == [rel(MP4)]
    detail = '仓库共 %d 个文件；图片/音频/字体等素材文件 %d 个；视频文件 %s' % (
        len(all_files), len(assets), '、'.join(videos) or '无')
    return ok, detail


def check_s9(env):
    parts = []
    ok = True
    with LocalServer() as http_url:
        for label, url, base in (('file://', INDEX.as_uri(), INDEX.parent.as_uri() + '/'), ('http://', http_url, http_url)):
            stage = Stage(env.browser.get(), url)
            stage.page.wait_for_timeout(200)
            local = [u for u in stage.requests if u.startswith(base)]
            external = [u for u in stage.requests if not (u.startswith(base) or u.startswith('data:'))]
            layout = stage.page.evaluate(LAYOUT_JS)
            visible = all(layout[key][2] > 0 and layout[key][3] > 0 for key in ('canvas', 'toggle', 'seek'))
            canvas_ok = layout['canvas'][2:] == [CANVAS_W, CANVAS_H]
            good = (not stage.console_errors and not stage.page_errors and not external and visible and canvas_ok)
            ok = ok and good
            parts.append('%s：控制台 error %d、页面异常 %d、外部请求 %d、同目录请求 %d、画布 %d×%d 与控件可见：%s' % (
                label, len(stage.console_errors), len(stage.page_errors), len(external), len(local),
                layout['canvas'][2], layout['canvas'][3], '是' if visible and canvas_ok else '否'))
            stage.close()
    return ok, '；'.join(parts)


# ---------- 视觉判据 ----------
def check_v1(env):
    stage = Stage(env.browser.get(), INDEX.as_uri())
    layout = stage.page.evaluate(LAYOUT_JS)
    stage.close()
    vw, vh = layout['viewport']

    def inside(box):
        return box[2] > 0 and box[3] > 0 and box[0] >= 0 and box[1] >= 0 and box[0] + box[2] <= vw and box[1] + box[3] <= vh

    ok = (layout['scrollWidth'] <= layout['clientWidth'] and inside(layout['canvas'])
          and inside(layout['toggle']) and inside(layout['seek']) and layout['canvas'][2:] == [CANVAS_W, CANVAS_H])
    detail = '视口 %d×%d：scrollWidth=%d、clientWidth=%d；画布 %s、按钮 %s、时间轴 %s（x, y, 宽, 高）' % (
        vw, vh, layout['scrollWidth'], layout['clientWidth'], layout['canvas'], layout['toggle'], layout['seek'])
    return ok, detail


def check_v2(env):
    data = env.pixels(135)
    boxes, pix, bg = card_boxes(data)
    title = band_bbox(pix, TITLE_BAND, bg)
    samples = [px(data, x, y) for x, y in BG_SAMPLES]
    bg_ok = all(sample == BG for sample in samples)
    if title is None or len(boxes) != 3:
        return False, '第 135 帧：标题区包围盒 %s，卖点区卡片 %d 块（应为 3 块）；背景采样点全为 #101418：%s' % (
            title, len(boxes), '是' if bg_ok else '否')
    overlaps = [index + 1 for index, box in enumerate(boxes) if boxes_intersect(title, box)]
    gaps = [box[1] - title[3] - 1 for box in boxes]
    ok = not overlaps and bg_ok
    detail = '第 135 帧：标题区包围盒 %s；三张卡片包围盒 %s；与标题区相交的卡片 %s；卡片顶到标题底的间距 %s px；%d 个背景采样点全为 (16, 20, 24)：%s' % (
        title, boxes, '、'.join(str(i) for i in overlaps) or '无', gaps, len(BG_SAMPLES), '是' if bg_ok else '否')
    return ok, detail


def check_v3(env):
    lumas = [mean_luma(env.pixels(frame)) for frame in FADE_FRAMES]
    blacks = []
    for frame in FADE_FRAMES[6:]:
        data = env.pixels(frame)
        blacks.append(max(max(data[0::4]), max(data[1::4]), max(data[2::4])))
    hold = abs(lumas[0] - lumas[1]) <= 0.01
    falling = all(a > b for a, b in zip(lumas[1:6], lumas[2:7]))
    ok = hold and falling and all(value == 0 for value in blacks)
    detail = '第 %s 帧平均亮度 %s；第 210 帧与第 222 帧亮度相同（淡出从 7.4 秒开始）：%s；第 222→237 帧逐帧严格下降：%s；第 237–239 帧的最大像素值 %s（0 为纯黑）' % (
        '/'.join(str(frame) for frame in FADE_FRAMES), ' / '.join('%.2f' % value for value in lumas),
        '是' if hold else '否', '是' if falling else '否', blacks)
    return ok, detail


# ---------- 功能判据 ----------
def check_f1(env):
    browser = env.browser.get()
    stage = Stage(browser, INDEX.as_uri(), init_script=FAKE_CLOCK_JS)
    dragged = drag_slider_to(stage, 120)
    frame_dragged = stage.frame()
    toggle_dragged = stage.page.inner_text('#toggle')
    stage.page.evaluate('window.__advance(500)')
    frame_paused = stage.frame()
    shown = sha256_hex(stage.pixels())
    expected = sha256_hex(env.pixels(120))
    stage.page.click('#toggle')
    first = stage.frame()
    stage.page.evaluate('window.__advance(0)')
    resumed = stage.frame()
    steps = []
    for _ in range(10):
        stage.page.evaluate('window.__advance(100)')
        steps.append(stage.frame())
    drag_slider_to(stage, 232)
    stage.page.click('#toggle')
    tail = []
    for _ in range(4):
        stage.page.evaluate('window.__advance(100)')
        tail.append(stage.frame())
    toggle_end = stage.page.inner_text('#toggle')
    stage.page.evaluate('window.__advance(500)')
    tail.append(stage.frame())
    stage.page.evaluate(SEEK_CHANGE_JS, 150)
    change_frame = stage.frame()
    change_toggle = stage.page.inner_text('#toggle')
    change_same = sha256_hex(stage.pixels()) == sha256_hex(env.pixels(150))
    stage.close()

    # 真实时钟：自动播放、暂停、拖到第 120 帧后继续。读数都在页面内取样，
    # 说明行里只写是 / 否，不写随调度抖动的帧号，保证两次运行的输出逐字节一致。
    live = Stage(browser, INDEX.as_uri())
    samples = live.page.evaluate(LIVE_SAMPLE_JS)
    frames = [row[0] for row in samples]
    times = [row[1] for row in samples]
    live_playing = all(row[2] == 1 for row in samples)
    live_monotonic = all(b >= a for a, b in zip(frames, frames[1:]))
    live_advance = frames[-1] - frames[0]
    live_ahead = live_advance - (times[-1] - times[0]) * FPS / 1000
    live_ok = (live_playing and live_monotonic and live_advance >= 1
               and live_ahead <= 2 and -live_ahead <= LIVE_LAG_MAX)
    live.page.click('#toggle')
    paused = live.page.evaluate(STABLE_JS)
    live.page.wait_for_timeout(400)
    after_pause = live.page.evaluate(READ_STATE_JS)
    pause_ok = (paused['stable'] and paused['toggle'] == '播放'
                and after_pause['frame'] == paused['frame'] and after_pause['toggle'] == '播放')
    drag_slider_to(live, 120)
    held = live.page.evaluate(STABLE_JS)
    clicked_at = live.page.evaluate('performance.now()')
    live.page.click('#toggle')
    resumed_live = live.page.evaluate(RESUME_JS)
    resume_frames = [row[0] for row in resumed_live['samples']]
    resume_ok = (held['stable'] and held['frame'] == 120 and held['toggle'] == '播放'
                 and resumed_live['ok'] and bool(resume_frames) and resume_frames[0] >= 120
                 and resume_frames[0] <= 120 + (resumed_live['samples'][0][1] - clicked_at) * FPS / 1000 + 2
                 and all(b >= a for a, b in zip(resume_frames, resume_frames[1:])))
    live.close()

    ok = (dragged == 120 and frame_dragged == 120 and toggle_dragged == '播放' and frame_paused == 120
          and shown == expected and first == 120 and resumed == 120
          and steps == [120 + 3 * (i + 1) for i in range(10)]
          and tail == [235, 238, 239, 239, 239] and toggle_end == '播放'
          and change_frame == 150 and change_toggle == '播放' and change_same
          and live_ok and pause_ok and resume_ok)
    detail = ('拖动到第 120 帧：时间轴值 %d、读数 %d、按钮「%s」、再过 500 ms 读数 %d、画布与按帧渲染的第 120 帧像素一致：%s；'
              '点播放后首帧 %d，每 100 ms 推进一次得到 %s；'
              '从第 232 帧播放 4×100 ms 得到 %s、按钮「%s」；'
              '只派发 change 事件把时间轴设到 150：读数 %d、按钮「%s」、画布与按帧渲染的第 150 帧像素一致：%s；'
              '真实时钟下自动播放：按钮全程「暂停」：%s、帧号单调不减且不回零：%s、帧号随页面时间前进（不超前，落后不超过 %d 帧）：%s；'
              '点暂停并等状态稳定后，过 400 ms 帧号不变：%s；'
              '真实鼠标拖到第 120 帧并等状态稳定后点播放，从第 120 帧继续（不回到第 0 帧）：%s') % (
        dragged, frame_dragged, toggle_dragged, frame_paused, '是' if shown == expected else '否',
        resumed, steps, tail, toggle_end,
        change_frame, change_toggle, '是' if change_same else '否',
        '是' if live_playing else '否', '是' if live_monotonic else '否', LIVE_LAG_MAX, '是' if live_ok else '否',
        '是' if pause_ok else '否', '是' if resume_ok else '否')
    return ok, detail


def check_f2(env):
    stage = env.stage
    solid_bg = bytes((BG[0], BG[1], BG[2], 255)) * (CANVAS_W * CANVAS_H)
    solid_black = bytes((0, 0, 0, 255)) * (CANVAS_W * CANVAS_H)
    frame0 = stage.pixels(0)
    frame239 = stage.pixels(239)
    direct = stage.pixels(90)
    stage.render(239)
    after = stage.pixels(90)
    high = stage.render(9999)
    low = stage.render(-5)
    ok = (frame0 == solid_bg and frame239 == solid_black and direct == after and high == 239 and low == 0)
    detail = '第 0 帧全为 #101418：%s；第 239 帧全为 #000000：%s；先渲染 239 再渲染 90 与直接渲染 90 像素一致：%s；renderFrame(9999)=%s、renderFrame(-5)=%s' % (
        '是' if frame0 == solid_bg else '否', '是' if frame239 == solid_black else '否',
        '是' if direct == after else '否', high, low)
    return ok, detail


def check_f3(env):
    measured = []
    for frame in SHOT_SAMPLES:
        data = env.pixels(frame)
        pix = as_pixels(data)
        bg = pix[2 * CANVAS_W + 2]
        title = band_count(pix, TITLE_BAND, bg) >= NON_EMPTY_MIN
        cards = len(card_boxes(data)[0])
        bar = band_count(pix, BAR_BAND, bg) >= NON_EMPTY_MIN
        cta = band_count(pix, CTA_BAND, bg) >= NON_EMPTY_MIN
        measured.append((title, cards, bar, cta))
    ok = measured == SHOT_EXPECTED
    detail = '第 %s 帧（%s 秒）的「标题/卡片块数/价格条/号召」依次是 %s' % (
        '/'.join(str(frame) for frame in SHOT_SAMPLES),
        '/'.join('%.1f' % (frame / FPS) for frame in SHOT_SAMPLES),
        '、'.join('%d/%d/%d/%d' % tuple(int(value) for value in row) for row in measured))
    return ok, detail


def decode_frame(exe, index):
    """解出 MP4 的第 index 帧（rgb24，1280×720×3 字节）。

    只用 `-vf select` 加 `-frames:v 1`：不带 `-fps_mode`（ffmpeg 5.1 才有，旧版自带的
    ffmpeg 不认这个参数会直接报错、解出 0 字节），也不带 `-vsync`（新版已弃用）。
    """
    proc = subprocess.run(
        [exe, '-v', 'error', '-i', str(MP4), '-vf', 'select=eq(n\\,%d)' % index,
         '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
        capture_output=True)
    return proc.stdout


def region_diff(page, mp4, x0, y0, x1, y1):
    """无文字区域内逐像素比较网页帧（RGBA）与 MP4 帧（rgb24）。

    返回（像素值个数, 差值之和, 最大差值, 差值超过 16 的个数）。
    """
    count = 0
    total = 0
    worst = 0
    over = 0
    for y in range(y0, y1):
        row = y * ROW_BYTES
        mrow = y * CANVAS_W * 3
        for x in range(x0, x1):
            p = row + x * 4
            m = mrow + x * 3
            for c in range(3):
                d = abs(page[p + c] - mp4[m + c])
                count += 1
                total += d
                if d > worst:
                    worst = d
                if d > 16:
                    over += 1
    return count, total, worst, over


def check_f4(env):
    if imageio_ffmpeg is None:
        return False, '没有安装 imageio-ffmpeg，无法判定 MP4'
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    info = subprocess.run([exe, '-hide_banner', '-nostats', '-i', str(MP4)],
                          capture_output=True, text=True, encoding='utf-8', errors='replace').stderr
    duration = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', info)
    seconds = int(duration.group(1)) * 3600 + int(duration.group(2)) * 60 + float(duration.group(3)) if duration else -1.0
    video = re.search(r'Stream #0:\d+.*?: Video:.*', info)
    size = re.search(r'(\d{2,5})x(\d{2,5})', video.group(0)) if video else None
    fps = re.search(r'(\d+(?:\.\d+)?) fps', video.group(0)) if video else None
    audio = len(re.findall(r'Stream #0:\d+.*?: Audio:', info))
    counted = subprocess.run([exe, '-hide_banner', '-nostats', '-progress', 'pipe:1', '-i', str(MP4),
                              '-map', '0:v:0', '-f', 'null', '-'],
                             capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    frames = re.findall(r'frame=(\d+)', counted)
    frame_count = int(frames[-1]) if frames else -1

    expected_bytes = CANVAS_W * CANVAS_H * 3
    frame_worst = []
    frame_over = []
    worst_mean = (0.0, '', -1)
    for frame in SPOT_FRAMES:
        page = env.pixels(frame)
        mp4 = decode_frame(exe, frame)
        if len(mp4) != expected_bytes:
            return False, '解出的第 %d 帧大小不对：%d 字节（应为 %d）' % (frame, len(mp4), expected_bytes)
        worst = 0
        over = 0
        for name, x0, y0, x1, y1 in TEXT_FREE_REGIONS:
            count, total, region_worst, region_over = region_diff(page, mp4, x0, y0, x1, y1)
            mean = total / count
            worst = max(worst, region_worst)
            over += region_over
            if mean > worst_mean[0]:
                worst_mean = (mean, name, frame)
        frame_worst.append(worst)
        frame_over.append(over)
    page239 = env.pixels(239)
    mp4_239 = decode_frame(exe, 239)
    if len(mp4_239) != expected_bytes:
        return False, '解出的第 239 帧大小不对：%d 字节（应为 %d）' % (len(mp4_239), expected_bytes)
    last_diff = 0
    for channel in range(3):
        last_diff = max(last_diff, max(abs(a - b) for a, b in zip(mp4_239[channel::3], page239[channel::4])))

    ok = (abs(seconds - DURATION) <= 0.01 and size is not None and size.groups() == (str(CANVAS_W), str(CANVAS_H))
          and frame_count == TOTAL_FRAMES and fps is not None and float(fps.group(1)) == FPS and audio == 0
          and worst_mean[0] <= REGION_MEAN_MAX
          and all(value <= REGION_OVER16_MAX for value in frame_over)
          and all(value <= REGION_DIFF_MAX for value in frame_worst)
          and last_diff <= MP4_LAST_DIFF_MAX)
    detail = ('时长 %.2f 秒、分辨率 %s、帧数 %d、帧率 %s、音频流 %d 条；'
              '第 %s 帧的 %d 个无文字区域（每帧 %d 个像素值）与网页同帧逐像素比较：'
              '区域平均绝对误差最大 %.2f（%s，第 %d 帧，阈值 %.1f）、差值超过 16 的像素值每帧 %s 个（阈值 %d）、单通道最大差值 %s（阈值 %d）；'
              '第 239 帧最大误差 %d（阈值 %d）') % (
        seconds, size.group(0) if size else '?', frame_count, fps.group(1) if fps else '?', audio,
        '/'.join(str(frame) for frame in SPOT_FRAMES), len(TEXT_FREE_REGIONS), VALUES_PER_FRAME,
        worst_mean[0], worst_mean[1], worst_mean[2], REGION_MEAN_MAX, frame_over, REGION_OVER16_MAX,
        frame_worst, REGION_DIFF_MAX, last_diff, MP4_LAST_DIFF_MAX)
    return ok, detail


# ---------- 定量判据 ----------
def check_q1(env):
    stage = env.stage
    parts = []
    ok = True
    for frame in (45, 135, 200):
        stage.render((frame + 60) % TOTAL_FRAMES)
        first = sha256_hex(stage.pixels(frame))
        stage.render((frame + 150) % TOTAL_FRAMES)
        stage.render((frame + 90) % TOTAL_FRAMES)
        second = sha256_hex(stage.pixels(frame))
        fresh = Stage(env.browser.get(), INDEX.as_uri())
        again = sha256_hex(fresh.pixels(frame))
        fresh.close()
        ok = ok and first == second == again
        parts.append('第 %d 帧 %s / %s / %s' % (frame, first[:16], second[:16], again[:16]))
    return ok, '三次渲染（同一页签两次、新页签一次）的 sha256 前 16 位：' + '；'.join(parts)


def check_q2(env):
    boxes, _, _ = card_boxes(env.pixels(135))
    if len(boxes) != 3:
        return False, '第 135 帧卖点区里量到 %d 块（应为 3 块）' % len(boxes)
    widths = [box[2] - box[0] + 1 for box in boxes]
    heights = [box[3] - box[1] + 1 for box in boxes]
    gaps = [b[0] - a[2] - 1 for a, b in zip(boxes, boxes[1:])]
    ok = (all(abs(value - CARD_W) <= SLIDE_PX_TOL for value in widths)
          and all(abs(value - CARD_H) <= SLIDE_PX_TOL for value in heights)
          and all(abs(value - CARD_GAP) <= SLIDE_PX_TOL for value in gaps))
    detail = '第 135 帧：卡片宽 %s、高 %s、间距 %s px（期望 360 / 120 / 24，误差不超过 %d px）' % (
        widths, heights, gaps, SLIDE_PX_TOL)
    return ok, detail


def check_q3(env):
    stage = env.stage
    # 标题淡入：按像素折算的淡入程度
    final_data = stage.pixels(30)
    final_pix = as_pixels(final_data)
    final = green_excess(final_data, final_pix, TITLE_BAND, final_pix[2 * CANVAS_W + 2])
    alphas = []
    alpha_errors = []
    for frame in TITLE_FADE_FRAMES:
        data = stage.pixels(frame)
        pix = as_pixels(data)
        measured = green_excess(data, pix, TITLE_BAND, pix[2 * CANVAS_W + 2]) / final if final else 0.0
        expected = ease_out_cubic(frame / (TITLE_FADE_SECONDS * FPS))
        alphas.append(measured)
        alpha_errors.append(abs(measured - expected))
    title_ok = final > 0 and max(alpha_errors) <= TITLE_ALPHA_TOL

    # 卡片滑入：逐帧量左缘
    enters = [float(row['入场秒']) for row in read_csv_rows(POINT_CSV)]
    card_parts = []
    cards_ok = len(enters) == 3
    for index, enter in enumerate(enters):
        first_frame = int(round(enter * FPS))
        before = len(card_boxes(stage.pixels(first_frame))[0])
        errors = []
        first_visible = None
        last_visible = None
        for frame in range(first_frame, first_frame + int(round(SLIDE_SECONDS * FPS)) + 1):
            p = (frame / FPS - enter) / SLIDE_SECONDS
            expected_x = card_x_final(index) + (CANVAS_W - card_x_final(index)) * (1 - ease_out_cubic(p))
            if expected_x >= CANVAS_W - 1:
                continue
            data = stage.pixels(frame)
            pix = as_pixels(data)
            runs = column_runs(pix, CARD_BAND, pix[2 * CANVAS_W + 2])
            measured_x = runs[-1][0] if runs else -1
            if first_visible is None:
                first_visible = measured_x
            last_visible = measured_x
            errors.append(abs(measured_x - expected_x))
        good = (before == index and first_visible is not None and first_visible >= ENTER_FROM_X_MIN
                and max(errors) <= SLIDE_PX_TOL and abs(last_visible - card_x_final(index)) <= SLIDE_PX_TOL)
        cards_ok = cards_ok and good
        card_parts.append('卡片 %d：入场前 %d 块、首次可见左缘 x=%s、落位 x=%s、最大误差 %.2f px' % (
            index + 1, before, first_visible, last_visible, max(errors) if errors else -1.0))

    ok = title_ok and cards_ok
    detail = '标题淡入程度（第 %s 帧）%s，最大误差 %.3f（阈值 %.2f）；%s' % (
        '/'.join(str(frame) for frame in TITLE_FADE_FRAMES),
        ' / '.join('%.3f' % value for value in alphas), max(alpha_errors), TITLE_ALPHA_TOL, '；'.join(card_parts))
    return ok, detail


CHECKS = {
    'S1': check_s1, 'S2': check_s2, 'S3': check_s3, 'S4': check_s4, 'S5': check_s5,
    'S6': check_s6, 'S7': check_s7, 'S8': check_s8, 'S9': check_s9,
    'V1': check_v1, 'V2': check_v2, 'V3': check_v3,
    'F1': check_f1, 'F2': check_f2, 'F3': check_f3, 'F4': check_f4,
    'Q1': check_q1, 'Q2': check_q2, 'Q3': check_q3,
}


def main():
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    env = Env()
    results = {}
    for cid, _, _ in STRUCTURAL + CRITERIA:
        try:
            ok, detail = CHECKS[cid](env)
        except Exception as exc:  # 断言本身出错也算不通过
            ok, detail = False, '断言执行出错：%s: %s' % (type(exc).__name__, exc)
        results[cid] = (bool(ok), detail)
    env.close()

    print('04-rubric/check.py · 斟隙便携手冲杯 8 秒产品介绍动画')
    for cid, group, title in STRUCTURAL + CRITERIA:
        ok, detail = results[cid]
        print('[%s] %s %s·%s | %s' % ('PASS' if ok else 'FAIL', cid, group, title, detail))
    passed = sum(1 for ok, _ in results.values() if ok)
    total = len(results)
    print('合计 %d 项断言：%d PASS，%d FAIL' % (total, passed, total - passed))
    return 0 if passed == total else 1


if __name__ == '__main__':
    sys.exit(main())
