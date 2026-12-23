// app.js · 실제 허브(hub.py) SSE/REST 연동 컨트롤러
// 화면: 시연 디스플레이 (#demo) · 실시간 모니터 (#live) · 7동작 모델 학습소 (#lab) · 손동작 재현 (#hand)
(function () {
  'use strict';
  const SH = window.SH, V = window.SHViz, DS = window.SHDemoStage;
  const { CLASSES, DEMO_CLASSES, DEMO7_CLASSES, CLASS_INFO, CLASS_HEX, NOVICE_PROFILES, SUBLABEL_KO, CALIB, norm } = SH;

  let S = SH.createEmptyState();
  let lastRealState = S;
  let demoOn = false;
  let demoTimer = null;
  const demoSim = SH.createDemoSimulator();
  let hubOnline = false;
  let selectedReport = null;

  const sharedCam = window.SHHand.createSharedCam();
  const handExp = new window.SHHand.PhysHand3D(document.getElementById('handExpert'), sharedCam, 'expert');
  const handNov = new window.SHHand.PhysHand3D(document.getElementById('handNovice'), sharedCam, 'novice');

  const $ = (id) => document.getElementById(id);
  const st = { view: 'demo', demoTab: 'home', sel: null, fourth: 'P', noviceMode: 'none', demoPreviewCls: null };
  const labPlotter = window.SHLab.createLabPlotter();
  const hov = { strips: { x: null, y: null }, scatter: { x: null, y: null }, timeline: { x: null, y: null } };
  V.trackHover($('strips'), hov.strips);
  V.trackHover($('scatter'), hov.scatter);
  V.trackHover($('timeline'), hov.timeline);

  const fingers = () => SH.FINGER_SETS[st.fourth];
  const near = (e, sel) => (e.target instanceof Element ? e.target.closest(sel) : null);
  const dotHtml = (c) => `<i class="sw dotc" style="background:${CLASS_HEX[c] || '#a3aab5'}"></i>`;

  const ICON = {
    IDLE: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><path d="M8.5 12h7"/></svg>',
    DRIVER: '<svg viewBox="0 0 24 24"><path d="M14 4l6 6-3 3-6-6 3-3zM12 8l-8 8v4h4l8-8"/></svg>',
    SUPPORT_UP: '<svg viewBox="0 0 24 24"><path d="M12 18V6m0 0l-5 5m5-5l5 5M4 20h16"/></svg>',
    PRESS_DOWN: '<svg viewBox="0 0 24 24"><path d="M12 4v12m0 0l-5-5m5 5l5-5M4 20h16"/></svg>',
    HAND_0: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/><text x="12" y="15.5" text-anchor="middle" font-size="10" font-weight="800" fill="currentColor" stroke="none">0</text></svg>',
    HAND_1: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/><text x="12" y="15.5" text-anchor="middle" font-size="10" font-weight="800" fill="currentColor" stroke="none">1</text></svg>',
    HAND_5: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/><text x="12" y="15.5" text-anchor="middle" font-size="10" font-weight="800" fill="currentColor" stroke="none">5</text></svg>',
    WRENCH: '<svg viewBox="0 0 24 24"><path d="M14.7 6.3a4 4 0 0 0-5.2 5.2l-5.6 5.6a1.7 1.7 0 0 0 2.4 2.4l5.6-5.6a4 4 0 0 0 5.2-5.2l-2.5 2.5-2.3-.6-.6-2.3z"/></svg>',
    PRESS: '<svg viewBox="0 0 24 24"><path d="M12 4v10m0 0l-4-4m4 4l4-4M5 19h14"/></svg>',
    LIFT: '<svg viewBox="0 0 24 24"><path d="M12 19V7m0 0l-5 5m5-5l5 5M5 4h14"/></svg>',
    GRIP_STILL: '<svg viewBox="0 0 24 24"><rect x="5" y="8" width="14" height="9" rx="3"/><path d="M9 8V6M12 8V5.5M15 8V6"/></svg>',
    WAVE_EMPTY: '<svg viewBox="0 0 24 24"><path d="M3 12c2-3.5 4-3.5 6 0s4 3.5 6 0 4-3.5 6 0"/></svg>',
    OTHER_TOOL: '<svg viewBox="0 0 24 24"><path d="M14 4l6 6-2 2-6-6 2-2zM4 20l9-9"/></svg>',
  };
  const TINT = {
    IDLE: '#eef0f3', DRIVER: '#f3eeff', SUPPORT_UP: '#e5f5fd', PRESS_DOWN: '#fff0e6',
    HAND_0: '#fde8ee', HAND_1: '#eaf2fd', HAND_5: '#e4f8f0',
    WRENCH: '#eaf2fd', PRESS: '#fdeee6', LIFT: '#e2f7f2',
    GRIP_STILL: '#fdeee6', WAVE_EMPTY: '#e2f7f2', OTHER_TOOL: '#f3eeff',
  };
  const FEAT_KO = {
    grav_z: '손바닥 위/아래 방향 (Gz)', grav_y: '팔 기울기 (Gy)', grav_x: '손목 좌우 기울기 (Gx)',
    short_gyro_rms: '순간 회전 속도', gyro_rms: '전체 회전 속도', dom_rms: '주축 회전 속도',
    r_uni: '단축 회전성 (R_uni)', theta_deg: '누적 회전각 (Θ)', e_rot: '회전 리듬 (E_rot)', zc_omega: '방향 전환 횟수',
    emg1_rms: 'EMG1 폄근 (손바닥)', emg2_rms: 'EMG2 굽힘근 (손등)', emg1_mav: 'EMG1 평균 강도', emg2_mav: 'EMG2 평균 강도',
    emg1_wl: 'EMG1 파형 변화량', emg2_wl: 'EMG2 파형 변화량', emg_ratio: '굽힘/폄 근전도 비율',
    emg_cci: '동시 수축 지수 (CCI)', emg_diff: '굽힘−폄 근력 차이',
    fmg1: 'FSR1 (45°)', fmg2: 'FSR2 (315°)', fmg3: 'FSR3 (135°)', fmg4: 'FSR4 (225°)',
    fmg1_rel: 'FSR1 상대 비율', fmg2_rel: 'FSR2 상대 비율', fmg3_rel: 'FSR3 상대 비율', fmg4_rel: 'FSR4 상대 비율',
    fmg_mean: '암밴드 FSR 평균', fmg_max: '암밴드 FSR 최대', fmg_std: 'FSR 4방향 편차',
  };

  // ───────── 알림 · API 호출 ─────────
  let toastT = 0;
  function toast(msg) {
    const t = $('toast'); t.textContent = msg; t.classList.add('show');
    clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 3400);
  }

  async function apiPost(path, body) {
    if (!hubOnline) {
      toast('허브가 실행 중이 아닙니다. 터미널에서 uv run python -m main.hub --open 을 먼저 실행하세요.');
      return null;
    }
    try {
      const res = await fetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body || {}),
      });
      return await res.json();
    } catch (err) {
      toast('허브 통신 오류: ' + err.message);
      return null;
    }
  }

  async function fetchStateOnce() {
    if (location.protocol === 'file:') {
      hubOnline = false;
      $('hubBanner').hidden = false;
      return;
    }
    try {
      const r = await fetch('/api/state', { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const data = await r.json();
      hubOnline = true;
      $('hubBanner').hidden = true;
      applyServerState(data);
    } catch {
      hubOnline = false;
      $('hubBanner').hidden = false;
    }
  }

  function connectSSE() {
    if (location.protocol === 'file:') {
      hubOnline = false;
      $('hubBanner').hidden = false;
      return;
    }
    const es = new EventSource('/api/stream');
    es.onmessage = (ev) => {
      try {
        hubOnline = true;
        $('hubBanner').hidden = true;
        applyServerState(JSON.parse(ev.data));
      } catch { /* ignore malformed */ }
    };
    es.onerror = () => {
      hubOnline = false;
      $('hubBanner').hidden = false;
      updLiveStrip();
    };
  }

  // ───────── 화면 전환 ─────────
  function setView(v) {
    if (!['demo', 'live', 'lab', 'hand'].includes(v)) v = 'demo';
    if (st.view === 'lab' && v !== 'lab' && recFlow.phase !== 'idle') cancelRecFlow(true);
    st.view = v;
    document.querySelectorAll('.view').forEach((s) => s.classList.toggle('active', s.id === 'view-' + v));
    document.querySelectorAll('.nav a').forEach((a) => {
      const on = a.dataset.view === v; a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    $('viewTitle').textContent = $('view-' + v).dataset.title;
    $('demoSimWrap').hidden = (v === 'lab' || v === 'demo');
    if ((v === 'lab' || v === 'demo') && demoOn) setDemoMode(false);
    if (v === 'demo') { updDemoStage(); }
    else if (v === 'live') { renderLegends(); updBodymap(); updDetail(); updModelTest(); updNetwork(); }
    else if (v === 'lab') { updLab(); }
    else if (v === 'hand') { updHandComparison(); }
  }

  // ───────── 상단 사전 학습 5동작 클러스터링 시뮬레이터 토글 (실시간 모니터 / 손동작 재현용) ─────────
  let lastLegendKey = '';
  function renderLegends() {
    const isDemo7 = S.preset === 'demo7' || Boolean(S.infer && S.infer.multiclass);
    const key = demoOn ? 'sim5' : (isDemo7 ? 'demo7' : 'v3');
    if (key === lastLegendKey) return;
    lastLegendKey = key;
    const clsList = demoOn ? DEMO_CLASSES : (isDemo7 ? DEMO7_CLASSES : CLASSES);
    $('scatterLegend').innerHTML = clsList.map((c) => `<span class="lg">${dotHtml(c)}${(CLASS_INFO[c] && CLASS_INFO[c].short) || c}</span>`).join('');
    $('classLegend').innerHTML = clsList.map((c) => `<span class="lg">${dotHtml(c)}${(CLASS_INFO[c] && CLASS_INFO[c].short) || c}</span>`).join('')
      + '<span class="lg"><i class="sw line" style="background:#0aac23;height:4px"></i>보조자 출력</span>';
  }
  function syncDemoActionButtons() {
    const cur = demoSim.getAction();
    document.querySelectorAll('#demoActionBar .demo-act').forEach((b) => {
      b.classList.toggle('active', b.dataset.demo === cur);
    });
  }
  function setDemoMode(on) {
    demoOn = Boolean(on);
    $('btnDemoSim').classList.toggle('on', demoOn);
    $('btnDemoSim').setAttribute('aria-pressed', String(demoOn));
    $('demoSimLbl').textContent = demoOn ? '시뮬레이터 실행 중' : '시뮬레이터';
    $('demoActionBar').hidden = !demoOn;
    renderLegends();
    if (demoOn) {
      demoSim.reset(demoSim.getAction());
      syncDemoActionButtons();
      S = demoSim.step(0.05);
      if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
      else if (st.view === 'hand') { updHandComparison(); }
      clearInterval(demoTimer);
      demoTimer = setInterval(() => {
        if (!demoOn) return;
        S = demoSim.step(0.05);
        syncDemoActionButtons();
        if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
        else if (st.view === 'hand') { updHandComparison(); }
      }, 50);
      toast('시뮬레이터 ON — 5개 동작 클러스터링 데모');
    } else {
      clearInterval(demoTimer);
      demoTimer = null;
      S = lastRealState;
      if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
      else if (st.view === 'hand') { updHandComparison(); }
      toast('시뮬레이터 OFF — 실제 ESP32 실시간 모드로 복귀했습니다');
    }
  }
  $('btnDemoSim').addEventListener('click', () => setDemoMode(!demoOn));
  document.querySelectorAll('#demoActionBar .demo-act').forEach((b) => {
    b.addEventListener('click', () => {
      demoSim.setAction(b.dataset.demo);
      syncDemoActionButtons();
    });
  });
  $('chkDemoAuto').addEventListener('change', (e) => demoSim.setAuto(e.target.checked));
  window.addEventListener('hashchange', () => setView(location.hash.slice(1)));
  $('btnGotoLab').addEventListener('click', () => { location.hash = '#lab'; });

  // ═════════ 0. 시연 디스플레이 (3대 핵심 시연 허브: ① 동작 학습 · ② 근피로 전달 · ③ 암묵지 교정) ═════════
  function setDemoTab(tab) {
    if (!['home', 'actions', 'fatigue', 'coach'].includes(tab)) tab = 'home';
    if (st.demoTab === 'coach' && tab !== 'coach' && coachSim.auto) setCoachAuto(false);
    st.demoTab = tab;
    const isHome = tab === 'home';
    $('demoHome').hidden = !isHome;
    $('btnDemoHome').hidden = isHome;
    $('demoSubNav').hidden = isHome;
    ['actions', 'fatigue', 'coach'].forEach((k) => {
      const p = $('demoPane-' + k);
      if (p) p.hidden = (tab !== k);
    });
    document.querySelectorAll('#demoSubNav button[data-demo-tab]').forEach((b) => {
      b.classList.toggle('active', b.dataset.demoTab === tab);
    });
    updDemoStage();
    if (tab === 'fatigue') updFatigueUI();
    if (tab === 'coach') updCoachUI();
  }

  document.querySelectorAll('[data-demo-tab]').forEach((el) => {
    el.addEventListener('click', () => setDemoTab(el.dataset.demoTab));
  });
  $('btnDemoHome').addEventListener('click', () => setDemoTab('home'));

  // ── DEMO 2: 근피로 전달 상태 · 선형 적분 & 시뮬레이션 ──
  const fatigueSim = { level: 0, mode: 'idle', lastMs: performance.now() };

  function setFatigueMode(m) {
    fatigueSim.mode = m;
    $('btnFatigueHold').classList.toggle('primary', m !== 'hold');
    $('btnFatigueHold').textContent = m === 'hold' ? '⏸ 들기 시뮬레이션 중...' : '▶ 무거운 물체 들기 시뮬레이션';
    updFatigueUI();
  }
  $('btnFatigueHold').addEventListener('click', () => {
    if (fatigueSim.mode === 'hold') setFatigueMode('rest');
    else setFatigueMode('hold');
  });
  $('btnFatigueRest').addEventListener('click', () => setFatigueMode('rest'));
  $('btnFatigueReset').addEventListener('click', () => {
    fatigueSim.level = 0;
    setFatigueMode('idle');
  });

  function stepFatigue(nowMs) {
    const dt = Math.min(0.25, Math.max(0.005, (nowMs - fatigueSim.lastMs) / 1000));
    fatigueSim.lastMs = nowMs;

    const liveLinked = $('chkFatigueLive') && $('chkFatigueLive').checked && S.source === 'live';
    const emg = S.norm ? S.norm.emg : [0, 0];
    const fmg = S.norm ? S.norm.fmg : [0, 0, 0, 0];
    const liveForce = 0.55 * 0.5 * ((emg[0] || 0) + (emg[1] || 0)) + 0.45 * ((fmg[0] + fmg[1] + fmg[2] + fmg[3]) / 4);

    let holding = false;
    let srcLbl = '시뮬레이션';
    if (fatigueSim.mode === 'hold') {
      holding = true;
      // 선형 누적 + 70% 이상 생리적 피로 가속(1 + α·fatigue)
      const physAccel = 1 + 0.35 * Math.max(0, (fatigueSim.level - 0.65) / 0.35);
      fatigueSim.level = Math.min(1, fatigueSim.level + 0.105 * physAccel * dt);
    } else if (liveLinked) {
      srcLbl = 'ESP32 실시간';
      if (liveForce > 0.22) {
        holding = true;
        const physAccel = 1 + 0.35 * Math.max(0, (fatigueSim.level - 0.65) / 0.35);
        fatigueSim.level = Math.min(1, fatigueSim.level + (liveForce - 0.14) * 0.14 * physAccel * dt);
      } else {
        fatigueSim.level = Math.max(0, fatigueSim.level - 0.16 * dt);
      }
    } else if (fatigueSim.mode === 'rest') {
      fatigueSim.level = Math.max(0, fatigueSim.level - 0.24 * dt);
      if (fatigueSim.level <= 0.002) fatigueSim.mode = 'idle';
    }
    return { level: fatigueSim.level, holding, srcLbl };
  }

  function updFatigueUI(stateObj) {
    const f = stateObj ? stateObj.level : fatigueSim.level;
    const holding = stateObj ? stateObj.holding : (fatigueSim.mode === 'hold');
    const pct = Math.round(f * 100);
    const col = pct >= 80 ? '#ef4444' : (pct >= 50 ? '#f59e0b' : '#10b981');

    $('fatiguePctBig').textContent = `${pct}%`;
    $('fatiguePctBig').style.color = pct > 5 ? col : '';
    $('fatigueBarFill').style.width = `${pct}%`;

    const stChip = $('fatigueStateChip');
    const alChip = $('fatigueAlertChip');
    const vib = DS ? DS.vibOf(f) : { k: 0, txt: '진동 없음' };
    const tone = pct >= 80 ? 'crit' : (pct >= 50 ? 'warn' : (holding || pct > 5 ? 'ok' : ''));
    stChip.className = alChip.className = tone ? `chip ${tone}` : 'chip';
    stChip.textContent = pct >= 80 ? '⚠ 주도자 한계' : (pct >= 50 ? '주도자 지쳐가는 중' : (holding ? '함께 받치는 중' : (pct > 5 ? '주도자 회복 중' : '대기')));
    alChip.textContent = `보조자 ${vib.txt}`;
    $('fatigueDesc').textContent = pct >= 80
      ? '주도자의 손이 떨리며 처지고, 보조자 손목에 강한 진동이 옵니다.'
      : (pct >= 25 ? '주도자가 지칠수록 화면 속 손이 처지고 보조자 진동이 세집니다.'
        : '위의 [▶ 무거운 물체 들기 시뮬레이션]을 누르거나 실제 암밴드를 차고 힘을 주세요.');
    $('fatigueWatchTitle').textContent = `보조자 손목: ${vib.txt}`;
    $('fatigueWatchSub').textContent = pct >= 80
      ? '주도자가 한계입니다. 지금 더 받쳐 주거나 내려놓아야 합니다.'
      : (pct >= 50 ? '주도자가 지쳐가고 있습니다. 내 쪽에 힘을 더 실을 준비를 하세요.'
        : (pct >= 25 ? '약한 진동으로 주도자의 피로가 시작됐음을 느낍니다.'
          : '주도자가 여유 있게 받치는 동안에는 진동이 없습니다.'));

    // 3대 생리 피로 지표 (MDF 하락 · EMG/FSR 상승 · 6–12Hz 떨림 증가)
    const mdf = Math.round(118 - f * 34);
    const mdfDrop = Math.round((118 - mdf) / 118 * 100);
    $('bioMdf').textContent = `${mdf} Hz`;
    $('bioMdfSub').textContent = mdfDrop > 2 ? `초기 대비 ↓${mdfDrop}% 이동` : '기준 주파수 유지';

    const ratio = 1.0 + f * 0.74;
    $('bioRatio').textContent = `${ratio.toFixed(2)}×`;
    $('bioRatioSub').textContent = ratio > 1.45 ? '보상 운동단위 급증' : (ratio > 1.18 ? '근활성 점진 상승' : '효율적 수축 유지');

    const trem = 1.8 + Math.pow(f, 1.6) * 13.4;
    $('bioTremor').textContent = `${trem.toFixed(1)}°/s`;
    $('bioTremorSub').textContent = trem > 8 ? '⚠ 피로 진전 뚜렷' : (trem > 4 ? '미세 떨림 시작' : '떨림 없음');
  }

  // ── DEMO 3: 암묵지 교정 ("날 따라해봐요" · 숙련자 vs 보조자) ──
  const COACH_SCENARIOS = {
    tilt: {
      watchCls: 'COACH_TILT', chipCls: 'chip crit', chipTxt: '⚠ 축 기울어짐 (+10°)',
      cardCls: '', score: '58점', watchTag: '진동 · 축 수평 ↙',
      title: '① 회전축이 숙련자보다 +10° 위로 기울어짐',
      wrong: '드라이버 손잡이가 위쪽으로 들리며 단축성(R_uni)이 0.61로 떨어졌습니다. 이 상태로 돌리면 나사 머리가 뭉개지거나 손목에 무리가 갑니다.',
      fix: '팔꿈치를 살짝 내려 빨간 드라이버 축을 초록 기준선(0° 수평)에 맞추세요. 손목 시계의 아래쪽 교정 화살표가 사라질 때까지 내리면 됩니다.',
      axisTxt: '+10° (기준 ≤5°)', axisPct: 55, axisCol: '#ef4444',
      cciTxt: '0.26 (기준 ≤0.30)', cciPct: 28, cciCol: '#10b981',
      gripTxt: '48% (기준 40~60%)', gripPct: 48, gripCol: '#10b981',
    },
    tense: {
      watchCls: 'COACH_TENSE', chipCls: 'chip warn', chipTxt: '⚠ 손목 과긴장 (CCI 0.74)',
      cardCls: 'warn', score: '62점', watchTag: '진동 · 힘 빼기',
      title: '② 손목 굽힘근·폄근 동시 과긴장 (CCI 0.74)',
      wrong: '숙련자(CCI 0.21)는 필요한 근육만 쓰지만, 보조자는 양쪽 근육(EMG1·EMG2)을 동시에 꽉 조여(CCI 0.74) 팔이 뻣뻣하고 금방 지칩니다.',
      fix: '손목에 들어간 불필요한 힘을 40% 빼고, 손목을 고정한 채 팔뚝 전체 회전축으로 부드럽게 돌리세요. (시계 주황 링 → 초록 링)',
      axisTxt: '+3.1° (기준 ≤5°)', axisPct: 14, axisCol: '#10b981',
      cciTxt: '0.74 (기준 ≤0.30)', cciPct: 86, cciCol: '#f97316',
      gripTxt: '82% (과긴장)', gripPct: 84, gripCol: '#f97316',
    },
    weak: {
      watchCls: 'COACH_WEAK', chipCls: 'chip warn', chipTxt: '⚠ 파지 압력 부족 (18%)',
      cardCls: 'warn', score: '65점', watchTag: '진동 · 그립 강화',
      title: '③ 파지 압력이 부족해 드라이버가 헛돌음',
      wrong: '암밴드 4방향 FSR 압력이 18%로 숙련자 기준(40~60%)에 크게 못 미쳐, 회전력이 나사에 전달되지 않고 팁이 미끄러지고 있습니다.',
      fix: '손가락 전체로 손잡이를 감싸 FSR 압력이 45% 구간에 들어오도록 단단히 잡으세요. 손목 시계 안쪽 화살표가 멈추면 적정 파지입니다.',
      axisTxt: '+4.2° (기준 ≤5°)', axisPct: 18, axisCol: '#10b981',
      cciTxt: '0.19 (기준 ≤0.30)', cciPct: 20, cciCol: '#10b981',
      gripTxt: '18% (기준 40~60%)', gripPct: 18, gripCol: '#eab308',
    },
    ok: {
      watchCls: 'COACH_OK', chipCls: 'chip ok', chipTxt: '✓ 숙련자와 동기화 완료',
      cardCls: 'ok', score: '96점', watchTag: 'SYNC OK · 진동 OFF',
      title: '✓ 축 · 근효율 · 파지 모두 숙련자와 일치!',
      wrong: '회전축 편차 1.8°(R_uni 0.94), 동시수축 CCI 0.22, 파지 압력 50%로 숙련자의 암묵지 기준 범위 안에 정확히 들어왔습니다.',
      fix: '손목 시계가 초록 링(SYNC OK)으로 바뀌고 진동이 멈춥니다. 이 감각을 유지하며 작업을 이어가세요!',
      axisTxt: '+1.8° (기준 ≤5°)', axisPct: 10, axisCol: '#10b981',
      cciTxt: '0.22 (기준 ≤0.30)', cciPct: 24, cciCol: '#10b981',
      gripTxt: '50% (기준 40~60%)', gripPct: 50, gripCol: '#10b981',
    },
  };
  const COACH_ORDER = ['tilt', 'tense', 'weak', 'ok'];
  const coachSim = { scenario: 'tilt', auto: false, timerId: null };

  function updCoachUI() {
    const sc = COACH_SCENARIOS[coachSim.scenario] || COACH_SCENARIOS.tilt;
    document.querySelectorAll('#coachScenarioBar .coach-pill').forEach((b) => {
      b.classList.toggle('active', b.dataset.coach === coachSim.scenario);
    });
    $('coachErrChip').className = sc.chipCls;
    $('coachErrChip').textContent = sc.chipTxt;
    $('coachDiagCard').className = 'coach-diag-card ' + sc.cardCls;
    $('coachSyncScore').textContent = sc.score;
    $('coachWrongTitle').textContent = sc.title;
    $('coachWrongDetail').textContent = sc.wrong;
    $('coachFixAction').textContent = sc.fix;
    $('coachWatchTag').className = sc.chipCls;
    $('coachWatchTag').textContent = sc.watchTag;
    $('ccAxisTxt').textContent = sc.axisTxt; $('ccAxisBar').style.width = sc.axisPct + '%'; $('ccAxisBar').style.background = sc.axisCol;
    $('ccCciTxt').textContent = sc.cciTxt;   $('ccCciBar').style.width = sc.cciPct + '%';   $('ccCciBar').style.background = sc.cciCol;
    $('ccGripTxt').textContent = sc.gripTxt; $('ccGripBar').style.width = sc.gripPct + '%'; $('ccGripBar').style.background = sc.gripCol;
  }

  function setCoachAuto(on) {
    coachSim.auto = Boolean(on);
    clearInterval(coachSim.timerId);
    coachSim.timerId = null;
    $('btnCoachAuto').textContent = coachSim.auto ? '⏸ 자동 스토리 정지' : '▶ 자동 스토리 재생 (①→②→③→✓)';
    if (coachSim.auto) {
      coachSim.scenario = 'tilt';
      updCoachUI();
      coachSim.timerId = setInterval(() => {
        const idx = COACH_ORDER.indexOf(coachSim.scenario);
        coachSim.scenario = COACH_ORDER[(idx + 1) % COACH_ORDER.length];
        updCoachUI();
      }, 4200);
    }
  }

  $('coachScenarioBar').addEventListener('click', (e) => {
    const b = e.target.closest('.coach-pill'); if (!b) return;
    if (coachSim.auto) setCoachAuto(false);
    coachSim.scenario = b.dataset.coach;
    updCoachUI();
  });
  $('btnCoachAuto').addEventListener('click', () => setCoachAuto(!coachSim.auto));
  updCoachUI();

  // ── DEMO 1: 동작 학습 (4가지 동작 · 7상태 확률 & 미리보기 바) ──
  function buildDemoProbGrid() {
    $('demoProbGrid').innerHTML = DEMO7_CLASSES.map((c) => {
      const info = CLASS_INFO[c] || { short: c };
      const col = CLASS_HEX[c] || '#8e97a6';
      return `<button type="button" class="demo-prob-btn" data-cls="${c}" style="--prob-c:${col}">
        <span class="dp-top">
          <span class="dp-name">${dotHtml(c)}${info.short || info.ko}</span>
          <span class="dp-pct" id="dpPct-${c}">0%</span>
        </span>
        <span class="dp-track"><i id="dpBar-${c}"></i></span>
      </button>`;
    }).join('');
  }
  buildDemoProbGrid();

  $('demoProbGrid').addEventListener('click', (e) => {
    const btn = e.target.closest('.demo-prob-btn'); if (!btn) return;
    const cls = btn.dataset.cls;
    st.demoPreviewCls = (st.demoPreviewCls === cls) ? null : cls;
    updDemoStage();
  });
  $('btnDemoClearPreview').addEventListener('click', () => {
    st.demoPreviewCls = null;
    updDemoStage();
  });
  $('btnDemoToLab').addEventListener('click', () => { location.hash = '#lab'; });
  $('btnDemoFullscreen').addEventListener('click', () => {
    const el = $('demoStageCard');
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    } else if (el && el.requestFullscreen) {
      el.requestFullscreen().catch(() => {});
    }
  });
  document.addEventListener('fullscreenchange', () => {
    $('btnDemoFullscreen').textContent = document.fullscreenElement ? '전체화면 종료' : '전체화면 시연';
  });

  function getDemoLiveState() {
    const alive = S.source !== 'idle';
    const inf = S.infer || null;
    const preview = st.demoPreviewCls;
    const emg = S.norm ? S.norm.emg : [0, 0];
    const fmg = S.norm ? S.norm.fmg : [0, 0, 0, 0];
    const liveForce = Math.min(1.2, 0.55 * 0.5 * ((emg[0] || 0) + (emg[1] || 0)) + 0.45 * ((fmg[0] + fmg[1] + fmg[2] + fmg[3]) / 4));

    if (preview) {
      return {
        cls: preview,
        prob: preview === 'IDLE' ? 0.96 : 0.94,
        force: preview === 'IDLE' ? 0.05 : 0.72,
        inferMs: 1.2,
        connected: alive,
        previewMode: true,
        emg: preview === 'IDLE' ? [0.05, 0.05] : [0.72, 0.58],
        fmg: preview === 'IDLE' ? [0.05, 0.05, 0.05, 0.05] : [0.65, 0.55, 0.45, 0.60],
      };
    }
    const cls = (alive && inf && inf.display_cls) ? inf.display_cls : 'IDLE';
    const probs = (alive && inf && inf.probs) ? inf.probs : {};
    const prob = (probs[cls] != null) ? probs[cls] : ((alive && inf) ? (inf.smooth_prob || 0) : 0);
    return {
      cls,
      prob,
      force: alive ? liveForce : 0,
      inferMs: (alive && inf) ? (inf.infer_ms || 0) : null,
      connected: alive,
      previewMode: false,
      emg: alive ? emg : [0, 0],
      fmg: alive ? fmg : [0, 0, 0, 0],
    };
  }

  function updDemoStage() {
    const ds = getDemoLiveState();
    const info = CLASS_INFO[ds.cls] || { ko: ds.cls, short: ds.cls, cue: '' };
    const isActive = ds.cls !== 'IDLE' && ds.cls !== 'GATE_REJECT';
    const col = CLASS_HEX[ds.cls] || '#15171c';

    // 상단 상태 칩
    const connChip = $('demoConnChip');
    if (S.source === 'live') {
      connChip.className = 'chip ok';
      connChip.innerHTML = `<span class="dot ok"></span>주도자 ESP32 수신 중 (${S.net.sender_ip || 'Wi-Fi'} · ${S.net.sender_rate || 50}Hz)`;
    } else if (S.source === 'sim') {
      connChip.className = 'chip warn';
      connChip.innerHTML = '<span class="dot warn"></span>가상 시뮬레이션 수신 중';
    } else {
      connChip.className = 'chip crit';
      connChip.innerHTML = '<span class="dot crit"></span>주도자 ESP32 대기 중';
    }

    const isActions = st.demoTab === 'actions';
    const isHome = st.demoTab === 'home';
    const modChip = $('demoModelChip');
    modChip.hidden = !(isActions || isHome);
    if (S.active_model) {
      modChip.className = 'chip acc';
      modChip.textContent = `모델 · ${S.active_model}`;
    } else {
      modChip.className = 'chip';
      modChip.textContent = '모델 미학습';
    }

    $('btnDemoToLab').hidden = !(isActions || isHome);
    $('demoPreviewChip').hidden = !(isActions && ds.previewMode);
    $('btnDemoClearPreview').hidden = !(isActions && ds.previewMode);

    // 진동 알림 칩
    const vibChip = $('demoVibChip');
    if (isActive && (ds.connected || ds.previewMode)) {
      vibChip.className = 'chip acc';
      vibChip.innerHTML = '<span class="dot acc"></span>손목 진동 알림 ON';
    } else {
      vibChip.className = 'chip';
      vibChip.textContent = '진동 대기';
    }

    // 시계 아래 큰 안내 박스 (주도자 동작 → 보조자 협업 지시)
    const assistTitle = isActive ? `보조자 대응 · ${info.assist || info.ko}` : (info.assist || '대기 중');
    $('demoCueTitle').textContent = (ds.connected || ds.previewMode)
      ? (ds.previewMode ? `${assistTitle}` : assistTitle)
      : '주도자 신호 대기 중';
    $('demoCueTitle').style.color = (isActive && (ds.connected || ds.previewMode)) ? col : '';
    $('demoCueDesc').textContent = (ds.connected || ds.previewMode)
      ? (info.assistCue || info.cue || '주도자 동작에 맞춰 보조자가 즉시 협업 대응합니다.')
      : '주도자(나)가 암밴드를 차고 동작하거나 아래 동작 버튼을 누르면, 보조자 손목 시계에 알림이 울리며 맞춤 협업 동작을 수행합니다.';
    $('demoCueConf').textContent = (ds.connected || ds.previewMode) ? `${Math.round(ds.prob * 100)}%` : '--';
    $('demoCueForce').textContent = (ds.connected || ds.previewMode) ? `${Math.round(Math.min(1, ds.force) * 100)}%` : '--';
    $('demoCueMs').textContent = ds.inferMs != null ? `${ds.inferMs.toFixed(1)} ms` : '--';

    // 하단 7동작 확률 바
    const probs = (S.source !== 'idle' && S.infer && S.infer.probs) ? S.infer.probs : {};
    DEMO7_CLASSES.forEach((c) => {
      const btn = $('demoProbGrid').querySelector(`.demo-prob-btn[data-cls="${c}"]`);
      if (!btn) return;
      const p = ds.previewMode ? (c === ds.cls ? 0.94 : 0.01) : (probs[c] != null ? probs[c] : 0);
      const pctEl = $('dpPct-' + c), barEl = $('dpBar-' + c);
      if (pctEl) pctEl.textContent = `${Math.round(p * 100)}%`;
      if (barEl) barEl.style.width = `${Math.min(100, p * 100).toFixed(1)}%`;
      btn.classList.toggle('active', !ds.previewMode && ds.connected && ds.cls === c);
      btn.classList.toggle('preview', ds.previewMode && ds.cls === c);
    });
  }

  // ═════════ 1칸: ESP32 암밴드 7채널 센서 (EMG 2 + FSR 4 + IMU 1) ═════════
  const ARMBAND_FSR = [
    { id: 'fmg1', label: 'FSR1', deg: '45°',  pin: 'D32 / GPIO 32 (ADC1)' },
    { id: 'fmg2', label: 'FSR2', deg: '315°', pin: 'D33 / GPIO 33 (ADC1)' },
    { id: 'fmg3', label: 'FSR3', deg: '135°', pin: 'D34 / GPIO 34 (ADC1)' },
    { id: 'fmg4', label: 'FSR4', deg: '225°', pin: 'D35 / GPIO 35 (ADC1)' },
  ];

  function detailFor(ch) {
    const ok = Boolean(S.conn[ch]);
    if (ch.startsWith('fmg')) {
      const k = +ch[3] - 1;
      const meta = ARMBAND_FSR[k] || ARMBAND_FSR[0];
      return {
        tag: 'FSR402 + 누름판 · ESP32', title: `암밴드 ${meta.label} (${meta.deg})`, sub: `${meta.pin} · ${ok ? '연결됨' : '미연결'}`,
        rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['위치 · 핀', `${meta.deg} · ${meta.pin}`], ['원시값', ok ? `${S.raw.fmg[k].toFixed(0)} / 1023` : '--'], ['정규화', ok ? S.norm.fmg[k].toFixed(2) : '--']],
        arr: ok ? (S.strips.fmg[k] || []).map((v) => norm(v, CALIB.fmg_rest[k], CALIB.fmg_grip[k])) : [], max: 1.5, ok,
      };
    }
    if (ch.startsWith('emg')) {
      const k = +ch[3] - 1;
      return {
        tag: 'SICHIRAY EMG · 1 kHz', title: k === 0 ? 'EMG1 폄근 (0° 손바닥 · 위)' : 'EMG2 굽힘근 (180° 손등 · 아래)', sub: `${k === 0 ? 'GPIO 36 (VP)' : 'GPIO 39 (VN)'} · ${ok ? '연결됨' : '미연결'}`,
        rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['위치 · 핀', k === 0 ? '0° 손바닥 · GPIO 36' : '180° 손등 · GPIO 39'], ['RMS', ok ? `${S.raw.emg[k].toFixed(0)}` : '--'], ['정규화', ok ? S.norm.emg[k].toFixed(2) : '--']],
        arr: ok ? (k === 0 ? S.strips.emg1 : S.strips.emg2) : [], max: 500, ok,
      };
    }
    return {
      tag: 'MPU-6050 · I2C 0x68', title: '암밴드 IMU (6축 · 90° 엄지쪽)', sub: `SDA D25 · SCL D26 · 100 Hz · ${ok ? '연결됨' : '미연결'}`,
      rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['Roll · Pitch · Yaw', ok ? `${S.orient.roll}° · ${S.orient.pitch}° · ${S.orient.yaw}°` : '--'], ['ω∥ (PCA 축)', ok ? `${S.omega_now}°/s` : '--'], ['중력 Gz (손바닥)', ok ? `${((S.grav && S.grav[2]) || 0).toFixed(2)}` : '--']],
      arr: ok ? (S.strips.omega || []) : [], max: 300, ok,
    };
  }

  function openDetail(ch) {
    st.sel = ch;
    document.querySelectorAll('#bodymap .sens').forEach((g) => g.classList.toggle('sel', g.dataset.ch === ch));
    $('mapSum').hidden = true; $('detail').hidden = false; updDetail();
  }
  function updDetail() {
    if (!st.sel) return;
    const d = detailFor(st.sel);
    $('dTag').textContent = d.tag; $('dTitle').textContent = d.title; $('dSub').textContent = d.sub;
    $('dRows').innerHTML = d.rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
  }
  document.querySelectorAll('#bodymap .sens').forEach((g) => {
    g.addEventListener('click', () => openDetail(g.dataset.ch));
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDetail(g.dataset.ch); } });
  });
  $('dClose').addEventListener('click', () => {
    st.sel = null; $('detail').hidden = true; $('mapSum').hidden = false;
    document.querySelectorAll('#bodymap .sens').forEach((g) => g.classList.remove('sel'));
  });
  $('btnCalQuick').addEventListener('click', async () => {
    const r = await apiPost('/api/cal/start', {});
    if (r && !r.ok) toast(r.error || '보정을 시작할 수 없습니다');
    else if (r && r.ok) toast(r.msg || '5초 개인 보정 시작 (3초 힘 빼기 → 3초 꽉 쥐기)');
  });

  function updBodymap() {
    const conn = S.conn || {};
    for (let k = 0; k < 4; k++) {
      const key = 'fmg' + (k + 1), ok = Boolean(conn[key]), v = S.norm.fmg[k] || 0;
      const c = ok ? V.seqColor(v) : '#dc3c3d';
      document.querySelectorAll(`#bodymap .sens[data-ch="${key}"]`).forEach((el) => el.classList.toggle('disc', !ok));
      const dot = $('fmg-' + (k + 1)); if (dot) dot.setAttribute('fill', c);
      const flat = $('flat-' + key); if (flat) flat.setAttribute('fill', c);
      const halo = $('fsrH-' + (k + 1));
      if (halo) {
        halo.setAttribute('r', (ok ? 16 + 10 * Math.min(1.2, v) : 18).toFixed(1));
        halo.setAttribute('opacity', (ok ? Math.min(0.32, v * 0.3) : 0.18).toFixed(2));
      }
      const lbl = $('abV-' + key);
      if (lbl) lbl.textContent = ok ? `FSR${k + 1} · ${v.toFixed(2)}` : `FSR${k + 1} · 미연결`;
    }
    for (let k = 0; k < 2; k++) {
      const key = 'emg' + (k + 1), ok = Boolean(conn[key]), v = S.norm.emg[k] || 0;
      const c = ok ? V.seqColor(v) : '#dc3c3d';
      document.querySelectorAll(`#bodymap .sens[data-ch="${key}"]`).forEach((el) => el.classList.toggle('disc', !ok));
      const box = $('emg-' + (k + 1)); if (box) box.setAttribute('fill', c);
      const flat = $('flat-' + key); if (flat) flat.setAttribute('fill', c);
      const lbl = $('abV-' + key);
      if (lbl) lbl.textContent = ok ? `EMG${k + 1} · ${v.toFixed(2)}` : `EMG${k + 1} · 미연결`;
    }
    const imuOk = Boolean(conn.imu);
    document.querySelectorAll('#bodymap .sens[data-ch="imu"]').forEach((el) => el.classList.toggle('disc', !imuOk));
    const gauge = $('imuGauge');
    if (gauge) gauge.setAttribute('transform', `rotate(${imuOk ? (-S.orient.roll).toFixed(1) : '0'})`);
    const imuLbl = $('abV-imu');
    if (imuLbl) imuLbl.textContent = imuOk ? `IMU · ${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s` : 'IMU · 미연결';
    const armRoll = $('armCenterRoll');
    if (armRoll) armRoll.textContent = imuOk ? `${S.orient.roll.toFixed(0)}°` : '--';

    const pct = (v) => `${Math.min(100, Math.max(0, v * 100)).toFixed(1)}%`;
    const emgAny = conn.emg1 || conn.emg2;
    const fmgActive = [0, 1, 2, 3].filter((k) => conn['fmg' + (k + 1)]).map((k) => S.norm.fmg[k] || 0);
    const fm = fmgActive.length ? fmgActive.reduce((a, b) => a + b, 0) / fmgActive.length : 0;
    const fmax = fmgActive.length ? Math.max(...fmgActive) : 0;
    const nFsrOn = fmgActive.filter((v) => v > 0.15).length;

    $('sEmg').textContent = emgAny ? `${(S.norm.emg[0] || 0).toFixed(2)} · ${(S.norm.emg[1] || 0).toFixed(2)}` : '미연결';
    $('sEmgB').style.width = emgAny ? pct(Math.max(S.norm.emg[0] || 0, S.norm.emg[1] || 0) / 1.5) : '0%';
    $('sFmg').textContent = fmgActive.length ? fm.toFixed(2) : '미연결';
    $('sFmgB').style.width = fmgActive.length ? pct(fm / 1.5) : '0%';
    $('sFsrMax').textContent = fmgActive.length ? `${fmax.toFixed(2)} (${nFsrOn}/4)` : '미연결';
    $('sFsrMaxB').style.width = fmgActive.length ? pct(fmax / 1.5) : '0%';
    $('sImu').textContent = imuOk ? `${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s` : '미연결';
    $('sImuB').style.width = imuOk ? pct(Math.abs(S.omega_now || 0) / 300) : '0%';

    $('senseStatusHint').textContent = S.source === 'live'
      ? `ESP32(${S.net.sender_ip}) 실시간 수신 중 · 빨간색 = 미연결/무신호 채널`
      : S.source === 'sim'
        ? '가상 테스트 신호 입력 중 (실제 ESP32 아님) · 스위치를 끄면 실제 대기 상태로 돌아갑니다'
        : '실제 ESP32 신호 대기 중 (UDP 6100) · 연결 안 된 채널은 빨간색 표기';

    if (S.cal) {
      $('calInline').hidden = false;
      $('calBar').style.width = `${(S.cal.progress * 100).toFixed(1)}%`;
      $('calMsg').textContent = S.cal.msg;
    } else {
      $('calInline').hidden = true;
    }
  }

  // ═════════ 2칸: 모델 · 알고리즘 실시간 테스트 ═════════
  function buildVotes() {
    const el = $('votes'); el.innerHTML = '';
    for (let i = 0; i < 5; i++) {
      const d = document.createElement('div'); d.className = 'vote';
      d.innerHTML = `<b>--</b><span>${i === 4 ? '현재' : `t−0.${4 - i}s`}</span>`;
      el.appendChild(d);
    }
  }
  buildVotes();

  const EQS = [
    { key: 'grip', lbl: 'FSR 평균', fmt: (F) => `${(F.fmg_mean ?? F.fsr_max ?? 0).toFixed(2)}`, ok: (F) => (F.fmg_mean ?? 0) >= 0.15 || (F.fsr_max ?? 0) >= 0.15, cmp: '≥ 0.15' },
    { key: 'emg1', lbl: 'EMG1 폄근', fmt: (F) => `${(F.emg1_rms ?? 0).toFixed(2)}`, ok: (F) => (F.emg1_rms ?? 0) >= 0.20, cmp: '손바닥' },
    { key: 'emg2', lbl: 'EMG2 굽힘', fmt: (F) => `${(F.emg2_rms ?? 0).toFixed(2)}`, ok: (F) => (F.emg2_rms ?? 0) >= 0.20, cmp: '손등' },
    { key: 'grav', lbl: '자세 Gz', fmt: (F) => `${(F.grav_z ?? 0) >= 0 ? '+' : ''}${(F.grav_z ?? 0).toFixed(2)}`, ok: (F) => Math.abs(F.grav_z ?? 0) >= 0.45, cmp: '위+/아래−' },
    { key: 'r_uni', lbl: 'R_uni', fmt: (F) => (F.r_uni ?? 0).toFixed(2), ok: (F) => (F.r_uni ?? 0) >= 0.60, cmp: '≥ 0.60' },
    { key: 'theta', lbl: 'Θ∥', fmt: (F) => `${(F.theta_deg ?? 0).toFixed(0)}°`, ok: (F) => (F.theta_deg ?? 0) >= 25, cmp: '≥ 25°' },
    { key: 'gyro', lbl: '회전 ω', fmt: (F) => `${Math.round(F.short_gyro_rms ?? F.gyro_rms ?? 0)}°`, ok: (F) => (F.short_gyro_rms ?? F.gyro_rms ?? 0) >= 35, cmp: '°/s' },
  ];
  $('eqs').innerHTML = EQS.map((q) => `<div class="eq" id="eq-${q.key}"><span>${q.lbl}</span><b>--</b><i>--</i></div>`).join('');
  renderLegends();

  $('modelSelect').addEventListener('change', async (e) => {
    const fn = e.target.value || null;
    const r = await apiPost('/api/lab/activate', { filename: fn });
    if (r && r.ok) toast(fn ? `모델 연결됨: ${fn}` : '모델 해제 — 물리 문턱 대기 모드');
  });
  ['fltHpf', 'fltNotch', 'fltGate', 'fltHyst'].forEach((id) => {
    const key = { fltHpf: 'hpf', fltNotch: 'notch', fltGate: 'gate', fltHyst: 'hyst' }[id];
    $(id).addEventListener('change', (e) => apiPost('/api/options', { [key]: e.target.checked }));
  });
  $('chkSimMode').addEventListener('change', async (e) => {
    const on = e.target.checked;
    $('simActionSelect').hidden = !on;
    const r = await apiPost('/api/sim', { enabled: on, action: $('simActionSelect').value });
    if (!r) { e.target.checked = false; $('simActionSelect').hidden = true; }
  });
  $('simActionSelect').addEventListener('change', (e) => {
    if ($('chkSimMode').checked) apiPost('/api/sim', { enabled: true, action: e.target.value });
  });
  $('btnTestIcon').addEventListener('click', () => apiPost('/api/net/probe', { kind: 'test' }));

  let lastModelListSig = '';
  function syncModelDropdown() {
    const ms = S.models || [];
    const sig = ms.map((m) => m.filename + ':' + m.active).join('|') + '|' + (S.active_model || '');
    if (sig === lastModelListSig) return;
    lastModelListSig = sig;
    const sel = $('modelSelect');
    sel.innerHTML = `<option value="">모델 미적용 (학습 전 · ${S.preset})</option>`
      + ms.filter((m) => m.source !== 'error').map((m) => {
        const tag = m.source === 'real' ? '실제수집' : '합성검증';
        const f1 = m.report ? ` · F1 ${m.report.wrench_f1.toFixed(2)}` : '';
        return `<option value="${m.filename}">${m.filename} [${m.preset} · ${tag}${f1}]</option>`;
      }).join('');
    sel.value = S.active_model || '';
  }

  let lastIcon = '';
  function updModelTest() {
    syncModelDropdown();
    renderLegends();

    const srcChip = $('liveSrcChip');
    if (S.source === 'live') { srcChip.className = 'chip ok'; srcChip.textContent = `실제 ESP32 (${S.net.sender_ip})`; }
    else if (S.source === 'sim') { srcChip.className = 'chip warn'; srcChip.textContent = '가상 테스트 신호'; }
    else { srcChip.className = 'chip crit'; srcChip.textContent = 'ESP32 미연결'; }

    if (S.opts) {
      $('fltHpf').checked = Boolean(S.opts.hpf);
      $('fltNotch').checked = Boolean(S.opts.notch);
      $('fltGate').checked = Boolean(S.opts.gate);
      $('fltHyst').checked = Boolean(S.opts.hyst);
    }
    $('chkSimMode').checked = Boolean(S.sim_enabled);
    $('simActionSelect').hidden = !S.sim_enabled;
    if (S.sim_action) $('simActionSelect').value = S.sim_action;

    const inf = S.infer;
    const isMC = Boolean(inf && inf.multiclass) || S.preset === 'demo7';
    $('spaceMeta').textContent = isMC ? '2D 투영 보기 · 실제 분류는 29차원 7동작 RF (demo7)' : '2D 투영 보기 · 실제 모델 분류는 29차원(v3)';
    const setStage = (id, cls, txt) => { $(id).className = cls; $(id + 'v').textContent = txt; };

    if (!inf || S.source === 'idle') {
      setStage('pm1', 'block', 'ESP32 미연결');
      setStage('pm2', '', '--');
      setStage('pm3', '', '--');
      setStage('pm4', '', S.active_model ? '모델 대기' : '학습 전');
      $('decIcon').innerHTML = ICON.IDLE; $('decIcon').style.background = '#eef0f3'; $('decIcon').style.color = '#6b7280'; lastIcon = '';
      $('decName').textContent = '신호 대기 중';
      $('decEn').textContent = S.active_model ? `${S.active_model}` : '학습된 모델 없음 · 학습소에서 7동작 학습';
      $('decChip').className = 'chip'; $('decChip').textContent = '미연결';
      $('pLabel').textContent = isMC ? 'P(인식 동작)' : 'P(WRENCH)';
      $('pVal').textContent = '--'; $('pFill').style.width = '0%';
      $('voteSum').textContent = '--';
      [...$('votes').children].forEach((c) => { c.className = 'vote'; c.querySelector('b').textContent = '--'; });
      $('diagBox').className = 'diag-box';
      $('diagTitle').textContent = S.active_model ? `활성 모델(${S.active_model}) 준비 완료 · ESP32 대기 중` : '주도자 ESP32 미연결 · 학습된 모델 없음';
      $('diagTag').textContent = 'WAITING';
      $('diagDesc').textContent = S.active_model
        ? '주도자 ESP32가 연결되면 실시간 7동작 추론이 시작됩니다.'
        : '모델 학습소에서 7가지 시연 동작을 6초씩 녹화해 바로 모델을 만들어 보세요.';
      $('diagFix').hidden = true;
      EQS.forEach((q) => { const el = $('eq-' + q.key); el.className = 'eq no'; el.querySelector('b').textContent = '--'; el.querySelector('i').textContent = q.cmp; });
    } else {
      const F = inf.features || {};
      const gripOk = (F.fsr_max ?? 0) >= 0.15 || (F.fmg_mean ?? 0) >= 0.18 || Math.max(F.emg1_rms ?? 0, F.emg2_rms ?? 0) >= 0.20;
      const rotOk = (F.short_gyro_rms ?? F.gyro_rms ?? 0) >= 35 || ((F.r_uni ?? 0) >= 0.60 && (F.theta_deg ?? 0) >= 25);
      setStage('pm1', 'ok', S.source === 'live' ? 'W1 50Hz ✓' : '가상 50Hz');
      setStage('pm2', gripOk ? 'ok' : '', gripOk ? `FSR ${(F.fmg_mean ?? F.fsr_max ?? 0).toFixed(2)}` : '저강도/대기');
      setStage('pm3', rotOk ? 'ok' : '', rotOk ? `ω ${Math.round(F.short_gyro_rms ?? F.gyro_rms ?? 0)}°/s` : `Gz ${(F.grav_z ?? 0).toFixed(2)}`);

      const d = inf.display_cls || 'IDLE';
      const dKo = (CLASS_INFO[d] && CLASS_INFO[d].ko) || d;
      setStage('pm4', inf.state === 1 ? 'ok' : (!inf.gate_passed ? 'block' : ''),
        inf.state === 1 ? (isMC ? dKo : '렌치 확정') : (!inf.gate_passed ? '게이트 차단' : (inf.has_model ? (isMC ? '대기 (IDLE)' : 'RF 대기') : '학습 전')));

      if (lastIcon !== d) {
        $('decIcon').innerHTML = ICON[d] || ICON.IDLE;
        $('decIcon').style.background = TINT[d] || '#eef0f3';
        $('decIcon').style.color = d === 'IDLE' ? '#6b7280' : (CLASS_HEX[d] || '#4b5361');
        lastIcon = d;
      }
      $('decName').textContent = dKo;
      $('decEn').textContent = `${S.active_model || '모델 미학습'} · ${inf.top_class}`;
      $('decChip').className = inf.state === 1 ? 'chip acc' : 'chip';
      $('decChip').textContent = inf.state === 1 ? '확정 · 보조자 출력' : '대기';

      const p = inf.smooth_prob ?? 0;
      const R = S.rule || { enter_prob: 0.55, enter_frames: 3, exit_prob: 0.35, exit_frames: 4 };
      $('pLabel').textContent = isMC ? `P(${(CLASS_INFO[d] && CLASS_INFO[d].short) || d})` : 'P(WRENCH)';
      $('pVal').textContent = p.toFixed(2);
      $('pFill').style.width = `${(p * 100).toFixed(1)}%`;
      $('pFill').style.background = (inf.state === 1 || p >= R.enter_prob) ? (CLASS_HEX[d] || '#257de0') : '#a3aab5';
      $('pThOff').hidden = !S.opts.hyst || isMC;
      $('pTh').style.left = `${(R.enter_prob * 100).toFixed(1)}%`; $('pTh').firstElementChild.textContent = R.enter_prob.toFixed(2);
      $('pThOff').style.left = `${(R.exit_prob * 100).toFixed(1)}%`; $('pThOff').firstElementChild.textContent = R.exit_prob.toFixed(2);
      $('voteRule').textContent = isMC
        ? `7동작 다중 안정화 · 전환 ${R.enter_prob.toFixed(2)}×${R.enter_frames}연속`
        : (S.opts.hyst ? `비대칭 히스테리시스 · ON ${R.enter_prob.toFixed(2)}×${R.enter_frames} / OFF ${R.exit_prob.toFixed(2)}×${R.exit_frames}` : '즉각 판정 (히스테리시스 OFF · 0.55)');
      $('voteSum').textContent = inf.state === 1 ? `확정 유지 중` : `대기 (${inf.on_cnt}/${R.enter_frames})`;

      const vs = S.votes || [];
      [...$('votes').children].forEach((c, i) => {
        const v = vs[vs.length - 5 + i];
        c.className = 'vote' + (v ? (v.pass ? ' pass' : ' fail') : '');
        c.querySelector('b').textContent = v ? v.p.toFixed(2) : '--';
      });

      if (S.demo_mode || isMC) {
        const isIdle = d === 'IDLE';
        $('diagBox').className = isIdle ? 'diag-box' : 'diag-box ok';
        $('diagTitle').textContent = isIdle ? '대기 상태 (IDLE)' : `7동작 모델 실시간 인식 확정 · ${dKo}`;
        $('diagTag').textContent = `${(CLASS_INFO[d] && CLASS_INFO[d].short) || d} ${(p * 100).toFixed(0)}%`;
        $('diagDesc').textContent = `EMG(${(F.emg1_rms ?? 0).toFixed(2)}/${(F.emg2_rms ?? 0).toFixed(2)}) · FSR평균 ${(F.fmg_mean ?? 0).toFixed(2)} · 자세Gz ${(F.grav_z ?? 0).toFixed(2)} · 회전 ${Math.round(F.short_gyro_rms ?? 0)}°/s · 추론 ${inf.infer_ms.toFixed(1)} ms`;
        $('diagFix').hidden = true;
      } else if (inf.state === 1) {
        $('diagBox').className = 'diag-box ok';
        $('diagTitle').textContent = inf.has_model ? '실제 RF 모델 + 물리 게이트 통과 · 확정' : '1차 물리 게이트 통과 (학습 전 미리보기)';
        $('diagTag').textContent = 'WRENCH ON';
        $('diagDesc').textContent = `FMG=${(F.fmg_mean ?? 0).toFixed(2)}, R_uni=${(F.r_uni ?? 0).toFixed(2)}, Θ∥=${(F.theta_deg ?? 0).toFixed(0)}° · 추론 ${inf.infer_ms.toFixed(1)} ms`;
        $('diagFix').hidden = true;
      } else if (!inf.gate_passed) {
        $('diagBox').className = 'diag-box warn';
        $('diagTitle').textContent = '1차 물리 게이트에서 차단됨';
        $('diagTag').textContent = 'GATE REJECT';
        $('diagDesc').textContent = `사유: ${inf.gate_reason}`;
        $('diagFix').hidden = false;
        $('diagFix').textContent = '7동작 시연 모델을 사용하려면 왼쪽 [모델 학습소]에서 7동작 모델을 학습·적용하세요.';
      } else {
        $('diagBox').className = 'diag-box';
        $('diagTitle').textContent = `물리 게이트 통과 · RF 1위 = ${(CLASS_INFO[inf.top_class] && CLASS_INFO[inf.top_class].ko) || inf.top_class}`;
        $('diagTag').textContent = `P=${p.toFixed(2)}`;
        $('diagDesc').textContent = `확률(P=${p.toFixed(2)})이 확정 기준(${R.enter_prob.toFixed(2)}×${R.enter_frames}연속) 미만입니다.`;
        $('diagFix').hidden = true;
      }

      EQS.forEach((q) => {
        const el = $('eq-' + q.key), ok = q.ok(F);
        el.className = 'eq ' + (ok ? 'ok' : 'no');
        el.querySelector('b').textContent = q.fmt(F);
        el.querySelector('i').textContent = (ok ? '✓ ' : '') + q.cmp;
      });
    }

    const recvOk = Boolean(S.net && S.net.receiver_connected);
    $('partnerChip').className = 'chip ' + (recvOk ? 'ok' : (S.source === 'live' ? 'acc' : (S.sim_enabled ? 'warn' : 'crit')));
    $('partnerChip').innerHTML = `<span class="dot ${recvOk ? 'ok' : (S.source === 'live' ? 'acc' : (S.sim_enabled ? 'warn' : 'crit'))}"></span>${recvOk ? '보조자 연결됨' : (S.source === 'live' ? '가상 보조자 미러링' : (S.sim_enabled ? '가상 미리보기' : '미연결'))}`;
    const dispCls = (inf && inf.display_cls) || 'IDLE';
    const dispKo = (CLASS_INFO[dispCls] && CLASS_INFO[dispCls].short) || dispCls;
    $('pmState').textContent = (S.source === 'idle' && !recvOk) ? '연결 없음 (NO LINK)' : S.test_icon ? 'TEST 화면' : (inf && inf.state === 1) ? `${dispKo} · 활성` : '대기 링';
    $('pmAge').textContent = recvOk ? `'WR' state=${inf ? inf.state : 0}` : (S.source === 'live' ? '모니터 시계 미러링' : '송신 대상 없음');
    $('pmRtt').textContent = (recvOk && S.net.rtt_med != null) ? `${S.net.rtt_med} ms (최대 ${S.net.rtt_max} ms)` : '--';
    $('pmInfer').textContent = inf ? `${inf.infer_ms.toFixed(1)} ms` : '--';
  }

  // ═════════ 3칸: Wi-Fi 연결 체크 & 디버깅 ═════════
  ['btnNetCheck', 'btnNetDisc', 'btnNetW1', 'btnNetPing'].forEach((id) => {
    const kind = { btnNetCheck: 'all', btnNetDisc: 'discover', btnNetW1: 'w1', btnNetPing: 'ping' }[id];
    $(id).addEventListener('click', () => apiPost('/api/net/probe', { kind }));
  });

  function updNetwork() {
    const n = S.net || {};
    const sOk = Boolean(n.sender_connected), rOk = Boolean(n.receiver_connected);
    $('nodeSender').classList.toggle('err', !sOk);
    $('nodeRecv').classList.toggle('err', !rOk);
    $('dotSender').className = 'dot ' + (sOk ? 'ok' : 'crit');
    $('dotRecv').className = 'dot ' + (rOk ? 'ok' : 'crit');

    $('ipPcTxt').textContent = n.pc_ip || '허브 미연결';
    $('wPcPorts').textContent = n.udp_bound ? '6002 · 6100 · 6101 열림' : '미바인딩';
    $('wPcModel').textContent = S.active_model || '없음 (학습 전)';

    $('ipSenderTxt').textContent = sOk ? n.sender_ip : '미연결';
    $('wSenderStat').textContent = sOk ? `${n.sender_rate} pkt/s · 손실 ${n.sender_loss_pct}%` : '0.0 pkt/s';
    $('ipRecvTxt').textContent = rOk ? n.receiver_ip : '미연결';
    $('wRecvStat').textContent = (rOk && n.rtt_med != null) ? `${n.rtt_med} ms · 최대 ${n.rtt_max} ms` : '--';

    $('link1').className = 'link-arr ' + (sOk ? 'ok' : 'err');
    $('link1Txt').textContent = sOk ? '실시간 수신 OK' : '수신 패킷 없음';
    $('link2').className = 'link-arr ' + (rOk ? 'ok' : 'err');
    $('link2Txt').textContent = rOk ? '양방향 HELLO/WR OK' : 'HELLO 미수신';

    $('netOverall').className = 'chip ' + (sOk && rOk ? 'ok' : (sOk || rOk ? 'warn' : 'crit'));
    $('netOverall').innerHTML = `<span class="dot ${sOk && rOk ? 'ok' : (sOk || rOk ? 'warn' : 'crit')}"></span>${sOk && rOk ? '양방향 송수신 가능' : sOk ? '주도자 ESP32 연결됨' : rOk ? '보조자만 연결됨' : 'ESP32 미연결'}`;

    const checks = [
      [Boolean(n.udp_bound), '노트북 PC 허브 · UDP 6002 / 6100 / 6101 바인딩',
        n.udp_bound ? `PC 실제 IP ${n.pc_ip}에서 탐색·수신·송신 대기 중` : (n.udp_error || 'uv run python -m main.hub 실행 필요'),
        n.udp_bound ? 'OPEN' : 'OFF'],
      [sOk, '주도자 ESP32 → PC (UDP 6100 W1 스트림)',
        sOk ? `${n.sender_ip} → ${n.pc_ip}:6100 (${n.sender_rate} pkt/s)` : '패킷 미수신 · ESP32 전원, 2.4 GHz 같은 Wi-Fi SSID, Windows 방화벽 UDP 6100 허용 확인',
        sOk ? 'OK' : 'WAIT'],
      [rOk, 'PC ↔ 보조자 수신기 (UDP 6101 · 시연 시 모니터 가상 보조자로 대체 가능)',
        rOk ? `${n.pc_ip}:6101 ↔ ${n.receiver_ip} (RTT ${n.rtt_med ?? '--'} ms)` : '실물 보조자 미연결 · 시연 디스플레이 탭에서 가상 보조자+손목시계로 즉시 시연 가능',
        rOk ? 'OK' : 'VIRTUAL'],
    ];
    $('netChecks').innerHTML = checks.map(([ok, title, sub, badge]) =>
      `<li class="${ok ? 'ok' : 'err'}"><span class="nc-ic">${ok ? '✓' : '·'}</span><div><b>${title}</b><small>${sub}</small></div><em>${badge}</em></li>`
    ).join('');

    const logs = n.log || [];
    $('netLog').innerHTML = logs.length
      ? logs.map((e) => `<li class="${e.lvl || ''}">[${e.t}] ${e.msg}</li>`).join('')
      : '<li>허브에 연결되면 실제 UDP 이벤트가 여기에 기록됩니다.</li>';
  }

  // ═════════ 2. 리셋된 모델 학습소 (7동작 시연 쉬운 학습 스튜디오) ═════════
  const SENSOR_PILLS = [
    ['emg1', 'EMG1'], ['emg2', 'EMG2'],
    ['fmg1', 'FSR1'], ['fmg2', 'FSR2'], ['fmg3', 'FSR3'], ['fmg4', 'FSR4'],
    ['imu', 'IMU'],
  ];
  const TARGET_REC_S = 6.0;
  const PREP_MS = 2000;
  const REC_MS = 6000;

  const recFlow = {
    phase: 'idle', // 'idle' | 'prep' | 'recording'
    label: null,
    sublabel: null,
    ko: '',
    hint: '',
    endMs: 0,
    durMs: 0,
    tickId: null,
  };

  function beep(freq, durMs) {
    if ($('chkRecBeep') && $('chkRecBeep').checked && window.SHLab && window.SHLab.playTone) {
      window.SHLab.playTone(freq, durMs, 0.085);
    }
  }

  function updateRecBannerUI() {
    const banner = $('recBanner');
    if (recFlow.phase === 'idle') {
      banner.hidden = true;
      banner.className = 'rec-banner';
      return;
    }
    const remMs = Math.max(0, recFlow.endMs - performance.now());
    const pct = Math.min(100, Math.max(0, (1 - remMs / Math.max(1, recFlow.durMs)) * 100));
    banner.hidden = false;
    banner.className = 'rec-banner ' + (recFlow.phase === 'prep' ? 'prep' : 'rec');
    $('recBannerTitle').textContent = recFlow.phase === 'prep'
      ? `[준비] ${recFlow.ko} — 자세를 먼저 잡으세요`
      : `● 녹화 중 · ${recFlow.ko} — 그대로 유지하세요!`;
    $('recBannerSub').textContent = recFlow.hint || '';
    $('recBannerTimer').textContent = `${(remMs / 1000).toFixed(1)}s`;
    $('recBannerFill').style.width = `${pct.toFixed(1)}%`;
  }

  async function cancelRecFlow(stopBackend) {
    if (recFlow.tickId) { clearInterval(recFlow.tickId); recFlow.tickId = null; }
    const wasRec = recFlow.phase === 'recording';
    recFlow.phase = 'idle';
    recFlow.label = null;
    recFlow.sublabel = null;
    updateRecBannerUI();
    if (stopBackend && (wasRec || (S.recording && S.recording.active))) {
      await apiPost('/api/lab/record', { action: 'stop' });
    }
    renderStudioCards();
  }

  async function startActionRecord(item) {
    if (!item) return;
    // 같은 동작을 다시 누르면 즉시 정지
    if (recFlow.phase !== 'idle' && recFlow.label === item.label) {
      await cancelRecFlow(true);
      toast(`${item.ko} 녹화를 중단했습니다.`);
      return;
    }
    if (S.recording && S.recording.active && S.recording.label === item.label && !$('chkAutoTimer').checked) {
      await apiPost('/api/lab/record', { action: 'stop' });
      beep(440, 90);
      return;
    }
    if (S.source === 'idle') {
      toast('ESP32 암밴드가 연결되지 않았습니다. 전원을 켜고 신호가 들어오는지 확인하세요.');
      return;
    }
    if (recFlow.phase !== 'idle') await cancelRecFlow(true);

    // 수동 녹화 모드
    if (!$('chkAutoTimer').checked) {
      const r = await apiPost('/api/lab/record', { action: 'start', label: item.label, sublabel: item.sublabel });
      if (r && !r.ok) { toast(r.error || '녹화를 시작할 수 없습니다'); return; }
      beep(880, 110);
      return;
    }

    // 자동 타이머 모드 (2초 준비 → 6초 녹화 → 자동 완료)
    recFlow.phase = 'prep';
    recFlow.label = item.label;
    recFlow.sublabel = item.sublabel;
    recFlow.ko = item.ko;
    recFlow.hint = item.hint;
    recFlow.durMs = PREP_MS;
    recFlow.endMs = performance.now() + PREP_MS;
    beep(520, 90);
    updateRecBannerUI();
    renderStudioCards();

    recFlow.tickId = setInterval(async () => {
      const rem = recFlow.endMs - performance.now();
      if (recFlow.phase === 'prep' && rem <= 0) {
        clearInterval(recFlow.tickId); recFlow.tickId = null;
        const r = await apiPost('/api/lab/record', { action: 'start', label: item.label, sublabel: item.sublabel });
        if (!r || !r.ok) {
          toast((r && r.error) || '녹화를 시작할 수 없습니다');
          await cancelRecFlow(false);
          return;
        }
        recFlow.phase = 'recording';
        recFlow.durMs = REC_MS;
        recFlow.endMs = performance.now() + REC_MS;
        beep(880, 140);
        updateRecBannerUI();
        renderStudioCards();
        recFlow.tickId = setInterval(async () => {
          const r2 = recFlow.endMs - performance.now();
          if (r2 <= 0) {
            clearInterval(recFlow.tickId); recFlow.tickId = null;
            recFlow.phase = 'idle';
            recFlow.label = null;
            recFlow.sublabel = null;
            updateRecBannerUI();
            await apiPost('/api/lab/record', { action: 'stop' });
            beep(660, 100);
            setTimeout(() => beep(990, 140), 120);
            toast(`✓ ${item.ko} 6초 녹화 완료! 다음 동작을 눌러주세요.`);
            renderStudioCards();
          } else {
            updateRecBannerUI();
          }
        }, 50);
      } else {
        updateRecBannerUI();
      }
    }, 50);
  }

  $('btnLabCal').addEventListener('click', async () => {
    const r = await apiPost('/api/cal/start', {});
    if (r && !r.ok) toast(r.error || '보정을 시작할 수 없습니다');
    else if (r && r.ok) toast(r.msg || '5초 개인 보정 시작 (힘 빼고 대기 → 꽉 쥐기)');
  });
  $('labPlotAxes').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-axis]'); if (!b) return;
    labPlotter.setMode(b.dataset.axis);
    $('labPlotAxes').querySelectorAll('button').forEach((x) => x.classList.toggle('active', x === b));
  });
  $('labPlotLegend').innerHTML = DEMO7_CLASSES.map((c) => `<span class="lg">${dotHtml(c)}${(CLASS_INFO[c] && CLASS_INFO[c].short) || c}</span>`).join('');

  function getDemoLabels() {
    return (S.demo_record_labels && S.demo_record_labels.length) ? S.demo_record_labels : SH.DEFAULT_DEMO_RECORD_LABELS;
  }

  function renderStudioCards() {
    const labels = getDemoLabels();
    const ds = S.dataset || { by_label: {}, by_sublabel: {}, total_samples: 0, raw_packets: 0 };
    const rec = S.recording || {};
    let readyCount = 0;

    $('recLabelGrid').innerHTML = labels.map((l) => {
      const cnt = (ds.by_label && ds.by_label[l.label]) || 0;
      const secs = cnt / 10;
      const pct = Math.min(100, (secs / TARGET_REC_S) * 100);
      const isDone = secs >= 4.0;
      if (isDone) readyCount++;
      const isPrep = recFlow.phase === 'prep' && recFlow.label === l.label;
      const isRec = (rec.active && rec.label === l.label) || (recFlow.phase === 'recording' && recFlow.label === l.label);
      const stateCls = isRec ? 'recording' : (isPrep ? 'prep' : (isDone ? 'done' : ''));
      const col = CLASS_HEX[l.label] || '#6b7280';
      const tint = TINT[l.label] || '#eef0f3';
      const statTxt = isRec ? `● 녹화 중 · ${secs.toFixed(1)}s` : (isPrep ? '자세 준비 중...' : (isDone ? `✓ 완료 · ${secs.toFixed(1)}s` : `${secs.toFixed(1)}s / ${TARGET_REC_S.toFixed(0)}s`));

      return `<div class="studio-card ${stateCls}" data-label="${l.label}" data-sub="${l.sublabel}" role="button" tabindex="0">
        <div class="sc-top">
          <span class="sc-title">
            <span class="sc-ic" style="background:${tint};color:${col}">${ICON[l.label] || ICON.IDLE}</span>
            <span>${l.ko}</span>
          </span>
          <kbd>${l.key}</kbd>
        </div>
        <div class="sc-hint">${l.hint}</div>
        <div class="sc-prog-wrap">
          <div class="sc-prog"><i style="width:${pct.toFixed(1)}%"></i></div>
        </div>
        <div class="sc-foot">
          <span class="sc-stat">${statTxt}</span>
          ${cnt > 0 && !isRec && !isPrep ? `<button type="button" class="sc-redo" data-clear-label="${l.label}">다시 녹화</button>` : ''}
        </div>
      </div>`;
    }).join('');

    $('dsTotalTxt').textContent = `완료 ${readyCount}/${labels.length} 동작 · 총 ${ds.total_samples || 0}샘플`;
    $('recStatusChip').className = 'chip ' + ((rec.active || recFlow.phase === 'recording') ? 'crit' : (recFlow.phase === 'prep' ? 'warn' : ''));
    $('recStatusChip').textContent = recFlow.phase === 'prep'
      ? `준비 중 · ${recFlow.ko}`
      : (rec.active ? `녹화 중 · ${(CLASS_INFO[rec.label] && CLASS_INFO[rec.label].short) || rec.label}` : '대기');
    $('btnRecPause').disabled = !rec.active && recFlow.phase === 'idle';

    // 센서 연결 필 (7채널)
    const conn = S.conn || {};
    $('labSensorPills').innerHTML = SENSOR_PILLS.map(([ch, name]) => {
      const cls = S.source === 'idle' ? '' : (conn[ch] ? 'ok' : 'off');
      return `<span class="spill ${cls}"><i></i>${name}</span>`;
    }).join('');

    const picoChip = $('labPicoChip');
    if (S.source === 'live') { picoChip.className = 'chip ok'; picoChip.textContent = `ESP32 연결 (${S.net.sender_rate || 50}Hz)`; }
    else if (S.source === 'sim') { picoChip.className = 'chip warn'; picoChip.textContent = '가상 신호 중'; }
    else { picoChip.className = 'chip crit'; picoChip.textContent = 'ESP32 미연결'; }

    const calChip = $('labCalChip');
    calChip.className = 'chip ' + (S.has_calib ? 'ok' : 'warn');
    calChip.textContent = S.has_calib ? '개인 보정 완료 ✓' : '1단계 보정 권장';

    const inGuard = labPlotter.isInGuard(S);
    $('recGuardChip').hidden = !inGuard;
    if (inGuard) $('recGuardChip').textContent = `전환 안정화 (${labPlotter.guardRemainS(S).toFixed(1)}s)`;

    if (S.cal) {
      $('labCalInline').hidden = false;
      $('labCalBar').style.width = `${(S.cal.progress * 100).toFixed(1)}%`;
      $('labCalMsg').textContent = S.cal.msg;
    } else {
      $('labCalInline').hidden = true;
    }

    const F = (S.infer && S.infer.features) || null;
    const nums = $('labLiveNums');
    if (nums) {
      const e1 = F && F.emg1_rms != null ? F.emg1_rms : (S.norm.emg[0] || 0);
      const e2 = F && F.emg2_rms != null ? F.emg2_rms : (S.norm.emg[1] || 0);
      const fm = F && F.fmg_mean != null ? F.fmg_mean : (S.norm.fmg.reduce((a, b) => a + b, 0) / 4);
      const gz = F && F.grav_z != null ? F.grav_z : ((S.grav && S.grav[2]) || 0);
      const gw = F && F.short_gyro_rms != null ? F.short_gyro_rms : Math.abs(S.omega_now || 0);
      nums.innerHTML = S.source !== 'idle'
        ? `<span>EMG1<b>${e1.toFixed(2)}</b></span>
           <span>EMG2<b>${e2.toFixed(2)}</b></span>
           <span>FSR 평균<b>${fm.toFixed(2)}</b></span>
           <span>자세 Gz<b>${gz >= 0 ? '+' : ''}${gz.toFixed(2)}</b></span>
           <span>회전속도<b>${Math.round(gw)}°/s</b></span>
           <span>준비 동작<b>${readyCount}/${labels.length}</b></span>`
        : `<span>EMG1<b>--</b></span><span>EMG2<b>--</b></span><span>FSR 평균<b>--</b></span><span>자세 Gz<b>--</b></span><span>회전속도<b>--</b></span><span>준비 동작<b>${readyCount}/${labels.length}</b></span>`;
    }
  }

  $('recLabelGrid').addEventListener('click', async (e) => {
    const redo = e.target.closest('.sc-redo');
    if (redo) {
      e.stopPropagation();
      const lbl = redo.dataset.clearLabel;
      const item = getDemoLabels().find((x) => x.label === lbl);
      if (recFlow.phase !== 'idle') await cancelRecFlow(true);
      const r = await apiPost('/api/lab/record', { action: 'clear_label', label: lbl });
      if (r && r.ok) {
        labPlotter.clearLabel(lbl);
        toast(`'${item ? item.ko : lbl}' 녹화만 비웠습니다. 카드를 눌러 다시 녹화하세요.`);
      } else if (r) {
        toast(r.error || '개별 초기화 실패');
      }
      return;
    }
    const card = e.target.closest('.studio-card'); if (!card) return;
    const item = getDemoLabels().find((x) => x.label === card.dataset.label);
    if (item) startActionRecord(item);
  });

  $('btnRecPause').addEventListener('click', () => cancelRecFlow(true));
  $('btnRecClear').addEventListener('click', async () => {
    if (!confirm('지금까지 녹화한 모든 시연 동작 데이터를 초기화할까요?\n(파일은 삭제되지 않고 백업 폴더로 이동합니다.)')) return;
    if (recFlow.phase !== 'idle') await cancelRecFlow(true);
    const r = await apiPost('/api/lab/record', { action: 'clear' });
    if (r && r.ok) {
      labPlotter.clear();
      toast(r.folder ? `기존 녹화 ${r.moved}개를 백업 폴더로 옮기고 초기화했습니다.` : '수집 데이터를 초기화했습니다.');
    } else if (r) toast(r.error || '수집 데이터를 초기화할 수 없습니다');
  });

  // 키보드 숫자 1–7 녹화 시작, 0/Space 정지
  document.addEventListener('keydown', (e) => {
    if (st.view !== 'lab' || near(e, 'input, select, textarea') || e.ctrlKey || e.metaKey || e.altKey) return;
    const labels = getDemoLabels();
    const found = labels.find((l) => l.key === e.key);
    if (found) { e.preventDefault(); startActionRecord(found); }
    else if (e.key === '0' || e.key === ' ') { if (near(e, 'button')) return; e.preventDefault(); cancelRecFlow(true); }
  });

  $('btnTrainReal').addEventListener('click', async () => {
    if (recFlow.phase !== 'idle') await cancelRecFlow(true);
    $('trainErrBox').hidden = true;
    const r = await apiPost('/api/lab/train', { preset: 'demo7', source: 'real' });
    if (r && !r.ok) {
      $('trainErrBox').hidden = false;
      $('trainErrMsg').textContent = r.error || '학습 시작 실패';
    } else if (r && r.ok) {
      toast('7동작 시연 모델 학습을 시작합니다 · 완료 즉시 시연 디스플레이에 자동 적용됩니다!');
    }
  });
  $('btnLabToDemo').addEventListener('click', () => {
    st.demoPreviewCls = null;
    setDemoTab('actions');
    location.hash = '#demo';
  });
  $('btnDeactivateModel').addEventListener('click', async () => {
    const r = await apiPost('/api/lab/activate', { filename: null });
    if (r && r.ok) toast('학습 모델을 해제했습니다.');
  });

  function renderEvalReport(rep, srcText) {
    if (!rep) { $('evalEmpty').hidden = false; $('evalBody').hidden = true; return; }
    $('evalEmpty').hidden = true; $('evalBody').hidden = false;
    $('evAcc').textContent = `${(rep.rf_accuracy * 100).toFixed(1)}%`;
    $('evLda').textContent = rep.lda_accuracy != null ? `LDA ${(rep.lda_accuracy * 100).toFixed(1)}% 대비 ${((rep.rf_accuracy - rep.lda_accuracy) * 100 >= 0 ? '+' : '')}${((rep.rf_accuracy - rep.lda_accuracy) * 100).toFixed(1)}%p` : 'LDA 비교 없음';
    $('evF1').textContent = rep.wrench_f1.toFixed(3);
    $('evPR').textContent = `정밀도 ${rep.wrench_precision.toFixed(2)} · 재현율 ${rep.wrench_recall.toFixed(2)}`;
    $('evFpr').textContent = `${rep.false_alarms_per_min.toFixed(1)}/분`;
    $('evSplit').textContent = `${rep.n_train} / ${rep.n_test}`;
    $('evSrc').textContent = srcText || '블록 단위 분리 검증';

    const subs = Object.entries(rep.sublabel_recall || {});
    $('evSubRecalls').innerHTML = subs.length
      ? subs.map(([k, v]) => {
        const name = (CLASS_INFO[k] && CLASS_INFO[k].ko) || SUBLABEL_KO[k] || k;
        const barCol = v >= 0.85 ? '#0aac23' : (v >= 0.65 ? '#fbb315' : '#dc3c3d');
        return `<div class="sr-row"><span>${name}</span><span class="sr-track"><i style="width:${(v * 100).toFixed(1)}%;background:${barCol}"></i></span><b class="mono">${(v * 100).toFixed(0)}%</b></div>`;
      }).join('')
      : '<div class="muted">동작별 재현율 정보 없음</div>';

    const lbls = rep.labels || [], cm = rep.confusion || [];
    $('evCm').innerHTML = `<tr><th>실제↓ / 예측→</th>${lbls.map((c) => `<th>${(CLASS_INFO[c] && CLASS_INFO[c].short) || c}</th>`).join('')}</tr>`
      + cm.map((row, i) => {
        const sum = row.reduce((a, b) => a + b, 0) || 1;
        return `<tr><th>${(CLASS_INFO[lbls[i]] && CLASS_INFO[lbls[i]].short) || lbls[i]}</th>${row.map((v) => {
          const ratio = v / sum, val = ratio * 1.5;
          return `<td style="background:${V.seqColor(val)};color:${V.inkOn(val)}">${v}<small>${(ratio * 100).toFixed(0)}%</small></td>`;
        }).join('')}</tr>`;
      }).join('');

    const top = (rep.top_features || []).slice(0, 8);
    const mx = top.length ? Math.max(0.05, top[0][1]) : 1;
    $('evImp').innerHTML = top.map(([name, sc]) =>
      `<div class="i-row"><span class="i-name" title="${name}">${FEAT_KO[name] || name}</span><span class="i-track"><i style="width:${((sc / mx) * 100).toFixed(1)}%"></i></span><span class="i-val">${(sc * 100).toFixed(1)}%</span></div>`
    ).join('');
  }

  let lastLabModelsSig = '__init__';
  function updLab() {
    renderStudioCards();

    const tr = S.train || {};
    $('trainProg').hidden = !tr.running && tr.pct === 0;
    if (tr.running || tr.pct > 0) {
      $('trainStage').textContent = tr.stage || '';
      $('trainPct').textContent = `${tr.pct || 0}%`;
      $('trainBar').style.width = `${tr.pct || 0}%`;
    }
    $('btnTrainReal').disabled = Boolean(tr.running);
    if (tr.error) { $('trainErrBox').hidden = false; $('trainErrMsg').textContent = tr.error; }
    if (tr.last_model && tr.last_model.report && (!selectedReport || selectedReport._fn !== tr.last_model.filename)) {
      selectedReport = { _fn: tr.last_model.filename, rep: tr.last_model.report, src: tr.last_model.source_ko };
      renderEvalReport(selectedReport.rep, selectedReport.src);
    }

    const ms = S.models || [];
    const sig = ms.map((m) => `${m.filename}:${m.active}`).join('|');
    if (sig !== lastLabModelsSig) {
      lastLabModelsSig = sig;
      const tb = $('modelTable').querySelector('tbody');
      if (!ms.length) {
        tb.innerHTML = '<tr><td colspan="8" class="muted" style="text-align:center;padding:18px">저장된 모델이 없습니다. 위에서 7개 동작을 녹화하고 학습을 눌러보세요.</td></tr>';
      } else {
        tb.innerHTML = ms.map((m) => {
          const rep = m.report;
          const badge = m.active ? '<span class="badge ok">시연 적용 중</span>' : '<span class="badge">보관됨</span>';
          const srcB = m.source === 'real' ? '<span class="badge acc">실제 수집</span>' : '<span class="badge warn">합성 검증</span>';
          return `<tr>
            <td class="mono"><b>${m.filename}</b></td>
            <td class="mono">${m.preset} (${m.n_features}D)</td>
            <td>${srcB}</td>
            <td class="mono">${m.created_at}</td>
            <td class="num">${rep ? (rep.rf_accuracy * 100).toFixed(1) + '%' : '--'}</td>
            <td class="num">${rep ? rep.wrench_f1.toFixed(3) : '--'}</td>
            <td>${badge}</td>
            <td>
              ${m.active ? '' : `<button class="link-btn" type="button" data-act="${m.filename}">시연에 적용</button>`}
              ${rep ? `<button class="link-btn" type="button" data-rep="${m.filename}">리포트</button>` : ''}
              <button class="link-btn danger" type="button" data-del="${m.filename}">삭제</button>
            </td>
          </tr>`;
        }).join('');
        if (!selectedReport) {
          const firstWithRep = ms.find((m) => m.active && m.report) || ms.find((m) => m.report);
          if (firstWithRep) {
            selectedReport = { _fn: firstWithRep.filename, rep: firstWithRep.report, src: firstWithRep.source_ko };
            renderEvalReport(selectedReport.rep, selectedReport.src);
          }
        }
      }
    }
  }

  $('modelTable').addEventListener('click', async (e) => {
    const a = e.target.closest('[data-act]');
    if (a) {
      const r = await apiPost('/api/lab/activate', { filename: a.dataset.act });
      if (r && r.ok) toast(`${a.dataset.act} 모델을 시연 디스플레이에 적용했습니다`);
      return;
    }
    const rp = e.target.closest('[data-rep]');
    if (rp) {
      const m = (S.models || []).find((x) => x.filename === rp.dataset.rep);
      if (m && m.report) { selectedReport = { _fn: m.filename, rep: m.report, src: m.source_ko }; renderEvalReport(m.report, m.source_ko); }
      return;
    }
    const dl = e.target.closest('[data-del]');
    if (dl) {
      if (!confirm(`${dl.dataset.del} 모델 파일을 삭제할까요?`)) return;
      const r = await apiPost('/api/lab/delete', { filename: dl.dataset.del });
      if (r && r.ok) { if (selectedReport && selectedReport._fn === dl.dataset.del) { selectedReport = null; renderEvalReport(null); } toast('모델 파일을 삭제했습니다'); }
    }
  });

  // ═════════ 3. 손동작 재현 (숙련자 실측 vs 보조자 비교 · 암밴드 FSR 4ch) ═════════
  function buildFingerCompareRows() {
    $('fingerCmp').innerHTML = ARMBAND_FSR.map((fs, i) => `
      <div class="fg-row">
        <b>${fs.label}</b>
        <div class="fg-bars">
          <div class="fg-track exp"><i id="fge-${i}"></i></div>
          <div class="fg-track nov"><i id="fgn-${i}"></i></div>
        </div>
        <span class="fg-val" id="fgv-${i}">--</span>
      </div>`).join('');
  }
  document.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => {
    const p = window.SHHand.PRESETS[b.dataset.preset];
    if (p) { sharedCam.az = p[0]; sharedCam.el = p[1]; sharedCam.dist = p[2]; }
    document.querySelectorAll('[data-preset]').forEach((x) => x.classList.toggle('active', x === b));
  }));
  $('btnZero').addEventListener('click', () => { sharedCam.yaw0Exp = S.orient.yaw; sharedCam.yaw0Nov = S.orient.yaw; toast('정면(Yaw 0°) 기준을 맞췄습니다'); });
  $('noviceProfile').addEventListener('change', (e) => { st.noviceMode = e.target.value; });

  function computeNoviceDerived() {
    if (st.noviceMode === 'none' || S.source === 'idle') return null;
    const np = NOVICE_PROFILES[st.noviceMode];
    const rad = np.tiltDeg * Math.PI / 180;
    const u = S.u1 || [0, 1, 0];
    const nuRaw = [u[0] * Math.cos(rad) + u[1] * Math.sin(rad) * 0.72, u[1] * Math.cos(rad) - u[0] * Math.sin(rad) * 0.45, u[2] + Math.sin(rad) * 0.65];
    const nl = Math.hypot(nuRaw[0], nuRaw[1], nuRaw[2]) || 1;
    const nu = nuRaw.map((v) => v / nl);
    const tipN = S.norm.tip.map((v, i) => Math.min(1.45, v * np.tipScale[i]));
    const fmgN = S.norm.fmg.map((v) => Math.min(1.45, v * np.gripMul));
    const emgN = [Math.min(1.45, (S.norm.emg[0] || 0) * np.gripMul), Math.min(1.45, (S.norm.emg[1] || 0) * np.gripMul * np.cciMul)];
    const eSum = emgN[0] + emgN[1];
    const cci = eSum > 1e-4 ? (2 * Math.min(emgN[0], emgN[1]) / eSum) * 0.5 * eSum : 0;
    const fGrip = 0.45 * 0.5 * eSum + 0.35 * (fmgN.reduce((a, b) => a + b, 0) / 4) + 0.20 * (tipN.reduce((a, b) => a + b, 0) / 4);
    const thetaExp = (S.infer && S.infer.features && S.infer.features.theta_deg) || 0;
    return {
      orient: { roll: S.orient.roll * np.speedMul, pitch: S.orient.pitch + np.tiltDeg * 0.35, yaw: S.orient.yaw * np.speedMul },
      u1: nu, rUni: Math.max(0, Math.min(1, S.r_uni * np.rMul)),
      omegaPar: S.omega_now * np.speedMul, thetaPar: thetaExp * np.speedMul,
      tipN, fmgN, emgN, cci, fGrip,
    };
  }

  function updHandComparison() {
    const alive = S.source !== 'idle';
    const F = (S.infer && S.infer.features) || {};
    const expFGrip = 0.45 * 0.5 * ((S.norm.emg[0] || 0) + (S.norm.emg[1] || 0))
      + 0.35 * (S.norm.fmg.reduce((a, b) => a + b, 0) / 4) + 0.20 * (S.norm.tip.reduce((a, b) => a + b, 0) / 4);

    if (!alive) {
      $('expActionTag').className = 'chip crit'; $('expActionTag').textContent = '미연결';
      $('expHudTop').textContent = '신호 없음';
      $('expHud').textContent = '주도자 ESP32 미연결';
      ['expR', 'expW', 'expF', 'expC', 'novR', 'novW', 'novF', 'novC', 'dAxis', 'dRuni', 'dOmega', 'dGrip'].forEach((id) => { $(id).textContent = '--'; });
      ['dAxisB', 'dRuniB', 'dOmegaB', 'dGripB'].forEach((id) => { $(id).style.width = '0%'; });
      $('novSyncChip').className = 'chip'; $('novSyncChip').textContent = '입력 없음';
      $('novHudTop').textContent = '입력 없음'; $('novHud').textContent = '보조자 입력 없음';
      for (let i = 0; i < 4; i++) { $('fge-' + i).style.width = '0%'; $('fgn-' + i).style.width = '0%'; $('fgv-' + i).textContent = '--'; }
      $('coachMsg').textContent = '주도자 ESP32가 연결되면 실제 IMU 자세·PCA 회전축·실측 힘 벡터가 여기에 표시됩니다.';
      return;
    }

    const disp = (S.infer && S.infer.display_cls) || 'IDLE';
    $('expActionTag').className = 'chip ' + (disp !== 'IDLE' ? 'acc' : '');
    $('expActionTag').textContent = (CLASS_INFO[disp] && CLASS_INFO[disp].ko) || disp;
    $('expHudTop').textContent = `R_uni ${S.r_uni.toFixed(2)} · ω∥ ${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s`;
    $('expHud').innerHTML = `Roll ${S.orient.roll.toFixed(0)}° · Pitch ${S.orient.pitch.toFixed(0)}°<br>u₁ [${S.u1.map((v) => v.toFixed(2)).join(', ')}]`;
    $('expR').textContent = `R_uni ${S.r_uni.toFixed(2)}`;
    $('expW').textContent = `${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s · ${(F.theta_deg ?? 0).toFixed(0)}°`;
    $('expF').textContent = `${expFGrip.toFixed(2)} · max ${(F.fmg_max ?? Math.max(...S.norm.fmg)).toFixed(2)}`;
    $('expC').textContent = `CCI ${(F.emg_cci ?? 0).toFixed(2)}`;

    const nv = computeNoviceDerived();
    if (!nv) {
      $('novSyncChip').className = 'chip'; $('novSyncChip').textContent = '보조자 입력 없음';
      $('novHudTop').textContent = '비교 프리셋 선택 가능';
      $('novHud').textContent = '보조자 입력 없음 (상단에서 비교 프리셋 선택 가능)';
      ['novR', 'novW', 'novF', 'novC', 'dAxis', 'dRuni', 'dOmega', 'dGrip'].forEach((id) => { $(id).textContent = '--'; });
      ['dAxisB', 'dRuniB', 'dOmegaB', 'dGripB'].forEach((id) => { $(id).style.width = '0%'; });
      for (let i = 0; i < 4; i++) {
        $('fge-' + i).style.width = `${Math.min(100, ((S.norm.fmg[i] || 0) / 1.3) * 100).toFixed(0)}%`;
        $('fgn-' + i).style.width = '0%';
        $('fgv-' + i).textContent = `${(S.norm.fmg[i] || 0).toFixed(2)} / --`;
      }
      $('coachMsg').textContent = '주도자 실측 데이터를 표시 중입니다. 상단에서 보조자 비교 패턴을 선택하면 기준축과 편차를 나란히 비교할 수 있습니다.';
      return;
    }

    $('novHudTop').textContent = `R_uni ${nv.rUni.toFixed(2)} · ω∥ ${nv.omegaPar >= 0 ? '+' : ''}${nv.omegaPar.toFixed(0)}°/s`;
    $('novHud').innerHTML = `Roll ${nv.orient.roll.toFixed(0)}° · Pitch ${nv.orient.pitch.toFixed(0)}°<br>u₁ [${nv.u1.map((v) => v.toFixed(2)).join(', ')}]`;
    $('novR').textContent = `R_uni ${nv.rUni.toFixed(2)}`;
    $('novW').textContent = `${nv.omegaPar >= 0 ? '+' : ''}${nv.omegaPar.toFixed(0)}°/s · ${nv.thetaPar.toFixed(0)}°`;
    $('novF').textContent = `${nv.fGrip.toFixed(2)} · max ${Math.max(...nv.fmgN).toFixed(2)}`;
    $('novC').textContent = `CCI ${nv.cci.toFixed(2)}`;

    const cosA = Math.min(1, Math.abs(S.u1[0] * nv.u1[0] + S.u1[1] * nv.u1[1] + S.u1[2] * nv.u1[2]));
    const dAxis = Math.acos(cosA) * 180 / Math.PI;
    const dRuni = nv.rUni - S.r_uni;
    const omegaRatio = (F.theta_deg ?? 0) > 10 ? (nv.thetaPar / Math.max(1, F.theta_deg)) * 100 : 100;
    const gripDiff = expFGrip > 0.12 ? ((nv.fGrip - expFGrip) / expFGrip) * 100 : 0;

    $('dAxis').textContent = `${dAxis.toFixed(1)}°`; $('dAxisB').style.width = `${Math.min(100, (dAxis / 35) * 100).toFixed(0)}%`;
    $('dAxisB').style.background = dAxis > 12 ? '#dc3c3d' : dAxis > 7 ? '#fbb315' : '#0aac23';
    $('dRuni').textContent = `${S.r_uni.toFixed(2)} → ${nv.rUni.toFixed(2)}`; $('dRuniB').style.width = `${Math.min(100, nv.rUni * 100).toFixed(0)}%`;
    $('dOmega').textContent = `${omegaRatio.toFixed(0)}% 수준`; $('dOmegaB').style.width = `${Math.min(100, omegaRatio).toFixed(0)}%`;
    $('dGrip').textContent = `${gripDiff >= 0 ? '+' : ''}${gripDiff.toFixed(0)}%`; $('dGripB').style.width = `${Math.min(100, (nv.fGrip / 1.2) * 100).toFixed(0)}%`;

    for (let i = 0; i < 4; i++) {
      $('fge-' + i).style.width = `${Math.min(100, ((S.norm.fmg[i] || 0) / 1.3) * 100).toFixed(0)}%`;
      $('fgn-' + i).style.width = `${Math.min(100, (nv.fmgN[i] / 1.3) * 100).toFixed(0)}%`;
      $('fgv-' + i).textContent = `${(S.norm.fmg[i] || 0).toFixed(2)} / ${nv.fmgN[i].toFixed(2)}`;
    }

    const cues = [];
    if (dAxis > 10) cues.push(`회전축이 숙련자보다 ${dAxis.toFixed(0)}° 기울어졌습니다`);
    if (dRuni < -0.14) cues.push(`단축성 R_uni가 ${Math.abs(dRuni).toFixed(2)} 낮습니다`);
    if (gripDiff < -18) cues.push(`파지 힘이 ${Math.abs(gripDiff).toFixed(0)}% 약합니다`);
    else if (gripDiff > 18) cues.push(`파지 힘이 +${gripDiff.toFixed(0)}% 과긴장 상태입니다`);
    $('novSyncChip').className = 'chip ' + (cues.length === 0 ? 'ok' : 'warn');
    $('novSyncChip').textContent = cues.length === 0 ? '숙련자와 동기화됨 ✓' : `편차 ${cues.length}건`;
    $('coachMsg').textContent = cues.length ? cues.join(' · ') + '.' : `회전축 편차 ${dAxis.toFixed(1)}° 이내로 숙련자 궤적과 일치합니다.`;
  }

  // ───────── 서버 상태 반영 & 캔버스 렌더 루프 ─────────
  function updLiveStrip() {
    const wf = $('lsWifi'), wfTxt = $('lsWifiTxt');
    const im = $('lsImu'), imTxt = $('lsImuTxt');
    if (!wf || !im) return;
    const net = (S && S.net) || {};
    const conn = (S && S.conn) || {};
    const raw = (S && S.raw) || {};
    const ori = (S && S.orient) || {};
    const fmg = raw.fmg || [0, 0, 0, 0];
    const emg = raw.emg || [0, 0];

    if (!hubOnline) {
      wf.className = 'ls-pill off';
      wfTxt.textContent = '허브 미연결';
    } else if (demoOn || S.source === 'sim') {
      wf.className = 'ls-pill sim';
      wfTxt.textContent = '시뮬레이터 · 50 Hz';
    } else if (net.sender_connected) {
      wf.className = 'ls-pill ok';
      const hz = Number(net.sender_rate || 0).toFixed(1);
      wfTxt.textContent = `Wi-Fi 연결됨 · ${hz} Hz (${net.sender_ip || 'ESP32'})`;
    } else {
      wf.className = 'ls-pill off';
      wfTxt.textContent = 'ESP32 미연결 · 0.0 Hz';
    }

    const alive = hubOnline && (demoOn || S.source === 'sim' || net.sender_connected);
    if (alive && conn.imu) {
      im.className = 'ls-pill ok';
      imTxt.textContent = `IMU OK · R${Math.round(ori.roll || 0)}° P${Math.round(ori.pitch || 0)}°`;
    } else {
      im.className = 'ls-pill off';
      imTxt.textContent = 'IMU OFF';
    }

    for (let i = 0; i < 4; i++) {
      const el = $('lsF' + (i + 1));
      if (!el) continue;
      const v = Math.round(fmg[i] || 0);
      el.querySelector('b').textContent = v;
      el.classList.toggle('hot', alive && v >= 30);
    }
    for (let i = 0; i < 2; i++) {
      const el = $('lsE' + (i + 1));
      if (!el) continue;
      const v = Math.round(emg[i] || 0);
      el.querySelector('b').textContent = v;
      el.classList.toggle('hot', alive && conn['emg' + (i + 1)]);
    }
  }

  function applyServerState(data) {
    lastRealState = data;
    if (demoOn) return;
    S = data;
    updLiveStrip();
    labPlotter.feed(S);
    if (st.view === 'demo') { updDemoStage(); }
    else if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
    else if (st.view === 'lab') { updLab(); }
    else if (st.view === 'hand') { updHandComparison(); }
  }

  const freezeMode = location.search.includes('freeze=1');

  buildFingerCompareRows();
  setView(location.hash.slice(1) || 'demo');
  updDemoStage(); updBodymap(); updModelTest(); updNetwork(); updLab(); updHandComparison();
  fetchStateOnce().then(() => { if (freezeMode) frame(performance.now()); });
  if (!freezeMode) connectSSE();

  function frame(now) {
    if (st.view === 'demo') {
      if (DS) {
        if (st.demoTab === 'actions') {
          const ds = getDemoLiveState();
          DS.drawAssistant($('assistantCanvas'), { ...ds, nowMs: now });
          DS.drawWatchStage($('watchStageCanvas'), { ...ds, nowMs: now });
        } else if (st.demoTab === 'fatigue') {
          const fs = stepFatigue(now);
          updFatigueUI(fs);
          DS.drawFatigueAssistant($('fatigueAssistantCanvas'), { fatigue: fs.level, holding: fs.holding, nowMs: now, sourceLabel: fs.srcLbl });
          DS.drawWatchStage($('fatigueWatchCanvas'), { cls: 'FATIGUE', fatigue: fs.level, nowMs: now, connected: true });
        } else if (st.demoTab === 'coach') {
          const liveSpd = S.source === 'live' ? Math.max(0.7, Math.min(1.6, Math.abs(S.omega_now || 0) / 110 + 0.7)) : 1.0;
          const sc = COACH_SCENARIOS[coachSim.scenario] || COACH_SCENARIOS.tilt;
          DS.drawCoachScene($('coachAssistantCanvas'), { role: 'assistant', scenario: coachSim.scenario, nowMs: now, liveSpeed: liveSpd });
          DS.drawWatchStage($('coachWatchCanvas'), { cls: sc.watchCls, nowMs: now, connected: true });
        }
      }
    } else if (st.view === 'live') {
      V.drawStrips($('strips'), S, { fingers: fingers(), hover: hov.strips });
      V.drawScatter($('scatter'), S, hov.scatter);
      V.drawTimeline($('timeline'), S, hov.timeline);
      V.drawPartner($('partner'), S, now);
      if (st.sel) { const d = detailFor(st.sel); V.drawSpark($('dSpark'), d.arr, d.max, d.ok ? '#257de0' : '#dc3c3d'); }
    } else if (st.view === 'lab') {
      const lp = $('labLivePlot');
      if (lp) labPlotter.draw(lp, S);
    } else if (st.view === 'hand') {
      const F = (S.infer && S.infer.features) || {};
      const alive = S.source !== 'idle';
      handExp.render({
        orient: S.orient, posMm: S.pos_mm || [0, 0, 0], pivotMm: S.pivot_mm || null,
        action: S.demo_mode ? S.demo_action : (alive && S.infer && S.infer.state === 1 ? 'WRENCH' : 'IDLE'),
        u1: S.u1, rUni: S.r_uni, omegaPar: S.omega_now,
        tipN: S.norm.tip, fmgN: S.norm.fmg, emgN: S.norm.emg, cci: F.emg_cci || 0,
        conn: S.conn, fourth: st.fourth, isWrench: alive && S.infer && S.infer.state === 1,
      });
      const nv = computeNoviceDerived();
      handNov.render(nv ? {
        orient: nv.orient, posMm: S.pos_mm || [0, 0, 0], pivotMm: S.pivot_mm || null,
        action: S.demo_mode ? S.demo_action : (alive && S.infer && S.infer.state === 1 ? 'WRENCH' : 'IDLE'),
        u1: nv.u1, ghostU1: $('optGhostAxis').checked ? S.u1 : null,
        rUni: nv.rUni, omegaPar: nv.omegaPar,
        tipN: nv.tipN, fmgN: nv.fmgN, emgN: nv.emgN, cci: nv.cci,
        conn: null, fourth: st.fourth, isWrench: alive && S.infer && S.infer.state === 1,
      } : {
        orient: { roll: 0, pitch: 0, yaw: 0 }, u1: [0, 1, 0], ghostU1: null,
        rUni: 0, omegaPar: 0, tipN: [0, 0, 0, 0], fmgN: [0, 0, 0, 0], emgN: [0, 0], cci: 0,
        conn: { fmg1: false, fmg2: false, fmg3: false, fmg4: false, emg1: false, emg2: false, imu: false, T: false, I: false, M: false, P: false },
        fourth: st.fourth, isWrench: false,
      });
    }
    if (!freezeMode) requestAnimationFrame(frame);
  }
  frame(performance.now());
})();
