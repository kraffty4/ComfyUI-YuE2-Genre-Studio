// YuE2 Genre Studio — "Genre Picker (YuE2)": a 5-column grid of genre buttons.
// First view: "Checked" + the genre groups; a click on a group opens its genres; a click on a genre sets the
// node's "genre" value (the combo stays as a fallback and is what gets saved and sent).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE_TYPE = "ReAlityGenrePicker";
const CSS_ID = "reality-genre-picker-css";
const PICKER_SIZE = [540, 720];

const CSS = `
.rly-picker { display: flex; flex-direction: column; gap: 6px; width: 100%; height: 100%; box-sizing: border-box;
  padding: 4px 2px 2px; font: 12px/1.25 sans-serif; color: var(--fg-color, #ddd); }
.rly-head { display: flex; align-items: center; gap: 6px; min-height: 26px; }
.rly-head button { background: var(--comfy-input-bg, #222); color: inherit; border: 1px solid var(--border-color, #444);
  border-radius: 6px; padding: 3px 9px; cursor: pointer; font: inherit; white-space: nowrap; }
.rly-head button:hover { border-color: #3fd8ff; }
.rly-head button.rly-on { border-color: #3fd8ff; box-shadow: 0 0 6px #3fd8ff88; }
.rly-title { font-weight: 600; white-space: nowrap; }
.rly-current { margin-left: auto; opacity: 0.8; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rly-grid { flex: 1; min-height: 0; overflow-y: auto; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6px; align-content: start; padding: 2px 4px 2px 2px; }
.rly-tile { position: relative; display: flex; flex-direction: column; align-items: center; gap: 3px; min-width: 0;
  background: none; border: 0; border-radius: 16px; padding: 3px; cursor: pointer; color: inherit; font: inherit; }
.rly-tile img { width: 100%; aspect-ratio: 1; border-radius: 14px; display: block; pointer-events: none; }
.rly-tile span { width: 100%; text-align: center; font-size: 11px; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; }
.rly-tile:hover img { filter: brightness(1.2); }
.rly-tile.rly-sel { box-shadow: 0 0 0 2px #3fd8ff, 0 0 12px #e03cffaa; }
.rly-tile.rly-has { box-shadow: 0 0 0 1px #3fd8ff99; }
.rly-tile.rly-sel span, .rly-tile.rly-has span { color: #8be9ff; }
.rly-badge { position: absolute; top: 4px; right: 6px; font-size: 11px; color: #8be9ff; text-shadow: 0 0 4px #000; }
.rly-count { position: absolute; top: 4px; left: 8px; font-size: 10px; opacity: 0.75; text-shadow: 0 0 4px #000; }
.rly-msg { grid-column: 1 / -1; padding: 12px; opacity: 0.8; }
`;

const iconUrl = (slug) => new URL(`./icons/${slug}.png`, import.meta.url).href;
const shortName = (value) => String(value || "").split(" / ").pop();
const baseName = (value) => String(value || "").replace(/\s*✓\s*$/, "");
// a saved value still finds its genre after the genre is checked by ear (✓) or moved to another group (aliases)
const isValue = (g, value) =>
  !!value && (g.value === value || baseName(g.value) === baseName(value) || (g.aliases || []).includes(baseName(value)));

let catalogPromise = null;
function loadCatalog() {
  catalogPromise ??= api
    .fetchApi("/reality_yue2/genres")
    .then((r) => {
      if (!r.ok && r.status !== 500) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then((d) => {
      if (d.error) throw new Error(d.error);
      return d;
    })
    .catch((e) => {
      catalogPromise = null; // try again on the next render
      throw e;
    });
  return catalogPromise;
}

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

function tile({ icon, fallback, label, title, selected, contains, badge, count, onClick }) {
  const b = el("button", "rly-tile" + (selected ? " rly-sel" : contains ? " rly-has" : ""));
  b.type = "button";
  b.title = title || label;
  const img = el("img");
  img.src = iconUrl(icon);
  if (fallback) img.addEventListener("error", () => { img.src = iconUrl(fallback); }, { once: true });
  img.alt = "";
  img.loading = "lazy";
  img.draggable = false;
  b.append(img, el("span", "", label));
  if (badge) b.append(el("span", "rly-badge", badge));
  if (count !== undefined) b.append(el("span", "rly-count", String(count)));
  b.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    onClick();
  });
  return b;
}

function genreTitle(g) {
  return `${g.name} · ${g.bpm} BPM · ${g.mode}${g.verified ? " · checked by ear" : ""}`;
}

