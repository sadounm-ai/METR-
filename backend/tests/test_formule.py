import pytest

from app.rules_engine.formule import ErreurFormule, evaluer, variables_utilisees


def test_operations_simples():
    assert evaluer("perimetre * hsp", {"perimetre": 14.0, "hsp": 2.5}) == pytest.approx(35.0)
    assert evaluer("(a + b) / 2 - 1", {"a": 3, "b": 5}) == pytest.approx(3.0)
    assert evaluer("-a + 2 ** 2", {"a": 1}) == pytest.approx(3.0)
    assert evaluer("max(a, b) + min(a, b)", {"a": 1, "b": 2}) == pytest.approx(3.0)


@pytest.mark.parametrize("formule", [
    "__import__('os')", "a.b", "a[0]", "open('x')", "lambda: 1", "a if b else c", "'texte'",
])
def test_formules_interdites(formule):
    with pytest.raises(ErreurFormule):
        evaluer(formule, {"a": 1, "b": 1, "c": 1})


def test_variable_inconnue():
    with pytest.raises(ErreurFormule, match="hsp"):
        evaluer("perimetre * hsp", {"perimetre": 14.0})


def test_variables_utilisees():
    assert variables_utilisees("perimetre * hsp + max(surface, 1)") == {"perimetre", "hsp", "surface"}
