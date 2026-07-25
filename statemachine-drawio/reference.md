# State Machine draw.io — Reference

## Golden rule

Edge **endpoints** stick to cells via anchors (`exitX/exitY`, `exitPerimeter=1`,
`perimeter=*Perimeter` on nodes). Edge **waypoints** are **absolute coordinates**
computed by the apply script from the current layout.

> **draw.io does not honor relative waypoints.** `<mxPoint as="offset" parent="…"/>`
> inside `<Array as="points">` is silently ignored and the edge is auto-routed —
> separate lanes collapse onto one corridor and labels drift onto states.
> Always let the script emit absolute waypoints; re-run it after moving nodes.

| Forbidden | Why |
|-----------|-----|
| `fillColor=none; strokeColor=none; height=0` | Four-side anchors collapse to center |
| HTML-only border without mxCell hull | Router uses invisible box ≠ visual box |
| `<mxPoint … as="offset" parent="…"/>` waypoints | draw.io ignores them → auto-route chaos |
| Fractional absolute waypoints (e.g. `y="0.5"`) | 0.5 px absolute → stray segment |
| Hand-edited waypoints after script exists | Overwritten or desynced |

## Connection hull (State)

Transparent but real geometry for routing:

```
rounded=1;arcSize=12;whiteSpace=wrap;html=1;
fillOpacity=0;strokeOpacity=0;strokeWidth=1;
resizeWidth=0;autosize=1;connectable=1;
perimeter=rectanglePerimeter;outlineConnect=1;
```

XML geometry: `width="240" height="118"` minimum (never 0). Content growth via `autosize=1`.

## Component styles

### State (`kind: state`)

| Property | Value |
|----------|-------|
| Width | 240 px fixed |
| Height | autosize, XML min 118 px |
| Spacing | edge-to-edge ≥ 200 px |
| Default anchors | main: exit bottom-center → entry top-center |

### Composite (`kind: composite`)

```
rounded=1;whiteSpace=wrap;html=1;container=1;collapsible=0;recursiveResize=0;
connectable=1;perimeter=rectanglePerimeter;outlineConnect=1;
fillColor=none;strokeColor=#000000;
```

- External enter/exit: target/source = **composite border**
- Hold Ctrl when resizing border-only (draw.io UI alternative)

### Initial ● (`kind: initial`)

- 20×20, `aspect=fixed`
- `connectable=1;perimeter=ellipsePerimeter;outlineConnect=1`
- Default: `exitX=0.5; exitY=1`

### Final ◎ (`kind: final`)

- Outer 44–46 px, connectable
- Inner circle: `parent={outer_id}`, `connectable=0`

### Choice ◇ (`kind: choice`)

- Rhombus ~36×36
- `perimeter=rhombusPerimeter;outlineConnect=1`
- Main path: top in, bottom out
- Fail: `exitX=1; exitY=0.5`; bus offset computed from source abs position

## Edge global style

Typical `meta` defaults:

| Property | Typical value |
|----------|---------------|
| strokeWidth | 6 |
| fontSize | 16 |
| edgeStyle | orthogonalEdgeStyle |
| exitPerimeter / entryPerimeter | 1 |
| endArrow | classic |

Base style string:

```
edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;
html=1;endArrow=classic;exitPerimeter=1;entryPerimeter=1
```

## Stroke presets

| Name | strokeColor | Use |
|------|-------------|-----|
| `black` | `#000000` | Main path |
| `fail` | `#b85450` | Failure → error |
| `progress` | `#666666` | Progress self-loops |
| `retry` | `#666666` | Retry from error |
| `cancel` | `#999999` + dashed | Cancel transitions |

## Routing presets

### vertical_main

```
exit: { x: 0.5, y: 1 }
entry: { x: 0.5, y: 0 }
port_constraint: northsouth
```

### fail_to_error

```
exit: { x: 1, y: 0.5 }
entry: { x: 0, y: 0.5 }
port_constraint: eastwest
waypoint_mode: error_bus
```

Waypoint (script-computed, written as absolute):

```
abs = (error_bus_x, source.abs_y + source.height/2)
→ <mxPoint x="{error_bus_x}" y="{…}"/>
```

