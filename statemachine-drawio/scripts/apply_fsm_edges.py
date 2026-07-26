"""Rebuild FSM edges in draw.io from a YAML spec (single source of truth).

通用版：所有项目特定信息来自 YAML（meta + nodes + edges），支持命令行指定 YAML：

    python apply_fsm_edges.py                          # 默认 fsm_edges.yaml
    python apply_fsm_edges.py complex_fsm_edges.yaml   # 另一台状态机
"""
from __future__ import annotations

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

STICKY_SUFFIX: dict[str, str] = {
    "initial": "connectable=1;perimeter=ellipsePerimeter;outlineConnect=1;",
    "choice": "connectable=1;perimeter=rhombusPerimeter;outlineConnect=1;",
    "final": "connectable=1;perimeter=ellipsePerimeter;outlineConnect=1;",
}


def load_spec(yaml_path: Path) -> dict:
    if yaml is None:
        raise SystemExit("PyYAML required: pip install pyyaml")
    with yaml_path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def id_sets(spec: dict) -> dict[str, list[str]]:
    sets: dict[str, list[str]] = {"initial": [], "choice": [], "final": [], "state": []}
    for node in spec.get("nodes", []):
        kind = node.get("kind")
        if kind in sets:
            sets[kind].append(node["id"])
    return sets


def parse_diagram_root(text: str, diagram_id: str) -> ET.Element:
    root = ET.fromstring(text)
    for diagram in root.iter("diagram"):
        if diagram.get("id") == diagram_id:
            model = diagram.find("mxGraphModel/root")
            if model is None:
                raise SystemExit(f"mxGraphModel root missing in diagram {diagram_id}")
            return model
    raise SystemExit(f"Diagram {diagram_id} not found in drawio file")


def parse_vertex_layout(root: ET.Element) -> dict[str, dict[str, float]]:
    parent_of: dict[str, str] = {}
    raw: dict[str, dict[str, float]] = {}
    for cell in root.iter("mxCell"):
        if cell.get("vertex") != "1":
            continue
        cell_id = cell.get("id")
        if not cell_id:
            continue
        parent_of[cell_id] = cell.get("parent", "1")
        geom = cell.find("mxGeometry")
        if geom is None:
            continue
        raw[cell_id] = {
            "x": float(geom.get("x", 0)),
            "y": float(geom.get("y", 0)),
            "width": float(geom.get("width", 0)),
            "height": float(geom.get("height", 118)),
        }

    layout: dict[str, dict[str, float]] = {}
    for cell_id, geom in raw.items():
        abs_x = geom["x"]
        abs_y = geom["y"]
        parent_id = parent_of.get(cell_id, "1")
        while parent_id not in ("0", "1") and parent_id in raw:
            abs_x += raw[parent_id]["x"]
            abs_y += raw[parent_id]["y"]
            parent_id = parent_of.get(parent_id, "1")
        layout[cell_id] = {
            **geom,
            "abs_x": abs_x,
            "abs_y": abs_y,
        }
    return layout


def parse_parent_map(root: ET.Element) -> dict[str, str]:
    parent_of: dict[str, str] = {}
    for cell in root.iter("mxCell"):
        if cell.get("vertex") == "1" and cell.get("id"):
            parent_of[cell.get("id")] = cell.get("parent", "1")
    return parent_of


def ensure_style_suffix(style: str, suffix: str) -> str:
    updated = style
    for token in suffix.split(";"):
        if not token:
            continue
        key = token.split("=")[0]
        if f"{key}=" not in updated:
            updated = token + ";" + updated
    return updated


def patch_cell_style(text: str, cell_id: str, suffix: str) -> str:
    pattern = rf'(<mxCell id="{re.escape(cell_id)}"[^>]*style=")([^"]*)(")'
    def repl(m: re.Match[str]) -> str:
        return f'{m.group(1)}{ensure_style_suffix(m.group(2), suffix)}{m.group(3)}'
    return re.sub(pattern, repl, text, count=1)


def patch_fsm_vertices(text: str, ids: dict[str, list[str]]) -> str:
    old = "rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=none;"
    new = (
        "rounded=1;arcSize=12;whiteSpace=wrap;html=1;"
        "fillColor=#ffffff;fillOpacity=0;strokeColor=#000000;strokeOpacity=0;strokeWidth=1;"
    )
    text = text.replace(old, new)
    for cell_id in ids["state"]:
        text = patch_cell_style(text, cell_id, "resizeWidth=0;")
    for cid in ids["initial"]:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["initial"])
    for cid in ids["choice"]:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["choice"])
    for cid in ids["final"]:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["final"])
        text = patch_cell_style(text, f"{cid}_inner", "connectable=0;")
    return text


