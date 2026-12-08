"use strict";
/*
  Hands_WRENCH 작업대 — 화면 동작
  허브가 보내는 실시간 이벤트(SSE)를 받아 그리고, 버튼은 REST API 로 허브에 부탁한다.
  계산(특징·문턱·RF·안정화)은 전부 Python 엔진이 한다. 여기서는 보여 주기만 한다.

  1. 작은 도구            5. 지금 판단 · 채점
  2. 이름표 (한글)         6. 센서 신호 그래프
  3. 실시간 이벤트         7. 판단 근거 (물리 문턱)
  4. 위쪽 상태 · 보조자 화면  8. 탭: 시뮬 · 보정 · 녹화 · 학습 · 파일 · 설정 · 보조자 Pico
*/

// ───────────────────────── 1. 작은 도구 ─────────────────────────

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) {
    if (c === null || c === undefined || c === false) continue;
    e.append(c instanceof Node ? c : String(c));
  }
  return e;
}

const isNum = (v) => v !== null && v !== undefined && !Number.isNaN(+v);
const num = (v, d = 2) => (isNum(v) ? (+v).toFixed(d) : "–");
const pct = (v, d = 0) => (isNum(v) ? `${(+v * 100).toFixed(d)}%` : "–");
const median = (a) => {
  if (!a.length) return null;
  const s = [...a].sort((x, y) => x - y);
  return s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2;
};

async function api(path, body) {
  try {
    const opt = body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    };
    const res = await fetch(path, opt);
    const isJson = (res.headers.get("content-type") || "").includes("json");
    const data = isJson ? await res.json() : await res.text();
    if (data && data.ok === false) toast(data.error || "실패했습니다", true);
    return data;
  } catch (e) {
    toast(`허브에 연결할 수 없습니다 (${e.message})`, true);
    return { ok: false, error: String(e) };
  }
}

function toast(msg, err = false) {
  const t = h("div", { class: "toast" + (err ? " err" : "") }, msg);
  $("#toasts").append(t);
  setTimeout(() => t.remove(), err ? 6000 : 3500);
}

function tag(kind, icon, text) {
  return h("span", { class: `tag ${kind}` }, h("span", { class: "ic" }, icon), text);
}
const passTag = (ok, yes = "통과", no = "아님") => (ok ? tag("good", "✓", yes) : tag("bad", "✕", no));

// ───────────────────────── 2. 이름표 (한글) ─────────────────────────

const CLASS_KO = {
  IDLE: "쉬기", WRENCH: "렌치", GRIP_STILL: "쥐고 가만히", WAVE_EMPTY: "빈손 흔들기", OTHER_TOOL: "다른 공구",
};

const FEAT_KO = {
  fsr_max: "가장 센 손끝 (0~1)", n_tip: "눌린 손끝 수", fmg_mean: "팔뚝 압력 평균 (0~1)",
  emg1_rms: "근전도 1 (0~1)", emg2_rms: "근전도 2 (0~1)", theta_deg: "1.5초 동안 돈 각 (°)",
  theta_grip: "쥔 채로 돈 각 (°)", r_uni: "한 축으로 도는 정도 (0~1)", gyro_dom_rms: "주축 회전 세기 (°/s)",
  zc_omega: "방향 전환 (회)", e_rot: "회전 에너지", lever_cm: "회전 반경 (cm)", lever_fit: "반경 일치도 (0~1)",
  lin_acc_rms: "중력 뺀 가속 (g)", acc_dyn_rms: "가속 변화 (g, v2)", grip_frac: "쥐고 있던 시간 비율",
};

const featKo = (k) => FEAT_KO[k] || S.featLabels[k] || k;

const CFG_KO = {
  gate: {
    enabled: "물리 문턱 사용",
    min_fsr_max: "쥠 · 가장 센 손끝 ≥",
    min_fmg_mean: "쥠 · 팔뚝 압력 평균 ≥",
    min_emg_rms: "쥠 · 근전도 ≥",
    min_theta_deg: "돌림 · 1.5초 회전각 ≥ (°)",
    min_uniaxiality: "돌림 · 한 축 정도 ≥",
    min_gyro_dom_rms_dps: "돌림 · 주축 회전 세기 ≥ (°/s)",
    min_theta_grip_deg: "v3 · 쥔 채로 돈 각 ≥ (°, 0=끔)",
    min_reversals: "v3 · 방향 전환 ≥ (회, 0=끔)",
    min_lever_cm: "v3 · 회전 반경 ≥ (cm, 0=끔)",
    lever_trust_fit: "v3 · 반경을 믿는 일치도 ≥",
  },
  hysteresis: {
    ema_alpha: "확률 부드럽게 · 새 값 비중",
    enter_prob: "켜기 · 확률 ≥",
    enter_frames: "켜기 · 연속 (×0.1초)",
    exit_prob: "끄기 · 확률 <",
    exit_frames: "끄기 · 연속 (×0.1초)",
    fast_release_frames: "손을 놓으면 빨리 끄기 (×0.1초)",
  },
};
const CFG_INT = new Set(["enter_frames", "exit_frames", "fast_release_frames", "min_reversals"]);

// 시뮬 동작 묶음: 렌치(켜져야 함) / 헷갈리는 동작(켜지면 안 됨) / 일상
const CONFUSERS = ["screwdriver", "bottle_cap", "door_knob", "page_flip", "pick_place", "hammer", "wave_hello"];

// ───────────────────────── 상태 ─────────────────────────

const S = {
  connected: false,
  status: null,      // 허브 상태 (1초마다)
  frame: null,       // 마지막 판단 (0.1초마다)
  cfg: null,         // 문턱·안정화 값
  actions: [],       // 시뮬 동작 목록
  labels: [],        // 녹화 라벨 (숫자 키)
  featLabels: {},    // 특징 이름 → 한글 (config.FEATURE_LABELS)
  files: null,
  paused: false,
};

// ───────────────────────── 3. 실시간 이벤트 ─────────────────────────

function connect() {
  const es = new EventSource("/api/events");
  es.onopen = () => {
    const first = !S.connected;
    S.connected = true;
    if (first) { loadConfig(); loadFiles(); }
    renderPills();
  };
  es.onerror = () => {
    S.connected = false;
    renderPills();
    drawScreen("stale");
  };
  const on = (name, fn) => es.addEventListener(name, (e) => fn(JSON.parse(e.data)));
  on("status", onStatus);
  on("frame", onFrame);
  on("sig", onSig);
  on("calib", onCalib);
  on("train", onTrain);
  on("files", () => loadFiles());
  on("toast", (d) => toast(d.msg));
}

async function loadConfig() {
  const c = await api("/api/config");
  if (c && c.values) { S.cfg = c; renderConfig(); renderProbRule(); }
}

