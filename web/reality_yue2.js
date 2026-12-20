// YuE2 Genre Studio — frontend: dim the rows of our subgraphs that do nothing in the current mode.
import { app } from "../../scripts/app.js";

// subgraph name -> row (subgraph input name) -> is it active for the current values?
const SUBGRAPHS = {
  "Generate (YuE2)": {
    drivers: ["instrumental", "source", "tempo", "seed_mode"],
    rules: {
      ar_lora: (v) => v.instrumental,
      nar_lora: (v) => v.instrumental,
      // lyrics stay active: with instrumental on, their [Section] tags set the track structure
      abc_path: (v) => String(v.source || "").startsWith("ABC"),
      tempo_bpm: (v) => v.tempo === "custom",
      seed: (v) => v.seed_mode === "fixed",
    },
  },
  "Save (YuE2)": {
    drivers: ["format"],
    rules: {
      quality: (v) => v.format !== "flac",
    },
  },
};
const OFF_MARK = " · not used";

function configOf(node) {
  return node?.isSubgraphNode?.() ? SUBGRAPHS[node.subgraph?.name] : undefined;
}

function widgetMap(node) {
  return Object.fromEntries((node.widgets || []).map((w) => [w.name, w]));
}

function driverValues(cfg, w) {
  return Object.fromEntries(cfg.drivers.map((k) => [k, w[k]?.value]));
}

function applyRules(node) {
  const cfg = configOf(node);
  if (!cfg) return;
  const w = widgetMap(node);
  const values = driverValues(cfg, w);
  for (const [name, isActive] of Object.entries(cfg.rules)) {
    const widget = w[name];
    if (!widget) continue;
    const off = !isActive(values);
    widget.disabled = off;
    if (widget.__realityLabel === undefined) {
      widget.__realityLabel = String(widget.label || widget.name).replace(OFF_MARK, "");
    }
    widget.label = off ? widget.__realityLabel + OFF_MARK : widget.__realityLabel;
    if (widget.element) {
      widget.element.style.opacity = off ? "0.35" : "";
      widget.element.disabled = off;
    }
  }
  node.setDirtyCanvas?.(true, true);
}

function needsApply(node) {
  // compare the wanted state with the actual one: the frontend rebuilds the promoted row widgets after load
  // and does not carry the disabled flag over, so a snapshot of the driver values alone is not enough
  const cfg = configOf(node);
  if (!cfg) return false;
  const w = widgetMap(node);
  const values = driverValues(cfg, w);
  return Object.entries(cfg.rules).some(([name, isActive]) => w[name] && !!w[name].disabled !== !isActive(values));
}

function hookNode(node) {
  if (!configOf(node) || node.__realityHooked) return;
  node.__realityHooked = true;
  // checked on every draw of the node: cheap, and survives widget rebuilds, paste, undo and workflow loads
  const draw = node.onDrawForeground;
  node.onDrawForeground = function (...args) {
    if (needsApply(node)) applyRules(node);
    return draw?.apply(this, args);
  };
  applyRules(node);
}

app.registerExtension({
  name: "reality.yue2.tools",
  nodeCreated(node) {
    setTimeout(() => hookNode(node), 0);
  },
  loadedGraphNode(node) {
    setTimeout(() => hookNode(node), 0);
  },
});

export { applyRules, hookNode };
