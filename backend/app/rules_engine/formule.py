"""Évaluateur de formules métier sûr (pas d'eval Python) : arithmétique + min/max/abs/round."""
from __future__ import annotations

import ast
import operator
from collections.abc import Mapping

_OPS_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.Pow: operator.pow}
_OPS_UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_FONCTIONS = {"min": min, "max": max, "abs": abs, "round": round}


class ErreurFormule(ValueError):
    pass


def _analyser(formule: str) -> ast.Expression:
    try:
        arbre = ast.parse(formule, mode="eval")
    except SyntaxError as exc:
        raise ErreurFormule(f"Formule invalide « {formule} » : {exc.msg}") from exc
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Load,
                              *_OPS_BIN, *_OPS_UN)):
            continue
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, (int, float)) \
                and not isinstance(noeud.value, bool):
            continue
        if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) \
                and noeud.func.id in _FONCTIONS and not noeud.keywords:
            continue
        raise ErreurFormule(f"Élément non autorisé dans la formule « {formule} » : {type(noeud).__name__}")
    return arbre


def variables_utilisees(formule: str) -> set[str]:
    arbre = _analyser(formule)
    fonctions = {n.func.id for n in ast.walk(arbre) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(arbre) if isinstance(n, ast.Name)} - fonctions


def evaluer(formule: str, variables: Mapping[str, float]) -> float:
    arbre = _analyser(formule)

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in variables or variables[n.id] is None:
                raise ErreurFormule(f"Variable inconnue ou absente : {n.id}")
            return float(variables[n.id])
        if isinstance(n, ast.BinOp):
            return _OPS_BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            return _OPS_UN[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call):
            return float(_FONCTIONS[n.func.id](*[ev(a) for a in n.args]))
        raise ErreurFormule(f"Élément non autorisé : {type(n).__name__}")  # pragma: no cover

    return ev(arbre)
