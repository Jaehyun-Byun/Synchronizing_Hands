// lab_dev.js · 7동작 시연 전용 쉬운 학습 스튜디오 (실시간 2D 클러스터 맵 + 부드러운 오디오 큐)
(function (global) {
  'use strict';

  // 7동작 물리 특성에 맞춘 3가지 직관 좌표축 보기
  const PLOT_MODES = {
    posture_force: {
      xLbl: '손바닥 방향 (IMU 중력 Gz: 아래 −1  ←  0  →  +1 위) →',
      yLbl: '근력 · 압력 세기 (EMG + FSR) →',
      xMin: -1.1, xMax: 1.1, yMin: 0, yMax: 1.25,
      xVal: (F, S) => {
        if (F && F.grav_z != null) return Math.max(-1.08, Math.min(1.08, F.grav_z));
        if (S && S.grav) return Math.max(-1.08, Math.min(1.08, S.grav[2] || 0));
        return 0;
      },
      yVal: (F, S) => {
        const e = F ? 0.5 * ((F.emg1_rms || 0) + (F.emg2_rms || 0)) : (S ? 0.5 * ((S.norm.emg[0] || 0) + (S.norm.emg[1] || 0)) : 0);
        const f = F ? (F.fmg_mean || 0) : (S ? (S.norm.fmg.reduce((a, b) => a + b, 0) / 4) : 0);
        return Math.max(0, Math.min(1.22, 0.55 * e + 0.45 * f));
      },
      fmtX: (v) => (v >= 0 ? `+${v.toFixed(1)}` : v.toFixed(1)),
      fmtY: (v) => v.toFixed(2),
    },
    rot_force: {
      xLbl: '팔뚝 회전 속도 (순간 자이로 °/s) →',
      yLbl: '근력 · 압력 세기 (EMG + FSR) →',
      xMin: 0, xMax: 240, yMin: 0, yMax: 1.25,
      xVal: (F, S) => Math.max(0, Math.min(236, (F && (F.short_gyro_rms || F.gyro_rms)) || Math.abs((S && S.omega_now) || 0))),
      yVal: (F, S) => {
        const e = F ? 0.5 * ((F.emg1_rms || 0) + (F.emg2_rms || 0)) : (S ? 0.5 * ((S.norm.emg[0] || 0) + (S.norm.emg[1] || 0)) : 0);
        const f = F ? (F.fmg_mean || 0) : (S ? (S.norm.fmg.reduce((a, b) => a + b, 0) / 4) : 0);
        return Math.max(0, Math.min(1.22, 0.55 * e + 0.45 * f));
      },
      fmtX: (v) => `${Math.round(v)}°`,
      fmtY: (v) => v.toFixed(2),
    },
    emg_pair: {
      xLbl: '손바닥 폄근 EMG1 →',
      yLbl: '손등 굽힘근 EMG2 →',
      xMin: 0, xMax: 1.45, yMin: 0, yMax: 1.45,
      xVal: (F, S) => Math.max(0, Math.min(1.42, (F && F.emg1_rms != null) ? F.emg1_rms : ((S && S.norm.emg[0]) || 0))),
      yVal: (F, S) => Math.max(0, Math.min(1.42, (F && F.emg2_rms != null) ? F.emg2_rms : ((S && S.norm.emg[1]) || 0))),
      fmtX: (v) => v.toFixed(2),
      fmtY: (v) => v.toFixed(2),
    },
  };

  // 부드러운 Web Audio 타이머 알림음 (손을 보면서 녹화할 때 귀로 바로 인지)
  let audioCtx = null;
  function playTone(freq, durMs, vol) {
    try {
      const AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return;
      if (!audioCtx) audioCtx = new AC();
      if (audioCtx.state === 'suspended') audioCtx.resume();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq || 660;
      gain.gain.setValueAtTime(vol || 0.08, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + (durMs || 110) / 1000);
      osc.connect(gain); gain.connect(audioCtx.destination);
      osc.start(); osc.stop(audioCtx.currentTime + (durMs || 110) / 1000);
    } catch { /* ignore autoplay restriction */ }
  }

  function createLabPlotter() {
    const stamped = []; // { label, sub, F, Sgrav, guard }
    const liveTrail = [];
    let lastRecKey = '';
    let recStartMs = 0;
    let lastStampMs = 0;
    let mode = 'posture_force';

    return {
      setMode(m) { if (PLOT_MODES[m]) mode = m; },
      getMode() { return mode; },
      clear() { stamped.length = 0; liveTrail.length = 0; lastRecKey = ''; },
      clearLabel(lbl) {
        for (let i = stamped.length - 1; i >= 0; i--) {
          if (stamped[i].label === lbl) stamped.splice(i, 1);
        }
      },
      count() { return stamped.length; },
      feed(state) {
        if (!state || state.source === 'idle') return;
        const F = (state.infer && state.infer.features) || null;
        const snap = {
          emg1_rms: (F && F.emg1_rms != null) ? F.emg1_rms : (state.norm.emg[0] || 0),
          emg2_rms: (F && F.emg2_rms != null) ? F.emg2_rms : (state.norm.emg[1] || 0),
          fmg_mean: (F && F.fmg_mean != null) ? F.fmg_mean : (state.norm.fmg.reduce((a, b) => a + b, 0) / 4),
          grav_z: (F && F.grav_z != null) ? F.grav_z : ((state.grav && state.grav[2]) || 0),
          short_gyro_rms: (F && F.short_gyro_rms != null) ? F.short_gyro_rms : Math.abs(state.omega_now || 0),
          gyro_rms: (F && F.gyro_rms != null) ? F.gyro_rms : Math.abs(state.omega_now || 0),
        };
        const now = performance.now();
        liveTrail.push(snap);
        if (liveTrail.length > 30) liveTrail.shift();

        const rec = state.recording || {};
        if (rec.active && rec.label) {
          const rk = `${rec.label}:${rec.sublabel}:${rec.block_id}`;
          if (rk !== lastRecKey) { lastRecKey = rk; recStartMs = now; }
          if (now - lastStampMs >= 95) {
            lastStampMs = now;
            const inGuard = (now - recStartMs) < 800; // demo7 앞 0.8초 전환 보호 구간
            stamped.push({ label: rec.label, sub: rec.sublabel || rec.label, F: snap, guard: inGuard });
            if (stamped.length > 2200) stamped.shift();
          }
        } else {
          lastRecKey = '';
        }
      },
      isInGuard(state) {
        const rec = state && state.recording;
        if (!rec || !rec.active || !lastRecKey) return false;
        return (performance.now() - recStartMs) < 800;
      },
      guardRemainS(state) {
        const rec = state && state.recording;
        if (!rec || !rec.active || !lastRecKey) return 0;
        return Math.max(0, (800 - (performance.now() - recStartMs)) / 1000);
      },
      draw(cv, state) {
        const V = global.SHViz, SH = global.SH;
        if (!V || !SH) return;
        const g = V.fit(cv); if (!g) return;
        const { ctx, w, h } = g;
        const pm = PLOT_MODES[mode];
        const L = 52, R = 16, T = 16, B = 36;
        const x0 = L, x1 = w - R, y0 = T, y1 = h - B, pw = x1 - x0, ph = y1 - y0;
        const X = (v) => x0 + ((Math.max(pm.xMin, Math.min(pm.xMax, v)) - pm.xMin) / (pm.xMax - pm.xMin)) * pw;
        const Y = (v) => y1 - ((Math.max(pm.yMin, Math.min(pm.yMax, v)) - pm.yMin) / (pm.yMax - pm.yMin)) * ph;

        const MONO = '500 10.5px "IBM Plex Mono", ui-monospace, Consolas, monospace';
        const SANS = (sz, wt) => `${wt || 500} ${sz}px "Pretendard Variable", "Malgun Gothic", sans-serif`;

        // 격자
        ctx.font = MONO; ctx.fillStyle = '#7b8391'; ctx.textBaseline = 'middle';
        for (let k = 0; k <= 4; k++) {
          const vx = pm.xMin + ((pm.xMax - pm.xMin) * k) / 4;
          const vy = pm.yMin + ((pm.yMax - pm.yMin) * k) / 4;
          ctx.strokeStyle = (Math.abs(vx) < 0.01 && pm.xMin < 0) ? '#cbd5e1' : '#eceef2';
          ctx.beginPath(); ctx.moveTo(X(vx) + 0.5, y0); ctx.lineTo(X(vx) + 0.5, y1); ctx.stroke();
          ctx.strokeStyle = '#eceef2';
          ctx.beginPath(); ctx.moveTo(x0, Y(vy) + 0.5); ctx.lineTo(x1, Y(vy) + 0.5); ctx.stroke();
          ctx.textAlign = 'center'; ctx.fillText(pm.fmtX(vx), X(vx), y1 + 12);
          ctx.textAlign = 'right'; ctx.fillText(pm.fmtY(vy), x0 - 6, Y(vy));
        }
        ctx.textAlign = 'left';
        ctx.strokeStyle = '#cdd2db';
        ctx.beginPath(); ctx.moveTo(x0, y1 + 0.5); ctx.lineTo(x1, y1 + 0.5); ctx.moveTo(x0 + 0.5, y0); ctx.lineTo(x0 + 0.5, y1); ctx.stroke();

        // 축 라벨
        ctx.fillStyle = '#4b5361'; ctx.font = SANS(11.5, 600); ctx.textAlign = 'center';
        ctx.fillText(pm.xLbl, x0 + pw / 2, h - 6);
        ctx.save(); ctx.translate(12, y0 + ph / 2); ctx.rotate(-Math.PI / 2);
        ctx.fillText(pm.yLbl, 0, 0); ctx.restore();
        ctx.textAlign = 'left';

        // 저장된 모델 분포 옅게 표시 (아직 이번 세션 점이 없을 때)
        if (stamped.length === 0 && state && state.scatter_points && state.scatter_points.length) {
          for (const p of state.scatter_points) {
            let px = p.x, py = p.y;
            if (mode === 'posture_force' && p.gz != null) { px = p.gz; py = p.y; }
            else if (mode === 'emg_pair' && p.e1 != null) { px = p.e1; py = p.e2; }
            else if (mode === 'rot_force') { px = p.x * 200; py = p.y; }
            ctx.beginPath(); ctx.arc(X(px), Y(py), 2.8, 0, Math.PI * 2);
            ctx.fillStyle = SH.CLASS_HEX[p.c] || '#9aa3b2';
            ctx.globalAlpha = 0.28; ctx.fill(); ctx.globalAlpha = 1;
          }
        }

        // 이번에 녹화된 실제 좌표 점 + 클래스별 중심 타원
        const byCls = {};
        for (const p of stamped) {
          const px = pm.xVal(p.F, state), py = pm.yVal(p.F, state);
          const col = SH.CLASS_HEX[p.label] || '#6b7280';
          if (p.guard) {
            ctx.beginPath(); ctx.arc(X(px), Y(py), 3.0, 0, Math.PI * 2);
            ctx.strokeStyle = col; ctx.globalAlpha = 0.3; ctx.lineWidth = 1.1; ctx.stroke(); ctx.globalAlpha = 1;
          } else {
            ctx.beginPath(); ctx.arc(X(px), Y(py), 3.8, 0, Math.PI * 2);
            ctx.fillStyle = col; ctx.globalAlpha = 0.82; ctx.fill(); ctx.globalAlpha = 1;
            (byCls[p.label] = byCls[p.label] || []).push([px, py]);
          }
        }

        for (const [cls, pts] of Object.entries(byCls)) {
          if (pts.length < 4) continue;
          const col = SH.CLASS_HEX[cls] || '#6b7280';
          const mx = pts.reduce((a, b) => a + b[0], 0) / pts.length;
          const my = pts.reduce((a, b) => a + b[1], 0) / pts.length;
          const sx = Math.max((pm.xMax - pm.xMin) * 0.04, Math.sqrt(pts.reduce((a, b) => a + (b[0] - mx) ** 2, 0) / pts.length) * 1.45);
          const sy = Math.max((pm.yMax - pm.yMin) * 0.04, Math.sqrt(pts.reduce((a, b) => a + (b[1] - my) ** 2, 0) / pts.length) * 1.45);
          const rx = (sx / (pm.xMax - pm.xMin)) * pw;
          const ry = (sy / (pm.yMax - pm.yMin)) * ph;
          ctx.save();
          ctx.beginPath(); ctx.ellipse(X(mx), Y(my), rx, ry, 0, 0, Math.PI * 2);
          ctx.fillStyle = col; ctx.globalAlpha = 0.11; ctx.fill();
          ctx.globalAlpha = 0.72; ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.setLineDash([4, 3]); ctx.stroke();
          ctx.restore();

          const lbl = (SH.CLASS_INFO[cls] && SH.CLASS_INFO[cls].short) || cls;
          ctx.font = SANS(11, 700);
          const tw = ctx.measureText(lbl).width;
          const lx = Math.max(x0 + tw / 2 + 6, Math.min(x1 - tw / 2 - 6, X(mx)));
          const ly = Math.max(y0 + 12, Y(my) - ry - 10);
          ctx.fillStyle = 'rgba(255,255,255,0.92)';
          V.rr(ctx, lx - tw / 2 - 5, ly - 8, tw + 10, 16, 5); ctx.fill();
          ctx.fillStyle = col; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.fillText(lbl, lx, ly);
        }
        ctx.textAlign = 'left';

        // 실시간 궤적 + 현재 손 위치 점
        if (liveTrail.length > 0 && state && state.source !== 'idle') {
          for (let i = 1; i < liveTrail.length; i++) {
            const p0 = liveTrail[i - 1], p1 = liveTrail[i];
            ctx.strokeStyle = `rgba(21,23,28,${0.08 + 0.45 * i / liveTrail.length})`; ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(X(pm.xVal(p0, state)), Y(pm.yVal(p0, state)));
            ctx.lineTo(X(pm.xVal(p1, state)), Y(pm.yVal(p1, state)));
            ctx.stroke();
          }
          const cur = liveTrail[liveTrail.length - 1];
          const cx = X(pm.xVal(cur, state)), cy = Y(pm.yVal(cur, state));
          const rec = state.recording || {};
          const dotCol = (rec.active && rec.label) ? (SH.CLASS_HEX[rec.label] || '#dc3c3d') : '#15171c';
          if (rec.active) {
            ctx.beginPath(); ctx.arc(cx, cy, 13, 0, Math.PI * 2);
            ctx.fillStyle = dotCol; ctx.globalAlpha = 0.20; ctx.fill(); ctx.globalAlpha = 1;
          }
          ctx.beginPath(); ctx.arc(cx, cy, 7.5, 0, Math.PI * 2);
          ctx.fillStyle = dotCol; ctx.fill();
          ctx.lineWidth = 2.4; ctx.strokeStyle = '#fff'; ctx.stroke();
          ctx.beginPath(); ctx.arc(cx, cy, 10, 0, Math.PI * 2);
          ctx.lineWidth = 1.2; ctx.strokeStyle = '#15171c'; ctx.stroke();
        } else if (stamped.length === 0) {
          ctx.fillStyle = '#8a919e'; ctx.font = SANS(12, 500); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.fillText('왼쪽 동작 카드를 눌러 녹화하면', x0 + pw / 2, y0 + ph / 2 - 10);
          ctx.fillText('7개 동작 점들이 색깔별로 모입니다', x0 + pw / 2, y0 + ph / 2 + 10);
          ctx.textAlign = 'left';
        }
      },
    };
  }

  global.SHLab = { PLOT_MODES, createLabPlotter, playTone };
})(window);
