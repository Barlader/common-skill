# Scripts — Setup Guide

Copy these three files to your **project root** (same directory as `fsm_edges.yaml` and `.drawio` file):

| Script | Purpose |
|--------|---------|
| `apply_fsm_edges.py` | Regenerate all edges from YAML; patch hulls; error bus; validate |
| `optimize_fsm_layout.py` | Align node positions, equal spacing, three-column layout |
| `validate_sticky_edges.py` | Standalone sticky-edge checks |

## Dependencies

```bash
pip install pyyaml
```

## Customize for your project

Edit the **CONFIG block** at the top of each script (or `fsm_edges.yaml` `meta` when script reads it):

| Setting | Where | Example |
|---------|-------|---------|
| Diagram page id | `apply_fsm_edges.py` → `DIAGRAM_ID` or `meta.diagram` | `pc-tools-fsm` |
| Draw.io file | `DRAWIO_PATH` or `meta.drawio_file` | `firmware-upgrade-flow.drawio` |
| Composite id | `optimize_fsm_layout.py` state lists | `fsm_upgrading` |
| Fail source ids | `apply_fsm_edges.py` → `FAIL_SOURCE_IDS` | states with fail edges |
| Layout columns | `optimize_fsm_layout.py` → `UPG_X`, `GAP`, etc. | see connection-optimizer.md |

The bundled scripts are copied from the **update_drawio** reference project. For a new FSM:

1. Replace hardcoded cell id sets (`INITIAL_IDS`, `STATE_IDS`, …) with your YAML `nodes`
2. Or keep ids consistent with [yaml-template.md](../yaml-template.md) naming (`fsm_*`)

## Run order

```bash
python optimize_fsm_layout.py   # after moving states or bootstrapping layout
python apply_fsm_edges.py       # always after YAML changes; runs validate at end
python validate_sticky_edges.py # optional standalone check
```

> Waypoints are plain `mxPoint` coordinates in the edge parent's coordinate
> space (draw.io ignores `as="offset"` waypoints). **Re-run `apply_fsm_edges.py`
> every time you move nodes**, or lanes will drift.

## Extending routing

Add presets under `routing:` in YAML, then implement `waypoint_mode` in `resolve_waypoints()` inside `apply_fsm_edges.py`. See cross-topology modes: `return_idle`, `retry_top`, `cancel_err`, `error_bus`, `left_loop`, `left_lane`, `cancel_left`.

Edge extras: `lane_offset` (lane x for `left_lane`), `label_position` (-1..1 along edge), `jump: true` (arc jumpStyle at crossings).

Reference: [connection-optimizer.md](../connection-optimizer.md)
