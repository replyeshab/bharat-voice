"use client";

import { Network } from "lucide-react";

export type ConceptMapNode = {
  id: string;
  label: string;
  detail: string;
  source_pages: number[];
};

export type ConceptMapEdge = {
  from: string;
  to: string;
  label: string;
};

export type ConceptMapData = {
  nodes: ConceptMapNode[];
  edges: ConceptMapEdge[];
};

const CARD_WIDTH = 350;
const CARD_HEIGHT = 118;
const COLUMN_GAP = 190;
const ROW_GAP = 58;
const LEFT = 64;
const TOP = 54;
const SVG_WIDTH = 2 * CARD_WIDTH + COLUMN_GAP + LEFT * 2;

function nodePosition(index: number) {
  const column = index % 2;
  const row = Math.floor(index / 2);
  return {
    x: LEFT + column * (CARD_WIDTH + COLUMN_GAP),
    y: TOP + row * (CARD_HEIGHT + ROW_GAP),
  };
}

function connectionPath(from: ReturnType<typeof nodePosition>, to: ReturnType<typeof nodePosition>) {
  const fromIndex = { x: from.x + CARD_WIDTH / 2, y: from.y + CARD_HEIGHT / 2 };
  const toIndex = { x: to.x + CARD_WIDTH / 2, y: to.y + CARD_HEIGHT / 2 };
  if (Math.abs(toIndex.x - fromIndex.x) >= Math.abs(toIndex.y - fromIndex.y)) {
    const direction = toIndex.x >= fromIndex.x ? 1 : -1;
    const startX = fromIndex.x + direction * (CARD_WIDTH / 2);
    const endX = toIndex.x - direction * (CARD_WIDTH / 2);
    const curve = Math.max(44, Math.abs(endX - startX) * 0.42);
    return `M ${startX} ${fromIndex.y} C ${startX + direction * curve} ${fromIndex.y}, ${endX - direction * curve} ${toIndex.y}, ${endX} ${toIndex.y}`;
  }
  const direction = toIndex.y >= fromIndex.y ? 1 : -1;
  const startY = fromIndex.y + direction * (CARD_HEIGHT / 2);
  const endY = toIndex.y - direction * (CARD_HEIGHT / 2);
  const curve = Math.max(35, Math.abs(endY - startY) * 0.42);
  return `M ${fromIndex.x} ${startY} C ${fromIndex.x} ${startY + direction * curve}, ${toIndex.x} ${endY - direction * curve}, ${toIndex.x} ${endY}`;
}

function shorten(value: string, max: number) {
  const text = value.trim();
  return text.length > max ? text.slice(0, max - 1).trimEnd() + "…" : text;
}

export function ConceptMapView({
  map,
  showSourcePages = true,
}: {
  map: ConceptMapData;
  showSourcePages?: boolean;
}) {
  const nodes = map.nodes.slice(0, 8);
  const byId = new Map<string, { node: ConceptMapNode; index: number }>(
    nodes.map((node, index) => [node.id, { node, index }]),
  );
  const edges = map.edges.filter((edge) => byId.has(edge.from) && byId.has(edge.to)).slice(0, 12);
  if (nodes.length < 2) return null;

  const rows = Math.ceil(nodes.length / 2);
  const svgHeight = TOP * 2 + rows * CARD_HEIGHT + (rows - 1) * ROW_GAP;

  return (
    <section className="mt-5 rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2">
        <span className="grid h-9 w-9 place-items-center rounded-lg bg-rose-50 text-rose-700">
          <Network size={18} />
        </span>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Visual concept map</h3>
          <p className="text-xs text-slate-500">A connected view of concepts and relationships extracted from the study notes.</p>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto rounded-lg bg-slate-50 p-2">
        <svg
          role="img"
          aria-label="Source-grounded visual concept map"
          viewBox={`0 0 ${SVG_WIDTH} ${svgHeight}`}
          className="h-auto w-full"
          style={{ minWidth: "650px" }}
        >
          <defs>
            <marker id="concept-map-arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto" markerUnits="strokeWidth">
              <path d="M0,0 L0,6 L7,3 z" fill="#9f314b" />
            </marker>
          </defs>

          <g fill="none" stroke="#9f314b" strokeWidth="2" strokeOpacity="0.78">
            {edges.map((edge, index) => {
              const from = byId.get(edge.from);
              const to = byId.get(edge.to);
              if (!from || !to) return null;
              const fromPos = nodePosition(from.index);
              const toPos = nodePosition(to.index);
              return (
                <path
                  key={`${edge.from}-${edge.to}-${index}`}
                  d={connectionPath(fromPos, toPos)}
                  markerEnd="url(#concept-map-arrow)"
                />
              );
            })}
          </g>

          {edges.map((edge, index) => {
            const from = byId.get(edge.from);
            const to = byId.get(edge.to);
            if (!from || !to || !edge.label) return null;
            const fromPos = nodePosition(from.index);
            const toPos = nodePosition(to.index);
            const cx = (fromPos.x + CARD_WIDTH / 2 + toPos.x + CARD_WIDTH / 2) / 2;
            const cy = (fromPos.y + CARD_HEIGHT / 2 + toPos.y + CARD_HEIGHT / 2) / 2;
            return (
              <text
                key={`label-${edge.from}-${edge.to}-${index}`}
                x={cx}
                y={cy - 6}
                textAnchor="middle"
                fontSize="12"
                fill="#78515d"
              >
                {shorten(edge.label, 32)}
              </text>
            );
          })}

          {nodes.map((node, index) => {
            const position = nodePosition(index);
            const pageText = showSourcePages
              ? node.source_pages.length
                ? `Source ${node.source_pages.map((page) => `p.${page}`).join(", ")}`
                : "Source page not assigned"
              : "Video references appear in the study notes";
            return (
              <g key={node.id}>
                <rect
                  x={position.x}
                  y={position.y}
                  width={CARD_WIDTH}
                  height={CARD_HEIGHT}
                  rx="14"
                  fill="#ffffff"
                  stroke="#e3cbd2"
                  strokeWidth="1.5"
                />
                <circle cx={position.x + 25} cy={position.y + 27} r="13" fill="#21171b" />
                <text
                  x={position.x + 25}
                  y={position.y + 31}
                  fontSize="11"
                  fontWeight="700"
                  fill="#ffffff"
                  textAnchor="middle"
                >
                  {index + 1}
                </text>
                <text x={position.x + 49} y={position.y + 31} fontSize="16" fontWeight="700" fill="#21171b">
                  {shorten(node.label, 34)}
                </text>
                <text x={position.x + 20} y={position.y + 65} fontSize="12" fill="#5d5056">
                  {shorten(node.detail, 48)}
                </text>
                <text x={position.x + 20} y={position.y + 96} fontSize="10" fill="#a03c55">
                  {shorten(pageText, 40)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      {edges.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {edges.map((edge, index) => (
            <span key={`relation-${index}`} className="rounded-full border border-rose-100 bg-rose-50 px-2.5 py-1 text-[10px] text-rose-800">
              {byId.get(edge.from)?.node.label} → {byId.get(edge.to)?.node.label}{edge.label ? ` · ${edge.label}` : ""}
            </span>
          ))}
        </div>
      )}
      <p className="mt-3 text-[10px] leading-4 text-slate-500">
        AI-generated study aid. Check the original document pages or cited video transcript references before relying on a relationship or interpretation.
      </p>
    </section>
  );
}
