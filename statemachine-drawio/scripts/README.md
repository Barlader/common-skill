# Scripts — Setup Guide

Copy scripts to **project root** (with `fsm_edges.yaml` and `.drawio` file).  
Copy `package.json` + `layout_elk.mjs` to project root for ELK/Dagre layout.

| Script | Purpose |
|--------|---------|
| **`layout_fsm_elk.py`** | **ELK.js / Dagre auto-layout** for composite main chain |
| `layout_elk.mjs` | Node layout engine (called by layout_fsm_elk.py) |
| `apply_fsm_edges.py` | Regenerate edges from YAML; validate |
| `optimize_fsm_layout.py` | Manual equal-spacing layout (no Node.js) |
| `validate_sticky_edges.py` | Standalone sticky-edge checks |

## Dependencies

```bash
pip install pyyaml
npm install          # installs elkjs + dagre (for layout_fsm_elk.py)
```

## Run order

```bash
npm install
python layout_fsm_elk.py          # recommended: auto layout
# python optimize_fsm_layout.py  # fallback: manual spacing
python apply_fsm_edges.py       # always after YAML or layout changes
```

多状态机项目：apply/validate 均支持指定 YAML 与图页——

```bash
python apply_fsm_edges.py complex_fsm_edges.yaml   # meta 驱动 drawio 文件与 diagram id
python validate_sticky_edges.py firmware-upgrade-flow.drawio complex-hub-fsm
```

## Layout engine selection

In `fsm_edges.yaml`:

```yaml
layout:
  engine: elk          # elk | dagre
  node_spacing: 200
  layer_spacing: 200
  composite_padding:
    top: 38
    left: 50
    right: 50
    bottom: 80
```

| Engine | Best for |
|--------|----------|
| **elk** | Layered FSM main chain, orthogonal routing hints |
| **dagre** | Simple top-down DAG, faster, fewer options |

**Scope:**

- **Composite 模式**（YAML 含 composite）：ELK/Dagre 只布局复合态内部 `vertical_main` 主链；fail bus、progress 环、RETRY/CANCEL 走廊仍由脚本按 YAML 绘制。
- **Flat 模式**（无 composite）：全图布局，但语义优先——
  1. 前向边加权分层（`vertical_main`/启动边跨层、`horizontal_enter` 同行）锁定 Y；
  2. 引擎（INTERACTIVE 分层）仅提出 X，决定**区域左右顺序**；
  3. `horizontal_enter` 方向约束区域排序（防 dagre X 序反转）；同 X 节点共享等距列 `30 + k*(240+150)`；initial 置于启动目标正上方。

> 裸跑 ELK/Dagre 会把反馈边当主链（高出度节点被顶到第一层）——必须经过上述语义约束。

## Customize for your project

Edit CONFIG / id lists at top of Python scripts, or keep `fsm_*` naming from [yaml-template.md](../yaml-template.md).

Edge extras: `lane_offset` (lane x for `left_lane`), `label_position` (-1..1 along edge), `jump: true` (arc jumpStyle), `lane_y` (shared horizontal lane for `down_bus`).

Waypoint modes: `error_bus`, `left_loop`, `left_lane`, `down_bus`（分支 fail 先下行到共享车道再上 error bus，避开同排兄弟框）, `return_idle`, `retry_top`, `cancel_err`, `cancel_left`.

Reference: [connection-optimizer.md](../connection-optimizer.md)
