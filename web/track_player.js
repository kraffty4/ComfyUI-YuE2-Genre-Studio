// YuE2 Genre Studio — a track player on the "Save (YuE2)" subgraph node.
// Left: the newest tracks in output/audio (scrolls); right: the score saved next to the track (read-only, copyable);
// bottom: previous / play-pause / next. Play with nothing selected plays the newest track.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const SAVE_SUBGRAPH = "Save (YuE2)";
const CSS_ID = "reality-track-player-css";
const LIST_LIMIT = 50;
const MIN_SIZE = [720, 520];

const CSS = `
.rly-player { display: flex; flex-direction: column; gap: 6px; width: 100%; height: 100%; box-sizing: border-box;
  padding: 4px 2px 2px; font: 12px/1.3 sans-serif; color: var(--fg-color, #ddd); }
.rly-main { flex: 1; min-height: 0; display: flex; gap: 6px; }
.rly-list, .rly-abc { background: var(--comfy-input-bg, #222); border: 1px solid var(--border-color, #444);
  border-radius: 6px; box-sizing: border-box; }
.rly-list { flex: 1 1 46%; min-width: 0; overflow-y: auto; padding: 2px; }
.rly-row { display: flex; gap: 8px; align-items: baseline; padding: 4px 6px; border-radius: 4px; cursor: pointer;
  user-select: none; }
.rly-row:hover { background: #ffffff12; }
.rly-row.rly-sel { background: #3fd8ff26; box-shadow: inset 0 0 0 1px #3fd8ff88; }
.rly-row .rly-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rly-row .rly-date { opacity: 0.55; font-size: 11px; white-space: nowrap; }
.rly-row.rly-playing .rly-name { color: #8be9ff; }
.rly-row.rly-playing .rly-name::before { content: "♪ "; color: #e03cff; }
.rly-side { flex: 1 1 54%; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.rly-side-head { display: flex; align-items: center; gap: 6px; min-height: 22px; }
.rly-side-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; opacity: 0.8; }
.rly-abc { flex: 1; min-height: 0; width: 100%; resize: none; padding: 6px; color: inherit;
  font: 11px/1.35 Consolas, "Cascadia Mono", monospace; white-space: pre; overflow: auto; }
.rly-controls { display: flex; align-items: center; gap: 6px; }
.rly-btn { display: inline-flex; align-items: center; justify-content: center; gap: 4px; height: 28px; min-width: 32px;
  padding: 0 8px; background: var(--comfy-input-bg, #222); color: inherit; border: 1px solid var(--border-color, #444);
  border-radius: 6px; cursor: pointer; font: inherit; }
.rly-btn:hover { border-color: #3fd8ff; }
.rly-btn svg { width: 16px; height: 16px; fill: currentColor; }
.rly-btn.rly-big { min-width: 44px; border-color: #3fd8ff88; box-shadow: 0 0 6px #e03cff55; }
.rly-seek { flex: 1; min-width: 60px; accent-color: #3fd8ff; }
.rly-time { font-variant-numeric: tabular-nums; opacity: 0.75; white-space: nowrap; }
.rly-empty { padding: 10px; opacity: 0.7; }
`;

const ICONS = {
  prev: "M6 5h2v14H6zM20 5v14L9 12z",
  play: "M7 5v14l12-7z",
  pause: "M6 5h4v14H6zM14 5h4v14h-4z",
  next: "M16 5h2v14h-2zM4 5v14l11-7z",
  refresh: "M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.73 10h-2.08A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4z",
  copy: "M16 1H4a2 2 0 0 0-2 2v14h2V3h12zm3 4H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2zm0 16H8V7h11z",
};

const players = new Set();

function injectCss() {
  if (document.getElementById(CSS_ID)) return;
  const style = document.createElement("style");
  style.id = CSS_ID;
  style.textContent = CSS;
  document.head.appendChild(style);
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function svgIcon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[name]);
  svg.appendChild(path);
  return svg;
}

function button(icon, title, cls = "") {
  const b = el("button", "rly-btn " + cls);
  b.type = "button";
  b.title = title;
  b.append(svgIcon(icon));
  return b;
}

const keyOf = (t) => (t ? `${t.subfolder}/${t.filename}` : null);
const viewUrl = (t) =>
  api.apiURL(`/view?filename=${encodeURIComponent(t.filename)}&subfolder=${encodeURIComponent(t.subfolder)}&type=output`);
const fmtTime = (s) => (Number.isFinite(s) ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "0:00");

