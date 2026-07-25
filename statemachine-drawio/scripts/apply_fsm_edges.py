"""Rebuild PC Tools FSM edges in draw.io from fsm_edges.yaml (single source of truth)."""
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
YAML_PATH = ROOT / "fsm_edges.yaml"
DRAWIO_PATH = ROOT / "firmware-upgrade-flow.drawio"
DIAGRAM_ID = "pc-tools-fsm"

STICKY_SUFFIX: dict[str, str] = {
    "initial": "connectable=1;perimeter=ellipsePerimeter;outlineConnect=1;",
    "choice": "connectable=1;perimeter=rhombusPerimeter;outlineConnect=1;",
    "final": "connectable=1;perimeter=ellipsePerimeter;outlineConnect=1;",
}

INITIAL_IDS = {"fsm_root_init", "fsm_upg_init"}
CHOICE_IDS = {"fsm_choice_verify"}
FINAL_OUTER_IDS = {"fsm_success_outer"}
FAIL_SOURCE_IDS = {
    "fsm_connect",
    "fsm_load",
    "fsm_send_ui_touch",
    "fsm_wait_flash",
    "fsm_send_wifi",
    "fsm_wait_wifi",
    "fsm_wait_touch",
    "fsm_wait_ui",
    "fsm_choice_verify",
}


def load_spec() -> dict:
    if yaml is None:
        raise SystemExit("PyYAML required: pip install pyyaml")
    with YAML_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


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


def patch_state_hulls(text: str) -> str:
    old = "rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=none;"
    new = (
        "rounded=1;arcSize=12;whiteSpace=wrap;html=1;"
        "fillColor=#ffffff;fillOpacity=0;strokeColor=#000000;strokeOpacity=0;strokeWidth=1;"
    )
    text = text.replace(old, new)
    for cell_id in (
        "fsm_idle", "fsm_connect", "fsm_load", "fsm_send_ui_touch", "fsm_wait_flash",
        "fsm_send_wifi", "fsm_wait_wifi", "fsm_wait_touch", "fsm_wait_ui", "fsm_verify",
        "fsm_error", "cmp_state_tpl", "cmp_state_ex", "cmp_state_simple", "cmp_comp_state",
    ):
        text = patch_cell_style(text, cell_id, "resizeWidth=0;")
    return text


def patch_fsm_vertices(text: str) -> str:
    text = patch_state_hulls(text)
    for cid in INITIAL_IDS:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["initial"])
    for cid in CHOICE_IDS:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["choice"])
    for cid in FINAL_OUTER_IDS:
        text = patch_cell_style(text, cid, STICKY_SUFFIX["final"])
    text = patch_cell_style(text, "fsm_success_inner", "connectable=0;")
    return text


def fix_final_state_group(text: str) -> str:
    if 'parent="fsm_success_outer"' in text and 'id="fsm_success_inner"' in text:
        inner_block = re.search(r'id="fsm_success_inner"[^>]*parent="fsm_success_outer"', text)
        if inner_block:
            geom_m = re.search(
                r'id="fsm_success_inner"[\s\S]*?<mxGeometry x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"',
                text,
            )
            if geom_m and int(geom_m.group(1)) < 100 and int(geom_m.group(2)) < 100:
                return text
    outer_m = re.search(
        r'<mxCell id="fsm_success_outer"[^>]*vertex="1" parent="1">\s*'
        r'<mxGeometry x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" as="geometry"/>',
        text,
    )
    inner_m = re.search(
        r'<mxCell id="fsm_success_inner"[^>]*vertex="1" parent="1">\s*'
        r'<mxGeometry x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" as="geometry"/>',
        text,
    )
    if not outer_m or not inner_m:
        return text
    ox, oy = int(outer_m.group(1)), int(outer_m.group(2))
    ix, iy, iw, ih = (int(inner_m.group(i)) for i in range(1, 5))
    rel_x = ix - ox
    rel_y = iy - oy
    text = re.sub(
        r'(<mxCell id="fsm_success_inner"[^>]*)parent="[^"]*"',
        r'\1parent="fsm_success_outer"',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_success_inner"[^>]*>\s*'
        r'<mxGeometry) x="[^"]*" y="[^"]*" width="[^"]*" height="[^"]*"( as="geometry"/>)',
        rf'\1 x="{rel_x}" y="{rel_y}" width="{iw}" height="{ih}"\2',
        text,
        count=1,
    )
    return text


