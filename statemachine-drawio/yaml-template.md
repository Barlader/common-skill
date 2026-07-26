# fsm_edges.yaml — Template

Copy to project root as `fsm_edges.yaml`. After edits:

```bash
python layout_fsm_elk.py [fsm_edges.yaml]   # auto layout（可选但推荐）
python apply_fsm_edges.py [fsm_edges.yaml]
```

边 id 约定：统一用 `fsm_e_` 前缀；校验器优先从 `apply_fsm_edges.py` 传入的
YAML 读取边 id，未传 YAML 时回退为 `fsm_e` 前缀匹配。

```yaml
meta:
  diagram: my-fsm                         # mxGraph diagram id in .drawio
  drawio_file: my-diagram.drawio         # optional; default firmware-upgrade-flow.drawio
  diagram_name: My State Machine
  composite_id: fsm_working              # optional; for error bus + parent rules
  stroke_width: 6
  font_size: 16
  edge_style_base: >-
    edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;
    html=1;endArrow=classic;exitPerimeter=1;entryPerimeter=1
  error_bus_x: 810
  loop_lane_offset_x: -200
  return_bus_x: 150
  top_bus_y: 30
  jump_style: arc

routing:
  vertical_main:
    exit: { x: 0.5, y: 1 }
    entry: { x: 0.5, y: 0 }
    port_constraint: northsouth
  fail_to_error:
    exit: { x: 1, y: 0.5 }
    entry: { x: 0, y: 0.5 }
    port_constraint: eastwest
    waypoint_mode: error_bus
  progress_loop:
    exit: { x: 0, y: 0.5 }
    entry: { x: 0, y: 0.25 }
    port_constraint: eastwest
    waypoint_mode: left_loop
  return_idle:
    exit: { x: 0, y: 0.5 }
    entry: { x: 0.5, y: 1 }
    port_constraint: eastwest
    waypoint_mode: return_idle
  retry_top:
    exit: { x: 0.5, y: 0 }
    entry: { x: 0.5, y: 0 }
    port_constraint: northsouth
    waypoint_mode: retry_top
  cancel_err_route:
    exit: { x: 1, y: 1 }
    entry: { x: 0.5, y: 0 }
    port_constraint: eastwest
    waypoint_mode: cancel_err
  rollback_lane:                     # fail → upstream state, dedicated left lane
    exit: { x: 0, y: 0.5 }
    entry: { x: 0, y: 0.75 }
    port_constraint: eastwest
    waypoint_mode: left_lane

stroke_presets:
  black:    { strokeColor: "#000000" }
  fail:     { strokeColor: "#b85450", fontColor: "#b85450" }
  progress: { strokeColor: "#666666" }
  retry:    { strokeColor: "#666666" }
  cancel:   { strokeColor: "#999999" }

nodes:
  - id: fsm_root_init
    kind: initial
  - id: fsm_idle
    kind: state
    label: idle
  - id: fsm_working
    kind: composite
    label: working
  - id: fsm_work_init
    kind: initial
    parent: fsm_working
  - id: fsm_step_a
    kind: state
    label: stepA
    parent: fsm_working
  - id: fsm_choice
    kind: choice
    parent: fsm_working
  - id: fsm_success_outer
    kind: final
    label: success
  - id: fsm_error
    kind: state
    label: error

edges:
  - id: fsm_e_boot
    source: fsm_root_init
    target: fsm_idle
    parent: "1"
    route: vertical_main
    stroke: black

  - id: fsm_e_start
    source: fsm_idle
    target: fsm_working
    parent: "1"
    label: START
    exit: { x: 1, y: 0.5 }
    entry_mode: align_with
    entry_align: fsm_step_a
    entry_x: 0
    stroke: black

  - id: fsm_e_work_entry
    source: fsm_work_init
    target: fsm_step_a
    parent: fsm_working
    route: vertical_main
    stroke: black

  - id: fsm_e_a_to_choice
    source: fsm_step_a
    target: fsm_choice
    parent: fsm_working
    route: vertical_main
    label: verify
    stroke: black

  - id: fsm_e_a_fail
    source: fsm_step_a
    target: fsm_error
    parent: "1"
    route: fail_to_error
    label: FAIL
    stroke: fail

  - id: fsm_e_progress
    source: fsm_step_a
    target: fsm_step_a
    parent: fsm_working
    route: progress_loop
    label: MSG_PROGRESS
    stroke: progress

  - id: fsm_e_pass
    source: fsm_choice
    target: fsm_success_outer
    parent: "1"
    route: vertical_main
    label: "[pass]"
    stroke: black

  - id: fsm_e_done
    source: fsm_success_outer
    target: fsm_idle
    parent: "1"
    label: "exit / resetUI()"
    route: return_idle
    stroke: black

  - id: fsm_e_retry
    source: fsm_error
    target: fsm_step_a
    parent: "1"
    label: RETRY
    route: retry_top
    stroke: retry

  - id: fsm_e_cancel_err
    source: fsm_error
    target: fsm_idle
    parent: "1"
    label: "CANCEL / abort()"
    route: cancel_err_route
    stroke: cancel
    dashed: true

  - id: fsm_e_cancel
    source: fsm_working
    target: fsm_idle
    parent: "1"
    label: CANCEL
    exit_mode: align_with
    exit_align: fsm_idle
    exit_x: 0
    entry: { x: 1, y: 0.5 }
    dashed: true
    stroke: cancel
    waypoint_mode: cancel_left
```

