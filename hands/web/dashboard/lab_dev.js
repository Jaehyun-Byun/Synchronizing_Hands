// lab_dev.js · 개발자용 모델 학습소 — 동작별 원리·수식·참고문헌 청사진 + 실시간 좌표 녹화 플로터
(function (global) {
  'use strict';

  const ACTION_BLUEPRINTS = [
    {
      id: 'WRENCH',
      ko: '렌치 돌리기',
      en: 'WRENCH · Group B',
      ready: true,
      badge: '실제 학습 가능',
      badgeCls: 'ok',
      windowTxt: '0.25 s 파지창 + 1.50 s 회전창 (29차원 v3)',
      summary: '손끝·팔뚝 파지 신호로 "지금 공구를 쥐었는가"를 확인하고, 손등 IMU 3축 자이로·가속도의 3D PCA 단축성 및 회전 반경으로 "볼트 축을 공전하며 돌리는가"를 판별합니다. 4가지 실제 파지 변형(라쳇·엄지밀기·느린 스패너·육각렌치)을 하나로 통합 학습합니다.',
      sensors: [
        { ch: 'imu', name: '손등 IMU 6축 (100 Hz)', role: '필수 · 주 회전축(PCA)·누적각·회전반경' },
        { ch: 'T',   name: '손끝 FSR 4ch (T·I·M·P)', role: '필수 · 파지 확인(fsr_max로 엄지밀기 포함)' },
        { ch: 'fmg1',name: '팔뚝 FMG 4ch (100 Hz)', role: '권장 · 손끝 들림 시 파지 보완·부하 감지' },
        { ch: 'emg1',name: '팔뚝 EMG 2ch (1 kHz)',  role: '권장 · 굽힘/폄 동시수축(CCI) 손목 잠금' },
      ],
      steps: [
        {
          n: 1, title: '신호 정제 & 5초 개인 보정 (센서 위치·개인차 흡수)',
          formula: 'y_EMG(t) = Notch₆₀( BPF₂₀–₄₅₀( x(t) − μ_DC ) )\nx̃_c = clip( (x_c − x_rest,c) / max(x_grip,c − x_rest,c, span_min), 0, 1.5 )',
          desc: 'SENIAM 표준에 따라 20 Hz 미만 움직임 잡음·60 Hz 전원 험·450 Hz 이상 노이즈를 제거하고, 시작 전 "3초 힘 빼기(0.0) → 3초 꽉 쥐기(1.0)"로 사람·착용 위치 차이를 0~1 눈금으로 맞춥니다.',
        },
        {
          n: 2, title: '짧은 창 (0.25 s) — "지금 쥐고 있나?" 17개 파지 특징',
          formula: 'fsr_max = maxᵢ(tipᵢ),   N_tip = Σ 𝟙(tipᵢ ≥ 0.15),   c_tip = fsr_max / Σ tipᵢ\nCCI = ( 2·min(e₁, e₂) / (e₁ + e₂) ) · min(1, 0.7(e₁ + e₂))',
          desc: '엄지 하나로 미는 파지(N_tip=1)도 놓치지 않도록 손가락 개수 대신 최대 압력(fsr_max)을 쓰고, 굽힘근(e₁)·폄근(e₂)이 동시에 올라가는 손목 잠금(CCI)을 추출합니다.',
        },
        {
          n: 3, title: '긴 창 (1.50 s) — 방향 무관 3D PCA & 강체 회전 반경 (12개)',
          formula: 'Σ_ω = (1/N) Σ (ωᵢ − ω̄)(ωᵢ − ω̄)ᵀ  →  고유값 λ₁ ≥ λ₂ ≥ λ₃, 주축 u₁\nR_uni = λ₁ / (λ₁ + λ₂ + λ₃),   Θ∥ = ∫ |ω(t)·u₁| dt,   E_rot = P_DFT(0.33–3 Hz) / P_DFT(0.33–15 Hz)\na_lin = α × r + ω × (ω × r)  ⇒  r_lever ≈ ‖a_lin‖ / √(α² + ω⁴)',
          desc: '볼트가 바닥·벽 어느 각도에 있어도 3×3 PCA가 주 회전축 u₁을 자동 찾으므로 각도 변화(Tao 2018 Subject #7 한계)를 회피합니다. v3는 중력 제거 선가속도로 볼트 공전 반경(렌치 10–25 cm vs 드라이버 2–4 cm)까지 계산합니다.',
        },
        {
          n: 4, title: '1차 물리 문턱(Gate) → 29차원 Random Forest(100트리) & 블록 검증',
          formula: 'Gate = (fsr_max ≥ 0.15 ∨ FMG ≥ 0.20 ∨ EMG ≥ 0.20) ∧ (Θ_grip ≥ 25° ∧ R_uni ≥ 0.60 ∧ ZC ≥ 1 ∧ r ≥ 4.5 cm)\nP_RF(WRENCH | x) = (1/100) Σ Tₘ(x)   [전환 구간 앞 1.5 s · 끝 0.5 s 자동 제외]',
          desc: '물리적으로 렌치가 불가능한 순간(빈손 흔들기·정지·제자리 비틀기)을 0.05 ms 만에 먼저 자른 뒤, 100개 결정트리 투표로 최종 확률을 냅니다. 학습·평가는 시간 블록 단위로 분리해 데이터 누수를 막습니다.',
        },
        {
          n: 5, title: '비대칭 안정화 (EMA + 슈미트 트리거) → 보조자 출력',
          formula: 'p̃ₜ = 0.60·pₜ + 0.40·p̃ₜ₋₁\nON: p̃ ≥ 0.65 (5프레임 연속, 0.5 s)   |   OFF: p̃ < 0.35 (5프레임, 0.5 s) · 완전 이완 시 0.4 s 빠른 해제',
          desc: '켤 때는 엄격하게(오탐 방지), 끌 때는 느긋하게 설계해 스패너를 뺐다 다시 끼우는 재파지 틈에서도 보조자 화면이 깜빡이지 않습니다.',
        },
      ],
      refs: [
        { cite: 'Tao, W., Lai, Z.-H., Leu, M. C., & Yin, Z. (2018)', title: 'Worker Activity Recognition in Smart Manufacturing Using IMU and sEMG Signals with Convolutional Neural Networks', venue: 'Procedia Manufacturing, 26, 1159–1166 (DOI: 10.1016/j.promfg.2018.07.152)', note: 'IMU 주력(85%) + sEMG 요약 벡터(+2.4%p) 융합, 1.3 s DFT 창 근거, Subject #7 각도 붕괴(63.3%) 확인' },
        { cite: 'Hermens, H. J., Freriks, B., Disselhorst-Klug, C., & Rau, G. (2000)', title: 'Development of recommendations for SEMG sensors and sensor placement procedures (SENIAM)', venue: 'Journal of Electromyography and Kinesiology, 10(5), 361–374', note: 'sEMG 20–450 Hz 대역통과 필터 및 60 Hz 전원 노치 필터 기준' },
        { cite: 'Xiao, Z. G., & Menon, C. (2019)', title: 'A Review of Force Myography Research and Development', venue: 'Sensors, 19(20), 4557', note: '팔뚝 둘레 FSR(FMG) 기반 전완근 부피 팽창 및 파지력 추정 원리' },
        { cite: 'Breiman, L. (2001)', title: 'Random Forests', venue: 'Machine Learning, 45(1), 5–32', note: '비선형 멀티모달 29차원 특징 분류 및 지니 중요도 기반 특징 해석' },
      ],
    },
    {
      id: 'DRIVER',
      ko: '드라이버 돌리기',
      en: 'DRIVER · Group B (분리 대상)',
      ready: false,
      badge: '현재 렌치 비교 클래스(8번 키)',
      badgeCls: 'warn',
      windowTxt: '0.25 s 파지창 + 1.50 s 회전반경창',
      summary: '팔뚝 장축(Y축)을 중심으로 제자리에서 회내·회외 비틀기를 반복하는 동작입니다. 현재 렌치 학습 시 8번 키(다른 공구)로 수집해 오탐을 막으며, 향후 동일 29차원 파이프라인에 전용 클래스로 분리 확장합니다.',
      sensors: [
        { ch: 'imu', name: '손등 IMU 6축 (100 Hz)', role: '필수 · 회내/회외 각속도 + 작은 회전 반경(2–4 cm)' },
        { ch: 'T',   name: '손끝 FSR (엄·검·중)',    role: '필수 · 조이기→손가락 풀림(슬립) 비대칭 파지' },
        { ch: 'fmg1',name: '팔뚝 FMG 4ch',          role: '보조 · 원회내근/회외근 팽창 변화' },
      ],
      steps: [
        {
          n: 1, title: '렌치와의 핵심 물리 차이 — 제자리 회전 반경 (r ≈ 2–4 cm)',
          formula: 'r_lever = ‖a_lin‖ / √(α² + ω⁴)   →   드라이버: 2–4 cm   vs   렌치: 10–25 cm',
          desc: '렌치처럼 단축성(R_uni ≥ 0.8)과 왕복 에너지(E_rot)가 모두 높지만, 회전축이 손바닥 안을 지나기 때문에 접선·구심 선가속도가 렌치의 1/4 수준으로 작습니다.',
        },
        {
          n: 2, title: '회전-파지 위상차 (비틀기 후 손가락 슬립)',
          formula: 'ρ(ω_∥, F_grip) > 0   (정방향 비틀기: F_grip≈1.0, 역방향 되돌림: F_grip≈0.25–0.35)',
          desc: '손목을 되돌릴 때 나사가 다시 풀리지 않게 손가락 힘을 크게 빼고 손잡이를 미끄러뜨리는 비대칭 파지 패턴이 특징입니다.',
        },
      ],
      refs: [
        { cite: 'Tao, W., Lai, Z.-H., Leu, M. C., & Yin, Z. (2018)', title: 'Worker Activity Recognition in Smart Manufacturing Using IMU and sEMG Signals with CNN', venue: 'Procedia Manufacturing, 26, 1159–1166', note: 'Fig. 8(7)에서 렌치(UW)와 수동드라이버(TS)가 가장 빈번하게 혼동되는 쌍으로 보고' },
      ],
    },
    {
      id: 'PRESS',
      ko: '나사 · 목심 누르기',
      en: 'PRESS · Group A (2단계)',
      ready: false,
      badge: '설계 완료 · 2단계 연동 예정',
      badgeCls: '',
      windowTxt: '0.25 s 단기창 (즉각 반응)',
      summary: '검지 또는 엄지 1개 손끝에 강한 압력이 집중되고 손목 회전은 거의 없는 정적 압박 동작입니다. 1.5초 회전창을 기다리지 않고 0.25초 단기창만으로 즉각 판별할 수 있습니다.',
      sensors: [
        { ch: 'I',   name: '검지·엄지 FSR (100 Hz)', role: '필수 · 단일 손끝 집중 압력(c_tip ≥ 0.70)' },
        { ch: 'imu', name: '손등 IMU 6축',           role: '필수 · 무회전 확인(Θ∥ < 15°)' },
        { ch: 'fmg1',name: '팔뚝 FMG / EMG',         role: '보조 · 누름 반력에 따른 전완 버팀 확인' },
      ],
      steps: [
        {
          n: 1, title: '손끝 집중도 (Concentration Index) & 눌린 손가락 수',
          formula: 'c_tip = maxᵢ(tipᵢ) / (Σ tipᵢ + ε) ≥ 0.68,   N_tip ∈ {1, 2},   fsr_max ≥ 0.35',
          desc: '4손가락이 고르게 눌리는 "잡기/들기"(c_tip ≈ 0.25–0.32)와 달리, 1~2개 손끝에 전체 압력의 70% 이상이 집중됩니다.',
        },
        {
          n: 2, title: '정적 조건 확인 (회전 배제)',
          formula: 'Θ∥(1.5 s) < 15°   ∧   ω_rms < 15 °/s',
          desc: '검지·엄지로 누르면서 렌치를 돌리는 "엄지 밀기"(WRENCH)와 구분하기 위해 회전각이 문턱 미만일 때만 누르기로 확정합니다.',
        },
      ],
      refs: [
        { cite: 'Xiao, Z. G., & Menon, C. (2019)', title: 'A Review of Force Myography Research and Development', venue: 'Sensors, 19(20), 4557', note: '손끝 접촉 분포와 전완 압력 조합을 통한 정적 손가락 힘 패턴 분류' },
      ],
    },
    {
      id: 'LIFT',
      ko: '판 들기 · 옮기기',
      en: 'LIFT · Group C (3단계)',
      ready: false,
      badge: '설계 완료 · 3단계 연동 예정',
      badgeCls: '',
      windowTxt: '0.25 s 파지창 + 0.80 s 수직 가속창',
      summary: '4손가락 전체로 판재를 고르게 쥔 뒤 중력 반대(+Z) 방향으로 들어 올려 유지·이동하는 동작입니다. 회전이 아닌 수직 선가속도 펄스와 지속적인 전완 굽힘근/FMG 하중이 핵심입니다.',
      sensors: [
        { ch: 'T',   name: '손끝 FSR 4ch 전체',      role: '필수 · 4손가락 균등 파지(N_tip ≥ 3, c_tip ≤ 0.38)' },
        { ch: 'fmg1',name: '팔뚝 FMG 4ch + EMG 굽힘', role: '필수 · 중력 지지에 따른 전완 하중 유지' },
        { ch: 'imu', name: '손등 IMU 가속도 (중력 제거)', role: '필수 · 들어올림 직후 +Z 선가속도 펄스' },
      ],
      steps: [
        {
          n: 1, title: '중력 벡터 분리 & 수직 선가속도 적분',
          formula: 'ĝ_body = R(t)ᵀ [0, 0, 1]ᵀ,   a_vert(t) = (a_meas(t) − ĝ_body) · ĝ_body\nΔv_z = ∫ a_vert(t) dt > v_th',
          desc: '손이 기울어져 있어도 자세 행렬 R(t)로 중력을 뺀 뒤, 월드 수직 방향 가속도 펄스를 계산해 "잡고 가만히"와 "들어 올림"을 구분합니다.',
        },
        {
          n: 2, title: '균등 4손가락 파지 + 굽힘근 지속 부하',
          formula: 'N_tip ≥ 3   ∧   c_tip ≤ 0.40   ∧   FMG_mean ≥ 0.45   ∧   EMG_flex / (EMG_flex + EMG_ext) > 0.55',
          desc: '무게를 버티는 동안 팔뚝 굽힘근과 FMG가 높게 유지되며, 단축 회전(R_uni·Θ∥)이 작아 렌치와 분리됩니다.',
        },
      ],
      refs: [
        { cite: 'Stiefmeier, T., Roggen, D., Ogris, G., Lukowicz, P., & Tröster, G. (2008)', title: 'Wearable Activity Tracking in Car Manufacturing', venue: 'IEEE Pervasive Computing, 7(2), 42–50', note: '조립 현장에서 IMU 기반 팔 궤적·부품 취급(들기/장착) 분할 및 인식' },
      ],
    },
    {
      id: 'HAMMER',
      ko: '고무망치 두드리기',
      en: 'HAMMER · Group C (3단계)',
      ready: false,
      badge: '현재 렌치 비교 클래스(8번 키)',
      badgeCls: 'warn',
      windowTxt: '0.50 s 충격창 (GAR + 피크 가속도)',
      summary: '팔꿈치 축으로 스윙하다가 타격 순간 매우 큰 충격 선가속도 피크(> 2.0 g)가 발생하는 동작입니다. 현재는 렌치 오탐 방지용 비교 클래스(8번 키)로 학습됩니다.',
      sensors: [
        { ch: 'imu', name: '손등 IMU 6축 (100 Hz, DLPF 44Hz)', role: '필수 · 타격 선가속도 피크 & 낮은 GAR' },
        { ch: 'T',   name: '손끝 FSR / 팔뚝 FMG', role: '필수 · 자루 파워그립 유지 확인' },
      ],
      steps: [
        {
          n: 1, title: '회전 대 가속도 비 (GAR: Gyro-to-Accel Ratio)',
          formula: 'GAR_lin = ω_dom,rms / (a_lin,rms + 0.05)\n망치 타격: a_lin 급증(1.5–4 g) → GAR 급락   vs   렌치: 부드러운 회전 → GAR 높음',
          desc: '자이로 회전 대비 선가속도 충격이 압도적으로 커서 GAR 지표와 최대 선가속도 피크만으로 렌치와 뚜렷이 갈라집니다.',
        },
      ],
      refs: [
        { cite: 'Tao, W., Lai, Z.-H., Leu, M. C., & Yin, Z. (2018)', title: 'Worker Activity Recognition in Smart Manufacturing Using IMU and sEMG Signals with CNN', venue: 'Procedia Manufacturing, 26, 1159–1166', note: '망치질(HN)을 렌치(UW)·드라이버(TS)와 함께 6대 조립 공구 클래스로 정의' },
      ],
    },
    {
      id: 'ARB',
      ko: '통합 중재기 (Arbiter)',
      en: 'ARBITER · 전체 구조',
      ready: false,
      badge: '시스템 아키텍처',
      badgeCls: 'acc',
      windowTxt: '그룹 A(0.25s) · B(1.50s) · C(0.5–1.0s) → 10 Hz 최종 확정',
      summary: '시간 창 길이가 다른 정적 동작(그룹 A), 회전 공구(그룹 B), 이동/충격 공구(그룹 C)를 하나의 거대 모델에 억지로 우겨넣지 않고, 특화 분류기들의 출력을 상위 규칙 중재기가 10 Hz로 통합해 보조자 화면에 1개 동작만 송출합니다.',
      sensors: [
        { ch: 'T', name: '그룹 A (0.25 s)', role: '쉬기 · 정적 잡기 · 받치기 · 나사 누르기 · OK 사인' },
        { ch: 'imu', name: '그룹 B (1.50 s) ★ 연동 중', role: '렌치 돌리기 (4파지) · 드라이버 분리' },
        { ch: 'fmg1', name: '그룹 C (0.5–1.0 s)', role: '판 들기 · 고무망치 · 빈손 이동' },
      ],
      steps: [
        {
          n: 1, title: '우선순위 기반 계층 중재 규칙',
          formula: '1) 명시적 사인(OK 등 L1 확정)  >  2) 동적 공구(그룹 B·C 확정 시 정적 잡기 억제)  >  3) 정적 유지(그룹 A)  >  4) 안전 폴백(끊김 시 회색 X)',
          desc: '렌치를 돌리는 동안에도 손을 쥐고 있으므로 그룹 A(잡기)가 동시에 반응할 수 있습니다. 중재기가 동적 공구 확정 시 정적 잡기를 억제해 보조자 화면 흔들림을 막습니다.',
        },
      ],
      refs: [
        { cite: 'hands Architecture (v3)', title: 'Dual-Window Physics Gate + Random Forest + Asymmetric Schmitt Hysteresis', venue: 'Synchronizing Hands Internal Spec (hands/engine/)', note: '그룹 B 렌치 엔진이 현재 실기기·웹 대시보드·보조자 LCD까지 100% end-to-end 구현됨' },
      ],
    },
  ];

  // ───────── 실시간 녹화 좌표 맵 (3가지 축 보기 + 스탬프 점 + 1.5초 라벨 보호 링) ─────────
  const PLOT_MODES = {
    rot_grip: {
      xLbl: '단축 회전 점수 E_rot × R_uni (1.5 s PCA) →',
      yLbl: '파지 강도 (FSR · FMG · EMG) →',
      xMax: 1.06, yMax: 1.10,
      xVal: (F) => Math.min(1.04, Math.max(0, (F.e_rot || 0) * (0.35 + 0.65 * (F.r_uni || 0)))),
      yVal: (F) => {
        const emg = 0.5 * ((F.emg1_rms || 0) + (F.emg2_rms || 0));
        const fsr = F.fsr_max || 0, fmg = F.fmg_mean || 0;
        return Math.min(1.08, Math.max(0, Math.max(0.45 * emg + 0.35 * fmg + 0.20 * fsr, 0.48 * fsr + 0.36 * fmg)));
      },
      gateBox: { x0: 0.34, y0: 0.22, label: 'WRENCH 물리 영역' },
      fmtX: (v) => v.toFixed(2), fmtY: (v) => v.toFixed(2),
    },
    lever_runi: {
      xLbl: '회전 반경 lever_cm (cm · v3) →',
      yLbl: '단축 회전 집중도 R_uni (PCA) →',
      xMax: 24.0, yMax: 1.05,
      xVal: (F) => Math.min(23.5, Math.max(0, F.lever_cm || 0)),
      yVal: (F) => Math.min(1.02, Math.max(0, F.r_uni || 0)),
      gateBox: { x0: 4.5, y0: 0.60, label: '렌치 공전 (≥4.5cm, R≥0.6)' },
      fmtX: (v) => `${v.toFixed(0)}cm`, fmtY: (v) => v.toFixed(2),
    },
    fsr_fmg: {
      xLbl: '최대 손끝 압력 fsr_max (0.25 s) →',
      yLbl: '팔뚝 FMG 평균 fmg_mean (0.25 s) →',
      xMax: 1.45, yMax: 1.45,
      xVal: (F) => Math.min(1.42, Math.max(0, F.fsr_max || 0)),
      yVal: (F) => Math.min(1.42, Math.max(0, F.fmg_mean || 0)),
      gateBox: null,
      fmtX: (v) => v.toFixed(2), fmtY: (v) => v.toFixed(2),
    },
  };

  function createLabPlotter() {
    const stamped = []; // { label, sub, F, guard }
    const liveTrail = [];
    let lastRecKey = '';
    let recStartMs = 0;
    let lastStampMs = 0;
    let mode = 'rot_grip';

    return {
      setMode(m) { if (PLOT_MODES[m]) mode = m; },
      getMode() { return mode; },
      clear() { stamped.length = 0; liveTrail.length = 0; lastRecKey = ''; },
      count() { return stamped.length; },
      countsByLabel() {
        const c = {};
        for (const p of stamped) { if (!p.guard) c[p.label] = (c[p.label] || 0) + 1; }
        return c;
      },
      feed(state) {
        const inf = state && state.infer;
        const F = inf && inf.features;
        if (!F || state.source === 'idle') return;
        const now = performance.now();
        liveTrail.push({ ...F });
        if (liveTrail.length > 35) liveTrail.shift();

        const rec = state.recording || {};
        if (rec.active && rec.label) {
          const rk = `${rec.label}:${rec.sublabel}:${rec.block_id}`;
          if (rk !== lastRecKey) { lastRecKey = rk; recStartMs = now; }
          if (now - lastStampMs >= 95) {
            lastStampMs = now;
            const inGuard = (now - recStartMs) < 1500; // v3 앞 1.5초 전환 라벨 보호 구간
            stamped.push({ label: rec.label, sub: rec.sublabel || rec.label, F: { ...F }, guard: inGuard });
            if (stamped.length > 1800) stamped.shift();
          }
        } else {
          lastRecKey = '';
        }
      },
      isInGuard(state) {
        const rec = state && state.recording;
        if (!rec || !rec.active || !lastRecKey) return false;
        return (performance.now() - recStartMs) < 1500;
      },
      guardRemainS(state) {
        const rec = state && state.recording;
        if (!rec || !rec.active || !lastRecKey) return 0;
        return Math.max(0, (1500 - (performance.now() - recStartMs)) / 1000);
      },
      draw(cv, state) {
        const V = global.SHViz, SH = global.SH;
        if (!V || !SH) return;
        const g = V.fit(cv); if (!g) return;
        const { ctx, w, h } = g;
        const pm = PLOT_MODES[mode];
        const L = 54, R = 16, T = 16, B = 36;
        const x0 = L, x1 = w - R, y0 = T, y1 = h - B, pw = x1 - x0, ph = y1 - y0;
        const X = (v) => x0 + (Math.max(0, Math.min(pm.xMax, v)) / pm.xMax) * pw;
        const Y = (v) => y1 - (Math.max(0, Math.min(pm.yMax, v)) / pm.yMax) * ph;

        const MONO = '500 10.5px "IBM Plex Mono", ui-monospace, Consolas, monospace';
        const SANS = (sz, wt) => `${wt || 500} ${sz}px "Pretendard Variable", "Malgun Gothic", sans-serif`;

        // 격자
        ctx.font = MONO; ctx.fillStyle = '#7b8391'; ctx.textBaseline = 'middle';
        for (let k = 0; k <= 4; k++) {
          const vx = (pm.xMax * k) / 4, vy = (pm.yMax * k) / 4;
          ctx.strokeStyle = '#eceef2';
          ctx.beginPath(); ctx.moveTo(X(vx) + 0.5, y0); ctx.lineTo(X(vx) + 0.5, y1); ctx.stroke();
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

        // 물리 문턱 기준 영역
        if (pm.gateBox) {
          const gx = X(pm.gateBox.x0), gy = Y(pm.gateBox.y0);
          ctx.fillStyle = 'rgba(37,125,224,.06)';
          ctx.fillRect(gx, y0, x1 - gx, gy - y0);
          ctx.strokeStyle = '#257de0'; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.2;
          ctx.strokeRect(gx + 0.5, y0 + 0.5, x1 - gx - 1, gy - y0 - 1);
          ctx.setLineDash([]);
          ctx.fillStyle = '#1b64be'; ctx.font = SANS(10.5, 700);
          ctx.fillText(pm.gateBox.label, gx + 6, y0 + 13);
        }

        // 기존 모델이 있으면 옅은 배경 분포
        if (mode === 'rot_grip' && state.scatter_points && state.scatter_points.length && stamped.length === 0) {
          for (const p of state.scatter_points) {
            ctx.beginPath(); ctx.arc(X(p.x), Y(p.y), 2.3, 0, Math.PI * 2);
            ctx.fillStyle = SH.CLASS_HEX[p.c] || '#9aa3b2';
            ctx.globalAlpha = 0.22; ctx.fill(); ctx.globalAlpha = 1;
          }
        }

        // 이번에 녹화하며 실제로 찍힌 좌표 점들 + 클래스별 중심 타원
        const byCls = {};
        for (const p of stamped) {
          const px = pm.xVal(p.F), py = pm.yVal(p.F);
          const col = SH.CLASS_HEX[p.label] || '#6b7280';
          if (p.guard) {
            // 앞 1.5초 전환 보호 구간: 속 빈 작은 링으로 구분 표시
            ctx.beginPath(); ctx.arc(X(px), Y(py), 3.2, 0, Math.PI * 2);
            ctx.strokeStyle = col; ctx.globalAlpha = 0.35; ctx.lineWidth = 1.2; ctx.stroke(); ctx.globalAlpha = 1;
          } else {
            ctx.beginPath(); ctx.arc(X(px), Y(py), 3.6, 0, Math.PI * 2);
            ctx.fillStyle = col; ctx.globalAlpha = 0.78; ctx.fill(); ctx.globalAlpha = 1;
            (byCls[p.label] = byCls[p.label] || []).push([px, py]);
          }
        }

        // 5개 이상 모인 녹화 클래스는 실시간 중심 + 1σ 분산 타원 표시
        for (const [cls, arr] of Object.entries(byCls)) {
          if (arr.length < 5) continue;
          let mx = 0, my = 0;
          for (const [ax, ay] of arr) { mx += ax; my += ay; }
          mx /= arr.length; my /= arr.length;
          let vx = 0, vy = 0;
          for (const [ax, ay] of arr) { vx += (ax - mx) ** 2; vy += (ay - my) ** 2; }
          const sx = Math.max(pm.xMax * 0.03, Math.sqrt(vx / arr.length));
          const sy = Math.max(pm.yMax * 0.03, Math.sqrt(vy / arr.length));
          const col = SH.CLASS_HEX[cls] || '#6b7280';
          const cx = X(mx), cy = Y(my);
          ctx.save();
          ctx.beginPath(); ctx.ellipse(cx, cy, (sx / pm.xMax) * pw * 1.4, (sy / pm.yMax) * ph * 1.4, 0, 0, Math.PI * 2);
          ctx.fillStyle = col; ctx.globalAlpha = 0.09; ctx.fill();
          ctx.globalAlpha = 0.75; ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.setLineDash([4, 3]); ctx.stroke();
          ctx.restore();
          const ko = (SH.CLASS_INFO[cls] && SH.CLASS_INFO[cls].ko) || cls;
          const lbl = `${ko} (${arr.length})`;
          ctx.font = SANS(10.5, 700);
          const tw = ctx.measureText(lbl).width;
          ctx.fillStyle = 'rgba(255,255,255,.92)';
          V.rr(ctx, cx - tw / 2 - 4, cy - 18, tw + 8, 16, 5); ctx.fill();
          ctx.fillStyle = col; ctx.textAlign = 'center'; ctx.fillText(lbl, cx, cy - 10); ctx.textAlign = 'left';
        }

        // 실시간 현재 손 위치 궤적 & 커서 (녹화 전 연습할 때도 계속 움직임!)
        if (liveTrail.length > 0 && state.source !== 'idle') {
          for (let i = 1; i < liveTrail.length; i++) {
            const p0 = liveTrail[i - 1], p1 = liveTrail[i];
            ctx.strokeStyle = `rgba(21,23,28,${0.08 + 0.52 * i / liveTrail.length})`;
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(X(pm.xVal(p0)), Y(pm.yVal(p0)));
            ctx.lineTo(X(pm.xVal(p1)), Y(pm.yVal(p1)));
            ctx.stroke();
          }
          const curF = liveTrail[liveTrail.length - 1];
          const cx = pm.xVal(curF), cy = pm.yVal(curF);
          const px = X(cx), py = Y(cy);
          const rec = state.recording || {};
          const curCol = (rec.active && rec.label) ? (SH.CLASS_HEX[rec.label] || '#dc3c3d') : '#15171c';
          ctx.beginPath(); ctx.arc(px, py, 8, 0, Math.PI * 2);
          ctx.fillStyle = curCol; ctx.fill();
          ctx.lineWidth = 2.4; ctx.strokeStyle = '#fff'; ctx.stroke();
          if (rec.active) {
            ctx.beginPath(); ctx.arc(px, py, 13, 0, Math.PI * 2);
            ctx.strokeStyle = '#dc3c3d'; ctx.lineWidth = 1.6; ctx.stroke();
          }
          const tag = rec.active ? `● 녹화 (${pm.fmtX(cx)}, ${pm.fmtY(cy)})` : `현재 (${pm.fmtX(cx)}, ${pm.fmtY(cy)})`;
          ctx.font = SANS(11, 700);
          const tw = ctx.measureText(tag).width;
          const lx = px + 14 + tw > x1 ? px - 14 - tw : px + 14;
          const ly = Math.max(y0 + 14, Math.min(y1 - 14, py));
          ctx.fillStyle = 'rgba(255,255,255,.94)'; V.rr(ctx, lx - 4, ly - 10, tw + 8, 20, 6); ctx.fill();
          ctx.fillStyle = rec.active ? '#a61b1b' : '#15171c'; ctx.fillText(tag, lx, ly);
        } else if (stamped.length === 0) {
          ctx.fillStyle = '#7b8391'; ctx.font = SANS(12, 500); ctx.textAlign = 'center';
          ctx.fillText('숙련자 Pico가 연결되면 내 손의 실시간 좌표가 여기에 찍힙니다', x0 + pw / 2, y0 + ph * 0.48);
          ctx.fillText('녹화 버튼(1–9)을 누른 채 동작하면 라벨별 색깔 점과 클러스터가 실시간 누적됩니다', x0 + pw / 2, y0 + ph * 0.58);
          ctx.textAlign = 'left';
        }
      },
    };
  }

  global.SHLab = { ACTION_BLUEPRINTS, PLOT_MODES, createLabPlotter };
})(window);