def resolve_edge_parent(edge: dict, parent_of: dict[str, str], composite_id: str) -> str:
    source = edge["source"]
    target = edge["target"]
    sp = parent_of.get(source, "1")
    tp = parent_of.get(target, "1")
    if edge.get("route") == "fail_to_error" and sp == composite_id:
        return composite_id
    if sp == tp and sp not in ("0", "1"):
        return sp
    if sp == composite_id and tp == composite_id:
        return composite_id
    return str(edge.get("parent", "1"))


def remove_error_bus(text: str) -> str:
    return re.sub(
        r'\n        <mxCell id="fsm_error_bus"[^>]*edge="1"[\s\S]*?</mxCell>',
        "",
        text,
    )


def build_error_bus_xml(
    layout: dict[str, dict[str, float]],
    spec: dict,
    composite_id: str,
    parent_of: dict[str, str],
) -> str:
    if composite_id not in layout:
        return ""
    comp = layout[composite_id]
    bus_x = float(spec["meta"].get("error_bus_x", 810))
    rel_x = bus_x - comp["abs_x"]
    fail_sources = [
        e["source"] for e in spec["edges"]
        if e.get("route") == "fail_to_error"
        and parent_of.get(e["source"]) == composite_id
    ]
    ys: list[float] = []
    for sid in fail_sources:
        if sid not in layout:
            continue
        src = layout[sid]
        ys.append(src["abs_y"] + src["height"] / 2.0 - comp["abs_y"])
    if not ys:
        return ""
    y1 = max(20.0, min(ys) - 20.0)
    y2 = min(comp["height"] - 20.0, max(ys) + 20.0)
    rx = int(rel_x) if rel_x == int(rel_x) else rel_x
    ry1 = int(y1) if y1 == int(y1) else round(y1, 1)
    ry2 = int(y2) if y2 == int(y2) else round(y2, 1)
    # Waypoints are interpreted in the edge parent's coordinate space
    # (parent = composite → composite-relative). Plain mxPoint only:
    # draw.io ignores as="offset" points and auto-routes.
    return (
        f'        <mxCell id="fsm_error_bus" value="" '
        f'style="endArrow=none;dashed=1;html=1;strokeColor=#b85450;strokeWidth=1;" '
        f'edge="1" parent="{composite_id}">\n'
        f'          <mxGeometry relative="1" as="geometry">\n'
        f'            <Array as="points">\n'
        f'              <mxPoint x="{rx}" y="{ry1}"/>\n'
        f'              <mxPoint x="{rx}" y="{ry2}"/>\n'
        f'            </Array>\n'
        f"          </mxGeometry>\n"
        f"        </mxCell>"
    )


def anchor_style(exit_a: dict | None, entry_a: dict | None) -> str:
    parts: list[str] = []
    if exit_a:
        parts.append(f"exitX={exit_a['x']};exitY={exit_a['y']}")
    if entry_a:
        parts.append(f"entryX={entry_a['x']};entryY={entry_a['y']}")
    return ";".join(parts)


def align_ratio(
    host: dict[str, float],
    peer: dict[str, float],
    axis: str,
) -> float:
    if axis == "y":
        peer_center = peer["abs_y"] + peer["height"] / 2.0
        ratio = (peer_center - host["abs_y"]) / host["height"]
    else:
        peer_center = peer["abs_x"] + peer["width"] / 2.0
        ratio = (peer_center - host["abs_x"]) / host["width"]
    return round(max(0.02, min(0.98, ratio)), 4)


