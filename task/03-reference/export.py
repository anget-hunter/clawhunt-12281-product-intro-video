#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把网页动画逐帧导出成 MP4：out/product_intro.mp4。

用法（仓库内任意位置）：python 03-reference/export.py

做法：用 Playwright（无头 Chromium）打开 index.html，依次调用 window.renderFrame(0..239)，
对画布逐帧截图（PNG），通过管道交给 imageio-ffmpeg 自带的 ffmpeg 编码成 H.264 MP4。
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
INDEX = HERE / 'index.html'
OUT = HERE / 'out' / 'product_intro.mp4'
WIDTH, HEIGHT = 1280, 720

FFMPEG_ARGS = [
    '-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', '{fps}', '-c:v', 'png', '-i', 'pipe:0',
    '-an',
    '-vf', 'scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '14',
    '-r', '{fps}',
    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
    '-movflags', '+faststart',
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': WIDTH + 120, 'height': HEIGHT + 100}, device_scale_factor=1)
        page.goto(INDEX.as_uri())
        page.wait_for_function('typeof window.renderFrame === "function"')
        total = page.evaluate('window.TIMELINE_DATA.totalFrames')
        fps = page.evaluate('window.TIMELINE_DATA.fps')
        box = page.locator('#stage').bounding_box()
        if round(box['width']) != WIDTH or round(box['height']) != HEIGHT:
            sys.exit('画布尺寸不是 %d×%d：%r' % (WIDTH, HEIGHT, box))
        clip = {'x': box['x'], 'y': box['y'], 'width': WIDTH, 'height': HEIGHT}

        encoder = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe()] + [arg.format(fps=fps) for arg in FFMPEG_ARGS] + [str(OUT)],
            stdin=subprocess.PIPE,
        )
        for frame in range(total):
            page.evaluate('n => window.renderFrame(n)', frame)
            encoder.stdin.write(page.screenshot(clip=clip, type='png'))
            if (frame + 1) % 60 == 0:
                print('已截图 %d / %d 帧' % (frame + 1, total), flush=True)
        encoder.stdin.close()
        code = encoder.wait()
        browser.close()

    if code != 0:
        sys.exit('ffmpeg 编码失败，退出码 %d' % code)
    print('已导出 %s：%d 帧，%d fps，%d 字节' % (OUT.relative_to(HERE).as_posix(), total, fps, OUT.stat().st_size))


if __name__ == '__main__':
    main()