async function loadFiles() {
  const f = await api("/api/files");
  if (f && f.sessions) { S.files = f; renderFiles(); renderTrainSessions(); }
}

// ───────────────────────── 4. 위쪽 상태 · 보조자 화면 ─────────────────────────

function onStatus(st) {
  const prev = S.status;
  S.status = st;
  if (S.cfg && st.preset !== S.cfg.preset) loadConfig();
  if (prev && prev.source && st.source.kind !== prev.source.kind) tallyReset();
  renderPills();
  renderSourceSeg();
  renderNotice();
  renderSim();
  renderRecStatus();
  renderDisplayInfo();
  renderTrainProgress(st.training);
  $("#cal-active").textContent = st.calib || "없음 (기본값 — 먼저 보정하세요)";
  $$("#preset-seg button").forEach((b) => b.classList.toggle("on", b.dataset.preset === st.preset));
  $("#preset-summary").textContent = st.preset_summary || "";
  if (st.stale || st.source.kind === "none") drawScreen("stale");
}

function pill(kind, text, title) {
  return h("span", { class: `pill ${kind}`, title }, h("span", { class: "dot" }), text);
}

function renderPills() {
  const box = $("#pills");
  box.replaceChildren();
  if (!S.connected) { box.append(pill("bad", "허브 연결 끊김 — 허브를 켜세요")); return; }
  const st = S.status;
  if (!st) return;
  const src = st.source || { kind: "none" };
  if (src.kind === "none") box.append(pill("warn", "입력 꺼짐"));
  else if (st.stale) {
    box.append(pill("bad", src.kind === "live" ? "숙련자 Pico 기다리는 중 (UDP 6100)" : "센서 신호 없음"));
  } else {
    const what = { sim: `시뮬 사람 ${src.seed}`, live: `실기기 ${src.sender || ""}`, replay: `녹화 재생 ${src.file || ""}` }[src.kind] || src.kind;
    box.append(pill("good", `${what} · ${num(st.rate_hz, 0)} Hz`));
    if (!st.ready) box.append(pill("warn", `창 채우는 중 ${pct(st.fill)}`, "끊긴 뒤 1.5초 창을 다시 채우는 동안은 판단하지 않습니다"));
  }
  box.append(pill("", `프리셋 ${st.preset}`, st.preset_summary));
  box.append(st.calib ? pill("good", `보정 ${st.calib}`) : pill("warn", "보정 안 함"));
  box.append(st.physics_only ? pill("warn", "모델 없음 · 물리 문턱만") : pill("good", `모델 ${st.model}`));
  const d = st.display || {};
  if (d.error) box.append(pill("bad", d.error.startsWith("UDP 꺼짐") ? d.error : "보조자 포트 사용 중", d.error));
  else if (d.addr) box.append(pill("good", `보조자 화면 연결${isNum(d.rtt_ms) ? ` · ${num(d.rtt_ms, 0)} ms` : ""}`));
  else box.append(pill("", "보조자 화면 대기"));
  if (st.recording) box.append(pill("bad", `녹화 중 ${num(st.recording.seconds, 0)}초`));
  if (st.training && st.training.running) box.append(pill("warn", `학습 중 ${pct(st.training.progress)}`));
}

function renderSourceSeg() {
  const kind = S.status ? S.status.source.kind : "none";
  $$(".topbar [data-source]").forEach((b) => b.classList.toggle("on", b.dataset.source === kind));
}

function renderNotice() {
  const n = $("#notice");
  const msg = S.status && S.status.notice;
  n.hidden = !msg;
  n.textContent = msg || "";
}

// 보조자 Pico (GC9A01 240×240) 가 그리는 그림과 같은 모양 — pico/wrench_receiver.py 의 draw_* 와 좌표가 같다
const PICO = { gray: "rgb(95,105,120)", dark: "rgb(45,52,64)", green: "rgb(20,184,166)", blue: "rgb(56,152,255)", silver: "rgb(215,222,232)" };
const SCREENS = {
  idle: `
    <circle cx="120" cy="120" r="112" fill="none" stroke="${PICO.gray}" stroke-width="12"/>
    <circle cx="120" cy="120" r="31" fill="none" stroke="${PICO.dark}" stroke-width="6"/>
    <circle cx="120" cy="120" r="12" fill="${PICO.gray}"/>`,
  wrench: `
    <circle cx="120" cy="120" r="112" fill="none" stroke="${PICO.green}" stroke-width="12"/>
    <path d="M61.8 85 A58 58 0 0 1 162.2 85" fill="none" stroke="${PICO.blue}" stroke-width="10" stroke-linecap="round"/>
    <path d="M156 78 L168 92 L174 76" fill="none" stroke="${PICO.blue}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
    <line x1="106" y1="118" x2="162" y2="174" stroke="${PICO.silver}" stroke-width="22" stroke-linecap="round"/>
    <circle cx="162" cy="174" r="13" fill="#fff"/><circle cx="162" cy="174" r="5" fill="#000"/>
    <circle cx="100" cy="112" r="26" fill="${PICO.silver}"/><circle cx="100" cy="112" r="14" fill="${PICO.dark}"/>
    <circle cx="100" cy="112" r="7" fill="#000"/>`,
  stale: `
    <circle cx="120" cy="120" r="112" fill="none" stroke="${PICO.dark}" stroke-width="12"/>
    <line x1="96" y1="96" x2="144" y2="144" stroke="${PICO.gray}" stroke-width="14" stroke-linecap="round"/>
    <line x1="144" y1="96" x2="96" y2="144" stroke="${PICO.gray}" stroke-width="14" stroke-linecap="round"/>`,
};
const SCREEN_CAP = { idle: "아이콘 꺼짐 (대기)", wrench: "렌치 아이콘 켜짐", stale: "연결 끊김 (회색)" };
let screenNow = "";

function drawScreen(kind) {
  if (kind === screenNow) return;
  screenNow = kind;
  $("#screen").innerHTML = SCREENS[kind];
  const linked = S.status && S.status.display && S.status.display.addr;
  $("#screen-cap").textContent = `보조자 화면: ${SCREEN_CAP[kind]}${linked ? "" : " · 미리보기"}`;
}

// ───────────────────────── 5. 지금 판단 · 채점 ─────────────────────────

