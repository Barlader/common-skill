"""Validate FSM diagram edges are sticky and lanes don't cross state boxes.

用法：
    python validate_sticky_edges.py [drawio_file] [diagram_id] [fsm_edges.yaml]
    默认：firmware-upgrade-flow.drawio / pc-tools-fsm

校验的边集合：传入 YAML 时取 YAML `edges` 的 id；否则回退为 id 匹配
fsm_e 前缀的边。（fsm_error_bus 为装饰线，无锚点/端点，不参与校验。）
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parent

REQUIRED_EDGE_TOKENS = ("exitPerimeter=1", "entryPerimeter=1", "edgeStyle=orthogonalEdgeStyle")
REQUIRED_STATE_TOKENS = ("connectable=1", "perimeter=rectanglePerimeter", "outlineConnect=1")
REQUIRED_COMPOSITE_TOKENS = ("recursiveResize=0", "connectable=1", "perimeter=rectanglePerimeter")


def parse_diagram_root(text: str, diagram_id: str) -> ET.Element:
    root = ET.fromstring(text)
    for diagram in root.iter("diagram"):
        if diagram.get("id") == diagram_id:
            model = diagram.find("mxGraphModel/root")
            if model is not None:
                return model
    raise SystemExit(f"Diagram {diagram_id} not found")


def check_fractional_absolute_point(x: str, y: str) -> bool:
    try:
        xf = float(x)
        yf = float(y)
    except ValueError:
        return False
    return abs(xf) > 2 and 0 < abs(yf) < 2


def anchor_abs(cell_geom: dict[str, float], rx: float, ry: float) -> tuple[float, float]:
    return (cell_geom["abs_x"] + rx * cell_geom["width"],
            cell_geom["abs_y"] + ry * cell_geom["height"])


def parse_anchor(style: str, key: str) -> tuple[float, float] | None:
    m = re.search(rf"{key}X=([\d.]+);{key}Y=([\d.]+)", style)
    if not m:
        return None
    return (float(m.group(1)), float(m.group(2)))


def segment_hits_rect(p1: tuple[float, float], p2: tuple[float, float],
                      rect: dict[str, float], eps: float = 2.0) -> bool:
    """Axis-aligned segment crosses rect interior (touching border is OK)."""
    x1, y1 = p1
    x2, y2 = p2
    rx1 = rect["abs_x"] + eps
    rx2 = rect["abs_x"] + rect["width"] - eps
    ry1 = rect["abs_y"] + eps
    ry2 = rect["abs_y"] + rect["height"] - eps
    if abs(x1 - x2) < 0.01:
        if not (rx1 < x1 < rx2):
            return False
        lo, hi = min(y1, y2), max(y1, y2)
        return min(hi, ry2) - max(lo, ry1) > 1.0
    if abs(y1 - y2) < 0.01:
        if not (ry1 < y1 < ry2):
            return False
        lo, hi = min(x1, x2), max(x1, x2)
        return min(hi, rx2) - max(lo, rx1) > 1.0
    return False


def load_checked_edge_ids(yaml_path: Path) -> set[str] | None:
    """从 YAML 读取受检边 id 集合（含 fail bus 装饰线）。"""
    if yaml is None:
        print("WARN: PyYAML missing, fall back to fsm_e prefix matching")
        return None
    with yaml_path.open(encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    ids = {e["id"] for e in spec.get("edges", [])}
    return ids


def validate(drawio: Path, diagram_id: str, yaml_path: Path | None = None) -> int:
    text = drawio.read_text(encoding="utf-8")
    root = parse_diagram_root(text, diagram_id)
    errors: list[str] = []
    edge_ids = load_checked_edge_ids(yaml_path) if yaml_path else None

    def is_fsm_edge(cid: str) -> bool:
        if edge_ids is not None:
            return cid in edge_ids
        return bool(re.match(r"^fsm_e(_|\d)", cid))

    # Vertex layout in absolute coords (accumulate parent offsets)
    layout: dict[str, dict[str, float]] = {}
    parent_of: dict[str, str] = {}
    styles: dict[str, str] = {}
    for cell in root.iter("mxCell"):
        if cell.get("vertex") != "1" or not cell.get("id"):
            continue
        cid = cell.get("id")
        parent_of[cid] = cell.get("parent", "1")
        styles[cid] = cell.get("style", "")
        geom = cell.find("mxGeometry")
        if geom is not None:
            layout[cid] = {
                "x": float(geom.get("x", 0)),
                "y": float(geom.get("y", 0)),
                "width": float(geom.get("width", 0)),
                "height": float(geom.get("height", 118)),
            }
    for cid, geom in layout.items():
        ax, ay = geom["x"], geom["y"]
        pid = parent_of.get(cid, "1")
        while pid not in ("0", "1") and pid in layout:
            ax += layout[pid]["x"]
            ay += layout[pid]["y"]
            pid = parent_of.get(pid, "1")
        geom["abs_x"], geom["abs_y"] = ax, ay

    obstacle_ids = [
        cid for cid in layout
        if "perimeter=rectanglePerimeter" in styles.get(cid, "")
    ]

    def is_descendant(nid: str, ancestor: str) -> bool:
        pid = parent_of.get(nid, "1")
        while pid not in ("0", "1"):
            if pid == ancestor:
                return True
            pid = parent_of.get(pid, "1")
        return False

    def skip_obstacle(obs_id: str, src_id: str, tgt_id: str) -> bool:
        if obs_id in (src_id, tgt_id):
            return True
        # 复合态：端点在其内部（或即其自身）的边必然穿越边界，不算冲突；
        # 内部正确性由内层 State 障碍检查保证
        if "container=1" in styles.get(obs_id, ""):
            if is_descendant(src_id, obs_id) or is_descendant(tgt_id, obs_id):
                return True
        return False

    for cell in root.iter("mxCell"):
        cid = cell.get("id", "")
        style = cell.get("style", "")

        if cell.get("vertex") == "1":
            # State 格子（HTML 表格式样 + autosize）
            if "autosize=1" in style and "border-radius:12px" in cell.get("value", ""):
                for token in REQUIRED_STATE_TOKENS:
                    if token not in style:
                        errors.append(f"State {cid} missing {token}")
                geom = cell.find("mxGeometry")
                if geom is not None and geom.get("height") == "0":
                    errors.append(f"State {cid} has height=0")

            # 复合态
            if "container=1" in style:
                for token in REQUIRED_COMPOSITE_TOKENS:
                    if token not in style:
                        errors.append(f"Composite {cid} missing {token}")

            # 伪节点（initial / choice / final 外圈）：可连接 + 四边锚点
            if ("ellipsePerimeter" in style or "rhombusPerimeter" in style) \
                    and "connectable=0" not in style:
                if "connectable=1" not in style:
                    errors.append(f"Node {cid} missing connectable=1")
                if "outlineConnect=1" not in style:
                    errors.append(f"Node {cid} missing outlineConnect=1")

        if cell.get("edge") == "1" and is_fsm_edge(cid):
            for token in REQUIRED_EDGE_TOKENS:
                if token not in style:
                    errors.append(f"Edge {cid} missing {token}")
            if not cell.get("source") or not cell.get("target"):
                errors.append(f"Edge {cid} missing source/target")

            geom = cell.find("mxGeometry")
            if geom is not None:
                for pt in geom.iter("mxPoint"):
                    if pt.get("as") in ("sourcePoint", "targetPoint"):
                        continue
                    if pt.get("as") == "offset":
                        errors.append(
                            f"Edge {cid} uses as=\"offset\" waypoint "
                            f"- draw.io ignores relative waypoints; re-run apply_fsm_edges.py"
                        )
                        continue
                    x = pt.get("x", "")
                    y = pt.get("y", "")
                    if check_fractional_absolute_point(x, y):
                        errors.append(
                            f"Edge {cid} has suspicious absolute waypoint ({x},{y})"
                        )

            # Crossing check: path must not pass through unrelated state boxes
            src_id, tgt_id = cell.get("source"), cell.get("target")
            if src_id in layout and tgt_id in layout:
                exit_a = parse_anchor(style, "exit") or (0.5, 0.5)
                entry_a = parse_anchor(style, "entry") or (0.5, 0.5)
                pts: list[tuple[float, float]] = [
                    anchor_abs(layout[src_id], *exit_a),
                ]
                edge_parent = cell.get("parent", "1")
                p_geom = layout.get(edge_parent, {"abs_x": 0.0, "abs_y": 0.0})
                if geom is not None:
                    for pt in geom.iter("mxPoint"):
                        if pt.get("as") in ("sourcePoint", "targetPoint", "offset"):
                            continue
                        try:
                            pts.append((
                                float(pt.get("x", 0)) + p_geom["abs_x"],
                                float(pt.get("y", 0)) + p_geom["abs_y"],
                            ))
                        except ValueError:
                            pass
                pts.append(anchor_abs(layout[tgt_id], *entry_a))
                for obs_id in obstacle_ids:
                    if skip_obstacle(obs_id, src_id, tgt_id):
                        continue
                    rect = layout[obs_id]
                    for i in range(len(pts) - 1):
                        if segment_hits_rect(pts[i], pts[i + 1], rect):
                            errors.append(
                                f"Edge {cid} crosses state {obs_id} "
                                f"(lane collides with box; adjust lane constants)"
                            )
                            break

    if errors:
        print("STICKY VALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    edge_count = sum(1 for c in root.iter("mxCell")
                     if c.get("edge") == "1" and is_fsm_edge(c.get("id", "")))
    print(f"Sticky validation OK ({edge_count} FSM edges)")
    return 0


if __name__ == "__main__":
    drawio = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "firmware-upgrade-flow.drawio"
    diagram = sys.argv[2] if len(sys.argv) > 2 else "pc-tools-fsm"
    yaml_arg = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    sys.exit(validate(drawio, diagram, yaml_arg))
