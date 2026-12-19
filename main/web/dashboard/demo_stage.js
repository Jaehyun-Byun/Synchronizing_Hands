// demo_stage.js · Synchronizing Hands 3대 시연 무대 렌더러
// 1) drawAssistant        : 동작 학습 (4가지 동작 · 7상태) 가상 보조자
// 2) drawFatigueAssistant : 근피로 전달 (누적 부하 · 근열감 · 6–12Hz 떨림 · 교대 알림)
// 3) drawCoachScene       : 암묵지 교정 ("날 따라해봐요" 숙련자 기준 vs 보조자 오류·교정)
// 4) drawWatchStage       : 대형 GC9A01 원형 손목 시계 디스플레이 미러
(function (global) {
  'use strict';
  const V = global.SHViz;
  const { CLASS_HEX, CLASS_INFO } = global.SH;

  const SANS = (px, w) => `${w || 600} ${px}px "Pretendard Variable", Pretendard, "Malgun Gothic", sans-serif`;
  const MONO = (px, w) => `${w || 600} ${px}px "IBM Plex Mono", ui-monospace, Consolas, monospace`;

  const anim = { forearmAng: 0.08, activeMix: 0 };
  const lerp = (a, b, t) => a + (b - a) * t;

  // ───────── 공통 부품: 세련된 스튜디오 보조자/숙련자 상체 + 장비 풀셋 ─────────
  function drawStudioBackdrop(ctx, w, h, tintHex, intensity) {
    const bg = ctx.createRadialGradient(w * 0.58, h * 0.44, 18, w * 0.5, h * 0.5, Math.max(w, h) * 0.78);
    bg.addColorStop(0, intensity > 0.05 ? (tintHex + '1a') : '#f8fafc');
    bg.addColorStop(0.65, '#f4f7fb');
    bg.addColorStop(1, '#eaf0f7');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // 은은한 스튜디오 바닥 그리드 라인
    ctx.strokeStyle = 'rgba(148,163,184,0.12)';
    ctx.lineWidth = 1;
    for (let x = 24; x < w; x += 36) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
    }
    for (let y = 24; y < h; y += 36) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
  }

  function drawCalloutPill(ctx, ax, ay, bx, by, title, sub, accent, alignRight) {
    sub = ''; // 화면 글자 최소화
    ctx.save();
    ctx.strokeStyle = accent || '#64748b';
    ctx.lineWidth = 1.6;
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = accent || '#64748b';
    ctx.beginPath(); ctx.arc(ax, ay, 4.2, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.5; ctx.stroke();

    ctx.font = SANS(11.2, 800);
    const w1 = ctx.measureText(title).width;
    ctx.font = SANS(10, 600);
    const w2 = sub ? ctx.measureText(sub).width : 0;
    const bw = Math.max(w1, w2) + 22;
    const bh = sub ? 38 : 24;
    const rx = alignRight ? (bx - bw) : bx;
    const ry = by - bh / 2;

    ctx.shadowColor = 'rgba(15,23,42,0.10)';
    ctx.shadowBlur = 10; ctx.shadowOffsetY = 3;
    ctx.fillStyle = 'rgba(255,255,255,0.96)';
    V.rr(ctx, rx, ry, bw, bh, 9); ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.strokeStyle = accent ? (accent + '66') : '#cbd5e1';
    ctx.lineWidth = 1.4;
    V.rr(ctx, rx, ry, bw, bh, 9); ctx.stroke();

    ctx.fillStyle = accent || '#0f172a';
    ctx.font = SANS(11.2, 800); ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    ctx.fillText(title, rx + 11, ry + (sub ? 13 : 12));
    if (sub) {
      ctx.fillStyle = '#475569';
      ctx.font = SANS(9.8, 600);
      ctx.fillText(sub, rx + 11, ry + 27);
    }
    ctx.restore();
  }

  // 세련된 인체 상체 + 삼두 MCU + 팔뚝 암밴드 + 손목 시계 그리기 (손 그리기 콜백 지원)
  function drawWearableHuman(ctx, cfg) {
    const {
      nowMs = 0,
      shirtTop = '#1e293b',
      shirtBot = '#0f172a',
      accent = '#10b981',
      forearmAng = 0.05,
      tremorX = 0,
      tremorY = 0,
      muscleHeat = 0,     // 0(정상) ~ 1(빨간 과긴장/피로)
      muscleTension = false,
      emgLevel = 0.2,
      fsrLevel = 0.2,
      vibOn = false,
      vibColor = '#257de0',
      watchColor = '#10b981',
      sweat = false,
      drawHandFn = null,
    } = cfg;

    const breath = cfg.still ? 0 : Math.sin(nowMs / 1200) * 1.8;
    const shX = 148, shY = 178 + breath * 0.4;
    const elX = 190, elY = 294 + breath * 0.45;

    // ── 1. 사람 머리 · 목 · 상체 (세련된 에디토리얼 톤) ──
    // 뒤쪽 그림자
    ctx.save();
    ctx.fillStyle = 'rgba(15,23,42,0.06)';
    ctx.beginPath(); ctx.ellipse(116, 424, 86, 12, 0, 0, Math.PI * 2); ctx.fill();

    // 목
    const neckGrad = ctx.createLinearGradient(86, 108, 124, 150);
    neckGrad.addColorStop(0, '#f3d8c3');
    neckGrad.addColorStop(1, '#e1bba0');
    ctx.fillStyle = neckGrad;
    ctx.strokeStyle = '#cfa789'; ctx.lineWidth = 1.4;
    V.rr(ctx, 88, 106 + breath * 0.3, 34, 44, 12); ctx.fill(); ctx.stroke();

    // 머리 (자연스러운 옆모습 + 세련된 헤어 실루엣)
    const headGrad = ctx.createRadialGradient(110, 68 + breath * 0.3, 6, 104, 78 + breath * 0.3, 42);
    headGrad.addColorStop(0, '#fae7d7');
    headGrad.addColorStop(1, '#e7c5ac');
    ctx.fillStyle = headGrad;
    ctx.beginPath(); ctx.arc(105, 78 + breath * 0.3, 37, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

    // 모던 헤어캡 (깔끔한 옆모습 스타일)
    ctx.fillStyle = '#1e293b';
    ctx.beginPath();
    ctx.arc(102, 74 + breath * 0.3, 38.5, Math.PI * 0.85, Math.PI * 1.98);
    ctx.quadraticCurveTo(132, 52 + breath * 0.3, 106, 56 + breath * 0.3);
    ctx.quadraticCurveTo(84, 62 + breath * 0.3, 72, 92 + breath * 0.3);
    ctx.closePath();
    ctx.fill();

    // 자연스러운 귀 & 시선(눈)
    ctx.fillStyle = '#ecc9b0';
    ctx.beginPath(); ctx.arc(88, 84 + breath * 0.3, 6, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#1e293b';
    ctx.beginPath(); ctx.arc(128, 76 + breath * 0.3, 2.8, 0, Math.PI * 2); ctx.fill();
    // 집중하는 눈썹
    ctx.strokeStyle = '#334155'; ctx.lineWidth = 1.8; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(123, 69 + breath * 0.3); ctx.lineTo(133, 70 + breath * 0.3); ctx.stroke();

    // 근피로 극심 시 이마 옆 작은 땀방울 1개 (직관적 휴먼 큐)
    if (sweat) {
      const sy = ((nowMs / 18) % 14);
      ctx.fillStyle = '#38bdf8';
      ctx.globalAlpha = 1 - sy / 16;
      ctx.beginPath();
      ctx.moveTo(136, 58 + sy);
      ctx.quadraticCurveTo(141, 66 + sy, 136, 68 + sy);
      ctx.quadraticCurveTo(131, 66 + sy, 136, 58 + sy);
      ctx.fill();
      ctx.globalAlpha = 1;
    }

    // 상체 테크 셔츠 (입체 그라디언트 + 어깨 라인)
    const torsoGrad = ctx.createLinearGradient(44, 146, 186, 420);
    torsoGrad.addColorStop(0, shirtTop);
    torsoGrad.addColorStop(1, shirtBot);
    ctx.fillStyle = torsoGrad;
    ctx.beginPath();
    ctx.moveTo(42, 422);
    ctx.lineTo(42, 200 + breath * 0.4);
    ctx.quadraticCurveTo(44, 150 + breath * 0.4, 98, 145 + breath * 0.4);
    ctx.lineTo(148, 148 + breath * 0.4);
    ctx.quadraticCurveTo(186, 154 + breath * 0.4, 188, 202 + breath * 0.4);
    ctx.lineTo(188, 422);
    ctx.closePath();
    ctx.fill();

    // 칼라 디테일 & 은은한 가슴 포인트 스트라이프
    ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(108, 147 + breath * 0.4, 22, 0.15, Math.PI - 0.15); ctx.stroke();
    ctx.fillStyle = accent; ctx.globalAlpha = 0.85;
    V.rr(ctx, 142, 188 + breath * 0.4, 24, 4, 2); ctx.fill();
    ctx.globalAlpha = 1;

    // ── 2. 상완(삼두) + PLA MCU·배터리 케이스 ──
    const uaAng = Math.atan2(elY - shY, elX - shX);
    const uaLen = Math.hypot(elX - shX, elY - shY);

    ctx.save();
    ctx.translate(shX, shY);
    ctx.rotate(uaAng);

    // 반팔 소매
    ctx.fillStyle = shirtTop;
    V.rr(ctx, -22, -30, 56, 60, 22); ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.14)'; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(32, -28); ctx.lineTo(32, 28); ctx.stroke();

    // 상완 피부
    const uaSkin = ctx.createLinearGradient(0, -24, 0, 24);
    uaSkin.addColorStop(0, '#f6decb');
    uaSkin.addColorStop(1, '#e1baa0');
    ctx.fillStyle = uaSkin;
    ctx.strokeStyle = '#cfa789'; ctx.lineWidth = 1.4;
    V.rr(ctx, 24, -22, uaLen - 18, 44, 20); ctx.fill(); ctx.stroke();

    // ① 삼두 벨크로 스트랩 + PLA ESP32 MCU & 배터리 케이스
    ctx.fillStyle = '#1e293b';
    V.rr(ctx, 50, -25, 22, 50, 5); ctx.fill();
    // 케이스 본체 (위쪽 바깥면 장착)
    ctx.shadowColor = 'rgba(15,23,42,0.22)'; ctx.shadowBlur = 8; ctx.shadowOffsetY = 2;
    ctx.fillStyle = '#0f172a'; ctx.strokeStyle = '#475569'; ctx.lineWidth = 1.4;
    V.rr(ctx, 43, -38, 36, 22, 6); ctx.fill(); ctx.stroke();
    ctx.shadowColor = 'transparent';
    // 옆 배터리 포켓 실루엣
    ctx.fillStyle = '#334155';
    V.rr(ctx, 47, -34, 15, 14, 3); ctx.fill();
    // 상태 LED (동기화 시 초록/악센트, 경고 시 빨강)
    const ledPulse = 0.65 + 0.35 * Math.sin(nowMs / 240);
    ctx.fillStyle = vibOn ? vibColor : '#10b981';
    ctx.globalAlpha = ledPulse;
    ctx.beginPath(); ctx.arc(71, -27, 3.2, 0, Math.PI * 2); ctx.fill();
    ctx.globalAlpha = 1;
    ctx.restore();

    // 상완 -> 팔뚝 연결선 (은은한 케이블 1가닥)
    ctx.strokeStyle = '#475569'; ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.moveTo(shX + Math.cos(uaAng) * 62 + 12, shY + Math.sin(uaAng) * 62 - 14);
    ctx.quadraticCurveTo(elX + 26, elY - 26, elX + Math.cos(forearmAng) * 44, elY + Math.sin(forearmAng) * 44 - 16);
    ctx.stroke();

    // ── 3. 팔뚝(전완) + TPU 암밴드 + 손목 시계 + 손 ──
    ctx.save();
    ctx.translate(elX + tremorX, elY + tremorY);
    ctx.rotate(forearmAng);

    // 팔꿈치 관절 둥근 연결
    ctx.fillStyle = '#ecc9b0';
    ctx.beginPath(); ctx.arc(0, 0, 21, 0, Math.PI * 2); ctx.fill();

    // 전완 피부 (팔꿈치 21px -> 손목 15px 테이퍼링으로 훨씬 자연스럽게!)
    const faSkin = ctx.createLinearGradient(0, -21, 0, 21);
    faSkin.addColorStop(0, '#f7e1cf');
    faSkin.addColorStop(1, '#e1baa0');
    ctx.fillStyle = faSkin;
    ctx.strokeStyle = '#cfa789'; ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(0, -21);
    ctx.lineTo(154, -15);
    ctx.quadraticCurveTo(164, 0, 154, 15);
    ctx.lineTo(0, 21);
    ctx.closePath();
    ctx.fill(); ctx.stroke();

    // 근피로 / 과긴장 시 팔뚝 내부 근육 열감(Heat Glow) 표시!
    if (muscleHeat > 0.05) {
      const hCol = muscleHeat >= 0.72 ? '#ef4444' : '#f59e0b';
      const mg = ctx.createRadialGradient(64, 0, 4, 64, 0, 46);
      mg.addColorStop(0, hCol + Math.round(Math.min(0.65, muscleHeat * 0.65) * 255).toString(16).padStart(2, '0'));
      mg.addColorStop(1, 'rgba(239,68,68,0)');
      ctx.fillStyle = mg;
      V.rr(ctx, 22, -20, 88, 40, 14); ctx.fill();
    }

    // ② 팔뚝 TPU 암밴드 (민트/에메랄드 95A 밴드 + 실시간 센서 패드!)
    const bandBorder = muscleTension ? '#ef4444' : (muscleHeat >= 0.75 ? '#ef4444' : '#059669');
    const bandFill = muscleTension ? '#fee2e2' : (muscleHeat >= 0.75 ? '#fef2f2' : '#d1fae5');
    ctx.fillStyle = bandFill;
    ctx.strokeStyle = bandBorder;
    ctx.lineWidth = muscleTension ? 2.4 : 1.8;
    V.rr(ctx, 38, -22, 54, 44, 10); ctx.fill(); ctx.stroke();

    // 암밴드 EMG1(상단) · EMG2(하단) 바 — 과긴장 시 빨갛게 번쩍!
    const eCol = muscleTension ? '#dc2626' : (muscleHeat >= 0.7 ? '#ef4444' : (emgLevel > 0.35 ? '#2563eb' : '#059669'));
    ctx.fillStyle = eCol;
    V.rr(ctx, 48, -17, 34, 7.5, 3.5); ctx.fill();
    V.rr(ctx, 48, 9.5, 34, 7.5, 3.5); ctx.fill();
    // 중앙 IMU 칩 + FSR 점 2개
    ctx.fillStyle = '#0ea5e9';
    V.rr(ctx, 59, -5.5, 12, 11, 2.5); ctx.fill();
    ctx.fillStyle = fsrLevel > 0.3 ? '#f97316' : '#0d9488';
    ctx.beginPath(); ctx.arc(49, 0, 3.2, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(81, 0, 3.2, 0, Math.PI * 2); ctx.fill();

    // 과긴장 펄스 파형 (근육 경직 시각화)
    if (muscleTension) {
      const p = (nowMs % 1800) / 1800;
      ctx.strokeStyle = `rgba(220,38,38,${(1 - p) * 0.3})`;
      ctx.lineWidth = 1.6;
      V.rr(ctx, 35 - p * 4, -25 - p * 3, 60 + p * 8, 50 + p * 6, 12); ctx.stroke();
    }

    // ③ 손목 시계 (GC9A01 원형 디스플레이 + 진동 파동!)
    const wx = 136, wy = 0;
    ctx.fillStyle = '#1e293b';
    V.rr(ctx, wx - 8, -17, 16, 34, 4); ctx.fill();
    // 원형 시계 베젤 + 미니 화면
    ctx.shadowColor = 'rgba(15,23,42,0.28)'; ctx.shadowBlur = 7; ctx.shadowOffsetY = 2;
    ctx.fillStyle = '#334155';
    ctx.beginPath(); ctx.arc(wx, wy, 14.5, 0, Math.PI * 2); ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.fillStyle = '#090d16';
    ctx.beginPath(); ctx.arc(wx, wy, 11.5, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = watchColor; ctx.lineWidth = 2.6;
    ctx.beginPath(); ctx.arc(wx, wy, 8.2, 0, Math.PI * 2); ctx.stroke();
    ctx.fillStyle = watchColor;
    ctx.beginPath(); ctx.arc(wx, wy, 3.0, 0, Math.PI * 2); ctx.fill();

    // 진동 파동 (vibOn일 때 손목에서 바깥으로 퍼짐)
    if (vibOn) {
      for (let k = 0; k < 2; k++) {
        const vp = ((nowMs / 900) + k * 0.5) % 1;
        ctx.strokeStyle = vibColor;
        ctx.globalAlpha = (1 - vp) * 0.72;
        ctx.lineWidth = 2.2;
        ctx.beginPath(); ctx.arc(wx, wy, 16 + vp * 26, -0.95, 0.95); ctx.stroke();
        ctx.beginPath(); ctx.arc(wx, wy, 16 + vp * 26, Math.PI - 0.95, Math.PI + 0.95); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    // ④ 손 + 동작별 도구/포즈 콜백 (좌표 원점 = 손목 끝 (156, 0))
    ctx.save();
    ctx.translate(156, 0);
    if (drawHandFn) drawHandFn(ctx);
    ctx.restore();

    ctx.restore(); // forearm
    ctx.restore(); // overall

    return { shX, shY, elX, elY, forearmAng };
  }

  // ───────── 공통 손 모양 도우미 ─────────
  function drawRelaxedHand(ctx) {
    ctx.fillStyle = '#f3d7c2'; ctx.strokeStyle = '#c89f80'; ctx.lineWidth = 1.4;
    V.rr(ctx, -2, -14, 38, 28, 12); ctx.fill(); ctx.stroke();
    for (let i = 0; i < 4; i++) {
      V.rr(ctx, 28, -12 + i * 6.5, 22 - Math.abs(i - 1.5) * 2.5, 5.5, 2.8); ctx.fill(); ctx.stroke();
    }
    V.rr(ctx, 8, -20, 20, 8, 4); ctx.fill(); ctx.stroke();
  }
  // 검은 작업 장갑을 낀 손
  function drawGloveHand(ctx) {
    ctx.fillStyle = '#111827'; ctx.strokeStyle = '#4b5563'; ctx.lineWidth = 1.4;
    V.rr(ctx, -2, -14, 38, 28, 12); ctx.fill(); ctx.stroke();
    for (let i = 0; i < 4; i++) {
      V.rr(ctx, 28, -12 + i * 6.5, 22 - Math.abs(i - 1.5) * 2.5, 5.5, 2.8); ctx.fill(); ctx.stroke();
    }
    V.rr(ctx, 8, -20, 20, 8, 4); ctx.fill(); ctx.stroke();
    // 손목 밴드
    ctx.fillStyle = '#1f2937';
    V.rr(ctx, -6, -15, 9, 30, 3); ctx.fill(); ctx.stroke();
  }


  function drawScrewdriverHand(ctx, nowMs, opts) {
    const { wobble = 0, loose = false, slip = false, speed = 1 } = opts || {};
    const twist = Math.sin(nowMs / (160 / Math.max(0.4, speed))) * 0.16;
    const slipOff = slip ? Math.sin(nowMs / 160) * 1.2 : 0;

    ctx.save();
    ctx.rotate(wobble);

    // 손바닥
    ctx.fillStyle = '#f3d7c2'; ctx.strokeStyle = '#c89f80'; ctx.lineWidth = 1.4;
    V.rr(ctx, -2, -16, 36, 32, 12); ctx.fill(); ctx.stroke();

    // 드라이버 손잡이 + 금속 축 + 십자 팁 (손잡이를 감싸 쥠)
    ctx.save();
    ctx.translate(22, slipOff * 0.4);
    ctx.rotate(twist * (slip ? 0.8 : 1));
    // 손잡이 (보라/파랑 인체공학 그립)
    const hGrad = ctx.createLinearGradient(0, -13, 0, 13);
    hGrad.addColorStop(0, '#8b5cf6');
    hGrad.addColorStop(0.5, '#6d28d9');
    hGrad.addColorStop(1, '#4c1d95');
    ctx.fillStyle = hGrad;
    V.rr(ctx, -6, -12, 48, 24, 9); ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    V.rr(ctx, 2, -8, 32, 4, 2); ctx.fill();
    // 금속 축
    const sGrad = ctx.createLinearGradient(0, -4, 0, 4);
    sGrad.addColorStop(0, '#f1f5f9'); sGrad.addColorStop(1, '#94a3b8');
    ctx.fillStyle = sGrad;
    V.rr(ctx, 42, -3.5, 62, 7, 2); ctx.fill();
    // 팁
    ctx.fillStyle = '#475569';
    V.rr(ctx, 102, -5.5, 10, 11, 2); ctx.fill();
    ctx.restore();

    // 감싸 쥔 손가락 (loose면 살짝 벌어짐!)
    const gap = loose ? 2 : 0;
    ctx.fillStyle = '#f5dac6'; ctx.strokeStyle = '#c89f80'; ctx.lineWidth = 1.3;
    for (let i = 0; i < 4; i++) {
      V.rr(ctx, 16 + i * 7.2, -15 - gap, 8.2, 13, 4); ctx.fill(); ctx.stroke();
    }
    V.rr(ctx, 12, 6 + gap, 22, 9.5, 4.5); ctx.fill(); ctx.stroke();

    // 회전 화살표 (정상일 때 보라/초록, 미끄러짐일 때 주황 점선)
    ctx.strokeStyle = slip ? '#f59e0b' : '#7c3aed';
    ctx.lineWidth = 2.6; ctx.lineCap = 'round';
    if (slip) ctx.setLineDash([4, 3]);
    ctx.beginPath(); ctx.arc(98, 0, 20, -1.1, 1.1); ctx.stroke();
    ctx.beginPath(); ctx.arc(98, 0, 20, Math.PI - 1.1, Math.PI + 1.1); ctx.stroke();
    ctx.setLineDash([]);

    ctx.restore();
  }

  // ═════════ 1. 동작 학습 — 주도자(나) 동작에 맞춘 보조자 실시간 협업 대응 ═════════
  function drawAssistant(cv, opts) {
    const g = V.fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const {
      cls = 'IDLE',
      nowMs = 0,
      connected = false,
      force = 0,
      emg = [0, 0],
      fmg = [0, 0, 0, 0],
      previewMode = false,
    } = opts || {};

    const isActive = cls !== 'IDLE' && cls !== 'GATE_REJECT';
    const col = CLASS_HEX[cls] || '#64748b';
    const info = CLASS_INFO[cls] || { short: cls, assist: '협업 대응', assistWatch: cls };
    const liveOk = connected || previewMode;

    drawStudioBackdrop(ctx, w, h, col, isActive ? 1 : 0);

    const VW = 560, VH = 440;
    const sc = Math.min(w / VW, h / VH);
    const ox = (w - VW * sc) / 2, oy = (h - VH * sc) / 2;

    ctx.save();
    ctx.translate(ox, oy);
    ctx.scale(sc, sc);

    const emgAvg = 0.5 * ((emg[0] || 0) + (emg[1] || 0));
    const fmgAvg = (fmg[0] + fmg[1] + fmg[2] + fmg[3]) / 4;

    drawWearableHuman(ctx, {
      nowMs,
      accent: isActive ? col : '#10b981',
      forearmAng: 0.08,
      still: true,
      emgLevel: isActive ? Math.max(0.52, emgAvg) : emgAvg,
      fsrLevel: isActive ? Math.max(0.48, fmgAvg) : fmgAvg,
      vibOn: isActive && liveOk,
      vibColor: col,
      watchColor: liveOk ? (isActive ? col : '#10b981') : '#ef4444',
      drawHandFn: drawGloveHand,
    });

    ctx.restore();
  }

  // 주도자 피로 -> 보조자 손목 진동 세기 (25%부터 미세, 80%부터 강하게)
  function vibOf(f) {
    if (f < 0.25) return { k: 0, txt: '진동 없음' };
    return { k: Math.min(1, (f - 0.25) / 0.75), txt: f >= 0.8 ? '강한 진동' : (f >= 0.5 ? '중간 진동' : '미세한 진동') };
  }

  const mixHex = (a, b, t) => {
    const n = (h, i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16);
    return `rgb(${[0, 1, 2].map((i) => Math.round(lerp(n(a, i), n(b, i), t))).join(',')})`;
  };

  // 오른쪽에서 들어와 물체 반대쪽을 받치는 주도자의 팔과 손
  function drawLeaderArm(ctx, hx, hy, f, nowMs) {
    const skin = mixHex('#f3d7c2', '#ef8a7a', f);
    const line = mixHex('#c89f80', '#b91c1c', f);
    const exX = 668, exY = 392 + f * 8;
    const ang = Math.atan2(hy + 4 - exY, hx + 24 - exX);
    const len = Math.hypot(hx + 24 - exX, hy + 4 - exY);

    ctx.save();
    ctx.translate(exX, exY);
    ctx.rotate(ang);
    ctx.fillStyle = skin; ctx.strokeStyle = line; ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, -23); ctx.lineTo(len, -13); ctx.lineTo(len, 13); ctx.lineTo(0, 23);
    ctx.closePath(); ctx.fill(); ctx.stroke();
    // 주도자 팔뚝 암밴드
    ctx.fillStyle = f >= 0.8 ? '#fee2e2' : '#d1fae5';
    ctx.strokeStyle = f >= 0.8 ? '#dc2626' : '#059669'; ctx.lineWidth = 2;
    V.rr(ctx, len * 0.42, -22, 34, 44, 9); ctx.fill(); ctx.stroke();
    // 소매
    ctx.fillStyle = '#4338ca';
    V.rr(ctx, -18, -29, 54, 58, 20); ctx.fill();
    ctx.restore();

    // 손바닥과 손가락 (왼쪽을 향해 받침)
    ctx.fillStyle = skin; ctx.strokeStyle = line; ctx.lineWidth = 1.4;
    V.rr(ctx, hx - 22, hy, 50, 19, 9); ctx.fill(); ctx.stroke();
    for (let i = 0; i < 3; i++) {
      V.rr(ctx, hx - 42 + i * 3, hy + i * 6, 28, 6.5, 3.2); ctx.fill(); ctx.stroke();
    }
    V.rr(ctx, hx + 16, hy - 13, 9, 20, 4.5); ctx.fill(); ctx.stroke();

    // 지친 손의 열감
    if (f > 0.25) {
      const g = ctx.createRadialGradient(hx + 4, hy + 8, 4, hx + 4, hy + 8, 54);
      g.addColorStop(0, `rgba(239,68,68,${(f - 0.25) * 0.6})`);
      g.addColorStop(1, 'rgba(239,68,68,0)');
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(hx + 4, hy + 8, 54, 0, Math.PI * 2); ctx.fill();
    }
    // 땀방울
    const drops = f >= 0.8 ? 3 : (f >= 0.55 ? 1 : 0);
    ctx.fillStyle = '#38bdf8';
    for (let k = 0; k < drops; k++) {
      const t = ((nowMs / 700) + k * 0.37) % 1;
      const x = hx - 6 + k * 24, y = hy + 26 + t * 26;
      ctx.globalAlpha = 1 - t;
      ctx.beginPath();
      ctx.moveTo(x, y - 7); ctx.quadraticCurveTo(x + 5, y + 2, x, y + 4); ctx.quadraticCurveTo(x - 5, y + 2, x, y - 7);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  // ═════════ 2. 근피로 전달 (보조자와 주도자가 큰 물체를 양쪽에서 받치는 장면) ═════════
  function drawFatigueAssistant(cv, opts) {
    const g = V.fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const { fatigue = 0, holding = false, nowMs = 0, sourceLabel = '시뮬레이션' } = opts || {};

    const pct = Math.round(fatigue * 100);
    const col = pct >= 80 ? '#ef4444' : (pct >= 50 ? '#f59e0b' : '#10b981');
    const vib = vibOf(fatigue);
    // 떨림은 주도자 쪽에만 생긴다
    const amp = fatigue > 0.25 ? Math.pow((fatigue - 0.25) / 0.75, 1.3) * 6 : 0;
    const tx = amp * Math.sin(nowMs * 0.058);
    const ty = amp * Math.cos(nowMs * 0.071);

    drawStudioBackdrop(ctx, w, h, col, fatigue > 0.15 ? 1 : 0);

    const VW = 640, VH = 440;
    const sc = Math.min(w / VW, h / VH);
    ctx.save();
    ctx.translate((w - VW * sc) / 2, (h - VH * sc) / 2);
    ctx.scale(sc, sc);

    const armAng = -0.04;
    drawWearableHuman(ctx, {
      nowMs,
      accent: '#10b981',
      forearmAng: armAng,
      emgLevel: 0.3,
      fsrLevel: 0.55,
      vibColor: col,
      watchColor: col,
      drawHandFn: (c) => {
        c.fillStyle = '#f3d7c2'; c.strokeStyle = '#c89f80'; c.lineWidth = 1.4;
        V.rr(c, -2, -10, 54, 20, 9); c.fill(); c.stroke();
      },
    });

    const breath = Math.sin(nowMs / 1200) * 1.8;
    const elY = 294 + breath * 0.45;
    const lx = 190 + Math.cos(armAng) * 182, ly = elY + Math.sin(armAng) * 182 - 10; // 보조자 손 위
    const sag = fatigue * 44;                                                       // 주도자 쪽이 처짐
    const span = 165;
    const hx = lx + span + tx, hy = ly + sag + ty;                                  // 주도자 손 위
    const tilt = Math.atan2(hy - ly, span);

    // 함께 받치는 큰 물체
    ctx.save();
    ctx.translate(lx, ly);
    ctx.rotate(tilt);
    ctx.shadowColor = 'rgba(15,23,42,0.18)'; ctx.shadowBlur = 14; ctx.shadowOffsetY = 6;
    ctx.fillStyle = '#d9b48a'; ctx.strokeStyle = '#8a6440'; ctx.lineWidth = 2.4;
    V.rr(ctx, -26, -130, 236, 130, 10); ctx.fill(); ctx.stroke();
    ctx.shadowColor = 'transparent';
    ctx.strokeStyle = 'rgba(138,100,64,0.45)'; ctx.lineWidth = 1.6;
    V.rr(ctx, -14, -118, 104, 106, 6); ctx.stroke();
    V.rr(ctx, 94, -118, 104, 106, 6); ctx.stroke();
    ctx.fillStyle = '#8a6440';
    ctx.beginPath(); ctx.arc(80, -65, 4, 0, Math.PI * 2); ctx.arc(104, -65, 4, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#4a3420'; ctx.font = SANS(15, 900); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('무거운 가구', 92, -92);
    ctx.restore();

    // 물체 위에 엄지가 걸치도록 마지막에, 잘 보이게 크게
    ctx.save();
    ctx.translate(hx, hy); ctx.scale(1.35, 1.35); ctx.translate(-hx, -hy);
    drawLeaderArm(ctx, hx, hy, fatigue, nowMs);
    ctx.restore();

    // 보조자 손목 진동 파동 (피로가 심할수록 크고 빠르게)
    const wx = 190 + Math.cos(armAng) * 136, wy = elY + Math.sin(armAng) * 136;
    if (vib.k > 0) {
      const rings = 1 + Math.round(vib.k * 2);
      for (let i = 0; i < rings; i++) {
        const vp = ((nowMs / (1100 - vib.k * 750)) + i / rings) % 1;
        const r = 17 + vp * (16 + vib.k * 36);
        ctx.strokeStyle = col; ctx.lineWidth = 1.4 + vib.k * 2.6;
        ctx.globalAlpha = (1 - vp) * (0.4 + vib.k * 0.6);
        ctx.beginPath(); ctx.arc(wx, wy, r, 0.55, Math.PI - 0.55); ctx.stroke();
        ctx.beginPath(); ctx.arc(wx, wy, r, Math.PI + 0.55, Math.PI * 2 - 0.55); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    drawCalloutPill(ctx, wx, wy + 16, 150, 408, '보조자', '', col, false);
    drawCalloutPill(ctx, hx + 10, hy + 16, 610, 412, '주도자', '', col, true);

    ctx.restore();
  }

  // ═════════ 3. 암묵지 교정 ("날 따라해봐요" · 숙련자 vs 보조자 드라이버 교정) ═════════
  function drawCoachScene(cv, opts) {
    const g = V.fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const {
      role = 'leader',   // 'leader' | 'assistant'
      scenario = 'tilt', // 'tilt' | 'tense' | 'weak' | 'ok'
      nowMs = 0,
      liveSpeed = 1.0,
    } = opts || {};

    const isLeader = role === 'leader';
    const isOk = isLeader || scenario === 'ok';
    const col = isOk ? '#10b981' : (scenario === 'tilt' ? '#ef4444' : (scenario === 'tense' ? '#f97316' : '#eab308'));

    drawStudioBackdrop(ctx, w, h, col, 1);

    const VW = 560, VH = 434;
    const sc = Math.min(w / VW, h / VH);
    const ox = (w - VW * sc) / 2, oy = (h - VH * sc) / 2;

    ctx.save();
    ctx.translate(ox, oy);
    ctx.scale(sc, sc);

    // 작업 대상 벽면 & 나사 (오른쪽 x = 492, y = 290)
    const wallX = 492, screwY = 290;
    ctx.fillStyle = '#e2e8f0'; ctx.strokeStyle = '#cbd5e1'; ctx.lineWidth = 2;
    V.rr(ctx, wallX, 178, 44, 210, 8); ctx.fill(); ctx.stroke();
    // 나사 머리
    ctx.fillStyle = '#64748b';
    V.rr(ctx, wallX - 8, screwY - 12, 10, 24, 3); ctx.fill();
    // 수평 기준선 (숙련자(나) 목표축 y = screwY)
    ctx.strokeStyle = '#10b981';
    ctx.lineWidth = 2;
    ctx.setLineDash([7, 5]);
    ctx.beginPath(); ctx.moveTo(210, screwY); ctx.lineTo(wallX - 8, screwY); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#059669'; ctx.font = SANS(10.5, 800); ctx.textAlign = 'right'; ctx.textBaseline = 'top';
    ctx.fillText('0°', wallX - 14, screwY + 26);

    // 역할·시나리오별 동작 파라미터
    let forearmAng = -0.02;
    let wobble = 0;
    let muscleHeat = 0;
    let muscleTension = false;
    let loose = false;
    let slip = false;
    let tx = 0, ty = 0;

    if (!isLeader) {
      if (scenario === 'tilt') {
        // 축이 +10° 위로 살짝 들림 (돌리기는 계속)
        forearmAng = -0.17 + Math.sin(nowMs / 400) * 0.015;
        wobble = -0.01;
      } else if (scenario === 'tense') {
        // 팔뚝 굽힘/폄근 동시 과긴장 (뻣뻣 + 고주파 긴장 떨림)
        forearmAng = -0.03;
        muscleHeat = 0.5;
        muscleTension = true;
        tx = Math.sin(nowMs * 0.025) * 0.6;
        ty = Math.cos(nowMs * 0.03) * 0.4;
      } else if (scenario === 'weak') {
        // 파지 힘 부족 -> 드라이버 헛돌며 미끄러짐
        forearmAng = 0.01;
        loose = true;
        slip = true;
      } else {
        // 교정 완료! 숙련자와 완벽히 동일한 일직선
        forearmAng = -0.02;
      }
    }

    drawWearableHuman(ctx, {
      nowMs,
      shirtTop: isLeader ? '#0f172a' : '#334155',
      shirtBot: isLeader ? '#020617' : '#1e293b',
      accent: col,
      forearmAng,
      tremorX: tx,
      tremorY: ty,
      muscleHeat,
      muscleTension,
      emgLevel: muscleTension ? 0.98 : (loose ? 0.16 : 0.48),
      fsrLevel: loose ? 0.15 : 0.55,
      vibOn: !isLeader && !isOk,
      vibColor: col,
      watchColor: col,
      drawHandFn: (c) => {
        drawScrewdriverHand(c, nowMs, {
          wobble,
          loose,
          slip,
          speed: isLeader ? liveSpeed : (muscleTension || loose ? 0.85 * liveSpeed : liveSpeed),
        });
      },
    });

    // ── 시나리오별 "어디가 틀렸는지" 직관적 화면 오버레이 ──
    if (isLeader) {
      drawCalloutPill(ctx, 412, screwY, 310, 174, '✓ 숙련자 기준 (일직선 0°)', 'CCI 0.21(유연) · R_uni 0.94', '#10b981', false);
    } else if (scenario === 'tilt') {
      // 기울어진 빨간 축선 + 각도 호 (+10°)
      ctx.save();
      ctx.strokeStyle = '#ef4444'; ctx.lineWidth = 2.6;
      ctx.beginPath(); ctx.moveTo(210, screwY); ctx.lineTo(445, screwY - 42); ctx.stroke();
      ctx.fillStyle = 'rgba(239,68,68,0.16)';
      ctx.beginPath(); ctx.moveTo(210, screwY); ctx.arc(210, screwY, 130, -0.18, 0); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#ef4444'; ctx.lineWidth = 2.2;
      ctx.beginPath(); ctx.arc(210, screwY, 130, -0.18, 0); ctx.stroke();
      // 교정 방향 화살표 (아래로 내리세요!)
      ctx.strokeStyle = '#ef4444'; ctx.lineWidth = 3.2; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(432, 208); ctx.lineTo(432, 240); ctx.moveTo(423, 230); ctx.lineTo(432, 240); ctx.lineTo(441, 230); ctx.stroke();
      ctx.restore();
      drawCalloutPill(ctx, 412, 214, 240, 126, '축 +10°', '팔뚝을 아래로 내려 초록 기준선에 맞추세요', '#ef4444', false);
    } else if (scenario === 'tense') {
      drawCalloutPill(ctx, 255, 294, 224, 126, '힘 빼기', '굽힘·폄근 동시 수축 → 반대쪽 힘 40% 빼기', '#f97316', false);
    } else if (scenario === 'weak') {
      drawCalloutPill(ctx, 376, 304, 242, 126, '더 꽉', '드라이버가 헛돎 → FSR 45%까지 단단히 잡기', '#ca8a04', false);
    } else {
      drawCalloutPill(ctx, 386, screwY, 264, 132, '✓ 일치', '축 1.8° 이내 · 과긴장 해소 · 동기화 96%', '#10b981', false);
    }

    ctx.restore();
  }

  // ───────── 대형 GC9A01 원형 손목 시계 디스플레이 (모든 모드 공용!) ─────────
  function drawWatchStage(cv, opts) {
    const g = V.fit(cv); if (!g) return;
    const { ctx, w, h } = g;
    const {
      cls = 'IDLE',
      nowMs = 0,
      connected = false,
      prob = 0,
      force = 0,
      fatigue = null,
      previewMode = false,
    } = opts || {};

    const isFatigue = cls === 'FATIGUE';
    const isCoach = cls && cls.startsWith('COACH_');
    const vibK = isFatigue ? vibOf(fatigue || 0).k : 0;
    const isActive = isFatigue ? vibK > 0 : (isCoach ? (cls !== 'COACH_OK') : (cls !== 'IDLE' && cls !== 'GATE_REJECT'));
    const col = isFatigue
      ? ((fatigue || 0) >= 0.8 ? '#ef4444' : ((fatigue || 0) >= 0.5 ? '#f59e0b' : '#10b981'))
      : (isCoach ? ({ COACH_TILT: '#ef4444', COACH_TENSE: '#f97316', COACH_WEAK: '#eab308', COACH_OK: '#10b981' }[cls] || '#10b981') : (CLASS_HEX[cls] || '#64748b'));

    const cx = w / 2 + vibK * 3.5 * Math.sin(nowMs / 18), cy = h / 2;
    const R = Math.min(w, h) * 0.37;

    ctx.clearRect(0, 0, w, h);

    if (isActive) {
      const aura = ctx.createRadialGradient(cx, cy, R * 0.9, cx, cy, R * 1.55);
      aura.addColorStop(0, col + '28');
      aura.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = aura;
      ctx.beginPath(); ctx.arc(cx, cy, R * 1.55, 0, Math.PI * 2); ctx.fill();

      for (let k = 0; k < 2; k++) {
        const vp = ((nowMs / (1100 - vibK * 750)) + k * 0.5) % 1;
        ctx.strokeStyle = col;
        ctx.globalAlpha = (1 - vp) * (isFatigue ? 0.2 + vibK * 0.55 : 0.38);
        ctx.lineWidth = 2.4;
        ctx.beginPath(); ctx.arc(cx, cy, R * 1.14 + vp * R * 0.36, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    // 시계 스트랩 러그
    const strapW = R * 0.78;
    const strapGrad = ctx.createLinearGradient(cx - strapW / 2, 0, cx + strapW / 2, 0);
    strapGrad.addColorStop(0, '#1e2430'); strapGrad.addColorStop(0.5, '#2d3545'); strapGrad.addColorStop(1, '#1e2430');
    ctx.fillStyle = strapGrad;
    V.rr(ctx, cx - strapW / 2, cy - R * 1.38, strapW, R * 0.52, 12); ctx.fill();
    V.rr(ctx, cx - strapW / 2, cy + R * 0.86, strapW, R * 0.52, 12); ctx.fill();

    // 용두 버튼
    ctx.fillStyle = '#64748b';
    V.rr(ctx, cx + R * 1.07, cy - R * 0.14, R * 0.12, R * 0.28, 4); ctx.fill();

    // 브러시드 메탈 베젤
    ctx.save();
    ctx.shadowColor = 'rgba(15,23,42,0.22)'; ctx.shadowBlur = 22; ctx.shadowOffsetY = 9;
    const bezel = ctx.createLinearGradient(cx - R, cy - R, cx + R, cy + R);
    bezel.addColorStop(0, '#475569'); bezel.addColorStop(0.35, '#1e293b'); bezel.addColorStop(0.7, '#334155'); bezel.addColorStop(1, '#0f172a');
    ctx.fillStyle = bezel;
    ctx.beginPath(); ctx.arc(cx, cy, R * 1.11, 0, Math.PI * 2); ctx.fill();
    ctx.restore();

    ctx.strokeStyle = 'rgba(255,255,255,0.18)'; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(cx, cy, R * 1.03, 0, Math.PI * 2); ctx.stroke();

    // GC9A01 240x240 OLED
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.clip();
    ctx.translate(cx, cy);
    ctx.scale(R / 120, R / 120);
    V.drawWatchFace(ctx, cls, {
      nowMs,
      connected: connected || previewMode || isFatigue || isCoach,
      testIcon: false,
      prob,
      force,
      fatigue,
      showLabels: true,
      live: !previewMode,
    });
    const glass = ctx.createLinearGradient(-60, -120, 40, 20);
    glass.addColorStop(0, 'rgba(255,255,255,0.09)'); glass.addColorStop(0.5, 'rgba(255,255,255,0.02)'); glass.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = glass;
    ctx.beginPath(); ctx.arc(0, 0, 120, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  global.SHDemoStage = { drawAssistant, drawFatigueAssistant, drawCoachScene, drawWatchStage, vibOf };
})(window);
