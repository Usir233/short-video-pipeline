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
   * Compute full-bleed cover text vertical band respecting crownTopPx, chinBottomPx,
   * actual rendered boxHeightPx, Face No-Fly Zone, Douyin 3:4 profile crop (y=240..1660 on 1920),
   * and platform bottom edge.
   */
  function resolveCoverBand(opts) {
    const W = opts.width || 1080;
    const H = opts.height || 1920;
    const boxH = typeof opts.boxHeightPx === 'number' && opts.boxHeightPx > 40 ? opts.boxHeightPx : 260;
    const crownTop = typeof opts.crownTopPx === 'number' ? opts.crownTopPx : Math.round(H * 0.22);
    const chinBottom = typeof opts.chinBottomPx === 'number' ? opts.chinBottomPx : Math.round(H * 0.56);
    const isDouyin916 = H / W > 1.55;
    const safeTop = isDouyin916 ? 250 : Math.round(H * 0.05);
    const safeBottom = isDouyin916 ? 1650 : Math.round(H * 0.965);
    const upperThreshold = isDouyin916 ? 560 : Math.round(H * 0.34);

    const wantsUpper = opts.forceZone === 'upper' || (opts.forceZone !== 'lower' && crownTop >= upperThreshold);
    if (wantsUpper) {
      const maxUpperTop = crownTop - boxH - 24;
      if (maxUpperTop >= safeTop) {
        const idealUpper = Math.round(safeTop + (maxUpperTop - safeTop) * 0.52);
        return {
          zone: 'upper',
          topPx: clamp(idealUpper, safeTop, maxUpperTop),
          maxWidthPx: Math.round(W * 0.88),
        };
      }
    }

    // Lower safe band cleanly below uncropped 16:9 photo edge (or portrait chin), strictly inside Douyin 3:4 profile crop
    const minLowerTop = Math.round(chinBottom + H * 0.060);
    const maxLowerTop = Math.max(safeTop, safeBottom - boxH);
    return {
      zone: 'lower',
      topPx: clamp(minLowerTop, Math.round(H * 0.57), maxLowerTop),
      maxWidthPx: isDouyin916 ? 968 : Math.round(W * 0.88),
    };
  }

  /**
   * Auto-frame cover portrait: landscape sources (aspect > 1.25, e.g. 16:9) strictly use
   * zero-crop scale-only (object-fit: contain at full width) over same-source blurred backdrop
   * + dark scrim so faces never over-magnify; native portrait sources stay 100% edge-to-edge full-bleed.
   */
  async function applyFullBleedPortrait(bgEl, photoEl, opts) {
    const cfg = opts || {};
    const W = cfg.width || global.innerWidth || 1080;
    const H = cfg.height || global.innerHeight || 1920;
    const objPos = cfg.objectPosition || '50% 42%';
    if (cfg.image) {
      if (photoEl) photoEl.src = cfg.image;
      if (bgEl) bgEl.src = cfg.image;
    }
    await waitAssetsReady();
    const nw = (photoEl && photoEl.naturalWidth) || 0;
    const nh = (photoEl && photoEl.naturalHeight) || 0;
    const aspect = nw > 0 && nh > 0 ? nw / nh : 0.75;
    const useUncroppedLandscape = cfg.cropMode !== 'raw_cover' && aspect > 1.25;

    if (useUncroppedLandscape && photoEl) {
      const scrimEl = global.document ? global.document.getElementById('scrim') : null;
      const titleEls = global.document ? global.document.querySelectorAll('[data-qc-cover-title="true"]') : [];

      if (bgEl) {
        bgEl.style.display = 'block';
        bgEl.style.zIndex = '0';
        bgEl.style.objectFit = 'cover';
        bgEl.style.objectPosition = '50% 42%';
        bgEl.style.filter = 'blur(42px) brightness(0.40) saturate(0.88)';
      }
      if (scrimEl) {
        scrimEl.style.zIndex = '1';
      }
      for (let i = 0; i < titleEls.length; i++) {
        titleEls[i].style.zIndex = '3';
      }

      const isDouyin916 = H / W > 1.55;
      const bandTop = isDouyin916 ? 440 : (H >= 1550 ? 235 : 185);
      const bandH = Math.round(W / aspect);

      photoEl.style.zIndex = '2';
      photoEl.style.left = '0px';
      photoEl.style.top = bandTop + 'px';
      photoEl.style.width = W + 'px';
      photoEl.style.height = bandH + 'px';
      photoEl.style.objectFit = 'contain';
      photoEl.style.objectPosition = '50% 50%';
      photoEl.style.background = '#0d1016';
      photoEl.style.borderTop = '1px solid rgba(255, 255, 255, 0.16)';
      photoEl.style.borderBottom = '1px solid rgba(255, 255, 255, 0.16)';
      photoEl.style.boxShadow = '0 24px 56px rgba(0, 0, 0, 0.62)';
      photoEl.style.webkitMaskImage = 'none';
      photoEl.style.maskImage = 'none';
      return { framedMode: 'landscape_uncropped_scale_only', estimatedChinPx: bandTop + bandH };
    }

    if (bgEl) bgEl.style.display = 'none';
    if (photoEl) {
      photoEl.style.left = '0px';
      photoEl.style.top = '0px';
      photoEl.style.width = '100%';
      photoEl.style.height = '100%';
      photoEl.style.objectFit = 'cover';
      photoEl.style.objectPosition = objPos;
      photoEl.style.webkitMaskImage = 'none';
      photoEl.style.maskImage = 'none';
    }
    return { framedMode: 'full_bleed_portrait', estimatedChinPx: Math.round(H * 0.66) };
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
    applyFullBleedPortrait: applyFullBleedPortrait,
    windowEnvelope: windowEnvelope,
    waitAssetsReady: waitAssetsReady,
  };
})(window);
