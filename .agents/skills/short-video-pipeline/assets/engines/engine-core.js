/**
 * Shared deterministic core for v2_human_first lightweight engines.
 * Pure frame(t) math, font/image readiness, one-sided platform UI avoidance,
 * and FaceMesh-aware safe anchor placement (NO 540px bilateral symmetric cage).
 */
(function (global) {
  'use strict';

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function invLerp(a, b, v) {
    if (Math.abs(b - a) < 1e-6) return 0;
    return clamp((v - a) / (b - a), 0, 1);
  }

  function easeOutCubic(x) {
    const t = clamp(x, 0, 1);
    return 1 - Math.pow(1 - t, 3);
  }

  function easeOutExpo(x) {
    const t = clamp(x, 0, 1);
    return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
  }

  function easeOutBack(x, s) {
    const c1 = s === undefined ? 1.55 : s;
    const c3 = c1 + 1;
    const t = clamp(x, 0, 1);
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  }

  function easeInOutCubic(x) {
    const t = clamp(x, 0, 1);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function hash2(n) {
    const x = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
    return x - Math.floor(x);
  }

  function stepFps(t, fps) {
    const f = fps || 24;
    return Math.floor(Math.max(0, t) * f) / f;
  }

  /**
   * Parse JSON config from window.ENGINE_CONFIG or ?cfg=<urlEncodedJson>
   */
  function readConfig(defaults) {
    let cfg = Object.assign({}, defaults || {});
    try {
      const qs = new URLSearchParams(global.location.search || '');
      const raw = qs.get('cfg');
      if (raw) {
        cfg = Object.assign(cfg, JSON.parse(raw));
      }
    } catch (_) {}
    if (global.ENGINE_CONFIG && typeof global.ENGINE_CONFIG === 'object') {
      cfg = Object.assign(cfg, global.ENGINE_CONFIG);
    }
    return cfg;
  }

  /**
   * Compute full-bleed cover text vertical band respecting crown_top_px,
   * Face No-Fly Zone, Douyin 3:4 profile crop (y=240..1680 on 1920),
   * and platform bottom caption bar.
   */
  function resolveCoverBand(opts) {
    const W = opts.width || 1080;
    const H = opts.height || 1920;
    const crownTop = typeof opts.crownTopPx === 'number' ? opts.crownTopPx : Math.round(H * 0.22);
    const chinBottom = typeof opts.chinBottomPx === 'number' ? opts.chinBottomPx : Math.round(H * 0.645);
    const isDouyin916 = H / W > 1.55;
    const upperThreshold = isDouyin916 ? 560 : Math.round(H * 0.34);

    if (opts.forceZone === 'upper' || (opts.forceZone !== 'lower' && crownTop >= upperThreshold)) {
      const top = isDouyin916 ? Math.max(255, Math.round((crownTop - 250) * 0.55 + 140)) : Math.round(H * 0.08);
      return {
        zone: 'upper',
        topPx: Math.min(top, Math.max(120, crownTop - 250)),
        maxWidthPx: Math.round(W * 0.88),
      };
    }

    // Lower-third safe band: cleanly below chin/mouth, inside Douyin 3:4 profile crop (y=240..1680)
    const minLowerTop = Math.max(Math.round(chinBottom + H * 0.028), Math.round(H * 0.665));
    const maxLowerTop = isDouyin916 ? 1335 : Math.round(H * 0.72);
    return {
      zone: 'lower',
      topPx: clamp(minLowerTop, Math.round(H * 0.62), maxLowerTop),
      maxWidthPx: isDouyin916 ? 968 : Math.round(W * 0.88),
    };
  }

  /**
   * Envelope opacity/slide for transient overlay [start, end]
   */
  function windowEnvelope(t, start, end, enterDur, exitDur) {
    const eIn = enterDur || 0.24;
    const eOut = exitDur || 0.20;
    if (t < start || t > end) return { active: false, alpha: 0, enter: 0, exit: 1 };
    const enter = easeOutExpo(invLerp(start, start + eIn, t));
    const exit = easeInOutCubic(invLerp(end - eOut, end, t));
    return {
      active: true,
      enter: enter,
      exit: exit,
      alpha: clamp(enter * (1 - exit), 0, 1),
    };
  }

  async function waitAssetsReady() {
    if (global.document && global.document.fonts && global.document.fonts.ready) {
      await global.document.fonts.ready;
    }
    const imgs = Array.from((global.document && global.document.images) || []);
    await Promise.all(
      imgs.map(function (img) {
        if (img.complete) return img.decode ? img.decode().catch(function () {}) : Promise.resolve();
        return new Promise(function (resolve) {
          img.addEventListener('load', function () {
            if (img.decode) img.decode().catch(function () {}).finally(resolve);
            else resolve();
          }, { once: true });
          img.addEventListener('error', resolve, { once: true });
        });
      })
    );
  }

  global.SVPEngine = {
    clamp: clamp,
    lerp: lerp,
    invLerp: invLerp,
    easeOutCubic: easeOutCubic,
    easeOutExpo: easeOutExpo,
    easeOutBack: easeOutBack,
    easeInOutCubic: easeInOutCubic,
    hash2: hash2,
    stepFps: stepFps,
    readConfig: readConfig,
    resolveCoverBand: resolveCoverBand,
    windowEnvelope: windowEnvelope,
    waitAssetsReady: waitAssetsReady,
  };
})(window);
