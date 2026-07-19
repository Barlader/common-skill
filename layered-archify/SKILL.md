---
name: layered-archify
description: >-
  Draws top-to-bottom layered system architecture diagrams with Archify JSON IR,
  self-contained HTML, and optional Draw.io export. Enforces straight vertical
  inter-layer arrows, uniform dashed layer boundary width, and minimum 40px gaps
  between layers. Use when the user asks for layered architecture diagrams,
  software/hardware stack diagrams, RTOS or embedded layer views, Archify
  diagrams, or exporting architecture to .drawio.
---

# Layered Archify Architecture

Produce **layered architecture** diagrams (应用层 → 软件层 → 硬件层, or OS-specific stacks like Zephyr) using [Archify](https://github.com/tt-a1i/archify) with fixed layout rules.

## Prerequisites

Archify must be available in the project:

```bash
git clone --depth 1 https://github.com/tt-a1i/archify.git archify
```

All commands below assume `ARCHIFY=archify/archify` relative to the workspace root.

## Layout rules (mandatory)

Apply these on every layered diagram:

| Rule | Requirement |
|------|-------------|
| Layer order | Top → bottom, one `region` boundary per layer |
| Inter-layer arrows | `route: "straight"`, `fromSide: "bottom"`, `toSide: "top"` |
| Column alignment | Cross-layer modules share the same x center (same column) |
| Intra-layer arrows | Horizontal, `route: "straight"` |
| Boundary width | All layers use the **widest layer's width** |
| Layer gap | **≥ 40px** between adjacent boundary boxes (bottom → next top) |
| Span anchors | Hidden 1×1 `external` components at left/right to unify width |

### Layout constants

```
BOUNDARY_PAD        = 30
LAYER_GAP           = 40
SPAN_LEFT_X         = 40
SPAN_RIGHT_X        = 816   # 1px wide → content maxX = 817
COMPONENT_H         = 60
SPAN_OFFSET_Y       = 68    # rowY + 68 (8px below component bottom)
ROW_STEP            = 159    # rowY_next = rowY + 159 keeps 40px layer gap
DEFAULT_SIZE        = [140, 60]
```

**Row Y sequence** (first row at 90): `90, 249, 408, 567, 726, 885, …`  
Formula: `rowY[n+1] = rowY[n] + ROW_STEP`

**Span anchor** per row (invisible layout helpers, id `span-l-{rowY}` / `span-r-{rowY}`):

```json
{ "id": "span-l-249", "type": "external", "label": " ", "pos": [40, 317], "size": [1, 1] }
{ "id": "span-r-249", "type": "external", "label": " ", "pos": [816, 317], "size": [1, 1] }
```

Span Y = `rowY + SPAN_OFFSET_Y`. Include both spans in every layer's `boundaries[].wraps`.

### Boundary width check

After editing JSON, verify uniform width:

```bash
node archify/archify/bin/archify.mjs inspect architecture my.architecture.json
```

Every boundary must report the same `width` and the same `x`. If not, add or adjust span anchors.

### Layer gap check

```bash
node -e "
const o=JSON.parse(require('child_process').execSync(
  'node archify/archify/bin/archify.mjs inspect architecture FILE',{encoding:'utf8'}));
for(let i=1;i<o.boundaries.length;i++){
  const a=o.boundaries[i-1],b=o.boundaries[i];
  const gap=b.y-(a.y+a.height);
  console.log(gap+'px', a.label,'->',b.label);
}"
```

All gaps must be ≥ 40.

## Workflow

1. **Read** `schemas/architecture.schema.json` and an example under `archify/examples/*.architecture.json`.
2. **Write** `<name>.architecture.json` following layout rules above.
3. **Validate** → fix until pass:

```bash
node archify/archify/bin/archify.mjs validate architecture <name>.architecture.json --json
```

4. **Render HTML**:

```bash
node archify/archify/bin/archify.mjs render architecture <name>.architecture.json <name>.html
node archify/archify/bin/archify.mjs check <name>.html
```

5. **Export Draw.io** (optional):

```bash
node layered-archify/scripts/archify-to-drawio.mjs <name>.architecture.json <name>.drawio
```

Use the absolute path to this skill's `scripts/archify-to-drawio.mjs` if not running from `D:/common-skill`.

Open `<name>.html` in a browser (T = theme, E = export PNG/SVG).

## JSON skeleton

```json
{
  "schema_version": 1,
  "diagram_type": "architecture",
  "meta": { "title": "Title", "subtitle": "Layer A → Layer B → Layer C", "output": "out.html" },
  "components": [
    { "id": "mod-a", "type": "frontend", "label": "Module A", "sublabel": "detail", "pos": [340, 90], "size": [140, 60] },
    { "id": "span-l-90", "type": "external", "label": " ", "pos": [40, 158], "size": [1, 1] },
    { "id": "span-r-90", "type": "external", "label": " ", "pos": [816, 158], "size": [1, 1] }
  ],
  "boundaries": [
    { "kind": "region", "label": "Layer A", "wraps": ["span-l-90", "mod-a", "span-r-90"] }
  ],
  "connections": [
    {
      "from": "mod-a",
      "to": "mod-b",
      "variant": "emphasis",
      "route": "straight",
      "fromSide": "bottom",
      "toSide": "top"
    }
  ],
  "cards": []
}
```

## Component types

| type | Use for |
|------|---------|
| `frontend` | UI, application entry |
| `backend` | Services, middleware, HAL |
| `database` | Storage, FS, memory |
| `cloud` | RTOS, MCU, managed infra |
| `security` | Auth, PM, Devicetree |
| `messagebus` | Buses, device model |
| `external` | Sensors, third parties, span anchors |

## Connection variants

- `emphasis` — main path (cross-layer and primary horizontal)
- `security` — policy / codegen paths
- `dashed` — secondary / optional links

Label cross-layer edges sparingly. Use `labelAt: [x, y]` when validation reports label overlap.

## Iteration checklist

Before delivering:

- [ ] All layer boundaries: same `width` and `x`
- [ ] Adjacent layer gaps ≥ 40px
- [ ] Cross-layer edges are vertical straight lines (aligned columns)
- [ ] `validate` and `check` pass
- [ ] Span anchor components excluded from visible semantics (label `" "`)

## Reference

- Layout math and worked example: [reference.md](reference.md)
