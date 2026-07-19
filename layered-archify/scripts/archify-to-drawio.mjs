#!/usr/bin/env node
import { execSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const TYPE_STYLES = {
  frontend: 'fillColor=#DAE8FC;strokeColor=#6C8EBF;fontColor=#1E293B;',
  backend: 'fillColor=#D5E8D4;strokeColor=#82B366;fontColor=#1E293B;',
  database: 'fillColor=#E1D5E7;strokeColor=#9673A6;fontColor=#1E293B;',
  cloud: 'fillColor=#FFF2CC;strokeColor=#D6B656;fontColor=#1E293B;',
  security: 'fillColor=#F8CECC;strokeColor=#B85450;fontColor=#1E293B;',
  messagebus: 'fillColor=#FFE6CC;strokeColor=#D79B00;fontColor=#1E293B;',
  external: 'fillColor=#F5F5F5;strokeColor=#666666;fontColor=#1E293B;',
};

const BOUNDARY_STYLE =
  'rounded=1;dashed=1;dashPattern=8 4;strokeWidth=2;fillColor=none;strokeColor=#F59E0B;' +
  'align=left;verticalAlign=top;spacingLeft=10;spacingTop=6;fontStyle=1;fontColor=#B45309;fontSize=12;';

const EDGE_STYLES = {
  emphasis:
    'edgeStyle=none;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=2;strokeColor=#059669;endArrow=block;endFill=1;fontSize=10;fontColor=#047857;',
  security:
    'edgeStyle=none;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=1.5;strokeColor=#BE123C;dashed=1;dashPattern=6 4;endArrow=block;endFill=1;fontSize=10;fontColor=#BE123C;',
  dashed:
    'edgeStyle=none;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=1.5;strokeColor=#64748B;dashed=1;dashPattern=6 4;endArrow=block;endFill=1;',
  default:
    'edgeStyle=none;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=1.5;strokeColor=#475569;endArrow=block;endFill=1;',
};

function esc(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function componentValue(label, sublabel) {
  if (sublabel) {
    return `${esc(label)}&#xa;${esc(sublabel)}`;
  }
  return esc(label);
}

function isSpanAnchor(id) {
  return id.startsWith('span-');
}

export function architectureToDrawio(arch, layoutReport) {
  let nextId = 2;
  const allocId = () => String(nextId++);
  const cells = [];
  const componentIdMap = new Map();
  cells.push('<mxCell id="0"/>');
  cells.push('<mxCell id="1" parent="0"/>');
  for (const boundary of layoutReport.boundaries) {
    const id = allocId();
    cells.push(
      `<mxCell id="${id}" value="${esc(boundary.label)}" style="${BOUNDARY_STYLE}" vertex="1" parent="1">` +
        `<mxGeometry x="${boundary.x}" y="${boundary.y}" width="${boundary.width}" height="${boundary.height}" as="geometry"/>` +
        '</mxCell>',
    );
  }
  for (const component of arch.components) {
    if (isSpanAnchor(component.id)) {
      continue;
    }
    const pos = component.pos;
    const size = component.size || [120, 60];
    const box = layoutReport.components.find((entry) => entry.id === component.id);
    const x = box?.x ?? pos[0];
    const y = box?.y ?? pos[1];
    const width = box?.width ?? size[0];
    const height = box?.height ?? size[1];
    const style =
      'rounded=1;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;fontSize=11;' +
      (TYPE_STYLES[component.type] || TYPE_STYLES.external);
    const id = allocId();
    componentIdMap.set(component.id, id);
    cells.push(
      `<mxCell id="${id}" value="${componentValue(component.label, component.sublabel)}" style="${style}" vertex="1" parent="1">` +
        `<mxGeometry x="${x}" y="${y}" width="${width}" height="${height}" as="geometry"/>` +
        '</mxCell>',
    );
  }
  for (const connection of arch.connections || []) {
    const source = componentIdMap.get(connection.from);
    const target = componentIdMap.get(connection.to);
    if (!source || !target) {
      continue;
    }
    const variant = connection.variant || 'default';
    const style = EDGE_STYLES[variant] || EDGE_STYLES.default;
    const label = connection.label ? esc(connection.label) : '';
    const id = allocId();
    cells.push(
      `<mxCell id="${id}" value="${label}" style="${style}" edge="1" parent="1" source="${source}" target="${target}">` +
        '<mxGeometry relative="1" as="geometry"/>' +
        '</mxCell>',
    );
  }
  const pageWidth = Math.max(900, layoutReport.viewBox[0] + 40);
  const pageHeight = Math.max(1100, layoutReport.viewBox[1] + 80);
  const title = arch.meta?.title || 'Architecture';
  return `<?xml version="1.0" encoding="UTF-8"?>
<mxfile host="app.diagrams.net" modified="${new Date().toISOString()}" agent="archify-to-drawio" version="22.1.0" type="device">
  <diagram id="archify-diagram" name="${esc(title)}">
    <mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="${pageWidth}" pageHeight="${pageHeight}" math="0" shadow="0">
      <root>
        ${cells.join('\n        ')}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
`;
}

function main() {
  const inputPath = resolve(process.argv[2] || 'zephyr-architecture.architecture.json');
  const outputPath = resolve(process.argv[3] || inputPath.replace(/\.architecture\.json$/i, '.drawio'));
  const archifyRoot = resolve(process.argv[4] || resolve(inputPath, '..', 'archify'));
  const arch = JSON.parse(readFileSync(inputPath, 'utf8'));
  const layoutReport = JSON.parse(
    execSync(
      `node "${resolve(archifyRoot, 'archify/bin/archify.mjs')}" inspect architecture "${inputPath}"`,
      { encoding: 'utf8' },
    ),
  );
  writeFileSync(outputPath, architectureToDrawio(arch, layoutReport), 'utf8');
  console.log(outputPath);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  main();
}
