"""
vabs/shellscan.py — lettura del comando bash attenta a virgolette, punteggiatura attaccata, sostituzioni e heredoc.

scan(cmd) -> (segmenti, rotto): ogni segmento è un comando semplice (parole + redirezioni), anche quelli dentro
, $, `…`, < e dentro le virgolette doppie. «rotto» = virgolette/parentesi non riconosciute (→ Sì/No).
Non è un parser completo di bash: safety.py lo somma alla sua prima analisi, quindi può solo alzare il livello.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from vabs.heredoc import _read_by_shell

__all__ = ["Word", "Segment", "scan"]

_OPS = (";;&", "&>>", "<<<", "<<-", ";;", ";&", "&&", "||", "|&", "&>", "<<", "<>", ">>", ">|", ">&", "<&", "<(", ">(",
        ";", "&", "|", "(", ")", "<", ">", "\n")
_REDIRS = {"&>>", "<<<", "<<-", "&>", "<<", "<>", ">>", ">|", ">&", "<&", "<", ">"}
_MAX_DEPTH = 8
_DECLARE = {"declare", "typeset", "local", "export", "readonly"}
_PARAM_WORD = re.compile(r"\$\{!?(?:\w+|[@*#?$!-])(?:\[[^\]{}'\"]*\])?:?[-+=?]")
_LEAD = {"!", "then", "do", "else", "elif", "if", "while", "until", "{", "time"}   # parole prima di un «case»


class Word(str):
    """Parola già senza virgolette. dyn = il testo vero si saprà solo a comando lanciato."""
    dyn = False


@dataclass
class Segment:
    prev: str | None = None
    words: list[Word] = field(default_factory=list)
    redirs: list[tuple[str, Word]] = field(default_factory=list)
    pattern: bool = False   # modello di un «case» («*)», «a|b)»): non è il nome di un comando


class _Broken(Exception):
    pass


class _Scanner:
    def __init__(self) -> None:
        self.segments: list[Segment] = []
        self.broken = False

    def code(self, s: str, i: int = 0, closing: bool = False, depth: int = 0) -> int:
        """Legge comandi da s[i:]; con closing si ferma alla «)» che chiude una sostituzione. Ritorna l'indice dopo."""
        if depth > _MAX_DEPTH:
            raise _Broken
        seg = Segment()
        buf: list[str] | None = None
        dyn = quoted = False
        redir = ""
        parens = 0
        cases: list[bool] = []   # un elemento per «case» aperto; True = si aspetta un modello
        plain: list[bool] = []   # parole del segmento: scritte senza virgolette?
        special: set[str] = set()   # caratteri jolly/graffe NON quotati della parola in corso
        heredocs: list[tuple[str, bool, bool]] = []   # delimitatore, <<-, quotato
        line_start = i

        def add(text: str) -> None:
            nonlocal buf
            if buf is None:
                buf = []
            buf.append(text)

        def end_word() -> None:
            nonlocal buf, dyn, quoted, redir
            if buf is None:
                return
            word = Word("".join(buf))
            braces = "{" in special and "}" in word and ("," in word or ".." in word)
            word.dyn = dyn or braces or bool({"*", "?"} & special) or ("[" in special and "]" in word)
            if redir in ("<<", "<<-"):
                heredocs.append((str(word), redir == "<<-", quoted))
            if redir:
                seg.redirs.append((redir, word))
                redir = ""
            else:
                seg.words.append(word)
                plain.append(not quoted)
            keyword = not quoted and not redir
            buf, dyn, quoted = None, False, False
            special.clear()
            if (keyword and word == "in" and len(seg.words) >= 3 and seg.words[-3] == "case" and not seg.redirs
                    and all(plain[:-2]) and all(w in _LEAD for w in seg.words[:-3])):
                end_segment(";")
                cases.append(True)
            elif keyword and word == "esac" and cases and len(seg.words) == 1 and seg.prev != "|":
                cases.pop()

        def end_segment(op: str) -> None:
            nonlocal seg
            end_word()
            empty = not seg.words and not seg.redirs
            # «case» come comando che non ha aperto lo stato (a capo, coproc, time -p…): le «)» non sono affidabili
            head = next((k for k, w in enumerate(seg.words)
                         if w not in _LEAD and w not in ("coproc", "-p")), None)
            if head is not None and seg.words[head] == "case" and plain[head] and seg.words[-1] != "in":
                raise _Broken
            plain.clear()
            if not empty:
                self.segments.append(seg)
            # «a | (sh)» e «a |<a capo> sh»: il comando dopo riceve ancora la pipe
            keep = empty and seg.prev in ("|", "|&") and op in ("(", "\n")
            seg = Segment(prev=seg.prev if keep else op)

        n = len(s)
        while i < n:
            c = s[i]
            if c == "\\":
                if s[i + 1:i + 2] != "\n":   # «\» + a capo = la riga continua
                    add(s[i + 1:i + 2])
                    quoted = True
                i += 2
            elif c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise _Broken
                add(s[i + 1:j])
                quoted = True
                i = j + 1
            elif c == '"':
                add("")
                quoted = True
                i, dynamic = self.double(s, i + 1, buf, depth)
                dyn = dyn or dynamic
            elif s.startswith("$'", i):
                j = i + 2
                while j < n and s[j] != "'":
                    j += 2 if s[j] == "\\" else 1
                if j >= n:
                    raise _Broken
                add(s[i + 2:j])
                dyn = quoted = True
                i = j + 1
            elif c == "$" or c == "`":
                dyn = True
                start, i = i, self.dollar(s, i, depth)
                add(s[start:i])   # il testo resta: «${HOME}» deve essere riconosciuto
            elif c == "#" and buf is None:
                j = s.find("\n", i)
                i = n if j < 0 else j
            elif c in " \t":
                end_word()
                i += 1
            elif (buf is None and not redir and s.startswith("[[", i) and s[i + 2:i + 3] in (" ", "\t", "\n")
                    and not seg.redirs and not (cases and cases[-1]) and all(plain) and all(w in _LEAD for w in seg.words)
                    and (j := self.conditional(s, i + 2, depth)) and not (heredocs and "\n" in s[i:j])):
                seg.words += [Word("[["), Word("]]")]   # dentro, «&& || < > |» non separano comandi
                plain += [True, True]
                i = j
            elif buf is None and not redir and s.startswith("((", i) and (j := self.arithmetic(s, i + 2, depth)):
                add("((")
                i = j
            else:
                op = next((o for o in _OPS if s.startswith(o, i)), "")
                if not op:
                    if c in "*?[{":
                        special.add(c)
                    add(c)
                    i += 1
                    continue
                i += len(op)
                if op in ("<(", ">("):
                    end_word()
                    add("$")
                    dyn = True
                    i = self.code(s, i, True, depth + 1)
                elif op in _REDIRS:
                    text = "".join(buf or [])
                    if buf is not None and not quoted and (text.isdigit() or (text[:1] == "{" and text[-1:] == "}")):
                        buf = None   # descrittore («2>», «{fd}>»)
                    end_word()
                    redir = op
                elif (op == "(" and buf is not None and not quoted and not redir
                        and re.fullmatch(r"[A-Za-z_]\w*\+?=", "".join(buf)) and all(plain)
                        and (all(w in _LEAD or re.match(r"[A-Za-z_]\w*(\[[^\]]*\])?\+?=", w) for w in seg.words)
                             or next((w for w in seg.words if w not in _LEAD), "") in _DECLARE)):
                    j = self.array(s, i, depth)   # «a=(…)» sono dati; la parola finisce con «)»
                    if heredocs and "\n" in s[i:j]:   # bash può leggere il corpo dell'heredoc già qui dentro
                        raise _Broken
                    i = j
                    add("()")
                    end_word()
                elif op == "(":
                    end_word()
                    if cases and cases[-1]:
                        continue   # «(modello)»
                    parens += 1
                    end_segment(op)
                elif op == ")":
                    end_word()
                    if cases and cases[-1]:   # chiude il modello di un «case», mai la sostituzione
                        if len(seg.words) > 1:
                            raise _Broken
                        seg.pattern = True
                        end_segment(";")
                        cases[-1] = False
                        continue
                    if closing and not parens:
                        end_segment(op)
                        return i
                    parens = max(0, parens - 1)
                    end_segment(op)
                else:
                    end_word()
                    if cases and cases[-1] and op not in ("|", "\n"):
                        raise _Broken
                    if cases and cases[-1] and op == "|":
                        seg.pattern = True
                    end_segment(op)
                    if cases and op in (";;", ";&", ";;&"):
                        cases[-1] = True
                    if op == "\n":
                        run = bool(heredocs) and _read_by_shell(s[line_start:i - 1])   # «cat <<EOF | bash»
                        while heredocs:
                            i = self.body(s, i, heredocs.pop(0), run, depth)
                        line_start = i
        end_segment("")
        if closing or parens:
            raise _Broken
        return n

    def data(self, s: str, i: int, depth: int) -> int:
        """dentro «a=(…)» e «[[ … ]]»: salta virgolette ed escape e analizza le sostituzioni. 0 = niente di tutto ciò."""
        c = s[i]
        if c == "\\":
            return i + 2
        if s.startswith("$'", i):
            j = i + 2
            while j < len(s) and s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            if j >= len(s):
                raise _Broken
            return j + 1
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise _Broken
            return j + 1
        if c == '"':
            return self.double(s, i + 1, [], depth)[0]
        if c in "$`":
            return self.dollar(s, i, depth)
        if s.startswith(("<(", ">("), i):
            return self.code(s, i + 2, True, depth + 1)
        return 0

    def array(self, s: str, i: int, depth: int) -> int:
        start = True   # inizio di parola: lì «#» è un commento
        while i < len(s):
            c = s[i]
            if c == ")":
                return i + 1
            if c in " \t\n":
                start, i = True, i + 1
            elif c == "#" and start:
                j = s.find("\n", i)
                i = len(s) if j < 0 else j
            elif j := self.data(s, i, depth):
                start, i = False, j
            elif c in ";&|<>(":
                raise _Broken
            else:
                start, i = False, i + 1
        raise _Broken

    def conditional(self, s: str, i: int, depth: int) -> int:
        """«[[ … ]]»: indice dopo «]]». 0 = forma insolita: si legge come un comando qualsiasi (più prudente)."""
        start = True
        while i < len(s):
            c = s[i]
            if c in " \t\n":
                start, i = True, i + 1
                continue
            if start and c == "#":
                return 0
            if start and s.startswith("]]", i) and s[i + 2:i + 3] in ("", " ", "\t", "\n", ";", "&", "|", "(", ")", "<", ">"):
                return i + 2
            if j := self.data(s, i, depth):
                start, i = False, j
            elif s.startswith(("&&", "||"), i):
                start, i = True, i + 2
            elif c in ";&":
                return 0
            else:
                start, i = c in "()<>|", i + 1
        return 0

    def double(self, s: str, i: int, buf: list[str], depth: int) -> tuple[int, bool]:
        dyn = False
        while i < len(s):
            c = s[i]
            if c == '"':
                return i + 1, dyn
            if c == "\\" and s[i + 1:i + 2] in ("$", "`", '"', "\\", "\n"):
                if s[i + 1] != "\n":
                    buf.append(s[i + 1])
                i += 2
            elif c in "$`":
                dyn = True
                start, i = i, self.dollar(s, i, depth, True)
                buf.append(s[start:i])
            else:
                buf.append(c)
                i += 1
        raise _Broken

    def dollar(self, s: str, i: int, depth: int, quoted: bool = False) -> int:
        """s[i] è «$» o «`»: analizza i comandi della sostituzione e ritorna l'indice dopo."""
        if depth > _MAX_DEPTH:
            raise _Broken
        if s[i] == "`":
            j = i + 1
            while j < len(s) and s[j] != "`":
                j += 2 if s[j] == "\\" else 1
            if j >= len(s):
                raise _Broken
            inner = s[i + 1:j].replace("\\`", "`").replace("\\$", "$").replace("\\\\", "\\")
            self.code(inner, 0, False, depth + 1)
            return j + 1
        if s.startswith("$((", i) and (j := self.arithmetic(s, i + 3, depth)):
            return j
        if s.startswith("$(", i):
            return self.code(s, i + 2, True, depth + 1)
        if s.startswith("${", i):
            j = i + 2
            word_op = _PARAM_WORD.match(s, i)   # «${X:-…}» e simili: tra doppie virgolette «'» è un carattere qualsiasi
            while j < len(s):
                if s[j] == "\\":
                    j += 2
                    continue
                if s[j] == "`" or s.startswith(("$(", "${"), j):
                    j = self.dollar(s, j, depth + 1, quoted)
                    continue
                if s[j] == "}":
                    return j + 1
                if s.startswith("$'", j):
                    raise _Broken
                if s[j] == '"':
                    j = self.double(s, j + 1, [], depth + 1)[0]
                    continue
                if s[j] == "'":
                    if quoted:
                        if not word_op:
                            raise _Broken
                    else:
                        j = s.find("'", j + 1)
                        if j < 0:
                            raise _Broken
                j += 1
            raise _Broken
        return i + 1

    def arithmetic(self, s: str, i: int, depth: int) -> int:
        """«((…))»: ritorna l'indice dopo «))», 0 se non è aritmetica (lì «<<» è uno scorrimento, non un heredoc)."""
        level = 0
        while i < len(s):
            if s[i] == "`" or s.startswith("$(", i):
                i = self.dollar(s, i, depth + 1, True)
                continue
            if s[i] == "(":
                level += 1
            elif s[i] == ")":
                if not level:
                    return i + 2 if s[i + 1:i + 2] == ")" else 0
                level -= 1
            i += 1
        return 0

    def body(self, s: str, i: int, heredoc: tuple[str, bool, bool], run: bool, depth: int) -> int:
        delim, tabs, quoted = heredoc
        lines: list[str] = []
        while i < len(s):
            j = s.find("\n", i)
            j = len(s) if j < 0 else j
            line, i = s[i:j], j + 1
            if (line.lstrip("\t") if tabs else line) == delim:
                break
            lines.append(line)
        text = "\n".join(lines)
        if run:   # «bash <<EOF»: il corpo sono comandi
            self.code(text, 0, False, depth + 1)
        elif not quoted:   # la shell espande $(…) e `…` nel corpo
            k = 0
            while k < len(text):
                if text[k] == "\\":
                    k += 2
                elif text[k] == "`" or text.startswith("$(", k):
                    k = self.dollar(text, k, depth + 1, True)
                else:
                    k += 1
        return min(i, len(s))


def scan(cmd: str) -> tuple[list[Segment], bool]:
    sc = _Scanner()
    try:
        sc.code(cmd)
    except _Broken:
        sc.broken = True
    return sc.segments, sc.broken
