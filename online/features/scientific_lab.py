"""Local scientific arithmetic, descriptive statistics, linear fits and calculus."""
from __future__ import annotations

import json
import math
import statistics
import subprocess
import sys
from pathlib import Path

from core.outcome import done, failed, untrusted
from features._scientific_worker import evaluate, expression_tree, finite_number
from features._workspace import integer_arg

TOOL = {
    "name": "scientific_lab",
    "description": "Calculate bounded real mathematical expressions; summarize numeric arrays; fit y=slope*x+intercept with Pearson r; numerically integrate smooth functions; differentiate, integrate or solve univariate polynomials with optional SymPy. Local deterministic calculations, radians, no unit conversion. Never executes arbitrary Python. Arrays must include all intended finite observations; no silent deletion of missing values. Not a hypothesis-testing or causal-inference system.",
    "brief": "Local calculator, statistics, linear regression and bounded numeric/symbolic calculus.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["calculate", "statistics", "linear_fit", "integrate_numeric", "symbolic"]},
        "expression": {"type": "STRING", "description": "E.g. sin(pi/2), x**3-2*x; powers use **, trigonometry uses radians."},
        "bindings": {"type": "OBJECT", "properties": {v: {"type": "NUMBER"} for v in ("x", "y", "z", "t")}, "description": "Numeric x/y/z/t values for calculate."},
        "values": {"type": "ARRAY", "items": {"type": "NUMBER"}, "description": "1–10000 finite values; x observations for linear_fit."},
        "y_values": {"type": "ARRAY", "items": {"type": "NUMBER"}, "description": "Paired y observations for linear_fit."},
        "lower": {"type": "NUMBER"}, "upper": {"type": "NUMBER"},
        "intervals": {"type": "INTEGER", "description": "Even number 2–10000 for composite Simpson integration; default1000."},
        "operation": {"type": "STRING", "enum": ["differentiate", "integrate", "solve"]},
        "variable": {"type": "STRING", "enum": ["x", "y", "z", "t"]},
        "order": {"type": "INTEGER", "description": "Symbolic derivative order1–4; default1."},
    }, "required": ["action"]},
}


def _array(raw, name):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 10_000:
        raise ValueError(f"{name} must contain 1–10000 finite numbers.")
    return [finite_number(value, name) for value in raw]


def _stats(values):
    n = len(values)
    return {"count": n, "mean": statistics.fmean(values), "median": statistics.median(values),
            "minimum": min(values), "maximum": max(values), "sum": math.fsum(values),
            "population_stddev": statistics.pstdev(values),
            "sample_stddev": statistics.stdev(values) if n > 1 else None,
            "standard_error_of_mean": statistics.stdev(values) / math.sqrt(n) if n > 1 else None,
            "notes": "All supplied observations included. Sample SD uses n-1; population SD uses n. Standard error assumes independent observations. No confidence interval or distribution assumption was evaluated."}


def _linear_fit(x, y):
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Linear fit needs equally sized x and y arrays with at least two pairs.")
    slope, intercept = statistics.linear_regression(x, y)
    residuals = [yv - (slope * xv + intercept) for xv, yv in zip(x, y)]
    residual_sum_squares = math.fsum(v * v for v in residuals)
    constant_y = len(set(y)) == 1
    r = None if constant_y else statistics.correlation(x, y)
    return {"count": len(x), "slope": slope, "intercept": intercept,
            "pearson_r": r, "r_squared": None if r is None else r * r,
            "residual_sum_squares": residual_sum_squares,
            "residual_stddev": math.sqrt(residual_sum_squares / (len(x) - 2)) if len(x) > 2 else None,
            "notes": "Unweighted ordinary least squares with intercept. Correlation and R² are undefined for constant y. No causal claim, significance test, uncertainty interval, or residual assumption test is implied."}


def _numeric_integral(params):
    variable = params.get("variable", "x")
    if variable not in {"x", "y", "z", "t"}:
        raise ValueError("Choose x, y, z or t as the integration variable.")
    tree = expression_tree(params.get("expression"), {variable})
    lower, upper = finite_number(params.get("lower"), "lower"), finite_number(params.get("upper"), "upper")
    n = integer_arg(params.get("intervals"), "intervals", 1000, 2, 10_000)
    if n % 2:
        raise ValueError("Composite Simpson integration needs an even number of intervals.")
    h = (upper - lower) / n
    if lower != upper and h == 0:
        raise ValueError("Interval width underflows floating-point precision.")
    weighted = [evaluate(tree, {variable: lower}), evaluate(tree, {variable: upper})]
    weighted.extend((4 if i % 2 else 2) * evaluate(tree, {variable: lower + i * h}) for i in range(1, n))
    result = finite_number(math.fsum(weighted) * h / 3, "Integral result")
    return {"expression": params["expression"], "variable": variable, "lower": lower, "upper": upper,
            "intervals": n, "result": result, "method": "composite Simpson rule",
            "notes": "Approximation for smooth functions over a finite interval. No error bound or convergence check is provided; discontinuities, oscillation, and singularities can invalidate the estimate. Increase intervals and compare for convergence."}


def _symbolic(params):
    if getattr(sys, "frozen", False):
        raise ValueError("Symbolic mode requires running JARVIS from Python; the bundled executable cannot start this worker.")
    # Validate before starting the worker. The worker independently validates too.
    expression_tree(params.get("expression"), {params.get("variable", "x")})
    payload = {k: params[k] for k in ("expression", "operation", "variable", "order") if k in params}
    worker = Path(__file__).with_name("_scientific_worker.py")
    try:
        result = subprocess.run([sys.executable, str(worker)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=12, check=False,
                                shell=False, cwd=worker.parent)
    except subprocess.TimeoutExpired:
        raise ValueError("Symbolic calculation exceeded 12 seconds and its worker was stopped; simplify the expression.") from None
    if result.returncode != 0 or len(result.stdout) > 30_000:
        raise ValueError("Symbolic worker failed or returned an oversized result.")
    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ValueError("Symbolic worker returned an invalid result.") from None
    if not response.get("ok"):
        raise ValueError(response.get("error", "Symbolic calculation failed."))
    return response["result"]


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Provide an action and its calculation inputs.")
        action = parameters.get("action")
        if action == "calculate":
            payload = {"expression": parameters.get("expression"), "result": evaluate(
                expression_tree(parameters.get("expression")), parameters.get("bindings")),
                "notes": "Real floating-point arithmetic, radians, no physical unit checking."}
        elif action == "statistics":
            payload = _stats(_array(parameters.get("values"), "values"))
        elif action == "linear_fit":
            payload = _linear_fit(_array(parameters.get("values"), "values"), _array(parameters.get("y_values"), "y_values"))
        elif action == "integrate_numeric":
            payload = _numeric_integral(parameters)
        elif action == "symbolic":
            payload = _symbolic(parameters)
        else:
            raise ValueError("Choose calculate, statistics, linear_fit, integrate_numeric or symbolic.")
        body = json.dumps({"action": action, **payload}, ensure_ascii=False, allow_nan=False)
        return done("scientific_lab", operation=action, engine="local") + "\n" + untrusted("scientific_result", body)
    except (ValueError, TypeError, ArithmeticError, OSError, RecursionError) as exc:
        return failed("scientific_lab", str(exc)[:500])


TOOL["handler"] = run
