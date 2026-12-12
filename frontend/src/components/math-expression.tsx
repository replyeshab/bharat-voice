"use client";

import { useMemo } from "react";
import katex from "katex";

type MathExpressionProps = {
  latex: string;
  displayMode?: boolean;
  className?: string;
};

/**
 * Render extracted LaTeX with KaTeX's trust boundary disabled.
 * Invalid or unsupported expressions remain visible as plain text instead of disappearing.
 */
export function MathExpression({
  latex,
  displayMode = false,
  className = "",
}: MathExpressionProps) {
  const markup = useMemo(() => {
    const expression = latex.trim();
    if (!expression) return null;
    try {
      return katex.renderToString(expression, {
        displayMode,
        throwOnError: true,
        trust: false,
        strict: "ignore",
        maxExpand: 1000,
        maxSize: 12,
        output: "htmlAndMathml",
      });
    } catch {
      return null;
    }
  }, [latex, displayMode]);

  if (!markup) {
    return (
      <code className={`break-all rounded bg-slate-50 px-2 py-1 text-xs text-slate-700 ${className}`}>
        {latex}
      </code>
    );
  }

  return (
    <span
      className={`bv-math-expression inline-block max-w-full overflow-x-auto align-middle ${className}`}
      role="math"
      aria-label={latex}
      dangerouslySetInnerHTML={{ __html: markup }}
    />
  );
}
