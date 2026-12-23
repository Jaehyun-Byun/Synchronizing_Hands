// sim.js · 공용 상수 & 정직한 초기(미연결) 상태 정의
// 주의: 이 파일은 가짜 센서 신호를 자동으로 만들지 않는다.
// 실제 신호·학습·모델은 허브(uv run python -m main.hub)에서만 온다.
(function (global) {
  'use strict';

  const CLASSES = ['IDLE', 'WRENCH', 'GRIP_STILL', 'WAVE_EMPTY', 'OTHER_TOOL'];
  const DEMO_CLASSES = ['WRENCH', 'DRIVER', 'PRESS', 'LIFT', 'IDLE'];
  const DEMO7_CLASSES = ['IDLE', 'DRIVER', 'SUPPORT_UP', 'PRESS_DOWN', 'HAND_0', 'HAND_1', 'HAND_5'];
  const CLASS_INFO = {
    IDLE:       { ko: '쉬기 · 대기',        short: '대기 중',       en: 'IDLE',       cue: '편하게 힘을 빼고 다음 동작을 기다립니다', assist: '대기 · 수신 준비', assistWatch: '협업 대기 중', assistCue: '주도자(나)가 동작을 수행하면 보조자 손목 시계에 진동이 울리고 맞춤 협업 대응이 시작됩니다.' },
    DRIVER:     { ko: '드라이버 돌리기',    short: '드라이버 돌리기', en: 'DRIVER',     cue: '드라이버를 잡고 손목·팔뚝을 좌우로 돌려주세요', assist: '부품 흔들림 고정', assistWatch: '부품 고정!', assistCue: '주도자(나)가 드라이버를 돌리는 중! 작업물·볼트가 흔들리지 않도록 보조자가 단단히 고정합니다.' },
    SUPPORT_UP: { ko: '아래에서 받히기',    short: '아래서 받히기',  en: 'SUPPORT_UP', cue: '손바닥을 위로 향하고 아래에서 단단히 받쳐주세요', assist: '위에서 부품 조립', assistWatch: '위에서 조립!', assistCue: '주도자(나)가 아래에서 받쳐주는 중! 보조자가 위에서 상부 부품을 맞춰 안전하게 조립합니다.' },
    PRESS_DOWN: { ko: '힘주며 누르기',      short: '힘주어 누르기',  en: 'PRESS_DOWN', cue: '손바닥을 아래로 향하고 일정한 힘으로 꾹 눌러주세요', assist: '반대편 힘주어 지지', assistWatch: '반대편 지지!', assistCue: '주도자(나)가 위에서 강하게 누르는 중! 구조물이 밀리지 않게 보조자가 반대편에서 지지합니다.' },
    HAND_0:     { ko: '주먹 쥐기 (0)',      short: '주먹 · 0',      en: 'HAND_0',     cue: '다섯 손가락을 꽉 쥐어 주먹(0) 모양을 맞춥니다', assist: '즉시 작업 정지 (STOP)', assistWatch: '즉시 정지!', assistCue: '주도자(나) 수신호 [0 · 주먹] 수신! 보조자가 진행 중인 작업을 즉시 멈추고 안전 정지합니다.' },
    HAND_1:     { ko: '손가락 하나 (1)',    short: '손가락 · 1',    en: 'HAND_1',     cue: '검지 하나만 펴고 나머지 손가락을 접어 1을 맞춥니다', assist: '주의 · 1단계 대기', assistWatch: '주의 · 준비', assistCue: '주도자(나) 수신호 [1 · 검지] 수신! 보조자가 시계를 확인하며 다음 공정을 준비·대기합니다.' },
    HAND_5:     { ko: '전부 피기 (5)',      short: '전부 피기',     en: 'HAND_5',     cue: '다섯 손가락을 모두 활짝 펴서 손바닥을 엽니다', assist: '진행 승인 (GO · OK)', assistWatch: '진행 · OK!', assistCue: '주도자(나) 수신호 [5 · 펼침] 수신! 보조자가 안전 확인 후 다음 공정을 진행(OK)합니다.' },
    WRENCH:     { ko: '렌치 돌리기',        short: '렌치 돌리기',   en: 'WRENCH',     cue: '볼트 축을 따라 렌치를 돌려주세요' },
    PRESS:      { ko: '나사 누르기',        short: '나사 누르기',   en: 'PRESS',      cue: '아래로 힘주어 눌러주세요' },
    LIFT:       { ko: '들기',              short: '들기',          en: 'LIFT',       cue: '위로 들어 올려 유지해주세요' },
    GRIP_STILL: { ko: '잡기·버티기',        short: '잡기·버티기',   en: 'GRIP_STILL', cue: '부품을 단단히 잡고 유지해주세요' },
    WAVE_EMPTY: { ko: '빈손 흔듦',          short: '빈손 움직임',   en: 'WAVE_EMPTY', cue: '빈손 이동 중입니다' },
    OTHER_TOOL: { ko: '기타 공구',          short: '기타 공구',     en: 'OTHER_TOOL', cue: '기타 공구 조작 중입니다' },
    GATE_REJECT:{ ko: '물리 문턱 차단',     short: '대기',          en: 'GATE_REJECT', cue: '대기 중' },
    GATE_PASS:  { ko: '물리 문턱 통과 (학습 전)', short: '감지됨',   en: 'GATE_PASS',   cue: '동작 감지됨' },
  };
  const CLASS_HEX = {
    IDLE:       '#8e97a6',
    DRIVER:     '#7c3aed',
    SUPPORT_UP: '#0ea5e9',
    PRESS_DOWN: '#f97316',
    HAND_0:     '#e11d48',
    HAND_1:     '#257de0',
    HAND_5:     '#10b981',
    WRENCH:     '#257de0',
    PRESS:      '#f47230',
    LIFT:       '#00b894',
    GRIP_STILL: '#f47230',
    WAVE_EMPTY: '#00b894',
    OTHER_TOOL: '#8b5cf6',
  };

  const DEFAULT_DEMO_RECORD_LABELS = [
    { key: '1', label: 'IDLE',       sublabel: 'idle_rest',   ko: '쉬기 · 대기',     hint: '팔을 자연스럽게 내려놓고 힘 빼기' },
    { key: '2', label: 'DRIVER',     sublabel: 'driver_turn', ko: '드라이버 돌리기', hint: '드라이버 잡고 손목·팔뚝 좌우로 돌리기' },
    { key: '3', label: 'SUPPORT_UP', sublabel: 'support_up',  ko: '아래에서 받히기', hint: '손바닥을 위로 향하고 아래에서 힘주며 받히기' },
    { key: '4', label: 'PRESS_DOWN', sublabel: 'press_down',  ko: '힘주며 누르기',   hint: '손바닥을 아래로 향하고 힘주며 꾹 누르기' },
    { key: '5', label: 'HAND_0',     sublabel: 'hand_0',      ko: '주먹 쥐기 (0)',   hint: '주먹을 꽉 쥐어 숫자 0 유지' },
    { key: '6', label: 'HAND_1',     sublabel: 'hand_1',      ko: '손가락 하나 (1)', hint: '검지만 펴고 나머지 접어 숫자 1 유지' },
    { key: '7', label: 'HAND_5',     sublabel: 'hand_5',      ko: '전부 피기 (5)',   hint: '다섯 손가락 전부 활짝 펴기' },
  ];

  const FINGER_SETS = {
    P: [{ id: 'T', ko: '엄지' }, { id: 'I', ko: '검지' }, { id: 'M', ko: '중지' }, { id: 'P', ko: '소지' }],
    R: [{ id: 'T', ko: '엄지' }, { id: 'I', ko: '검지' }, { id: 'M', ko: '중지' }, { id: 'P', ko: '약지' }],
  };

  const CALIB = {
    emg_dc: [2048, 2048], emg_rest: [15, 15], emg_grip: [280, 220],
    fmg_rest: [20, 20, 20, 20], fmg_grip: [450, 450, 450, 450],
    tip_rest: [10, 10, 10, 10], tip_grip: [500, 500, 500, 500],
  };

  const NOVICE_PROFILES = {
    tilt:   { tiltDeg: 18, rMul: 0.90, speedMul: 0.74, gripMul: 0.66, cciMul: 0.62, tipScale: [0.68, 0.58, 0.52, 0.40] },
    wobble: { tiltDeg: 11, rMul: 0.66, speedMul: 0.88, gripMul: 0.78, cciMul: 0.50, tipScale: [0.76, 0.72, 0.66, 0.45] },
    stiff:  { tiltDeg: 7,  rMul: 0.96, speedMul: 0.48, gripMul: 1.24, cciMul: 1.32, tipScale: [1.18, 1.22, 1.15, 0.90] },
    synced: { tiltDeg: 3,  rMul: 0.98, speedMul: 0.96, gripMul: 0.95, cciMul: 0.94, tipScale: [0.96, 0.95, 0.94, 0.92] },
  };

  // 허브 미접속 시에도 그룹 A/B/C 설계 구조를 정확히 표시하기 위한 기본 정의
  const DEFAULT_GROUPS = [
    {
      id: 'A', name: '그룹 A · 정적 파지 · 지지 · 사인', status: 'planned',
      actions: [
        { id: 'IDLE', ko: '쉬기', desc: '힘 빼고 대기 (모든 센서 기준선)' },
        { id: 'GRIP_STILL', ko: '잡기 · 판 잡고 버티기', desc: '부품·판을 전체 손가락으로 쥐고 고정' },
        { id: 'SUPPORT', ko: '받치기', desc: '아래에서 판을 받치고 정지 (한쪽 면 압력 집중)' },
        { id: 'PRESS_DOWEL', ko: '목심 · 나사 누르기', desc: '검지 또는 엄지 단일 손끝으로 세게 누르기' },
        { id: 'OK_SIGN', ko: 'OK 사인', desc: '엄지·검지 끝 맞잡기 확인 신호 (L1 규칙)' },
      ],
    },
    {
      id: 'B', name: '그룹 B · 동적 회전 · 조이기 공구', status: 'active',
      actions: [
        { id: 'WRENCH', ko: '렌치돌리기 (라쳇 · 스패너 · 엄지밀기 · 육각렌치)', desc: '4가지 실제 파지 변형 통합 인식 · 현재 학습 연동 대상' },
        { id: 'SCREWDRIVER', ko: '드라이버 돌리기', desc: '팔뚝 축 제자리 비틀기 (회전 반경 2~4 cm, 렌치와 물리 분리)' },
      ],
    },
    {
      id: 'C', name: '그룹 C · 이동 · 들어올림 · 충격 공구', status: 'planned',
      actions: [
        { id: 'LIFT', ko: '들기 · 판 들어 옮기기', desc: '부품·판을 쥐고 위로 들어 올려 이동' },
        { id: 'HAMMER', ko: '고무망치 두드리기', desc: '팔꿈치 축 스윙 + 내려칠 때 충격 가속도 피크' },
        { id: 'WAVE_EMPTY', ko: '빈손 흔듦 · 손 뻗기', desc: '파지 없이 팔·손목을 움직이는 비작업 동작' },
      ],
    },
  ];

  const DEFAULT_RECORD_LABELS = [
    { key: '1', label: 'IDLE', sublabel: 'idle_rest', ko: '쉬기', hint: '책상에 손 내려놓고 힘 빼기' },
    { key: '2', label: 'WRENCH', sublabel: 'wrench_power_ratchet', ko: '렌치 · 라쳇/파워그립', hint: '손가락 전체로 쥐고 왕복' },
    { key: '3', label: 'WRENCH', sublabel: 'wrench_thumb_push', ko: '렌치 · 엄지밀기', hint: '검지 중간 받침 + 엄지만 누름 (N_tip=1)' },
    { key: '4', label: 'WRENCH', sublabel: 'wrench_slow_spanner', ko: '렌치 · 느린 스패너/육각', hint: '천천히 당기고 떼어 재파지' },
    { key: '5', label: 'GRIP_STILL', sublabel: 'grip_static', ko: '잡기 · 버티기/누르기', hint: '판 잡고 버티기 또는 목심 누르기' },
    { key: '6', label: 'WAVE_EMPTY', sublabel: 'wave_empty', ko: '빈손 흔듦', hint: '빈손으로 팔·손목 흔들기' },
    { key: '7', label: 'OTHER_TOOL', sublabel: 'other_tool_impact', ko: '기타 공구 (드라이버·망치)', hint: '렌치와 구분해야 할 공구' },
  ];

  const SUBLABEL_KO = {
    wrench_power_ratchet: '렌치 · 라쳇/파워그립',
    wrench_thumb_push: '렌치 · 엄지밀기 (N_tip=1)',
    wrench_slow_spanner: '렌치 · 느린 스패너',
    wrench_allen: '렌치 · 육각렌치',
  };

  function norm(v, lo, hi) {
    const span = Math.max(hi - lo, 25);
    return Math.max(0, Math.min(1.5, (v - lo) / span));
  }

  // 아무것도 연결되지 않은 정직한 초기 상태
  function createEmptyState() {
    return {
      source: 'idle',
      sim_enabled: false,
      sim_action: 'WRENCH_RATCHET',
      has_calib: false,
      preset: 'v3',
      opts: { hpf: true, notch: true, gate: true, hyst: true },
      conn: {
        fmg1: false, fmg2: false, fmg3: false, fmg4: false,
        emg1: false, emg2: false, imu: false, imu2: false,
        T: false, I: false, M: false, P: false,
      },
      raw: { emg: [0, 0], fmg: [0, 0, 0, 0], tip: [0, 0, 0, 0] },
      norm: { emg: [0, 0], fmg: [0, 0, 0, 0], tip: [0, 0, 0, 0] },
      orient: { roll: 0, pitch: 0, yaw: 0 },
      u1: [0, 1, 0],
      r_uni: 0,
      omega_now: 0,
      orient2: { roll: 0, pitch: 0, yaw: 0 },
      u1_2: [0, 1, 0],
      r_uni2: 0,
      omega2_now: 0,
      strips: { emg1: [], emg2: [], fmg: [[], [], [], []], tip: [[], [], [], []], omega: [], omega2: [] },
      infer: null,
      votes: [],
      trail: [],
      timeline: [],
      test_icon: false,
      net: {
        pc_ip: '허브 미연결',
        udp_bound: false,
        udp_error: '허브 미실행 (uv run python -m main.hub)',
        sender_connected: false,
        sender_ip: null,
        sender_rate: 0,
        sender_loss_pct: 0,
        receiver_connected: false,
        receiver_ip: null,
        rtt_med: null,
        rtt_max: null,
        log: [],
      },
      active_model: null,
      scatter_points: [],
      models: [],
      groups: DEFAULT_GROUPS,
      record_labels: DEFAULT_RECORD_LABELS,
      demo_record_labels: DEFAULT_DEMO_RECORD_LABELS,
      grav: [0, 0, 1],
      recording: { active: false, label: null, sublabel: null, block_id: 0 },
      dataset: { csv_exists: false, raw_exists: false, total_samples: 0, raw_packets: 0, max_block: 0, by_sublabel: {}, by_label: {}, blocks_by_label: {} },
      train: { running: false, pct: 0, stage: '', error: null, last_model: null },
      cal: null,
    };
  }

  // ───────── 엄밀한 100 Hz 강체 물리 기반 5동작 시뮬레이터 (main/sim/actions.py 수식 준거) ─────────
  //   - WRENCH : 수직 볼트 축(Z) 주위 반경 15 cm 공전 라쳇 (조이기 1.0 힘 → 되돌리기 0.45 힘, u₁≈[0,0,1], lever≈15cm)
  //   - DRIVER : 팔뚝 축(Y) 제자리 회내·회외 비틀기 (반경 3 cm, 비틀기 1.0 → 되돌릴 때 손가락 풀림 0.28, u₁≈[0,1,0], lever≈3cm)
  //   - PRESS  : 검지 끝(I) 집중 수직 압박 → 뗌 → 옆 나사로 이동 반복 (N_tip=1, c_tip≈0.78, Θ<10°)
  //   - LIFT   : 4손가락 균등 파지 → 수직 +14 cm 들어올림(가속도 펄스) → 공중 등척 유지 → 내려놓기 (N_tip=4, FMG/EMG 상승)
  //   - IDLE   : 책상 위 정지 기준선
  const DEMO_CLUSTER_DEFS = {
    WRENCH: { ko: '렌치 돌리기',     cx: 0.76, cy: 0.72, rx: 0.15, ry: 0.16 },
    DRIVER: { ko: '드라이버 돌리기', cx: 0.68, cy: 0.52, rx: 0.15, ry: 0.16 },
    PRESS:  { ko: '나사 누르기',     cx: 0.08, cy: 0.76, rx: 0.08, ry: 0.16 },
    LIFT:   { ko: '들기',           cx: 0.18, cy: 0.68, rx: 0.12, ry: 0.16 },
    IDLE:   { ko: '쉬기',           cx: 0.05, cy: 0.06, rx: 0.05, ry: 0.06 },
  };

  function minJerk(u) {
    const c = Math.max(0, Math.min(1, u));
    return c * c * c * (10 - 15 * c + 6 * c * c);
  }
  function dMinJerk(u) {
    const c = Math.max(0, Math.min(1, u));
    return 30 * c * c * (1 - 2 * c + c * c);
  }
  function ddMinJerk(u) {
    const c = Math.max(0, Math.min(1, u));
    return 60 * c * (1 - 3 * c + 2 * c * c);
  }

  // 3×3 대칭 공분산 행렬의 정확한 Jacobi 고유값 분해 → 주 회전축 u₁ 및 단축성 R_uni
  function pca3(gyroBuf) {
    const n = gyroBuf.length;
    if (n < 10) return { u1: [0, 1, 0], rUni: 0 };
    let mx = 0, my = 0, mz = 0;
    for (let i = 0; i < n; i++) { mx += gyroBuf[i][0]; my += gyroBuf[i][1]; mz += gyroBuf[i][2]; }
    mx /= n; my /= n; mz /= n;
    const A = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    for (let i = 0; i < n; i++) {
      const dx = gyroBuf[i][0] - mx, dy = gyroBuf[i][1] - my, dz = gyroBuf[i][2] - mz;
      A[0][0] += dx * dx; A[0][1] += dx * dy; A[0][2] += dx * dz;
      A[1][1] += dy * dy; A[1][2] += dy * dz; A[2][2] += dz * dz;
    }
    A[0][0] /= n; A[0][1] /= n; A[0][2] /= n;
    A[1][0] = A[0][1]; A[1][1] /= n; A[1][2] /= n;
    A[2][0] = A[0][2]; A[2][1] = A[1][2]; A[2][2] /= n;
    const tr = A[0][0] + A[1][1] + A[2][2];
    if (tr < 25) return { u1: [0, 0, 1], rUni: 0 };

    const V = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    for (let it = 0; it < 16; it++) {
      let p = 0, q = 1;
      if (Math.abs(A[0][2]) > Math.abs(A[p][q])) { p = 0; q = 2; }
      if (Math.abs(A[1][2]) > Math.abs(A[p][q])) { p = 1; q = 2; }
      if (Math.abs(A[p][q]) < 1e-8) break;
      const phi = 0.5 * Math.atan2(2 * A[p][q], A[q][q] - A[p][p]);
      const c = Math.cos(phi), s = Math.sin(phi);
      const app = A[p][p], aqq = A[q][q], apq = A[p][q];
      A[p][p] = c * c * app - 2 * s * c * apq + s * s * aqq;
      A[q][q] = s * s * app + 2 * s * c * apq + c * c * aqq;
      A[p][q] = A[q][p] = 0;
      const r = 3 - p - q;
      const arp = A[r][p], arq = A[r][q];
      A[r][p] = A[p][r] = c * arp - s * arq;
      A[r][q] = A[q][r] = s * arp + c * arq;
      for (let i = 0; i < 3; i++) {
        const vip = V[i][p], viq = V[i][q];
        V[i][p] = c * vip - s * viq;
        V[i][q] = s * vip + c * viq;
      }
    }
    const vals = [Math.max(0, A[0][0]), Math.max(0, A[1][1]), Math.max(0, A[2][2])];
    let best = 0;
    if (vals[1] > vals[best]) best = 1;
    if (vals[2] > vals[best]) best = 2;
    let u1 = [V[0][best], V[1][best], V[2][best]];
    // 부호 일관성 (Z축 또는 Y축 양의 방향 우선)
    const dom = Math.abs(u1[2]) >= Math.abs(u1[1]) ? (Math.abs(u1[2]) >= Math.abs(u1[0]) ? 2 : 0) : (Math.abs(u1[1]) >= Math.abs(u1[0]) ? 1 : 0);
    if (u1[dom] < 0) u1 = [-u1[0], -u1[1], -u1[2]];
    const sum = vals[0] + vals[1] + vals[2] + 1e-9;
    return { u1: u1.map((x) => +x.toFixed(3)), rUni: vals[best] / sum };
  }

  // Hann 창 기반 실제 DFT 대역 에너지 비율 E_rot (0.33~3 Hz / 0.33~15 Hz)
  function computeERot(wPar, fs) {
    const N = wPar.length;
    if (N < 30) return 0;
    let mean = 0;
    for (let i = 0; i < N; i++) mean += wPar[i];
    mean /= N;
    const x = new Float64Array(N);
    let rms2 = 0;
    for (let i = 0; i < N; i++) {
      const d = wPar[i] - mean;
      rms2 += d * d;
      const hann = 0.5 * (1 - Math.cos((2 * Math.PI * i) / (N - 1)));
      x[i] = d * hann;
    }
    if (Math.sqrt(rms2 / N) < 10.0) return 0;
    const kMin = Math.max(1, Math.floor(0.33 * N / fs));
    const kMid = Math.min(Math.floor(N / 2), Math.ceil(3.0 * N / fs));
    const kMax = Math.min(Math.floor(N / 2), Math.ceil(15.0 * N / fs));
    let eBand = 0, eTot = 0;
    for (let k = kMin; k <= kMax; k++) {
      let re = 0, im = 0;
      const angStep = (-2 * Math.PI * k) / N;
      for (let n = 0; n < N; n++) {
        const a = angStep * n;
        re += x[n] * Math.cos(a);
        im += x[n] * Math.sin(a);
      }
      const p = re * re + im * im;
      eTot += p;
      if (k <= kMid) eBand += p;
    }
    return eTot > 1e-9 ? eBand / eTot : 0;
  }

  function buildDemoScatter() {
    let seed = 20261208;
    const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    const gauss = () => Math.sqrt(-2 * Math.log(Math.max(1e-6, rnd()))) * Math.cos(2 * Math.PI * rnd());
    const pts = [];
    for (const c of DEMO_CLASSES) {
      const d = DEMO_CLUSTER_DEFS[c];
      for (let i = 0; i < 40; i++) {
        const tail = i >= 34 ? 1.55 : 0.65;
        const x = Math.max(0.01, Math.min(1.04, d.cx + gauss() * d.rx * tail));
        const y = Math.max(0.01, Math.min(1.06, d.cy + gauss() * d.ry * tail));
        pts.push({ x: +x.toFixed(3), y: +y.toFixed(3), c });
      }
    }
    return pts;
  }

  function createDemoSimulator() {
    const scatterPts = buildDemoScatter();
    const clusters = DEMO_CLASSES.map((c) => ({
      c, ko: DEMO_CLUSTER_DEFS[c].ko,
      cx: DEMO_CLUSTER_DEFS[c].cx, cy: DEMO_CLUSTER_DEFS[c].cy,
      rx: DEMO_CLUSTER_DEFS[c].rx, ry: DEMO_CLUSTER_DEFS[c].ry,
    }));

    let action = 'WRENCH';
    let autoCycle = false;
    let t = 0;
    let actT = 0;
    let lastSwitch = 0;
    let seed = 918273;
    const randn = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      const u1 = Math.max(1e-6, seed / 4294967296);
      seed = (seed * 1664525 + 1013904223) >>> 0;
      const u2 = seed / 4294967296;
      return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    };

    // 100 Hz 실시간 물리 슬라이딩 창 (1.50 s = 150샘플, 0.25 s = 25샘플)
    const FS = 100;
    const gyroBuf = [];     // [gx, gy, gz] deg/s
    const linAccBuf = [];   // [ax, ay, az] m/s^2 (중력 제거 순수 가속도)
    const tipBuf = [];      // [T, I, M, P] 정규화 파지
    const fmgBuf = [];      // [f1, f2, f3, f4] 정규화 FMG
    const emgBuf = [];      // [e1, e2] 정규화 EMG

    // 스트립 그래프 & 판단 이력
    const emg1 = [], emg2 = [], omega = [], omega2 = [];
    const fmg = [[], [], [], []], tip = [[], [], [], []];
    const trail = [], timeline = [], votes = [];
    let smoothProbs = { WRENCH: 0.2, DRIVER: 0.2, PRESS: 0.2, LIFT: 0.2, IDLE: 0.2 };
    let curOrient = { roll: 0, pitch: 0, yaw: 0 };
    let curPosMm = [0, 0, 0];
    let curPivotMm = null;
    let tickCount = 0;

    function pushCap(arr, v, maxLen) { arr.push(v); if (arr.length > maxLen) arr.shift(); }

    // 100 Hz 에서 현재 동작의 진짜 강체 운동학(자세·3D 위치·각속도·선가속도·파지·근전도) 1스텝 생성
    function sampleBiomech(act, lt) {
      const wobble = () => randn() * 2.2;
      if (act === 'WRENCH') {
        // 라쳇 렌치: 볼트 피벗 [0, +150mm, 0] 주위 반경 15 cm 공전 (Z축 Yaw 왕복, Roll≈0 손목 잠금)
        const T = 1.16, tFwd = 0.65, tBack = T - tFwd;
        const ph = lt % T;
        const A = 52 * Math.PI / 180;  // 52° 공전 호
        let th, dth, ddth, gripScale, isTight;
        if (ph < tFwd) {
          const u = ph / tFwd;
          th = A * minJerk(u);
          dth = (A / tFwd) * dMinJerk(u);
          ddth = (A / (tFwd * tFwd)) * ddMinJerk(u);
          gripScale = 0.86 + 0.18 * Math.sin(Math.PI * u);  // 조이기: 힘 꽉 줌
          isTight = true;
        } else {
          const u = (ph - tFwd) / tBack;
          th = A * (1 - minJerk(u));
          dth = -(A / tBack) * dMinJerk(u);
          ddth = -(A / (tBack * tBack)) * ddMinJerk(u);
          gripScale = 0.44 + 0.05 * Math.sin(Math.PI * u);  // 라쳇 되돌리기: 힘 절반으로 빠짐
          isTight = false;
        }
        const r = 0.15; // 15 cm 렌치 레버
        const thCentered = th - A * 0.5;
        // 볼트 주위 원호 위치 (손목 원점 기준 mm)
        const pxMm = -r * 1000 * Math.sin(thCentered);
        const pyMm = r * 1000 * (1 - Math.cos(thCentered));
        const gx = 16 * Math.sin(lt * 3.1) + wobble() * 3.5;
        const gy = 20 * Math.cos(lt * 2.4 + 0.7) + wobble() * 3.5;
        const gz = dth * 180 / Math.PI + wobble() * 2.0;
        // 실제 강체 접선(r*α) + 구심(r*ω²) 선가속도 [m/s²]
        const at = r * ddth, ac = r * dth * dth;
        const ax = at + randn() * 0.18, ay = ac + randn() * 0.18, az = randn() * 0.14;
        const tipN = [0.82, 0.78, 0.70, 0.52].map((v) => Math.max(0, v * gripScale + randn() * 0.03));
        const fmgN = [0.74, 0.80, 0.66, 0.72].map((v) => Math.max(0, v * gripScale + randn() * 0.03));
        const emgN = [
          Math.max(0.03, (isTight ? 0.82 : 0.42) + randn() * 0.05),
          Math.max(0.03, (isTight ? 0.64 : 0.34) + randn() * 0.04),
        ];
        return {
          orient: { roll: +(randn() * 1.2).toFixed(1), pitch: +(-6 + Math.sin(th) * 3).toFixed(1), yaw: +(thCentered * 180 / Math.PI).toFixed(1) },
          posMm: [pxMm, pyMm, 0],
          pivotMm: [0, 150, -18],
          gyro: [gx, gy, gz],
          linAcc: [ax, ay, az],
          tipN, fmgN, emgN,
        };
      }

      if (act === 'DRIVER') {
        // 드라이버: 팔뚝 축(Y축 Roll 회내·회외) 제자리 비틀기 (반경 3 cm, 공전 없음)
        const T = 0.84, tFwd = 0.46, tBack = T - tFwd;
        const ph = lt % T;
        const A = 84 * Math.PI / 180; // -42° ↔ +42° 손목 비틀기
        let th, dth, ddth, gripScale, isTwist;
        if (ph < tFwd) {
          const u = ph / tFwd;
          th = -A * 0.5 + A * minJerk(u);
          dth = (A / tFwd) * dMinJerk(u);
          ddth = (A / (tFwd * tFwd)) * ddMinJerk(u);
          gripScale = 0.90 + 0.14 * Math.sin(Math.PI * u); // 나사 조일 때 꽉 쥠
          isTwist = true;
        } else {
          const u = (ph - tFwd) / tBack;
          th = A * 0.5 - A * minJerk(u);
          dth = -(A / tBack) * dMinJerk(u);
          ddth = -(A / (tBack * tBack)) * ddMinJerk(u);
          gripScale = 0.28 + 0.04 * Math.sin(Math.PI * u); // 손목 되돌릴 때 손가락 풀어 손잡이 미끄러짐
          isTwist = false;
        }
        const r = 0.03; // 3 cm 손잡이 반경
        const gx = 24 * Math.sin(lt * 3.7 + 0.4) + wobble() * 4.0;
        const gy = dth * 180 / Math.PI + wobble() * 2.0;
        const gz = 26 * Math.cos(lt * 2.9) + wobble() * 4.0;
        const at = r * ddth, ac = r * dth * dth;
        const ax = at + randn() * 0.14, ay = randn() * 0.12, az = ac + randn() * 0.14;
        const tipN = [0.64, 0.70, 0.50, 0.16].map((v) => Math.max(0, v * gripScale + randn() * 0.025));
        const fmgN = [0.48, 0.56, 0.44, 0.50].map((v) => Math.max(0, v * (0.45 + 0.55 * gripScale) + randn() * 0.025));
        const emgN = [
          Math.max(0.03, (isTwist ? 0.62 : 0.26) + randn() * 0.04),
          Math.max(0.03, (isTwist ? 0.56 : 0.30) + randn() * 0.04),
        ];
        return {
          orient: { roll: +(th * 180 / Math.PI).toFixed(1), pitch: -4, yaw: +(randn() * 1.0).toFixed(1) },
          posMm: [Math.sin(th) * 6, 0, (1 - Math.cos(th)) * 4],
          pivotMm: null,
          gyro: [gx, gy, gz],
          linAcc: [ax, ay, az],
          tipN, fmgN, emgN,
        };
      }

      if (act === 'PRESS') {
        // 나사·목심 누르기: 검지 끝(I)으로 1.1초 꾹 누름 → 떼고 살짝 이동 → 다시 누름
        const T = 2.20, ph = lt % T;
        let press = 0, zMm = 8, xMm = 0, ax = 0, az = 0, pitch = -16;
        if (ph < 0.24) {
          const u = ph / 0.24;
          press = minJerk(u); zMm = 8 - 14 * press; pitch = -16 - 8 * press;
          az = (-0.014 / (0.24 * 0.24)) * ddMinJerk(u);
        } else if (ph < 1.15) {
          press = 1.0 + 0.04 * Math.sin(ph * 7); zMm = -6; pitch = -24;
        } else if (ph < 1.40) {
          const u = (ph - 1.15) / 0.25;
          press = 1 - minJerk(u); zMm = -6 + 16 * minJerk(u); pitch = -24 + 8 * minJerk(u);
          az = (0.016 / (0.25 * 0.25)) * ddMinJerk(u);
        } else {
          const u = (ph - 1.40) / 0.80;
          press = 0.02; zMm = 10 - 2 * Math.sin(Math.PI * u); xMm = 28 * Math.sin(Math.PI * u);
          ax = (0.028 * Math.PI * Math.PI / (0.80 * 0.80)) * -Math.sin(Math.PI * u);
        }
        const tipN = [
          Math.max(0, 0.16 * press + randn() * 0.015),
          Math.max(0, 1.08 * press + randn() * 0.03),   // 검지(I) 집중 압력!
          Math.max(0, 0.05 * press + randn() * 0.01),
          Math.max(0, 0.03 * press + randn() * 0.01),
        ];
        const fmgN = [0.56, 0.44, 0.40, 0.50].map((v) => Math.max(0.02, v * press + randn() * 0.02));
        const emgN = [Math.max(0.03, 0.62 * press + randn() * 0.03), Math.max(0.03, 0.54 * press + randn() * 0.03)];
        return {
          orient: { roll: +(randn() * 0.8).toFixed(1), pitch: +pitch.toFixed(1), yaw: +(randn() * 0.8).toFixed(1) },
          posMm: [xMm, 0, zMm],
          pivotMm: null,
          gyro: [randn() * 2.5, randn() * 2.0, randn() * 2.0],
          linAcc: [ax + randn() * 0.12, randn() * 0.10, az + randn() * 0.12],
          tipN, fmgN, emgN,
        };
      }

      if (act === 'LIFT') {
        // 들기: 4손가락 균등 파지 → +13 cm 수직 들어올림 → 공중 유지(무회전 등척) → 내려놓기
        const T = 3.40, ph = lt % T;
        let grip = 0, zMm = -15, pitch = 0, gx = 0, az = 0;
        if (ph < 0.40) {
          const u = ph / 0.40;
          grip = minJerk(u);
        } else if (ph < 1.10) {
          const u = (ph - 0.40) / 0.70;
          grip = 1.0;
          zMm = -15 + 135 * minJerk(u);
          pitch = 16 * minJerk(u);
          gx = (16 / 0.70) * dMinJerk(u);
          az = (0.135 / (0.70 * 0.70)) * ddMinJerk(u);
        } else if (ph < 2.25) {
          grip = 0.96 + 0.04 * Math.sin(ph * 4);
          zMm = 120 + 2 * Math.sin(ph * 2.5);
          pitch = 16;
        } else if (ph < 2.95) {
          const u = (ph - 2.25) / 0.70;
          grip = 0.92;
          zMm = 120 - 135 * minJerk(u);
          pitch = 16 * (1 - minJerk(u));
          gx = -(16 / 0.70) * dMinJerk(u);
          az = (-0.135 / (0.70 * 0.70)) * ddMinJerk(u);
        } else {
          const u = (ph - 2.95) / 0.45;
          grip = 0.92 * (1 - minJerk(u));
        }
        const load = grip * (zMm > 10 ? 1.05 : 0.75);
        const tipN = [0.68, 0.72, 0.70, 0.64].map((v) => Math.max(0, v * grip + randn() * 0.025));
        const fmgN = [0.80, 0.76, 0.78, 0.70].map((v) => Math.max(0.02, v * load + randn() * 0.025));
        const emgN = [Math.max(0.03, 0.84 * load + randn() * 0.04), Math.max(0.03, 0.46 * load + randn() * 0.03)];
        return {
          orient: { roll: +(randn() * 1.2).toFixed(1), pitch: +pitch.toFixed(1), yaw: +(randn() * 1.0).toFixed(1) },
          posMm: [0, 0, zMm],
          pivotMm: null,
          gyro: [gx + randn() * 2.5, randn() * 2.2, randn() * 2.2],
          linAcc: [randn() * 0.14, randn() * 0.14, az + randn() * 0.16],
          tipN, fmgN, emgN,
        };
      }

      // IDLE: 쉬기
      return {
        orient: { roll: +(randn() * 0.4).toFixed(1), pitch: +(randn() * 0.4).toFixed(1), yaw: 0 },
        posMm: [0, 0, -20],
        pivotMm: null,
        gyro: [randn() * 1.4, randn() * 1.4, randn() * 1.4],
        linAcc: [randn() * 0.06, randn() * 0.06, randn() * 0.06],
        tipN: [0.02, 0.03, 0.02, 0.01].map((v) => Math.max(0, v + randn() * 0.008)),
        fmgN: [0.04, 0.03, 0.04, 0.03].map((v) => Math.max(0, v + randn() * 0.008)),
        emgN: [Math.max(0.01, 0.04 + randn() * 0.01), Math.max(0.01, 0.03 + randn() * 0.01)],
      };
    }

    // 1.50 s / 0.25 s 실제 슬라이딩 창에서 물리 특징 추출 (하드코딩 없음!)
    function extractRealFeatures() {
      const nL = gyroBuf.length;
      const nS = Math.min(25, tipBuf.length);
      // 짧은 창 0.25 s 파지 특징
      const tipMean = [0, 0, 0, 0], fmgMeanArr = [0, 0, 0, 0];
      let e1 = 0, e2 = 0;
      for (let i = tipBuf.length - nS; i < tipBuf.length; i++) {
        for (let k = 0; k < 4; k++) { tipMean[k] += tipBuf[i][k]; fmgMeanArr[k] += fmgBuf[i][k]; }
        e1 += emgBuf[i][0]; e2 += emgBuf[i][1];
      }
      for (let k = 0; k < 4; k++) { tipMean[k] /= Math.max(1, nS); fmgMeanArr[k] /= Math.max(1, nS); }
      e1 /= Math.max(1, nS); e2 /= Math.max(1, nS);
      const fsrMax = Math.max(...tipMean);
      const tipSum = tipMean[0] + tipMean[1] + tipMean[2] + tipMean[3];
      const nTip = tipMean.filter((v) => v >= 0.15).length;
      const cTip = tipSum > 0.05 ? fsrMax / tipSum : 0;
      const fmgMean = (fmgMeanArr[0] + fmgMeanArr[1] + fmgMeanArr[2] + fmgMeanArr[3]) / 4;
      const emgCci = (e1 + e2) > 0.04 ? (2 * Math.min(e1, e2)) / (e1 + e2) * Math.min(1, (e1 + e2) * 0.7) : 0;

      // 긴 창 1.50 s 회전·반경 특징
      const { u1, rUni } = pca3(gyroBuf);
      const wPar = new Float64Array(nL);
      let thetaDeg = 0, wDomSq = 0, zc = 0, lastSign = 0;
      let aLinSq = 0, alphaSq = 0, w4Sq = 0;
      for (let i = 0; i < nL; i++) {
        const g = gyroBuf[i];
        const wp = g[0] * u1[0] + g[1] * u1[1] + g[2] * u1[2];
        wPar[i] = wp;
        thetaDeg += Math.abs(wp) * (1 / FS);
        wDomSq += wp * wp;
        if (wp > 15) { if (lastSign === -1) zc++; lastSign = 1; }
        else if (wp < -15) { if (lastSign === 1) zc++; lastSign = -1; }
        const a = linAccBuf[i];
        aLinSq += a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
        const wr = wp * Math.PI / 180;
        const wrPrev = i > 0 ? wPar[i - 1] * Math.PI / 180 : wr;
        const al = (wr - wrPrev) * FS;
        alphaSq += al * al;
        w4Sq += wr * wr * wr * wr;
      }
      const gyroDomRms = Math.sqrt(wDomSq / Math.max(1, nL));
      const eRot = computeERot(wPar, FS);
      const linAccRmsMps2 = Math.sqrt(aLinSq / Math.max(1, nL));
      const linAccG = linAccRmsMps2 / 9.81;
      // 강체 회전 반경 r ≈ a_lin_rms / sqrt(alpha_rms^2 + omega_rms^4)
      const kinDen = Math.sqrt(alphaSq / Math.max(1, nL) + w4Sq / Math.max(1, nL));
      const leverCm = (gyroDomRms >= 25 && rUni >= 0.55 && kinDen > 1.5)
        ? Math.max(0, Math.min(35, (linAccRmsMps2 / kinDen) * 100))
        : 0;

      return {
        u1, rUni,
        wNow: wPar[nL - 1] || 0,
        F: {
          fsr_max: +fsrMax.toFixed(3),
          n_tip: nTip,
          c_tip: +cTip.toFixed(3),
          fmg_mean: +fmgMean.toFixed(3),
          emg1_rms: +e1.toFixed(3),
          emg2_rms: +e2.toFixed(3),
          emg_cci: +emgCci.toFixed(3),
          r_uni: +rUni.toFixed(3),
          theta_deg: +thetaDeg.toFixed(1),
          gyro_dom_rms: +gyroDomRms.toFixed(1),
          e_rot: +eRot.toFixed(3),
          zc_omega: zc,
          lin_acc_rms: +linAccG.toFixed(3),
          lever_cm: +leverCm.toFixed(1),
        },
      };
    }

    // 추출된 실제 물리 특징으로 5클래스 분류 (하드코딩 정답 복사 X!)
    function classifyFromFeatures(F) {
      const grip = Math.max(0.45 * 0.5 * (F.emg1_rms + F.emg2_rms) + 0.35 * F.fmg_mean + 0.20 * F.fsr_max, 0.48 * F.fsr_max + 0.36 * F.fmg_mean);
      const rot = F.e_rot * (0.35 + 0.65 * F.r_uni);
      const g2 = (v, m, s) => -0.5 * Math.pow((v - m) / s, 2);

      const logS = {
        WRENCH: g2(rot, 0.78, 0.24) + g2(grip, 0.68, 0.28) + g2(F.lever_cm, 15.0, 4.8) + g2(F.r_uni, 0.90, 0.22) + (F.theta_deg < 25 ? -3.0 : 0),
        DRIVER: g2(rot, 0.72, 0.24) + g2(grip, 0.45, 0.28) + g2(F.lever_cm, 3.2, 3.2) + g2(F.r_uni, 0.86, 0.22) + (F.theta_deg < 25 ? -3.0 : 0),
        PRESS:  g2(rot, 0.05, 0.16) + g2(F.fsr_max, 0.85, 0.45) + g2(F.c_tip, 0.80, 0.22) + g2(F.n_tip, 1.2, 0.9) + (F.theta_deg > 35 ? -2.8 : 0) + (F.fsr_max < 0.12 ? -2.5 : 0),
        LIFT:   g2(rot, 0.12, 0.22) + g2(F.fmg_mean, 0.72, 0.34) + g2(F.c_tip, 0.27, 0.18) + g2(F.n_tip, 3.8, 1.1) + (F.theta_deg > 55 ? -2.5 : 0) + (F.fmg_mean < 0.15 ? -2.5 : 0),
        IDLE:   g2(rot, 0.02, 0.12) + g2(grip, 0.04, 0.11) + g2(F.fsr_max, 0.03, 0.12) + g2(F.fmg_mean, 0.04, 0.12),
      };
      const maxL = Math.max(...Object.values(logS));
      const temp = 1.85; // 현실적 불확실성(softmax 온도) — 99% 과신 대신 76~91%대 분포
      let sumE = 0;
      const rawP = {};
      for (const c of DEMO_CLASSES) { rawP[c] = Math.exp((logS[c] - maxL) / temp); sumE += rawP[c]; }
      for (const c of DEMO_CLASSES) {
        const p = rawP[c] / Math.max(1e-9, sumE);
        smoothProbs[c] = +(0.45 * p + 0.55 * smoothProbs[c]).toFixed(3);
      }
      // 정규화
      const spSum = DEMO_CLASSES.reduce((s, c) => s + smoothProbs[c], 0) || 1;
      let topCls = 'IDLE', topP = -1;
      for (const c of DEMO_CLASSES) {
        smoothProbs[c] = +(smoothProbs[c] / spSum).toFixed(3);
        if (smoothProbs[c] > topP) { topP = smoothProbs[c]; topCls = c; }
      }
      return { probs: { ...smoothProbs }, topCls, topP, rot, grip };
    }

    function diagReason(cls, F) {
      if (cls === 'WRENCH') return `실측 PCA R_uni=${F.r_uni.toFixed(2)}, Θ=${F.theta_deg.toFixed(0)}°, 회전 반경=${F.lever_cm.toFixed(1)} cm (볼트 공전) → 렌치 확정`;
      if (cls === 'DRIVER') return `단축 회전(R_uni=${F.r_uni.toFixed(2)})이나 반경=${F.lever_cm.toFixed(1)} cm(제자리 회내·회외) → 드라이버 분리`;
      if (cls === 'PRESS')  return `저회전(Θ=${F.theta_deg.toFixed(0)}°) + 손끝 집중(N_tip=${F.n_tip}, c_tip=${F.c_tip.toFixed(2)}, max=${F.fsr_max.toFixed(2)}) → 나사 누르기`;
      if (cls === 'LIFT')   return `4손가락 균등 파지(N_tip=${F.n_tip}, c_tip=${F.c_tip.toFixed(2)}) + 팔뚝 부하(FMG=${F.fmg_mean.toFixed(2)}) → 들기`;
      return `기준선 대기 (파지 max=${F.fsr_max.toFixed(2)}, Θ=${F.theta_deg.toFixed(0)}°)`;
    }

    function reset(act) {
      if (act && DEMO_CLUSTER_DEFS[act]) action = act;
      actT = 0; lastSwitch = t;
      gyroBuf.length = linAccBuf.length = tipBuf.length = fmgBuf.length = emgBuf.length = 0;
      emg1.length = emg2.length = omega.length = omega2.length = 0;
      for (let k = 0; k < 4; k++) { fmg[k].length = 0; tip[k].length = 0; }
      trail.length = timeline.length = votes.length = 0;
      smoothProbs = { WRENCH: 0.2, DRIVER: 0.2, PRESS: 0.2, LIFT: 0.2, IDLE: 0.2 };
      tickCount = 0;
      // 1.6초 물리 워밍업으로 창을 실제 물리 데이터로 채움
      for (let i = 0; i < 32; i++) step(0.05);
    }

    function step(dt) {
      const subSteps = Math.max(1, Math.round(dt * FS)); // 50 ms → 5 × 10 ms(100 Hz)
      let lastS = null;
      for (let s = 0; s < subSteps; s++) {
        t += 1 / FS;
        actT += 1 / FS;
        if (autoCycle && t - lastSwitch >= 5.0) {
          const idx = (DEMO_CLASSES.indexOf(action) + 1) % DEMO_CLASSES.length;
          action = DEMO_CLASSES[idx];
          actT = 0; lastSwitch = t;
        }
        lastS = sampleBiomech(action, actT);
        pushCap(gyroBuf, lastS.gyro, 150);
        pushCap(linAccBuf, lastS.linAcc, 150);
        pushCap(tipBuf, lastS.tipN, 40);
        pushCap(fmgBuf, lastS.fmgN, 40);
        pushCap(emgBuf, lastS.emgN, 40);
      }
      tickCount++;
      curOrient = lastS.orient;
      curPosMm = lastS.posMm;
      curPivotMm = lastS.pivotMm;

      const { u1, rUni, wNow, F } = extractRealFeatures();
      const { probs, topCls, topP, rot, grip } = classifyFromFeatures(F);

      const tipRaw = lastS.tipN.map((v, k) => CALIB.tip_rest[k] + v * (CALIB.tip_grip[k] - CALIB.tip_rest[k]));
      const fmgRaw = lastS.fmgN.map((v, k) => CALIB.fmg_rest[k] + v * (CALIB.fmg_grip[k] - CALIB.fmg_rest[k]));
      const emgRaw = lastS.emgN.map((v, k) => CALIB.emg_rest[k] + v * (CALIB.emg_grip[k] - CALIB.emg_rest[k]));

      const w2Now = +(wNow * 0.88 + randn() * 6).toFixed(1);
      pushCap(emg1, +emgRaw[0].toFixed(1), 125);
      pushCap(emg2, +emgRaw[1].toFixed(1), 125);
      pushCap(omega, +wNow.toFixed(1), 125);
      pushCap(omega2, w2Now, 125);
      for (let k = 0; k < 4; k++) {
        pushCap(fmg[k], +fmgRaw[k].toFixed(1), 125);
        pushCap(tip[k], +tipRaw[k].toFixed(1), 125);
      }

      const activeOut = topCls !== 'IDLE' && topP >= 0.55 ? 1 : 0;
      if (tickCount % 2 === 0) {
        pushCap(trail, [+Math.min(1.04, rot).toFixed(3), +Math.min(1.08, grip).toFixed(3)], 26);
        pushCap(votes, { p: +topP.toFixed(2), pass: activeOut === 1 }, 5);
        pushCap(timeline, { pred: topCls, out: activeOut, p: +topP.toFixed(2) }, 150);
      }

      return {
        ts: Date.now() / 1000,
        source: 'sim',
        sim_enabled: true,
        demo_mode: true,
        demo_action: action,
        demo_clusters: clusters,
        has_calib: true,
        preset: 'v3',
        opts: { hpf: true, notch: true, gate: true, hyst: true },
        conn: { fmg1: true, fmg2: true, fmg3: true, fmg4: true, emg1: true, emg2: true, imu: true, imu2: true, T: true, I: true, M: true, P: true },
        raw: { emg: emgRaw.map((v) => +v.toFixed(1)), fmg: fmgRaw.map((v) => +v.toFixed(1)), tip: tipRaw.map((v) => +v.toFixed(1)) },
        norm: { emg: lastS.emgN.map((v) => +v.toFixed(3)), fmg: lastS.fmgN.map((v) => +v.toFixed(3)), tip: lastS.tipN.map((v) => +v.toFixed(3)) },
        orient: curOrient,
        pos_mm: curPosMm,
        pivot_mm: curPivotMm,
        u1,
        r_uni: +rUni.toFixed(3),
        omega_now: +wNow.toFixed(1),
        orient2: { roll: +(curOrient.roll * 0.85).toFixed(1), pitch: +(curOrient.pitch * 0.9).toFixed(1), yaw: +(curOrient.yaw * 0.92).toFixed(1) },
        u1_2: u1,
        r_uni2: +Math.max(0, rUni - 0.03).toFixed(3),
        omega2_now: w2Now,
        strips: { emg1: emg1.slice(), emg2: emg2.slice(), fmg: fmg.map((a) => a.slice()), tip: tip.map((a) => a.slice()), omega: omega.slice(), omega2: omega2.slice() },
        infer: {
          state: activeOut,
          top_class: topCls,
          display_cls: topCls,
          raw_prob: topP,
          smooth_prob: topP,
          probs,
          gate_passed: topCls !== 'IDLE',
          gate_reason: diagReason(topCls, F),
          on_cnt: activeOut ? 5 : 0,
          off_cnt: activeOut ? 0 : 5,
          infer_ms: 1.6,
          has_model: true,
          features: F,
        },
        votes: votes.slice(),
        trail: trail.slice(),
        timeline: timeline.slice(),
        test_icon: false,
        net: {
          pc_ip: '192.168.0.39 (물리 시뮬)',
          udp_bound: true,
          udp_error: null,
          sender_connected: true,
          sender_ip: 'SIM · 100Hz 강체 물리',
          sender_rate: 49.6,
          sender_loss_pct: 0.4,
          receiver_connected: true,
          receiver_ip: 'SIM · 보조자 미리보기',
          rtt_med: 7.6,
          rtt_max: 13.8,
          log: [{ t: new Date().toTimeString().slice(0, 8), lvl: 'ok', msg: `물리 시뮬레이션: ${DEMO_CLUSTER_DEFS[action].ko} → 분류 ${CLASS_INFO[topCls].ko} (${(topP * 100).toFixed(0)}%)` }],
        },
        active_model: 'rf_multi5_sim_v3.pkl (가상)',
        scatter_points: scatterPts,
        models: [],
        groups: DEFAULT_GROUPS,
        record_labels: DEFAULT_RECORD_LABELS,
      demo_record_labels: DEFAULT_DEMO_RECORD_LABELS,
      grav: [0, 0, 1],
        recording: { active: false, label: null, sublabel: null, block_id: 0 },
        dataset: { csv_exists: true, raw_exists: true, total_samples: 1800, raw_packets: 9000, max_block: 15, by_sublabel: {}, by_label: {}, blocks_by_label: {} },
        train: { running: false, pct: 0, stage: '', error: null, last_model: null },
        cal: null,
        rule: { enter_prob: 0.65, enter_frames: 5, exit_prob: 0.35, exit_frames: 5 },
      };
    }

    reset('WRENCH');
    return {
      step,
      reset,
      setAction(a) { if (DEMO_CLUSTER_DEFS[a]) { action = a; actT = 0; lastSwitch = t; } },
      getAction() { return action; },
      setAuto(on) { autoCycle = Boolean(on); lastSwitch = t; },
    };
  }

  global.SH = {
    CLASSES, DEMO_CLASSES, DEMO7_CLASSES, CLASS_INFO, CLASS_HEX, FINGER_SETS, CALIB, NOVICE_PROFILES,
    DEFAULT_GROUPS, DEFAULT_RECORD_LABELS, DEFAULT_DEMO_RECORD_LABELS, SUBLABEL_KO, norm, createEmptyState, createDemoSimulator,
  };
})(window);
