"""Auto-layout FSM nodes with ELK.js or Dagre, then regenerate edges.

两种模式：
  - composite 模式（YAML 含 ≥1 个 composite，支持多复合态 / L0 同级复合态）：
      1) 每个复合态内部主链分别用 ELK/Dagre 布局
         （vertical_main 边；若主链不是单一 vertical_main 路径，
         用 layout.inner_flow 显式给定链序）；
      2) 顶层节点（复合态外框 + 外部状态/initial）位置优先级：
         layout.positions（YAML 显式坐标） > 现有 drawio 坐标 > 自动列（左→右）
  - flat 模式（无 composite）：全图布局（语义约束：加权分层定 Y，引擎 X 定区域序）

用法：
    python layout_fsm_elk.py                     # 默认 fsm_edges.yaml
    python layout_fsm_elk.py system_app_fsm_edges.yaml
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parent
LAYOUT_SCRIPT = ROOT / "layout_elk.mjs"

KIND_SIZE: dict[str, tuple[int, int]] = {
    "initial": (20, 20),
    "state": (240, 118),
    "choice": (36, 36),
    "final": (46, 46),
    "composite": (340, 400),
}

GAP = 200
INNER_X = 50
BUS_INSET = 50
MIN_COMPOSITE_W = 340

# composite 模式顶层默认值
MARGIN_X = 40
FIRST_Y = 110
COLUMN_GAP = 140

# flat 模式常量
FORWARD_ROUTES = {"vertical_main", "horizontal_enter"}
FLAT_FIRST_Y = 120
FLAT_STATE_W = 240
FLAT_STATE_H = 118
FLAT_ZONE_GAP = 150
FLAT_LEFT_MARGIN = 30
FLAT_BOOT_X = 420


def load_spec(yaml_path: Path) -> dict:
    if yaml is None:
        raise SystemExit("PyYAML required: pip install pyyaml")
    with yaml_path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def node_size(spec: dict, node: dict) -> tuple[int, int]:
    layout = spec.get("layout", {})
    kind = node.get("kind", "state")
    if kind == "state":
        w = layout.get("state_width", KIND_SIZE["state"][0])
        h = layout.get("state_height", KIND_SIZE["state"][1])
        return int(w), int(h)
    return KIND_SIZE.get(kind, (240, 118))


def has_composite(spec: dict) -> bool:
    return any(n.get("kind") == "composite" for n in spec.get("nodes", []))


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
    spine_x = spine_xs[len(spine_xs) // 2] if spine_xs else float(FLAT_BOOT_X)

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


# ---------------------------------------------------------------------------
# composite 模式：每个复合态内部主链分别布局（支持多复合态）
# ---------------------------------------------------------------------------

def composite_ids(spec: dict) -> list[str]:
    return [n["id"] for n in spec.get("nodes", []) if n.get("kind") == "composite"]


def is_main_chain_edge(edge: dict) -> bool:
    if edge.get("source") == edge.get("target"):
        return False
    return edge.get("route", "") == "vertical_main"


def build_composite_graph(spec: dict, comp_id: str) -> dict:
    """单个复合态的内部布局图。

    主链边来源（二选一）：
      - layout.inner_flow[comp_id] 显式链序 → 生成虚拟链边（反馈边不干扰分层）
      - 否则取内部 vertical_main 边
    """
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
        if node.get("parent") != comp_id:
            continue
        w, h = node_size(spec, node)
        children.append({"id": node["id"], "width": w, "height": h})
    node_ids = {c["id"] for c in children}

    flow = layout.get("inner_flow", {}).get(comp_id)
    edges = []
    if flow:
        for i in range(len(flow) - 1):
            edges.append({"id": f"flow_{comp_id}_{i}",
                          "sources": [flow[i]], "targets": [flow[i + 1]]})
        covered = set(flow)
    else:
        covered = set()
        for edge in spec.get("edges", []):
            if not is_main_chain_edge(edge):
                continue
            src, tgt = edge["source"], edge["target"]
            if src in node_ids and tgt in node_ids:
                edges.append({"id": edge["id"], "sources": [src], "targets": [tgt]})
                covered.add(src)
                covered.add(tgt)

    uncovered = node_ids - covered
    if uncovered:
        print(f"WARN: {comp_id} 内部节点不在主链上，ELK 将自由摆放: "
              f"{sorted(uncovered)}；可用 layout.inner_flow.{comp_id} 固定链序")

    return {
        "id": comp_id,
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


def normalize_inner_positions(
    positions: dict[str, dict],
    spec: dict,
    comp_id: str,
) -> tuple[dict[str, dict], int, int]:
    """ELK 输出归一化到 padding 原点，返回 (内部节点相对坐标, 复合态宽, 高)。"""
    inner = {k: v for k, v in positions.items() if k != comp_id}
    if not inner:
        return positions, MIN_COMPOSITE_W, 400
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
    comp_w = max(MIN_COMPOSITE_W, int(max_x - min_x + pad_left + pad_right))
    comp_h = int(max_y - min_y + pad_top + pad_bottom)
    return inner, comp_w, comp_h


def center_inner_initials(spec: dict, inner: dict[str, dict]) -> None:
    """复合态内部 initial 水平居中到其首条边的目标节点正上方。"""
    kinds = {n["id"]: n.get("kind") for n in spec.get("nodes", [])}
    for edge in spec.get("edges", []):
        src, tgt = edge.get("source"), edge.get("target")
        if kinds.get(src) != "initial" or src not in inner or tgt not in inner:
            continue
        inner[src]["x"] = int(inner[tgt]["x"]
                              + (inner[tgt]["width"] - inner[src]["width"]) / 2)


def parse_existing_positions(drawio_path: Path, diagram_id: str) -> dict[str, tuple[float, float]]:
    """读取 drawio 中顶层节点（parent="1"）的现有绝对坐标，作为布局回退。"""
    if not drawio_path.exists():
        return {}
    root = ET.fromstring(drawio_path.read_text(encoding="utf-8"))
    for diagram in root.iter("diagram"):
        if diagram.get("id") != diagram_id:
            continue
        out: dict[str, tuple[float, float]] = {}
        for cell in diagram.iter("mxCell"):
            if cell.get("vertex") == "1" and cell.get("parent") == "1":
                geom = cell.find("mxGeometry")
                if geom is not None:
                    out[cell.get("id", "")] = (float(geom.get("x", 0)),
                                               float(geom.get("y", 0)))
        return out
    return {}


def compute_toplevel_positions(
    spec: dict,
    comp_sizes: dict[str, tuple[int, int]],
    existing: dict[str, tuple[float, float]],
) -> dict[str, dict[str, int]]:
    """顶层节点位置。优先级：layout.positions > 现有 drawio 坐标 > 自动列。

    自动列：复合态按 YAML 顺序左→右排列（顶对齐 first_y）；
    其余未定位节点中，initial 置于其首条边目标正上方，
    外部状态在末列右侧纵向堆叠。
    """
    layout = spec.get("layout", {})
    pos_cfg = layout.get("positions", {}) or {}
    margin_x = int(layout.get("margin_x", MARGIN_X))
    first_y = int(layout.get("first_y", FIRST_Y))
    column_gap = int(layout.get("column_gap", COLUMN_GAP))
    node_spacing = int(layout.get("node_spacing", GAP))

    out: dict[str, dict[str, int]] = {}
    deferred: list[tuple[dict, int, int]] = []
    next_x = margin_x
    for node in spec.get("nodes", []):
        if node.get("parent"):
            continue
        nid = node["id"]
        w, h = comp_sizes.get(nid, node_size(spec, node))
        if nid in pos_cfg:
            x, y = int(pos_cfg[nid]["x"]), int(pos_cfg[nid]["y"])
        elif nid in existing:
            x, y = int(existing[nid][0]), int(existing[nid][1])
        elif node.get("kind") == "composite":
            x, y = next_x, first_y
        else:
            deferred.append((node, w, h))
            continue
        out[nid] = {"x": x, "y": y, "width": w, "height": h}
        next_x = max(next_x, x + w + column_gap)

    side_x, side_y = next_x, first_y
    for node, w, h in deferred:
        nid = node["id"]
        placed = False
        if node.get("kind") == "initial":
            for edge in spec.get("edges", []):
                if edge.get("source") == nid and edge.get("target") in out:
                    t = out[edge["target"]]
                    out[nid] = {"x": t["x"] + (t["width"] - w) // 2,
                                "y": t["y"] - h - 12, "width": w, "height": h}
                    placed = True
                    break
        if not placed:
            out[nid] = {"x": side_x, "y": side_y, "width": w, "height": h}
            side_y += h + node_spacing
        print(f"WARN: {nid} 无 layout.positions 且无现有坐标，已自动放置 "
              f"({out[nid]['x']},{out[nid]['y']})")
    return out


def maybe_update_error_bus(
    spec: dict,
    yaml_path: Path,
    top: dict[str, dict[str, int]],
) -> None:
    """meta.error_bus_x 缺失或 auto 时，按 composite_id 外框右缘 + BUS_INSET 回填。"""
    meta = spec["meta"]
    comp_id = meta.get("composite_id")
    bus = meta.get("error_bus_x")
    if not comp_id or comp_id not in top:
        return
    if bus is not None and str(bus) != "auto":
        return
    bus_x = top[comp_id]["x"] + top[comp_id]["width"] + BUS_INSET
    text = yaml_path.read_text(encoding="utf-8")
    if re.search(r"error_bus_x:", text):
        text = re.sub(r"(error_bus_x:\s*)\S+", rf"\g<1>{bus_x}", text, count=1)
    else:
        text = re.sub(r"(meta:\n)", rf"\g<1>  error_bus_x: {bus_x}\n", text, count=1)
    yaml_path.write_text(text, encoding="utf-8")
    meta["error_bus_x"] = bus_x
    print(f"error_bus_x auto → {bus_x} (written back to {yaml_path.name})")


def patch_geometry(text: str, cell_id: str, geom: dict[str, int]) -> str:
    pattern = (
        rf'(<mxCell id="{re.escape(cell_id)}"[^>]*>\s*<mxGeometry x=")-?[\d.]+(" y=")-?[\d.]+'
        rf'(" width=")[\d.]+(" height=")[\d.]+(" as="geometry"/>)'
    )
    repl = (
        rf'\g<1>{geom["x"]}\g<2>{geom["y"]}\g<3>{geom.get("width", 240)}'
        rf'\g<4>{geom.get("height", 118)}\g<5>'
    )
    return re.sub(pattern, repl, text, count=1)


def apply_composite_layout(
    spec: dict,
    yaml_path: Path,
    drawio_path: Path,
    diagram_id: str,
    engine: str,
) -> None:
    all_pos: dict[str, dict[str, int]] = {}
    comp_sizes: dict[str, tuple[int, int]] = {}
    for comp_id in composite_ids(spec):
        graph = build_composite_graph(spec, comp_id)
        raw = run_layout_engine(spec, graph)
        inner, comp_w, comp_h = normalize_inner_positions(raw, spec, comp_id)
        center_inner_initials(spec, inner)
        all_pos.update(inner)
        comp_sizes[comp_id] = (comp_w, comp_h)
        print(f"  composite {comp_id}: {comp_w}x{comp_h}, inner nodes={len(inner)}")

    existing = parse_existing_positions(drawio_path, diagram_id)
    top = compute_toplevel_positions(spec, comp_sizes, existing)
    all_pos.update(top)
    maybe_update_error_bus(spec, yaml_path, top)

    text = drawio_path.read_text(encoding="utf-8")
    for cell_id, geom in all_pos.items():
        text = patch_geometry(text, cell_id, geom)
    page_h = max((g["y"] + g["height"] for g in top.values()), default=800) + 240
    page_w = max((g["x"] + g["width"] for g in top.values()), default=900) + 240
    text = re.sub(
        rf'(<diagram id="{re.escape(diagram_id)}"[\s\S]*?pageWidth=")\d+(" pageHeight=")\d+(")',
        rf'\g<1>{page_w}\g<2>{page_h}\g<3>',
        text,
        count=1,
    )
    if '<mxCell id="fsm_note"' in text:
        label = "Dagre" if engine == "dagre" else "ELK.js"
        note = (
            f"&lt;b&gt;自动布局 ({label})&lt;/b&gt;&#xa;"
            "• 各复合态内部主链 layered DOWN · fail bus / 走廊由 YAML 绘制&#xa;"
            f"• layout_fsm_elk.py {yaml_path.name} → apply_fsm_edges.py"
        )
        text = re.sub(
            r'(<mxCell id="fsm_note" value=")[^"]+(")',
            rf'\1{note}\2',
            text,
            count=1,
        )
    drawio_path.write_text(text, encoding="utf-8")
    print(f"Auto layout ({engine}, composite): composites={len(comp_sizes)}, "
          f"nodes={len(all_pos)}, page={page_w}x{page_h}")


def main() -> None:
    yaml_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "fsm_edges.yaml"
    spec = load_spec(yaml_path)
    drawio_path = ROOT / spec["meta"].get("drawio_file", "firmware-upgrade-flow.drawio")
    diagram_id = spec["meta"].get("diagram", "pc-tools-fsm")
    engine = spec.get("layout", {}).get("engine", "elk")

    if has_composite(spec):
        apply_composite_layout(spec, yaml_path, drawio_path, diagram_id, engine)
    else:
        apply_flat_layout(spec, drawio_path, diagram_id, engine)

    apply_script = ROOT / "apply_fsm_edges.py"
    if apply_script.exists():
        subprocess.run([sys.executable, str(apply_script), str(yaml_path)], check=True)


if __name__ == "__main__":
    main()