### progress_loop

```
exit: { x: 0, y: 0.5 }
entry: { x: 0, y: 0.25 }
port_constraint: eastwest
waypoint_mode: left_loop
```

Offset: `loop_lane_offset_x` (e.g. -200 px relative to source). For cross-state
fallbacks (source ≠ target) the second waypoint aligns to the **target entry height**
so no segment relies on auto-routing.

### left_lane (rollback to upstream state)

```
exit: { x: 0, y: 0.5 }
entry: { x: 0, y: 0.75 }   # pick a free entry ratio on the target
waypoint_mode: left_lane
# edge overrides: lane_offset: -80, label_position: -0.45, jump: true
```

Own dedicated lane (`lane_offset` relative to source column), distinct from both
the `return_bus_x` corridor and the `loop_lane_offset_x` ring. Use `label_position`
(-1..1 along edge) to keep long labels off states, and `jump: true` for arc jumps
where the lane crosses horizontal routes.

### align_with (composite border)

Script computes ratio from peer cell center:

```
ratio = (peer.center_y - host.abs_y) / host.height
clamp ratio to [0.02, 0.98]
```

Use for START (enter composite) and CANCEL (exit composite) so horizontal segments align with inner peer states.

### return_idle / retry_top / cancel_err_route

Cross-topology control routes (see [connection-optimizer.md](connection-optimizer.md)):

| Preset | Waypoints | Corridor |
|--------|-----------|----------|
| `return_idle` | 2 | left `return_bus_x` |
| `retry_top` | 3 | top `top_bus_y` |
| `cancel_err_route` | 2 | left `return_bus_x` |

All waypoints are computed from current absolute layout and written as plain
`<mxPoint x="…" y="…"/>`. Add `jumpStyle` from `meta.jump_style` on cross routes.

## Edge parent matrix

| Condition | parent |
|-----------|--------|
| `route: fail_to_error` and source inside composite | composite id |
| source and target both inside same composite | composite id |
| cross-boundary (choice→final, idle↔composite) | `1` |
| error bus decorative line | composite id |

## Layout defaults

Adjust per project in YAML `meta`:

| Constant | Typical | Purpose |
|----------|---------|---------|
| main column inner x | 50 | States inside composite |
| error column x | ~910 | Error state placement |
| error_bus_x | 810 | Fail convergence vertical |
| loop_lane_offset_x | -200 | Left-side progress loops |
| return_bus_x | 150 | Return / cancel left corridor |
| top_bus_y | 30 | RETRY top corridor |
| jump_style | arc | Line jump on cross routes |

Run `optimize_fsm_layout.py` before apply when nodes move.

## apply_fsm_edges.py responsibilities

A project apply script should:

1. Load YAML spec
2. Parse target diagram page by `meta.diagram_id`
3. Patch node styles (hull, perimeter, composite flags)
4. Delete old generated edges (by explicit ID list)
5. Emit edges from YAML with routing presets
6. Compute dynamic waypoints (**absolute coordinates**: error bus, loops, align_with, return_idle, retry_top, cancel_err, left_lane)
7. Set correct edge parent per rules
8. Regenerate decorative error bus if used
9. Run validator; exit non-zero on failure

## validate_sticky_edges.py checks

- No state with `height="0"`
- States/composites have perimeter + outlineConnect
- No `as="offset"` waypoints (draw.io ignores them → re-run apply script)
- No bare fractional y waypoints (e.g. `y="0.5"`)
- Composite has `recursiveResize=0`
- **No edge path crosses an unrelated state box** (lane/box collision → adjust
  `error_bus_x` / `loop_lane_offset_x` / `return_bus_x` / `lane_offset`).
  Composite boxes are skipped for edges with an endpoint inside them; sibling
  branches must route fails via `down_bus` + `lane_y` under the branch row.

## State cell structure (entry/do/exit)

Optional HTML table inside state for UML semantics:

| Row | Content |
|-----|---------|
| entry | `/ trigger [guard] / action` |
| do | `do / activity` |
| exit | `exit / action` |

Visual border in HTML; routing uses mxCell hull above.
