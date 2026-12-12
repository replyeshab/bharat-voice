"use client";

import { ArrowRight, Network } from "lucide-react";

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

export function ConceptMapView({ map }: { map: ConceptMapData }) {
  const nodes = map.nodes.slice(0, 8);
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const edges = map.edges.filter((edge) => byId.has(edge.from) && byId.has(edge.to)).slice(0, 12);

  if (nodes.length < 2) return null;

  return (
    <section className="mt-5 rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2">
        <span className="grid h-9 w-9 place-items-center rounded-lg bg-rose-50 text-rose-700">
          <Network size={18} />
        </span>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Visual concept map</h3>
          <p className="text-xs text-slate-500">Relationships extracted from the generated notes and linked to source pages.</p>
        </div>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {nodes.map((node, index) => (
          <article key={node.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-start gap-2">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-slate-900 text-[10px] font-semibold text-white">
                {index + 1}
              </span>
              <h4 className="text-sm font-semibold leading-5 text-slate-900">{node.label}</h4>
            </div>
            {node.detail && <p className="mt-2 text-xs leading-5 text-slate-600">{node.detail}</p>}
            {node.source_pages.length > 0 && (
              <p className="mt-2 text-[10px] font-medium text-rose-700">
                Source {node.source_pages.map((page) => `p. ${page}`).join(", ")}
              </p>
            )}
          </article>
        ))}
      </div>

      {edges.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500">Explained relationships</p>
          <div className="flex flex-wrap gap-2">
            {edges.map((edge, index) => {
              const from = byId.get(edge.from);
              const to = byId.get(edge.to);
              if (!from || !to) return null;
              return (
                <div key={`${edge.from}-${edge.to}-${index}`} className="inline-flex max-w-full flex-wrap items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs">
                  <span className="font-semibold text-slate-800">{from.label}</span>
                  <ArrowRight size={13} className="shrink-0 text-rose-600" />
                  <span className="font-semibold text-slate-800">{to.label}</span>
                  {edge.label && <span className="basis-full text-[10px] leading-4 text-slate-500">{edge.label}</span>}
                </div>
              );
            })}
          </div>
        </div>
      )}
      <p className="mt-3 text-[10px] leading-4 text-slate-500">
        AI-generated study aid. Check the cited source pages before relying on a relationship or interpretation.
      </p>
    </section>
  );
}
