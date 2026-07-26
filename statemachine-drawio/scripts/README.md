# Scripts — Setup Guide

Copy scripts to **project root** (with `fsm_edges.yaml` and `.drawio` file).  
Copy `package.json` + `layout_elk.mjs` to project root for ELK/Dagre layout.

| Script | Purpose |
|--------|---------|
| **`layout_fsm_elk.py`** | **ELK.js / Dagre auto-layout**（单/多复合态内部主链 + flat 全图） |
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
python layout_fsm_elk.py [fsm_edges.yaml]   # recommended: auto layout
# python optimize_fsm_layout.py            # fallback: manual spacing
python apply_fsm_edges.py [fsm_edges.yaml]  # always after YAML or layout changes
```

多状态机项目：layout/apply/validate 均支持指定 YAML 与图页——

```bash
python layout_fsm_elk.py complex_fsm_edges.yaml
python apply_fsm_edges.py complex_fsm_edges.yaml   # meta 驱动 drawio 文件与 diagram id
python validate_sticky_edges.py firmware-upgrade-flow.drawio complex-hub-fsm complex_fsm_edges.yaml
```

校验的边集合：传入 YAML 时取 YAML `edges` 的 id；不传则回退为 `fsm_e` 前缀匹配
（`fsm_error_bus` 装饰线不参与校验）。新项目的边 id 建议统一用 `fsm_e_` 前缀。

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
  # composite 模式可选：
  # positions:                 # 顶层节点显式坐标（优先级最高）
  #   fsm_upgrading: { x: 300, y: 55 }
  #   fsm_error:     { x: 1440, y: 3420 }
  # inner_flow:                # 复合态主链顺序（主链非单一 vertical_main 路径时必填）
  #   fsm_upgrading: [fsm_upg_init, fsm_step_a, fsm_step_b]
  # margin_x: 40               # 自动列回退：起始 x
  # first_y: 110               # 自动列回退：顶对齐 y
  # column_gap: 140            # 自动列回退：列间距
```

| Engine | Best for |
|--------|----------|
| **elk** | Layered FSM main chain, orthogonal routing hints |
| **dagre** | Simple top-down DAG, faster, fewer options |

**Scope:**

- **Composite 模式**（YAML 含 ≥1 个 composite，支持多复合态 / L0 同级复合态）：
  1. 每个复合态**内部主链**分别用 ELK/Dagre 布局（`vertical_main` 边；或 `layout.inner_flow` 显式链序）；
  2. 顶层节点位置优先级：**`layout.positions` > 现有 drawio 坐标 > 自动列**（复合态按 YAML 顺序左→右）；
  3. `meta.error_bus_x: auto` 时按 `composite_id` 外框右缘 + 50 自动回填；fail bus、progress 环、RETRY/CANCEL 走廊仍由脚本按 YAML 绘制。
- **Flat 模式**（无 composite）：全图布局，但语义优先——
  1. 前向边加权分层（`vertical_main`/启动边跨层、`horizontal_enter` 同行）锁定 Y；
  2. 引擎（INTERACTIVE 分层）仅提出 X，决定**区域左右顺序**；
  3. `horizontal_enter` 方向约束区域排序（防 dagre X 序反转）；同 X 节点共享等距列 `30 + k*(240+150)`；initial 置于启动目标正上方。

> 裸跑 ELK/Dagre 会把反馈边当主链（高出度节点被顶到第一层）——必须经过上述语义约束。

## Customize for your project

Edit CONFIG / id lists at top of Python scripts, or keep `fsm_*` naming from [yaml-template.md](../yaml-template.md).

Edge extras: `lane_offset` (lane x for `left_lane`), `label_position` (-1..1 along edge), `jump: true` (arc jumpStyle), `lane_y` (shared horizontal lane for `down_bus`).

Waypoint modes: `error_bus`, `left_loop`, `left_lane`, `down_bus`（分支 fail 先下行到共享车道再上 error bus，避开同排兄弟框）, `h_lane`（水平走廊：顶/底出 → `lane_y` → 目标入口，`lane_pad` 微调落点）, `return_idle`, `retry_top`, `cancel_err`, `cancel_left`.

Reference: [connection-optimizer.md](../connection-optimizer.md)
