"""Bounded expression interpreter and isolated symbolic worker.

No eval/exec, string-based sympify, imports, attributes, or arbitrary functions
are accepted. The parent terminates symbolic work after twelve seconds.
"""
from __future__ import annotations

import ast
import json
import math
import sys

FUNCTIONS = {name: getattr(math, name) for name in (
    "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
    "exp", "log", "log10", "sqrt", "floor", "ceil",
)}
FUNCTIONS["abs"] = abs
CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
VARIABLES = frozenset({"x", "y", "z", "t"})


def finite_number(value, name="number") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite real number.")
    try:
        result = float(value)
    except (ValueError, OverflowError):
        raise ValueError(f"{name} is outside the supported numeric range.") from None
    if not math.isfinite(result) or abs(result) > 1e100:
        raise ValueError(f"{name} must be finite with magnitude at most 1e100.")
    return result


def expression_tree(expression: str, allowed_variables=VARIABLES) -> ast.expr:
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 1000:
        raise ValueError("Provide an expression of 1–1000 characters; use ** for powers.")
    try:
        tree = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        raise ValueError("Invalid expression syntax; use ordinary mathematical operators and ** for powers.") from None
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("Expression exceeds the 128-node complexity limit.")

    def check(node, depth=0):
        if depth > 16:
            raise ValueError("Expression nesting is too deep.")
        if isinstance(node, ast.Constant):
            finite_number(node.value, "Expression constant")
        elif isinstance(node, ast.Name) and node.id in set(allowed_variables) | CONSTANTS.keys():
            pass
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            check(node.left, depth + 1)
            check(node.right, depth + 1)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            check(node.operand, depth + 1)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id in FUNCTIONS and len(node.args) == 1 and not node.keywords):
            check(node.args[0], depth + 1)
        else:
            raise ValueError("Only real numbers, x/y/z/t, pi/e/tau, arithmetic, and documented one-argument math functions are supported.")
    check(tree)
    return tree


def evaluate(tree: ast.expr, bindings: dict | None = None) -> float:
    supplied = bindings or {}
    if not isinstance(supplied, dict) or any(k not in VARIABLES for k in supplied):
        raise ValueError("Bindings may contain only x, y, z and t.")
    env = {**CONSTANTS, **{k: finite_number(v, k) for k, v in supplied.items()}}

    def visit(node):
        if isinstance(node, ast.Constant):
            value = float(node.value)
        elif isinstance(node, ast.Name):
            if node.id not in env:
                raise ValueError(f"Provide a numeric binding for {node.id}.")
            value = env[node.id]
        elif isinstance(node, ast.UnaryOp):
            operand = visit(node.operand)
            value = operand if isinstance(node.op, ast.UAdd) else -operand
        elif isinstance(node, ast.Call):
            value = FUNCTIONS[node.func.id](visit(node.args[0]))
        elif isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                value = left + right
            elif isinstance(node.op, ast.Sub):
                value = left - right
            elif isinstance(node.op, ast.Mult):
                value = left * right
            elif isinstance(node.op, ast.Div):
                value = left / right
            else:
                if abs(right) > 100:
                    raise ValueError("Power exponents must have magnitude at most 100.")
                value = left ** right
        else:
            raise ValueError("Unsupported expression node.")
        return finite_number(value, "Intermediate result")

    try:
        return visit(tree)
    except (OverflowError, ZeroDivisionError):
        raise ValueError("The expression overflows or divides by zero.") from None


