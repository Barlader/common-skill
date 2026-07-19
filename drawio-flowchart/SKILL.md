---
name: drawio-flowchart
description: >-
  Generate polished draw.io (.drawio) flowcharts by writing mxGraph XML directly.
  Uses top-down layout, semantic colors, orthogonal edges, legend, and side notes.
  Use when the user asks to draw/create a flowchart with draw.io, diagrams.net,
  流程图, 时序图, 启动流程, boot flow, or wants .drawio files.
---

# Draw.io Flowchart Generator

Generate `.drawio` files by writing XML — do not rely on GUI automation.

## Workflow

Copy this checklist and track progress:

```
- [ ] 1. Plan flow logic (main path, fail paths, loops)
- [ ] 2. Choose layout (default: top-down)
- [ ] 3. Assign node IDs and semantic colors
- [ ] 4. Compute y positions (vertical spacing)
- [ ] 5. Write mxfile XML
- [ ] 6. Add legend + optional notes panel
- [ ] 7. Save as <topic>-flow.drawio
```

### Step 1 — Plan before XML

Identify before drawing:

| Element | Question |
|---------|----------|
| Main path | Ordered steps from start to end |
| Decisions | Where verification / branching happens |
| Fail paths | What happens on rejection (route **right**) |
| Loops | Repeated stages (route **left** back to earlier step) |
| Layers | Optional swimlanes (hardware / firmware / OS) |

Default assumption: **sequential / boot / pipeline flows → top-down**.

### Step 2 — Layout rules (default: top-down)

```
        [Start]
           |
      [Main step]
           |
       <Decision?>
      /         \
  (fail→)       (ok↓)
  [Reject]    [Next step]
```

| Rule | Value |
|------|-------|
| Main column x | ~400, width 200–280, centered |
| Vertical gap | 70–90 px between nodes |
| Fail branch | exitX=1 (right), target x ≥ 700 |
| Loop back | exitX=0 (left), waypoint x ≈ 250–300 |
| Page size | pageWidth=1169, pageHeight grows with content |

Switch to **left-to-right** only when user asks or flow is a data pipeline.
Switch to **swimlanes** when multiple actors/domains run in parallel.

### Step 3 — Semantic colors

Use draw.io default palette for consistency. Full style strings: [styles.md](styles.md).

| Role | fillColor | strokeColor | Shape |
|------|-----------|-------------|-------|
| Start / End success | `#d5e8d4` | `#82b366` | ellipse |
| Process / load | `#dae8fc` | `#6c8ebf` | rounded rect |
| Decision / verify | `#fff2cc` | `#d6b656` | rhombus |
| Policy / firmware layer | `#e1d5e7` | `#9673a6` | rounded rect |
| Fail / reject | `#f8cecc` | `#b85450` | rounded rect |
| Title | none | none | text, fontSize=22, fontStyle=1 |
| Notes panel | `#fffde7` | `#e6c200` dashed | container |

Edge labels: success `#82b366`, failure `#b85450`.

### Step 4 — Node text

- Use `&#xa;` for line breaks inside `value`.
- Bullet lists in fail/notes nodes: `• item&#xa;• item`.
- Keep decision text as questions: `验证通过?`, `是否还有下一阶段?`.
- Match user language (Chinese for 中文 requests, English otherwise).

### Step 5 — XML skeleton

```xml
<mxfile host="app.diagrams.net" agent="Cursor" version="24.7.17">
  <diagram id="unique-id" name="Diagram Title">
    <mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1"
      tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1"
      pageWidth="1169" pageHeight="1654" math="0" shadow="0">
      <root>
        <mxCell id="0"/>
        <mxCell id="1" parent="0"/>
        <!-- vertices then edges -->
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
```

**Vertex cell:**

```xml
<mxCell id="nodeId" value="Label&#xa;detail"
  style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;"
  vertex="1" parent="1">
  <mxGeometry x="400" y="170" width="200" height="60" as="geometry"/>
</mxCell>
```

**Edge cell (orthogonal, labeled):**

```xml
<mxCell id="e1" value="验证通过"
  style="edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=2;strokeColor=#82b366;fontColor=#82b366;"
  edge="1" parent="1" source="verify" target="next">
  <mxGeometry relative="1" as="geometry"/>
</mxCell>
```

**Loop edge with waypoints:**

```xml
<mxCell id="eLoop" value="是"
  style="edgeStyle=orthogonalEdgeStyle;...;exitX=0;exitY=0.5;entryX=0;entryY=0.5;"
  edge="1" parent="1" source="check" target="load">
  <mxGeometry relative="1" as="geometry">
    <Array as="points">
      <mxPoint x="280" y="615"/>
      <mxPoint x="280" y="290"/>
    </Array>
  </mxGeometry>
</mxCell>
```

### Step 6 — Always include legend

Place a dashed box at **x=40, y=80**, width≈200, listing all color roles used.
Add an optional **关键概念** notes box below legend for domain terms.

### Step 7 — Output

- Filename: `<kebab-topic>-flow.drawio` (e.g. `secure-boot-flow.drawio`)
- Save in user-specified path or project root
- Tell user: open via Draw.io Integration (VS Code/Cursor) or https://app.diagrams.net/

## Quality checklist

Before finishing:

- [ ] Main path reads top-to-bottom without crossing fail lines
- [ ] Every decision has labeled yes/no (or pass/fail) edges
- [ ] Fail nodes use red palette; success edges use green
- [ ] IDs are unique; every edge has valid source/target
- [ ] Title centered above main column
- [ ] pageHeight fits lowest element + 80px margin

## Editing existing diagrams

1. Read the `.drawio` file — preserve existing IDs when patching
2. Insert new nodes: shift y of nodes below by gap amount
3. Prefer adding fail branches to the right over rerouting main path

## Additional resources

- Style reference: [styles.md](styles.md)
- Complete example: [examples.md](examples.md) (Secure Boot flow)
