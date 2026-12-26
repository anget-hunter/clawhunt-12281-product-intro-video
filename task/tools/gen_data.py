#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 02-inputs/时间轴.csv 与 02-inputs/卖点.csv 转成网页读取的 src/timeline-data.js。

用法（仓库内任意位置）：python tools/gen_data.py

输出只取决于两份 CSV 的内容：同样的 CSV 重跑，产物逐字节一致。
"""
import csv
import json
from pathlib import Path

FPS = 30
EASINGS = ('easeOutCubic',)

TASK_DIR = Path(__file__).resolve().parents[1]
SHOT_CSV = TASK_DIR / '02-inputs' / '时间轴.csv'
POINT_CSV = TASK_DIR / '02-inputs' / '卖点.csv'
OUT_JS = TASK_DIR / '03-reference' / 'src' / 'timeline-data.js'

HEADER = (
    '// 本文件由 tools/gen_data.py 根据 02-inputs/时间轴.csv 与 02-inputs/卖点.csv 生成，请勿手改。\n'
    '// 重新生成：python tools/gen_data.py\n'
)


def read_rows(path):
    with path.open('r', encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


def build_data():
    shots = []
    for row in read_rows(SHOT_CSV):
        shot = {
            'id': int(row['镜头']),
            'name': row['名称'].strip(),
            'start': float(row['起始秒']),
            'end': float(row['结束秒']),
            'easing': row['缓动'].strip(),
        }
        if shot['easing'] not in EASINGS:
            raise ValueError('未知缓动：%s' % shot['easing'])
        if shots and abs(shot['start'] - shots[-1]['end']) > 1e-9:
            raise ValueError('镜头 %d 的起始秒与上一段不衔接' % shot['id'])
        if shot['end'] <= shot['start']:
            raise ValueError('镜头 %d 的结束秒不大于起始秒' % shot['id'])
        shots.append(shot)
    if not shots or abs(shots[0]['start']) > 1e-9:
        raise ValueError('时间轴必须从 0 秒开始')

    points = []
    for row in read_rows(POINT_CSV):
        points.append({
            'id': int(row['序号']),
            'title': row['卖点标题'].strip(),
            'detail': row['说明'].strip(),
            'enter': float(row['入场秒']),
        })
    if not points:
        raise ValueError('卖点表为空')

    duration = shots[-1]['end']
    return {
        'fps': FPS,
        'duration': duration,
        'totalFrames': int(round(duration * FPS)),
        'shots': shots,
        'points': points,
    }


def render_js(data):
    return HEADER + 'window.TIMELINE_DATA = ' + json.dumps(data, ensure_ascii=False, indent=2) + ';\n'


def main():
    text = render_js(build_data())
    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    OUT_JS.write_text(text, encoding='utf-8', newline='\n')
    print('已写入 %s（%d 字节）' % (OUT_JS.relative_to(TASK_DIR).as_posix(), len(text.encode('utf-8'))))


if __name__ == '__main__':
    main()
