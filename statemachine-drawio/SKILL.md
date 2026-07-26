---
name: statemachine-drawio
description: >-
  Build and maintain UML state machine diagrams in draw.io (.drawio) with sticky
  orthogonal edges and connection-optimizer layout. Uses YAML as single source of
  truth, connection hulls, error/progress buses, composite-state rules, and script-driven
  edge regeneration. Use when the user asks for state machine diagrams, UML state charts,
  FSM flowcharts, 状态机, 状态图, connection optimization, sticky edges, fsm_edges.yaml,
  or fixing stray lines in draw.io state diagrams.
---

# UML State Machine — draw.io

Maintain **sticky, orthogonal** UML state diagrams. Document transitions → edit YAML → layout → apply edges → validate.

> General flowcharts without FSM semantics → use `drawio-flowchart` skill instead.

## Quick workflow

```
1. Document transitions (markdown table)
2. Edit fsm_edges.yaml
3. npm install                          # first time only
4. python layout_fsm_elk.py [fsm_edges.yaml]  # ELK/Dagre auto layout (recommended)
   # or: python optimize_fsm_layout.py         # manual equal-spacing fallback
5. python apply_fsm_edges.py [fsm_edges.yaml]
6. Reopen draw.io → verify
```

| Allowed | Forbidden |
|---------|-----------|
| Edit YAML, run scripts | Hand-draw edges without updating YAML |
| Move nodes, re-run both scripts | Edit XML `mxPoint` / edge styles manually |
| Reset Waypoints on one edge | `height="0"`, fractional absolute waypoints (`y="0.5"`) |

## Golden rule

> Every edge **endpoint** binds to a cell via anchors (`exitX/exitY` + `exitPerimeter=1`); every **waypoint** is a script-computed coordinate in the **edge parent's coordinate space** (`parent="1"` → page-absolute).

draw.io **ignores** relative waypoints (`as="offset" parent="…"`) and silently
auto-routes the edge — lanes collapse and labels drift. Emit absolute waypoints
from the script instead, and re-run `apply_fsm_edges.py` after moving nodes. See [reference.md](reference.md).

## New project setup

1. **Import library** — [templates/uml-state-library.xml](templates/uml-state-library.xml) ([templates/components.md](templates/components.md))
2. **Copy scripts** — [scripts/](scripts/) → project root; customize `meta` in YAML (see [scripts/README.md](scripts/README.md))
3. **Plan layout** — top-down main chain; fail **right** to error bus; progress **left** loop; control **top/left corridors**
4. **Place nodes** in draw.io with stable IDs matching YAML `nodes`
5. **Add `fsm_edges.yaml`** — from [yaml-template.md](yaml-template.md)
6. **Run** `optimize_fsm_layout.py` then `apply_fsm_edges.py`

YAML `meta` keys: `diagram`, `drawio_file`, `stroke_width`, `font_size`, `error_bus_x`, `loop_lane_offset_x`, `return_bus_x`, `top_bus_y`, `jump_style`.

YAML `layout` keys: `engine` (elk|dagre), `node_spacing`, `layer_spacing`, `composite_padding`,
`positions` (顶层节点显式坐标), `inner_flow` (复合态主链顺序), `margin_x` / `first_y` / `column_gap` (自动列回退)。

边 id 约定：使用 `fsm_e_` 前缀（`validate_sticky_edges.py` 回退匹配规则）；
更稳妥的做法是把 YAML 作为第 3 参数传给校验器——`apply_fsm_edges.py` 已自动这样做。

## Composite layout（单/多复合态）

YAML 含 ≥1 个 `kind: composite` 即进入 composite 模式（多复合态 / L0 同级也支持）：

- 每个复合态**内部主链**分别用 ELK/Dagre 布局：`vertical_main` 边构成链；
  若主链含反馈边或非单一路径，用 `layout.inner_flow.<composite_id>: [n1, n2, …]` 固定链序
- 顶层节点（复合态外框 + 外部状态）位置优先级：
  **`layout.positions` > 现有 drawio 坐标 > 自动列**（复合态按 YAML 顺序左→右、顶对齐 `first_y`）
- `meta.error_bus_x: auto`（或缺省）时按 `composite_id` 外框右缘 + 50 自动回填；fail bus 仍只挂 `composite_id` 一个复合态

## Connection optimizer (十二规则 · FSM 版)

When tidying edges without changing semantics, follow [connection-optimizer.md](connection-optimizer.md):

- Main flow **top-down** only
- All edges **orthogonal**; minimize bends (0 / 1 / 2 per edge type)
- Fail paths share **error bus**; progress loops share **left lane**
- RETRY → **top corridor**; return/CANCEL → **left corridor** (`return_bus_x`)
- Unified stroke presets + `jumpStyle=arc` on cross routes

## Routing presets

| Preset | Use | Waypoints |
|--------|-----|-----------|
| `vertical_main` | Main chain | 0 |
| `fail_to_error` | Failure → error | 1 (error bus) |
| `progress_loop` | MSG_PROGRESS self-loop | 2 (left lane) |
| `return_idle` | Final → idle | 2 (left corridor) |
| `retry_top` | error → reconnect | 3 (top corridor) |
| `cancel_err_route` | error → idle cancel | 2 (left corridor) |
| `rollback_lane` | fail → upstream state | 2 (own left lane, `lane_offset`) |
| `align_with` | START/CANCEL composite border | script-computed Y |

Use `route:` (not `routing:`) on each edge in YAML. Waypoints are written as **absolute** `<mxPoint x="…" y="…"/>` (no `as="offset"`).

## Edge parent rules

| Scenario | parent |
|----------|--------|
| Both ends inside same composite | composite id |
| `fail_to_error` from inside composite | composite id |
| Cross-boundary (choice→final, idle↔composite) | `1` |
| error bus decorative line | composite id |

## Agent behavior

1. Read project `fsm_edges.yaml` + docs if present.
2. Update transition doc **first**, then YAML.
3. Run `layout_fsm_elk.py <yaml>` (or `optimize_fsm_layout.py`) if layout changed; always run `apply_fsm_edges.py <yaml>`.
4. Fix `validate_sticky_edges.py` errors before finishing (edge ids come from the YAML passed by apply).
5. Extend routing presets in YAML — do not patch edge XML ad hoc.

## Resources

| File | Content |
|------|---------|
| [connection-optimizer.md](connection-optimizer.md) | Twelve rules, layout constants |
| [reference.md](reference.md) | Components, styles, parent matrix |
| [yaml-template.md](yaml-template.md) | Full YAML schema + examples |
| [templates/](templates/) | draw.io shape library |
| [scripts/](scripts/) | apply / layout / validate / **ELK** scripts |
