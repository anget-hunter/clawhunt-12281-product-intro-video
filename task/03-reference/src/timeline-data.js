// 本文件由 tools/gen_data.py 根据 02-inputs/时间轴.csv 与 02-inputs/卖点.csv 生成，请勿手改。
// 重新生成：python tools/gen_data.py
window.TIMELINE_DATA = {
  "fps": 30,
  "duration": 8.0,
  "totalFrames": 240,
  "shots": [
    {
      "id": 1,
      "name": "标题",
      "start": 0.0,
      "end": 1.4,
      "easing": "easeOutCubic"
    },
    {
      "id": 2,
      "name": "卖点",
      "start": 1.4,
      "end": 4.0,
      "easing": "easeOutCubic"
    },
    {
      "id": 3,
      "name": "规格与价格条",
      "start": 4.0,
      "end": 6.2,
      "easing": "easeOutCubic"
    },
    {
      "id": 4,
      "name": "行动号召",
      "start": 6.2,
      "end": 8.0,
      "easing": "easeOutCubic"
    }
  ],
  "points": [
    {
      "id": 1,
      "title": "92℃ 恒温萃取",
      "detail": "底座把水温稳在萃取区间",
      "enter": 1.5
    },
    {
      "id": 2,
      "title": "快充续航",
      "detail": "充 30 分钟，够冲 7 杯",
      "enter": 2.0
    },
    {
      "id": 3,
      "title": "隐藏提环",
      "detail": "提环收进杯身，单指拎走",
      "enter": 2.5
    }
  ]
};
