# Draw.io Flowchart Examples

## Example 1 — Secure Boot (top-down, chain of trust)

**User request:** 绘制 Secure Boot 启动流程图

**Planned structure:**

```
上电 → Boot ROM → [loop: 读取→验证→执行] → 固件初始化 → 策略(DB/DBX)
  → 验证 OS Bootloader → 验证内核 → 移交 OS → 完成
失败分支: 验证失败 / 签名无效 → 右侧红色节点
```

**Output file:** `secure-boot-flow.drawio`

**Reference implementation:** [examples/secure-boot-flow.drawio](examples/secure-boot-flow.drawio)

Key patterns in that file:

1. Chain-of-trust loop from `morestages` back to `loadstage` via left waypoints
2. Two fail nodes (`fail`, `reject`) on the right column
3. Legend at (40, 80) + 关键概念 notes at (40, 320)
4. pageHeight=1654 for ~15 nodes

## Example 2 — Minimal 5-node flow

For a simple approval flow:

| id | shape | y | value |
|----|-------|---|-------|
| start | ellipse | 80 | 提交申请 |
| review | rounded | 170 | 主管审核 |
| decide | rhombus | 260 | 是否通过? |
| reject | rounded (fail) | 720,270 | 驳回 |
| approve | rounded | 380 | 归档完成 |
| end | ellipse | 470 | 结束 |

Edges: start→review→decide; decide→reject (否); decide→approve (是); approve→end.

## Example 3 — When to use swimlanes

Use swimlanes (table shape or grouped x-offset columns) when user mentions:

- 多角色 / 跨团队
- TrustZone (Secure World vs Normal World)
- 硬件 / 固件 / OS 分层

Each lane gets its own x band (e.g. x=120, x=420, x=720) with vertical flow inside each lane.

## Anti-patterns

| Avoid | Prefer |
|-------|--------|
| Random x positions | Centered main column + fixed fail column |
| Diagonal edges | `orthogonalEdgeStyle` |
| Unlabeled decision branches | 是/否 or 通过/失败 |
| All nodes same color | Semantic palette by role |
| Missing legend on 8+ nodes | Always add legend |