## Edge field reference

| Field | Required | Description |
|-------|----------|-------------|
| `id` | yes | Stable mxCell id（约定 `fsm_e_` 前缀） |
| `source` / `target` | yes | Node ids |
| `route` | usually | Preset name from `routing` section |
| `parent` | often | `"1"` or composite id; script may override per rules |
| `label` | no | Edge label |
| `stroke` | no | Key into `stroke_presets` |
| `dashed` | no | `true` for cancel |
| `exit` / `entry` | no | Override anchors `{x, y}` |
| `entry_mode: align_with` | no | Align entry Y to `entry_align` |
| `exit_mode: align_with` | no | Align exit Y to `exit_align` |
| `waypoint_mode` | no | Override preset waypoint (e.g. `cancel_left`) |
| `lane_offset` | no | `left_lane` lane x relative to source (default `loop_lane_offset_x`) |
| `label_position` | no | Label position along edge, -1 (source) … 1 (target); keeps long labels off states |
| `jump` | no | `true` → add `jumpStyle` from `meta.jump_style` (arc at crossings) |

## Layout section（可选，配合 layout_fsm_elk.py）

```yaml
layout:
  engine: elk              # elk | dagre
  node_spacing: 200        # 同层间距 / 复合态内同层间距
  layer_spacing: 200       # 层间距（主链纵向节距 = 节点高 + layer_spacing）
  composite_padding: { top: 38, left: 50, right: 50, bottom: 80 }
  positions:               # composite 模式：顶层节点显式坐标（优先级最高）
    fsm_working: { x: 300, y: 55 }
    fsm_error:   { x: 1440, y: 440 }
  inner_flow:              # composite 模式：复合态主链顺序
    fsm_working: [fsm_work_init, fsm_step_a, fsm_choice]
  margin_x: 40             # 自动列回退：起始 x
  first_y: 110             # 自动列回退：顶对齐 y
  column_gap: 140          # 自动列回退：列间距
```

composite 模式（含多复合态 / L0 同级）：每个复合态内部主链分别 ELK 布局；
顶层节点位置优先级 `positions` > 现有 drawio 坐标 > 自动列。
主链不是单一 `vertical_main` 路径时（含反馈边/并行分支），必须用
`inner_flow` 固定链序，否则未上链节点会被引擎自由摆放并打印 WARN。

## Waypoint format

Scripts emit plain `<mxPoint x="…" y="…"/>` waypoints in the **edge parent's
coordinate space** (parent `"1"` → page-absolute). draw.io **ignores**
`as="offset" parent="…"` waypoints and auto-routes the edge — never hand-add them.
Re-run `apply_fsm_edges.py` after moving nodes to recompute coordinates.

## Reference implementation

Full working scripts: [scripts/](scripts/) (copy to project root).  
Production example: `update_drawio` repo (`apply_fsm_edges.py`, 29 edges).
