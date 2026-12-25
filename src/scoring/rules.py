import ast
import operator as op
import yaml
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

# Safe-eval: only allow a handful of operators and builtins.
_OPS = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.Mod: op.mod, ast.Eq: op.eq, ast.NotEq: op.ne, ast.Lt: op.lt,
    ast.LtE: op.le, ast.Gt: op.gt, ast.GtE: op.ge, ast.And: lambda a, b: a and b,
    ast.Or: lambda a, b: a or b, ast.Not: op.not_, ast.USub: op.neg,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
    ast.Is: op.is_, ast.IsNot: op.is_not,
}
_BUILTINS = {"any": any, "all": all, "len": len, "min": min, "max": max, "sum": sum}
_ALLOWED_NODES = {
    ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store, ast.BoolOp, ast.UnaryOp,
    ast.BinOp, ast.Compare, ast.List, ast.Tuple, ast.Set, ast.Subscript, ast.GeneratorExp,
    ast.comprehension, ast.Call, *_OPS,
}


@lru_cache(maxsize=256)
def _parse_rule(expr: str) -> ast.Expression:
    """Check every branch before scoring, even if the first lead would skip it."""
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED_NODES:
            raise ValueError(f"unsupported node {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _BUILTINS:
                raise ValueError("only named rule helpers can be called")
            if node.keywords:
                raise ValueError("rule helpers take positional arguments only")
        if isinstance(node, ast.GeneratorExp):
            gen = node.generators[0]
            if len(node.generators) != 1 or not isinstance(gen.target, ast.Name) or gen.is_async:
                raise ValueError("only single-variable comprehensions are supported")
    return tree


def safe_eval(expr: str, lead: dict) -> Any:
    """Evaluate a rule expression with no attribute access and a fixed builtin set."""
    tree = _parse_rule(expr)

    def walk(n, env):
        if isinstance(n, ast.Expression):
            return walk(n.body, env)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            if n.id in _BUILTINS:
                return _BUILTINS[n.id]
            return lead.get(n.id)
        if isinstance(n, ast.BoolOp):
            for child in n.values:
                result = walk(child, env)
                if isinstance(n.op, ast.Or) and result:
                    return result
                if isinstance(n.op, ast.And) and not result:
                    return result
            return result
        if isinstance(n, ast.UnaryOp):
            return _OPS[type(n.op)](walk(n.operand, env))
        if isinstance(n, ast.BinOp):
            return _OPS[type(n.op)](walk(n.left, env), walk(n.right, env))
        if isinstance(n, ast.Compare):
            left = walk(n.left, env)
            for opn, right_node in zip(n.ops, n.comparators):
                right = walk(right_node, env)
                if not _OPS[type(opn)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.List):
            return [walk(e, env) for e in n.elts]
        if isinstance(n, ast.Tuple):
            return tuple(walk(e, env) for e in n.elts)
        if isinstance(n, ast.Set):
            return {walk(e, env) for e in n.elts}
        if isinstance(n, ast.Subscript):
            return walk(n.value, env)[walk(n.slice, env)]
        if isinstance(n, ast.GeneratorExp):
            gen = n.generators[0]
            items = walk(gen.iter, env)

            def results():
                for item in items:
                    scope = {**env, gen.target.id: item}
                    if all(walk(cond, scope) for cond in gen.ifs):
                        yield walk(n.elt, scope)

            return results()
        if isinstance(n, ast.Call):
            f = _BUILTINS[n.func.id]
            args = [walk(a, env) for a in n.args]
            return f(*args)
        raise ValueError(f"unsupported node {type(n).__name__}")

    return walk(tree, {})


@dataclass
class Signal:
    name: str
    weight: int
    source: str  # 'rule' | 'llm'
    reason: str


@dataclass
class RuleSet:
    rules: list[dict]
    llm_enabled: bool
    llm_fit_weight: int
    llm_intent_weight: int
    tiers: dict[str, int]


def load_rules(path: str | Path) -> RuleSet:
    raw = yaml.safe_load(Path(path).read_text())
    llm = raw.get("llm", {})
    rules = raw.get("rules", [])
    for rule in rules:
        try:
            _parse_rule(rule["when"])
        except (KeyError, SyntaxError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid condition for rule {rule['name']!r}: {exc}") from exc
    return RuleSet(
        rules=rules,
        llm_enabled=bool(llm.get("enabled", False)),
        llm_fit_weight=int(llm.get("fit_weight", 0)),
        llm_intent_weight=int(llm.get("intent_weight", 0)),
        tiers=raw.get("tiers", {"A": 70, "B": 50, "C": 30}),
    )


def apply_rules(lead: dict, ruleset: RuleSet) -> list[Signal]:
    out: list[Signal] = []
    title = lead.get("title")
    if title is not None and not isinstance(title, str):
        raise ValueError("Expected a string or null for title")
    fields = {**lead, "title_lower": (title or "").casefold()}
    for r in ruleset.rules:
        try:
            fired = bool(safe_eval(r["when"], fields))
        except (ArithmeticError, LookupError, TypeError, ValueError) as exc:
            raise ValueError(f"Failed to evaluate rule {r['name']!r}: {exc}") from exc
        if fired:
            try:
                reason = r["reason"].format(**fields)
            except Exception:
                reason = r["reason"]
            out.append(Signal(name=r["name"], weight=int(r["weight"]), source="rule", reason=reason))
    return out
