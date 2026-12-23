// viz.js · 실제 허브 스트림 기반 캔버스 렌더러 (가짜 데이터·가짜 학습점 생성 없음)
(function (global) {
  'use strict';
  const { CLASS_HEX, CLASS_INFO, CALIB, norm } = global.SH;

  const INK = '#15171c', INK2 = '#4b5361', INK3 = '#6b7280', GRID = '#eceef1', AXIS = '#c9ced6', ACC = '#257de0', CRIT = '#dc3c3d';
  const MONO = '11px "IBM Plex Mono", ui-monospace, Consolas, monospace';
  const SANS = (px, w) => `${w || 400} ${px}px "Pretendard Variable", Pretendard, "Segoe UI", "Malgun Gothic", sans-serif`;

  const RAMP = [[0, '#f1f6fd'], [0.12, '#cce3fd'], [0.25, '#9dc8f7'], [0.40, '#6aabf1'], [0.55, '#338ced'], [0.68, '#2370cd'], [0.84, '#1757ac'], [1, '#0e3d7e']];
  const hexRgb = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const RAMP_RGB = RAMP.map(([t, h]) => [t, hexRgb(h)]);
  function seqColor(v) {
    const t = Math.max(0, Math.min(1, v / 1.5));
    for (let i = 1; i < RAMP_RGB.length; i++) {
      if (t <= RAMP_RGB[i][0]) {
        const [t0, c0] = RAMP_RGB[i - 1], [t1, c1] = RAMP_RGB[i], u = (t - t0) / (t1 - t0);
        return `rgb(${Math.round(c0[0] + (c1[0] - c0[0]) * u)},${Math.round(c0[1] + (c1[1] - c0[1]) * u)},${Math.round(c0[2] + (c1[2] - c0[2]) * u)})`;
      }
    }
    return RAMP[RAMP.length - 1][1];
  }
  const inkOn = (v) => (v / 1.5 > 0.5 ? '#ffffff' : INK);

  function fit(cv) {
    const r = cv.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return null;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.round(r.width * dpr), H = Math.round(r.height * dpr);
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    const ctx = cv.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, r.width, r.height);
    return { ctx, w: r.width, h: r.height };
  }

  function rr(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  function trackHover(cv, store) {
    cv.addEventListener('mousemove', (e) => { const r = cv.getBoundingClientRect(); store.x = e.clientX - r.left; store.y = e.clientY - r.top; });
    cv.addEventListener('mouseleave', () => { store.x = null; store.y = null; });
  }

  function drawTip(ctx, w, h, x, y, lines) {
    ctx.font = SANS(12, 500);
    const pad = 8, lh = 17;
    const tw = Math.max(...lines.map((l) => ctx.measureText(l).width)) + pad * 2, th = lines.length * lh + pad * 2 - 4;
    let tx = x + 14, ty = y - th / 2;
    if (tx + tw > w - 4) tx = x - 14 - tw;
    ty = Math.max(4, Math.min(h - th - 4, ty));
    ctx.fillStyle = 'rgba(21,23,28,.94)'; rr(ctx, tx, ty, tw, th, 8); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.textBaseline = 'top';
    lines.forEach((l, i) => { ctx.font = i === 0 ? SANS(12, 700) : SANS(12, 400); ctx.fillText(l, tx + pad, ty + pad + i * lh); });
    ctx.textBaseline = 'alphabetic';
  }

  // ───────── 1. 실시간 ESP32 암밴드 8채널 신호 띠 (EMG 2 + FSR 4 + IMU 2 · 미연결 시 빨간 점선) ─────────
  function drawStrips(cv, state, opt) {
    const g = fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const conn = state.conn || {};
    const strips = state.strips || { emg1: [], emg2: [], fmg: [[], [], [], []], omega: [], omega2: [] };
    const rows = [
      { kind: 'emg', ch: 0, connKey: 'emg1', label: 'EMG1 폄근',   sub: 'GPIO36 · 0° 손바닥', h: 46 },
      { kind: 'emg', ch: 1, connKey: 'emg2', label: 'EMG2 굽힘근', sub: 'GPIO39 · 180° 손등', h: 46 },
      { kind: 'fsr', i: 0,  connKey: 'fmg1', label: 'FSR1 (45°)',  sub: 'D32 · ●', h: 34 },
      { kind: 'fsr', i: 1,  connKey: 'fmg2', label: 'FSR2 (315°)', sub: 'D33 · ●●', h: 34 },
      { kind: 'fsr', i: 2,  connKey: 'fmg3', label: 'FSR3 (135°)', sub: 'D34 · ●●●', h: 34 },
      { kind: 'fsr', i: 3,  connKey: 'fmg4', label: 'FSR4 (225°)', sub: 'D35 · ●●●●', h: 34 },
      { kind: 'omega', idx: 1, connKey: 'imu',  label: 'IMU ω∥', sub: '0x68 · 25/26 °/s', h: 52 },
    ];

    const L = 122, R = 98, T = 4, B = 22, x0 = L, x1 = w - R, pw = Math.max(40, x1 - x0);
    const sum = rows.reduce((a, r) => a + r.h, 0), sc = (h - T - B) / sum;

    let y = T;
    rows.forEach((row, ri) => {
      const rh = row.h * sc, yc = y + rh / 2;
      const isDisc = !conn[row.connKey];
      if (ri > 0) { ctx.strokeStyle = GRID; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(4, y + 0.5); ctx.lineTo(w - 4, y + 0.5); ctx.stroke(); }

      if (isDisc) {
        ctx.fillStyle = 'rgba(220,60,61,.05)';
        ctx.fillRect(x0, y + 1, pw, rh - 2);
      } else {
        if (row.kind === 'emg' || row.kind === 'fsr') { ctx.fillStyle = 'rgba(37,125,224,.12)'; ctx.fillRect(x1 - pw * 0.05, y + 1, pw * 0.05, rh - 2); }
        if (row.kind === 'omega') {
          ctx.fillStyle = 'rgba(37,125,224,.07)'; ctx.fillRect(x1 - pw * 0.30, y + 1, pw * 0.30, rh - 2);
          ctx.strokeStyle = 'rgba(37,125,224,.32)'; ctx.setLineDash([3, 3]); ctx.strokeRect(x1 - pw * 0.30 + 0.5, y + 1.5, pw * 0.30 - 1, rh - 3); ctx.setLineDash([]);
        }
      }

      ctx.fillStyle = isDisc ? CRIT : INK;
      ctx.font = SANS(12, 700); ctx.textBaseline = 'middle';
      ctx.fillText(row.label, 8, yc - 7);
      ctx.fillStyle = isDisc ? CRIT : INK3;
      ctx.font = SANS(10.5, isDisc ? 600 : 400);
      ctx.fillText(isDisc ? 'ESP32 미연결' : row.sub, 8, yc + 8);

      const pad = 5, top = y + pad, bot = y + rh - pad, hh = bot - top;
      let valTxt = '', valN = null;

      if (isDisc) {
        ctx.strokeStyle = 'rgba(220,60,61,.50)'; ctx.lineWidth = 1.3; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(x0, yc + 0.5); ctx.lineTo(x1, yc + 0.5); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = CRIT; ctx.font = SANS(11, 700); ctx.textAlign = 'center';
        ctx.fillText('미연결 · ESP32 입력 없음', x0 + pw / 2, yc - 7);
        ctx.textAlign = 'left';
        valTxt = '미연결';
      } else if (row.kind === 'emg') {
        const arr = row.ch === 0 ? (strips.emg1 || []) : (strips.emg2 || []);
        const peak = arr.length ? Math.max(...arr.map((v) => Math.abs(v))) : 0;
        const A = Math.max(500, Math.min(2200, Math.ceil(peak / 250) * 250));
        const yv = (v) => yc - (Math.max(-A, Math.min(A, v)) / A) * (hh / 2);
        const N = Math.max(125, arr.length);
        if (arr.length > 1) {
          ctx.save();
          ctx.beginPath(); ctx.rect(x0, y + 1, pw, rh - 2); ctx.clip();
          ctx.fillStyle = 'rgba(37,125,224,.16)';
          ctx.beginPath();
          arr.forEach((v, i) => { const xx = x1 - ((arr.length - 1 - i) / (N - 1)) * pw; if (i === 0) ctx.moveTo(xx, yv(v)); else ctx.lineTo(xx, yv(v)); });
          for (let i = arr.length - 1; i >= 0; i--) { const xx = x1 - ((arr.length - 1 - i) / (N - 1)) * pw; ctx.lineTo(xx, yv(-arr[i])); }
          ctx.closePath(); ctx.fill();
          ctx.strokeStyle = ACC; ctx.lineWidth = 1.5;
          for (const sgn of [1, -1]) {
            ctx.beginPath();
            arr.forEach((v, i) => { const xx = x1 - ((arr.length - 1 - i) / (N - 1)) * pw; const yy = yv(sgn * v); if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy); });
            ctx.stroke();
          }
          ctx.restore();
        }
        const cur = state.raw.emg[row.ch] || 0;
        valN = state.norm.emg[row.ch] || 0;
        valTxt = `RMS ${cur.toFixed(0)}`;
      } else if (row.kind === 'fsr') {
        const yv = (v) => bot - (Math.min(v, 1.5) / 1.5) * hh;
        ctx.strokeStyle = GRID; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(x0, yv(1) + 0.5); ctx.lineTo(x1, yv(1) + 0.5); ctx.stroke(); ctx.setLineDash([]);
        const srcArr = (strips.fmg && strips.fmg[row.i]) || [];
        const M = srcArr.length, N = Math.max(125, M);
        if (M > 1) {
          ctx.beginPath(); ctx.strokeStyle = ACC; ctx.lineWidth = 1.5;
          for (let i = 0; i < M; i++) {
            const v = norm(srcArr[i], CALIB.fmg_rest[row.i], CALIB.fmg_grip[row.i]);
            const xx = x1 - ((M - 1 - i) / (N - 1)) * pw;
            if (i === 0) ctx.moveTo(xx, yv(v)); else ctx.lineTo(xx, yv(v));
          }
          ctx.stroke();
        }
        valN = state.norm.fmg[row.i] || 0;
        valTxt = valN.toFixed(2);
      } else if (row.kind === 'omega') {
        const A = 300, yv = (v) => yc - (Math.max(-A, Math.min(A, v)) / A) * (hh / 2);
        ctx.fillStyle = '#eceef2'; ctx.fillRect(x0, yv(15), pw, yv(-15) - yv(15));
        ctx.strokeStyle = AXIS; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x0, yc + 0.5); ctx.lineTo(x1, yc + 0.5); ctx.stroke();
        const is2 = row.idx === 2;
        const arr = (is2 ? strips.omega2 : strips.omega) || [], M = arr.length, N = Math.max(125, M);
        if (M > 1) {
          ctx.strokeStyle = is2 ? '#8b5cf6' : ACC; ctx.lineWidth = 1.6; ctx.beginPath();
          for (let i = 0; i < M; i++) {
            const xx = x1 - ((M - 1 - i) / (N - 1)) * pw;
            if (i === 0) ctx.moveTo(xx, yv(arr[i])); else ctx.lineTo(xx, yv(arr[i]));
          }
          ctx.stroke();
        }
        const cur = (is2 ? state.omega2_now : state.omega_now) || 0;
        valTxt = `${cur >= 0 ? '+' : ''}${cur.toFixed(0)}°/s`;
        ctx.fillStyle = INK3; ctx.font = MONO; ctx.textBaseline = 'middle';
        ctx.fillText('+300', x0 + 4, top + 6); ctx.fillText('−300', x0 + 4, bot - 6);
      }

      ctx.textBaseline = 'middle';
      ctx.fillStyle = isDisc ? CRIT : INK;
      ctx.font = isDisc ? SANS(11.5, 700) : '600 11.5px "IBM Plex Mono", ui-monospace, Consolas, monospace';
      ctx.fillText(valTxt, x1 + 10, valN === null ? yc : yc - 6);
      if (valN !== null && !isDisc) {
        const bw = R - 20; ctx.fillStyle = '#eef0f3'; rr(ctx, x1 + 10, yc + 5, bw, 5, 2.5); ctx.fill();
        ctx.fillStyle = seqColor(Math.max(valN, 0.15)); rr(ctx, x1 + 10, yc + 5, Math.max(3, bw * Math.min(valN, 1.5) / 1.5), 5, 2.5); ctx.fill();
      }
      y += rh;
    });

    ctx.fillStyle = INK3; ctx.font = MONO; ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'center';
    for (let s = 0; s <= 5; s += 1) {
      const xx = x1 - (s / 5) * pw;
      ctx.strokeStyle = AXIS; ctx.beginPath(); ctx.moveTo(xx + 0.5, h - B + 2); ctx.lineTo(xx + 0.5, h - B + 6); ctx.stroke();
      ctx.fillText(s === 0 ? '지금' : `−${s}s`, xx, h - 5);
    }
    ctx.textAlign = 'left';
  }

  // ───────── 2. 실시간 Feature Space (오직 실제 로드된 모델의 학습 점만 표시!) ─────────
  function drawScatter(cv, state, hover) {
    const g = fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const L = 52, R = 16, T = 12, B = 34, x0 = L, x1 = w - R, y0 = T, y1 = h - B, pw = x1 - x0, ph = y1 - y0;
    const X = (v) => x0 + (Math.max(0, Math.min(1.06, v)) / 1.06) * pw;
    const Y = (v) => y1 - (Math.max(0, Math.min(1.1, v)) / 1.1) * ph;

    ctx.font = MONO; ctx.fillStyle = INK3; ctx.textBaseline = 'middle';
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      ctx.strokeStyle = GRID; ctx.beginPath(); ctx.moveTo(X(v) + 0.5, y0); ctx.lineTo(X(v) + 0.5, y1); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x0, Y(v) + 0.5); ctx.lineTo(x1, Y(v) + 0.5); ctx.stroke();
      ctx.textAlign = 'center'; ctx.fillText(v.toFixed(2), X(v), y1 + 12);
      ctx.textAlign = 'right'; ctx.fillText(v.toFixed(2), x0 - 6, Y(v));
    });
    ctx.textAlign = 'left';
    ctx.strokeStyle = AXIS; ctx.beginPath(); ctx.moveTo(x0, y1 + 0.5); ctx.lineTo(x1, y1 + 0.5); ctx.moveTo(x0 + 0.5, y0); ctx.lineTo(x0 + 0.5, y1); ctx.stroke();

    ctx.fillStyle = INK2; ctx.font = SANS(11.5, 600); ctx.textAlign = 'center';
    ctx.fillText('단축 회전 점수 E_rot × R_uni (1.5초 PCA) →', x0 + pw / 2, h - 5);
    ctx.save(); ctx.translate(11, y0 + ph / 2); ctx.rotate(-Math.PI / 2);
    ctx.fillText('파지 강도 (FSR·FMG·EMG) →', 0, 0); ctx.restore();
    ctx.textAlign = 'left';

    // 물리 문턱 기준 영역 (시뮬레이터 5동작 클러스터링 모드에서는 각 클러스터 경계로 대체)
    const tx = 0.34, ty = 0.22;
    const clusters = state.demo_clusters || null;
    if (!clusters) {
      if (state.opts && state.opts.gate) {
        ctx.fillStyle = 'rgba(21,23,28,.025)';
        ctx.fillRect(x0, Y(ty), pw, y1 - Y(ty));
        ctx.fillRect(x0, y0, X(tx) - x0, Y(ty) - y0);
      }
      ctx.fillStyle = 'rgba(37,125,224,.06)';
      ctx.fillRect(X(tx), y0, x1 - X(tx), Y(ty) - y0);
      ctx.strokeStyle = ACC; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.4;
      ctx.strokeRect(X(tx) + 0.5, y0 + 0.5, x1 - X(tx) - 1, Y(ty) - y0 - 1);
      ctx.setLineDash([]);
      ctx.fillStyle = '#1b64be'; ctx.font = SANS(11, 700);
      ctx.fillText(state.active_model ? `활성 모델 영역 (${state.preset})` : '1차 물리 문턱 영역 (학습 전)', X(tx) + 6, y0 + 14);
    } else {
      // 사전 학습 5개 동작 클러스터 경계 타원 + 라벨
      const activeCls = state.infer && state.infer.display_cls;
      for (const cl of clusters) {
        const col = CLASS_HEX[cl.c] || CLASS_HEX.IDLE;
        const cx = X(cl.cx), cy = Y(cl.cy);
        const rx = (cl.rx / 1.06) * pw, ry = (cl.ry / 1.1) * ph;
        const isOn = activeCls === cl.c;
        ctx.save();
        ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
        ctx.fillStyle = col; ctx.globalAlpha = isOn ? 0.14 : 0.06; ctx.fill();
        ctx.globalAlpha = isOn ? 0.85 : 0.38;
        ctx.strokeStyle = col; ctx.lineWidth = isOn ? 1.8 : 1.1;
        if (!isOn) ctx.setLineDash([4, 3]);
        ctx.stroke();
        ctx.restore();
      }
    }

    // 실제 로드된 .pkl 모델(또는 사전 학습 시뮬레이터)의 학습 샘플
    const pts = state.scatter_points || [];
    if (pts.length > 0) {
      for (const p of pts) {
        ctx.beginPath(); ctx.arc(X(p.x), Y(p.y), 2.8, 0, Math.PI * 2);
        ctx.fillStyle = CLASS_HEX[p.c] || CLASS_HEX.IDLE;
        ctx.globalAlpha = clusters ? 0.52 : 0.45; ctx.fill(); ctx.globalAlpha = 1;
      }
      if (clusters) {
        const activeCls = state.infer && state.infer.display_cls;
        ctx.font = SANS(10.5, 600); ctx.textAlign = 'right'; ctx.fillStyle = INK3;
        ctx.fillText('화면은 2D 투영 · 실제 분류는 29차원 RF', x1 - 4, y0 + 12);
        ctx.font = SANS(11, 700); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        for (const cl of clusters) {
          const cx = X(cl.cx), cy = Y(cl.cy) - (cl.ry / 1.1) * ph - 10;
          const ly = Math.max(y0 + 10, Math.min(y1 - 10, cy));
          const tw = ctx.measureText(cl.ko).width;
          ctx.fillStyle = activeCls === cl.c ? 'rgba(255,255,255,.96)' : 'rgba(255,255,255,.82)';
          rr(ctx, cx - tw / 2 - 5, ly - 8, tw + 10, 16, 5); ctx.fill();
          ctx.fillStyle = activeCls === cl.c ? (CLASS_HEX[cl.c] || INK) : INK2;
          ctx.fillText(cl.ko, cx, ly);
        }
        ctx.textAlign = 'left';
      }
    } else {
      ctx.fillStyle = INK3; ctx.font = SANS(12, 500); ctx.textAlign = 'center';
      ctx.fillText('학습된 모델 없음 · 모델 학습소에서 학습·연동 시 실제 데이터 분포가 표시됩니다', x0 + pw / 2, y0 + ph * 0.54);
      ctx.textAlign = 'left';
    }

    // 실제 실시간 궤적 (신호가 있을 때만!)
    const tr = state.trail || [];
    if (tr.length > 0 && state.source !== 'idle') {
      for (let i = 1; i < tr.length; i++) {
        ctx.strokeStyle = `rgba(21,23,28,${0.10 + 0.55 * i / tr.length})`; ctx.lineWidth = 1.8;
        ctx.beginPath(); ctx.moveTo(X(tr[i - 1][0]), Y(tr[i - 1][1])); ctx.lineTo(X(tr[i][0]), Y(tr[i][1])); ctx.stroke();
      }
      const [cx, cy] = tr[tr.length - 1], px = X(cx), py = Y(cy);
      const disp = (state.infer && state.infer.display_cls) || 'IDLE';
      ctx.beginPath(); ctx.arc(px, py, 8, 0, Math.PI * 2);
      ctx.fillStyle = CLASS_HEX[disp] || CLASS_HEX.IDLE; ctx.fill();
      ctx.lineWidth = 2.4; ctx.strokeStyle = '#fff'; ctx.stroke();
      ctx.beginPath(); ctx.arc(px, py, 11, 0, Math.PI * 2);
      ctx.lineWidth = 1.3; ctx.strokeStyle = INK; ctx.stroke();

      const lbl = `지금 (${cx.toFixed(2)}, ${cy.toFixed(2)})`;
      ctx.font = SANS(11, 700); const tw = ctx.measureText(lbl).width;
      const lx = px + 14 + tw > x1 ? px - 14 - tw : px + 14;
      const ly = Math.max(y0 + 14, Math.min(y1 - 14, py));
      ctx.fillStyle = 'rgba(255,255,255,.92)'; rr(ctx, lx - 4, ly - 10, tw + 8, 20, 6); ctx.fill();
      ctx.fillStyle = INK; ctx.textBaseline = 'middle'; ctx.fillText(lbl, lx, ly);
    }

    if (hover && hover.x !== null && hover.x >= x0 && hover.y <= y1) {
      const ex = ((hover.x - x0) / pw) * 1.06, fg = ((y1 - hover.y) / ph) * 1.1;
      drawTip(ctx, w, h, hover.x, hover.y, [`좌표`, `회전 ${ex.toFixed(2)} · 파지 ${fg.toFixed(2)}`]);
    }
  }

  // ───────── 3. 최근 15초 판단 기록 ─────────
  function drawTimeline(cv, state, hover) {
    const g = fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const L = 58, x0 = L, x1 = w - 6, pw = x1 - x0, N = 150;
    const tl = state.timeline || [];

    ctx.fillStyle = INK2; ctx.font = SANS(11, 600); ctx.textBaseline = 'middle';
    ctx.fillText('모델 판단', 2, 17);
    ctx.fillText('보조자 출력', 2, 37);

    ctx.fillStyle = '#f1f2f4'; rr(ctx, x0, 8, pw, 18, 5); ctx.fill();
    ctx.fillStyle = '#f1f2f4'; rr(ctx, x0, 32, pw, 9, 4); ctx.fill();

    if (tl.length === 0) {
      ctx.fillStyle = INK3; ctx.font = SANS(11.5, 500); ctx.textAlign = 'center';
      ctx.fillText('수신된 판단 기록 없음 (Pico 연결 대기)', x0 + pw / 2, 17);
      ctx.textAlign = 'left';
    } else {
      ctx.save(); rr(ctx, x0, 8, pw, 18, 5); ctx.clip();
      const stepW = pw / N;
      for (let i = 0; i < tl.length; i++) {
        const item = tl[tl.length - 1 - i];
        const xx = x1 - (i + 1) * stepW;
        ctx.fillStyle = CLASS_HEX[item.pred] || CLASS_HEX.IDLE;
        ctx.fillRect(xx, 8, stepW + 0.8, 18);
      }
      ctx.restore();

      for (let i = 0; i < tl.length; i++) {
        const item = tl[tl.length - 1 - i];
        if (item.out === 1) {
          const xx = x1 - (i + 1) * stepW;
          ctx.fillStyle = '#0aac23';
          ctx.fillRect(xx, 32, stepW + 0.8, 9);
        }
      }
    }

    ctx.fillStyle = INK3; ctx.font = MONO; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    for (let s = 0; s <= 15; s += 3) {
      const xx = x1 - (s / 15) * pw;
      ctx.fillText(s === 0 ? '지금' : `−${s}s`, Math.min(x1 - 12, Math.max(x0 + 12, xx)), h - 3);
    }
    ctx.textAlign = 'left';

    if (hover && hover.x !== null && hover.x >= x0 && hover.x <= x1 && tl.length > 0) {
      const idxFromRight = Math.floor(((x1 - hover.x) / pw) * N);
      if (idxFromRight >= 0 && idxFromRight < tl.length) {
        const item = tl[tl.length - 1 - idxFromRight];
        drawTip(ctx, w, h, hover.x, 20, [
          `${(idxFromRight / 10).toFixed(1)}초 전`,
          `판단  ${(CLASS_INFO[item.pred] && CLASS_INFO[item.pred].ko) || item.pred}`,
          `P(WRENCH)  ${item.p.toFixed(2)}`,
        ]);
      }
    }
  }

  // ───────── 4. 보조자 원형 화면 (GC9A01) ─────────
  function wrenchIcon(ctx, color) {
    ctx.save(); ctx.rotate(-Math.PI / 4); ctx.fillStyle = color;
    rr(ctx, -44, -9, 92, 18, 9); ctx.fill();
    ctx.beginPath(); ctx.arc(-52, 0, 24, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#000'; ctx.fillRect(-80, -8.5, 28, 17);
    ctx.fillStyle = color; ctx.beginPath(); ctx.arc(52, 0, 16, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#000'; ctx.beginPath(); ctx.arc(52, 0, 8, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,.35)'; rr(ctx, -30, -6, 64, 4, 2); ctx.fill();
    ctx.restore();
  }
  // 시계에 보여 주는 전문가 손동작 (240x240 화면 중심 기준, y -55..45)
  const SKIN = '#f3d7c2', SKIN_LINE = '#c89f80';
  function skinRect(ctx, x, y, w, h, r) {
    ctx.fillStyle = SKIN; ctx.strokeStyle = SKIN_LINE; ctx.lineWidth = 1.6;
    rr(ctx, x, y, w, h, r); ctx.fill(); ctx.stroke();
  }
  function arrow(ctx, x1, y1, x2, y2, color, width) {
    const a = Math.atan2(y2 - y1, x2 - x1);
    ctx.strokeStyle = color; ctx.lineWidth = width || 5; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
    ctx.moveTo(x2 - Math.cos(a - 0.65) * 10, y2 - Math.sin(a - 0.65) * 10); ctx.lineTo(x2, y2);
    ctx.lineTo(x2 - Math.cos(a + 0.65) * 10, y2 - Math.sin(a + 0.65) * 10);
    ctx.stroke();
  }
  function expertScrewdriver(ctx, nowMs) {
    const turn = (nowMs / 1400) % 1;                 // 한 바퀴
    const twist = Math.sin(turn * Math.PI * 2);
    const sink = ((nowMs / 5600) % 1) * 6;           // 나사가 조금씩 들어감
    // 판재와 나사
    ctx.fillStyle = '#b98b5e'; rr(ctx, -56, 36, 112, 12, 3); ctx.fill();
    ctx.fillStyle = '#cbd5e1'; rr(ctx, -9, 30 + sink, 18, 6 - sink * 0.6, 2); ctx.fill();
    ctx.save(); ctx.translate(0, sink);
    // 금속 축과 팁
    ctx.fillStyle = '#e2e8f0'; rr(ctx, -3.5, -6, 7, 34, 2); ctx.fill();
    ctx.fillStyle = '#94a3b8'; rr(ctx, -5, 25, 10, 6, 1); ctx.fill();
    // 손잡이 (줄무늬가 흐르며 회전을 보여 줌)
    ctx.fillStyle = '#7c3aed'; rr(ctx, -14, -55, 28, 50, 9); ctx.fill();
    ctx.save(); rr(ctx, -14, -55, 28, 50, 9); ctx.clip();
    ctx.fillStyle = '#c4b5fd';
    for (let i = 0; i < 3; i++) ctx.fillRect(-18 + ((turn * 36 + i * 12) % 36), -55, 4, 50);
    ctx.restore();
    // 손잡이를 감싼 손 (좌우로 비틂)
    ctx.translate(twist * 4, 0);
    skinRect(ctx, -48, -40, 30, 26, 10);             // 손바닥
    for (let i = 0; i < 4; i++) skinRect(ctx, -22, -41 + i * 8, 40 - Math.abs(i - 1.5) * 3, 7.5, 3.7);
    skinRect(ctx, -24, -50, 30, 9, 4.5);             // 엄지
    ctx.restore();
    // 회전 화살표
    const a = turn * Math.PI * 2;
    ctx.strokeStyle = '#34d399'; ctx.lineWidth = 4; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.ellipse(0, 14, 30, 10, 0, a, a + 4.2); ctx.stroke();
    const ex = Math.cos(a + 4.2) * 30, ey = 14 + Math.sin(a + 4.2) * 10;
    arrow(ctx, ex + Math.sin(a + 4.2) * 6, ey - Math.cos(a + 4.2) * 2, ex, ey, '#34d399', 4);
  }
  function expertHand(ctx, fingers, nowMs) {
    // 손등이 보이는 수신호: 0(주먹), 1(검지), 5(손바닥)
    const bob = Math.sin(nowMs / 260) * 2;
    ctx.save(); ctx.translate(0, bob);
    const up = fingers === 5 ? [1, 1, 1, 1] : (fingers === 1 ? [1, 0, 0, 0] : [0, 0, 0, 0]);
    up.forEach((u, i) => {
      const len = u ? (i === 3 ? 32 : 40) : 14;
      skinRect(ctx, -22 + i * 12, -10 - len, 11, len + 8, 5.5);
    });
    skinRect(ctx, -24, -10, 50, 38, 14);             // 손바닥
    skinRect(ctx, -12, 24, 28, 22, 6);               // 손목
    if (fingers === 5) {
      ctx.save(); ctx.translate(-22, 8); ctx.rotate(-0.75); skinRect(ctx, -6, -28, 11, 30, 5.5); ctx.restore();
    } else {
      skinRect(ctx, -22, 2, 30, 11, 5.5);            // 접은 엄지
    }
    ctx.restore();
  }
  function expertAction(ctx, cls, nowMs) {
    const wave = Math.sin(nowMs / 320) * 0.5 + 0.5;  // 0..1
    if (cls === 'SUPPORT_UP' || cls === 'LIFT') {
      const y = -wave * 9;
      ctx.fillStyle = '#b98b5e'; rr(ctx, -54, -32 + y, 108, 18, 4); ctx.fill();
      skinRect(ctx, -34, -13 + y, 54, 15, 7);        // 위를 향한 손바닥
      skinRect(ctx, -46, -14 + y, 16, 9, 4.5);
      skinRect(ctx, 16, -10 + y, 16, 56 - y, 7);     // 팔뚝
      arrow(ctx, -50, 36, -50, 8, '#38bdf8'); arrow(ctx, 50, 36, 50, 8, '#38bdf8');
    } else if (cls === 'PRESS_DOWN' || cls === 'PRESS') {
      const y = wave * 9;
      ctx.fillStyle = '#b98b5e'; rr(ctx, -54, 20 + y * 0.4, 108, 20, 4); ctx.fill();
      skinRect(ctx, 8, -55, 18, 58 + y, 8);          // 팔뚝
      skinRect(ctx, -32, -2 + y, 58, 20, 9);         // 아래를 누르는 손바닥
      skinRect(ctx, -44, 8 + y, 18, 10, 5);
      arrow(ctx, -48, -40 + y, -48, -12 + y, '#fb923c'); arrow(ctx, 50, -40 + y, 50, -12 + y, '#fb923c');
    } else if (cls === 'HAND_0' || cls === 'HAND_1' || cls === 'HAND_5') {
      expertHand(ctx, cls === 'HAND_0' ? 0 : (cls === 'HAND_1' ? 1 : 5), nowMs);
    } else {
      expertScrewdriver(ctx, nowMs);
    }
  }

  function drawWatchFace(ctx, cls, opt) {
    // 공유 GC9A01 원형 디스플레이 렌더러 (실시간 모니터 소형 + 시연 디스플레이 대형 모두 사용!)
    const { nowMs = 0, connected = true, testIcon = false, prob = 0, force = 0, showLabels = true, live = true } = opt || {};
    const col = CLASS_HEX[cls] || '#64748b';
    const info = CLASS_INFO[cls] || { short: cls || '대기 중' };

    // 깊은 OLED 블랙 원형 배경
    const bg = ctx.createRadialGradient(0, -18, 12, 0, 0, 120);
    bg.addColorStop(0, '#111622');
    bg.addColorStop(1, '#05070c');
    ctx.fillStyle = bg;
    ctx.beginPath(); ctx.arc(0, 0, 120, 0, Math.PI * 2); ctx.fill();

    if (!connected) {
      ctx.lineWidth = 9; ctx.strokeStyle = '#dc3c3d'; ctx.setLineDash([12, 10]);
      ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#ff8f90'; ctx.font = '700 20px "IBM Plex Mono", Consolas, monospace';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('NO LINK', 0, -4);
      ctx.fillStyle = '#94a3b8'; ctx.font = SANS(12, 600);
      ctx.fillText('주도자 신호 대기', 0, 22);
      return;
    }

    if (testIcon) {
      ctx.lineWidth = 12; ctx.strokeStyle = '#3b82f6';
      ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.font = '700 32px "IBM Plex Mono", Consolas, monospace';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('TEST', 0, 2);
      return;
    }

    // ── 특수 시연 모드 시계 화면: 근피로 전달 (FATIGUE) & 암묵지 교정 (COACH_*) ──
    if (cls === 'FATIGUE') {
      const fVal = Math.max(0, Math.min(1, opt.fatigue != null ? opt.fatigue : (force || 0)));
      const pct = Math.round(fVal * 100);
      const fCol = pct >= 80 ? '#ef4444' : (pct >= 50 ? '#f59e0b' : '#10b981');
      const isCrit = pct >= 80;
      const pulse = isCrit ? (0.55 + 0.45 * Math.sin(nowMs / 150)) : 1;

      // 외곽 트랙 + 피로 게이지 아크
      ctx.lineWidth = 13; ctx.strokeStyle = '#1e2433';
      ctx.beginPath(); ctx.arc(0, 0, 103, 0, Math.PI * 2); ctx.stroke();

      const glow = ctx.createRadialGradient(0, 0, 18, 0, 0, 108);
      glow.addColorStop(0, fCol + (isCrit ? '44' : '24'));
      glow.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = glow;
      ctx.beginPath(); ctx.arc(0, 0, 108, 0, Math.PI * 2); ctx.fill();

      if (fVal > 0.01) {
        ctx.lineWidth = 13; ctx.lineCap = 'round'; ctx.strokeStyle = fCol;
        ctx.beginPath(); ctx.arc(0, 0, 103, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * fVal); ctx.stroke();
      }
      ctx.fillStyle = isCrit ? '#fca5a5' : '#94a3b8';
      ctx.font = '700 10.5px "IBM Plex Mono", Consolas, monospace';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(isCrit ? '강한 손목 진동' : '주도자 근피로', 0, 70);

      ctx.fillStyle = '#ffffff';
      ctx.font = '800 46px "IBM Plex Mono", "Pretendard Variable", sans-serif';
      ctx.fillText(`${pct}%`, 0, -4);

      ctx.globalAlpha = pulse;
      ctx.fillStyle = fCol;
      ctx.font = SANS(16, 800);
      ctx.fillText(pct >= 80 ? '한계! 더 받쳐줘' : (pct >= 50 ? '지쳐가는 중' : (pct >= 25 ? '피로 시작' : '안정')), 0, 42);
      ctx.globalAlpha = 1;

      if (showLabels) {
        ctx.fillStyle = '#cbd5e1'; ctx.font = SANS(11.5, 600);
        ctx.fillText(isCrit ? '손목 강한 진동 알림' : '주도자 근부하 실시간 수신', 0, 70);
      }
      return;
    }

    if (cls && cls.startsWith('COACH_')) {
      const cfg = {
        COACH_TILT:  { c: '#ef4444', top: '전문가 시범', title: '축 수평 맞추기', sub: '+10° 기울어짐' },
        COACH_TENSE: { c: '#f97316', top: '전문가 시범', title: '손목 힘 빼기',   sub: '과긴장 CCI 0.74' },
        COACH_WEAK:  { c: '#eab308', top: '전문가 시범', title: '그립 더 꽉 잡기', sub: '파지 압력 부족' },
        COACH_OK:    { c: '#10b981', top: 'EXPERT SYNC',      title: '자세 일치 ✓',    sub: '동기화 96%' },
      }[cls] || { c: '#10b981', top: 'SYNC', title: '동기화', sub: '' };

      const pulse = cls === 'COACH_OK' ? 1 : (cls === 'COACH_TENSE' ? 0.85 + 0.15 * Math.sin(nowMs / 500) : 0.6 + 0.4 * Math.sin(nowMs / 170));
      ctx.lineWidth = 12; ctx.strokeStyle = cfg.c; ctx.globalAlpha = pulse;
      ctx.beginPath(); ctx.arc(0, 0, 103, 0, Math.PI * 2); ctx.stroke();
      ctx.globalAlpha = 1;

      const glow = ctx.createRadialGradient(0, 0, 16, 0, 0, 106);
      glow.addColorStop(0, cfg.c + '33'); glow.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(0, 0, 106, 0, Math.PI * 2); ctx.fill();

      ctx.fillStyle = '#cbd5e1';
      ctx.font = '700 10px "IBM Plex Mono", Consolas, monospace';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(cfg.top, 0, -68);

      ctx.save(); ctx.translate(0, -8); ctx.scale(0.86, 0.86);
      expertScrewdriver(ctx, nowMs);
      if (cls === 'COACH_TILT') {
        // 지금 보조자의 기울어진 축 (빨간 점선)
        ctx.strokeStyle = '#f87171'; ctx.lineWidth = 6; ctx.lineCap = 'round'; ctx.setLineDash([8, 7]);
        ctx.beginPath(); ctx.moveTo(0, 30); ctx.lineTo(48, -46); ctx.stroke(); ctx.setLineDash([]);
        arrow(ctx, 46, -30, 22, -50, '#ffffff', 4);
      } else if (cls === 'COACH_TENSE') {
        arrow(ctx, -56, -28, -76, -28, '#fb923c'); arrow(ctx, 30, -28, 56, -28, '#fb923c');
      } else if (cls === 'COACH_WEAK') {
        arrow(ctx, -80, -28, -56, -28, '#facc15'); arrow(ctx, 56, -28, 30, -28, '#facc15');
      } else {
        arrow(ctx, 36, -26, 46, -16, '#34d399', 7);
        ctx.beginPath(); ctx.moveTo(46, -16); ctx.lineTo(66, -40); ctx.stroke();
      }
      ctx.restore();

      ctx.fillStyle = '#ffffff'; ctx.font = SANS(16.5, 800);
      ctx.fillText(cfg.title, 0, 48);
      ctx.fillStyle = cfg.c; ctx.font = SANS(12, 700);
      ctx.fillText(cfg.sub, 0, 71);
      return;
    }

    const isActive = cls && cls !== 'IDLE' && cls !== 'GATE_REJECT';

    // 외곽 백그라운드 트랙 링
    ctx.lineWidth = 11;
    ctx.strokeStyle = '#1e2433';
    ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();

    if (isActive) {
      // 은은한 네온 글로우
      const glow = ctx.createRadialGradient(0, 0, 26, 0, 0, 108);
      glow.addColorStop(0, col + '30');
      glow.addColorStop(0.75, col + '12');
      glow.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = glow;
      ctx.beginPath(); ctx.arc(0, 0, 108, 0, Math.PI * 2); ctx.fill();

      // 신뢰도·강도 아크 링
      const sweep = Math.max(0.28, Math.min(1, prob || 0.85)) * Math.PI * 2;
      ctx.lineWidth = 12;
      ctx.lineCap = 'round';
      ctx.strokeStyle = col;
      ctx.beginPath();
      ctx.arc(0, 0, 104, -Math.PI / 2, -Math.PI / 2 + sweep);
      ctx.stroke();

      // 상단 진동/동기화 미니 상태 점 (주도자 동작 → 보조자 지시)
      if (showLabels) {
        const pulse = 0.55 + 0.45 * Math.sin(nowMs / 170);
        const topLbl = {
          DRIVER: '전문가: 드라이버',
          SUPPORT_UP: '전문가: 아래 받침',
          PRESS_DOWN: '전문가: 힘 누르기',
          HAND_0: '수신호 0 · STOP',
          HAND_1: '수신호 1 · READY',
          HAND_5: '수신호 5 · GO',
        }[cls] || (live ? 'SYNC · VIB' : 'PREVIEW');
        ctx.fillStyle = col;
        ctx.globalAlpha = pulse;
        ctx.beginPath(); ctx.arc(-50, -73, 3.4, 0, Math.PI * 2); ctx.fill();
        ctx.globalAlpha = 1;
        ctx.fillStyle = '#cbd5e1';
        ctx.font = SANS(10.5, 700);
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(topLbl, 4, -73);
      }
    } else {
      // 대기 링 (차분한 호흡 애니메이션)
      const br = 0.35 + 0.25 * Math.sin(nowMs / 800);
      ctx.lineWidth = 8;
      ctx.strokeStyle = `rgba(148,163,184,${br.toFixed(2)})`;
      ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
    }

    // ── 중앙 보조자 협업 지시 고대비 애니메이션 아이콘 ──
    const cy = showLabels ? -8 : 0;
    ctx.save();
    ctx.translate(0, cy);

    if (!isActive) {
      // IDLE: 차분한 펄스 링 + 동기화 대기 표시
      const rPulse = 26 + 4 * Math.sin(nowMs / 650);
      ctx.strokeStyle = '#334155'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, rPulse + 14, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#1e293b';
      ctx.beginPath(); ctx.arc(0, 0, rPulse, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#94a3b8';
      ctx.beginPath(); ctx.arc(0, 0, 6, 0, Math.PI * 2); ctx.fill();
    } else if (['DRIVER', 'SUPPORT_UP', 'LIFT', 'PRESS_DOWN', 'PRESS', 'HAND_0', 'HAND_1', 'HAND_5'].includes(cls)) {
      expertAction(ctx, cls, nowMs);
    } else {
      // 기존 렌치 돌리기 등
      const a = nowMs / 420;
      ctx.lineWidth = 7; ctx.lineCap = 'round'; ctx.strokeStyle = '#3b82f6';
      ctx.beginPath(); ctx.arc(0, 0, 74, a, a + 1.9); ctx.stroke();
      wrenchIcon(ctx, '#cfd4da');
    }

    ctx.restore();

    // 하단 한글 보조자 지시 큐 라벨
    if (showLabels) {
      ctx.fillStyle = isActive ? '#ffffff' : '#94a3b8';
      ctx.font = SANS(isActive ? 16 : 13.5, isActive ? 800 : 600);
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText((isActive && info.assistWatch) || info.short || info.ko || cls, 0, 66);
      if (isActive && prob > 0) {
        ctx.fillStyle = col;
        ctx.font = '700 11px "IBM Plex Mono", Consolas, monospace';
        ctx.fillText(`SYNC ${Math.round(prob * 100)}%`, 0, 86);
      }
    }
  }

  function drawPartner(cv, state, nowMs) {
    const g = fit(cv); if (!g) return;
    const { ctx, w } = g, s = w / 240;
    const recvOk = Boolean(state.net && state.net.receiver_connected);
    const liveSender = state.source === 'live';
    const simPreview = Boolean(state.sim_enabled);
    const inf = state.infer || null;
    const cls = (inf && inf.display_cls) || 'IDLE';
    const prob = inf ? (inf.smooth_prob || 0) : 0;
    const f = (inf && inf.features) || {};
    const force = Math.max(f.fmg_mean || 0, 0.5 * ((f.emg1_rms || 0) + (f.emg2_rms || 0)));

    ctx.save();
    ctx.scale(s, s);
    ctx.translate(120, 120);
    drawWatchFace(ctx, (inf && (inf.state === 1 || (inf.multiclass && cls !== 'IDLE'))) ? cls : 'IDLE', {
      nowMs,
      connected: recvOk || liveSender || simPreview,
      testIcon: Boolean(state.test_icon),
      prob,
      force,
      showLabels: true,
      live: liveSender,
    });
    ctx.restore();
  }

  // ───────── 5. 상세 스파크라인 ─────────
  function drawSpark(cv, arr, maxV, color) {
    const g = fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    ctx.fillStyle = '#f5f6f8'; rr(ctx, 0, 0, w, h, 8); ctx.fill();
    if (!arr || arr.length < 2) {
      ctx.fillStyle = INK3; ctx.font = SANS(11, 500); ctx.fillText('수신 신호 없음', 10, h / 2 + 4);
      return;
    }
    ctx.strokeStyle = color || ACC; ctx.lineWidth = 1.6; ctx.beginPath();
    arr.forEach((v, i) => {
      const x = 4 + (i / (arr.length - 1)) * (w - 8);
      const y = h - 4 - Math.min(1, Math.abs(v) / maxV) * (h - 8);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }

  global.SHViz = { fit, seqColor, inkOn, trackHover, drawStrips, drawScatter, drawTimeline, drawWatchFace, drawPartner, drawSpark, rr };
})(window);
