# Draw.io Style Reference

Copy-paste `style` attribute values. Append `fontSize=12` unless noted.

## Shapes

| Shape | style prefix |
|-------|--------------|
| Start / End | `ellipse;whiteSpace=wrap;html=1;` |
| Process | `rounded=1;whiteSpace=wrap;html=1;` |
| Decision | `rhombus;whiteSpace=wrap;html=1;` |
| Title text | `text;html=1;strokeColor=none;fillColor=none;align=center;verticalAlign=middle;whiteSpace=wrap;rounded=0;fontSize=22;fontStyle=1;fontColor=#1a1a2e;` |
| Legend container | `rounded=1;whiteSpace=wrap;html=1;fillColor=#fafafa;strokeColor=#cccccc;dashed=1;` |
| Notes container | `rounded=1;whiteSpace=wrap;html=1;fillColor=#fffde7;strokeColor=#e6c200;dashed=1;` |

## Semantic fills (append to shape prefix)

```
process:   fillColor=#dae8fc;strokeColor=#6c8ebf;
decision:  fillColor=#fff2cc;strokeColor=#d6b656;
policy:    fillColor=#e1d5e7;strokeColor=#9673a6;
success:   fillColor=#d5e8d4;strokeColor=#82b366;
fail:      fillColor=#f8cecc;strokeColor=#b85450;
```

## List / left-aligned nodes

Add: `align=left;spacingLeft=8;fontSize=11;`

## Edges

Base (all edges):

```
edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=2;
```

Success branch — append: `strokeColor=#82b366;fontColor=#82b366;`

Failure branch — append: `strokeColor=#b85450;fontColor=#b85450;`

Neutral branch — append: `fontColor=#666666;`

## Layout coordinates (top-down default)

| Element | Typical range |
|---------|---------------|
| Main column x | 360–420 |
| Main width | 200–280 |
| Fail column x | 700–730 |
| Legend x | 40 |
| Title y | 20 |
| First node y | 80 |
| y increment | 70–100 ( taller nodes → larger gap ) |

## ID naming convention

Use short semantic IDs: `start`, `bootrom`, `verify`, `fail`, `execstage`, `e1`, `e2`, …
