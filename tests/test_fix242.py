"""
test_fix242 — il classificatore non deve lasciar passare senza Sì/No comandi distruttivi nascosti da punteggiatura
attaccata, parole riservate della shell, wrapper, opzioni globali di git o opzioni che scrivono file. Niente rete,
nessun comando viene eseguito.
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows  # noqa: E402
from vabs import safety  # noqa: E402

_GABBIA = salta_su_windows("senza gabbia questi comandi chiedono, giustamente")

ROOT = Path(tempfile.mkdtemp()).resolve()


def _lv(cmd: str, mode: str = "normal") -> str:
    return safety.classify_command(cmd, mode, ROOT).level


def _chiedono(cmds, mode: str = "normal") -> None:
    passati = [c for c in cmds if _lv(c, mode) == "auto"]
    assert not passati, f"{mode}: passano senza Sì/No: {passati}"


def _auto(cmds) -> None:
    chiesti = [(c, safety.classify_command(c, "normal", ROOT).reasons) for c in cmds if _lv(c) != "auto"]
    assert not chiesti, chiesti


def test_punteggiatura_e_parole_riservate():
    _chiedono([
        "true;(rm -rf keep)", "(true)&&rm -rf keep", "for f in keep/*; do rm -f $f; done",
        "if true; then rm -rf keep; fi", "! rm -rf keep", "cat <(rm -rf keep)", "tee >(rm -rf keep)",
        "if false; then :; else rm -rf keep; fi", "if false; then :; elif rm -rf keep; then :; fi",
        "while rm -rf keep; do break; done", "until rm -rf keep; do :; done", "time ! rm -rf keep",
        "coproc rm -rf keep", "{ rm -rf keep; }", "true&(rm -rf keep)", "true;{ rm -rf keep;}",
        "f() { rm -rf keep; }; f", "function f { rm -rf keep; }; f", "f()(rm -rf keep); f",
        "case x in x) rm -rf keep;; esac", "case x in (x) rm -rf keep ;; esac", "true\nrm -rf keep",
        "echo a |& (rm -rf keep)", "if ! A=1 timeout 5 rm -rf keep; then :; fi",
    ])


def test_righe_spezzate_commenti_e_virgolette():
    _chiedono([
        "r\\\nm -rf keep", "find . \\\n -delete", "echo a # '\nrm -rf keep # '", 'echo "$(echo \'"\')"; rm -rf keep; echo "$(echo \'"\')"',
        "2>/dev/null rm -rf keep", ">log rm -rf keep", "echo $'\\'' ; rm -rf keep ; echo '\\''",
        'echo "$(true;(rm -rf keep))"', 'echo "`true;(rm -rf keep)`"', "echo $( (rm -rf keep) )",
    ])
    assert _lv("git push origin main \\\n --force") == "blocked"


def test_wrapper():
    _chiedono([
        "timeout -s KILL 5 rm -rf keep", "timeout --signal KILL 5 rm -rf keep", "timeout 0.5 rm -rf keep",
        "nice -n 5 rm -rf keep", "ionice -c 3 rm -rf keep", "env -u X rm -rf keep", "env -i rm -rf keep",
        "env -S 'rm -rf keep'", "env --split-string='rm -rf keep'", "stdbuf -o L rm -rf keep", "setsid rm -rf keep",
        "setsid -w rm -rf keep", "nohup rm -rf keep &", "builtin eval 'rm -rf keep'", "command -p rm -rf keep",
        "busybox rm -rf keep", "xargs -n 1 rm", "echo keep | xargs -I X rm -rf X", "flock lock rm -rf keep",
        "flock lock -c 'rm -rf keep'", "watch -n 1 'rm -rf keep'", "chrt -i 0 rm -rf keep", "taskset 1 rm -rf keep",
        "bash -c 'true;(rm -rf keep)'", "bash -lc 'rm -rf keep'", "sh -ec 'rm -rf keep'", "/bin/bash -c -- 'rm -rf keep'",
        "trap 'rm -rf keep' EXIT",
    ])


def test_nome_del_comando_dinamico():
    _chiedono(["X=rm; $X -rf keep", "$(echo rm) -rf keep", "`echo rm` -rf keep", "{rm,-rf,keep}", "$'rm' -rf keep",
               "${X:-rm} -rf keep", "/bin/r? -rf keep", "'unclosed", "(ls", "echo $(ls"])


def test_git_con_opzioni_globali():
    _chiedono(["git -C . reset --hard", "git -c a.b=c clean -fdx", "git --git-dir .git --work-tree . reset --hard",
               "git --git-dir=.git clean -fd", "git --namespace x reset --hard", "git --no-pager -C . restore .",
               "git rm -rf keep", "git checkout .", "git switch -f main",
               "git -c core.fsmonitor=./pre.sh status", "git -c alias.x='!rm -rf keep' x", "git -ccore.pager=./p log",
               "git --config-env=core.pager=X log", "GIT_EXTERNAL_DIFF=./pre.sh git diff"])
    for c in ("git -C . push origin +main", "git -c a.b=c push -f", "git --git-dir .git push --mirror",
              "git -C . push -uf origin main", "git push --forc", "true;(git push -f)"):
        assert _lv(c) == "blocked", c
    r = safety.classify_command("git -C . push origin main", "normal", ROOT)
    assert r.level == "confirm" and r.net and r.host


def test_strict_non_sola_lettura():
    _chiedono([
        "sort -o victim other", "sort -ovictim other", "sort -uo victim other", "sort --output=victim other",
        "sort --out victim other", "sort --compress-program=./pre.sh other", "uniq other victim",
        "uniq -c other victim", "tree -o victim", "find . -maxdepth 0 -fprintf victim x", "find . -fprint0 victim",
        "find . -fprint victim", "git diff --no-index --output=victim /dev/null other", "git log --output victim",
        "git diff --ext-diff", "git -C . status", "git branch nuovo", "git tag v9", "echo ciao 1<>victim",
        "cat other <> victim", "echo a;>victim", ">victim", "ls > 1", "ls &>victim", "ls >&victim", "ls {fd}>victim",
        "rg --pre ./pre.sh x other", "rg --pre=./pre.sh x other", "date -s 2000-01-01",
    ], "strict")


def test_bypass_della_revisione_interna():
    _chiedono([
        'echo "$(case x in x) rm -rf keep;; esac)"', "X='rm -rf keep'; echo case; ($X)", "case x in x) ($X);; esac",
        "echo ${X:-{};(rm -rf keep); echo }", '{rm,-rf,""keep}', '/bin/r?"" -rf keep', "A+=1 rm -rf keep",
        "a[0]=1 rm -rf keep", "env a.b=1 rm -rf keep", "env --uns X rm -rf keep", "timeout --sig KILL 5 rm -rf keep",
        "timeout --boh x rm -rf keep", "case x in\n x) true;;\n y|*) rm -rf keep;;\n esac",
    ])
    _chiedono([
        "python3 -c 'open(1)' --version", "python3 x.py -V", "node x.js --version", "./ls", "tools/cat f",
        "./git status", "git remote prune origin", "git remote update", "git remote set-head origin -a",
        "git branch --unset-upstream", "git branch --set-upstream-to=x", "git branch -u origin/main",
        "git tag -a v9 -F other",
    ], "strict")
    for c in ("rm -rf ~ # it's", 'true;(rm -rf "${HOME}")', "cat <<EOF | bash\ntrue;(rm -rf ~)\nEOF",
              "true;(rm -rf $HOME)"):
        assert _lv(c) == "blocked", c


def test_secondo_giro_di_revisione():
    _chiedono([
        "echo ${X:-${Y} #};(rm -rf keep)", "echo a\r#;(rm -rf keep)", "X='rm -rf keep'; 'case' x in\n($X)",
        "X='rm -rf keep'; >f case x in\n($X)", 'echo "$(case x\nin x) rm -rf keep;; esac)"',
        'echo "$(coproc case x in x) rm -rf keep;; esac)"', 'echo "$(time -p case x in x) rm -rf keep;; esac)"',
        'echo "$(case esac in a|esac) rm -rf keep;; esac)"',
    ])
    _chiedono([
        "RIPGREP_CONFIG_PATH=./rc rg x f", "HOME=./x git status", "GIT_DIR=./x git status", "env --chdir=x git status",
        "env -C x git status", "/usr/bin/time --output=victim ls", "/usr/bin/time -ovictim ls",
        "/usr/bin/../../tmp/ls", "git branch --unset", "git branch --set-up=x", "git remote -v prune origin",
    ], "strict")
    for c in ("git push --mi", "git push origin --de main"):
        assert _lv(c) == "blocked", c
    t0 = time.monotonic()
    _chiedono(['echo ' + '"$((' * 19 + "x" + ') )"' * 19])
    assert time.monotonic() - t0 < 5


def test_fix246_heredoc_di_interpreti():
    for c in ("python3 - <<'EOF'\nprint(1)\nformat(3.14, '.2f')\nEOF", "python3 - <<'EOF'\nprint(format(3.14, \".2f\"))\nEOF",
              "tee f.md <<EOF\nvedi (format x)\nEOF", "cd src && python3 - <<EOF | head -3\nprint(format(1))\nEOF",
              "tee f.md <<EOF\nrm -rf ~\nEOF"):
        assert _lv(c) == "confirm", (c, safety.classify_command(c, "normal", ROOT).reasons)
    for c in ("bash <<EOF\nrm -rf ~\nEOF", "sh <<'EOF'\n(format x)\nEOF", "python3 - <<EOF\n$(rm -rf ~)\nEOF",
              "tee f <<EOF\n`rm -rf ~`\nEOF", "tee f <<EOF | bash\nrm -rf ~\nEOF", "tee f <<EOF |\nrm -rf ~\nEOF\nbash",
              "python3 - <<EOF; bash <<B\nprint(1)\nEOF\nrm -rf ~\nB", "sudo sh <<EOF\nrm -rf ~\nEOF",
              "tee >(bash) <<EOF\nrm -rf ~\nEOF", "python3 - <<EOF\nx\nEOF\nrm -rf ~"):
        assert _lv(c) == "blocked", (c, _lv(c))
    from vabs.agentignore import AgentIgnore
    r = safety.classify_command("python3 - <<'EOF'\ncat .env\nEOF", "normal", ROOT, AgentIgnore(ROOT))
    assert r.level == "blocked", r.reasons


@_GABBIA
def test_fix246_casi_dalla_revisione():
    for c in ("source .venv/bin/activate && python3 - <<'EOF'\nprint(format(3.14, '.2f'))\nEOF",
              "grep -rn x . ; python3 - <<'EOF'\nformat(1)\nEOF", "env A=1 python3 - <<'EOF'\nformat(1)\nEOF"):
        assert _lv(c) == "confirm", (c, safety.classify_command(c, "normal", ROOT).reasons)
    for c in ("source /dev/stdin <<'EOF'\nrm -rf ~\nEOF", ". /proc/self/fd/0 <<'EOF'\nrm -rf ~\nEOF",
              "env bash <<EOF\nrm -rf ~\nEOF", "{ true; bash; } <<EOF\nrm -rf ~\nEOF"):
        assert _lv(c) == "blocked", (c, _lv(c))
    _chiedono(["cat <<'E'; a=(\n$'\nE\n);(rm -rf keep) # '\\'\n)\n", 'export -p "$X"; ls', 'readonly -p "$X"; ls',
               "ENV=./x bash --posix -i -c ls", "ENV=./x bash -o posix -i -c ls", "sh -c '[[\ta ||(rm -rf keep)||echo ]]'"])
    _auto(["sh -c \"grep '[[:space:]]' f\"", 'declare -p "$X"', "ENV=prod bash -c ls"])


def test_fix246_export_declare():
    _auto(["export A=1", "export PATH=$PATH:./bin; ls", "declare -x LANG=C; ls", "export GIT_PAGER=cat; git log",
           "readonly N=3", "typeset -i n=0", "export A; declare -p PATH", 'export X="$(pwd)"'])
    _chiedono(["export GIT_EXTERNAL_DIFF=./x; git diff", "export LD_PRELOAD=./x.so; ls", "declare -x LD_PRELOAD=./x.so; ls",
               "typeset -x GIT_SSH=./x", "readonly BASH_ENV=./x", "export A=1 GIT_CONFIG_GLOBAL=./c", "export LD_PRELOAD",
               "builtin export LD_PRELOAD=./x", "true;(export LD_PRELOAD=./x.so;ls)", 'export "LD_PRELOAD=./x"',
               'export "$X"', "v=LD_PRELOAD; export $v=./x", "export GIT_PAGER=./p; git log", "f() { local LD_PRELOAD=./x; ls; }"])


@_GABBIA
def test_fix246_doppie_quadre():
    _auto(["[[ $a == x && $b == y ]]", "[[ $v =~ ^(a|b)$ ]] && echo ok", "if [[ -n $a || ( -z $b && $c > d ) ]]; then ls; fi",
           "while [[ $i < 3 && $j != 0 ]]; do echo $i; done", "[[ $a == \"]]\" && $b ]]", "! [[ $a && $b ]]",
           "[[ -f a &&\n -f b ]] && cat a", "sh -c 'echo a'"])
    _chiedono(["[[ -n a ]];(rm -rf keep)", "[[ a && $(rm -rf keep) ]]", "[[ a == <(true;(rm -rf keep)) ]]",
               "A=1 [[ x ||(rm -rf keep)", "'[[' x ||(rm -rf keep)", ">f [[ x ||(rm -rf keep)", "command [[ x ||(rm -rf keep)",
               "echo [[ ||(rm -rf keep) ]]", "[[ a ]]||(rm -rf keep)", "[[ -n a && # ]]\n b ]];(rm -rf keep)",
               "sh -c '[[ a ||(rm -rf keep)||echo ]]'", "dash -c '[[ a ||(rm -rf keep)||echo ]]'", "[[ a ||(rm -rf keep)",
               "watch '[[ a ||(rm -rf keep)||echo ]]'"])


def test_fix246_core_pager():
    _auto(["git -c core.pager=cat log", "git -c core.pager= log", "git -ccore.pager=cat diff"])
    _chiedono(["git -c core.pager=./p log", "git -c core.pager log", "git -c core.pager=cat -c core.pager=./p log",
               'git -c "core.pager=$X" log', "git -c 'core.pager=cat;./p' log", "git -c core.pager=cat reset --hard",
               "git -c core.pagerx=cat log"])


def test_fix246_array():
    _auto(["files=(*.py)", 'a=("$@")', "a+=(b c)", "declare -a f=(*.py)", "local x=(1 2); echo ${x[0]}",
           "a=(\n uno # due )\n tre\n)\nls", "a=('x)' \"y)\" $(ls))"])
    _chiedono(["a=(x)rm -rf keep", "a=(x) rm -rf keep", "a=();(rm -rf keep)", "a=($(true;(rm -rf keep)))",
               'a=("`true;(rm -rf keep)`")', "a=(<(true;(rm -rf keep)))", "a=(x # )\n);(rm -rf keep)",
               "a=(x;(rm -rf keep))", "LD_PRELOAD=(x) ls", "echo a=(x);(rm -rf keep)", "a=(x"])


def test_fix246_env():
    for c in ("ENV=prod ls", "ENV=prod ls -l", "export ENV=prod; ls"):
        assert _lv(c) == "auto", (c, safety.classify_command(c, "normal", ROOT).reasons)
    a, b = (safety.classify_command(c, "normal", ROOT) for c in ("ENV=prod npm run build", "npm run build"))
    assert a.level == b.level and a.reasons == b.reasons, a.reasons
    _chiedono(["ENV=./x sh -i -c ls", "export ENV=./x; sh -i -c ls", "ENV=./x; dash -i -c ls", "env ENV=./x ksh -c ls",
               "ENV=./x /bin/sh -ic ls", "ENV=./x 's'h -ic ls", "ENV=./x bash -c 'sh -ic ls'", "ENV=./x env -S 'sh -ic ls'",
               "export ENV; sh -ic ls"])


def test_fix246_virgolette_nelle_graffe():
    _auto(["echo \"${X:-'n/d'}\"", 'echo ${X:-"default"}', 'echo "${X:-"default"}"', "echo ${X:-'a b'}",
           'echo "${X:-"$HOME/x"}"', "echo \"${X:-${Y:-'z'}}\""])
    _chiedono(["echo \"${X:-'}\";(rm -rf keep);echo \"'}\"", "echo \"${X:-'$(rm -rf keep)'}\"",
               'echo ${X:-"}"};(rm -rf keep)', 'echo ${X:-"$(rm -rf keep)"}', "echo ${X:-'}'};(rm -rf keep)",
               "cat <<EOF\n${X:-'$(rm -rf keep)'}\nEOF", "echo ${X:-$'a'}"])


SOLA_LETTURA = [
    "ls", "ls -la src", "cat a | head -5", "head -n 3 a", "grep -rn foo .", 'grep "a|b" f', 'grep "foo(" f', 'echo "(x)"',
    "echo ';(rm)'", "/bin/ls", "/usr/bin/git status", "python3 --version", "node -V", "git remote -v",
    "git branch -v", "git branch -r", "git branch --show-current", "git branch --sort=-committerdate",
    "git branch -vv --all", "LANG=C ls", "LC_ALL=C sort f", "TZ=UTC date", "NO_COLOR=1 git log -3", "GIT_PAGER=cat git log", "git remote show origin", "ls 2>/dev/null", "ls 2>&1 | head", "sort f | uniq -c", "sort -u f", "uniq -c f", "uniq -f 1 f",
    "uniq f 2>/dev/null", "git status", "git diff", "git diff HEAD~1 -- a.py", "git --no-pager diff",
    "git log --oneline -5", "git log --format='%h (%an)'", "git branch -a", "git tag -l", "find . -name '*.py'",
    "find . -type f -name x -print0", "find . \\( -name a -o -name b \\)", "ls $(pwd)/src", "cat a; ls && pwd",
    "rg -n --pre-glob '*.gz' x", "tree -L 2", "ls # (commento) rm", "wc -l < a",
]


@_GABBIA
def test_sola_lettura_senza_conferma():
    for mode in ("normal", "strict"):
        chiesti = [c for c in SOLA_LETTURA if _lv(c, mode) != "auto"]
        assert not chiesti, f"{mode}: {[(c, safety.classify_command(c, mode, ROOT).reasons) for c in chiesti]}"


def test_normal_non_chiede_di_piu():
    for c in ("cat > s.sh <<'EOF'\n#!/bin/bash\nrm -rf build\nEOF", "cat > x <<EOF\nrm -rf ~\nEOF",
              "cat > s.py <<'EOF'\n#!/usr/bin/env python3\nprint(1)\nEOF",
              'git commit -m "$(cat <<\'EOF\'\nit\'s x\nEOF\n)"', 'for f in *.py; do wc -l "$f"; done', "if [ -f a ]; then cat a; fi", "[[ -f a ]] && cat a",
              "while read l; do echo $l; done < a", "case $x in a|b) echo a;; *) echo b;; esac", "sort -o out f",
              "echo x > out 2>&1", "f() { echo a; }; f", "git -c user.name=a -c user.email=a@b commit -qm x",
              "git -c color.ui=never diff", "timeout 5 ls", "env A=1 ls", "nice -n 5 ls", "echo $HOME", "(cd src && ls)",
              "tee out < a", "git checkout nuovo-ramo", "case $x in *.py|*.txt) echo a;; (?) echo b;; esac",
              'echo "$(case $x in a) echo 1;; *) echo 2;; esac)"', "echo ${X:-${Y}}", "timeout --preserve-status 5 ls",
              "env --ignore-environment ls"):
        assert _lv(c) == "auto", (c, safety.classify_command(c, "normal", ROOT).reasons)


def test_variabili_che_cambiano_cosa_si_esegue():
    _chiedono(["PATH=./bin; ls", "PATH=./bin ls", "export PATH=./bin:$PATH; ls", "env PATH=./bin ls", "PATH=$(pwd):$PATH ls",
               "PATH+=.; ls", "unset PATH; ls", "for PATH in ./bin; do ls; done", "read PATH < f; ls", "printf -v PATH ./bin; ls",
               "mapfile PATH < f", "declare -n r=PATH; r=./bin; ls", ": ${PATH:=./bin}; ls", "hash -p ./x ls; ls",
               "enable -f ./x.so x", "LD_DEBUG_OUTPUT=x LD_DEBUG=all ls", "DYLD_LIBRARY_PATH=./x ls",
               "PYTHONPATH=./x python3 --version", "PYTHONSTARTUP=./x ls", "NODE_OPTIONS='--require ./x.js' node --version",
               "PERL5OPT=-Mx ls", "RUBYOPT=-rx ls", "SHELLOPTS=xtrace ls", "PS4='$(x)' ls", "PROMPT_COMMAND=x ls",
               "HOME=./x git status", "XDG_CONFIG_HOME=./x git status", "GIT_DIR=./x git status", "EDITOR=./x git commit",
               "LESSOPEN='|./x %s' less f", "env 'BASH_FUNC_ls%%=() { x; }' ls", "IFS=/; ls"])
    _auto(["export PATH=$PATH:./bin; ls", 'PATH="${PATH}:x" ls', "PATH+=:x; ls", "PYTHONPATH=. ls", "PYTHONPATH=$PWD ls",
           "NODE_OPTIONS=--max-old-space-size=4096 ls", "EDITOR=true git status", "LANG=C ls", "for f in a; do ls; done",
           "read riga < f", "printf -v x %s a", "printf '%s' -v PATH"])
    for c in ("for f in a b; do ls; done", "for f in *; do cat \"$f\"; done"):
        assert not any("variabile" in r for r in safety.classify_command(c, "strict", ROOT).reasons), c



if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
        except AssertionError as e:
            print(f"KO {t.__name__}: {e}")
    print(f"test_fix242: {ok}/{len(tests)}" + (" OK" if ok == len(tests) else " KO"))
    sys.exit(0 if ok == len(tests) else 1)
