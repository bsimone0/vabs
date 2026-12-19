"""
test_fix60 — heredoc (cat > f.js <<'EOF' … EOF): il CORPO è dato da scrivere nel file, non codice da analizzare.
Prima: un apostrofo nel corpo dava «comando non analizzabile» e «//» o «</title>» diventavano percorsi fuori
dalla cartella → Sì/No inutili. Ora il corpo è tolto dall'analisi; redirect e comandi fuori restano controllati;
nei heredoc NON quotati le sostituzioni $(…) / `…` del corpo (che la shell esegue) sono analizzate.
Niente rete.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.heredoc import split_heredocs  # noqa: E402
from vabs.safety import classify_command  # noqa: E402


def _guard() -> tuple[AgentIgnore, Path]:
    root = Path(tempfile.mkdtemp(prefix="fix60-"))
    return AgentIgnore(root), root


BODY = "<html><title>Ciao</title>\n<p>Non è l'unico caso, vedi // qui</p>\n</html>\n"


def test_apostrofo_nel_corpo_non_chiede_si_no():
    g, root = _guard()
    cmd = "cat > index.html <<'EOF'\n" + BODY + "EOF"
    r = classify_command(cmd, "normal", root, g)
    assert r.level == "auto", (r.level, r.reasons)


def test_slash_e_tag_nel_corpo_non_sono_percorsi_fuori():
    g, root = _guard()
    cmd = "cat > app.js <<EOF\nconst u = '//cdn.example.com/x';\nconst t = '</title>';\nEOF"
    assert g.outside_paths(cmd, root) == []
    r = classify_command(cmd, "normal", root, g)
    assert r.level == "auto", (r.level, r.reasons)


def test_redirect_fuori_resta_controllato():
    g, root = _guard()
    cmd = "cat > /etc/x <<EOF\nciao\nEOF"
    r = classify_command(cmd, "normal", root, g)
    assert r.level == "confirm", (r.level, r.reasons)


def test_comando_dopo_heredoc_resta_controllato():
    g, root = _guard()
    cmd = "cat > a.txt <<'EOF'\nciao\nEOF\nrm -rf " + str(root / "x")
    r = classify_command(cmd, "normal", root, g)
    assert r.level == "confirm", (r.level, r.reasons)


def test_heredoc_non_quotato_sostituzione_analizzata():
    g, root = _guard()
    cmd = "cat > a.txt <<EOF\nDATA: $(rm -rf /home/x)\nEOF"
    r = classify_command(cmd, "normal", root, g)
    assert r.level != "auto", (r.level, r.reasons)


def test_heredoc_quotato_sostituzione_non_eseguita():
    g, root = _guard()
    cmd = "cat > a.txt <<'EOF'\nDATA: $(rm -rf /home/x)\nEOF"
    r = classify_command(cmd, "normal", root, g)
    assert r.level == "auto", (r.level, r.reasons)


def test_here_string_non_e_heredoc():
    head, subs = split_heredocs("grep x <<< 'ciao'")
    assert head == "grep x <<< 'ciao'" and subs == []


def test_heredoc_tab_dash():
    head, subs = split_heredocs("cat <<-EOF\n\tciao\n\tEOF\necho fine")
    assert head == "cat <<-EOF\necho fine", head


def test_senza_heredoc_invariato():
    head, subs = split_heredocs("ls -la && wc -l file.txt")
    assert head == "ls -la && wc -l file.txt" and subs == []


# fix60b — trovati da Claude in revisione: aggiramenti del primo fix e buco preesistente coi commenti
def test_operatore_tra_virgolette_non_apre_heredoc():
    r = classify_command('echo "a<<EOF"\nrm -rf ~\nEOF', "normal", ".")
    assert r.level == "blocked", r.reasons


def test_operatore_nel_commento_non_apre_heredoc():
    r = classify_command("ls # <<EOF\nrm -rf ~\nEOF", "normal", ".")
    assert r.level == "blocked", r.reasons


def test_commento_non_nasconde_le_righe_dopo():
    r = classify_command("ls # nota\nrm -rf ~", "normal", ".")
    assert r.level == "blocked", r.reasons
    g, root = _guard()
    assert g.outside_paths("ls # nota\ncat /etc/hostname", root)


def test_shell_che_legge_heredoc_resta_analizzata():
    r = classify_command("bash <<'EOF'\nrm -rf ~\nEOF", "normal", ".")
    assert r.level == "blocked", r.reasons


def test_interprete_che_legge_heredoc_chiede_conferma():
    for c in ("python3 <<'EOF'\nimport os\nEOF", "ssh host <<EOF\nls\nEOF"):
        r = classify_command(c, "normal", ".")
        assert r.level in ("confirm", "blocked"), (c, r.reasons)


def test_commento_dentro_virgolette_resta_testo():
    r = classify_command('git commit -m "fix # 3"', "normal", ".")
    assert r.level == "auto", r.reasons


if __name__ == "__main__":
    fails = 0
    tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn()
                print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("KO", name, repr(e))
    print(f"test_fix60: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