function attachPicker(node) {
  if (node.__realityPicker) return;
  const combo = node.widgets?.find((w) => w.name === "genre");
  if (!combo) return;
  injectCss();

  const root = el("div", "rly-picker");
  const head = el("div", "rly-head");
  const back = el("button", "", "← Genres");
  const title = el("span", "rly-title", "Genres");
  const custom = el("button", "", "✎ custom");
  const current = el("span", "rly-current");
  const grid = el("div", "rly-grid");
  head.append(back, title, current, custom);
  root.append(head, grid);

  const state = { view: null, rendered: undefined }; // view: null = groups, "__checked__" or a group name
  const picker = { render: () => render() };
  node.__realityPicker = picker;

  function markChanged() {
    node.setDirtyCanvas?.(true, true);
    try {
      app.extensionManager?.workflow?.activeWorkflow?.changeTracker?.checkState?.();
    } catch {}
  }

  function choose(value) {
    if (combo.value !== value) {
      combo.value = value;
      combo.callback?.(value, app.canvas, node);
      markChanged();
    }
    render();
  }

  function open(view) {
    state.view = view;
    grid.scrollTop = 0;
    render();
  }

  async function render() {
    const value = combo.value;
    state.rendered = value;
    current.textContent = value ? `▸ ${shortName(value)}` : "";
    current.title = value || "";
    let cat;
    try {
      cat = await loadCatalog();
    } catch (e) {
      grid.replaceChildren(el("div", "rly-msg", `Genre list is unavailable: ${e.message}. Restart ComfyUI and refresh the page.`));
      return;
    }
    if (state.rendered !== value) return; // a newer render is on its way
    custom.classList.toggle("rly-on", value === cat.custom);
    const tiles = [];
    if (state.view === null) {
      back.style.display = "none";
      title.textContent = "Genres";
      tiles.push(tile({ icon: "checked", label: "Checked", title: "Genres checked by ear", count: cat.checked.length,
                        contains: cat.checked.some((g) => isValue(g, value)), onClick: () => open("__checked__") }));
      for (const group of cat.groups) {
        tiles.push(tile({ icon: group.icon, label: group.name, title: `${group.name} · ${group.genres.length} genres`,
                          count: group.genres.length, contains: group.genres.some((g) => isValue(g, value)),
                          onClick: () => open(group.name) }));
      }
    } else {
      const list = state.view === "__checked__" ? cat.checked : cat.groups.find((g) => g.name === state.view)?.genres;
      if (!list) return open(null);
      back.style.display = "";
      title.textContent = state.view === "__checked__" ? "Checked" : state.view;
      for (const g of list) {
        // a genre added to genres.json without its own icon shows its group's icon
        const groupIcon = cat.groups.find((gr) => gr.genres.some((x) => x.value === g.value))?.icon;
        tiles.push(tile({ icon: g.icon, fallback: groupIcon, label: g.name, title: genreTitle(g), badge: g.verified ? "✓" : "",
                          selected: isValue(g, value), onClick: () => choose(g.value) }));
      }
    }
    grid.replaceChildren(...tiles);
  }

  back.addEventListener("click", (e) => { e.stopPropagation(); open(null); });
  custom.addEventListener("click", async (e) => {
    e.stopPropagation();
    try { choose((await loadCatalog()).custom); } catch {}
  });
  // keep wheel scrolling inside the grid instead of zooming the canvas
  grid.addEventListener("wheel", (e) => { if (grid.scrollHeight > grid.clientHeight) e.stopPropagation(); }, { passive: true });

  const widget = node.addDOMWidget("genre_buttons", "reality_genre_buttons", root, {
    serialize: false,
    hideOnZoom: false,
    getMinHeight: () => 240,
  });
  widget.serialize = false;
  if (widget.options) widget.options.serialize = false;

  // re-render when the value changes from the combo, a workflow load, undo or paste
  const cb = combo.callback;
  combo.callback = function (...args) {
    const r = cb?.apply(this, args);
    if (combo.value !== state.rendered) render();
    return r;
  };
  const draw = node.onDrawForeground;
  node.onDrawForeground = function (...args) {
    if (combo.value !== state.rendered) render();
    return draw?.apply(this, args);
  };

  if (node.size[0] < PICKER_SIZE[0] || node.size[1] < PICKER_SIZE[1]) {
    node.setSize([Math.max(node.size[0], PICKER_SIZE[0]), Math.max(node.size[1], PICKER_SIZE[1])]);
  }
  render();
}

app.registerExtension({
  name: "reality.yue2.genre_picker",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE_TYPE) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const r = created?.apply(this, args);
      attachPicker(this);
      return r;
    };
  },
});