function onFrame(fr) {
  S.frame = fr;
  if (!S.status || !S.status.stale) drawScreen(fr.state ? "wrench" : "idle");

  $("#prob-val").textContent = pct(fr.ps);
  $("#prob-raw").textContent = pct(fr.p);
  $("#prob-fill").style.width = `${Math.max(0, Math.min(1, fr.ps)) * 100}%`;

  const gl = $("#gate-line");
  gl.replaceChildren(fr.gate ? tag("good", "✓", fr.reason_ko) : tag("bad", "✕", `거절 — ${fr.reason_ko}`));

  const tl = $("#top-line");
  const probs = fr.probs || {};
  if (fr.top === "GATE_REJECT") tl.textContent = "문턱에서 거절 → RF 는 보지 않음 (확률 0)";
  else if (fr.top === "GATE_PASS") tl.textContent = "모델 없음 → 문턱만 통과하면 렌치 (확률 1)";
  else if (!Object.keys(probs).length) tl.textContent = "–";
  else {
    const top = Object.entries(probs).sort((a, b) => b[1] - a[1]).slice(0, 3)
      .map(([k, v]) => `${CLASS_KO[k] || k} ${pct(v)}`);
    tl.textContent = top.join(" · ");
  }

  const tr = $("#truth-line");
  if (fr.truth) {
    tr.replaceChildren(h("b", {}, fr.truth.ko), " ",
      fr.truth.wrench ? tag("wrench", "●", "렌치 맞음") : tag("", "○", "렌치 아님"));
  } else tr.textContent = "알 수 없음 (실기기)";

  const n = fr.net || {};
  $("#net-line").textContent = `빠진 패킷 ${n.missing || 0} · 메움 ${n.filled || 0} · 창 비움 ${n.resets || 0}번`;

  if (!S.paused) Charts.pushFrame(fr);
  tallyFrame(fr);
  renderChecks(fr);
}

function renderProbRule() {
  if (!S.cfg) return;
  const hy = S.cfg.values.hysteresis;
  $("#mark-enter").style.left = `${hy.enter_prob * 100}%`;
  $("#mark-exit").style.left = `${hy.exit_prob * 100}%`;
  $("#prob-rule").textContent =
    `켜기: ${hy.enter_prob} 이상 ${hy.enter_frames}번 연속 (${(hy.enter_frames / 10).toFixed(1)}초) · ` +
    `끄기: ${hy.exit_prob} 미만 ${hy.exit_frames}번 연속 · 굵은 눈금 = 켜기, 옅은 눈금 = 끄기`;
}

// 채점: 시뮬은 정답(지금 실제로 렌치를 돌리나)을 알기 때문에 실시간으로 센다. 엄밀한 비교는 sim/check.py.
const T = {};
function tallyReset() {
  Object.assign(T, { t0: null, t: null, frames: 0, right: 0, bouts: 0, hit: 0, lat: [], fa: 0,
    inBout: false, boutT: 0, boutHit: false, prevOn: false });
  renderTally();
}

function tallyFrame(fr) {
  if (!fr.truth) return;
  const t = fr.t / 1000;
  const w = !!fr.truth.wrench;
  const on = fr.state === 1;
  if (T.t0 === null) T.t0 = t;
  T.t = t;
  T.frames += 1;
  if (w === on) T.right += 1;
  if (w && !T.inBout) { T.inBout = true; T.boutT = t; T.boutHit = false; T.bouts += 1; }
  if (T.inBout && on && !T.boutHit) { T.boutHit = true; T.hit += 1; T.lat.push(t - T.boutT); }
  if (!w) T.inBout = false;
  if (on && !T.prevOn && !w) T.fa += 1;      // 렌치가 아닌데 새로 켜짐 = 오탐 한 번
  T.prevOn = on;
  if (T.frames % 5 === 0) renderTally();
}

function renderTally() {
  const body = $("#tally-body");
  if (!T.frames) {
    body.replaceChildren(h("span", { class: "muted" }, "시뮬레이터 입력일 때 렌치 감지·오탐을 실시간으로 셉니다."));
    return;
  }
  const min = Math.max((T.t - T.t0) / 60, 1e-6);
  const lat = median(T.lat);
  const stat = (k, v, small) => h("div", { class: "stat" }, h("div", { class: "k" }, k), h("div", { class: "v" }, v, small ? h("small", {}, ` ${small}`) : null));
  body.replaceChildren(
    stat("렌치 감지", `${T.hit}/${T.bouts}`, T.bouts ? pct(T.hit / T.bouts) : ""),
    stat("켜지기까지 (중앙)", lat === null ? "–" : `${lat.toFixed(2)}초`, lat === null ? "" : `화면 ${(lat + 0.17).toFixed(2)}초`),
    stat("잘못 켜짐", `${T.fa}번`, `10분당 ${(T.fa / min * 10).toFixed(1)}`),
    stat("0.1초마다 맞춘 비율", pct(T.right / T.frames), `${min.toFixed(1)}분`),
  );
}

// ───────────────────────── 6. 센서 신호 그래프 ─────────────────────────

const WINDOW_MS = 8000;
const COLOR = { s1: "#257de0", s2: "#f47230", s3: "#00b894", s4: "#f2a600", grid: "#e7e7e7", axis: "#c2c2c2", ink2: "#666666", raw: "#9c9c9c", on: "#14b8a6", truth: "#4b4b4b" };

class Strip {
  constructor(o) {
    Object.assign(this, { min: 0, max: 1, sym: false, symMin: 50, digits: 2, unit: "" }, o);
    this.data = [];
    this.vals = [];
    const legend = h("div", { class: "strip-legend" });
    this.timeEl = h("span", { class: "muted" });
    legend.append(h("div", { class: "t" }, o.title, " ", h("span", { class: "muted" }, o.unit ? `${o.unit} ` : ""), this.timeEl));
    for (const s of o.series) {
      const v = h("span", {}, "–");
      this.vals.push(v);
      legend.append(h("div", { class: "it" }, h("span", { class: "sw" + (s.box ? " box" : ""), style: `background:${s.color}` }), h("span", { class: "n" }, s.name), v));
    }
    this.canvas = h("canvas");
    this.root = h("div", { class: "strip" + (o.tall ? " tall" : "") }, legend, this.canvas);
    this.canvas.addEventListener("mousemove", (e) => {
      const r = this.canvas.getBoundingClientRect();
      Charts.hover = (e.clientX - r.left) / r.width;
      Charts.dirty = true;
    });
    this.canvas.addEventListener("mouseleave", () => { Charts.hover = null; Charts.dirty = true; });
  }

  push(t, v) {
    this.data.push({ t, v });
    while (this.data.length && this.data[0].t < t - WINDOW_MS - 2000) this.data.shift();
  }

  nearest(t) {
    let best = null;
    for (const d of this.data) if (best === null || Math.abs(d.t - t) < Math.abs(best.t - t)) best = d;
    return best && Math.abs(best.t - t) < 300 ? best : null;
  }

