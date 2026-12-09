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

  // ───────── 1. 실시간 센서 신호 띠 (미연결 시 정직하게 빨간 점선) ─────────
  function drawStrips(cv, state, opt) {
    const g = fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const conn = state.conn || {};
    const strips = state.strips || { emg1: [], emg2: [], fmg: [[], [], [], []], tip: [[], [], [], []], omega: [] };
    const rows = [
      { kind: 'emg', ch: 0, connKey: 'emg1', label: 'EMG1 굽힘근', sub: 'RMS 포락선', h: 52 },
      { kind: 'emg', ch: 1, connKey: 'emg2', label: 'EMG2 폄근', sub: 'RMS 포락선', h: 52 },
      { kind: 'fmg', label: 'FMG 4ch', sub: '평균 · 범위', h: 48 },
    ];
    opt.fingers.forEach((f, i) => rows.push({ kind: 'tip', i, connKey: f.id, label: `${f.ko} FSR`, sub: `손끝 ${f.id}`, h: 35 }));
    rows.push({ kind: 'omega', connKey: 'imu', label: 'ω∥ 자이로', sub: 'PCA 주축 °/s', h: 60 });

    const L = 122, R = 98, T = 4, B = 22, x0 = L, x1 = w - R, pw = Math.max(40, x1 - x0);
    const sum = rows.reduce((a, r) => a + r.h, 0), sc = (h - T - B) / sum;
    const fmgDisc = [1, 2, 3, 4].filter((k) => !conn['fmg' + k]).length;

    let y = T;
    rows.forEach((row, ri) => {
      const rh = row.h * sc, yc = y + rh / 2;
      const isDisc = row.connKey ? !conn[row.connKey] : (row.kind === 'fmg' && fmgDisc === 4);
      if (ri > 0) { ctx.strokeStyle = GRID; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(4, y + 0.5); ctx.lineTo(w - 4, y + 0.5); ctx.stroke(); }

      if (isDisc) {
        ctx.fillStyle = 'rgba(220,60,61,.05)';
        ctx.fillRect(x0, y + 1, pw, rh - 2);
      } else {
        if (['emg', 'fmg', 'tip'].includes(row.kind)) { ctx.fillStyle = 'rgba(37,125,224,.12)'; ctx.fillRect(x1 - pw * 0.05, y + 1, pw * 0.05, rh - 2); }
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
      ctx.fillText(isDisc ? 'Pico 미연결' : (row.kind === 'fmg' && fmgDisc > 0 ? `${4 - fmgDisc}/4 연결` : row.sub), 8, yc + 8);

      const pad = 5, top = y + pad, bot = y + rh - pad, hh = bot - top;
      let valTxt = '', valN = null;

      if (isDisc) {
        ctx.strokeStyle = 'rgba(220,60,61,.50)'; ctx.lineWidth = 1.3; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(x0, yc + 0.5); ctx.lineTo(x1, yc + 0.5); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = CRIT; ctx.font = SANS(11, 700); ctx.textAlign = 'center';
        ctx.fillText('미연결 · Pico 입력 없음', x0 + pw / 2, yc - 7);
        ctx.textAlign = 'left';
        valTxt = '미연결';
      } else if (row.kind === 'emg') {
        const arr = row.ch === 0 ? (strips.emg1 || []) : (strips.emg2 || []);
        const A = 500, yv = (v) => yc - (Math.min(A, v) / A) * (hh / 2);
        const N = Math.max(125, arr.length);
        if (arr.length > 1) {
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
        }
        const cur = state.raw.emg[row.ch] || 0;
        valN = state.norm.emg[row.ch] || 0;
        valTxt = `RMS ${cur.toFixed(0)}`;
      } else if (row.kind === 'fmg' || row.kind === 'tip') {
        const yv = (v) => bot - (Math.min(v, 1.5) / 1.5) * hh;
        ctx.strokeStyle = GRID; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(x0, yv(1) + 0.5); ctx.lineTo(x1, yv(1) + 0.5); ctx.stroke(); ctx.setLineDash([]);
        const srcArr = row.kind === 'tip' ? (strips.tip[row.i] || []) : (strips.fmg[0] || []);
        const M = srcArr.length, N = Math.max(125, M);
        if (M > 1) {
          ctx.beginPath(); ctx.strokeStyle = ACC; ctx.lineWidth = 1.5;
          for (let i = 0; i < M; i++) {
            let v = 0;
            if (row.kind === 'tip') v = norm(srcArr[i], CALIB.tip_rest[row.i], CALIB.tip_grip[row.i]);
            else {
              let s = 0, c = 0;
              for (let k = 0; k < 4; k++) {
                if (!conn['fmg' + (k + 1)] || i >= (strips.fmg[k] || []).length) continue;
                s += norm(strips.fmg[k][i], CALIB.fmg_rest[k], CALIB.fmg_grip[k]); c++;
              }
              v = c ? s / c : 0;
            }
            const xx = x1 - ((M - 1 - i) / (N - 1)) * pw;
            if (i === 0) ctx.moveTo(xx, yv(v)); else ctx.lineTo(xx, yv(v));
          }
          ctx.stroke();
        }
        valN = row.kind === 'tip'
          ? (state.norm.tip[row.i] || 0)
          : (state.norm.fmg.reduce((a, b) => a + b, 0) / 4);
        valTxt = valN.toFixed(2);
      } else if (row.kind === 'omega') {
        const A = 300, yv = (v) => yc - (Math.max(-A, Math.min(A, v)) / A) * (hh / 2);
        ctx.fillStyle = '#eceef2'; ctx.fillRect(x0, yv(15), pw, yv(-15) - yv(15));
        ctx.strokeStyle = AXIS; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x0, yc + 0.5); ctx.lineTo(x1, yc + 0.5); ctx.stroke();
        const arr = strips.omega || [], M = arr.length, N = Math.max(125, M);
        if (M > 1) {
          ctx.strokeStyle = ACC; ctx.lineWidth = 1.6; ctx.beginPath();
          for (let i = 0; i < M; i++) {
            const xx = x1 - ((M - 1 - i) / (N - 1)) * pw;
            if (i === 0) ctx.moveTo(xx, yv(arr[i])); else ctx.lineTo(xx, yv(arr[i]));
          }
          ctx.stroke();
        }
        const cur = state.omega_now || 0;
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
  function drawPartner(cv, state, nowMs) {
    const g = fit(cv); if (!g) return;
    const { ctx, w } = g, s = w / 240;
    const recvOk = Boolean(state.net && state.net.receiver_connected);
    const simPreview = Boolean(state.sim_enabled);
    const out = state.infer ? state.infer.state : 0;

    ctx.save(); ctx.scale(s, s);
    ctx.fillStyle = '#000'; ctx.beginPath(); ctx.arc(120, 120, 120, 0, Math.PI * 2); ctx.fill();
    ctx.translate(120, 120);

    if (!recvOk && !simPreview) {
      ctx.lineWidth = 10; ctx.strokeStyle = '#dc3c3d'; ctx.setLineDash([12, 10]);
      ctx.beginPath(); ctx.arc(0, 0, 102, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#ff8f90'; ctx.font = '700 22px "IBM Plex Mono", Consolas, monospace'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('NO LINK', 0, 2);
    } else if (state.test_icon) {
      ctx.lineWidth = 12; ctx.strokeStyle = '#3b82f6'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.font = '700 34px "IBM Plex Mono", Consolas, monospace'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('TEST', 0, 2);
    } else if (out === 1) {
      const cls = (state.infer && state.infer.display_cls) || 'WRENCH';
      if (cls === 'DRIVER') {
        // 드라이버 돌리기: 보라 링 + 세로 드라이버 + 좌우 비틀기 화살표
        ctx.lineWidth = 14; ctx.strokeStyle = '#8b5cf6'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
        const sw = Math.sin(nowMs / 180) * 0.35;
        ctx.save(); ctx.rotate(sw);
        ctx.fillStyle = '#a78bfa'; rr(ctx, -16, -62, 32, 54, 10); ctx.fill();
        ctx.fillStyle = '#d1d5db'; rr(ctx, -5, -8, 10, 62, 4); ctx.fill();
        ctx.fillStyle = '#9ca3af'; rr(ctx, -10, 50, 20, 8, 2); ctx.fill();
        ctx.restore();
        ctx.strokeStyle = '#c4b5fd'; ctx.lineWidth = 6; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.arc(0, -18, 54, -0.5, 0.5); ctx.stroke();
        ctx.beginPath(); ctx.arc(0, -18, 54, Math.PI - 0.5, Math.PI + 0.5); ctx.stroke();
      } else if (cls === 'PRESS') {
        // 나사 누르기: 주황 링 + 아래 화살표 + 나사 머리
        ctx.lineWidth = 14; ctx.strokeStyle = '#f47230'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
        const dy = Math.sin(nowMs / 240) * 6;
        ctx.strokeStyle = '#fb923c'; ctx.lineWidth = 12; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
        ctx.beginPath(); ctx.moveTo(0, -56 + dy); ctx.lineTo(0, 14 + dy); ctx.moveTo(-24, -10 + dy); ctx.lineTo(0, 14 + dy); ctx.lineTo(24, -10 + dy); ctx.stroke();
        ctx.fillStyle = '#d1d5db'; rr(ctx, -40, 34, 80, 14, 6); ctx.fill();
        ctx.fillStyle = '#9ca3af'; rr(ctx, -12, 48, 24, 22, 4); ctx.fill();
      } else if (cls === 'LIFT') {
        // 들기: 청록 링 + 위 화살표 + 판재
        ctx.lineWidth = 14; ctx.strokeStyle = '#00b894'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
        const dy = -Math.sin(nowMs / 280) * 7;
        ctx.strokeStyle = '#34d399'; ctx.lineWidth = 12; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
        ctx.beginPath(); ctx.moveTo(0, 26 + dy); ctx.lineTo(0, -44 + dy); ctx.moveTo(-24, -20 + dy); ctx.lineTo(0, -44 + dy); ctx.lineTo(24, -20 + dy); ctx.stroke();
        ctx.fillStyle = '#d1d5db'; rr(ctx, -50, 40 + dy * 0.4, 100, 16, 6); ctx.fill();
      } else {
        // 렌치 돌리기 (기본)
        ctx.lineWidth = 14; ctx.strokeStyle = '#22c55e'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
        const a = nowMs / 420;
        ctx.lineWidth = 8; ctx.lineCap = 'round'; ctx.strokeStyle = '#3b82f6'; ctx.beginPath(); ctx.arc(0, 0, 82, a, a + 1.9); ctx.stroke();
        const ex = Math.cos(a + 1.9) * 82, ey = Math.sin(a + 1.9) * 82, tx = -Math.sin(a + 1.9), ty = Math.cos(a + 1.9);
        ctx.fillStyle = '#3b82f6'; ctx.beginPath(); ctx.moveTo(ex + tx * 14, ey + ty * 14); ctx.lineTo(ex - ty * 10 - tx * 2, ey + tx * 10 - ty * 2); ctx.lineTo(ex + ty * 10 - tx * 2, ey - tx * 10 - ty * 2); ctx.closePath(); ctx.fill();
        wrenchIcon(ctx, '#cfd4da');
      }
    } else {
      ctx.lineWidth = 12; ctx.strokeStyle = '#3a3d44'; ctx.beginPath(); ctx.arc(0, 0, 104, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#2a2d33'; ctx.beginPath(); ctx.arc(0, 0, 30, 0, Math.PI * 2); ctx.fill();
    }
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

  global.SHViz = { fit, seqColor, inkOn, trackHover, drawStrips, drawScatter, drawTimeline, drawPartner, drawSpark, rr };
})(window);
