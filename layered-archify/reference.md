# Layered Archify — Layout Reference

## Boundary box math

Archify computes each `region` boundary from wrapped components:

```
top    = minY - 30
bottom = maxY + 20
width  = maxX - minX + 60
left   = minX - 30
```

With span anchors at `x=40` and `x=816` (width 1), content span is 777px → **boundary width = 837**, **left x = 10**.

## Row spacing derivation

For a row at `rowY` with components height 60 and span at `rowY + 68`:

```
boundary_top    = rowY - 30
boundary_bottom = rowY + 89
```

For **40px gap** to the next layer:

```
next_rowY - 30 = rowY + 89 + 40
next_rowY = rowY + 159
```

## Column centers (Zephyr spine)

Main vertical path uses x center **410**:

| Module | pos x | width | center |
|--------|-------|-------|--------|
| app / fs / sync / devmodel / soc / mcu | 340 | 140 | 410 |

Secondary column (Driver APIs → Peripherals): center **574** (x=504, w=140).

## Horizontal spacing within a row

Minimum gap between boxes: **24px** (Archify validator).

```
next_x >= prev_x + prev_width + 24
```

## Worked layer schedule (6 layers)

| Layer | rowY | spanY | boundary y (approx) |
|-------|------|-------|------------------------|
| Application | 90 | 158 | 60 |
| Subsystems | 249 | 317 | 219 |
| Kernel | 408 | 476 | 378 |
| Driver | 567 | 635 | 537 |
| Platform | 726 | 794 | 696 |
| Hardware | 885 | 953 | 855 |

Gap between each pair of boundaries: **40px**.

## Validation errors → fixes

| Error | Fix |
|-------|-----|
| Label overlaps component | Set `labelAt: [x, y]` from suggested fix |
| Components too close | Increase x gap to ≥ 24px |
| Connection too short | Move targets farther apart |
| Boundary widths differ | Add `span-l-*` / `span-r-*` at SPAN_LEFT_X / SPAN_RIGHT_X |
| Layers touching | Increase rowY by +159 per layer step |

## Draw.io export

```bash
node layered-archify/scripts/archify-to-drawio.mjs input.architecture.json output.drawio [archify-repo-root]
```

Draw.io layer boxes use amber dashed stroke; component colors map from Archify `type`.