  setup() {
    const c = this.canvas;
    const dpr = window.devicePixelRatio || 1;
    const W = c.clientWidth, H = c.clientHeight;
    if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) {
      c.width = Math.round(W * dpr);
      c.height = Math.round(H * dpr);
    }
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    return { g, W, H };
  }

  range() {
    if (!this.sym) return [this.min, this.max];
    let m = this.symMin;
    for (const d of this.data) for (const v of d.v) m = Math.max(m, Math.abs(v));
    m = Math.ceil(m / 50) * 50;
    return [-m, m];
  }

  draw(now, hoverT) {
    const { g, W, H } = this.setup();
    const X = (t) => ((t - (now - WINDOW_MS)) / WINDOW_MS) * W;
    const [lo, hi] = this.range();
    const top = this.top || 3, bot = H - 3;
    const Y = (v) => top + (1 - (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (bot - top);
    this.gridAndLabels(g, W, X, Y, lo, hi, now);
    this.plot(g, X, Y);
    this.hover(g, W, H, X, hoverT, now);
  }

  gridAndLabels(g, W, X, Y, lo, hi, now) {
    g.lineWidth = 1;
    g.strokeStyle = COLOR.grid;
    for (let s = 2000; s < WINDOW_MS; s += 2000) {      // 2초마다 세로 눈금
      const x = Math.round(X(now - s)) + 0.5;
      g.beginPath(); g.moveTo(x, Y(hi)); g.lineTo(x, Y(lo)); g.stroke();
    }
    const lines = this.sym ? [lo, 0, hi] : [lo, (lo + hi) / 2, hi];
    for (const v of lines) {
      g.strokeStyle = v === 0 || v === lo ? COLOR.axis : COLOR.grid;
      const y = Math.round(Y(v)) + 0.5;
      g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke();
    }
    g.fillStyle = COLOR.ink2;
    g.font = "10px system-ui, sans-serif";
    g.textBaseline = "top";
    g.fillText(this.sym ? `+${hi}` : String(hi), 3, Y(hi) + 1);
    g.textBaseline = "bottom";
    g.fillText(this.sym ? `−${hi}` : String(lo), 3, Y(lo) - 1);
  }

  plot(g, X, Y) {
    this.series.forEach((s, k) => {
      g.beginPath();
      let first = true;
      for (const d of this.data) {
        const x = X(d.t), y = Y(d.v[k]);
        if (first) { g.moveTo(x, y); first = false; } else g.lineTo(x, y);
      }
      g.strokeStyle = s.color;
      g.lineWidth = s.width || 1.6;
      g.lineJoin = "round";
      g.stroke();
    });
  }

  hover(g, W, H, X, hoverT, now) {
    const d = hoverT === null ? this.data[this.data.length - 1] : this.nearest(hoverT);
    this.timeEl.textContent = hoverT === null ? "· 지금" : `· ${((hoverT - now) / 1000).toFixed(1)}초`;
    this.series.forEach((s, k) => { this.vals[k].textContent = d ? this.fmt(d.v[k], s) : "–"; });
    if (hoverT === null) return;
    const x = Math.round(X(hoverT)) + 0.5;
    g.strokeStyle = "#191919";
    g.lineWidth = 1;
    g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke();
  }

  fmt(v, s) { return s.fmt ? s.fmt(v) : num(v, this.digits); }
}

// 렌치 판단 줄: 위 두 줄 = 실제 렌치(시뮬 정답) · 아이콘 켜짐, 아래 = 확률과 켜기/끄기 기준
class ProbStrip extends Strip {
  constructor() {
    super({
      title: "렌치 판단", tall: true, top: 26,
      series: [
        { name: "확률 (부드럽게)", color: COLOR.s1, width: 2, fmt: (v) => pct(v) },
        { name: "RF 원값", color: COLOR.raw, width: 1, fmt: (v) => pct(v) },
        { name: "아이콘 켜짐", color: COLOR.on, box: true, fmt: (v) => (v ? "켜짐" : "꺼짐") },
        { name: "실제 렌치 (시뮬)", color: COLOR.truth, box: true, fmt: (v) => (v === null ? "모름" : v ? "렌치" : "아님") },
      ],
    });
  }

  plot(g, X, Y) {
    const bands = [{ k: 3, y: 2, color: COLOR.truth }, { k: 2, y: 13, color: COLOR.on }];
    for (const b of bands) {
      g.fillStyle = b.color;
      for (let i = 0; i < this.data.length; i += 1) {
        const d = this.data[i];
        if (!d.v[b.k]) continue;
        const t1 = i + 1 < this.data.length ? this.data[i + 1].t : d.t + 100;
        g.fillRect(X(d.t), b.y, Math.max(1, X(t1) - X(d.t)), 8);
      }
    }
    if (S.cfg) {                                           // 켜기·끄기 기준선
      const hy = S.cfg.values.hysteresis;
      g.setLineDash([4, 4]);
      for (const [v, c] of [[hy.enter_prob, "#191919"], [hy.exit_prob, COLOR.ink2]]) {
        g.strokeStyle = c; g.lineWidth = 1;
        const y = Math.round(Y(v)) + 0.5;
        g.beginPath(); g.moveTo(0, y); g.lineTo(this.canvas.clientWidth, y); g.stroke();
      }
      g.setLineDash([]);
    }
    const lines = this.series.slice(0, 2);
    lines.forEach((s, k) => {
      g.beginPath();
      let first = true;
      for (const d of this.data) {
        const x = X(d.t), y = Y(d.v[k]);
        if (first) { g.moveTo(x, y); first = false; } else g.lineTo(x, y);
      }
      g.strokeStyle = s.color; g.lineWidth = s.width; g.stroke();
    });
  }
}

const FINGERS = ["엄지", "검지", "중지", "4번"];   // 4번 = 새끼(코드 기본 TIMP) 또는 약지: 배선 확정 후 바꾼다
const Charts = {
  hover: null, dirty: false, now: 0,
  strips: {},
  init() {
    const four = (names) => names.map((n, i) => ({ name: n, color: [COLOR.s1, COLOR.s2, COLOR.s3, COLOR.s4][i] }));
    this.strips = {
      prob: new ProbStrip(),
      tip: new Strip({ title: "손끝 압력", unit: "(0~1)", series: four(FINGERS) }),
      fmg: new Strip({ title: "팔뚝 압력 FMG", unit: "(0~1)", series: four(["FMG 1", "FMG 2", "FMG 3", "FMG 4"]) }),
      emg: new Strip({ title: "근전도 EMG", unit: "(0~1)", series: four(["EMG 1", "EMG 2"]) }),
      gyro: new Strip({ title: "손등 자이로", unit: "°/s", sym: true, digits: 0, series: four(["x", "y", "z"]) }),
    };
    $("#strips").replaceChildren(...Object.values(this.strips).map((s) => s.root));
    const loop = () => {
      if (this.dirty) { this.dirty = false; this.draw(); }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
    window.addEventListener("resize", () => { this.dirty = true; });
  },
  pushSig(d) {
    this.now = Math.max(this.now, d.t);
    this.strips.tip.push(d.t, d.tip);
    this.strips.fmg.push(d.t, d.fmg);
    this.strips.emg.push(d.t, d.emg);
    this.strips.gyro.push(d.t, d.gyro);
    this.dirty = true;
  },
  pushFrame(fr) {
    this.now = Math.max(this.now, fr.t);
    this.strips.prob.push(fr.t, [fr.ps, fr.p, fr.state, fr.truth ? fr.truth.wrench : null]);
    this.dirty = true;
  },
  draw() {
    const hoverT = this.hover === null ? null : this.now - WINDOW_MS + this.hover * WINDOW_MS;
    for (const s of Object.values(this.strips)) s.draw(this.now, hoverT);
  },
};

function onSig(d) {
  if (!S.paused) Charts.pushSig(d);
}

// ───────────────────────── 7. 판단 근거 (물리 문턱) ─────────────────────────
// engine/gate.py 와 같은 순서·같은 비교. 기준값은 지금 설정(/api/config)에서 온다.

function renderChecks(fr) {
  const tb = $("#checks");
  if (!S.cfg) return;
  const g = S.cfg.values.gate;
  const f = fr.f || {};
  const rows = [];
  const row = (name, val, thr, ok, d, unit = "", cls = "") =>
    h("tr", { class: cls }, h("td", {}, name), h("td", { class: "num" }, isNum(val) ? `${num(val, d)}${unit}` : "–"),
      h("td", { class: "num" }, thr), h("td", {}, ok));
  const head = (title, note, ok) => h("tr", { class: "group" }, h("td", { colspan: 3 }, title, " ", h("span", { class: "muted small" }, note)), h("td", {}, ok));

  if (!g.enabled) {
    tb.replaceChildren(h("tr", {}, h("td", { colspan: 4 }, "물리 문턱이 꺼져 있습니다 (설정 탭). RF 확률만 씁니다.")));
    return;
  }
  // 쥐었나: 셋 중 하나
  const emg = Math.max(f.emg1_rms || 0, f.emg2_rms || 0);
  const grip = [
    ["가장 센 손끝", f.fsr_max, g.min_fsr_max, 2],
    ["팔뚝 압력 평균", f.fmg_mean, g.min_fmg_mean, 2],
    ["근전도 (큰 쪽)", emg, g.min_emg_rms, 2],
  ];
  const gripOk = grip.some(([, v, t]) => v >= t);
  rows.push(head("① 쥐었나", "셋 중 하나만 넘으면 됨", passTag(gripOk, "쥠", "안 쥠")));
  for (const [n, v, t, d] of grip) rows.push(row(n, v, `≥ ${t}`, passTag(v >= t, "넘음", "못 넘음"), d));

  // 돌렸나: 셋 다
  const mot = [
    ["1.5초 동안 돈 각", f.theta_deg, g.min_theta_deg, 0, "°"],
    ["한 축으로 도는 정도", f.r_uni, g.min_uniaxiality, 2, ""],
    ["주축 회전 세기", f.gyro_dom_rms, g.min_gyro_dom_rms_dps, 0, " °/s"],
  ];
  const motOk = mot.every(([, v, t]) => v >= t);
  rows.push(head("② 돌렸나", "셋 다 넘어야 함", passTag(motOk, "돌림", "안 돌림")));
  for (const [n, v, t, d, u] of mot) rows.push(row(n, v, `≥ ${t}${u}`, passTag(v >= t, "넘음", "못 넘음"), d, u));

  // v3: 쥔 채로 · 왕복 · 회전 반경
  rows.push(head("③ 렌치다운가 (v3)", "①② 를 통과했을 때만 봄", ""));
  const off = (n, why) => h("tr", { class: "off" }, h("td", {}, n), h("td", { colspan: 2 }, why), h("td", {}, "–"));
  if (g.min_theta_grip_deg > 0 && isNum(f.theta_grip)) {
    rows.push(row("쥔 채로 돈 각", f.theta_grip, `≥ ${g.min_theta_grip_deg}°`, passTag(f.theta_grip >= g.min_theta_grip_deg, "넘음", "못 넘음"), 0, "°"));
  } else rows.push(off("쥔 채로 돈 각", g.min_theta_grip_deg > 0 ? "이 프리셋엔 특징이 없음" : "꺼짐"));
  if (g.min_reversals > 0) {
    rows.push(row("방향 전환 (왕복·되돌아오기)", f.zc_omega, `≥ ${g.min_reversals}회`, passTag(f.zc_omega >= g.min_reversals, "있음", "한 번 휙"), 0, "회"));
  } else rows.push(off("방향 전환", "꺼짐"));
  if (g.min_lever_cm > 0 && isNum(f.lever_cm)) {
    const trusted = f.lever_fit >= g.lever_trust_fit;
    const ok = !trusted || f.lever_cm <= 0 || f.lever_cm >= g.min_lever_cm;
    const res = !trusted ? tag("warn", "–", `보류 (일치도 ${num(f.lever_fit)} < ${g.lever_trust_fit})`)
      : passTag(ok, "축을 돌림", "제자리 비틀기");
    rows.push(row("회전 반경 (볼트 축까지)", f.lever_cm, `≥ ${g.min_lever_cm} cm`, res, 1, " cm"));
  } else rows.push(off("회전 반경", g.min_lever_cm > 0 ? "이 프리셋엔 특징이 없음" : "꺼짐"));

  rows.push(h("tr", { class: "group" }, h("td", { colspan: 3 }, "결론"),
    h("td", {}, fr.gate ? tag("good", "✓", "RF 확률 사용") : tag("bad", "✕", fr.reason_ko))));
  tb.replaceChildren(...rows);

  const ft = $("#feats");
  ft.replaceChildren(...Object.entries(f).map(([k, v]) => h("tr", {}, h("td", {}, featKo(k)), h("td", {}, k), h("td", {}, num(v, 3)))));
}

// ───────────────────────── 8. 탭 ─────────────────────────

function showTab(name) {
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".panel").forEach((p) => p.classList.toggle("active", p.dataset.panel === name));
}

// ── 시뮬 ──

function buildSimActions() {
  const box = $("#sim-actions");
  const groups = [
    { title: "렌치", note: "아이콘이 켜져야 함", pick: (a) => a.wrench },
    { title: "헷갈리는 동작", note: "켜지면 안 됨", pick: (a) => !a.wrench && CONFUSERS.includes(a.key) },
    { title: "일상 동작", note: "켜지면 안 됨", pick: (a) => !a.wrench && !CONFUSERS.includes(a.key) },
  ];
  box.replaceChildren(...groups.map((gr) => h("div", { class: "act-group" },
    h("h4", {}, gr.title, " ", h("span", { class: "muted" }, gr.note)),
    h("div", { class: "act-grid" }, S.actions.filter(gr.pick).map((a) => h("button", {
      type: "button", class: a.wrench ? "wrench" : "", "data-action": a.key,
      "aria-label": a.trained ? a.ko : `${a.ko} (학습에 없는 동작)`,
      title: a.trained ? "학습 녹화에 들어 있는 동작" : "학습 녹화에 없는 동작 (처음 보는 동작에 얼마나 버티나)",
      onclick: () => simAction(a.key),
    }, a.ko, a.trained ? null : h("span", { class: "new" }, "처음"))))),
  ));
}

async function simAction(key) {
  const r = await api("/api/sim/action", { action: key, dur: +$("#sim-dur").value, now: true });
  if (r.ok) toast(`${(S.actions.find((a) => a.key === key) || {}).ko || key} 시작`);
}

function renderSim() {
  const st = S.status;
  const src = (st && st.source) || {};
  const isSim = src.kind === "sim";
  $("#sim-off").hidden = isSim;
  $$('[data-panel="sim"] button, [data-panel="sim"] input, [data-panel="sim"] select').forEach((e) => {
    if (e.id !== "sim-seed" && e.id !== "sim-person-btn") e.disabled = !isSim;
  });
  if (!isSim) return;
  const calib = { cal_rest: "보정: 힘 빼기", cal_grip: "보정: 꽉 쥐기" }[src.tag];
  $("#sim-action").textContent = calib || src.action_ko || "–";
  $("#sim-left").textContent = isNum(src.seg_left_s) ? `${num(src.seg_left_s, 0)}초 남음` : "";
  const ko = (k) => (S.actions.find((a) => a.key === k) || {}).ko || (k === "calib_grip" ? "보정: 꽉 쥐기" : k);
  $("#sim-queue").textContent = src.queue && src.queue.length ? `다음: ${src.queue.map(ko).join(" → ")}`
    : src.auto ? "다음: 자동 (조립 순서)" : "다음: 쉬기 (자동 꺼짐)";
  const auto = $("#sim-auto");
  if (document.activeElement !== auto) auto.checked = !!src.auto;
  $$("#sim-net button").forEach((b) => b.classList.toggle("on", b.dataset.net === src.network));
  const seed = $("#sim-seed");
  if (document.activeElement !== seed && !seed.dataset.touched) seed.value = src.seed;
  $$("#sim-actions button").forEach((b) => b.classList.toggle("current", b.dataset.action === src.action && !calib));
}

// ── 보정 ──

function onCalib(c) {
  const box = $("#cal-stage");
  box.hidden = false;
  box.classList.toggle("done", c.phase === "done");
  box.classList.toggle("error", c.phase === "error");
  const say = { wait: "곧 시작", rest: "① 힘 빼기", grip: "② 꽉 쥐기", done: "✓ 보정 완료", error: "✕ 다시 해 주세요" }[c.phase] || c.phase;
  $("#cal-msg").textContent = c.msg ? `${say} — ${c.msg}` : say;
  if (isNum(c.progress)) $("#cal-bar").style.width = `${c.progress * 100}%`;
  if (c.phase === "done" && c.profile) {
    $("#cal-active").textContent = c.name || "";
    const p = c.profile;
    const pre = $("#cal-profile");
    pre.hidden = false;
    const line = (k) => (p[k] ? `${k.padEnd(10)} ${JSON.stringify(p[k])}` : null);
    pre.textContent = ["tip_rest", "tip_grip", "fmg_rest", "fmg_grip", "emg_rest", "emg_grip", "gyro_bias"].map(line).filter(Boolean).join("\n");
    tallyReset();
  }
  if (c.phase !== "done" && c.phase !== "error") showTab("calib");
}

// ── 녹화 ──

function buildRecLabels() {
  const box = $("#rec-labels");
  const btns = S.labels.map((l) => h("button", {
    type: "button", "data-key": l.key, onclick: () => recLabel(l),
  }, h("kbd", {}, l.key), l.ko, h("span", { class: "cls" }, CLASS_KO[l.label] || l.label)));
  btns.push(h("button", { type: "button", class: "pause", "data-key": "0", onclick: () => recLabel(null) },
    h("kbd", {}, "0"), "멈춤 (라벨 없음 · 쉬는 동안)", h("span", { class: "cls" }, "스페이스")));
  box.replaceChildren(...btns);
}

async function recLabel(l) {
  if (!S.status || !S.status.recording) { toast("먼저 녹화를 시작하세요", true); return; }
  await api("/api/record/label", l ? { label: l.label, sub: l.sub } : { label: null });
}

function renderRecStatus() {
  const st = S.status;
  const r = st && st.recording;
  const isSim = st && st.source.kind === "sim";
  $("#rec-auto-wrap").hidden = !isSim;
  $("#rec-start").disabled = !!r || !st || st.source.kind === "none";
  $("#rec-stop").disabled = !r;
  $("#rec-status-block").hidden = !r;
  $$("#rec-labels button").forEach((b) => {
    const l = S.labels.find((x) => x.key === b.dataset.key);
    const on = r && !r.auto && (l ? r.label === l.label && r.sub === l.sub : r.label === null);
    b.classList.toggle("on", !!on);
    b.disabled = !r || r.auto;
  });
  if (!r) return;
  const per = Object.entries(r.label_s || {}).map(([k, v]) => `${CLASS_KO[k] || k} ${num(v, 0)}초`).join(" · ");
  const cur = r.auto ? "시뮬 정답으로 자동" : r.label ? (S.labels.find((x) => x.label === r.label && x.sub === r.sub) || {}).ko || r.label : "멈춤 (라벨 없음)";
  $("#rec-status").replaceChildren(
    h("div", { class: "small" }, h("b", {}, r.file)),
    h("div", {}, `${num(r.seconds, 0)}초 녹화 · 지금: `, h("b", {}, cur)),
    h("div", { class: "small muted" }, per || "아직 라벨 붙은 구간 없음"),
  );
}

// ── 학습 ──

function sessionLine(s) {
  const hd = s.header || {};
  const bits = [hd.source === "sim" ? `시뮬 사람 ${hd.sim_seed}` : hd.source === "live" ? "실기기" : hd.source || "",
    hd.calib ? `보정 ${hd.calib}` : "보정 없음", hd.auto_label ? "자동 라벨" : "", `약 ${Math.round(s.seconds / 60 * 10) / 10}분`, s.mtime];
  return bits.filter(Boolean).join(" · ");
}

function renderTrainSessions() {
  const box = $("#train-sessions");
  const prev = new Set($$("#train-sessions input:checked").map((i) => i.value));
  const list = S.files.sessions;
  if (!list.length) { box.replaceChildren(h("div", { class: "empty" }, "녹화가 없습니다. 녹화 탭에서 만들거나 시뮬 한 번에 준비를 누르세요.")); return; }
  box.replaceChildren(...list.map((s) => h("label", { class: "item" },
    h("input", { type: "checkbox", value: s.name, checked: prev.has(s.name) }),
    h("div", { class: "grow" }, h("div", { class: "name" }, s.name), h("div", { class: "sub" }, sessionLine(s))))));
}

function renderTrainProgress(t) {
  if (!t) return;
  const show = t.running || t.stage === "완료" || t.stage === "오류";
  $$(".train-progress").forEach((p) => {
    p.hidden = !show;
    if (!show) return;
    p.querySelector(".bar i").style.width = `${(t.progress || 0) * 100}%`;
    p.querySelector("span").textContent = t.error ? `오류: ${t.error}` : `${t.stage || ""} ${t.running ? pct(t.progress) : ""}`;
  });
  $("#train-btn").disabled = !!t.running;
  $("#bootstrap-btn").disabled = !!t.running || !(S.status && S.status.source.kind === "sim");
}

function onTrain(t) {
  renderTrainProgress(t);
  if (t.report) renderTrainReport(t.report);
  if (t.stage === "완료") toast(`학습 완료: ${t.name}`);
  if (t.error) toast(`학습 실패: ${t.error}`, true);
}

function renderTrainReport(rep) {
  const box = $("#train-report");
  box.hidden = false;
  const r = rep.report || {};
  const stat = (k, v) => h("div", { class: "stat" }, h("div", { class: "k" }, k), h("div", { class: "v" }, v));
  const counts = Object.entries(rep.counts || {}).map(([k, v]) => `${CLASS_KO[k] || k} ${v}`).join(" · ");
  const imps = (rep.importances || []).slice(0, 10);
  const maxImp = Math.max(...imps.map((x) => x[1]), 1e-6);
  const conf = r.labels && r.confusion ? h("div", { class: "scroll-x" }, h("table", { class: "checks" },
    h("thead", {}, h("tr", {}, h("th", {}, "정답 \\ 예측"), r.labels.map((l) => h("th", {}, CLASS_KO[l] || l)))),
    h("tbody", {}, r.confusion.map((rowv, i) => h("tr", {}, h("td", {}, CLASS_KO[r.labels[i]] || r.labels[i]), rowv.map((v) => h("td", { class: "num" }, v))))))) : null;
  box.replaceChildren(
    h("h3", {}, `결과 · ${rep.preset || ""}`, " ", h("span", { class: "muted small" }, rep.created || "")),
    h("div", { class: "report-grid" },
      stat("RF 정확도", pct(r.rf_accuracy, 1)), stat("렌치 재현율", pct(r.wrench_recall, 1)), stat("렌치 정밀도", pct(r.wrench_precision, 1))),
    h("div", { class: "small muted" }, `검증은 녹화 블록 단위로 나눠서 (같은 블록이 학습·검증에 섞이지 않게) · 0.1초 판단 수: ${counts}`),
    conf,
    imps.length ? h("h3", { style: "margin-top:10px" }, "많이 쓴 특징 ", h("span", { class: "muted small" }, "최종 모델 (전체 데이터로 다시 학습)")) : null,
    ...imps.map(([n, v]) => h("div", { class: "imp" }, h("span", { title: n }, featKo(n)),
      h("div", { class: "bar" }, h("i", { style: `width:${(v / maxImp) * 100}%` })), h("span", { class: "val" }, pct(v, 1)))),
    rep.summary ? h("details", {}, h("summary", { class: "small muted" }, "원문 요약"), h("pre", { class: "summary" }, rep.summary)) : null,
  );
}

// ── 파일 ──

function renderFiles() {
  const f = S.files;
  const act = f.active || {};
  const stem = (n) => n.replace(/\.(pkl|json|jsonl|md)$/, "");
  const empty = (msg) => h("div", { class: "empty" }, msg);
  const item = (active, title, sub, ...btns) => h("div", { class: "item" + (active ? " active" : "") },
    h("div", { class: "grow" }, h("div", { class: "name" }, title), h("div", { class: "sub" }, sub)), ...btns);

  $("#files-models").replaceChildren(...(f.models.length ? f.models.map((m) => item(
    act.model === stem(m.name), stem(m.name),
    [m.preset, isNum(m.recall) ? `렌치 재현율 ${pct(m.recall)}` : "", isNum(m.precision) ? `정밀도 ${pct(m.precision)}` : "", m.mtime].filter(Boolean).join(" · "),
    act.model === stem(m.name) ? h("span", { class: "small" }, "사용 중")
      : h("button", { type: "button", onclick: () => api("/api/activate", { model: stem(m.name) }).then(loadFiles) }, "사용"),
  )) : [empty("모델이 없습니다. 학습 탭에서 만드세요.")]));

  $("#files-calib").replaceChildren(...(f.calib.length ? f.calib.map((c) => item(
    act.calib === stem(c.name), stem(c.name), c.mtime,
    act.calib === stem(c.name) ? h("span", { class: "small" }, "사용 중")
      : h("button", { type: "button", onclick: () => api("/api/activate", { calib: stem(c.name) }).then(loadFiles) }, "사용"),
  )) : [empty("보정이 없습니다. 보정 탭에서 하세요.")]));

  $("#files-sessions").replaceChildren(...(f.sessions.length ? f.sessions.map((s) => item(
    false, s.name, sessionLine(s),
    h("button", { type: "button", onclick: () => replay(s.name) }, "재생"),
  )) : [empty("녹화가 없습니다.")]));

  $("#files-reports").replaceChildren(...(f.reports.length ? f.reports.map((r) => item(
    false, r.name, r.mtime,
    h("button", { type: "button", onclick: () => showReport(r.name) }, "보기"),
  )) : [empty("리포트가 없습니다. uv run python -m Hands_WRENCH.sim.check 로 만듭니다.")]));
}

async function replay(name) {
  const r = await api("/api/source", { kind: "replay", file: name, speed: 1.0 });
  if (r.ok) { toast(`녹화 재생: ${name}`); tallyReset(); }
}

async function showReport(name) {
  const txt = await api(`/api/report?name=${encodeURIComponent(name)}`);
  const pre = $("#report-view");
  pre.hidden = false;
  pre.textContent = typeof txt === "string" ? txt : "읽지 못했습니다";
}

// ── 설정 ──

function renderConfig() {
  const c = S.cfg;
  const tb = $("#cfg-rows");
  const rows = [];
  for (const [sec, names] of Object.entries(CFG_KO)) {
    rows.push(h("tr", {}, h("td", { class: "sec", colspan: 3 }, sec === "gate" ? "물리 문턱 (RF 앞에서 거르기)" : "안정화 (깜빡임 막기)")));
    for (const [key, ko] of Object.entries(names)) {
      if (!(key in c.values[sec])) continue;
      const val = c.values[sec][key];
      const def = c.defaults[sec][key];
      const changed = c.overrides[sec] && key in c.overrides[sec] && val !== def;
      let input;
      if (typeof val === "boolean") {
        input = h("input", { type: "checkbox", checked: val, onchange: (e) => setCfg(sec, key, e.target.checked) });
      } else {
        const step = CFG_INT.has(key) ? 1 : Math.abs(def) >= 5 ? 0.5 : 0.01;
        input = h("input", { type: "number", value: val, step, onchange: (e) => setCfg(sec, key, e.target.value) });
      }
      rows.push(h("tr", { class: changed ? "changed" : "" }, h("td", {}, ko), h("td", {}, input), h("td", { class: "def" }, `기본 ${typeof def === "boolean" ? (def ? "켬" : "끔") : def}`)));
    }
  }
  tb.replaceChildren(...rows);
}

async function setCfg(section, key, value) {
  const r = await api("/api/config", { section, key, value });
  if (r && r.values) { S.cfg = r; renderConfig(); renderProbRule(); toast(`${CFG_KO[section][key]} → ${r.values[section][key]}`); }
}

// ── 보조자 Pico ──

function renderDisplayInfo() {
  const st = S.status;
  if (!st) return;
  const d = st.display || {};
  const box = $("#display-info");
  const kv = (k, v) => [h("dt", {}, k), h("dd", {}, v)];
  box.replaceChildren(
    ...kv("상태", d.error ? tag("bad", "✕", d.error) : d.addr ? tag("good", "✓", "연결됨") : tag("", "…", "HELLO 기다리는 중")),
    ...kv("주소", d.addr || "–"),
    ...kv("왕복 지연", isNum(d.rtt_ms) ? `${num(d.rtt_ms, 0)} ms (중앙값)` : "–"),
    ...kv("보낸 결과", `${d.sent || 0}개`),
    ...kv("PC 찾기 응답", st.finder_error ? tag("bad", "✕", st.finder_error) : "UDP 6002 대기 중"),
  );
}

// ───────────────────────── 버튼 연결 ─────────────────────────

function wire() {
  $$("#tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

  $$(".topbar [data-source]").forEach((b) => b.addEventListener("click", async () => {
    const kind = b.dataset.source;
    const body = { kind };
    if (kind === "sim") body.seed = +$("#sim-seed").value || 1;
    const r = await api("/api/source", body);
    if (r.ok) { tallyReset(); toast({ sim: "시뮬레이터 입력", live: "실기기 입력 (UDP 6100)", none: "입력 끔" }[kind]); }
  }));

  $("#pause-btn").addEventListener("click", (e) => {
    S.paused = !S.paused;
    e.target.textContent = S.paused ? "다시 흐르기" : "멈춤";
  });
  $("#tally-reset").addEventListener("click", tallyReset);

  // 시뮬
  $("#bootstrap-btn").addEventListener("click", async () => {
    const r = await api("/api/sim/bootstrap", {});
    if (r.ok) { toast("시뮬 준비 시작: 보정 → 학습 녹화 → 학습"); tallyReset(); }
  });
  $("#sim-auto").addEventListener("change", (e) => api("/api/sim/auto", { on: e.target.checked }));
  $$("#sim-net button").forEach((b) => b.addEventListener("click", () => api("/api/sim/network", { name: b.dataset.net })));
  $("#sim-seed").addEventListener("input", (e) => { e.target.dataset.touched = "1"; });
  $("#sim-person-btn").addEventListener("click", async () => {
    const seed = +$("#sim-seed").value || 1;
    const net = (S.status && S.status.source.network) || "normal";
    const r = await api("/api/source", { kind: "sim", seed, network: net });
    delete $("#sim-seed").dataset.touched;
    if (r.ok) { tallyReset(); toast(`사람 ${seed} 로 바꿨습니다. 보정·학습을 다시 하세요 (시뮬 한 번에 준비).`); }
  });

  // 보정
  $("#cal-btn").addEventListener("click", async () => {
    const r = await api("/api/calibrate", { name: $("#cal-name").value.trim() });
    if (r.ok) toast(`보정 시작: ${r.name}`);
  });

  // 녹화
  $("#rec-start").addEventListener("click", async () => {
    const r = await api("/api/record/start", { name: $("#rec-name").value.trim(), auto_label: $("#rec-auto").checked });
    if (r.ok) toast(`녹화 시작: ${r.file}`);
  });
  $("#rec-stop").addEventListener("click", async () => {
    const r = await api("/api/record/stop", {});
    if (r.ok) toast(`저장: ${r.file} (${num(r.seconds, 0)}초)`);
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (!S.status || !S.status.recording || S.status.recording.auto) return;
    if (e.key === "0" || e.key === " ") { e.preventDefault(); recLabel(null); return; }
    const l = S.labels.find((x) => x.key === e.key);
    if (l) { e.preventDefault(); recLabel(l); }
  });

  // 학습
  $("#train-btn").addEventListener("click", async () => {
    const sessions = $$("#train-sessions input:checked").map((i) => i.value);
    if (!sessions.length) { toast("학습할 녹화를 하나 이상 고르세요", true); return; }
    const r = await api("/api/train", {
      sessions, name: $("#train-name").value.trim(), preset: $("#train-preset").value, activate: $("#train-activate").checked,
    });
    if (r.ok) toast(`학습 시작: ${r.name}`);
  });

  // 파일·설정·보조자
  $("#no-model-btn").addEventListener("click", () => api("/api/activate", { model: "" }).then(loadFiles));
  $$("#preset-seg button").forEach((b) => b.addEventListener("click", async () => {
    const r = await api("/api/activate", { preset: b.dataset.preset });
    if (r.ok) { loadConfig(); loadFiles(); toast(`프리셋 ${b.dataset.preset} (모델 특징이 다르면 모델은 꺼집니다)`); }
  }));
  $("#cfg-reset").addEventListener("click", async () => {
    const r = await api("/api/config/reset", {});
    if (r && r.values) { S.cfg = r; renderConfig(); renderProbRule(); toast("프리셋 기본값으로 되돌렸습니다"); }
  });
  $("#disp-on").addEventListener("click", () => api("/api/display/test", { state: 1 }).then((r) => r.ok && toast("보조자 화면: 아이콘 켬")));
  $("#disp-off").addEventListener("click", () => api("/api/display/test", { state: 0 }).then((r) => r.ok && toast("보조자 화면: 끔")));
}

// ───────────────────────── 시작 ─────────────────────────

async function main() {
  wire();
  Charts.init();
  tallyReset();
  drawScreen("stale");
  const [actions, labels, feats] = await Promise.all([api("/api/actions"), api("/api/labels"), api("/api/features")]);
  S.featLabels = feats && typeof feats === "object" ? feats : {};
  S.actions = Array.isArray(actions) ? actions : [];
  S.labels = Array.isArray(labels) ? labels : [];
  buildSimActions();
  buildRecLabels();
  connect();
}

main();
