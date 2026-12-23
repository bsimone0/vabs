"""
fix133 (benchmark 2026-12-14 + ricerca 2026-12-15): V.A.B.S costava ~2× il tempo e +40% rispetto a Claude Code sui task
di codice. Cause corrette: (1) per ogni modifica di codice il triage chiamava Haiku (~5 s) anche se la scelta era già
«almeno sonnet» → ora regola fissa, zero chiamate; (2) «difficile» e «sicurezza» forzavano il ragionamento high → medium
(la revisione da attaccante indipendente dopo la modifica resta); (3) skill superpowers (~22 KB, TDD: test prima di tutto)
sostituite da 4 skill brevi adattate da caveman (Apache-2.0) che fanno scrivere il minimo; (4) CORE_PROMPT: deleghe solo
per letture grandi, test pertinenti, regola «pensa da attaccante» solo per codice di sicurezza. Niente rete.
Esecuzione:   python -m tests.test_fix133
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix72 import Cat  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, skills  # noqa: E402
from vabs.triage import Triage  # noqa: E402

PLUGIN = core.PLUGIN_DIR


def _haiku():
    calls: list[str] = []

    async def fake(system: str, user: str) -> dict:
        calls.append(user)
        return {"result": '{"chi":"haiku","ragionamento":"low","parole":[]}'}
    return fake, calls


def test_modifica_di_codice_senza_haiku():
    with env() as e:
        fake, calls = _haiku()
        t = Triage(e.data, runner=fake, catalog=Cat())
        d = run(t.decide("correggi il bug di arrotondamento in pricing.py e aggiungi un test"))
        assert (d.chi, d.effort) == ("sonnet", "medium") and "regole" in d.source and calls == [], (d, calls)
        # richiesta NON di codice e ambigua: Haiku resta
        run(t.decide("quale modulo del progetto dovrei rivedere prima?"))
        assert len(calls) == 1, calls


def test_sicurezza_e_difficile_a_medium_con_attaccante():
    with env() as e:
        t = Triage(e.data, runner=None, catalog=Cat())
        d = run(t.decide("sistema il controllo dei permessi in safety.py"))
        assert d.chi == "sonnet" and d.effort == "medium" and "attaccante" in d.source, d
        d = run(t.decide("fai un refactoring completo del modulo ordini mantenendo la compatibilità con l'import"))
        assert d.effort == "medium", d


def test_effort_difficile_medium_correzione_high():
    assert core.EFFORT_HARD == "medium" and core.EFFORT_FIX == "high"


def test_piano_di_lavoro_non_e_un_lavoro_programmato():
    from vabs.scheduler import is_schedule_request as f
    # benchmark T7: «Pianifica il lavoro, implementa…» andava ai gratuiti come lavoro a orario (181 s invece di ~60)
    assert not f("Crea shop/returns.py; per ogni motivo un totale. Pianifica il lavoro, implementa e aggiungi i test.")
    for s in ("programma un backup ogni notte alle 3", "pianifica un controllo della posta domani alle 8",
              "ogni lunedì mandami le notizie", "programma un riepilogo settimanale", "programma un backup ogni 2 ore"):
        assert f(s), s


def test_skill_caveman_con_licenza_e_nota_di_modifica():
    names = sorted(p.parent.name for p in PLUGIN.glob("skills/*/SKILL.md"))
    assert names == ["investigate-first", "lean-build", "surgical-patch", "verify-and-stop"], names
    lic = (PLUGIN / "LICENSE-caveman-Apache-2.0").read_text()
    assert "Apache License" in lic and "Version 2.0" in lic
    notice = (PLUGIN / "NOTICE-caveman").read_text()
    assert "Julius Brussee" in notice and "trademark" in notice and "c5fea1e" in notice
    for n in names:
        t = (PLUGIN / "skills" / n / "SKILL.md").read_text()
        assert "Adapted from caveman" in t and "MODIFIED by V.A.B.S" in t and "Apache-2.0" in t, n
        assert "Native Core" not in t and len(t) < 2000, n   # brevi: niente 9 KB a richiesta
    assert not (PLUGIN / "LICENSE-superpowers").exists()


def test_skill_scelte_sui_task_di_codice():
    with env() as e:
        idx = skills.SkillIndex([PLUGIN / "skills"], state=Path(e.data) / "s.json")
        assert idx.pick("correggi il bug: il coupon viene applicato due volte") == ["surgical-patch"]
        assert idx.pick("aggiungi una nuova funzionalità: export CSV con un comando") == ["lean-build"]


def test_core_prompt_meno_lavoro_inutile():
    p = core.CORE_PROMPT
    assert "SOLO SE la richiesta tocca CODICE DI SICUREZZA" in p and "pensa da attaccante" in p
    assert "file GRANDI (>400 righe)" in p and "una delega costa più di quanto risparmia" in p
    assert "test solo quelli pertinenti" in p and "scrivi un test per ciascuno" not in p
    # fix239: niente più «delega sempre» per le domande generali
    assert "DELEGA sempre" not in p and "delega SOLO letture grandi e compiti lunghi o ripetitivi" in p


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
