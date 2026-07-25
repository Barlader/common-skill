"""Auto-layout FSM nodes with ELK.js or Dagre, then regenerate edges.

两种模式：
  - composite 模式：YAML 含 composite 节点 → 只布局复合态内部 vertical_main 主链
  - flat 模式：无 composite → 全图布局（语义约束：加权分层定 Y，引擎 X 定区域序）
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parent
YAML_PATH = ROOT / "fsm_edges.yaml"
LAYOUT_SCRIPT = ROOT / "layout_elk.mjs"

KIND_SIZE: dict[str, tuple[int, int]] = {
    "initial": (20, 20),
    "state": (240, 118),
    "choice": (36, 36),
    "final": (46, 46),
    "composite": (340, 400),
}

COMPOSITE_ID = "fsm_upgrading"
UPG_X = 420
UPG_Y = 55
IDLE_X = 30
GAP = 200
INNER_X = 50
BUS_INSET = 50

# flat 模式常量
FORWARD_ROUTES = {"vertical_main", "horizontal_enter"}
FLAT_FIRST_Y = 120
FLAT_STATE_W = 240
FLAT_STATE_H = 118
FLAT_ZONE_GAP = 150
FLAT_LEFT_MARGIN = 30


def load_spec() -> dict:
    if yaml is None:
        raise SystemExit("PyYAML required: pip install pyyaml")
    with YAML_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def node_size(spec: dict, node: dict) -> tuple[int, int]:
    layout = spec.get("layout", {})
    kind = node.get("kind", "state")
    if kind == "state":
        w = layout.get("state_width", KIND_SIZE["state"][0])
        h = layout.get("state_height", KIND_SIZE["state"][1])
        return int(w), int(h)
    return KIND_SIZE.get(kind, (240, 118))


# ---------------------------------------------------------------------------
# flat 模式：无 composite 的全图布局
# ---------------------------------------------------------------------------

def compute_flat_layers(spec: dict) -> dict[str, int]:
    """前向边加权最长路径分层（initial = L0）。

    vertical_main / 启动边跨层（权重 1）；horizontal_enter 同行（权重 0）；
    反馈边（return/loop/rollback 等）不参与分层——裸跑引擎会把反馈边当主链，
    导致 RUNNING 这类高出度节点被排到顶层。
    """
    adj: dict[str, list[tuple[str, int]]] = {}
    for edge in spec["edges"]:
        route = edge.get("route")
        if route is None:
            weight = 1
        elif route == "horizontal_enter":
            weight = 0
        elif route in FORWARD_ROUTES:
            weight = 1
        else:
            continue
        adj.setdefault(edge["source"], []).append((edge["target"], weight))
    layers: dict[str, int] = {}

    def visit(nid: str, layer: int) -> None:
        if layers.get(nid, -1) >= layer:
            return
        layers[nid] = layer
        for nxt, w in adj.get(nid, []):
            visit(nxt, layer + w)

    for node in spec["nodes"]:
        if node["kind"] == "initial" and not node.get("parent"):
            visit(node["id"], 0)
    for node in spec["nodes"]:
        layers.setdefault(node["id"], 0)
    return layers


def build_flat_graph(spec: dict, layers: dict[str, int]) -> dict:
    """全图 ELK 图：节点带 layerChoiceConstraint，Y 由分层锁定。"""
    layout = spec.get("layout", {})
    node_spacing = int(layout.get("node_spacing", GAP))
    layer_spacing = int(layout.get("layer_spacing", GAP))
    children = []
    for node in spec["nodes"]:
        if node.get("parent"):
            continue
        w, h = node_size(spec, node)
        children.append({
            "id": node["id"],
            "width": w,
            "height": h,
            "layoutOptions": {
                "elk.layered.layering.layerChoiceConstraint": str(layers[node["id"]]),
            },
        })
    node_ids = {c["id"] for c in children}
    edges = [
        {"id": e["id"], "sources": [e["source"]], "targets": [e["target"]]}
        for e in spec["edges"]
        if e["source"] in node_ids and e["target"] in node_ids
    ]
    return {
        "id": "root",
        "layoutOptions": {
            "elk.algorithm": "layered",
            "elk.direction": "DOWN",
            "elk.edgeRouting": "ORTHOGONAL",
            "elk.layered.layering.strategy": "INTERACTIVE",
            "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
            "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
            "elk.spacing.nodeNode": str(node_spacing),
            "elk.layered.spacing.nodeNodeBetweenLayers": str(layer_spacing),
            "elk.padding": "[top=60,left=40,bottom=40,right=40]",
        },
        "children": children,
        "edges": edges,
    }


def refine_flat_positions(
    spec: dict,
    layers: dict[str, int],
    engine_pos: dict[str, dict],
) -> dict[str, dict[str, int]]:
    """引擎 X 决定区域左右顺序（同 X 共享列），脚本分配等距列；Y 由分层决定。

    区域规则：启动边目标（如 IDLE）是一个区域，其余主链节点是脊柱区域；
    列 x = LEFT_MARGIN + k*(STATE_W + ZONE_GAP)，ELK X 越小越靠左。
    """
    boot_target = None
    for edge in spec["edges"]:
        if any(n["id"] == edge["source"] and n["kind"] == "initial"
               for n in spec["nodes"]):
            boot_target = edge["target"]
            break

    top_ids = [n["id"] for n in spec["nodes"] if not n.get("parent")]
    spine_ids = [i for i in top_ids if i != boot_target
                 and next(n for n in spec["nodes"] if n["id"] == i)["kind"] != "initial"]
    spine_xs = sorted(engine_pos[i]["x"] for i in spine_ids if i in engine_pos)
    spine_x = spine_xs[len(spine_xs) // 2] if spine_xs else float(UPG_X)

    zone_keys: dict[str, float] = {i: spine_x for i in spine_ids}
    if boot_target and boot_target in engine_pos:
        zone_keys[boot_target] = engine_pos[boot_target]["x"]

    # 区域排序：horizontal_enter 语义优先（exit x=1 → 目标在源右侧），
    # 引擎 X 仅作并列时的 tie-break（dagre 的 X 序可能与水平进入方向矛盾）
    unique_xs = sorted(set(zone_keys.values()))
    zone_of_nid = {nid: unique_xs.index(x) for nid, x in zone_keys.items()}
    before: dict[int, set[int]] = {i: set() for i in range(len(unique_xs))}
    for e in spec["edges"]:
        if e.get("route") != "horizontal_enter":
            continue
        s, t = e.get("source"), e.get("target")
        if s in zone_of_nid and t in zone_of_nid and zone_of_nid[s] != zone_of_nid[t]:
            before[zone_of_nid[t]].add(zone_of_nid[s])  # s 必须在 t 左侧

    ordered_zones: list[int] = []
    remaining = set(range(len(unique_xs)))
    while remaining:
        ready = [z for z in remaining if not (before[z] & remaining)]
        ready.sort(key=lambda z: unique_xs[z])
        ordered_zones.append(ready[0])
        remaining.discard(ready[0])
    column_of_zone = {z: FLAT_LEFT_MARGIN + k * (FLAT_STATE_W + FLAT_ZONE_GAP)
                      for k, z in enumerate(ordered_zones)}
    column_of_x = {x: column_of_zone[i] for i, x in enumerate(unique_xs)}

    min_layer = min((layers[i] for i in zone_keys if i in layers), default=0)
    pitch = FLAT_STATE_H + int(spec.get("layout", {}).get("layer_spacing", GAP))
    out: dict[str, dict[str, int]] = {}
    for nid in zone_keys:
        node = next(n for n in spec["nodes"] if n["id"] == nid)
        w, h = node_size(spec, node)
        out[nid] = {
            "x": column_of_x[zone_keys[nid]],
            "y": FLAT_FIRST_Y + (layers[nid] - min_layer) * pitch,
            "width": w,
            "height": h,
        }

    if boot_target and boot_target in out:
        bx, by = out[boot_target]["x"], out[boot_target]["y"]
        for nid in top_ids:
            node = next(n for n in spec["nodes"] if n["id"] == nid)
            if node["kind"] == "initial":
                out[nid] = {"x": bx + (FLAT_STATE_W - 20) // 2, "y": by - 32,
                            "width": 20, "height": 20}
    return out


def apply_flat_layout(spec: dict, drawio_path: Path, diagram_id: str,
                      engine: str) -> None:
    layers = compute_flat_layers(spec)
    graph = build_flat_graph(spec, layers)
    raw = run_layout_engine(spec, graph)
    positions = refine_flat_positions(spec, layers, raw)

    text = drawio_path.read_text(encoding="utf-8")
    for cell_id, geom in positions.items():
        text = patch_geometry(text, cell_id, geom)
    page_h = max((g["y"] + g["height"] for g in positions.values()), default=800) + 320
    page_w = max((g["x"] + g["width"] for g in positions.values()), default=900) + 340
    text = re.sub(
        rf'(<diagram id="{re.escape(diagram_id)}"[\s\S]*?pageWidth=")\d+(" pageHeight=")\d+(")',
        rf'\g<1>{page_w}\g<2>{page_h}\g<3>',
        text,
        count=1,
    )
    drawio_path.write_text(text, encoding="utf-8")
    print(f"Auto layout ({engine}, flat): {len(positions)} nodes, "
          f"page={page_w}x{page_h}")


def has_composite(spec: dict) -> bool:
    return any(n.get("kind") == "composite" for n in spec.get("nodes", []))


# ---------------------------------------------------------------------------
# composite 模式：只布局复合态内部 vertical_main 主链
# ---------------------------------------------------------------------------

def is_main_chain_edge(edge: dict) -> bool:
    if edge.get("source") == edge.get("target"):
        return False
    return edge.get("route", "") == "vertical_main"


def build_composite_graph(spec: dict) -> dict:
    layout = spec.get("layout", {})
    node_spacing = int(layout.get("node_spacing", GAP))
    layer_spacing = int(layout.get("layer_spacing", GAP))
    pad = layout.get("composite_padding", {})
    pad_top = int(pad.get("top", 38))
    pad_left = int(pad.get("left", INNER_X))
    pad_right = int(pad.get("right", 50))
    pad_bottom = int(pad.get("bottom", 80))

    children = []
    for node in spec.get("nodes", []):
        if node.get("parent") != COMPOSITE_ID:
            continue
        w, h = node_size(spec, node)
        children.append({"id": node["id"], "width": w, "height": h})

    edges = []
    node_ids = {c["id"] for c in children}
    for edge in spec.get("edges", []):
        if not is_main_chain_edge(edge):
            continue
        src, tgt = edge["source"], edge["target"]
        if src in node_ids and tgt in node_ids:
            edges.append({"id": edge["id"], "sources": [src], "targets": [tgt]})

    return {
        "id": COMPOSITE_ID,
        "layoutOptions": {
            "elk.algorithm": "layered",
            "elk.direction": "DOWN",
            "elk.spacing.nodeNode": str(node_spacing),
            "elk.layered.spacing.nodeNodeBetweenLayers": str(layer_spacing),
            "elk.layered.nodePlacement.strategy": "SIMPLE",
            "elk.padding": f"[top={pad_top},left={pad_left},right={pad_right},bottom={pad_bottom}]",
            "elk.edgeRouting": "ORTHOGONAL",
        },
        "children": children,
        "edges": edges,
    }


def run_layout_engine(spec: dict, graph: dict) -> dict[str, dict]:
    layout = spec.get("layout", {})
    engine = layout.get("engine", "elk")
    payload = {
        "engine": engine,
        "nodeSpacing": int(layout.get("node_spacing", GAP)),
        "layerSpacing": int(layout.get("layer_spacing", GAP)),
        "marginX": int(layout.get("composite_padding", {}).get("left", INNER_X)),
        "marginY": int(layout.get("composite_padding", {}).get("top", 38)),
        "graph": graph,
    }
    if not LAYOUT_SCRIPT.exists():
        raise SystemExit(f"Missing {LAYOUT_SCRIPT.name}; run: npm install")
    proc = subprocess.run(
        ["node", str(LAYOUT_SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise SystemExit(f"Layout engine failed:\n{proc.stderr}")
    result = json.loads(proc.stdout)
    return result["nodes"]


def normalize_composite_positions(
    positions: dict[str, dict],
    spec: dict,
) -> tuple[dict[str, dict], int, int]:
    inner = {k: v for k, v in positions.items() if k != COMPOSITE_ID}
    if not inner:
        return positions, 340, 400
    min_x = min(v["x"] for v in inner.values())
    min_y = min(v["y"] for v in inner.values())
    max_x = max(v["x"] + v["width"] for v in inner.values())
    max_y = max(v["y"] + v["height"] for v in inner.values())
    pad = spec.get("layout", {}).get("composite_padding", {})
    pad_left = int(pad.get("left", INNER_X))
    pad_top = int(pad.get("top", 38))
    pad_right = int(pad.get("right", 50))
    pad_bottom = int(pad.get("bottom", 80))
    shift_x = pad_left - min_x
    shift_y = pad_top - min_y
    for node in inner.values():
        node["x"] = int(round(node["x"] + shift_x))
        node["y"] = int(round(node["y"] + shift_y))
    comp_w = max(340, int(max_x - min_x + pad_left + pad_right))
    comp_h = int(max_y - min_y + pad_top + pad_bottom)
    return inner, comp_w, comp_h


def compute_exterior_positions(
    inner: dict[str, dict],
    comp_w: int,
    comp_h: int,
) -> dict[str, dict[str, int]]:
    main_abs_x = UPG_X + INNER_X
    connect = inner.get("fsm_connect", {"y": 70, "height": 118})
    choice = inner.get("fsm_choice_verify", {"y": comp_h - 116, "height": 36})
    idle_y = UPG_Y + connect["y"] + connect["height"] // 2 - 59
    success_x = main_abs_x + (240 - 46) // 2
    success_y = UPG_Y + choice["y"] + choice["height"] + GAP
    verify = inner.get("fsm_verify", connect)
    error_y = UPG_Y + verify["y"] + verify["height"] + GAP
    error_x = UPG_X + comp_w + GAP
    positions: dict[str, dict[str, int]] = {
        "fsm_upgrading": {"x": UPG_X, "y": UPG_Y, "width": comp_w, "height": comp_h},
        "fsm_idle": {"x": IDLE_X, "y": idle_y, "width": 240, "height": 118},
        "fsm_root_init": {"x": IDLE_X + 110, "y": idle_y - 32, "width": 20, "height": 20},
        "fsm_error": {"x": error_x, "y": error_y, "width": 240, "height": 118},
        "fsm_success_outer": {"x": success_x, "y": success_y, "width": 46, "height": 46},
        "fsm_success_inner": {"x": 12, "y": 12, "width": 22, "height": 22},
    }
    state_ids = [
        "fsm_connect", "fsm_load", "fsm_send_ui_touch", "fsm_wait_flash",
        "fsm_send_wifi", "fsm_wait_wifi", "fsm_wait_touch", "fsm_wait_ui", "fsm_verify",
    ]
    pairs = [(1, 2, "fsm_lbl_xfer"), (4, 5, "fsm_lbl_wait")]
    for i, j, lid in pairs:
        if i < len(state_ids) and j < len(state_ids):
            a = inner.get(state_ids[i])
            b = inner.get(state_ids[j])
            if a and b:
                positions[lid] = {
                    "x": INNER_X,
                    "y": (a["y"] + a["height"] + b["y"]) // 2 - 10,
                    "width": 240,
                    "height": 20,
                }
    return positions


def patch_geometry(text: str, cell_id: str, geom: dict[str, int]) -> str:
    if cell_id == "fsm_success_inner":
        pattern = (
            rf'(<mxCell id="fsm_success_inner"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+'
            rf'(" width=")\d+(" height=")\d+(" as="geometry"/>)'
        )
        return re.sub(
            pattern,
            rf'\g<1>{geom["x"]}\g<2>{geom["y"]}\g<3>{geom["width"]}\g<4>{geom["height"]}\g<5>',
            text,
            count=1,
        )
    pattern = (
        rf'(<mxCell id="{re.escape(cell_id)}"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+'
        rf'(" width=")\d+(" height=")\d+(" as="geometry"/>)'
    )
    repl = (
        rf'\g<1>{geom["x"]}\g<2>{geom["y"]}\g<3>{geom.get("width", 240)}'
        rf'\g<4>{geom.get("height", 118)}\g<5>'
    )
    return re.sub(pattern, repl, text, count=1)


def update_meta_error_bus(comp_w: int) -> None:
    bus_x = UPG_X + comp_w + BUS_INSET
    text = YAML_PATH.read_text(encoding="utf-8")
    text = re.sub(
        r"(error_bus_x:\s*)\d+",
        rf"\g<1>{bus_x}",
        text,
        count=1,
    )
    YAML_PATH.write_text(text, encoding="utf-8")


def apply_positions_to_drawio(
    inner: dict[str, dict],
    exterior: dict[str, dict],
    engine: str,
) -> None:
    text = DRAWIO_PATH.read_text(encoding="utf-8")
    for cell_id, geom in inner.items():
        text = patch_geometry(text, cell_id, geom)
    for cell_id, geom in exterior.items():
        text = patch_geometry(text, cell_id, geom)
    page_h = max(
        exterior.get("fsm_success_outer", {}).get("y", 0) + 200,
        exterior.get("fsm_error", {}).get("y", 0) + 200,
        3200,
    )
    text = re.sub(
        r'(<diagram id="pc-tools-fsm"[\s\S]*?pageWidth=")\d+(" pageHeight=")\d+(")',
        rf'\g<1>1200\g<2>{page_h}\g<3>',
        text,
        count=1,
    )
    label = "Dagre" if engine == "dagre" else "ELK.js"
    note = (
        f"&lt;b&gt;自动布局 ({label})&lt;/b&gt;&#xa;"
        "• 主链 layered DOWN · fail bus / progress 左环&#xa;"
        "• layout_fsm_elk.py → apply_fsm_edges.py"
    )
    text = re.sub(
        r'(<mxCell id="fsm_note" value=")[^"]+(")',
        rf'\1{note}\2',
        text,
        count=1,
    )
    note_y = exterior.get("fsm_success_outer", {}).get("y", 3000) + 80
    text = re.sub(
        r'(<mxCell id="fsm_note"[^>]*>\s*<mxGeometry x="30" y=")\d+(" width="200" height=")\d+(" as="geometry"/>)',
        rf'\g<1>{note_y}\g<2>120\g<3>',
        text,
        count=1,
    )
    DRAWIO_PATH.write_text(text, encoding="utf-8")


def main() -> None:
    spec = load_spec()
    drawio_path = ROOT / spec["meta"].get("drawio_file", "firmware-upgrade-flow.drawio")
    diagram_id = spec["meta"].get("diagram", "pc-tools-fsm")
    engine = spec.get("layout", {}).get("engine", "elk")

    if not has_composite(spec):
        apply_flat_layout(spec, drawio_path, diagram_id, engine)
    else:
        global DRAWIO_PATH
        DRAWIO_PATH = drawio_path
        graph = build_composite_graph(spec)
        raw = run_layout_engine(spec, graph)
        inner, comp_w, comp_h = normalize_composite_positions(raw, spec)
        exterior = compute_exterior_positions(inner, comp_w, comp_h)
        apply_positions_to_drawio(inner, exterior, engine)
        update_meta_error_bus(comp_w)
        print(f"Auto layout ({engine}, composite): "
              f"composite={comp_w}x{comp_h}, inner nodes={len(inner)}")

    apply_script = ROOT / "apply_fsm_edges.py"
    if apply_script.exists():
        subprocess.run([sys.executable, str(apply_script)], check=True)


if __name__ == "__main__":
    main()
