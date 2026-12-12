"""Conservative spoken rendering for common LaTeX expressions.

This is a speech-oriented normalizer, not a symbolic algebra engine. It never
changes the source notation stored in a document or shown in study notes.
"""
from __future__ import annotations

import re


GREEK_NAMES = {
    "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
    "epsilon": "epsilon", "theta": "theta", "lambda": "lambda", "mu": "mu",
    "pi": "pi", "rho": "rho", "sigma": "sigma", "tau": "tau",
    "phi": "phi", "psi": "psi", "omega": "omega", "Delta": "capital delta",
    "Sigma": "capital sigma", "Omega": "capital omega",
}
COMMAND_WORDS = {
    "cdot": "times", "times": "times", "div": "divided by",
    "pm": "plus or minus", "mp": "minus or plus",
    "le": "less than or equal to", "leq": "less than or equal to",
    "ge": "greater than or equal to", "geq": "greater than or equal to",
    "neq": "not equal to", "ne": "not equal to", "approx": "approximately",
    "equiv": "is equivalent to", "infty": "infinity",
    "rightarrow": "approaches", "to": "to", "in": "is in",
    "perp": "perpendicular to", "parallel": "parallel to",
    "therefore": "therefore", " because": "because",
    "sin": "sine", "cos": "cosine", "tan": "tangent",
    "log": "log", "ln": "natural log", "lim": "limit",
    "int": "integral", "sum": "sum", "prod": "product",
}


def _unwrap_simple_braces(value: str) -> str:
    return re.sub(r"\\(?:mathrm|operatorname|text|mathbf|mathit|mathsf|overline)\{([^{}]*)\}", r" \1 ", value)


def _replace_nested_fraction(value: str) -> str:
    patterns = (r"\\(?:dfrac|tfrac|frac)\{([^{}]+)\}\{([^{}]+)\}",)
    result = value
    for pattern in patterns:
        previous = None
        while previous != result:
            previous = result
            result = re.sub(pattern, lambda m: " the fraction " + m.group(1) + " over " + m.group(2), result)
    return result


def _replace_roots(value: str) -> str:
    value = re.sub(
        r"\\sqrt\[([^\]]+)\]\{([^{}]+)\}",
        lambda m: m.group(1) + " root of " + m.group(2),
        value,
    )
    value = re.sub(r"\\sqrt\{([^{}]+)\}", lambda m: "square root of " + m.group(1), value)
    return value


def _replace_powers(value: str) -> str:
    def power(match: re.Match[str]) -> str:
        base, exponent = match.group(1), match.group(2).strip()
        if exponent == "2":
            return base + " squared"
        if exponent == "3":
            return base + " cubed"
        return base + " to the power of " + exponent

    value = re.sub(r"([A-Za-z0-9]+)\^\{([^{}]+)\}", power, value)
    value = re.sub(r"([A-Za-z0-9]+)\^([0-9])", power, value)
    return value


def _replace_subscripts(value: str) -> str:
    value = re.sub(r"([A-Za-z0-9]+)_\{([^{}]+)\}", r"\1 subscript \2", value)
    value = re.sub(r"([A-Za-z0-9]+)_([A-Za-z0-9])", r"\1 subscript \2", value)
    return value


def verbalize_latex(expression: str) -> str:
    """Convert common mathematical notation into a readable spoken string."""
    value = expression.strip()
    value = value.replace("\\left", " ").replace("\\right", " ")
    value = value.replace("\\,", " ").replace("\\;", " ").replace("\\!", "")
    value = _replace_nested_fraction(value)
    value = _replace_roots(value)
    value = _replace_powers(value)
    value = _replace_subscripts(value)
    value = _unwrap_simple_braces(value)

    for name, spoken in sorted(GREEK_NAMES.items(), key=lambda item: -len(item[0])):
        value = value.replace("\\" + name, " " + spoken + " ")
    for command, spoken in COMMAND_WORDS.items():
        value = value.replace("\\" + command, " " + spoken + " ")

    value = value.replace("\\begin{bmatrix}", " matrix ")
    value = value.replace("\\end{bmatrix}", " end matrix ")
    value = value.replace("\\begin{pmatrix}", " matrix ")
    value = value.replace("\\end{pmatrix}", " end matrix ")
    value = value.replace("\\begin{matrix}", " matrix ")
    value = value.replace("\\end{matrix}", " end matrix ")
    value = value.replace("\\", " ")
    value = value.replace("&", " and ")
    value = value.replace("{", " ").replace("}", " ")
    value = value.replace("^", " to the power of ")
    value = value.replace("_", " subscript ")
    value = value.replace("=", " equals ")
    value = value.replace("+", " plus ")
    value = value.replace("-", " minus ")
    value = value.replace("*", " times ")
    value = value.replace("/", " divided by ")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def verbalize_math_for_speech(text: str) -> str:
    """Replace explicit LaTeX math spans with spoken phrasing; leave all other prose intact."""
    value = text or ""

    def replace_display(match: re.Match[str]) -> str:
        expression = match.group(1) or match.group(2) or match.group(3) or ""
        return " " + verbalize_latex(expression) + " "

    value = re.sub(r"\$\$(.*?)\$\$|\\\[(.*?)\\\]|\\\((.*?)\\\)", replace_display, value, flags=re.DOTALL)
    return re.sub(r"\s+", " ", value).strip()
