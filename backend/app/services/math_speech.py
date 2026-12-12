"""Deterministic verbalization for common mathematical LaTeX constructs.

This deliberately handles a useful, explicit subset instead of asking a language
model to invent a spoken interpretation. Unsupported macros are surfaced as their
human-readable command names; the source LaTeX remains available in the UI.
"""

from __future__ import annotations

import re

_GREEK = {
    "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
    "epsilon": "epsilon", "varepsilon": "epsilon", "zeta": "zeta", "eta": "eta",
    "theta": "theta", "vartheta": "theta", "iota": "iota", "kappa": "kappa",
    "lambda": "lambda", "mu": "mu", "nu": "nu", "xi": "xi", "pi": "pi",
    "varpi": "pi", "rho": "rho", "varrho": "rho", "sigma": "sigma",
    "varsigma": "sigma", "tau": "tau", "upsilon": "upsilon", "phi": "phi",
    "varphi": "phi", "chi": "chi", "psi": "psi", "omega": "omega",
    "Gamma": "capital gamma", "Delta": "capital delta", "Theta": "capital theta",
    "Lambda": "capital lambda", "Xi": "capital xi", "Pi": "capital pi",
    "Sigma": "capital sigma", "Upsilon": "capital upsilon", "Phi": "capital phi",
    "Psi": "capital psi", "Omega": "capital omega",
}

_COMMANDS = {
    "cdot": "times", "times": "multiplied by", "div": "divided by",
    "pm": "plus or minus", "mp": "minus or plus", "le": "less than or equal to",
    "leq": "less than or equal to", "ge": "greater than or equal to",
    "geq": "greater than or equal to", "neq": "not equal to",
    "approx": "approximately equal to", "equiv": "equivalent to",
    "in": "belongs to", "notin": "does not belong to", "subset": "is a subset of",
    "subseteq": "is a subset of or equal to", "cup": "union", "cap": "intersection",
    "infty": "infinity", "partial": "partial", "nabla": "nabla",
    "therefore": "therefore", "because": "because", "forall": "for all",
    "exists": "there exists", "emptyset": "empty set", "varnothing": "empty set",
    "to": "to", "rightarrow": "maps to", "Rightarrow": "implies",
    "leftrightarrow": "if and only if", "Leftrightarrow": "if and only if",
    "ldots": "and so on", "cdots": "and so on", "dots": "and so on",
    "pi": "pi", "degree": "degrees", "Re": "real part", "Im": "imaginary part",
    "sin": "sine", "cos": "cosine", "tan": "tangent", "cot": "cotangent",
    "sec": "secant", "csc": "cosecant", "log": "log", "ln": "natural log",
    "lim": "limit", "max": "maximum", "min": "minimum", "det": "determinant",
    "dim": "dimension", "ker": "kernel", "Pr": "probability",
}

_MATRIX_ENVS = {
    "matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix",
    "smallmatrix", "array",
}


def _read_argument(source: str, index: int) -> tuple[str, int]:
    """Read one braced group or one TeX atom at source[index]."""
    while index < len(source) and source[index].isspace():
        index += 1
    if index >= len(source):
        return "", index

    if source[index] == "{":
        depth = 1
        start = index + 1
        cursor = start
        while cursor < len(source) and depth:
            if source[cursor] == "{":
                depth += 1
            elif source[cursor] == "}":
                depth -= 1
            cursor += 1
        return source[start:cursor - 1 if depth == 0 else cursor], cursor

    if source[index] == "\\":
        cursor = index + 1
        if cursor < len(source) and source[cursor].isalpha():
            while cursor < len(source) and source[cursor].isalpha():
                cursor += 1
        else:
            cursor = min(len(source), cursor + 1)
        return source[index:cursor], cursor

    return source[index], index + 1


def _matrix_expression(environment: str, body: str) -> str:
    rows: list[str] = []
    for raw_row in re.split(r"\\\\", body):
        cells = [verbalize_latex(cell) for cell in raw_row.split("&")]
        cells = [cell for cell in cells if cell]
        if cells:
            rows.append("row " + str(len(rows) + 1) + ": " + ", ".join(cells))
    if not rows:
        return "matrix"
    return "matrix. " + ". ".join(rows)


def _extract_matrix(source: str, index: int) -> tuple[str, int] | None:
    match = re.match(
        r"\\begin\{([A-Za-z*]+)\}(.*?)\\end\{\1\}",
        source[index:],
        flags=re.DOTALL,
    )
    if not match or match.group(1) not in _MATRIX_ENVS:
        return None
    return _matrix_expression(match.group(1), match.group(2)), index + match.end()


