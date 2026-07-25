#!/usr/bin/env node
/**
 * Auto-layout FSM subgraph using ELK.js or Dagre.
 * Reads JSON from stdin: { engine: "elk"|"dagre", graph: ELKGraph }
 * Writes JSON to stdout: { nodes: { id: { x, y, width, height } } }
 */
import ELK from "elkjs/lib/elk.bundled.js";
import dagre from "dagre";
import { readFileSync } from "fs";

const input = JSON.parse(readFileSync(0, "utf-8"));
const engine = input.engine || "elk";
const graph = input.graph;

function flattenElk(node, out = {}) {
  if (node.width != null && node.height != null) {
    out[node.id] = {
      x: node.x ?? 0,
      y: node.y ?? 0,
      width: node.width,
      height: node.height,
    };
  }
  for (const child of node.children || []) {
    flattenElk(child, out);
  }
  return out;
}

async function runElk() {
  const elk = new ELK();
  const layouted = await elk.layout(graph);
  return flattenElk(layouted);
}

function runDagre() {
  const g = new dagre.graphlib.Graph();
  g.setGraph({
    rankdir: "TB",
    nodesep: input.nodeSpacing ?? 200,
    ranksep: input.layerSpacing ?? 200,
    marginx: input.marginX ?? 50,
    marginy: input.marginY ?? 38,
  });
  g.setDefaultEdgeLabel(() => ({}));
  for (const child of graph.children || []) {
    g.setNode(child.id, { width: child.width, height: child.height });
  }
  for (const edge of graph.edges || []) {
    const s = edge.sources?.[0];
    const t = edge.targets?.[0];
    if (s && t) {
      g.setEdge(s, t);
    }
  }
  dagre.layout(g);
  const out = {};
  for (const id of g.nodes()) {
    const n = g.node(id);
    out[id] = {
      x: n.x - n.width / 2,
      y: n.y - n.height / 2,
      width: n.width,
      height: n.height,
    };
  }
  return out;
}

const nodes = engine === "dagre" ? runDagre() : await runElk();
process.stdout.write(JSON.stringify({ engine, nodes }));