def symbolic(payload: dict) -> dict:
    try:
        import sympy as sp
    except ImportError:
        raise ValueError("Symbolic operations need SymPy: install requirements-research.txt in JARVIS's Python environment.") from None
    variable = payload.get("variable", "x")
    if variable not in VARIABLES:
        raise ValueError("Symbolic variable must be x, y, z or t.")
    tree = expression_tree(payload.get("expression"), {variable})
    operation = payload.get("operation", "differentiate")
    if operation == "solve":
        # Enforce polynomial *input* before SymPy can cancel denominators. For
        # example, 1/(1/x) simplifies to x but remains undefined at x=0 in the
        # submitted expression. Reporting 0 as a root would be incorrect.
        def contains_variable(node):
            return any(isinstance(part, ast.Name) and part.id == variable for part in ast.walk(node))

        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and contains_variable(node.right):
                raise ValueError("Solve requires polynomial input; variable-containing denominators are excluded.")
            if isinstance(node, ast.Call) and contains_variable(node.args[0]):
                raise ValueError("Solve requires polynomial input; functions of the variable are excluded.")
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and contains_variable(node.left):
                exponent = evaluate(node.right)
                if exponent < 0 or not exponent.is_integer():
                    raise ValueError("Solve requires nonnegative integer powers of the variable.")
    symbol = sp.Symbol(variable, real=True)
    constants = {"pi": sp.pi, "e": sp.E, "tau": 2 * sp.pi, variable: symbol}
    functions = {name: getattr(sp, name) for name in (
        "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh", "exp", "log", "sqrt", "floor",
    )}
    functions.update({"ceil": sp.ceiling, "abs": sp.Abs, "log10": lambda v: sp.log(v, 10)})
    power_count = 0

    def build(node):
        nonlocal power_count
        if isinstance(node, ast.Constant):
            return sp.Integer(node.value) if isinstance(node.value, int) else sp.Rational(str(node.value))
        if isinstance(node, ast.Name):
            return constants[node.id]
        if isinstance(node, ast.UnaryOp):
            operand = build(node.operand)
            return operand if isinstance(node.op, ast.UAdd) else -operand
        if isinstance(node, ast.Call):
            return functions[node.func.id](build(node.args[0]))
        left = build(node.left)
        if isinstance(node.op, ast.Pow):
            power_count += 1
            if power_count > 6 or any(isinstance(n, ast.Pow) for n in ast.walk(node.left)):
                raise ValueError("Symbolic powers cannot be nested and are limited to six occurrences.")
            # Evaluate only a numeric exponent. A symbolic exponent is deliberately
            # excluded from this bounded workbench.
            exponent = evaluate(node.right)
            if abs(exponent) > 20:
                raise ValueError("Symbolic power exponents must have magnitude at most 20.")
            return left ** build(node.right)
        right = build(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        return left / right

    expression = build(tree)
    if expression.has(sp.zoo, sp.oo, -sp.oo, sp.nan):
        raise ValueError("Expression is undefined or infinite.")
    if operation == "differentiate":
        order = payload.get("order", 1)
        if isinstance(order, bool) or not isinstance(order, int) or not 1 <= order <= 4:
            raise ValueError("Derivative order must be an integer from 1 to 4.")
        result = sp.diff(expression, symbol, order)
        notes = "Real variable; domain restrictions of the original expression still apply."
    elif operation == "integrate":
        result = sp.integrate(expression, symbol)
        notes = "Indefinite integral; add an arbitrary integration constant C. Domain restrictions still apply."
    elif operation == "solve":
        try:
            polynomial = sp.Poly(expression, symbol)
        except sp.PolynomialError:
            raise ValueError("Solve supports only univariate polynomials with rational numeric coefficients.") from None
        if polynomial.degree() > 6 or not all(c.is_Rational for c in polynomial.all_coeffs()):
            raise ValueError("Solve supports rational-coefficient polynomials of degree at most six.")
        result = sp.solveset(expression, symbol, domain=sp.S.Reals)
        notes = "Solves expression = 0 over the real numbers; complex roots are excluded."
    else:
        raise ValueError("Symbolic operation must be differentiate, integrate or solve.")
    result_text, latex = str(result), sp.latex(result)
    if len(result_text) + len(latex) > 20_000:
        raise ValueError("Symbolic result exceeds the display limit; simplify the input.")
    return {"operation": operation, "expression": payload["expression"], "variable": variable,
            "result": result_text, "latex": latex, "notes": notes,
            "unevaluated_integral": bool(result.has(sp.Integral)), "engine": "SymPy " + sp.__version__}


def main():
    try:
        request = sys.stdin.read(16_385)
        if len(request) > 16_384:
            raise ValueError("Symbolic request is too large.")
        payload = json.loads(request)
        if not isinstance(payload, dict):
            raise ValueError("Invalid symbolic request.")
        answer = {"ok": True, "result": symbolic(payload)}
    except (ValueError, TypeError, ArithmeticError, RecursionError) as exc:
        answer = {"ok": False, "error": str(exc)[:500]}
    except Exception:
        answer = {"ok": False, "error": "Symbolic calculation failed; simplify the expression and try again."}
    print(json.dumps(answer, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
