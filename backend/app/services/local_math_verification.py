"""Safe, CPU-only checks for OCR formula candidates.

This module intentionally supports a small arithmetic grammar. It never evaluates
user-provided Python, invokes SymPy's expression parser, or guesses at LaTeX.
Unsupported notation returns unable_to_verify rather than a false pass.
"""
from __future__ import annotations

import ast
import math
import re
from collections import defaultdict
from fractions import Fraction
from typing import Any

_MAX_SOURCE_CHARS = 1200
_MAX_AST_NODES = 160
_MAX_POWER = 6
_MAX_TERMS = 256


class _UnsupportedExpression(ValueError):
    pass


def _add(left: dict[tuple[str, ...], Fraction], right: dict[tuple[str, ...], Fraction], sign: int = 1):
    result = defaultdict(Fraction)
    for key, value in left.items():
        result[key] += value
    for key, value in right.items():
        result[key] += sign * value
    return {key: value for key, value in result.items() if value}


def _multiply(left: dict[tuple[str, ...], Fraction], right: dict[tuple[str, ...], Fraction]):
    result = defaultdict(Fraction)
    for left_key, left_value in left.items():
        for right_key, right_value in right.items():
            key = tuple(sorted(left_key + right_key))
            result[key] += left_value * right_value
            if len(result) > _MAX_TERMS:
                raise _UnsupportedExpression("polynomial term limit exceeded")
    return {key: value for key, value in result.items() if value}


def _constant(value: Fraction):
    return {} if value == 0 else {(): value}


def _parse_node(node: ast.AST, depth: int = 0):
    if depth > 32:
        raise _UnsupportedExpression("expression nesting limit exceeded")
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        if isinstance(node.value, float) and not math.isfinite(node.value):
            raise _UnsupportedExpression("non-finite numeric values are unsupported")
        try:
            value = Fraction(str(node.value))
        except (ValueError, ZeroDivisionError):
            raise _UnsupportedExpression("invalid numeric literal") from None
        return _constant(value)
    if isinstance(node, ast.Name) and re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", node.id):
        return {(node.id,): Fraction(1)}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _parse_node(node.operand, depth + 1)
        return value if isinstance(node.op, ast.UAdd) else {key: -item for key, item in value.items()}
    if isinstance(node, ast.BinOp):
        left = _parse_node(node.left, depth + 1)
        right = _parse_node(node.right, depth + 1)
        if isinstance(node.op, ast.Add):
            return _add(left, right)
        if isinstance(node.op, ast.Sub):
            return _add(left, right, -1)
        if isinstance(node.op, ast.Mult):
            return _multiply(left, right)
        if isinstance(node.op, ast.Div):
            if set(right) - {()}:
                raise _UnsupportedExpression("division by a symbolic expression is unsupported")
            divisor = right.get((), Fraction(0))
            if divisor == 0:
                raise _UnsupportedExpression("division by zero")
            return {key: value / divisor for key, value in left.items()}
        if isinstance(node.op, ast.Pow):
            if set(right) - {()}:
                raise _UnsupportedExpression("symbolic exponents are unsupported")
            exponent = right.get((), Fraction(0))
            if exponent.denominator != 1 or not 0 <= exponent <= _MAX_POWER:
                raise _UnsupportedExpression("only integer powers from 0 to 6 are supported")
            result = _constant(Fraction(1))
            for _ in range(int(exponent)):
                result = _multiply(result, left)
            return result
    raise _UnsupportedExpression("expression contains unsupported syntax")


def _parse_polynomial(expression: str):
    cleaned = expression.strip().replace("×", "*").replace("·", "*").replace("−", "-").replace("÷", "/")
    if not cleaned or len(cleaned) > _MAX_SOURCE_CHARS:
        raise _UnsupportedExpression("empty or oversized expression")
    # Do not try to interpret LaTeX, function calls, implicit multiplication or subscripts.
    if "\\" in cleaned or any(token in cleaned for token in (";", "[", "]", "{", "}", "^")):
        raise _UnsupportedExpression("LaTeX, subscripts and non-basic notation require review")
    try:
        parsed = ast.parse(cleaned, mode="eval")
    except (SyntaxError, ValueError):
        raise _UnsupportedExpression("expression is outside the supported arithmetic grammar") from None
    if sum(1 for _ in ast.walk(parsed)) > _MAX_AST_NODES:
        raise _UnsupportedExpression("expression complexity limit exceeded")
    return _parse_node(parsed.body)


def _equation_polynomial(value: str):
    parts = value.split("=")
    if len(parts) != 2:
        raise _UnsupportedExpression("exactly one equality sign is required")
    return _add(_parse_polynomial(parts[0]), _parse_polynomial(parts[1]), -1)


def _proportional(left: dict[tuple[str, ...], Fraction], right: dict[tuple[str, ...], Fraction]) -> bool:
    if not left or not right:
        return not left and not right
    if set(left) != set(right):
        return False
    first_key = next(iter(left))
    scale = left[first_key] / right[first_key]
    return all(left[key] == right[key] * scale for key in left)


def verify_formula_candidate(source_ocr: str, candidate_latex: str | None) -> dict[str, Any]:
    """Compare simple OCR and candidate equations without executing arbitrary input."""
    base = {
        "method": "restricted_polynomial_equivalence_cpu",
        "source": "PaddleOCR-VL OCR text",
        "candidate": "local visual model / formula recognizer",
        "needs_human_review": True,
    }
    if not candidate_latex or not source_ocr:
        return {**base, "status": "unable_to_verify", "reason": "source_or_candidate_missing"}
    try:
        source = _equation_polynomial(source_ocr)
        candidate = _equation_polynomial(candidate_latex)
    except _UnsupportedExpression as exc:
        return {**base, "status": "unable_to_verify", "reason": str(exc)}
    if _proportional(source, candidate):
        return {**base, "status": "equivalent_under_supported_algebra", "reason": None}
    return {**base, "status": "not_equivalent_under_supported_algebra", "reason": "normalized_equation_polynomials_differ"}