def resolve_edge_parent(edge: dict, parent_of: dict[str, str]) -> str:
    source = edge["source"]
    target = edge["target"]
    sp = parent_of.get(source, "1")
    tp = parent_of.get(target, "1")
    composite_id = "fsm_upgrading"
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
    parent_of: dict[str, str],
) -> str:
    upgrading_id = "fsm_upgrading"
    if upgrading_id not in layout:
        return ""
    upg = layout[upgrading_id]
    bus_x = float(spec["meta"].get("error_bus_x", 810))
    rel_x = bus_x - upg["abs_x"]
    ys: list[float] = []
    for sid in FAIL_SOURCE_IDS:
        if sid not in layout:
            continue
        src = layout[sid]
        ys.append(src["abs_y"] + src["height"] / 2.0 - upg["abs_y"])
    if not ys:
        ys = [70.0, upg["height"] - 40.0]
    y1 = max(20.0, min(ys) - 20.0)
    y2 = min(upg["height"] - 20.0, max(ys) + 20.0)
    rx = int(rel_x) if rel_x == int(rel_x) else rel_x
    ry1 = int(y1) if y1 == int(y1) else round(y1, 1)
    ry2 = int(y2) if y2 == int(y2) else round(y2, 1)
    # Waypoints are interpreted in the edge parent's coordinate space
    # (parent = composite → composite-relative). Plain mxPoint only:
    # draw.io ignores as="offset" points and auto-routes.
    return (
        f'        <mxCell id="fsm_error_bus" value="" '
        f'style="endArrow=none;dashed=1;html=1;strokeColor=#b85450;strokeWidth=1;" '
        f'edge="1" parent="{upgrading_id}">\n'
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


def resolve_waypoints(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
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
        # Dedicated left lane for rollback-to-upstream edges (distinct from
        # return corridor and loop ring). Edge may set lane_offset / entry ratio.
        if source_id not in layout or target_id not in layout:
            return []
        src = layout[source_id]
        tgt = layout[target_id]
        lane_offset = float(edge.get("lane_offset", meta.get("loop_lane_offset_x", -200)))
        entry_ratio = 0.5
        entry_a = edge.get("entry")
        if entry_a and "y" in entry_a:
            entry_ratio = float(entry_a["y"])
        elif route_name and route_name in spec["routing"]:
            preset_entry = spec["routing"][route_name].get("entry")
            if preset_entry and "y" in preset_entry:
                entry_ratio = float(preset_entry["y"])
        lane_abs_x = src["abs_x"] + lane_offset
        return [
            (lane_offset, src["height"] / 2.0, source_id),
            (lane_abs_x - tgt["abs_x"], entry_ratio * tgt["height"], target_id),
        ]

    if mode == "cancel_left":
        host_id = "fsm_upgrading"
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
            entry_ratio = 0.25
            entry_a = edge.get("entry")
            if entry_a and "y" in entry_a:
                entry_ratio = float(entry_a["y"])
            elif route_name and route_name in spec["routing"]:
                preset_entry = spec["routing"][route_name].get("entry")
                if preset_entry and "y" in preset_entry:
                    entry_ratio = float(preset_entry["y"])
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
    parent_id: str,
) -> str:
    # draw.io IGNORES relative waypoints (as="offset" parent="…") and silently
    # auto-routes the edge. Emit plain mxPoint waypoints in the EDGE PARENT's
    # coordinate space (parent="1" → page-absolute; parent=composite → relative
    # to the composite origin). Re-run this script after moving nodes.
    waypoints = resolve_waypoints(edge, spec, layout)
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


def build_edge_xml(
    edge: dict,
    spec: dict,
    layout: dict[str, dict[str, float]],
    parent_of: dict[str, str],
) -> str:
    eid = edge["id"]
    label = edge.get("label", "")
    value_attr = f' value="{label.replace(chr(10), "&#xa;")}"' if label else ""
    style = build_style(edge, spec, layout)
    parent = resolve_edge_parent(edge, parent_of)
    source = edge["source"]
    target = edge["target"]
    geom = build_geometry(edge, spec, layout, parent)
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


def insert_edges(text: str, edges_xml: str) -> str:
    marker = '      </root>\n    </mxGraphModel>\n  </diagram>\n\n  <diagram id="state-component"'
    if marker not in text:
        marker = '      </root>\n    </mxGraphModel>\n  </diagram>\n</mxfile>'
    insertion = f"\n{edges_xml}\n"
    return text.replace(marker, insertion + marker, 1)


def apply() -> None:
    spec = load_spec()
    text = DRAWIO_PATH.read_text(encoding="utf-8")
    if f'diagram id="{DIAGRAM_ID}"' not in text:
        raise SystemExit(f"Diagram {DIAGRAM_ID} not found in drawio file")
    text = patch_fsm_vertices(text)
    text = fix_final_state_group(text)
    root = parse_diagram_root(text, DIAGRAM_ID)
    layout = parse_vertex_layout(root)
    parent_of = parse_parent_map(root)
    edges_xml = "\n".join(
        build_edge_xml(e, spec, layout, parent_of) for e in spec["edges"]
    )
    bus_xml = build_error_bus_xml(layout, spec, parent_of)
    text = remove_existing_edges(text, [e["id"] for e in spec["edges"]])
    text = remove_error_bus(text)
    text = insert_edges(text, edges_xml + ("\n" + bus_xml if bus_xml else ""))
    DRAWIO_PATH.write_text(text, encoding="utf-8")
    ET.parse(DRAWIO_PATH)
    print(f"Applied {len(spec['edges'])} edges from {YAML_PATH.name}")
    validate_script = ROOT / "validate_sticky_edges.py"
    if validate_script.exists():
        result = subprocess.run(
            [sys.executable, str(validate_script)],
            capture_output=True,
            text=True,
            check=False,
        )
        print(result.stdout.strip())
        if result.returncode != 0:
            print(result.stderr.strip())
            raise SystemExit(result.returncode)


if __name__ == "__main__":
    apply()
