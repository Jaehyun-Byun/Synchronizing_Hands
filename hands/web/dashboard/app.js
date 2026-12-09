// app.js · 실제 허브(hub.py) SSE/REST 연동 컨트롤러 (실시간 모니터 · 그룹 A/B/C 모델 학습소 · 손동작 재현)
(function () {
  'use strict';
  const SH = window.SH, V = window.SHViz;
  const { CLASSES, DEMO_CLASSES, CLASS_INFO, CLASS_HEX, NOVICE_PROFILES, SUBLABEL_KO, CALIB, norm } = SH;

  let S = SH.createEmptyState();
  let lastRealState = S;
  let demoOn = false;
  let demoTimer = null;
  const demoSim = SH.createDemoSimulator();
  let hubOnline = false;
  let selectedReport = null; // 학습소 리포트 영역에 보여줄 실제 EvaluationReport

  const sharedCam = window.SHHand.createSharedCam();
  const handExp = new window.SHHand.PhysHand3D(document.getElementById('handExpert'), sharedCam, 'expert');
  const handNov = new window.SHHand.PhysHand3D(document.getElementById('handNovice'), sharedCam, 'novice');

  const $ = (id) => document.getElementById(id);
  const st = { view: 'live', labAction: 'WRENCH', theoryOpen: true, sel: null, fourth: 'P', noviceMode: 'none' };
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
    WRENCH: '<svg viewBox="0 0 24 24"><path d="M14.7 6.3a4 4 0 0 0-5.2 5.2l-5.6 5.6a1.7 1.7 0 0 0 2.4 2.4l5.6-5.6a4 4 0 0 0 5.2-5.2l-2.5 2.5-2.3-.6-.6-2.3z"/></svg>',
    DRIVER: '<svg viewBox="0 0 24 24"><path d="M14 4l6 6-3 3-6-6 3-3zM12 8l-8 8v4h4l8-8"/></svg>',
    PRESS: '<svg viewBox="0 0 24 24"><path d="M12 4v10m0 0l-4-4m4 4l4-4M5 19h14"/></svg>',
    LIFT: '<svg viewBox="0 0 24 24"><path d="M12 19V7m0 0l-5 5m5-5l5 5M5 4h14"/></svg>',
    GRIP_STILL: '<svg viewBox="0 0 24 24"><rect x="5" y="8" width="14" height="9" rx="3"/><path d="M9 8V6M12 8V5.5M15 8V6"/></svg>',
    WAVE_EMPTY: '<svg viewBox="0 0 24 24"><path d="M3 12c2-3.5 4-3.5 6 0s4 3.5 6 0 4-3.5 6 0"/></svg>',
    OTHER_TOOL: '<svg viewBox="0 0 24 24"><path d="M14 4l6 6-2 2-6-6 2-2zM4 20l9-9"/></svg>',
  };
  const TINT = { IDLE: '#eef0f3', WRENCH: '#eaf2fd', DRIVER: '#f3eeff', PRESS: '#fdeee6', LIFT: '#e2f7f2', GRIP_STILL: '#fdeee6', WAVE_EMPTY: '#e2f7f2', OTHER_TOOL: '#f3eeff' };

  // ───────── 알림 · API 호출 ─────────
  let toastT = 0;
  function toast(msg) {
    const t = $('toast'); t.textContent = msg; t.classList.add('show');
    clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 3400);
  }

  async function apiPost(path, body) {
    if (!hubOnline) {
      toast('허브가 실행 중이 아닙니다. 터미널에서 uv run python -m hands.hub --open 을 먼저 실행하세요.');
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
    };
  }

  // ───────── 화면 전환 ─────────
  function setView(v) {
    if (!['live', 'lab', 'hand'].includes(v)) v = 'live';
    st.view = v;
    document.querySelectorAll('.view').forEach((s) => s.classList.toggle('active', s.id === 'view-' + v));
    document.querySelectorAll('.nav a').forEach((a) => {
      const on = a.dataset.view === v; a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    $('viewTitle').textContent = $('view-' + v).dataset.title;
    $('demoSimWrap').hidden = v === 'lab';
    if (v === 'lab' && demoOn) setDemoMode(false);
    if (v === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
    else if (v === 'lab') { updLab(); }
    else if (v === 'hand') { updHandComparison(); }
  }

  // ───────── 상단 사전 학습 5동작 클러스터링 시뮬레이터 토글 ─────────
  function renderLegends() {
    const clsList = demoOn ? DEMO_CLASSES : CLASSES;
    $('scatterLegend').innerHTML = clsList.map((c) => `<span class="lg">${dotHtml(c)}${CLASS_INFO[c].ko}</span>`).join('');
    $('classLegend').innerHTML = clsList.map((c) => `<span class="lg">${dotHtml(c)}${CLASS_INFO[c].ko}</span>`).join('')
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
      toast('시뮬레이터 ON — 5개 동작(렌치·드라이버·나사 누르기·들기·쉬기) 클러스터링 데모');
    } else {
      clearInterval(demoTimer);
      demoTimer = null;
      S = lastRealState;
      if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
      else if (st.view === 'hand') { updHandComparison(); }
      toast('시뮬레이터 OFF — 실제 Pico 실시간 모드로 복귀했습니다');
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

  // ═════════ 1칸: 숙련자 손 · 팔뚝 센서 ═════════
  const TIP_POS = { T: [477, 329], I: [585, 257], M: [602, 216], P: [546, 142], R: [585, 179] };
  function placeFingers() {
    const set = fingers();
    ['T', 'I', 'M', 'P'].forEach((id, i) => {
      const pos = i < 3 ? TIP_POS[id] : TIP_POS[st.fourth];
      $('fsrG-' + id).setAttribute('transform', `translate(${pos[0]} ${pos[1]})`);
      $('fsrN-' + id).textContent = set[i].ko;
    });
    const none = st.fourth === 'P' ? TIP_POS.R : TIP_POS.P;
    const ns = $('noSensor'); ns.setAttribute('x', none[0] + 16); ns.setAttribute('y', none[1] + 4);
    ns.textContent = (st.fourth === 'P' ? '약지' : '소지') + ' · 센서 없음';
    buildFingerCompareRows();
  }

  function detailFor(ch) {
    const f = fingers(), ok = Boolean(S.conn[ch]);
    const fi = { T: 0, I: 1, M: 2, P: 3 }[ch];
    if (fi !== undefined) return {
      tag: 'FSR402 · 손끝 압력', title: `${f[fi].ko} 끝 FSR`, sub: `MCP3008 CH${fi + 4} · ${ok ? '연결됨' : '미연결'}`,
      rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['입력 핀', `MCP3008 CH${fi + 4}`], ['원시값', ok ? `${S.raw.tip[fi].toFixed(0)} / 1023` : '--'], ['정규화', ok ? S.norm.tip[fi].toFixed(2) : '--']],
      arr: ok ? (S.strips.tip[fi] || []).map((v) => norm(v, CALIB.tip_rest[fi], CALIB.tip_grip[fi])) : [], max: 1.5, ok,
    };
    if (ch.startsWith('fmg')) {
      const k = +ch[3] - 1;
      return {
        tag: 'FSR402 + TPU 돔 · 팔뚝 FMG', title: `팔뚝 FMG ${k + 1}`, sub: `MCP3008 CH${k} · ${ok ? '연결됨' : '미연결'}`,
        rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['입력 핀', `MCP3008 CH${k}`], ['원시값', ok ? `${S.raw.fmg[k].toFixed(0)} / 1023` : '--'], ['정규화', ok ? S.norm.fmg[k].toFixed(2) : '--']],
        arr: ok ? (S.strips.fmg[k] || []).map((v) => norm(v, CALIB.fmg_rest[k], CALIB.fmg_grip[k])) : [], max: 1.5, ok,
      };
    }
    if (ch.startsWith('emg')) {
      const k = +ch[3] - 1;
      return {
        tag: '근전도 EMG · 1 kHz', title: k === 0 ? 'EMG1 굽힘근' : 'EMG2 폄근', sub: `GP${26 + k} (ADC${k}) · ${ok ? '연결됨' : '미연결'}`,
        rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['입력 핀', k === 0 ? 'GP26 · ADC0' : 'GP27 · ADC1'], ['RMS', ok ? `${S.raw.emg[k].toFixed(0)}` : '--'], ['정규화', ok ? S.norm.emg[k].toFixed(2) : '--']],
        arr: ok ? (k === 0 ? S.strips.emg1 : S.strips.emg2) : [], max: 500, ok,
      };
    }
    return {
      tag: 'MPU-6050 · I2C 0x68', title: '손등 IMU (6축)', sub: `I2C0 0x68 · 100 Hz · ${ok ? '연결됨' : '미연결'}`,
      rows: [['연결 상태', ok ? '신호 수신 중 ✓' : '미연결 (빨간색)'], ['Roll · Pitch · Yaw', ok ? `${S.orient.roll}° · ${S.orient.pitch}° · ${S.orient.yaw}°` : '--'], ['ω∥ (PCA 축)', ok ? `${S.omega_now}°/s` : '--'], ['단축성 R_uni', ok ? S.r_uni.toFixed(2) : '--']],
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
  $('fingerSet').addEventListener('change', (e) => { st.fourth = e.target.value; placeFingers(); });
  $('btnCalQuick').addEventListener('click', async () => {
    const r = await apiPost('/api/cal/start', {});
    if (r && !r.ok) toast(r.error || '보정을 시작할 수 없습니다');
    else if (r && r.ok) toast(r.msg || '5초 개인 보정 시작 (2초 힘 빼기 → 3초 꽉 쥐기)');   // 허브가 실제 시간을 알려 줌
  });

  function updBodymap() {
    const conn = S.conn || {};
    ['T', 'I', 'M', 'P'].forEach((id, i) => {
      const ok = Boolean(conn[id]);
      $('fsrG-' + id).classList.toggle('disc', !ok);
      const v = S.norm.tip[i] || 0;
      $('fsr-' + id).setAttribute('fill', ok ? V.seqColor(v) : '#dc3c3d');
      const halo = $('fsrH-' + id);
      halo.setAttribute('r', (ok ? 13 + 10 * Math.min(1.2, v) : 16).toFixed(1));
      halo.setAttribute('opacity', (ok ? Math.min(0.32, v * 0.3) : 0.20).toFixed(2));
      $('fsrV-' + id).textContent = ok ? v.toFixed(2) : '미연결';
    });
    for (let k = 0; k < 4; k++) {
      const key = 'fmg' + (k + 1), ok = Boolean(conn[key]), c = ok ? V.seqColor(S.norm.fmg[k] || 0) : '#dc3c3d';
      document.querySelector(`#bodymap .sens[data-ch="${key}"]`).classList.toggle('disc', !ok);
      $('fmg-' + (k + 1)).setAttribute('fill', c);
      $('xs-fmg' + (k + 1)).setAttribute('fill', c);
      $('xs-fmg' + (k + 1)).classList.toggle('xs-disc', !ok);
    }
    for (let k = 0; k < 2; k++) {
      const key = 'emg' + (k + 1), ok = Boolean(conn[key]), c = ok ? V.seqColor(S.norm.emg[k] || 0) : '#dc3c3d';
      document.querySelector(`#bodymap .sens[data-ch="${key}"]`).classList.toggle('disc', !ok);
      $('emg-' + (k + 1)).setAttribute('fill', c);
      $('xs-emg' + (k + 1)).setAttribute('fill', c);
      $('xs-emg' + (k + 1)).classList.toggle('xs-disc', !ok);
    }
    const imuOk = Boolean(conn.imu);
    document.querySelector('#bodymap .sens[data-ch="imu"]').classList.toggle('disc', !imuOk);
    $('imuGauge').setAttribute('transform', `rotate(${imuOk ? (-S.orient.roll).toFixed(1) : '0'})`);

    const pct = (v) => `${Math.min(100, Math.max(0, v * 100)).toFixed(1)}%`;
    const emgAny = conn.emg1 || conn.emg2;
    const fmgActive = [0, 1, 2, 3].filter((k) => conn['fmg' + (k + 1)]).map((k) => S.norm.fmg[k] || 0);
    const fm = fmgActive.length ? fmgActive.reduce((a, b) => a + b, 0) / fmgActive.length : 0;
    const nTip = ['T', 'I', 'M', 'P'].filter((id, idx) => conn[id] && (S.norm.tip[idx] || 0) > 0.15).length;

    $('sEmg').textContent = emgAny ? `${(S.norm.emg[0] || 0).toFixed(2)} · ${(S.norm.emg[1] || 0).toFixed(2)}` : '미연결';
    $('sEmgB').style.width = emgAny ? pct(Math.max(S.norm.emg[0] || 0, S.norm.emg[1] || 0) / 1.5) : '0%';
    $('sFmg').textContent = fmgActive.length ? fm.toFixed(2) : '미연결';
    $('sFmgB').style.width = fmgActive.length ? pct(fm / 1.5) : '0%';
    $('sTip').textContent = `${nTip} / 4`; $('sTipB').style.width = pct(nTip / 4);
    $('sImu').textContent = imuOk ? `${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s` : '미연결';
    $('sImuB').style.width = imuOk ? pct(Math.abs(S.omega_now) / 300) : '0%';

    $('senseStatusHint').textContent = S.source === 'live'
      ? `숙련자 Pico(${S.net.sender_ip}) 실시간 수신 중 · 빨간색 = 미연결/무신호 채널`
      : S.source === 'sim'
        ? '가상 테스트 신호 입력 중 (실제 Pico 아님) · 스위치를 끄면 실제 대기 상태로 돌아갑니다'
        : '실제 숙련자 Pico 신호 대기 중 · 연결 안 된 채널은 빨간색 표기';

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
    { key: 'grip', lbl: '파지 max', fmt: (F) => `${(F.fsr_max ?? 0).toFixed(2)}`, ok: (F) => (F.fsr_max ?? 0) >= 0.15 || (F.fmg_mean ?? 0) >= 0.20, cmp: '≥ 0.15' },
    { key: 'ntip', lbl: '손끝 수', fmt: (F) => `${Math.round(F.n_tip ?? 0)}개`, ok: (F) => (F.n_tip ?? 0) >= 1, cmp: '집중/전체' },
    { key: 'r_uni', lbl: 'R_uni', fmt: (F) => (F.r_uni ?? 0).toFixed(2), ok: (F) => (F.r_uni ?? 0) >= 0.60, cmp: '≥ 0.60' },
    { key: 'theta', lbl: 'Θ∥', fmt: (F) => `${(F.theta_deg ?? 0).toFixed(0)}°`, ok: (F) => (F.theta_deg ?? 0) >= 25, cmp: '≥ 25°' },
    { key: 'e_rot', lbl: 'E_rot', fmt: (F) => (F.e_rot ?? 0).toFixed(2), ok: (F) => (F.e_rot ?? 0) >= 0.35, cmp: '≥ 0.35' },
    { key: 'zc', lbl: 'ZC_ω', fmt: (F) => `${Math.round(F.zc_omega ?? 0)}`, ok: (F) => (F.zc_omega ?? 0) >= 1, cmp: '≥ 1' },
    { key: 'lever', lbl: '반경 r', fmt: (F) => (F.lever_cm ?? 0) > 0.5 ? `${(F.lever_cm ?? 0).toFixed(1)}cm` : '--', ok: (F) => (F.lever_cm ?? 0) >= 4.5, cmp: '≥ 4.5cm' },
  ];
  $('eqs').innerHTML = EQS.map((q) => `<div class="eq" id="eq-${q.key}"><span>${q.lbl}</span><b>--</b><i>--</i></div>`).join('');
  renderLegends();

  $('modelSelect').addEventListener('change', async (e) => {
    const fn = e.target.value || null;
    const r = await apiPost('/api/lab/activate', { filename: fn });
    if (r && r.ok) toast(fn ? `실제 모델 연결됨: ${fn}` : '모델 해제 — 1차 물리 문턱만 사용합니다');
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
    sel.innerHTML = `<option value="">물리 문턱 단독 (학습 전 · ${S.preset})</option>`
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

    const srcChip = $('liveSrcChip');
    if (S.source === 'live') { srcChip.className = 'chip ok'; srcChip.textContent = `실제 Pico (${S.net.sender_ip})`; }
    else if (S.source === 'sim') { srcChip.className = 'chip warn'; srcChip.textContent = '가상 테스트 신호'; }
    else { srcChip.className = 'chip crit'; srcChip.textContent = 'Pico 미연결'; }

    // 옵션 체크박스 동기화 (사용자가 막 바꾸지 않았을 때)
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
    const setStage = (id, cls, txt) => { $(id).className = cls; $(id + 'v').textContent = txt; };

    if (!inf || S.source === 'idle') {
      setStage('pm1', 'block', 'Pico 미연결');
      setStage('pm2', '', '--');
      setStage('pm3', '', '--');
      setStage('pm4', '', S.active_model ? '모델 대기' : '학습 전');
      $('decIcon').innerHTML = ICON.IDLE; $('decIcon').style.background = '#eef0f3'; $('decIcon').style.color = '#6b7280'; lastIcon = '';
      $('decName').textContent = '신호 대기 중';
      $('decEn').textContent = S.active_model ? `${S.active_model}` : '학습된 모델 없음 · 물리 문턱 대기';
      $('decChip').className = 'chip'; $('decChip').textContent = '미연결';
      $('pVal').textContent = '--'; $('pFill').style.width = '0%';
      $('voteSum').textContent = '--';
      [...$('votes').children].forEach((c) => { c.className = 'vote'; c.querySelector('b').textContent = '--'; });
      $('diagBox').className = 'diag-box';
      $('diagTitle').textContent = S.active_model ? `활성 모델(${S.active_model}) 준비 완료 · Pico 대기 중` : '숙련자 Pico 미연결 · 학습된 모델 없음';
      $('diagTag').textContent = 'WAITING';
      $('diagDesc').textContent = S.active_model
        ? '숙련자 Pico가 연결되거나 위에서 가상 피코 신호 스위치를 켜면 실시간 추론이 시작됩니다.'
        : '현재 연결된 Pico와 학습된 .pkl 모델이 없습니다. 모델 학습소에서 렌치 모델을 학습하거나 Pico를 연결하세요.';
      $('diagFix').hidden = true;
      EQS.forEach((q) => { const el = $('eq-' + q.key); el.className = 'eq no'; el.querySelector('b').textContent = '--'; el.querySelector('i').textContent = q.cmp; });
    } else {
      const F = inf.features || {};
      const gripOk = (F.fsr_max ?? 0) >= 0.15 || (F.fmg_mean ?? 0) >= 0.20 || Math.max(F.emg1_rms ?? 0, F.emg2_rms ?? 0) >= 0.20;
      const rotOk = (F.r_uni ?? 0) >= 0.60 && (F.theta_deg ?? 0) >= 25;
      setStage('pm1', 'ok', S.source === 'live' ? 'W1 50Hz ✓' : '가상 50Hz');
      setStage('pm2', gripOk ? 'ok' : '', gripOk ? `max ${(F.fsr_max ?? 0).toFixed(2)}` : '파지 미달');
      setStage('pm3', rotOk ? 'ok' : '', rotOk ? `R ${(F.r_uni ?? 0).toFixed(2)} · ${(F.theta_deg ?? 0).toFixed(0)}°` : `Θ ${(F.theta_deg ?? 0).toFixed(0)}°`);
      setStage('pm4', inf.state === 1 ? 'ok' : (!inf.gate_passed ? 'block' : ''),
        inf.state === 1 ? '렌치 확정' : (!inf.gate_passed ? '물리 게이트 차단' : (inf.has_model ? 'RF 대기' : '물리 대기')));

      const d = inf.display_cls || 'IDLE';
      if (lastIcon !== d) {
        $('decIcon').innerHTML = ICON[d] || ICON.IDLE;
        $('decIcon').style.background = TINT[d] || '#eef0f3';
        $('decIcon').style.color = d === 'IDLE' ? '#6b7280' : (CLASS_HEX[d] || '#4b5361');
        lastIcon = d;
      }
      $('decName').textContent = (CLASS_INFO[d] && CLASS_INFO[d].ko) || d;
      $('decEn').textContent = `${S.active_model || '물리 문턱 단독'} · ${inf.top_class}`;
      $('decChip').className = inf.state === 1 ? 'chip acc' : 'chip';
      $('decChip').textContent = inf.state === 1 ? '확정 · 보조자 출력' : '미출력';

      const p = inf.smooth_prob ?? 0;
      // 켜기·끄기 기준: 허브가 주는 지금 값 (hands v3 기본 = 0.65×5 / 0.35×5), 없으면 예전 v2 값
      const R = S.rule || { enter_prob: 0.65, enter_frames: 3, exit_prob: 0.35, exit_frames: 5 };
      $('pVal').textContent = p.toFixed(2);
      $('pFill').style.width = `${(p * 100).toFixed(1)}%`;
      $('pFill').style.background = p >= R.enter_prob ? '#257de0' : '#a3aab5';
      $('pThOff').hidden = !S.opts.hyst;
      $('pTh').style.left = `${(R.enter_prob * 100).toFixed(1)}%`; $('pTh').firstElementChild.textContent = R.enter_prob.toFixed(2);
      $('pThOff').style.left = `${(R.exit_prob * 100).toFixed(1)}%`; $('pThOff').firstElementChild.textContent = R.exit_prob.toFixed(2);
      $('voteRule').textContent = S.opts.hyst
        ? `비대칭 히스테리시스 · ON ${R.enter_prob.toFixed(2)}×${R.enter_frames} / OFF ${R.exit_prob.toFixed(2)}×${R.exit_frames}`
        : '즉각 판정 (히스테리시스 OFF · 0.55)';
      $('voteSum').textContent = inf.state === 1 ? `유지 중 (OFF ${inf.off_cnt}/${R.exit_frames})` : `대기 (ON ${inf.on_cnt}/${R.enter_frames})`;

      const vs = S.votes || [];
      [...$('votes').children].forEach((c, i) => {
        const v = vs[vs.length - 5 + i];
        c.className = 'vote' + (v ? (v.pass ? ' pass' : ' fail') : '');
        c.querySelector('b').textContent = v ? v.p.toFixed(2) : '--';
      });

      // 실제 hands 게이트·모델 근거 진단
      if (S.demo_mode) {
        const curKo = (CLASS_INFO[inf.display_cls] && CLASS_INFO[inf.display_cls].ko) || inf.display_cls;
        const isIdle = inf.display_cls === 'IDLE';
        $('diagBox').className = isIdle ? 'diag-box' : 'diag-box ok';
        $('diagTitle').textContent = isIdle ? '쉬기 클러스터 · 대기 상태' : `5동작 클러스터링 모델 확정 · ${curKo}`;
        $('diagTag').textContent = `${curKo} ${(p * 100).toFixed(0)}%`;
        $('diagDesc').textContent = `${inf.gate_reason} (추론 ${inf.infer_ms.toFixed(1)} ms)`;
        $('diagFix').hidden = true;
      } else if (inf.state === 1) {
        $('diagBox').className = 'diag-box ok';
        $('diagTitle').textContent = inf.has_model ? '실제 RF 모델 + 물리 게이트 통과 · 렌치 확정' : '1차 물리 게이트 통과 (학습 전 미리보기)';
        $('diagTag').textContent = 'WRENCH ON';
        $('diagDesc').textContent = `fsr_max=${(F.fsr_max ?? 0).toFixed(2)}, FMG=${(F.fmg_mean ?? 0).toFixed(2)}, R_uni=${(F.r_uni ?? 0).toFixed(2)}, Θ∥=${(F.theta_deg ?? 0).toFixed(0)}° · 추론 ${inf.infer_ms.toFixed(1)} ms`;
        $('diagFix').hidden = true;
      } else if (!inf.gate_passed) {
        $('diagBox').className = 'diag-box warn';
        $('diagTitle').textContent = '1차 물리 게이트에서 차단됨';
        $('diagTag').textContent = 'GATE REJECT';
        $('diagDesc').textContent = `사유: ${inf.gate_reason}`;
        $('diagFix').hidden = false;
        $('diagFix').textContent = '실제 렌치 동작 중인데 계속 차단된다면 위 센서 맵에서 미연결 채널(빨간색)이나 개인 보정 상태를 확인하세요.';
      } else {
        $('diagBox').className = 'diag-box';
        $('diagTitle').textContent = `물리 게이트 통과 · RF 1위 = ${(CLASS_INFO[inf.top_class] && CLASS_INFO[inf.top_class].ko) || inf.top_class}`;
        $('diagTag').textContent = `P=${p.toFixed(2)}`;
        $('diagDesc').textContent = `물리 조건은 통과했으나 모델 확률(P=${p.toFixed(2)})이 확정 기준(${R.enter_prob.toFixed(2)}×${R.enter_frames}연속) 미만입니다.`;
        $('diagFix').hidden = true;
      }

      EQS.forEach((q) => {
        const el = $('eq-' + q.key), ok = q.ok(F);
        el.className = 'eq ' + (ok ? 'ok' : 'no');
        el.querySelector('b').textContent = q.fmt(F);
        el.querySelector('i').textContent = (ok ? '✓ ' : '✗ ') + q.cmp;
      });
    }

    // 보조자 상태
    const recvOk = Boolean(S.net && S.net.receiver_connected);
    $('partnerChip').className = 'chip ' + (recvOk ? 'ok' : (S.sim_enabled ? 'warn' : 'crit'));
    $('partnerChip').innerHTML = `<span class="dot ${recvOk ? 'ok' : (S.sim_enabled ? 'warn' : 'crit')}"></span>${recvOk ? '실제 연결됨' : (S.sim_enabled ? '가상 미리보기' : '미연결')}`;
    const pmIcons = { WRENCH: '렌치 아이콘 · 초록 링', DRIVER: '드라이버 아이콘 · 보라 링', PRESS: '나사 누르기 아이콘 · 주황 링', LIFT: '들기 아이콘 · 청록 링' };
    $('pmState').textContent = (!recvOk && !S.sim_enabled) ? '연결 없음 (NO LINK)' : S.test_icon ? 'TEST 화면' : (inf && inf.state === 1) ? (pmIcons[inf.display_cls] || '렌치 아이콘 · 초록 링') : '대기 링';
    $('pmAge').textContent = recvOk ? `'WR' state=${inf ? inf.state : 0}` : '송신 대상 없음';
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
    $('wPcModel').textContent = S.active_model || '없음 (물리 문턱)';

    $('ipSenderTxt').textContent = sOk ? n.sender_ip : '미연결';
    $('wSenderStat').textContent = sOk ? `${n.sender_rate} pkt/s · 손실 ${n.sender_loss_pct}%` : '0.0 pkt/s';
    $('ipRecvTxt').textContent = rOk ? n.receiver_ip : '미연결';
    $('wRecvStat').textContent = (rOk && n.rtt_med != null) ? `${n.rtt_med} ms · 최대 ${n.rtt_max} ms` : '--';

    $('link1').className = 'link-arr ' + (sOk ? 'ok' : 'err');
    $('link1Txt').textContent = sOk ? '실시간 수신 OK' : '수신 패킷 없음';
    $('link2').className = 'link-arr ' + (rOk ? 'ok' : 'err');
    $('link2Txt').textContent = rOk ? '양방향 HELLO/WR OK' : 'HELLO 미수신';

    $('netOverall').className = 'chip ' + (sOk && rOk ? 'ok' : (sOk || rOk ? 'warn' : 'crit'));
    $('netOverall').innerHTML = `<span class="dot ${sOk && rOk ? 'ok' : (sOk || rOk ? 'warn' : 'crit')}"></span>${sOk && rOk ? '양방향 송수신 가능' : sOk ? '숙련자만 연결됨' : rOk ? '보조자만 연결됨' : 'Pico 미연결'}`;

    const checks = [
      [Boolean(n.udp_bound), '노트북 PC 허브 · UDP 6002 / 6100 / 6101 바인딩',
        n.udp_bound ? `PC 실제 IP ${n.pc_ip}에서 탐색·수신·송신 대기 중` : (n.udp_error || 'uv run python -m hands.hub 실행 필요'),
        n.udp_bound ? 'OPEN' : 'OFF'],
      [sOk, '숙련자 Pico → PC (UDP 6100 W1 스트림)',
        sOk ? `${n.sender_ip} → ${n.pc_ip}:6100 (${n.sender_rate} pkt/s)` : '패킷 미수신 · 숙련자 Pico 전원, 2.4 GHz 같은 Wi-Fi SSID, Windows 방화벽 UDP 6100 허용 확인',
        sOk ? 'OK' : 'WAIT'],
      [rOk, 'PC ↔ 보조자 Pico (UDP 6101 HELLO / WR)',
        rOk ? `${n.pc_ip}:6101 ↔ ${n.receiver_ip} (RTT ${n.rtt_med ?? '--'} ms)` : '보조자 Pico HELLO 미수신 · 보조자 전원 및 같은 2.4 GHz Wi-Fi 확인',
        rOk ? 'OK' : 'WAIT'],
    ];
    $('netChecks').innerHTML = checks.map(([ok, title, sub, badge]) =>
      `<li class="${ok ? 'ok' : 'err'}"><span class="nc-ic">${ok ? '✓' : '✗'}</span><div><b>${title}</b><small>${sub}</small></div><em>${badge}</em></li>`
    ).join('');

    const logs = n.log || [];
    $('netLog').innerHTML = logs.length
      ? logs.map((e) => `<li class="${e.lvl || ''}">[${e.t}] ${e.msg}</li>`).join('')
      : '<li>허브에 연결되면 실제 UDP 이벤트가 여기에 기록됩니다.</li>';
  }

  // ═════════ 2. 모델 학습소 (개발자용 동작별 태그 · 수식/참고문헌 · 실시간 좌표 녹화) ═════════
  const BLUEPRINTS = window.SHLab.ACTION_BLUEPRINTS;

  function renderLabTags() {
    $('labActionTags').innerHTML = BLUEPRINTS.map((bp) => {
      const on = bp.id === st.labAction;
      return `<button type="button" class="lab-tag ${bp.ready ? 'ready' : ''} ${on ? 'active' : ''}" data-action="${bp.id}" role="tab" aria-selected="${on}">
        <span>${bp.ko}</span><em>${bp.ready ? '★ 실제 학습' : bp.badge}</em>
      </button>`;
    }).join('');
  }

  function renderBlueprint() {
    const bp = BLUEPRINTS.find((x) => x.id === st.labAction) || BLUEPRINTS[0];
    $('bpTitle').textContent = `${bp.ko} (${bp.en})`;
    $('bpBadge').className = 'chip ' + (bp.badgeCls || '');
    $('bpBadge').textContent = bp.badge;
    $('bpWindow').textContent = bp.windowTxt;
    $('bpSummary').textContent = bp.summary;

    const conn = S.conn || {};
    $('bpSensors').innerHTML = bp.sensors.map((s) => {
      const liveOk = S.source !== 'idle' && Boolean(conn[s.ch]);
      const cls = S.source === 'idle' ? '' : (liveOk ? 'ok' : 'off');
      const stTxt = S.source === 'idle' ? '대기' : (liveOk ? '연결됨 ✓' : '미연결');
      return `<div class="bp-sens ${cls}"><div class="bp-sens-top"><span>${s.name}</span><span class="mono">${stTxt}</span></div><small>${s.role}</small></div>`;
    }).join('');

    $('bpSteps').innerHTML = bp.steps.map((step) => `
      <li class="step-item">
        <div class="step-hd"><span class="step-num">${step.n}</span><b>${step.title}</b></div>
        <pre class="step-formula">${step.formula}</pre>
        <p class="step-desc">${step.desc}</p>
      </li>`).join('');

    $('bpRefs').innerHTML = bp.refs.map((r) => `
      <li class="ref-item">
        <div class="ref-cite">${r.cite}</div>
        <div class="ref-title">${r.title}</div>
        <div class="ref-venue">${r.venue}</div>
        <p class="ref-note">${r.note}</p>
      </li>`).join('');

    $('labWrenchWorkbench').hidden = !bp.ready;
    $('labPlannedCard').hidden = bp.ready;
    if (!bp.ready) {
      $('plannedTitle').textContent = `${bp.ko} — 단독 모델 연동 안내`;
      $('plannedDesc').textContent = bp.id === 'DRIVER' || bp.id === 'HAMMER'
        ? `현재 ${bp.ko} 동작은 "렌치 돌리기" 워크벤치의 8번 키(다른 공구 · 비교 클래스)로 바로 녹화·학습해 렌치 오탐을 막는 데 쓰입니다. 전용 단독 분류기는 다음 단계에서 확장됩니다.`
        : `${bp.ko} 동작은 위의 센서 구성·수식·참고문헌 청사진이 확정되어 있으며, 렌치 돌리기 실기기 검증 완료 후 동일 워크벤치 구조로 순차 연동됩니다.`;
    }
  }

  $('labActionTags').addEventListener('click', (e) => {
    const b = e.target.closest('.lab-tag'); if (!b) return;
    st.labAction = b.dataset.action;
    renderLabTags();
    renderBlueprint();
  });
  $('btnToggleTheory').addEventListener('click', () => {
    st.theoryOpen = !st.theoryOpen;
    $('bpTheory').hidden = !st.theoryOpen;
    $('btnToggleTheory').textContent = st.theoryOpen ? '원리 · 수식 · 참고문헌 접기' : '원리 · 수식 · 참고문헌 펼치기';
  });
  $('btnBackToWrench').addEventListener('click', () => {
    st.labAction = 'WRENCH';
    renderLabTags();
    renderBlueprint();
  });
  $('btnLabCal').addEventListener('click', async () => {
    const r = await apiPost('/api/cal/start', {});
    if (r && !r.ok) toast(r.error || '보정을 시작할 수 없습니다');
    else if (r && r.ok) toast(r.msg || '개인 보정 시작 (3초 힘 빼기 → 3초 꽉 쥐기)');
  });
  $('labPlotAxes').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-axis]'); if (!b) return;
    labPlotter.setMode(b.dataset.axis);
    $('labPlotAxes').querySelectorAll('button').forEach((x) => x.classList.toggle('active', x === b));
  });
  $('labPlotLegend').innerHTML = CLASSES.map((c) => `<span class="lg">${dotHtml(c)}${CLASS_INFO[c].ko}</span>`).join('')
    + '<span class="lg"><i class="sw" style="border:1.5px solid #6b7280;background:transparent"></i>앞 1.5s 보호(제외)</span>';
  renderLabTags();
  renderBlueprint();

  function renderRecordButtons() {
    const labels = S.record_labels || SH.DEFAULT_RECORD_LABELS;
    const ds = S.dataset || { by_sublabel: {}, total_samples: 0, raw_packets: 0 };
    const rec = S.recording || {};
    $('recLabelGrid').innerHTML = labels.map((l) => {
      const cnt = (ds.by_sublabel && ds.by_sublabel[l.sublabel]) || 0;
      const active = rec.active && rec.sublabel === l.sublabel;
      return `<button type="button" class="recbtn ${active ? 'active' : ''}" data-label="${l.label}" data-sub="${l.sublabel}">
        <span class="rb-top"><span class="rb-name">${dotHtml(l.label)}${l.ko}</span><kbd>${l.key}</kbd></span>
        <span class="rb-hint">${l.hint}</span>
        <span class="rb-cnt">${active ? '● 녹화 중 · ' : ''}${cnt} 샘플 (${(cnt / 10).toFixed(1)}s)</span>
      </button>`;
    }).join('');
    $('dsTotalTxt').textContent = `수집 ${ds.total_samples || 0}샘플 · 패킷 ${ds.raw_packets || 0} · 블록 ${ds.max_block || 0}`;
    $('recStatusChip').className = 'chip ' + (rec.active ? 'crit' : '');
    $('recStatusChip').textContent = rec.active ? `녹화 중 · ${rec.sublabel} (block #${rec.block_id})` : '대기';
    $('btnRecPause').disabled = !rec.active;

    const picoChip = $('labPicoChip');
    if (S.source === 'live') { picoChip.className = 'chip ok'; picoChip.textContent = `실제 Pico (${S.net.sender_ip} · ${S.net.sender_rate}Hz)`; }
    else if (S.source === 'sim') { picoChip.className = 'chip warn'; picoChip.textContent = '가상 신호 중'; }
    else { picoChip.className = 'chip crit'; picoChip.textContent = 'Pico 미연결'; }

    const inGuard = labPlotter.isInGuard(S);
    $('recGuardChip').hidden = !inGuard;
    if (inGuard) $('recGuardChip').textContent = `라벨 보호 중 (${labPlotter.guardRemainS(S).toFixed(1)}s 뒤 깨끗한 점 기록)`;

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
      nums.innerHTML = F && S.source !== 'idle'
        ? `<span>fsr_max<b>${(F.fsr_max ?? 0).toFixed(2)}</b></span>
           <span>N_tip<b>${Math.round(F.n_tip ?? 0)}개</b></span>
           <span>FMG<b>${(F.fmg_mean ?? 0).toFixed(2)}</b></span>
           <span>R_uni<b>${(F.r_uni ?? 0).toFixed(2)}</b></span>
           <span>Θ∥<b>${(F.theta_deg ?? 0).toFixed(0)}°</b></span>
           <span>반경 r<b>${(F.lever_cm ?? 0) > 0.5 ? (F.lever_cm).toFixed(1) + 'cm' : '--'}</b></span>`
        : '<span>fsr_max<b>--</b></span><span>N_tip<b>--</b></span><span>FMG<b>--</b></span><span>R_uni<b>--</b></span><span>Θ∥<b>--</b></span><span>반경 r<b>--</b></span>';
    }

    const keys = $('recKeys');
    if (keys && labels.length) keys.textContent = `${labels[0].key}–${labels[labels.length - 1].key}`;
  }

  $('recLabelGrid').addEventListener('click', async (e) => {
    const b = e.target.closest('.recbtn'); if (!b) return;
    const r = await apiPost('/api/lab/record', { action: 'start', label: b.dataset.label, sublabel: b.dataset.sub });
    if (r && !r.ok) toast(r.error || '녹화를 시작할 수 없습니다');
  });
  $('btnRecPause').addEventListener('click', () => apiPost('/api/lab/record', { action: 'stop' }));
  $('btnRecClear').addEventListener('click', async () => {
    if (!confirm(S.clear_confirm || 'hands/data/ 의 수집 데이터를 초기화할까요?')) return;
    const r = await apiPost('/api/lab/record', { action: 'clear' });
    if (r && r.ok) {
      labPlotter.clear();
      toast(r.folder ? `녹화 ${r.moved}개를 ${r.folder}/ 로 옮겼습니다` : '수집 데이터를 초기화했습니다');
    } else if (r) toast(r.error || '수집 데이터를 초기화할 수 없습니다');
  });

  // 키보드 숫자 녹화 (1–9), 0/Space 일시정지 (모델 학습소 · 렌치 선택 시)
  document.addEventListener('keydown', (e) => {
    if (st.view !== 'lab' || st.labAction !== 'WRENCH' || near(e, 'input, select, textarea') || e.ctrlKey || e.metaKey || e.altKey) return;
    const labels = S.record_labels || SH.DEFAULT_RECORD_LABELS;
    const found = labels.find((l) => l.key === e.key);
    if (found) { e.preventDefault(); apiPost('/api/lab/record', { action: 'start', label: found.label, sublabel: found.sublabel }); }
    else if (e.key === '0' || e.key === ' ') { if (near(e, 'button')) return; e.preventDefault(); apiPost('/api/lab/record', { action: 'stop' }); }
  });

  // 실제 학습 실행 버튼
  async function runTrain(source) {
    const preset = $('trainPreset').value;
    $('trainErrBox').hidden = true;
    const r = await apiPost('/api/lab/train', { preset, source });
    if (r && !r.ok) {
      $('trainErrBox').hidden = false;
      $('trainErrMsg').textContent = r.error || '학습 시작 실패';
    } else if (r && r.ok) {
      toast(source === 'real' ? `실제 수집 데이터로 hands ${preset} 학습을 시작합니다` : `hands ${preset} 합성 벤치마크 검증 학습을 시작합니다`);
    }
  }
  $('btnTrainReal').addEventListener('click', () => runTrain('real'));
  $('btnTrainBench').addEventListener('click', () => runTrain('bench'));
  $('btnDeactivateModel').addEventListener('click', async () => {
    const r = await apiPost('/api/lab/activate', { filename: null });
    if (r && r.ok) toast('학습 모델을 해제했습니다 (물리 문턱 단독 모드)');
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

    // 세부 파지별 재현율
    const subs = Object.entries(rep.sublabel_recall || {});
    $('evSubRecalls').innerHTML = subs.length
      ? subs.map(([k, v]) => `<div class="sr-row"><span>${SUBLABEL_KO[k] || k}</span><span class="sr-track"><i style="width:${(v * 100).toFixed(1)}%"></i></span><b class="mono">${(v * 100).toFixed(0)}%</b></div>`).join('')
      : '<div class="muted">세부 파지 라벨 정보 없음</div>';

    // 혼동 행렬
    const lbls = rep.labels || [], cm = rep.confusion || [];
    $('evCm').innerHTML = `<tr><th>실제↓ / 예측→</th>${lbls.map((c) => `<th>${(CLASS_INFO[c] && CLASS_INFO[c].ko) || c}</th>`).join('')}</tr>`
      + cm.map((row, i) => {
        const sum = row.reduce((a, b) => a + b, 0) || 1;
        return `<tr><th>${(CLASS_INFO[lbls[i]] && CLASS_INFO[lbls[i]].ko) || lbls[i]}</th>${row.map((v) => {
          const ratio = v / sum, val = ratio * 1.5;
          return `<td style="background:${V.seqColor(val)};color:${V.inkOn(val)}">${v}<small>${(ratio * 100).toFixed(0)}%</small></td>`;
        }).join('')}</tr>`;
      }).join('');

    // 특징 중요도 Top 8
    const top = (rep.top_features || []).slice(0, 8);
    const mx = top.length ? Math.max(0.05, top[0][1]) : 1;
    $('evImp').innerHTML = top.map(([name, sc]) =>
      `<div class="i-row"><span class="i-name">${name}</span><span class="i-track"><i style="width:${((sc / mx) * 100).toFixed(1)}%"></i></span><span class="i-val">${(sc * 100).toFixed(1)}%</span></div>`
    ).join('');
  }

  let lastLabModelsSig = '__init__';
  let lastLabConnSig = '';
  function updLab() {
    renderRecordButtons();
    const cSig = S.source + ':' + JSON.stringify(S.conn || {});
    if (cSig !== lastLabConnSig) { lastLabConnSig = cSig; renderBlueprint(); }

    const tr = S.train || {};
    $('trainProg').hidden = !tr.running && tr.pct === 0;
    if (tr.running || tr.pct > 0) {
      $('trainStage').textContent = tr.stage || '';
      $('trainPct').textContent = `${tr.pct || 0}%`;
      $('trainBar').style.width = `${tr.pct || 0}%`;
    }
    $('btnTrainReal').disabled = Boolean(tr.running);
    $('btnTrainBench').disabled = Boolean(tr.running);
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
        tb.innerHTML = '<tr><td colspan="8" class="muted" style="text-align:center;padding:18px">hands/data/ 에 저장된 실제 .pkl 모델이 아직 없습니다. 위에서 학습을 실행해 보세요.</td></tr>';
      } else {
        tb.innerHTML = ms.map((m) => {
          const rep = m.report;
          const badge = m.active ? '<span class="badge ok">실시간 연동 중</span>' : '<span class="badge">보관됨</span>';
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
              ${m.active ? '' : `<button class="link-btn" type="button" data-act="${m.filename}">실시간에 연결</button>`}
              ${rep ? `<button class="link-btn" type="button" data-rep="${m.filename}">리포트</button>` : ''}
              <button class="link-btn danger" type="button" data-del="${m.filename}">삭제</button>
            </td>
          </tr>`;
        }).join('');
        // 활성 모델 리포트가 있으면 자동 표시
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
      if (r && r.ok) toast(`${a.dataset.act} 모델을 실시간 모니터에 연결했습니다`);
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

  // ═════════ 3. 손동작 재현 (숙련자 실측 vs 보조자 비교) ═════════
  function buildFingerCompareRows() {
    $('fingerCmp').innerHTML = fingers().map((fg, i) => `
      <div class="fg-row">
        <b>${fg.ko}</b>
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
      $('expHud').textContent = '숙련자 Pico 미연결';
      ['expR', 'expW', 'expF', 'expC', 'novR', 'novW', 'novF', 'novC', 'dAxis', 'dRuni', 'dOmega', 'dGrip'].forEach((id) => { $(id).textContent = '--'; });
      ['dAxisB', 'dRuniB', 'dOmegaB', 'dGripB'].forEach((id) => { $(id).style.width = '0%'; });
      $('novSyncChip').className = 'chip'; $('novSyncChip').textContent = '입력 없음';
      $('novHudTop').textContent = '입력 없음'; $('novHud').textContent = '보조자 입력 없음';
      for (let i = 0; i < 4; i++) { $('fge-' + i).style.width = '0%'; $('fgn-' + i).style.width = '0%'; $('fgv-' + i).textContent = '--'; }
      $('coachMsg').textContent = '숙련자 Pico가 연결되면 실제 IMU 자세·PCA 회전축·실측 힘 벡터가 여기에 표시됩니다.';
      return;
    }

    const disp = (S.infer && S.infer.display_cls) || 'IDLE';
    $('expActionTag').className = 'chip ' + (disp === 'WRENCH' ? 'acc' : '');
    $('expActionTag').textContent = (CLASS_INFO[disp] && CLASS_INFO[disp].ko) || disp;
    $('expHudTop').textContent = `R_uni ${S.r_uni.toFixed(2)} · ω∥ ${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s`;
    $('expHud').innerHTML = `Roll ${S.orient.roll.toFixed(0)}° · Pitch ${S.orient.pitch.toFixed(0)}°<br>u₁ [${S.u1.map((v) => v.toFixed(2)).join(', ')}]`;
    $('expR').textContent = `R_uni ${S.r_uni.toFixed(2)}`;
    $('expW').textContent = `${S.omega_now >= 0 ? '+' : ''}${S.omega_now.toFixed(0)}°/s · ${(F.theta_deg ?? 0).toFixed(0)}°`;
    $('expF').textContent = `${expFGrip.toFixed(2)} · max ${(F.fsr_max ?? Math.max(...S.norm.tip)).toFixed(2)}`;
    $('expC').textContent = `CCI ${(F.emg_cci ?? 0).toFixed(2)}`;

    const nv = computeNoviceDerived();
    if (!nv) {
      $('novSyncChip').className = 'chip'; $('novSyncChip').textContent = '보조자 입력 없음';
      $('novHudTop').textContent = '비교 프리셋 선택 가능';
      $('novHud').textContent = '보조자 입력 없음 (상단에서 비교 프리셋 선택 가능)';
      ['novR', 'novW', 'novF', 'novC', 'dAxis', 'dRuni', 'dOmega', 'dGrip'].forEach((id) => { $(id).textContent = '--'; });
      ['dAxisB', 'dRuniB', 'dOmegaB', 'dGripB'].forEach((id) => { $(id).style.width = '0%'; });
      for (let i = 0; i < 4; i++) {
        $('fge-' + i).style.width = `${Math.min(100, ((S.norm.tip[i] || 0) / 1.3) * 100).toFixed(0)}%`;
        $('fgn-' + i).style.width = '0%';
        $('fgv-' + i).textContent = `${(S.norm.tip[i] || 0).toFixed(2)} / --`;
      }
      $('coachMsg').textContent = '숙련자 실측 데이터를 표시 중입니다. 상단에서 보조자 비교 패턴을 선택하면 숙련자 기준축과 편차를 나란히 비교할 수 있습니다.';
      return;
    }

    $('novHudTop').textContent = `R_uni ${nv.rUni.toFixed(2)} · ω∥ ${nv.omegaPar >= 0 ? '+' : ''}${nv.omegaPar.toFixed(0)}°/s`;
    $('novHud').innerHTML = `Roll ${nv.orient.roll.toFixed(0)}° · Pitch ${nv.orient.pitch.toFixed(0)}°<br>u₁ [${nv.u1.map((v) => v.toFixed(2)).join(', ')}]`;
    $('novR').textContent = `R_uni ${nv.rUni.toFixed(2)}`;
    $('novW').textContent = `${nv.omegaPar >= 0 ? '+' : ''}${nv.omegaPar.toFixed(0)}°/s · ${nv.thetaPar.toFixed(0)}°`;
    $('novF').textContent = `${nv.fGrip.toFixed(2)} · max ${Math.max(...nv.tipN).toFixed(2)}`;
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
      $('fge-' + i).style.width = `${Math.min(100, ((S.norm.tip[i] || 0) / 1.3) * 100).toFixed(0)}%`;
      $('fgn-' + i).style.width = `${Math.min(100, (nv.tipN[i] / 1.3) * 100).toFixed(0)}%`;
      $('fgv-' + i).textContent = `${(S.norm.tip[i] || 0).toFixed(2)} / ${nv.tipN[i].toFixed(2)}`;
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
  function applyServerState(data) {
    lastRealState = data;
    if (demoOn) return;
    S = data;
    labPlotter.feed(S);
    if (st.view === 'live') { updBodymap(); updDetail(); updModelTest(); updNetwork(); }
    else if (st.view === 'lab') { updLab(); }
    else if (st.view === 'hand') { updHandComparison(); }
  }

  const freezeMode = location.search.includes('freeze=1');

  placeFingers();
  setView(location.hash.slice(1) || 'live');
  updBodymap(); updModelTest(); updNetwork(); updLab(); updHandComparison();
  fetchStateOnce().then(() => { if (freezeMode) frame(performance.now()); });
  if (!freezeMode) connectSSE();

  function frame(now) {
    if (st.view === 'live') {
      V.drawStrips($('strips'), S, { fingers: fingers(), hover: hov.strips });
      V.drawScatter($('scatter'), S, hov.scatter);
      V.drawTimeline($('timeline'), S, hov.timeline);
      V.drawPartner($('partner'), S, now);
      if (st.sel) { const d = detailFor(st.sel); V.drawSpark($('dSpark'), d.arr, d.max, d.ok ? '#257de0' : '#dc3c3d'); }
    } else if (st.view === 'lab') {
      const lp = $('labLivePlot');
      if (lp && !$('labWrenchWorkbench').hidden) labPlotter.draw(lp, S);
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