def resolve_anchors(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
) -> tuple[dict | None, dict | None]:
    route_name = edge.get("route")
    routing = spec["routing"]
    exit_a = edge.get("exit")
    entry_a = edge.get("entry")
    if route_name and route_name in routing:
        route = routing[route_name]
        exit_a = exit_a or route.get("exit")
        entry_a = entry_a or route.get("entry")

    if edge.get("entry_mode") == "align_with":
        host_id = edge["target"]
        align_id = edge.get("entry_align", host_id)
        if host_id in layout and align_id in layout:
            ratio = align_ratio(layout[host_id], layout[align_id], "y")
            entry_a = {
                "x": edge.get("entry_x", 0.5),
                "y": ratio,
            }

    if edge.get("exit_mode") == "align_with":
        host_id = edge["source"]
        align_id = edge.get("exit_align", edge["target"])
        if host_id in layout and align_id in layout:
            ratio = align_ratio(layout[host_id], layout[align_id], "y")
            exit_a = {
                "x": edge.get("exit_x", 0.5),
                "y": ratio,
            }

    return exit_a, entry_a


def build_style(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
) -> str:
    base = spec["meta"]["edge_style_base"].replace("\n", "").replace("; ", ";").strip()
    exit_a, entry_a = resolve_anchors(edge, spec, layout)
    anchor = anchor_style(exit_a, entry_a)
    stroke_name = edge.get("stroke", "black")
    stroke = spec["stroke_presets"][stroke_name]
    stroke_parts = [f"{k}={v}" for k, v in stroke.items()]
    route_name = edge.get("route")
    if route_name and route_name in spec["routing"]:
        port_c = spec["routing"][route_name].get("port_constraint")
        if port_c:
            stroke_parts.append(f"portConstraint={port_c}")
    if edge.get("dashed"):
        stroke_parts.append("dashed=1")
    meta = spec["meta"]
    font_size = edge.get("font_size", meta.get("font_size"))
    stroke_width = edge.get("stroke_width", meta.get("stroke_width"))
    if font_size is not None:
        stroke_parts.append(f"fontSize={font_size}")
    if stroke_width is not None:
        stroke_parts.append(f"strokeWidth={stroke_width}")
    jump_style = meta.get("jump_style")
    if jump_style and (edge.get("jump") or edge.get("route") in ("retry_top", "cancel_err_route", "return_idle")):
        stroke_parts.append(f"jumpStyle={jump_style}")
    style = ";".join(stroke_parts + ([anchor] if anchor else []) + [base])
    return style


def _anchor_ratio(edge: dict, spec: dict, which: str, default: float) -> float:
    a = edge.get(which)
    if a and "y" in a:
        return float(a["y"])
    route_name = edge.get("route")
    if route_name and route_name in spec["routing"]:
        preset_a = spec["routing"][route_name].get(which)
        if preset_a and "y" in preset_a:
            return float(preset_a["y"])
    return default


def _anchor_x_ratio(edge: dict, spec: dict, which: str, default: float) -> float:
    a = edge.get(which)
    if a and "x" in a:
        return float(a["x"])
    route_name = edge.get("route")
    if route_name and route_name in spec["routing"]:
        preset_a = spec["routing"][route_name].get(which)
        if preset_a and "x" in preset_a:
            return float(preset_a["x"])
    return default


