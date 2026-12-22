/**
 * Shared 4-variant high-CTR portrait-cutout studio cover renderer for v2_human_first.
 *
 * Platform layouts (all dark high-contrast studio backdrops for razor-sharp glasses/hair edges,
 * with genuinely distinct visual topologies & lighting across Douyin / Xiaohongshu / Shipinhao):
 *   1. douyin_3x4 (1080x1440): Top dramatic skewed shock headline (hot red badge + white/accent punch + slash bar) + bottom-centered cutout portrait + diagonal studio beam
 *   2. douyin_4x3 (1440x1080): Classic 52/48 horizontal split — Left massive no-wrap skewed shock headline + Right large bottom-anchored cutout portrait
 *   3. xhs        (1242x1660): High-CTR XHS editorial note cover — Left accent rail + left-aligned vivid badge & fluorescent highlight-block bold sans + bottom-right rule-of-thirds cutout portrait + crisp lower-left punch note
 *   4. shipinhao  (1080x1440): Darkroom executive portrait poster — Upper-mid spotlight cutout portrait + smooth dark chest fade + lower-third bold serif ivory/gold warning headline & fine gold frame rules
 */
(function (global) {
  'use strict';

  const ENGINE_PALETTES = {
    'doc-lens': {
      bgTop: '#101B2E',
      bgMid: '#0A101C',
      bgBot: '#05080F',
      beam: 'rgba(245, 184, 46, 0.22)',
      beam2: 'rgba(56, 132, 244, 0.18)',
      accent: '#F5B82E',
      hot: '#E63B2E',
      xhsBadgeBg: '#F5B82E',
      xhsBadgeInk: '#0B1018',
      xhsHiBg: '#F5B82E',
      xhsHiInk: '#0B1018',
    },
    'ink-stroke': {
      bgTop: '#1E1A28',
      bgMid: '#12131B',
      bgBot: '#08090D',
      beam: 'rgba(255, 74, 54, 0.24)',
      beam2: 'rgba(255, 224, 51, 0.14)',
      accent: '#FFE033',
      hot: '#FF4433',
      xhsBadgeBg: '#FF4433',
      xhsBadgeInk: '#FFFFFF',
      xhsHiBg: '#FFE033',
      xhsHiInk: '#101216',
    },
    'split-ledger': {
      bgTop: '#291D15',
      bgMid: '#18120D',
      bgBot: '#0B0806',
      beam: 'rgba(230, 126, 69, 0.24)',
      beam2: 'rgba(245, 194, 107, 0.14)',
      accent: '#F5C26B',
      hot: '#E0622C',
      xhsBadgeBg: '#E67E45',
      xhsBadgeInk: '#FFFFFF',
      xhsHiBg: '#F5C26B',
      xhsHiInk: '#16110D',
    },
    'freeze-clash': {
      bgTop: '#0E2136',
      bgMid: '#081220',
      bgBot: '#04080F',
      beam: 'rgba(56, 189, 248, 0.24)',
      beam2: 'rgba(255, 77, 58, 0.18)',
      accent: '#38BDF8',
      hot: '#FF4D3A',
      xhsBadgeBg: '#FF4D3A',
      xhsBadgeInk: '#FFFFFF',
      xhsHiBg: '#38BDF8',
      xhsHiInk: '#07101B',
    },
    'film-halation': {
      bgTop: '#211A12',
      bgMid: '#120F0A',
      bgBot: '#070604',
      beam: 'rgba(232, 190, 112, 0.22)',
      beam2: 'rgba(180, 112, 52, 0.16)',
      accent: '#E8C47A',
      hot: '#D94F34',
      xhsBadgeBg: '#E8C47A',
      xhsBadgeInk: '#0E0B07',
      xhsHiBg: '#E8C47A',
      xhsHiInk: '#0E0B07',
    },
  };

  function escHtml(s) {
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function highlightSpan(text, keyword, cls) {
    const raw = String(text || '');
    const kw = String(keyword || '').trim();
    if (!kw || raw.indexOf(kw) === -1) return escHtml(raw);
    const idx = raw.indexOf(kw);
    return (
      escHtml(raw.slice(0, idx)) +
      '<span class="' + cls + '">' + escHtml(kw) + '</span>' +
      escHtml(raw.slice(idx + kw.length))
    );
  }

  function fitFontSize(lines, maxWidthPx, maxPx, minPx, charFactor) {
    let maxWeight = 4;
    for (let i = 0; i < lines.length; i++) {
      const s = String(lines[i] || '');
      let w = 0;
      for (let j = 0; j < s.length; j++) {
        const ch = s.charCodeAt(j);
        w += ch < 128 ? 0.72 : 1.05;
      }
      if (w > maxWeight) maxWeight = w;
    }
    const calc = Math.floor(maxWidthPx / (maxWeight * (charFactor || 1.08)));
    return Math.max(minPx || 52, Math.min(maxPx, calc));
  }

  async function renderCutoutCover(userCfg) {
    const cfg = Object.assign(
      {
        engineId: 'ink-stroke',
        platformVariant: 'douyin_3x4', // douyin_3x4 | douyin_4x3 | xhs | shipinhao
        cutoutImage: '',
        kicker: '',
        line1: '',
        line2: '',
        highlightWord: '',
        portraitScale: 1.0,
        portraitOffsetX: 0,
        portraitOffsetY: 0,
        portraitFlipX: false,
      },
      userCfg || {}
    );

    const pal = ENGINE_PALETTES[cfg.engineId] || ENGINE_PALETTES['ink-stroke'];
    const W = global.innerWidth || (cfg.platformVariant === 'douyin_4x3' ? 1440 : cfg.platformVariant === 'xhs' ? 1242 : 1080);
    const H = global.innerHeight || (cfg.platformVariant === 'douyin_4x3' ? 1080 : cfg.platformVariant === 'xhs' ? 1660 : 1440);
    const variant = cfg.platformVariant || (W > H ? 'douyin_4x3' : 'douyin_3x4');

    const root = global.document.body;
    root.innerHTML = '';
    root.style.margin = '0';
    root.style.padding = '0';
    root.style.width = W + 'px';
    root.style.height = H + 'px';
    root.style.overflow = 'hidden';
    root.style.position = 'relative';
    root.style.background = pal.bgBot;

    const styleEl = global.document.createElement('style');
    styleEl.textContent = [
      '* { box-sizing: border-box; }',
      '.bg-stage { position: absolute; inset: 0; overflow: hidden; z-index: 0; }',
      '.bg-grid { position: absolute; inset: 0; opacity: 0.08; background-image: linear-gradient(rgba(255,255,255,0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.22) 1px, transparent 1px); background-size: 64px 64px; }',
      '.bg-vignette { position: absolute; inset: 0; pointer-events: none; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 40%, rgba(0,0,0,0.62) 100%); }',
      '.portrait-wrap { position: absolute; z-index: 2; pointer-events: none; display: flex; align-items: flex-end; justify-content: center; }',
      '.portrait-img { display: block; object-fit: contain; object-position: center bottom; filter: contrast(1.06) saturate(1.03) drop-shadow(0 24px 44px rgba(0,0,0,0.72)); }',
      '.sph-fade { position: absolute; left: 0; right: 0; bottom: 0; height: 58%; z-index: 2; pointer-events: none; background: linear-gradient(to bottom, rgba(7,6,5,0) 0%, rgba(7,6,5,0.52) 26%, rgba(7,6,5,0.95) 48%, rgba(7,6,5,1) 62%, rgba(7,6,5,1) 100%); }',
      '.title-box { position: absolute; z-index: 3; }',
      '.kicker-pill { display: inline-block; font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif; font-weight: 900; letter-spacing: 2px; border-radius: 8px; }',
      '.dy-line { white-space: nowrap; font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif; font-weight: 900; line-height: 1.15; transform: skewX(-4deg); text-shadow: -5px -5px 0 #0A0C10, 5px -5px 0 #0A0C10, -5px 5px 0 #0A0C10, 5px 5px 0 #0A0C10, 0 12px 28px rgba(0,0,0,0.88); }',
      '.dy-bar { height: 12px; border-radius: 6px; margin-top: 16px; box-shadow: 0 6px 18px rgba(0,0,0,0.55); }',
      '.xhs-line { white-space: nowrap; font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif; font-weight: 900; line-height: 1.20; color: #FFFFFF; letter-spacing: -1px; text-shadow: 0 8px 24px rgba(0,0,0,0.72); }',
      '.xhs-hi { display: inline-block; padding: 2px 14px 4px 14px; border-radius: 10px; margin: 0 4px; text-shadow: none; }',
      '.sph-kicker { font-family: "Noto Sans SC", sans-serif; font-weight: 700; letter-spacing: 6px; }',
      '.sph-line { white-space: nowrap; font-family: "Noto Serif SC", "STZhongsong", serif; font-weight: 900; line-height: 1.18; letter-spacing: 2px; text-shadow: 0 0 28px rgba(235,168,72,0.45), 0 8px 24px rgba(0,0,0,0.96); }',
      '.sph-rule { height: 3px; width: 140px; margin: 16px auto 0 auto; opacity: 0.92; }',
    ].join('\n');
    root.appendChild(styleEl);

    // 1. Platform-distinct studio dark background (clean atmospheric beams, zero muddy halo blob behind head)
    const bgStage = global.document.createElement('div');
    bgStage.className = 'bg-stage';

    if (variant === 'douyin_3x4') {
      bgStage.style.background =
        'linear-gradient(150deg, ' + pal.beam + ' 0%, ' + pal.bgTop + ' 32%, ' + pal.bgMid + ' 68%, ' + pal.bgBot + ' 100%)';
      bgStage.innerHTML =
        '<div class="bg-grid"></div>' +
        '<div style="position:absolute;left:-140px;top:-120px;width:720px;height:1720px;transform:rotate(18deg);background:linear-gradient(90deg,rgba(255,255,255,0) 0%,' + pal.beam + ' 50%,rgba(255,255,255,0) 100%);pointer-events:none;"></div>' +
        '<div style="position:absolute;left:0;top:0;right:0;height:14px;background:linear-gradient(90deg,' + pal.hot + ',' + pal.accent + ');"></div>' +
        '<div class="bg-vignette"></div>';
    } else if (variant === 'douyin_4x3') {
      bgStage.style.background =
        'linear-gradient(112deg, ' + pal.bgBot + ' 0%, ' + pal.bgMid + ' 48%, ' + pal.bgTop + ' 100%)';
      bgStage.innerHTML =
        '<div class="bg-grid"></div>' +
        '<div style="position:absolute;right:-80px;top:-140px;width:620px;height:1420px;transform:rotate(-16deg);background:linear-gradient(90deg,rgba(255,255,255,0) 0%,' + pal.beam + ' 55%,rgba(255,255,255,0) 100%);pointer-events:none;"></div>' +
        '<div style="position:absolute;left:0;top:0;bottom:0;width:14px;background:linear-gradient(180deg,' + pal.hot + ',' + pal.accent + ');"></div>' +
        '<div class="bg-vignette"></div>';
    } else if (variant === 'xhs') {
      bgStage.style.background =
        'linear-gradient(175deg, #1A1E2A 0%, #11141E 54%, #0B0D14 100%)';
      bgStage.innerHTML =
        '<div style="position:absolute;left:0;top:0;width:22px;height:100%;background:linear-gradient(180deg,' + pal.xhsBadgeBg + ' 0%,' + pal.accent + ' 100%);"></div>' +
        '<div style="position:absolute;left:64px;top:64px;right:64px;bottom:64px;border:2px solid rgba(255,255,255,0.10);border-radius:24px;pointer-events:none;"></div>' +
        '<div style="position:absolute;right:-160px;bottom:-120px;width:960px;height:960px;border-radius:50%;background:radial-gradient(circle,' + pal.beam2 + ' 0%,rgba(0,0,0,0) 68%);pointer-events:none;"></div>' +
        '<div class="bg-vignette"></div>';
    } else {
      // shipinhao: darkroom warm cinema spotlight from top-center, executive frame border
      bgStage.style.background =
        'radial-gradient(ellipse at 50% 24%, ' + pal.bgTop + ' 0%, ' + pal.bgMid + ' 48%, #050506 100%)';
      bgStage.innerHTML =
        '<div style="position:absolute;left:42px;right:42px;top:42px;height:2px;background:linear-gradient(90deg,rgba(255,255,255,0),' + pal.accent + ',rgba(255,255,255,0));opacity:0.75;"></div>' +
        '<div style="position:absolute;left:42px;right:42px;bottom:42px;height:2px;background:linear-gradient(90deg,rgba(255,255,255,0),' + pal.accent + ',rgba(255,255,255,0));opacity:0.75;"></div>' +
        '<div class="bg-vignette"></div>';
    }
    root.appendChild(bgStage);

    // 2. Cutout portrait container (proportioned so face_width_pct stays crisp 18%-27% <= 30%!)
    const pWrap = global.document.createElement('div');
    pWrap.className = 'portrait-wrap';
    const pImg = global.document.createElement('img');
    pImg.id = 'portrait';
    pImg.className = 'portrait-img';
    pImg.alt = 'speaker cutout';
    pImg.src = cfg.cutoutImage || cfg.image || '';
    if (cfg.portraitFlipX) {
      pImg.style.transform = 'scaleX(-1)';
    }

    const pScale = Number(cfg.portraitScale || 1.0);
    const ox = Number(cfg.portraitOffsetX || 0);
    const oy = Number(cfg.portraitOffsetY || 0);

    if (variant === 'douyin_4x3') {
      // Right 49% of 1440x1080 canvas, generous charismatic presence
      pWrap.style.right = (-28 - ox) + 'px';
      pWrap.style.bottom = (-oy) + 'px';
      pWrap.style.width = Math.round(W * 0.52) + 'px';
      pWrap.style.height = Math.round(H * 0.94) + 'px';
      pImg.style.maxWidth = '100%';
      pImg.style.maxHeight = '100%';
      pImg.style.height = Math.round(H * 0.88 * pScale) + 'px';
    } else if (variant === 'xhs') {
      // 1242x1660: rule-of-thirds right-leaning cutout portrait (clearly distinct from centered Douyin!)
      pWrap.style.right = (-48 - ox) + 'px';
      pWrap.style.bottom = (-oy) + 'px';
      pWrap.style.width = Math.round(W * 0.86) + 'px';
      pWrap.style.height = Math.round(H * 0.56) + 'px';
      pWrap.style.justifyContent = 'flex-end';
      pImg.style.maxWidth = '100%';
      pImg.style.height = Math.round(H * 0.54 * pScale) + 'px';
    } else if (variant === 'shipinhao') {
      // 1080x1440: upper-mid executive spotlight portrait (head/shoulders cleanly above bottom serif title!)
      pWrap.style.left = ox + 'px';
      pWrap.style.right = (-ox) + 'px';
      pWrap.style.top = (115 + oy) + 'px';
      pWrap.style.height = Math.round(H * 0.64) + 'px';
      pWrap.style.alignItems = 'flex-start';
      pImg.style.maxWidth = Math.round(W * 0.90) + 'px';
      pImg.style.height = Math.round(H * 0.62 * pScale) + 'px';
    } else {
      // douyin_3x4 (1080x1440): bottom-centered cutout portrait
      pWrap.style.left = ox + 'px';
      pWrap.style.right = (-ox) + 'px';
      pWrap.style.bottom = (-oy) + 'px';
      pWrap.style.height = Math.round(H * 0.57) + 'px';
      pImg.style.maxWidth = Math.round(W * 0.88) + 'px';
      pImg.style.height = Math.round(H * 0.55 * pScale) + 'px';
    }
    pWrap.appendChild(pImg);
    root.appendChild(pWrap);

    if (variant === 'shipinhao') {
      const fadeEl = global.document.createElement('div');
      fadeEl.className = 'sph-fade';
      root.appendChild(fadeEl);
    }

    // 3. Platform-distinct clickbait title block
    const tBox = global.document.createElement('div');
    tBox.id = 'cover-title';
    tBox.className = 'title-box';
    tBox.setAttribute('data-qc-cover-title', 'true');

    const l1 = String(cfg.line1 || '').trim();
    const l2 = String(cfg.line2 || '').trim();
    const kicker = String(cfg.kicker || '').trim();

    if (variant === 'douyin_3x4') {
      const fs = fitFontSize([l1, l2], W - 120, 110, 66, 1.08);
      tBox.style.left = '48px';
      tBox.style.right = '48px';
      tBox.style.top = '88px';
      tBox.style.textAlign = 'center';
      tBox.innerHTML =
        (kicker
          ? '<div style="margin-bottom:20px;"><span class="kicker-pill" style="background:' + pal.hot + ';color:#FFFFFF;font-size:32px;padding:8px 24px;">' + escHtml(kicker) + '</span></div>'
          : '') +
        '<div class="dy-line" style="font-size:' + fs + 'px;color:#FFFFFF;">' + escHtml(l1) + '</div>' +
        (l2 ? '<div class="dy-line" style="font-size:' + fs + 'px;color:' + pal.accent + ';margin-top:8px;">' + escHtml(l2) + '</div>' : '') +
        '<div class="dy-bar" style="width:54%;margin-left:auto;margin-right:auto;background:linear-gradient(90deg,' + pal.hot + ',' + pal.accent + ');"></div>';
    } else if (variant === 'douyin_4x3') {
      // Left 51% massive no-wrap skewed clickbait punch
      const availW = Math.round(W * 0.50);
      const fs = fitFontSize([l1, l2], availW - 12, 108, 60, 1.10);
      tBox.style.left = '72px';
      tBox.style.width = availW + 'px';
      tBox.style.top = '235px';
      tBox.style.textAlign = 'left';
      tBox.innerHTML =
        (kicker
          ? '<div style="margin-bottom:22px;"><span class="kicker-pill" style="background:' + pal.hot + ';color:#FFFFFF;font-size:32px;padding:8px 24px;">' + escHtml(kicker) + '</span></div>'
          : '') +
        '<div class="dy-line" style="font-size:' + fs + 'px;color:#FFFFFF;">' + escHtml(l1) + '</div>' +
        (l2 ? '<div class="dy-line" style="font-size:' + fs + 'px;color:' + pal.accent + ';margin-top:12px;">' + escHtml(l2) + '</div>' : '') +
        '<div class="dy-bar" style="width:74%;background:linear-gradient(90deg,' + pal.hot + ',' + pal.accent + ');"></div>';
    } else if (variant === 'xhs') {
      // XHS: left-aligned editorial bold sans + bright highlight block + vivid badge pill
      const fs = fitFontSize([l1, l2], W - 210, 110, 68, 1.10);
      tBox.style.left = '102px';
      tBox.style.right = '96px';
      tBox.style.top = '118px';
      tBox.style.textAlign = 'left';
      const l1Html = cfg.highlightWord ? highlightSpan(l1, cfg.highlightWord, 'xhs-hi') : escHtml(l1);
      const l2Html = cfg.highlightWord
        ? highlightSpan(l2, cfg.highlightWord, 'xhs-hi')
        : '<span class="xhs-hi" style="background:' + pal.xhsHiBg + ';color:' + pal.xhsHiInk + ';">' + escHtml(l2) + '</span>';
      tBox.innerHTML =
        (kicker
          ? '<div style="margin-bottom:22px;"><span class="kicker-pill" style="background:' + pal.xhsBadgeBg + ';color:' + pal.xhsBadgeInk + ';font-size:34px;padding:8px 22px;">' + escHtml(kicker) + '</span></div>'
          : '') +
        '<div class="xhs-line" style="font-size:' + fs + 'px;">' + l1Html + '</div>' +
        (l2 ? '<div class="xhs-line" style="font-size:' + fs + 'px;margin-top:14px;">' + l2Html + '</div>' : '');
      const his = tBox.querySelectorAll('.xhs-hi');
      for (let i = 0; i < his.length; i++) {
        his[i].style.background = pal.xhsHiBg;
        his[i].style.color = pal.xhsHiInk;
      }
    } else {
      // shipinhao: lower-third darkroom cinema warning serif gold/ivory centered (cleanly below face chin!)
      const fs = fitFontSize([l1, l2], W - 140, 102, 66, 1.10);
      tBox.style.left = '56px';
      tBox.style.right = '56px';
      tBox.style.top = '965px';
      tBox.style.textAlign = 'center';
      tBox.innerHTML =
        (kicker
          ? '<div class="sph-kicker" style="font-size:28px;color:' + pal.accent + ';margin-bottom:16px;">' + escHtml(kicker) + '</div>'
          : '') +
        '<div class="sph-line" style="font-size:' + fs + 'px;color:#F8F3E8;">' + escHtml(l1) + '</div>' +
        (l2 ? '<div class="sph-line" style="font-size:' + fs + 'px;color:' + pal.accent + ';margin-top:10px;">' + escHtml(l2) + '</div>' : '') +
        '<div class="sph-rule" style="background:' + pal.accent + ';"></div>';
    }
    root.appendChild(tBox);

    if (global.SVPEngine && global.SVPEngine.waitAssetsReady) {
      await global.SVPEngine.waitAssetsReady();
    }

    if (variant === 'douyin_4x3') {
      const th = tBox.offsetHeight || 360;
      tBox.style.top = Math.max(96, Math.round((H - th) * 0.48)) + 'px';
    }

    return { variant: variant, width: W, height: H };
  }

  global.SVPCutoutCover = {
    ENGINE_PALETTES: ENGINE_PALETTES,
    renderCutoutCover: renderCutoutCover,
  };
})(window);
