# Draw.io 连线整理与优化（Connection Optimizer · FSM 版）

在 **语义完全不变** 的前提下整理 UML 状态机连线。与 [reference.md](reference.md) 黄金规则配合使用。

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
| 6 | 同源共用路径 | fail 边共用 **error bus** 竖线 |
| 7 | 避免蜘蛛网 | 主链为 **中心脊柱**；error/idle 为侧列 |
| 8 | 统一线型 | `stroke_presets`：black / fail / progress / retry / cancel(虚线) |
| 9 | 统一箭头 | `endArrow=classic`，线宽/字号见 `meta` |
| 10 | 留白 | State 净距 **≥200 px** |
| 11 | 模块对齐 | 主列 inner x=50；error 列右移 200px+ |
| 12 | 最短路径 | RETRY/CANCEL/return 走 **顶部/左侧走廊** |

---

## 三区布局

```
  idle列          composite 主链           error列
  (x≈30)          (x≈470)                  (x≈910)
    ●                  ●                         |
  idle ──START──► [ composite ]                  |
                    │ 主链 ↓                      |
              progress←┘                         |
                    │ fail → bus ───────────────► error
                    ◇ choice
                    ◎ success ──(左廊)──► idle
```

| 常量 | 默认 | 说明 |
|------|------|------|
| `error_bus_x` | 810 | fail 汇流竖线（页面坐标） |
| `loop_lane_offset_x` | -200 | progress 左环道（相对源 State；**不得穿过任何状态框**，校验器会检查） |
| `return_bus_x` | 150 | success→idle、CANCEL 左廊 |
| `top_bus_y` | 30 | RETRY 顶部走廊 y |
| `jump_style` | arc | 跨区控制线交叉跳线 |

---

## 工作流

```
python optimize_fsm_layout.py   # 对齐节点（布局有变时）
python apply_fsm_edges.py       # 从 YAML 重绘连线 + 验证
```

**禁止** 在 draw.io 手改 waypoints 后不更新 YAML。

> **注意**：draw.io 会忽略 `as="offset" parent="…"` 相对折点并自动布线（车道会塌缩）。
> 脚本输出的普通 `mxPoint` 折点坐标位于 **edge parent 坐标系**（`parent="1"` 即页面绝对坐标）。
> 移动节点后必须重跑 `apply_fsm_edges.py` 重算折点。

---

## 验证清单

- [ ] 主路径全部上→下，0 折点
- [ ] fail 线汇于 error bus
- [ ] progress 自环在左侧同一道
- [ ] RETRY 走顶部，不穿 State 中心
- [ ] CANCEL / return 走左侧廊道
- [ ] `validate_sticky_edges.py` 通过