function fmtDate(sec) {
  const d = new Date(sec * 1000);
  const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === new Date().toDateString()) return hm;
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")} ${hm}`;
}

function stopWheel(e) {
  const t = e.currentTarget;
  if (t.scrollHeight > t.clientHeight || t.scrollWidth > t.clientWidth) e.stopPropagation();
}

function isSaveNode(node) {
  return !!node?.isSubgraphNode?.() && node.subgraph?.name === SAVE_SUBGRAPH;
}

function createPlayer(node) {
  injectCss();
  const p = { node, tracks: [], selected: null, playing: null, abcCache: new Map(), widget: null };

  const root = el("div", "rly-player");
  const main = el("div", "rly-main");
  const list = el("div", "rly-list");
  const side = el("div", "rly-side");
  const sideHead = el("div", "rly-side-head");
  const sideTitle = el("span", "rly-side-title", "Score (ABC)");
  const copyBtn = button("copy", "Copy the score");
  const abcBox = el("textarea", "rly-abc");
  abcBox.readOnly = true;
  abcBox.spellcheck = false;
  abcBox.placeholder = "The score saved next to the track shows here.";
  sideHead.append(sideTitle, copyBtn);
  side.append(sideHead, abcBox);
  main.append(list, side);

  const controls = el("div", "rly-controls");
  const prevBtn = button("prev", "Previous (newer) track");
  const playBtn = button("play", "Play / pause — with nothing selected, plays the newest track", "rly-big");
  const nextBtn = button("next", "Next (older) track");
  const seek = el("input", "rly-seek");
  seek.type = "range";
  seek.min = "0";
  seek.max = "1000";
  seek.value = "0";
  const time = el("span", "rly-time", "0:00 / 0:00");
  const refreshBtn = button("refresh", "Rescan output/audio");
  controls.append(prevBtn, playBtn, nextBtn, seek, time, refreshBtn);
  root.append(main, controls);

  const audio = new Audio();
  audio.preload = "metadata";
  p.root = root;
  p.audio = audio;

  const current = () => p.tracks.find((t) => keyOf(t) === p.selected) ?? p.tracks[0] ?? null;

  function setPlayIcon() {
    playBtn.replaceChildren(svgIcon(audio.paused ? "play" : "pause"));
  }

  function renderRows() {
    if (!p.tracks.length) {
      list.replaceChildren(el("div", "rly-empty", "No tracks in output/audio yet."));
      return;
    }
    list.replaceChildren(
      ...p.tracks.map((t) => {
        const k = keyOf(t);
        const row = el("div", "rly-row" + (k === p.selected ? " rly-sel" : "") + (k === p.playing ? " rly-playing" : ""));
        row.title = `${t.subfolder}/${t.filename}${t.has_abc ? "" : " · no score saved"}`;
        row.append(el("span", "rly-name", t.name), el("span", "rly-date", fmtDate(t.mtime)));
        row.addEventListener("click", (e) => {
          e.stopPropagation();
          p.selected = p.selected === k ? null : k; // a click on the selected row clears the selection
          renderRows();
          showAbc();
        });
        row.addEventListener("dblclick", (e) => {
          e.stopPropagation();
          p.selected = k;
          play(t);
        });
        return row;
      }),
    );
  }

  async function showAbc() {
    const t = current();
    sideTitle.textContent = t ? (p.selected ? t.name : `Newest: ${t.name}`) : "Score (ABC)";
    sideTitle.title = t ? `${t.subfolder}/${t.filename}` : "";
    if (!t) {
      abcBox.value = "";
      return;
    }
    const k = keyOf(t);
    let text = p.abcCache.get(k);
    if (text === undefined) {
      try {
        const r = await api.fetchApi(
          `/reality_yue2/abc?subfolder=${encodeURIComponent(t.subfolder)}&filename=${encodeURIComponent(t.filename)}`,
        );
        if (!r.ok && r.status !== 400 && r.status !== 500) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        text = d.error ? `(${d.error})` : d.abc;
      } catch (e) {
        text = `(could not read the score: ${e.message})`;
      }
      if (typeof text === "string") p.abcCache.set(k, text); // no score yet: ask again next time
    }
    if (keyOf(current()) !== k) return; // the selection moved on while loading
    abcBox.value = text ?? "No score saved next to this track.";
    abcBox.scrollTop = 0;
  }

  function play(t) {
    if (!t) return;
    const k = keyOf(t);
    if (p.playing !== k) {
      audio.src = viewUrl(t);
      p.playing = k;
    }
    audio.play().catch(() => {});
    renderRows();
    showAbc();
  }

  function step(delta) {
    if (!p.tracks.length) return;
    const base = p.playing ?? keyOf(current());
    const i = Math.max(0, p.tracks.findIndex((t) => keyOf(t) === base));
    const t = p.tracks[Math.min(p.tracks.length - 1, Math.max(0, i + delta))];
    p.selected = keyOf(t);
    play(t);
  }

  async function refresh() {
    try {
      const r = await api.fetchApi(`/reality_yue2/tracks?limit=${LIST_LIMIT}`);
      if (!r.ok && r.status !== 500) throw new Error(`HTTP ${r.status}`);
      const d = await r.json();
      if (d.error) throw new Error(d.error);
      p.tracks = d;
    } catch (e) {
      list.replaceChildren(el("div", "rly-empty", `Track list is unavailable: ${e.message}. Restart ComfyUI and refresh the page.`));
      return;
    }
    if (p.selected && !p.tracks.some((t) => keyOf(t) === p.selected)) p.selected = null;
    renderRows();
    showAbc();
  }
  p.refresh = refresh;

  playBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!audio.paused) return audio.pause();
    const t = current();
    if (t && keyOf(t) === p.playing && audio.src) audio.play().catch(() => {});
    else play(t);
  });
  prevBtn.addEventListener("click", (e) => { e.stopPropagation(); step(-1); });
  nextBtn.addEventListener("click", (e) => { e.stopPropagation(); step(1); });
  refreshBtn.addEventListener("click", (e) => { e.stopPropagation(); refresh(); });
  copyBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(abcBox.value);
    } catch {
      abcBox.select();
      document.execCommand("copy");
    }
  });
  seek.addEventListener("input", () => {
    if (Number.isFinite(audio.duration)) audio.currentTime = (Number(seek.value) / 1000) * audio.duration;
  });
  audio.addEventListener("timeupdate", () => {
    if (Number.isFinite(audio.duration) && audio.duration > 0) seek.value = String(Math.round((audio.currentTime / audio.duration) * 1000));
    time.textContent = `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
  });
  for (const ev of ["play", "pause", "ended", "loadedmetadata"]) audio.addEventListener(ev, () => {
    setPlayIcon();
    time.textContent = `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
  });
  list.addEventListener("wheel", stopWheel, { passive: true });
  abcBox.addEventListener("wheel", stopWheel, { passive: true });

  setPlayIcon();
  refresh();
  return p;
}