def resolve_waypoints(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
    composite_id: str,
) -> list[tuple[float, float, str]]:
    """Return waypoints as (offset_x, offset_y_px, bind_cell_id).

    Offsets are relative to the bind cell's absolute origin; build_geometry
    converts them into the edge parent's coordinate space.
    """
    route_name = edge.get("route")
    mode = edge.get("waypoint_mode")
    if not mode and route_name and route_name in spec["routing"]:
        mode = spec["routing"][route_name].get("waypoint_mode")
    if not mode:
        return []

    source_id = edge["source"]
    target_id = edge["target"]
    meta = spec["meta"]

    if mode == "left_lane":
        # Dedicated side lane for rollback-to-upstream edges (lane_offset > 0 → right side)
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        lane_offset = float(edge.get("lane_offset", meta.get("loop_lane_offset_x", -200)))
        exit_ratio = _anchor_ratio(edge, spec, "exit", 0.5)
        entry_ratio = _anchor_ratio(edge, spec, "entry", 0.5)
        lane_abs_x = src["abs_x"] + lane_offset
        return [
            (lane_offset, exit_ratio * src["height"], source_id),
            (lane_abs_x - tgt["abs_x"], entry_ratio * tgt["height"], target_id),
        ]

    if mode == "h_lane":
        # 水平走廊：出口(顶/底) → lane_y 走廊 → 目标入口正上/下方 → 自动进锚
        # 用于被复合态/主链挡住时的绕行（lane_pad 微调落点 x 避免贴框）
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        lane_y = float(edge.get("lane_y", meta.get("top_bus_y", 30)))
        exit_rx = _anchor_x_ratio(edge, spec, "exit", 0.5)
        entry_rx = _anchor_x_ratio(edge, spec, "entry", 0.5)
        pad = float(edge.get("lane_pad", 0))
        tgt_entry_x = tgt["abs_x"] + entry_rx * tgt["width"]
        return [
            (exit_rx * src["width"], lane_y - src["abs_y"], source_id),
            (tgt_entry_x + pad - src["abs_x"], lane_y - src["abs_y"], source_id),
        ]

    if mode == "down_bus":
        # 分支 fail：底部出 → 下行到共享水平车道 lane_y（避开同排兄弟框）→ error bus
        if source_id not in layout:
            return []
        src = layout[source_id]
        bus_x = float(meta.get("error_bus_x", 810))
        lane_y = float(edge.get("lane_y", meta.get("branch_fail_lane_y", 0)))
        exit_x_ratio = _anchor_x_ratio(edge, spec, "exit", 0.5)
        return [
            (exit_x_ratio * src["width"], lane_y - src["abs_y"], source_id),
            (bus_x - src["abs_x"], lane_y - src["abs_y"], source_id),
        ]

    if mode == "cancel_left":
        host_id = composite_id
        align_id = edge.get("exit_align", edge["target"])
        if host_id not in layout or align_id not in layout:
            return []
        host = layout[host_id]
        ratio = align_ratio(host, layout[align_id], "y")
        offset_y = ratio * host["height"]
        return [(0, offset_y, host_id)]

    if mode == "return_idle":
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        bus_x = float(meta.get("return_bus_x", 150))
        return [
            (bus_x - src["abs_x"], src["height"] / 2.0, source_id),
            (bus_x - tgt["abs_x"], tgt["height"], target_id),
        ]

    if mode == "retry_top":
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        top_y = float(meta.get("top_bus_y", 30))
        lane_y = top_y - src["abs_y"]
        tgt_center_x = tgt["abs_x"] + tgt["width"] / 2.0
        return [
            (src["width"] / 2.0, lane_y, source_id),
            (tgt_center_x - src["abs_x"], lane_y, source_id),
            (tgt["width"] / 2.0, top_y - tgt["abs_y"], target_id),
        ]

    if mode == "cancel_err":
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        bus_x = float(meta.get("return_bus_x", 150))
        return [
            (bus_x - src["abs_x"], src["height"], source_id),
            (bus_x - tgt["abs_x"], 0, target_id),
        ]

    if source_id not in layout:
        raise SystemExit(f"Source cell {source_id} not found for edge {edge['id']}")
    src = layout[source_id]
    height = src["height"] or 118.0

    if mode == "error_bus":
        bus_x = float(meta.get("error_bus_x", 810))
        offset_x = bus_x - src["abs_x"]
        offset_y = height / 2.0
        return [(offset_x, offset_y, source_id)]

    if mode == "left_loop":
        lane_offset = float(meta.get("loop_lane_offset_x", -200))
        pts: list[tuple[float, float, str]] = [
            (lane_offset, height / 2.0, source_id),
        ]
        if target_id != source_id and target_id in layout:
            # Cross-state fallback: second waypoint aligns to target entry height
            tgt = layout[target_id]
            entry_ratio = _anchor_ratio(edge, spec, "entry", 0.25)
            lane_abs_x = src["abs_x"] + lane_offset
            pts.append(
                (lane_abs_x - tgt["abs_x"], entry_ratio * tgt["height"], target_id)
            )
        else:
            pts.append((lane_offset, height * 0.25, source_id))
        return pts
    return []


