// hand3d.js · 엄밀한 실측 기반 3D 물리 재현 (추정 손가락 관절 각도 미사용)
//
// 오직 센서로 직접 측정되는 물리량만 3D 공간에 시각화한다:
//   1) IMU 6축 상보필터 기반 손목·손등 강체 3D 자세 (Roll · Pitch · Yaw)
//   2) 자이로 3×3 공분산 PCA 제1 고유벡터(주 회전축 u₁) + 실측 각속도(ω∥) 토크 원호
//   3) 보조자 캔버스에 숙련자 기준 회전축(u₁_expert) 점선 중첩 + 각도 편차(Δθ) 부채꼴
//   4) 손끝 FSR 4패드의 실측 압력 크기 힘 벡터 화살표 (미연결 채널은 빨간 ×)
//   5) 팔뚝 FMG 4방향 방사 압력 바 + EMG 굽힘/폄 대항 활성 및 손목 잠금(CCI) 링
(function (global) {
  'use strict';
  const D2R = Math.PI / 180;

  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const nrm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const rotX = (v, a) => { const c = Math.cos(a), s = Math.sin(a); return [v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c]; };
  const rotY = (v, a) => { const c = Math.cos(a), s = Math.sin(a); return [v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c]; };
  const rotZ = (v, a) => { const c = Math.cos(a), s = Math.sin(a); return [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]]; };

  const PRESETS = { iso: [-56, 30, 560], top: [0, 82, 620], side: [-90, 8, 540], front: [180, 14, 560] };

  // 고정 기준 손등 강체 프레임 위의 4개 FSR 측정 패드 위치 (중립 해부학 좌표 mm)
  const PAD_POS = {
    T: [-58, 54, -18],
    I: [-30, 134, -8],
    M: [-4, 142, -6],
    R: [20, 134, -7],
    P: [40, 118, -9],
  };

  // 두 캔버스가 공유하는 동기화 카메라
  function createSharedCam() {
    return { az: PRESETS.iso[0], el: PRESETS.iso[1], dist: PRESETS.iso[2], yaw0Exp: 0, yaw0Nov: 0 };
  }

  class PhysHand3D {
    constructor(cv, cam, role) {
      this.cv = cv;
      this.cam = cam;
      this.role = role; // 'expert' | 'novice'
      this.target = [0, 22, 0];
      this._drag(cv);
    }

    _drag(cv) {
      let down = null;
      cv.addEventListener('pointerdown', (e) => {
        down = [e.clientX, e.clientY, this.cam.az, this.cam.el];
        cv.setPointerCapture(e.pointerId);
      });
      cv.addEventListener('pointermove', (e) => {
        if (!down) return;
        this.cam.az = down[2] - (e.clientX - down[0]) * 0.4;
        this.cam.el = Math.max(-15, Math.min(88, down[3] + (e.clientY - down[1]) * 0.3));
      });
      const up = () => { down = null; };
      cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
      cv.addEventListener('wheel', (e) => {
        e.preventDefault();
        this.cam.dist = Math.max(360, Math.min(1200, this.cam.dist * (1 + Math.sign(e.deltaY) * 0.08)));
      }, { passive: false });
    }

    // data: { orient, u1, ghostU1, rUni, omegaPar, tipN, fmgN, emgN, cci, conn, fourth, isWrench }
    render(data) {
      const cv = this.cv, r = cv.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const W = Math.round(r.width * dpr), H = Math.round(r.height * dpr);
      if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
      const ctx = cv.getContext('2d'), w = r.width, h = r.height;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const az = this.cam.az * D2R, el = this.cam.el * D2R, D = this.cam.dist;
      const C = add(this.target, [D * Math.cos(el) * Math.sin(az), -D * Math.cos(el) * Math.cos(az), D * Math.sin(el)]);
      const fwd = nrm(sub(this.target, C)), right = nrm(cross(fwd, [0, 0, 1])), up = cross(right, fwd);
      const f = Math.min(w, h) * 1.62;
      const proj = (P) => {
        const v = sub(P, C), z = Math.max(40, dot(v, fwd));
        return [w / 2 + f * dot(v, right) / z, h / 2 + 16 - f * dot(v, up) / z, z];
      };

      const yaw0 = this.role === 'expert' ? this.cam.yaw0Exp : this.cam.yaw0Nov;
      const o = data.orient;
      const pos = data.posMm || [0, 0, 0];
      const R0 = (v) => rotZ(rotY(rotX(v, o.pitch * D2R), o.roll * D2R), (o.yaw - yaw0) * D2R);
      const R = (v) => add(R0(v), pos);
      const axisColor = this.role === 'expert' ? '#257de0' : '#f47230';

      // 바닥 격자
      ctx.lineWidth = 1;
      for (let x = -200; x <= 200; x += 40) {
        const a = proj([x, -240, -82]), b = proj([x, 180, -82]);
        ctx.strokeStyle = x === 0 ? '#d2d7df' : '#e6e9ee';
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      }
      for (let y = -240; y <= 180; y += 40) {
        const a = proj([-200, y, -82]), b = proj([200, y, -82]);
        ctx.strokeStyle = y === 0 ? '#d2d7df' : '#e6e9ee';
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      }

      const prims = [];
      const line = (a, b, rad, color, alpha, dash, zb) => {
        const A = proj(a), B = proj(b);
        prims.push({ t: 'l', A, B, z: (A[2] + B[2]) / 2 + (zb || 0), w: Math.max(1.2, (rad * 2) * f / ((A[2] + B[2]) / 2)), color, alpha: alpha ?? 1, dash });
      };
      const dotP = (p, rad, fill, stroke, zb) => {
        const P = proj(p);
        prims.push({ t: 'd', P, z: P[2] + (zb || 0), r: Math.max(2, rad * f / P[2]), fill, stroke });
      };
      const arrow3 = (a, b, color, widthPx, label, pos) => {
        const A = proj(a), B = proj(b);
        prims.push({ t: 'arr', A, B, z: (A[2] + B[2]) / 2 - 4, w: widthPx, color, label, pos });
      };

      // 1) 팔뚝 강체 (팔꿈치는 자연스럽게 추종, 손목은 실제 3D 변위 pos 연결)
      const elbow = [pos[0] * 0.25, -210 + pos[1] * 0.25, -4 + pos[2] * 0.35];
      const wrist = add([0, -12, 0], pos);
      const mid = mul(add(elbow, wrist), 0.5);
      const fr = (v) => add(rotY(v, o.roll * D2R * 0.55), mul(pos, 0.55));
      line(elbow, mid, 29, '#ccd2db', 1, null, 2000);
      line(mid, wrist, 23.5, '#ccd2db', 1, null, 2000);
      line(elbow, mid, 27.5, '#eceff3', 1);
      line(mid, wrist, 22, '#eceff3', 1);

      // 팔뚝 FMG 4방향 실측 방사 힘 바
      const ringY = -112;
      for (let k = 0; k < 4; k++) {
        const ang = (45 + 90 * k) * D2R;
        const dir = [Math.cos(ang), 0, Math.sin(ang)];
        const base = fr([dir[0] * 28, ringY, dir[2] * 28]);
        const v = data.fmgN[k] || 0;
        const ok = !data.conn || data.conn['fmg' + (k + 1)] !== false;
        const tip = fr([dir[0] * (28 + 30 * Math.min(1.4, v)), ringY, dir[2] * (28 + 30 * Math.min(1.4, v))]);
        if (ok && v > 0.05) line(base, tip, 4.2, global.SHViz.seqColor(v), 0.92);
        dotP(base, 5.5, ok ? global.SHViz.seqColor(v) : '#dc3c3d', '#fff', -1);
      }

      // EMG 굽힘(손바닥) / 폄(손등) 활성 바 + 손목 잠금(CCI) 링
      const emg1Ok = !data.conn || data.conn.emg1 !== false;
      const emg2Ok = !data.conn || data.conn.emg2 !== false;
      dotP(fr([0, -155, -30]), 6.5, emg1Ok ? global.SHViz.seqColor(data.emgN[0]) : '#dc3c3d', '#fff', -1);
      dotP(fr([0, -155, 30]), 6.5, emg2Ok ? global.SHViz.seqColor(data.emgN[1]) : '#dc3c3d', '#fff', -1);

      // 손목 CCI 잠금 링 (실측 공동수축 세기에 비례한 두께)
      const cci = Math.min(1.2, data.cci || 0);
      const ringSegs = 20;
      const rRad = 27;
      for (let i = 0; i < ringSegs; i++) {
        const a0 = (i / ringSegs) * Math.PI * 2, a1 = ((i + 1) / ringSegs) * Math.PI * 2;
        const p0 = R([rRad * Math.cos(a0), -10, rRad * Math.sin(a0)]);
        const p1 = R([rRad * Math.cos(a1), -10, rRad * Math.sin(a1)]);
        line(p0, p1, 1.5 + 3.2 * cci, cci > 0.18 ? '#257de0' : '#c7cdd6', 0.25 + 0.65 * Math.min(1, cci));
      }

      // 2) 강체 손등·손바닥 플레이트 (관절 추측 없음 · IMU 강체 자세 그대로)
      const plate = [[-36, 4, 0], [-42, 76, 0], [38, 76, 0], [32, 4, 0]].map(R).map(proj);
      prims.push({ t: 'poly', pts: plate, z: plate.reduce((s, p) => s + p[2], 0) / 4 + 25, fill: 'rgba(148,163,184,.24)', stroke: 'rgba(71,85,105,.65)' });

      // 손등 IMU 모듈 (실측 자세 기준점)
      const imuCenter = R([0, 40, 8]);
      const imuP = proj(imuCenter);
      prims.push({ t: 'imu', P: imuP, z: imuP[2] - 6, s: 12 * f / imuP[2], disc: data.conn && data.conn.imu === false });

      // 강체 손목 원점
      dotP(R([0, 0, 0]), 5.5, '#fff', '#334155', -2);

      // 3) 4개 손끝 FSR 측정 패드 + 실측 힘 벡터 화살표 (수직 손바닥 방향)
      const fourthKey = data.fourth === 'R' ? 'R' : 'P';
      const padKeys = ['T', 'I', 'M', fourthKey];
      const connKeys = ['T', 'I', 'M', 'P'];
      const padNames = ['엄지', '검지', '중지', data.fourth === 'R' ? '약지' : '소지'];
      padKeys.forEach((pk, idx) => {
        const localPos = PAD_POS[pk];
        const anchor = [localPos[0] * 0.72, pk === 'T' ? 28 : 76, 0];
        const wAnchor = R(anchor), wPad = R(localPos);
        // 손등 강체 → 패드 위치 기준선 (점선 · 고정 기준 구조)
        line(wAnchor, wPad, 1.6, '#9aa3b2', 0.55, [4, 3]);

        const ok = !data.conn || data.conn[connKeys[idx]] !== false;
        const force = ok ? Math.min(1.4, data.tipN[idx] || 0) : 0;
        if (!ok) {
          dotP(wPad, 6.5, '#dc3c3d', '#fff', -3);
          const P = proj(wPad);
          prims.push({ t: 'lbl', P: [P[0] + 18, P[1] - 10], z: P[2] - 10, txt: `${padNames[idx]} ✕`, color: '#dc3c3d', pill: true });
        } else {
          const haloP = proj(wPad);
          if (force > 0.08) {
            prims.push({ t: 'halo', P: haloP, z: haloP[2] + 0.5, r: (7 + 15 * force) * f / haloP[2], a: Math.min(0.36, 0.08 + force * 0.24), color: axisColor });
            // 실측 FSR 압력 크기 힘 벡터 화살표 (손바닥 안쪽 -Z 방향)
            const vecEnd = R(add(localPos, [0, 0, -(18 + 58 * force)]));
            arrow3(wPad, vecEnd, axisColor, 2.4, force > 0.22 ? `${force.toFixed(2)}` : null, 'below');
          }
          dotP(wPad, 5.5, global.SHViz.seqColor(Math.max(0.10, force)), '#fff', -3);
          const P = proj(wPad);
          const ox = pk === 'T' ? 16 : pk === 'I' ? -18 : pk === 'M' ? -14 : 16;
          prims.push({ t: 'lbl', P: [P[0] + ox, P[1] - 9], z: P[2] - 8, txt: padNames[idx], color: '#4b5361' });
        }
      });

      // 4) 동작별 물리 공구 · 기준점 시각화 (렌치 15 cm 볼트 공전 / 드라이버 Y축 비틀기 / 누르기 / 들기)
      const act = data.action || (data.isWrench ? 'WRENCH' : 'IDLE');
      if (act === 'WRENCH') {
        // 고정 볼트 피벗 + 반경 15 cm 공전 궤적 + 손바닥↔볼트 연결 렌치 자루
        const bolt = data.pivotMm || [0, 150, -18];
        const gripPt = R([0, 46, -18]);
        // 공전 원호 가이드 (반경 150 mm)
        for (let deg = -38; deg < 38; deg += 6) {
          const a0 = deg * D2R, a1 = (deg + 6) * D2R;
          line([bolt[0] - 150 * Math.sin(a0), bolt[1] - 150 * Math.cos(a0), bolt[2]],
               [bolt[0] - 150 * Math.sin(a1), bolt[1] - 150 * Math.cos(a1), bolt[2]], 1.4, '#257de0', 0.35, [4, 4]);
        }
        line(gripPt, bolt, 6.2, '#7c8696', 0.85);
        dotP(bolt, 12, '#64748b', '#1e293b', -2);
        dotP(bolt, 5.5, '#e2e8f0', '#334155', -3);
        const bp = proj(bolt);
        prims.push({ t: 'lbl', P: [bp[0], bp[1] + 20], z: bp[2] - 8, txt: '볼트 축 (r≈15cm)', color: '#1b64be', pill: true });
      } else if (act === 'DRIVER') {
        // 팔뚝 Y축을 따라 뻗은 드라이버 손잡이 + 샤프트 + 나사 끝점
        const handleBack = R([0, 18, -16]), handleFwd = R([0, 74, -16]), shaftTip = R([0, 168, -16]);
        line(handleBack, handleFwd, 10.5, '#7c3aed', 0.72);
        line(handleFwd, shaftTip, 3.4, '#64748b', 0.90);
        dotP(shaftTip, 5.5, '#475569', '#fff', -2);
        const sp = proj(shaftTip);
        prims.push({ t: 'lbl', P: [sp[0], sp[1] + 18], z: sp[2] - 8, txt: '드라이버 축 (r≈3cm)', color: '#6d28d9', pill: true });
      } else if (act === 'PRESS') {
        const screw = [0, 134, -42];
        dotP(screw, 9, '#f47230', '#fff', -1);
        const sp = proj(screw);
        prims.push({ t: 'lbl', P: [sp[0], sp[1] + 18], z: sp[2] - 8, txt: '나사·목심', color: '#c2410c', pill: true });
      } else if (act === 'LIFT') {
        const board = [[-64, 54, -28], [-64, 136, -28], [64, 136, -28], [64, 54, -28]].map(R).map(proj);
        prims.push({ t: 'poly', pts: board, z: board.reduce((s, p) => s + p[2], 0) / 4 + 35, fill: 'rgba(0,184,148,.16)', stroke: 'rgba(0,148,118,.65)' });
      }

      // 5) 실측 3D PCA 주 회전축 u₁ + 각속도(ω∥) 회전 토크 원호
      const u1Local = nrm(data.u1 || [0, 1, 0]);
      const pivot = (act === 'WRENCH' && data.pivotMm) ? data.pivotMm : R([0, 40, 0]);
      const u1World = nrm(R0(mul(u1Local, 100)));

      // 보조자 화면: 숙련자 기준 회전축 점선(Ghost Reference Axis) 중첩
      if (this.role === 'novice' && data.ghostU1) {
        const gLocal = nrm(data.ghostU1);
        const gWorld = nrm(R0(mul(gLocal, 100)));
        const gA = add(pivot, mul(gWorld, -96)), gB = add(pivot, mul(gWorld, 148));
        line(gA, gB, 1.8, '#257de0', 0.62, [6, 4], -8);
        const gTip = proj(gB);
        prims.push({ t: 'lbl', P: [gTip[0] - 8, gTip[1] - 10], z: gTip[2] - 14, txt: '숙련자 기준축', color: '#1b64be', pill: true });
      }

      // 현재 사용자의 실측 PCA 주 회전축 u₁
      const aNeg = add(pivot, mul(u1World, -92)), aPos = add(pivot, mul(u1World, 152));
      arrow3(aNeg, aPos, axisColor, 3.0, `u₁ (R=${(data.rUni || 0).toFixed(2)})`, 'top');

      // 주 회전축 주위 실측 각속도(ω∥) 토크 원호
      const om = data.omegaPar || 0;
      if (Math.abs(om) > 10) {
        // u1World에 수직인 기저 벡터 2개 구성
        const ref = Math.abs(u1World[2]) < 0.85 ? [0, 0, 1] : [1, 0, 0];
        const e1 = nrm(cross(u1World, ref));
        const e2 = nrm(cross(u1World, e1));
        const arcCenter = add(pivot, mul(u1World, 108));
        const arcR = 42;
        const sweep = Math.min(Math.PI * 1.45, (Math.abs(om) / 220) * Math.PI * 1.25);
        const sgn = om >= 0 ? 1 : -1;
        const steps = 16;
        let prevPt = null;
        for (let i = 0; i <= steps; i++) {
          const th = sgn * (i / steps) * sweep;
          const pt = add(arcCenter, add(mul(e1, Math.cos(th) * arcR), mul(e2, Math.sin(th) * arcR)));
          if (prevPt) line(prevPt, pt, 2.5, axisColor, 0.85, null, -6);
          prevPt = pt;
        }
        // 원호 끝 화살표 머리
        const thEnd = sgn * sweep;
        const pEnd = add(arcCenter, add(mul(e1, Math.cos(thEnd) * arcR), mul(e2, Math.sin(thEnd) * arcR)));
        const tang = add(mul(e1, -Math.sin(thEnd) * sgn), mul(e2, Math.cos(thEnd) * sgn));
        arrow3(sub(pEnd, mul(tang, 14)), add(pEnd, mul(tang, 6)), axisColor, 2.8, `${om >= 0 ? '+' : ''}${om.toFixed(0)}°/s`, 'pill');
      }

      // 깊이 정렬 후 그리기
      prims.sort((a, b) => b.z - a.z);
      for (const p of prims) {
        if (p.t === 'l') {
          ctx.save();
          ctx.globalAlpha = p.alpha;
          ctx.strokeStyle = p.color;
          ctx.lineCap = 'round';
          ctx.lineWidth = p.w;
          if (p.dash) ctx.setLineDash(p.dash);
          ctx.beginPath(); ctx.moveTo(p.A[0], p.A[1]); ctx.lineTo(p.B[0], p.B[1]); ctx.stroke();
          ctx.restore();
        } else if (p.t === 'd') {
          ctx.beginPath(); ctx.arc(p.P[0], p.P[1], p.r, 0, Math.PI * 2);
          ctx.fillStyle = p.fill; ctx.fill();
          ctx.lineWidth = 1.8; ctx.strokeStyle = p.stroke; ctx.stroke();
        } else if (p.t === 'halo') {
          ctx.beginPath(); ctx.arc(p.P[0], p.P[1], p.r, 0, Math.PI * 2);
          ctx.fillStyle = p.color === '#257de0' ? `rgba(37,125,224,${p.a})` : `rgba(244,114,48,${p.a})`;
          ctx.fill();
        } else if (p.t === 'poly') {
          ctx.beginPath();
          p.pts.forEach((q, i) => (i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1])));
          ctx.closePath();
          ctx.fillStyle = p.fill; ctx.fill();
          ctx.lineWidth = 1.5; ctx.strokeStyle = p.stroke; ctx.stroke();
        } else if (p.t === 'imu') {
          const s = p.s;
          ctx.fillStyle = p.disc ? 'rgba(254,242,242,.95)' : 'rgba(255,255,255,.94)';
          ctx.strokeStyle = p.disc ? '#dc3c3d' : '#257de0';
          ctx.lineWidth = 2; ctx.setLineDash([4, 3]);
          ctx.beginPath(); ctx.rect(p.P[0] - s, p.P[1] - s * 0.7, s * 2, s * 1.4); ctx.fill(); ctx.stroke(); ctx.setLineDash([]);
          ctx.fillStyle = p.disc ? '#a61b1b' : '#1b64be';
          ctx.font = `700 ${Math.max(9, s * 0.72)}px "IBM Plex Mono", Consolas, monospace`;
          ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.fillText(p.disc ? 'OFF' : 'IMU', p.P[0], p.P[1] + 1);
          ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
        } else if (p.t === 'arr') {
          ctx.strokeStyle = p.color; ctx.fillStyle = p.color; ctx.lineWidth = p.w; ctx.lineCap = 'round';
          ctx.beginPath(); ctx.moveTo(p.A[0], p.A[1]); ctx.lineTo(p.B[0], p.B[1]); ctx.stroke();
          const dx = p.B[0] - p.A[0], dy = p.B[1] - p.A[1], len = Math.hypot(dx, dy) || 1;
          const ux = dx / len, uy = dy / len, hs = 9;
          ctx.beginPath();
          ctx.moveTo(p.B[0], p.B[1]);
          ctx.lineTo(p.B[0] - ux * hs - uy * hs * 0.45, p.B[1] - uy * hs + ux * hs * 0.45);
          ctx.lineTo(p.B[0] - ux * hs + uy * hs * 0.45, p.B[1] - uy * hs - ux * hs * 0.45);
          ctx.closePath(); ctx.fill();
          if (p.label) {
            ctx.font = '700 11px "IBM Plex Mono", Consolas, monospace';
            const tw = ctx.measureText(p.label).width;
            const lx = p.pos === 'below' ? p.B[0] - tw / 2 : p.pos === 'top' ? p.B[0] - tw / 2 : p.B[0] + 8;
            const ly = p.pos === 'below' ? p.B[1] + 13 : p.pos === 'top' ? p.B[1] - 10 : p.B[1] + 4;
            if (p.pos === 'top' || p.pos === 'pill') {
              ctx.fillStyle = 'rgba(255,255,255,.88)';
              global.SHViz.rr(ctx, lx - 4, ly - 11, tw + 8, 16, 5); ctx.fill();
            }
            ctx.fillStyle = p.color;
            ctx.fillText(p.label, lx, ly);
          }
        } else if (p.t === 'lbl') {
          ctx.font = '600 10.5px "Pretendard Variable", "Malgun Gothic", sans-serif';
          const tw = ctx.measureText(p.txt).width;
          if (p.pill) {
            ctx.fillStyle = 'rgba(255,255,255,.88)';
            global.SHViz.rr(ctx, p.P[0] - tw / 2 - 4, p.P[1] - 11, tw + 8, 15, 5); ctx.fill();
          }
          ctx.fillStyle = p.color;
          ctx.textAlign = 'center';
          ctx.fillText(p.txt, p.P[0], p.P[1]);
          ctx.textAlign = 'left';
        }
      }

      // 좌하단 기준 좌표축 + 범례
      const gx = 38, gy = h - 38;
      ctx.font = '600 10.5px "IBM Plex Mono", Consolas, monospace';
      [[1, 0, 0, 'X'], [0, 1, 0, 'Y'], [0, 0, 1, 'Z']].forEach(([x, y, z, n]) => {
        const sx = dot([x, y, z], right), sy = -dot([x, y, z], up);
        ctx.strokeStyle = '#6b7280'; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(gx, gy); ctx.lineTo(gx + sx * 20, gy + sy * 20); ctx.stroke();
        ctx.fillStyle = '#4b5361'; ctx.fillText(n, gx + sx * 26 - 3, gy + sy * 26 + 4);
      });
      ctx.fillStyle = '#6b7280'; ctx.font = '500 10.5px "Pretendard Variable", "Malgun Gothic", sans-serif';
      ctx.fillText('굵은 축 = PCA 회전축 u₁ · 화살표 = 실측 힘 벡터', 78, h - 12);
    }
  }

  global.SHHand = { PhysHand3D, createSharedCam, PRESETS };
})(window);
