/*
 * 斟隙便携手冲杯 · 8 秒产品介绍动画
 *
 * 画面全部由 Canvas 2D 逐帧绘制，只依赖帧号：同一帧号每次画出来的像素完全一样。
 * 时间轴与卖点来自 src/timeline-data.js（由 tools/gen_data.py 从两份 CSV 生成）。
 * 对外入口：window.renderFrame(n) —— 暂停播放并把画面定格在第 n 帧。
 */
(function () {
  'use strict';

  var DATA = window.TIMELINE_DATA;
  var W = 1280;
  var H = 720;
  var FPS = DATA.fps;
  var TOTAL = DATA.totalFrames;
  var LAST = TOTAL - 1;

  // ---- 版式常量 ----
  var COLOR = { bg: '#101418', accent: '#FF7A3D', text: '#F5F1EA' };
  var FONT_TITLE = 64;        // 标题字号
  var FONT_POINT = 36;        // 卖点标题字号
  var CARD_W = 360;
  var CARD_H = 120;
  var CARD_GAP = 24;
  var SLIDE_SECONDS = 0.4;    // 滑入 / 淡入时长

  // ---- 本单自定的取值 ----
  var FONT_STACK = '"Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC", sans-serif';
  var PANEL = '#1A222B';      // 卡片与价格条的面板色
  var EDGE = '#2C3743';       // 面板描边与分隔线
  var TITLE_FADE_SECONDS = 0.6;
  var FADE_OUT_START = 7.4;
  var FADE_OUT_END = 7.9;
  var CARD_Y = 260;
  var BAR = { x: 76, y: 436, w: 1128, h: 88 };
  var CTA = { headlineY: 606, rise: 14, pill: { w: 220, h: 52, y: 630 } };
  var COPY = {
    eyebrow: '新品介绍',
    title: '斟隙便携手冲杯',
    subtitle: '把一杯手冲，放进日程的缝隙',
    cta: '给今天的日程，留一杯的缝隙',
    ctaButton: '立即预约'
  };
  var SPECS = [
    { label: '容量', value: '350 ml' },
    { label: '净重', value: '420 g' },
    { label: '续航', value: '7 杯/充' },
    { label: '首发价', value: '¥399', price: true }
  ];

  var ROW_W = CARD_W * 3 + CARD_GAP * 2;
  var ROW_X = (W - ROW_W) / 2;
  var cards = DATA.points.map(function (point, index) {
    return {
      title: point.title,
      detail: point.detail,
      enter: point.enter,
      x: ROW_X + index * (CARD_W + CARD_GAP),
      y: CARD_Y
    };
  });

  function shot(id) {
    return DATA.shots[id - 1];
  }

  function font(weight, size) {
    return weight + ' ' + size + 'px ' + FONT_STACK;
  }

  function progress(t, start, seconds) {
    return Math.max(0, Math.min(1, (t - start) / seconds));
  }

  function easeOutCubic(p) {
    var q = 1 - p;
    return 1 - q * q * q;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawTitleBlock(ctx, t) {
    var alpha = easeOutCubic(progress(t, shot(1).start, TITLE_FADE_SECONDS));
    if (alpha <= 0) return;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    ctx.globalAlpha = alpha;
    ctx.fillStyle = COLOR.accent;
    ctx.font = font(600, 18);
    ctx.fillText(COPY.eyebrow, W / 2, 64);
    ctx.fillStyle = COLOR.text;
    ctx.font = font(700, FONT_TITLE);
    ctx.fillText(COPY.title, W / 2, 136);
    ctx.globalAlpha = alpha * 0.8;
    ctx.font = font(400, 24);
    ctx.fillText(COPY.subtitle, W / 2, 188);
    ctx.globalAlpha = alpha;
    ctx.fillStyle = COLOR.accent;
    roundRectPath(ctx, W / 2 - 36, 212, 72, 4, 2);
    ctx.fill();
    ctx.restore();
  }

  function drawCard(ctx, card, index, t) {
    var p = progress(t, card.enter, SLIDE_SECONDS);
    if (p <= 0) return;
    var x = card.x + (W - card.x) * (1 - easeOutCubic(p));   // 左缘从画布右缘滑到落位
    var y = card.y;
    ctx.save();
    roundRectPath(ctx, x, y, CARD_W, CARD_H, 16);
    ctx.fillStyle = PANEL;
    ctx.fill();
    roundRectPath(ctx, x + 0.5, y + 0.5, CARD_W - 1, CARD_H - 1, 15.5);
    ctx.strokeStyle = EDGE;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'right';
    ctx.fillStyle = COLOR.accent;
    ctx.font = font(700, 16);
    ctx.fillText('0' + (index + 1), x + CARD_W - 28, y + 36);
    ctx.textAlign = 'left';
    ctx.fillStyle = COLOR.text;
    ctx.font = font(700, FONT_POINT);
    ctx.fillText(card.title, x + 28, y + 70);
    ctx.globalAlpha = 0.72;
    ctx.font = font(400, 18);
    ctx.fillText(card.detail, x + 28, y + 100);
    ctx.restore();
  }

  function drawSpecBar(ctx, t) {
    var p = progress(t, shot(3).start, SLIDE_SECONDS);
    if (p <= 0) return;
    var x = BAR.x + (W - BAR.x) * (1 - easeOutCubic(p));
    var y = BAR.y;
    var cell = BAR.w / SPECS.length;
    ctx.save();
    roundRectPath(ctx, x, y, BAR.w, BAR.h, 14);
    ctx.fillStyle = PANEL;
    ctx.fill();
    ctx.save();
    roundRectPath(ctx, x, y, BAR.w, BAR.h, 14);
    ctx.clip();
    ctx.globalAlpha = 0.14;
    ctx.fillStyle = COLOR.accent;
    ctx.fillRect(x + BAR.w - cell, y, cell, BAR.h);   // 末格是价格，铺一层强调色
    ctx.restore();
    roundRectPath(ctx, x + 0.5, y + 0.5, BAR.w - 1, BAR.h - 1, 13.5);
    ctx.strokeStyle = EDGE;
    ctx.lineWidth = 1;
    ctx.stroke();
    for (var i = 1; i < SPECS.length; i++) {
      var lineX = Math.round(x + cell * i) + 0.5;
      ctx.beginPath();
      ctx.moveTo(lineX, y + 20);
      ctx.lineTo(lineX, y + BAR.h - 20);
      ctx.stroke();
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    SPECS.forEach(function (spec, index) {
      var cx = x + cell * (index + 0.5);
      ctx.globalAlpha = 0.62;
      ctx.fillStyle = COLOR.text;
      ctx.font = font(400, 16);
      ctx.fillText(spec.label, cx, y + 34);
      ctx.globalAlpha = 1;
      ctx.fillStyle = spec.price ? COLOR.accent : COLOR.text;
      ctx.font = font(700, 28);
      ctx.fillText(spec.value, cx, y + 68);
    });
    ctx.restore();
  }

  function drawCta(ctx, t) {
    var p = progress(t, shot(4).start, SLIDE_SECONDS);
    if (p <= 0) return;
    var e = easeOutCubic(p);
    var dy = CTA.rise * (1 - e);
    var pill = CTA.pill;
    ctx.save();
    ctx.globalAlpha = e;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = COLOR.text;
    ctx.font = font(700, 32);
    ctx.fillText(COPY.cta, W / 2, CTA.headlineY + dy);
    roundRectPath(ctx, W / 2 - pill.w / 2, pill.y + dy, pill.w, pill.h, pill.h / 2);
    ctx.fillStyle = COLOR.accent;
    ctx.fill();
    ctx.fillStyle = COLOR.bg;
    ctx.font = font(700, 24);
    ctx.fillText(COPY.ctaButton, W / 2, pill.y + dy + 34);
    ctx.restore();
  }

  function drawFadeOut(ctx, t) {
    var p = progress(t, FADE_OUT_START, FADE_OUT_END - FADE_OUT_START);
    if (p <= 0) return;
    ctx.save();
    ctx.globalAlpha = p;
    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // ---- 逐帧绘制：只读帧号，不读任何上一帧留下的状态 ----
  var canvas = document.getElementById('stage');
  var ctx = canvas.getContext('2d');
  var toggle = document.getElementById('toggle');
  var seek = document.getElementById('seek');
  var readout = document.getElementById('readout');

  var currentFrame = 0;
  var playing = false;
  var ended = false;          // 播到第 239 帧自然停下（读数里显示「已播完」）
  var rafId = 0;
  var playBaseFrame = 0;
  var playBaseTime = 0;

  function clampFrame(n) {
    n = Math.round(Number(n));
    if (!isFinite(n)) return 0;
    return Math.max(0, Math.min(LAST, n));
  }

  function updateReadout(frame) {
    var t = frame / FPS;
    readout.textContent = '帧 ' + frame + ' / ' + LAST + ' · ' + t.toFixed(2) + ' s' + (ended ? ' · 已播完' : '');
  }

  function drawFrame(frame) {
    var t = frame / FPS;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    ctx.fillStyle = COLOR.bg;
    ctx.fillRect(0, 0, W, H);
    drawTitleBlock(ctx, t);
    for (var i = 0; i < cards.length; i++) {
      drawCard(ctx, cards[i], i, t);
    }
    drawSpecBar(ctx, t);
    drawCta(ctx, t);
    drawFadeOut(ctx, t);
    currentFrame = frame;
    seek.value = String(frame);
    updateReadout(frame);
  }

  // ---- 播放控制 ----
  function updateToggle() {
    toggle.textContent = playing ? '暂停' : '播放';
    toggle.setAttribute('aria-pressed', playing ? 'true' : 'false');
  }

  function tick() {
    if (!playing) return;
    var frame = playBaseFrame + Math.floor((performance.now() - playBaseTime) * FPS / 1000);
    if (frame >= LAST) {
      drawFrame(LAST);
      ended = true;
      playing = false;
      updateToggle();
      updateReadout(LAST);
      return;
    }
    drawFrame(frame);
    rafId = requestAnimationFrame(tick);
  }

  function play() {
    if (playing) return;
    ended = false;
    if (currentFrame >= LAST) drawFrame(0);
    playing = true;
    playBaseFrame = currentFrame;
    playBaseTime = performance.now();
    updateToggle();
    rafId = requestAnimationFrame(tick);
  }

  function pause() {
    if (!playing) return;
    playing = false;
    cancelAnimationFrame(rafId);
    updateToggle();
  }

  window.renderFrame = function (n) {
    ended = false;
    pause();
    drawFrame(clampFrame(n));
    return currentFrame;
  };

  toggle.addEventListener('click', function () {
    if (playing) pause(); else play();
  });
  seek.max = String(LAST);
  function onSeek() {
    ended = false;
    pause();
    drawFrame(clampFrame(seek.value));
  }
  seek.addEventListener('input', onSeek);     // 拖动过程中
  seek.addEventListener('change', onSeek);    // 拖完松手，或脚本只派发 change

  drawFrame(0);
  play();
})();
