# Draw.io 连线整理与优化（Connection Optimizer · FSM 版）

在 **语义完全不变** 的前提下整理 UML 状态机连线。与 [drawio-edge-rules.md](drawio-edge-rules.md) 和 [sticky-edge-golden-rule.md](sticky-edge-golden-rule.md) 配合使用。

## 总原则

**禁止：** 改状态名、改转移关系、改事件/守卫语义、增删业务转移。

**允许：** 调整 State 位置、正交路径、连接点、线型、布局常量、Bus 折点。

**目标：** 可读的专业状态图 + 粘性连线（移动组件时线跟随）。

---

## FSM 映射：十二规则

| # | 通用规则 | 本状态机实现 |
|---|----------|--------------|
| 1 | 统一流向 | **主路径：上→下**（`vertical_main`）；失败 **右→** error；进度 **左环** |
| 2 | 正交连线 | `orthogonalEdgeStyle` + `exitPerimeter=1;entryPerimeter=1` |
| 3 | 最少拐点 | 主链 0；fail 1（error bus）；progress 2；跨区控制 ≤3 |
| 4 | 减少交叉 | error 总线 x=`error_bus_x`；progress 左道 x=`loop_lane_offset_x`；必要时 `jumpStyle=arc` |
| 5 | 固定连接点 | State 入=顶、出=底；fail 出=右；Composite 外框进/出 |
| 6 | 同源共用路径 | 9 条 fail 边共用 **error bus** 竖线 |
| 7 | 避免蜘蛛网 | 主链为 **中心脊柱**；error/idle 为侧列，不全互连 |
| 8 | 统一线型 | `stroke_presets`：black / fail / progress / retry / cancel(虚线) |
| 9 | 统一箭头 | `endArrow=classic`，线宽/字号见 `meta` |
| 10 | 留白 | State 净距 **≥200 px** |
| 11 | 模块对齐 | 主列 inner x=50（页面 x≈470）；error x≈910 |
| 12 | 最短路径 | 跨区 RETRY/CANCEL/return 走 **顶部/左侧走廊**，不穿 State 中心 |

---

## 三区布局

```
  idle列          upgrading 复合态           error列
  (x≈30)          主链 (x≈470)              (x≈910)
    ●                  ●                         |
  idle ──START──► [ composite ]                  |
                    │ 主链 ↓                      |
                    │                            |
              progress←┘                         |
                    │ fail → bus ───────────────► error
                    ◇ choice
                    ◎ success ──(左廊)──► idle
```

| 常量 | 默认 | 说明 |
|------|------|------|
| `error_bus_x` | 810 | fail 汇流竖线（页面坐标） |
| `loop_lane_offset_x` | -200 | progress 自环左道（相对源 State） |
| `return_bus_x` | 150 | success→idle、CANCEL 共用左廊 |
| `top_bus_y` | 30 | RETRY 顶部走廊 y |

---

## 工作流

```
npm install                         # 首次：安装 elkjs + dagre
python layout_fsm_elk.py            # ELK/Dagre 自动布局主链（推荐）
python optimize_fsm_layout.py     # 或：手工等间距布局（无 Node 依赖）
python apply_fsm_edges.py           # 从 YAML 重绘全部连线 + 验证
```

在 `fsm_edges.yaml` 中配置：

```yaml
layout:
  engine: elk          # elk | dagre
  node_spacing: 200
  layer_spacing: 200
```

**ELK 范围：** 仅 composite 内 `vertical_main` 主链；fail bus / progress 环 / 跨区控制线仍由 YAML 路由脚本绘制。

**禁止** 在 draw.io 手改 waypoints 后不更新 YAML。

---

## 验证清单

- [ ] 主路径全部上→下，0 折点
- [ ] fail 线汇于 error bus，无游离竖线
- [ ] progress 自环在左侧同一道
- [ ] RETRY 走顶部，不穿 State 中心
- [ ] CANCEL / return 走左侧廊道
- [ ] 线宽 6 / 字 16 / 全正交
- [ ] `validate_sticky_edges.py` 通过
