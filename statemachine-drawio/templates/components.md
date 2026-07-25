# UML State Machine — Component Templates

Draw.io reusable shapes for sticky state diagrams. Import the library once per machine; assign stable cell IDs before wiring YAML.

## Import library

1. Open draw.io / diagrams.net
2. **File → Open Library from → Device**
3. Select `templates/uml-state-library.xml`
4. Shapes appear in the left panel under **UML State**

Or drag the file onto the canvas.

## Library contents

| Shape | Title | Size | Notes |
|-------|-------|------|-------|
| State (blue/green/yellow/red) | State 格子·* | 240×118 min | entry/do/exit table; connection hull baked in |
| Initial | Initial ● | 20×20 | `ellipsePerimeter`, exit downward |
| Final | Final ◎ | 46×46 | Inner circle `parent=outer`, `connectable=0` |
| Composite | Composite 复合态 | 340×400 | `recursiveResize=0`; resize border with Ctrl |
| Choice | Choice ◇ | 36×36 | `rhombusPerimeter` |
| Note | 布局说明 | — | Layout reminder (optional) |

## After placing shapes

1. Rename cell IDs in XML or via draw.io (e.g. `fsm_idle`, `fsm_working`) — IDs must match `fsm_edges.yaml`
2. Set `parent` on states inside a composite
3. Never set State `height="0"`
4. Run `optimize_fsm_layout.py` then `apply_fsm_edges.py` to sync edges

## State color usage (convention)

| Color | Typical role |
|-------|----------------|
| Blue | Normal process states |
| Green | Success / completion path |
| Yellow | Wait / polling states |
| Red | Global error state |

## Composite workflow

```
[idle] --START--> [composite border]
                      |
                 [initial ●]
                      |
                 [inner states...]
```

- External START/CANCEL: connect to **composite border**, not inner state
- Inner chain: initial → states → choice inside composite
- Fail edges from inner states: edge `parent=composite` (script sets this)

## Verify placement

- [ ] State shows green × on all four edges when dragging a connector
- [ ] Composite resize does not scale children
- [ ] Final inner dot moves with outer ring
- [ ] XML: `width="240" height="118"` or larger on states

See [../reference.md](../reference.md) for full style strings and forbidden patterns.
