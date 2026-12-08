// sim.js · 공용 상수 & 정직한 초기(미연결) 상태 정의
// 주의: 이 파일은 가짜 센서 신호를 자동으로 만들지 않는다.
// 실제 신호·학습·모델은 허브(uv run python -m Hands_WRENCH.hub)에서만 온다.
(function (global) {
  'use strict';

  const CLASSES = ['IDLE', 'WRENCH', 'GRIP_STILL', 'WAVE_EMPTY', 'OTHER_TOOL'];
  const CLASS_INFO = {
    IDLE:       { ko: '쉬기',       en: 'IDLE' },
    WRENCH:     { ko: '렌치돌리기', en: 'WRENCH' },
    GRIP_STILL: { ko: '잡기·버티기', en: 'GRIP_STILL' },
    WAVE_EMPTY: { ko: '빈손 흔듦',  en: 'WAVE_EMPTY' },
    OTHER_TOOL: { ko: '기타 공구',  en: 'OTHER_TOOL' },
    GATE_REJECT:{ ko: '물리 문턱 차단', en: 'GATE_REJECT' },
    GATE_PASS:  { ko: '물리 문턱 통과 (학습 전)', en: 'GATE_PASS' },
  };
  const CLASS_HEX = {
    IDLE: '#b4bac4',
    WRENCH: '#257de0',
    GRIP_STILL: '#f47230',
    WAVE_EMPTY: '#00b894',
    OTHER_TOOL: '#8b5cf6',
  };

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
        emg1: false, emg2: false, imu: false,
        T: false, I: false, M: false, P: false,
      },
      raw: { emg: [0, 0], fmg: [0, 0, 0, 0], tip: [0, 0, 0, 0] },
      norm: { emg: [0, 0], fmg: [0, 0, 0, 0], tip: [0, 0, 0, 0] },
      orient: { roll: 0, pitch: 0, yaw: 0 },
      u1: [0, 1, 0],
      r_uni: 0,
      omega_now: 0,
      strips: { emg1: [], emg2: [], fmg: [[], [], [], []], tip: [[], [], [], []], omega: [] },
      infer: null,
      votes: [],
      trail: [],
      timeline: [],
      test_icon: false,
      net: {
        pc_ip: '허브 미연결',
        udp_bound: false,
        udp_error: '허브 미실행 (uv run python -m Hands_WRENCH.hub)',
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
      recording: { active: false, label: null, sublabel: null, block_id: 0 },
      dataset: { csv_exists: false, raw_exists: false, total_samples: 0, raw_packets: 0, max_block: 0, by_sublabel: {}, by_label: {}, blocks_by_label: {} },
      train: { running: false, pct: 0, stage: '', error: null, last_model: null },
      cal: null,
    };
  }

  global.SH = {
    CLASSES, CLASS_INFO, CLASS_HEX, FINGER_SETS, CALIB, NOVICE_PROFILES,
    DEFAULT_GROUPS, DEFAULT_RECORD_LABELS, SUBLABEL_KO, norm, createEmptyState,
  };
})(window);