function ensureWidget(p) {
  // the frontend may rebuild a subgraph node's widgets (load, promote): put the player back when it is gone
  if (p.widget && p.node.widgets?.includes(p.widget)) return;
  p.widget = p.node.addDOMWidget("track_player", "reality_track_player", p.root, {
    serialize: false,
    getMinHeight: () => 300,
  });
  p.widget.serialize = false;
  if (p.widget.options) p.widget.options.serialize = false;
}

function attachPlayer(node) {
  if (!isSaveNode(node) || node.__realityPlayer) return;
  const p = createPlayer(node);
  node.__realityPlayer = p;
  players.add(p);
  ensureWidget(p);
  const draw = node.onDrawForeground;
  node.onDrawForeground = function (...args) {
    ensureWidget(p);
    return draw?.apply(this, args);
  };
  const removed = node.onRemoved;
  node.onRemoved = function (...args) {
    p.audio.pause();
    players.delete(p);
    return removed?.apply(this, args);
  };
  if (node.size[0] < MIN_SIZE[0] || node.size[1] < MIN_SIZE[1]) {
    node.setSize([Math.max(node.size[0], MIN_SIZE[0]), Math.max(node.size[1], MIN_SIZE[1])]);
  }
}

let refreshTimer = null;
function refreshAll() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => players.forEach((p) => p.refresh()), 400);
}

app.registerExtension({
  name: "reality.yue2.track_player",
  setup() {
    // new files appear after a run: rescan when an output node reports audio and when the whole prompt is done
    api.addEventListener("executed", (e) => {
      if (e.detail?.output?.audio) refreshAll();
    });
    api.addEventListener("execution_success", refreshAll);
  },
  nodeCreated(node) {
    setTimeout(() => attachPlayer(node), 0);
  },
  loadedGraphNode(node) {
    setTimeout(() => attachPlayer(node), 0);
  },
});