def _verbalize(source: str) -> str:
    output: list[str] = []
    index = 0

    while index < len(source):
        char = source[index]

        if char.isspace():
            output.append(" ")
            index += 1
            continue

        if source.startswith(r"\begin", index):
            matrix = _extract_matrix(source, index)
            if matrix:
                spoken, index = matrix
                output.append(spoken)
                continue

        if char == "\\":
            if source.startswith(r"\\", index):
                output.append(" next row ")
                index += 2
                continue

            cursor = index + 1
            if cursor < len(source) and source[cursor].isalpha():
                while cursor < len(source) and source[cursor].isalpha():
                    cursor += 1
                command = source[index + 1:cursor]
            elif cursor < len(source):
                command = source[cursor]
                cursor += 1
            else:
                index += 1
                continue

            if command in {"frac", "dfrac", "tfrac"}:
                numerator, after_num = _read_argument(source, cursor)
                denominator, index = _read_argument(source, after_num)
                output.append(
                    " fraction " + _verbalize(numerator) + " over "
                    + _verbalize(denominator) + " "
                )
                continue

            if command == "sqrt":
                if cursor < len(source) and source[cursor] == "[":
                    closing = source.find("]", cursor + 1)
                    if closing >= 0:
                        degree = source[cursor + 1:closing]
                        radicand, index = _read_argument(source, closing + 1)
                        output.append(
                            " " + _verbalize(degree) + " root of "
                            + _verbalize(radicand) + " "
                        )
                        continue
                radicand, index = _read_argument(source, cursor)
                output.append(" square root of " + _verbalize(radicand) + " ")
                continue

            if command in {"text", "mathrm", "mathit", "mathbf", "operatorname", "overline", "underline", "hat", "bar", "vec", "widetilde", "widehat"}:
                argument, index = _read_argument(source, cursor)
                spoken = _verbalize(argument)
                if command in {"hat", "widehat"}:
                    output.append(" " + spoken + " hat ")
                elif command == "bar":
                    output.append(" " + spoken + " bar ")
                elif command == "vec":
                    output.append(" vector " + spoken + " ")
                elif command == "overline":
                    output.append(" " + spoken + " bar ")
                elif command == "underline":
                    output.append(" " + spoken + " underline ")
                elif command == "widetilde":
                    output.append(" " + spoken + " tilde ")
                else:
                    output.append(" " + spoken + " ")
                continue

            if command in {"left", "right", "displaystyle", "textstyle", "scriptstyle", "limits", "nolimits", "quad", "qquad", "enspace", "thinspace"}:
                index = cursor
                output.append(" ")
                continue

            if command in {"sum", "int", "iint", "iiint", "oint", "prod"}:
                output.append({
                    "sum": " summation ",
                    "int": " integral ",
                    "iint": " double integral ",
                    "iiint": " triple integral ",
                    "oint": " contour integral ",
                    "prod": " product ",
                }[command])
                index = cursor
                continue

            if command in _GREEK:
                output.append(" " + _GREEK[command] + " ")
            elif command in _COMMANDS:
                output.append(" " + _COMMANDS[command] + " ")
            elif command == ",":
                output.append(" ")
            elif command == ";":
                output.append(" ")
            elif command == "!":
                output.append(" ")
            elif command == " ":
                output.append(" ")
            else:
                # Keep unknown commands intelligible without emitting raw TeX syntax.
                output.append(" " + command.replace("_", " ") + " ")
            index = cursor
            continue

        if char == "^":
            exponent, index = _read_argument(source, index + 1)
            output.append(" to the power of " + _verbalize(exponent) + " ")
            continue

        if char == "_":
            subscript, index = _read_argument(source, index + 1)
            output.append(" subscript " + _verbalize(subscript) + " ")
            continue

        if char == "+":
            output.append(" plus ")
        elif char in {"-", "−"}:
            output.append(" minus ")
        elif char in {"=", "＝"}:
            output.append(" equals ")
        elif char == "*":
            output.append(" times ")
        elif char == "/":
            output.append(" divided by ")
        elif char == "<":
            output.append(" less than ")
        elif char == ">":
            output.append(" greater than ")
        elif char == "×":
            output.append(" times ")
        elif char == "÷":
            output.append(" divided by ")
        elif char == "∞":
            output.append(" infinity ")
        elif char == "π":
            output.append(" pi ")
        elif char == "∑":
            output.append(" summation ")
        elif char == "∫":
            output.append(" integral ")
        elif char in "{}":
            output.append(" ")
        elif char == "&":
            output.append(" and ")
        elif char == "~":
            output.append(" ")
        elif char in "()[]":
            output.append(" ")
        elif char in ",;:":
            output.append(" ")
        else:
            output.append(char)
        index += 1

    result = "".join(output)
    result = re.sub(r"\s+", " ", result)
    result = re.sub(r"\s+([,.])", r"\1", result)
    return result.strip(" ,.;")


def verbalize_latex(latex: str) -> str:
    """Convert common printed-math LaTeX constructs into speech-friendly text."""
    if not isinstance(latex, str):
        raise TypeError("LaTeX expression must be a string")
    source = latex.strip()
    if not source:
        return ""

    # Remove math-mode wrappers only; the inner expression is preserved.
    if source.startswith(r"\[") and source.endswith(r"\]"):
        source = source[2:-2]
    elif source.startswith(r"\(") and source.endswith(r"\)"):
        source = source[2:-2]
    elif source.startswith("$$") and source.endswith("$$"):
        source = source[2:-2]
    elif source.startswith("$") and source.endswith("$"):
        source = source[1:-1]

    return _verbalize(source)