def build_geometry(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
    composite_id: str,
    parent_id: str,
) -> str:
    # draw.io IGNORES relative waypoints (as="offset" parent="…") and silently
    # auto-routes the edge. Emit plain mxPoint waypoints in the EDGE PARENT's
    # coordinate space (parent="1" → page-absolute; parent=composite → relative
    # to the composite origin). Re-run this script after moving nodes.
    waypoints = resolve_waypoints(edge, spec, layout, composite_id)
    label_pos = edge.get("label_position")
    x_attr = f' x="{label_pos}"' if label_pos is not None else ""
    if not waypoints:
        return f'          <mxGeometry{x_attr} relative="1" as="geometry"/>'
    pcell = layout.get(parent_id)
    px = pcell["abs_x"] if pcell else 0.0
    py = pcell["abs_y"] if pcell else 0.0
    lines = [f'          <mxGeometry{x_attr} relative="1" as="geometry">', '            <Array as="points">']
    for offset_x, offset_y, bind_id in waypoints:
        cell = layout.get(bind_id)
        abs_x = offset_x + (cell["abs_x"] if cell else 0.0) - px
        abs_y = offset_y + (cell["abs_y"] if cell else 0.0) - py
        ax = int(abs_x) if abs_x == int(abs_x) else round(abs_x, 2)
        ay = int(abs_y) if abs_y == int(abs_y) else round(abs_y, 2)
        lines.append(f'              <mxPoint x="{ax}" y="{ay}"/>')
    lines.append("            </Array>")
    lines.append("          </mxGeometry>")
    return "\n".join(lines)


def xml_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def build_edge_xml(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
    parent_of: dict[str, str],
    composite_id: str,
) -> str:
    eid = edge["id"]
    label = edge.get("label", "")
    value_attr = f' value="{xml_escape(label).replace(chr(10), "&#xa;")}"' if label else ""
    style = build_style(edge, spec, layout)
    parent = resolve_edge_parent(edge, parent_of, composite_id)
    source = edge["source"]
    target = edge["target"]
    geom = build_geometry(edge, spec, layout, composite_id, parent)
    return (
        f'        <mxCell id="{eid}"{value_attr} style="{style}" edge="1" '
        f'parent="{parent}" source="{source}" target="{target}">\n'
        f"{geom}\n"
        f"        </mxCell>"
    )


def remove_existing_edges(text: str, edge_ids: list[str]) -> str:
    for eid in edge_ids:
        text = re.sub(
            rf'\n        <mxCell id="{re.escape(eid)}"[^>]*edge="1"[\s\S]*?</mxCell>',
            "",
            text,
        )
    return text


def insert_edges(text: str, edges_xml: str, diagram_id: str) -> str:
    # 定位目标 diagram 的结束标签（多页文件只插到本页末尾）
    start = text.find(f'<diagram id="{diagram_id}"')
    if start == -1:
        raise SystemExit(f"Diagram {diagram_id} not found for edge insertion")
    end_marker = '      </root>\n    </mxGraphModel>\n  </diagram>'
    end = text.find(end_marker, start)
    if end == -1:
        raise SystemExit(f"Diagram {diagram_id} closing tags not found")
    insertion = f"\n{edges_xml}\n"
    return text[:end] + insertion + text[end:]


def apply(yaml_path: Path) -> None:
    spec = load_spec(yaml_path)
    meta = spec["meta"]
    drawio_path = ROOT / meta.get("drawio_file", "firmware-upgrade-flow.drawio")
    diagram_id = meta["diagram"]
    composite_id = meta.get("composite_id", "fsm_upgrading")
    ids = id_sets(spec)

    text = drawio_path.read_text(encoding="utf-8")
    if f'diagram id="{diagram_id}"' not in text:
        raise SystemExit(f"Diagram {diagram_id} not found in drawio file")
    text = patch_fsm_vertices(text, ids)
    root = parse_diagram_root(text, diagram_id)
    layout = parse_vertex_layout(root)
    parent_of = parse_parent_map(root)
    edges_xml = "\n".join(
        build_edge_xml(e, spec, layout, parent_of, composite_id) for e in spec["edges"]
    )
    bus_xml = build_error_bus_xml(layout, spec, composite_id, parent_of)
    text = remove_existing_edges(text, [e["id"] for e in spec["edges"]])
    text = remove_error_bus(text)
    text = insert_edges(text, edges_xml + ("\n" + bus_xml if bus_xml else ""), diagram_id)
    drawio_path.write_text(text, encoding="utf-8")
    ET.parse(drawio_path)
    print(f"Applied {len(spec['edges'])} edges from {yaml_path.name} → {drawio_path.name}#{diagram_id}")
    validate_script = ROOT / "validate_sticky_edges.py"
    if validate_script.exists():
        result = subprocess.run(
            [sys.executable, str(validate_script), str(drawio_path), diagram_id,
             str(yaml_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        print(result.stdout.strip())
        if result.returncode != 0:
            print(result.stderr.strip())
            raise SystemExit(result.returncode)


if __name__ == "__main__":
    apply(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "fsm_edges.yaml")
