/* Short-Video Pipeline Cinema Motion Core — Pure Deterministic f(t) Math & Canvas Primitives
 * Zero timers, zero CSS transitions, zero mutable frame history — 100% deterministic for OpenFilm parallel jump-frame rendering.
 */
(function (global) {
  "use strict";

  function clamp(v, a, b) {
    if (a === undefined) a = 0;
    if (b === undefined) b = 1;
    return v < a ? a : v > b ? b : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * clamp(t, 0, 1);
  }

  function invLerp(t, t0, t1) {
    if (t1 <= t0) return t >= t0 ? 1 : 0;
    return clamp((t - t0) / (t1 - t0), 0, 1);
  }

  function easeOutExpo(x) {
    const c = clamp(x, 0, 1);
    return c === 1 ? 1 : 1 - Math.pow(2, -10 * c);
  }

  function easeInExpo(x) {
    const c = clamp(x, 0, 1);
    return c === 0 ? 0 : Math.pow(2, 10 * c - 10);
  }

  function easeInOutCubic(x) {
    const c = clamp(x, 0, 1);
    return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
  }

  function easeInOutExpo(x) {
    const c = clamp(x, 0, 1);
    if (c === 0 || c === 1) return c;
    return c < 0.5 ? Math.pow(2, 20 * c - 10) / 2 : (2 - Math.pow(2, -20 * c + 10)) / 2;
  }

  function easeOutBack(x, overshoot) {
    const c = clamp(x, 0, 1);
    const s = overshoot === undefined ? 1.70158 : overshoot;
    const p = c - 1;
    return 1 + (s + 1) * p * p * p + s * p * p;
  }

  function hash(n) {
    const s = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
    return s - Math.floor(s);
  }

  function stepFps(t, fps) {
    return Math.floor(t * (fps || 12));
  }

  function spring(dt, omega, zeta) {
    if (dt <= 0) return 0;
    const w = omega === undefined ? 18.0 : omega;
    const z = zeta === undefined ? 0.62 : clamp(zeta, 0.25, 0.99);
    const wd = w * Math.sqrt(1 - z * z);
    const env = Math.exp(-z * w * dt);
    if (env < 0.0005) return 1;
    return 1 - env * (Math.cos(wd * dt) + (z / Math.sqrt(1 - z * z)) * Math.sin(wd * dt));
  }

  function impactShake(t, t0, dur, amp) {
    const dt = t - t0;
    const d = dur === undefined ? 0.16 : dur;
    const a = amp === undefined ? 6.0 : amp;
    if (dt < 0 || dt > d) return [0, 0];
    const decay = Math.pow(1 - dt / d, 2);
    return [
      Math.sin(dt * 95) * a * decay,
      Math.cos(dt * 78) * (a * 0.72) * decay,
    ];
  }

  function setStrokeDraw(el, totalLen, progress) {
    if (!el) return;
    const p = clamp(progress, 0, 1);
    el.style.strokeDasharray = String(totalLen);
    el.style.strokeDashoffset = (totalLen * (1 - p)).toFixed(2);
  }

  function beatPhases(t, cfg) {
    const tSubject = cfg.tSubject !== undefined ? cfg.tSubject : 0.0;
    const tQuestion = cfg.tQuestion !== undefined ? cfg.tQuestion : 0.58;
    const tAnswer = cfg.tAnswer !== undefined ? cfg.tAnswer : 1.28;
    const tOut = cfg.tOut !== undefined ? cfg.tOut : 2.15;
    const fadeOut = cfg.fadeOut !== undefined ? cfg.fadeOut : 0.18;
    return {
      pSubject: easeOutExpo(invLerp(t, tSubject, tSubject + 0.30)),
      sSubject: spring(t - tSubject, 20, 0.64),
      pQuestion: easeOutExpo(invLerp(t, tQuestion, tQuestion + 0.26)),
      sQuestion: spring(t - tQuestion, 22, 0.56),
      qActive: t >= tQuestion && t < tAnswer,
      pFlip: easeInOutCubic(invLerp(t, tAnswer - 0.06, tAnswer + 0.24)),
      pAnswer: easeOutExpo(invLerp(t, tAnswer, tAnswer + 0.32)),
      sAnswer: spring(t - tAnswer, 22, 0.58),
      pOut: clamp((tOut - t) / fadeOut, 0, 1),
    };
  }

  function loadImg(src) {
    return new Promise(function (res, rej) {
      const im = new Image();
      im.onload = function () { res(im); };
      im.onerror = rej;
      im.src = src;
    });
  }

  /**
   * Convert a native true-alpha Flow Nano Banana 3 PNG into a hand-torn white-border magazine sticker.
   */
  function buildPaperSticker(img, targetW, targetH, borderPx, borderColor) {
    const bw = borderPx === undefined ? 15 : borderPx;
    const pad = bw + 20;
    const off = document.createElement("canvas");
    off.width = targetW + pad * 2;
    off.height = targetH + pad * 2;
    const ox = off.getContext("2d");
    const sil = document.createElement("canvas");
    sil.width = targetW;
    sil.height = targetH;
    const sx = sil.getContext("2d");
    sx.drawImage(img, 0, 0, targetW, targetH);
    sx.globalCompositeOperation = "source-in";
    sx.fillStyle = borderColor || "#F4EDE0";
    sx.fillRect(0, 0, targetW, targetH);
    const steps = 32;
    for (let i = 0; i < steps; i++) {
      const ang = (i / steps) * Math.PI * 2;
      const r = bw * (0.86 + 0.28 * hash(i * 7.3));
      ox.drawImage(sil, pad + Math.cos(ang) * r, pad + Math.sin(ang) * r);
    }
    ox.drawImage(img, pad, pad, targetW, targetH);
    return off;
  }

  /**
   * Pre-bake a solid ink silhouette from an alpha PNG for suspense beats (zero spoiler).
   */
  function buildSilhouette(img, w, h, color) {
    const off = document.createElement("canvas");
    off.width = w;
    off.height = h;
    const ox = off.getContext("2d");
    ox.drawImage(img, 0, 0, w, h);
    ox.globalCompositeOperation = "source-in";
    ox.fillStyle = color || "#1C2730";
    ox.fillRect(0, 0, w, h);
    return off;
  }

  /**
   * Pre-bake archival warm-cream editorial paper texture tile (for 02-v2 Monocle 2.5D theater).
   */
  function buildEditorialPaperTile(bgColor) {
    const p = document.createElement("canvas");
    p.width = 256;
    p.height = 256;
    const px = p.getContext("2d");
    px.fillStyle = bgColor || "#F4EDE0";
    px.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1600; i++) {
      const x = hash(i * 11.3) * 256;
      const y = hash(i * 29.7) * 256;
      const dark = hash(i * 5.1) > 0.5;
      px.fillStyle = dark ? "rgba(130, 108, 82, 0.045)" : "rgba(255, 255, 255, 0.09)";
      px.fillRect(x, y, 2 + hash(i) * 2, 1.5);
    }
    px.fillStyle = "rgba(110, 96, 78, 0.11)";
    for (let gx = 16; gx < 256; gx += 32) {
      for (let gy = 16; gy < 256; gy += 32) {
        px.beginPath();
        px.arc(gx, gy, 1.2, 0, Math.PI * 2);
        px.fill();
      }
    }
    return p;
  }

  /**
   * Pre-bake ghost-free dark charcoal tactile paper texture tile (for 01-v1 & 03-v3 --of-cutout: 1 clean backdrops).
   */
  function buildDarkCharcoalPaperTile(bgColor) {
    const p = document.createElement("canvas");
    p.width = 256;
    p.height = 256;
    const px = p.getContext("2d");
    px.fillStyle = bgColor || "#121315";
    px.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1800; i++) {
      const x = hash(i * 13.1) * 256;
      const y = hash(i * 23.7) * 256;
      const warm = hash(i * 7.9) > 0.48;
      px.fillStyle = warm ? "rgba(232, 215, 178, 0.036)" : "rgba(0, 0, 0, 0.14)";
      px.fillRect(x, y, 1.5 + hash(i * 3.1) * 2.5, 1.4);
    }
    // Fine diagonal archival fibers
    px.strokeStyle = "rgba(244, 237, 224, 0.024)";
    px.lineWidth = 1;
    for (let j = 0; j < 28; j++) {
      const fx = hash(j * 41.3) * 256;
      const fy = hash(j * 19.7) * 256;
      px.beginPath();
      px.moveTo(fx, fy);
      px.lineTo(fx + (hash(j * 5.9) - 0.5) * 34, fy + (hash(j * 8.3) - 0.5) * 20);
      px.stroke();
    }
    return p;
  }

  function drawMaskingTape(ctx, x, y, w, h, angleRad, alpha) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angleRad);
    ctx.globalAlpha = alpha === undefined ? 0.84 : alpha;
    ctx.fillStyle = "#E8D7B2";
    ctx.beginPath();
    ctx.moveTo(-w / 2, -h / 2);
    ctx.lineTo(w / 2, -h / 2 + 2);
    ctx.lineTo(w / 2 - 5, 0);
    ctx.lineTo(w / 2, h / 2);
    ctx.lineTo(-w / 2 + 3, h / 2 - 2);
    ctx.lineTo(-w / 2 + 6, 0);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "rgba(130, 108, 72, 0.25)";
    ctx.lineWidth = 1.2;
    for (let i = -w / 2 + 12; i < w / 2 - 12; i += 14) {
      ctx.beginPath();
      ctx.moveTo(i, -h / 2 + 3);
      ctx.lineTo(i - 2, h / 2 - 3);
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawTornPaperBand(ctx, yTop, bandH, progress, color, seed) {
    if (progress <= 0.001) return;
    const col = color || "#F2E7D3";
    const sd = seed === undefined ? 1 : seed;
    ctx.save();
    ctx.beginPath();
    const xEnd = -40 + 1160 * progress;
    ctx.moveTo(-40, yTop);
    for (let x = -40; x <= xEnd; x += 24) ctx.lineTo(x, yTop + (hash(x * 0.13 + sd) - 0.5) * 16);
    for (let y = yTop; y <= yTop + bandH; y += 18) ctx.lineTo(xEnd + (hash(y * 0.19 + sd * 3) - 0.5) * 24, y);
    for (let x = xEnd; x >= -40; x -= 24) ctx.lineTo(x, yTop + bandH + (hash(x * 0.17 + sd * 5) - 0.5) * 16);
    ctx.closePath();
    ctx.shadowColor = "rgba(0,0,0,0.48)";
    ctx.shadowBlur = 24;
    ctx.shadowOffsetY = 10;
    ctx.fillStyle = col;
    ctx.fill();
    ctx.restore();
  }

  function drawBrushStroke(ctx, x0, y0, x1, y1, progress, color, width) {
    if (progress <= 0.01) return;
    const p = easeOutExpo(progress);
    const xe = x0 + (x1 - x0) * p;
    const ye = y0 + (y1 - y0) * p;
    ctx.save();
    ctx.strokeStyle = color || "#E6462E";
    ctx.lineWidth = width || 28;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.quadraticCurveTo((x0 + xe) * 0.5, (y0 + ye) * 0.5 - 9, xe, ye);
    ctx.stroke();
    ctx.restore();
  }

  function drawSparkle(ctx, cx, cy, r, rot, color) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rot);
    ctx.fillStyle = color || "#E8A424";
    ctx.beginPath();
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      const rad = i % 2 === 0 ? r : r * 0.24;
      if (i === 0) ctx.moveTo(Math.cos(a) * rad, Math.sin(a) * rad);
      else ctx.lineTo(Math.cos(a) * rad, Math.sin(a) * rad);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  global.SVPMotion = {
    clamp: clamp,
    lerp: lerp,
    invLerp: invLerp,
    inv: invLerp,
    easeOutExpo: easeOutExpo,
    easeInExpo: easeInExpo,
    easeInOutCubic: easeInOutCubic,
    easeInOutExpo: easeInOutExpo,
    easeOutBack: easeOutBack,
    hash: hash,
    stepFps: stepFps,
    spring: spring,
    impactShake: impactShake,
    setStrokeDraw: setStrokeDraw,
    beatPhases: beatPhases,
    loadImg: loadImg,
    buildPaperSticker: buildPaperSticker,
    buildSilhouette: buildSilhouette,
    buildEditorialPaperTile: buildEditorialPaperTile,
    buildDarkCharcoalPaperTile: buildDarkCharcoalPaperTile,
    drawMaskingTape: drawMaskingTape,
    drawTornPaperBand: drawTornPaperBand,
    drawBrushStroke: drawBrushStroke,
    drawSparkle: drawSparkle,
  };
})(typeof window !== "undefined" ? window : globalThis);
