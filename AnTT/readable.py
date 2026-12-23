#!/usr/bin/env python3
"""Rewrite translated batches into AnTT that reads like the Lean, and check it.

Usage: python3 AnTT/readable.py LABEL... | --all [--jobs N] [--antt-root DIR]

The translator spells out every universe level, implicit argument and type
code, and names shared subterms s1, s2, ... . AnTT can infer nearly all of
that. For each batch under AnTT/translated this script writes a project in
which, for every module of this library,

  - levels, named implicit arguments and instance arguments are left out
    wherever AnTT still elaborates the declaration without them,
  - `let sN = ... in` bindings are put back in place,
  - `◌≡◌ a b` is written `a ≡ b`, and chains of list constructors are
    written with brackets,
  - a few library names get the short names Lean shows (`some`, `get?`, ...),
    through `use ... as`.

Nothing is trusted to this rewriting. Beside every module there is a
companion under `Translated/` holding the translator's statements, byte for
byte, each proved by the short theorem of the same name. The kernels check
both. So a short statement that said something else would be refused.

The project is elaborated once, the cache is frozen, and `antt-core --kernel
new` and `--kernel proved` check it as two processes at the same time.
Manifests go to AnTT/batches, files to AnTT/store, the index to
AnTT/theorems.json. Kernel input is ASCII inside string literals, because
stock AnTT refuses right-to-left letters. `reading/…​.antt.in` is the same
file with those escapes decoded, and nothing else changed.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay as replaying  # noqa: E402

LIB = "VerifiedMuwatta"
WIDTH = 100
OPEN = {"(": ")", "[": "]", "{": "}", "⦃": "⦄"}
CLOSE = set(OPEN.values())
ALIASES = {"Option-some-con": "some", "Option-none-con": "none", "List-length": "length", "List-take": "take",
           "List-drop": "drop", "List-get?internal": "get?"}
NOTATION = (HERE / "Notation.antt")
INSTANCES = ["string-code", "words-code", "words", "verses"]
PRIME = "′"
MEMBER = [False]          # whether `∈` is on offer in the module being written

# Library instances that the translator passes by name. Each becomes a local
# instance in a batch that has it, so that AnTT finds it and the argument can
# be left out. An entry: the text that calls for it, the names the library
# must have (module, name), and the declaration.
LOCAL_INSTANCES = [
    ("inst_lt_nat", [("ml.Base.Notation", "LT"), ("ml.Base.Data", "ℕ"), ("ml.Init.Prelude", "inst_lt_nat")],
     "nat-order", "instance abbrev pub nat-order : LT {0} ℕ\nnat-order = inst_lt_nat"),
    ("inst_decidable_eq_string", [("ml.Init.Prelude", "DecidableEq"), ("ml.Init.Prelude", "String"),
                                  ("ml.Init.Prelude", "inst_decidable_eq_string")],
     "string-eq", "instance abbrev pub string-eq : DecidableEq {0} String\nstring-eq = inst_decidable_eq_string"),
    ("inst_b_eq_of_decidable_eq", [("ml.Init.Prelude", "BEq"), ("ml.Init.Prelude", "String"),
                                   ("ml.Init.Prelude", "inst_b_eq_of_decidable_eq"),
                                   ("ml.Init.Prelude", "inst_decidable_eq_string")],
     "string-beq", "instance abbrev pub string-beq : BEq {0} String\n"
     "string-beq = inst_b_eq_of_decidable_eq {0} {α = String} ⦃i1 = inst_decidable_eq_string⦄"),
    ("inst_lawful_b_eq_string", [("ml.Init.Core", "LawfulBEq"), ("ml.Init.Core", "inst_lawful_b_eq_string"),
                                 ("ml.Init.Prelude", "String"), ("ml.Init.Prelude", "inst_b_eq_of_decidable_eq"),
                                 ("ml.Init.Prelude", "inst_decidable_eq_string")],
     "string-lawful", "instance abbrev pub string-lawful : LawfulBEq {0} String ⦃i1 = inst_b_eq_of_decidable_eq {0} "
     "{α = String} ⦃i1 = inst_decidable_eq_string⦄⦄\nstring-lawful = inst_lawful_b_eq_string"),
    ("List-inst_membership", [("ml.Base.Notation", "Membership"), ("ml.Base.Classes", "Membership-mem"),
                              ("ml.Init.Prelude", "String"), ("ml.Init.Prelude", "List"),
                              ("ml.Init.Data.List.Basic", "List-inst_membership")],
     "word-in-list", "instance abbrev pub word-in-list : Membership {0, 0} String (List {0} String)\n"
     "word-in-list = List-inst_membership {0} {α = String}\n\n"
     "-- x ∈ xs, for a word and a list of words.\ninfix 30 ◌∈◌\n"
     "abbrev pub ◌∈◌ : String → List {0} String → Type 0\n"
     "x ∈ xs = Membership-mem {0, 0} {α = String} {γ = List {0} String} ⦃i = word-in-list⦄ xs x"),
]


# ---------------------------------------------------------------- text tools

def skip_string(s, i):
    """s[i] is a quote. Return the index after the closing quote."""
    j = i + 1
    while s[j] != '"':
        j += 2 if s[j] == "\\" else 1
    return j + 1


def matching(s, i):
    """s[i] opens a group. Return the index after its closing mark."""
    depth, j = 0, i
    while True:
        c = s[j]
        if c == '"':
            j = skip_string(s, j)
            continue
        if c in OPEN:
            depth += 1
        elif c in CLOSE:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1


def groups(s):
    """Every level, named-implicit or instance argument in s, outermost
    first, as a tree of (start, end, children)."""
    def scan(lo, hi):
        found, i = [], lo
        while i < hi:
            c = s[i]
            if c == '"':
                i = skip_string(s, i)
            elif c in "{⦃":
                j = matching(s, i)
                inner = s[i + 1:j - 1].strip()
                before = s[:i].rstrip()
                levels = c == "{" and re.fullmatch(r"[0-9A-Za-z_ℓ,+ ]*", inner) is not None
                named = re.match(r"[^\s=:(){}]+ = ", inner) is not None
                if before.endswith("record") or not (levels or named):
                    found += scan(i + 1, j - 1)
                else:
                    found.append((i, j, scan(i + 1, j - 1)))
                i = j
            else:
                i += 1
        return found
    return scan(0, len(s))


def tidy(s):
    """Collapse runs of blanks outside strings and drop blanks inside brackets' edges."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '"':
            j = skip_string(s, i)
            out.append(s[i:j])
            i = j
        elif c == " ":
            if out and out[-1] != " " and not out[-1].endswith("("):
                out.append(" ")
            i += 1
        elif c in ")⦄":
            while out and out[-1] == " ":
                out.pop()
            out.append(c)
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out).strip()


def cut(s, spans):
    out, at = [], 0
    for a, b in sorted(spans):
        out.append(s[at:a])
        out.append(" ")
        at = b
    out.append(s[at:])
    return "".join(out)


NAME_CHAR = r"[^\s(){}\[\]⦃⦄,;.\"]"


def inline_lets(s, wanted):
    """Substitute `let sN (: T)? = E in REST` into REST for the names wanted."""
    while True:
        m = None
        for cand in re.finditer(r"(?<!" + NAME_CHAR + r")let (s\d+)(?= )", s):
            if cand[1] in wanted and not in_string(s, cand.start()):
                m = cand
                break
        if not m:
            return s
        name = m[1]
        i, depth, eq = m.end(), 0, None
        while True:                                   # the `=` that ends the optional type
            c = s[i]
            if c == '"':
                i = skip_string(s, i)
                continue
            depth += c in OPEN
            depth -= c in CLOSE
            if depth == 0 and s.startswith(" = ", i):
                eq = i
                break
            i += 1
        i, depth, lets = eq + 3, 0, 0
        while True:                                   # the `in` that ends the value
            c = s[i]
            if c == '"':
                i = skip_string(s, i)
                continue
            depth += c in OPEN
            depth -= c in CLOSE
            if depth == 0 and s.startswith("let ", i) and (i == 0 or s[i - 1] in " ("):
                lets += 1
            if depth == 0 and s.startswith(" in ", i):
                if lets == 0:
                    break
                lets -= 1
            i += 1
        value = tidy(s[eq + 3:i])
        rest_at = i + 4
        j, depth = rest_at, 0
        while j < len(s):                             # the scope ends with the enclosing group
            c = s[j]
            if c == '"':
                j = skip_string(s, j)
                continue
            if c in OPEN:
                depth += 1
            elif c in CLOSE:
                if depth == 0:
                    break
                depth -= 1
            j += 1
        simple = re.fullmatch(NAME_CHAR + "+", value) is not None
        rest = s[rest_at:j]
        fn = re.fullmatch(r"λ (?:\((" + NAME_CHAR + r"+) : .*?\)|(" + NAME_CHAR + r"+))\. (.*)", value)
        if fn and fn[3].count("λ") == 0:
            rest = apply_all(rest, name, fn[1] or fn[2], fn[3])
        rest = substitute(rest, name, value if simple else "(" + value + ")")
        s = s[:m.start()] + rest + s[j:]


def apply_all(s, name, var, body):
    """Where the name is applied to an argument, write the body with the
    argument in place of the variable."""
    pattern = re.compile(r"(?<!" + NAME_CHAR + r")" + re.escape(name) + r" (?=[^\s)\]}⦄,;])")
    out, i = [], 0
    while i < len(s):
        if s[i] == '"':
            j = skip_string(s, i)
            out.append(s[i:j])
            i = j
            continue
        m = pattern.match(s, i)
        if not m:
            out.append(s[i])
            i += 1
            continue
        k = m.end()
        if s[k] in OPEN:
            end = matching(s, k)
        elif s[k] == '"':
            end = skip_string(s, k)
        else:
            end = k
            while end < len(s) and s[end] not in ' )]}⦄,;':
                end += 1
        out.append("(" + substitute(body, var, s[k:end]) + ")")
        i = end
    return "".join(out)


def in_string(s, pos):
    i = 0
    while i < pos:
        if s[i] == '"':
            i = skip_string(s, i)
            if i > pos:
                return True
        else:
            i += 1
    return False


def substitute(s, name, value):
    out, i = [], 0
    pattern = re.compile(r"(?<!" + NAME_CHAR + r")" + re.escape(name) + r"(?!" + NAME_CHAR + r")")
    while i < len(s):
        if s[i] == '"':
            j = skip_string(s, i)
            out.append(s[i:j])
            i = j
            continue
        m = pattern.match(s, i)
        if m:
            out.append(value)
            i = m.end()
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


# ------------------------------------------------------------ small term tree

def parse(s):
    """A sequence of nodes: ("t", token), ("s", string literal),
    ("(", [nodes]), ("[", raw) and ("{", raw)."""
    def seq(i, closer):
        nodes = []
        while i < len(s):
            c = s[i]
            if c == " ":
                i += 1
            elif c == '"':
                j = skip_string(s, i)
                nodes.append(("s", s[i:j]))
                i = j
            elif c == "(":
                inner, i = seq(i + 1, ")")
                nodes.append(("(", inner))
            elif c in "[{⦃":
                j = matching(s, i)
                nodes.append((c, s[i:j]))
                i = j
            elif c == closer:
                return nodes, i + 1
            elif c in ",;":
                nodes.append(("t", c))
                i += 1
            else:
                j = i
                while j < len(s) and s[j] not in ' "()[]{}⦃⦄,;':
                    j += 1
                nodes.append(("t", s[i:j]))
                i = j
        return nodes, i
    return seq(0, None)[0]


def show(nodes):
    out, before = [], None
    for kind, value in nodes:
        if kind == "(":
            text = "(" + show(value) + ")"
        else:
            text = value
        # a projection or the dot of a λ follows a closing parenthesis directly
        if out and text not in (",", ";") and not (kind == "t" and text.startswith(".")):
            out.append(" ")
        out.append(text)
        before = kind
    return "".join(out)


def is_operator(tok):
    return tok in (",", ";", "→", "×", "let", "in", "=", ":", "∙") or tok.startswith("λ") or \
        (not any(ch.isalnum() or ch in "_-?'" for ch in tok))


def plain(nodes):
    """An application of names to arguments, with nothing that binds looser."""
    return all(not (k == "t" and is_operator(v)) for k, v in nodes)


def unwrap(node):
    if node[0] == "(" and (plain(node[1]) or len(node[1]) == 1):
        return node[1]
    return [node]


def reshape(nodes, chain):
    nodes = [(k, reshape(v, chain)) if k == "(" else (k, v) for k, v in nodes]
    # (x) is x, ((e)) is (e), and a group that ends a binder or a λ body needs no parentheses
    nodes = [v[0] if k == "(" and len(v) == 1 and v[0][0] in ("t", "s", "[", "(") else (k, v) for k, v in nodes]
    if len(nodes) >= 2 and nodes[-1][0] == "(" and nodes[-2][0] == "t" and \
            (nodes[-2][1] == ":" or (nodes[-2][1].endswith(".") and any(x[0] == "t" and x[1].startswith("λ") for x in nodes))) \
            and not any(k == "t" and v == "," for k, v in nodes[-1][1]):
        nodes = nodes[:-1] + nodes[-1][1]
    if chain:
        out, i = [], 0
        while i < len(nodes):
            items = list_items(nodes, i)
            if items is not None:
                out.append(("[", "[ " + ", ".join(show([x]) for x in items) + " ]" if items else "[]"))
                i += 3 if nodes[i] == ("t", "List-cons-con") else 1
            else:
                out.append(nodes[i])
                i += 1
        nodes = out
    out, i = [], 0
    while i < len(nodes):
        if nodes[i] == ("t", "Membership-mem") and len(nodes) - i >= 3 and MEMBER[0] and \
                not any((x[0] == "t" and is_operator(x[1])) or x[0] in "{⦃" for x in nodes[i + 1:i + 3]):
            triple = unwrap(nodes[i + 2]) + [("t", "∈")] + unwrap(nodes[i + 1])
            out += triple if i == 0 and len(nodes) == 3 else [("(", triple)]
            i += 3
            continue
        k, v = nodes[i]
        m = re.fullmatch(r"◌(\S+)◌", v) if k == "t" else None
        if m and len(nodes) - i >= 3:
            a, b = nodes[i + 1], nodes[i + 2]
            if not any((x[0] == "t" and is_operator(x[1])) or x[0] in "{⦃" for x in (a, b)):
                triple = unwrap(a) + [("t", m[1])] + unwrap(b)
                whole = i == 0 and len(nodes) == 3
                out += triple if whole else [("(", triple)]
                i += 3
                continue
        out.append(nodes[i])
        i += 1
    return out


def list_items(nodes, i):
    """nodes[i:] starts `List-cons-con x rest` with rest a chain ending in
    List-nil-con: return the items. Only names are taken as items."""
    if nodes[i] != ("t", "List-cons-con") or i + 2 >= len(nodes):
        return None
    head, rest = nodes[i + 1], nodes[i + 2]
    if head[0] != "t" or is_operator(head[1]):
        return None
    if rest == ("t", "List-nil-con"):
        return [head]
    if rest[0] == "(" :
        tail = list_items(rest[1], 0)
        if tail is not None and len(rest[1]) == 3:
            return [head] + tail
    if rest[0] == "[" and rest[1].startswith("[ ") and '"' not in rest[1]:
        return [head] + [("t", x) for x in rest[1][2:-2].split(", ")]
    return None


def wrap(text, indent):
    """Break a logical line at blanks outside strings."""
    lines, line, i, last = [], "", 0, None
    pieces, start = [], 0
    while i < len(text):
        if text[i] == '"':
            i = skip_string(text, i)
        elif text[i] == " ":
            pieces.append(text[start:i])
            start = i + 1
            i += 1
        else:
            i += 1
    pieces.append(text[start:])
    lead = len(text) - len(text.lstrip(" "))
    pieces = [p for p in pieces if p]
    line = None
    for piece in pieces:
        if line is None:
            line = " " * lead + piece
            continue
        if len(line) + 1 + len(piece) > WIDTH:
            lines.append(line)
            line = " " * indent + piece
        else:
            line = line + " " + piece
    lines.append(line or "")
    return "\n".join(lines)


# ------------------------------------------------------------------- modules

class Decl:
    def __init__(self, stock_chunk):
        chunk = decode(stock_chunk)
        self.chunk = chunk
        lines = chunk.split("\n")
        first = lines[0]
        self.fixed = bool(re.match(r"(pub )?(record|data|mod)\b|infix|pub record|pub data", first)) or first.rstrip().endswith("where")
        m = re.match(r"((?:instance |unfoldable |abbrev )*pub |(?:instance |unfoldable |abbrev )+)(\S+)", first)
        self.name = m[2] if m and not self.fixed else None
        if self.fixed:
            m2 = re.match(r"pub (?:record|data) (\S+)", first)
            self.declares = m2[1] if m2 else None
        else:
            self.declares = self.name
        self.theorem = bool(self.name) and first.startswith("pub ")
        logical = []
        for line in lines:
            if line.startswith(" ") and logical:
                logical[-1] += " " + line.strip()
            else:
                logical.append(line)
        self.logical = logical
        self.signature_lines = []
        for line in stock_chunk.split("\n"):
            if self.name and (line.startswith(self.name + " ") or line.startswith("unfolding ")):
                break
            self.signature_lines.append(line)
        self.lets = sorted({m for x in logical for m in re.findall(r"(?<!" + NAME_CHAR + r")let (s\d+) ", x)})
        self.reset(True)

    def set_inlined(self, names):
        """Put these bindings back in place. What can be left out is then
        looked for in the result."""
        self.inlined = set(names)
        self.lines = [x if n == 0 or not names else tidy(inline_lets(x, self.inlined)) for n, x in enumerate(self.logical)]
        self.trees = [groups(x) for x in self.lines]
        self.removed = [set() for _ in self.trees]

    def reset(self, everything):
        self.set_inlined(self.lets if everything else [])
        if everything:
            self.removed = [set((a, b) for a, b, _ in t) for t in self.trees]
        self.chain = everything
        self.infix = True

    def render(self, aliases):
        if self.fixed or not self.name:
            return self.chunk
        out = []
        for n, line in enumerate(self.lines):
            text = tidy(cut(line, self.removed[n]))
            if n == 0:
                head, sep, body = text.partition(" : ")
            else:
                head, sep, body = text.partition(" = ")
            if sep and self.infix:
                nodes = reshape(parse(body), self.chain)
                body = re.sub(r"\((" + NAME_CHAR + r"+)\)\.(?=\w)", r"\1.", show(nodes))
            for long_name, short_name in aliases.items():
                head, body = substitute(head, long_name, short_name), substitute(body, long_name, short_name)
            text = head + sep + body
            long = len(text) > WIDTH
            if n == 0 and long:
                text = head + " :\n" + wrap("  " + body, 4) if sep else wrap(text, 4)
            elif long:
                text = head + " =\n" + wrap("  " + body, 2) if sep else wrap(text, 2)
            out.append(text)
        return "\n".join(out)


def rename(nodes, aliases):
    return [(k, rename(v, aliases)) if k == "(" else ((k, aliases.get(v, v)) if k == "t" else (k, v)) for k, v in nodes]


def parse_header(text):
    """use lines as [(module, [names])]; names keep an `as` part."""
    uses = []
    for line in re.sub(r"\n\s+", " ", text).split("\n"):
        m = re.fullmatch(r"from (\S+) use (.*)", line.strip())
        if not m:
            raise SystemExit("Unexpected header line: " + line)
        uses.append((m[1], [x.strip() for x in m[2].split(",")]))
    return uses


def show_header(uses):
    lines = []
    for module, names in sorted(uses):
        if names:
            lines.append(wrap(f"from {module} use " + ", ".join(sorted(names)), 4))
    return "\n".join(lines)


def tokens_of(text):
    found, i = set(), 0
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|' + r"[^\s(){}\[\]⦃⦄,;\"]+", text):
        tok = m[0]
        if tok.startswith('"'):
            continue
        found.add(tok)
        found.add(tok.split(".")[0])
        if tok.startswith("λ"):
            found.add(tok[1:])
    return found


class Module:
    def __init__(self, rel, text):
        self.rel = rel                                    # src/VerifiedMuwatta/….antt
        self.path = "ml." + rel.removeprefix("src/").removesuffix(".antt").replace("/", ".")
        self.stock = text
        if re.match(r"(pub )?mod ", text) or not text.strip():
            self.plain = True                             # only lists submodules
            return
        self.plain = False
        head, _, body = text.partition("\n\n")
        if not head.startswith("from "):
            head, body = "", text
        self.uses = parse_header(head) if head else []
        self.decls = [Decl(c) for c in body.strip("\n").split("\n\n")]
        self.prune = True
        self.local = []

    def aliases(self):
        taken = tokens_of(self.stock)
        return {k: v for k, v in ALIASES.items() if v not in taken
                and any(k in names for _, names in self.uses)}

    def render(self):
        aliases = self.aliases()
        MEMBER[0] = any(e[2] == "word-in-list" for e in self.local)
        body = "\n\n".join(d.render(aliases) for d in self.decls)
        used = tokens_of(body)
        uses = []
        literal = re.search(r'(^|[ (])\[( |\])', body, re.M) is not None
        wants_code = "String-coded" in self.stock or "List-coded" in self.stock
        for module, names in self.uses:
            keep = []
            for name in names:
                if module == "ml.LeanText" and name in ("[]", "◌∷◌"):
                    continue
                short = aliases.get(name)
                if short:
                    name_out, tok = f"{name} as {short}", short
                else:
                    name_out, tok = name, name.split(" as ")[-1]
                bare = re.fullmatch(r"◌(\S+)◌", tok)
                if self.prune and tok not in used and not (bare and bare[1] in used):
                    continue
                keep.append(name_out)
            uses.append((module, keep))
        mine = []
        if literal:
            mine += ["[]", "◌∷◌", "verses", "words"]
        if wants_code:
            mine += ["string-code", "words-code"]
        if mine:
            uses.append((f"ml.{LIB}.Notation", mine))
        local = [e[2] for e in self.local]
        if "word-in-list" in local and re.search(r"(?<!" + NAME_CHAR + r")∈(?!" + NAME_CHAR + ")", body):
            local.append("◌∈◌")
        if local:
            uses.append((f"ml.{LIB}.Instances", local))
        head = show_header(uses)
        return (head + "\n\n" if head else "") + body + "\n"

    def companion(self):
        """The translator's statements, each proved by the short theorem."""
        theorems = [d for d in self.decls if d.theorem]
        if not theorems:
            return None
        others = sorted({d.declares for d in self.decls if d.declares and not d.theorem})
        head = self.stock.partition("\n\n")[0] if self.uses else ""
        names = others + [f"{d.name} as {d.name}{PRIME}" for d in theorems]
        head = (head + "\n" if head else "") + wrap(f"from {self.path} use " + ", ".join(names), 4)
        body = "\n\n".join("\n".join(d.signature_lines) + f"\n{d.name} = {d.name}{PRIME}" for d in theorems)
        return head + "\n\n" + body + "\n"


def decode(text):
    """Write the scalar escapes inside string literals as the characters."""
    def lit(m):
        return re.sub(r"\\u\{([0-9a-fA-F]+)\}", lambda e: chr(int(e[1], 16)), m[0])
    return re.sub(r'"(?:[^"\\]|\\.)*"', lit, text)


def encode(text):
    def lit(m):
        return "".join(c if ord(c) < 128 else "\\u{%x}" % ord(c) for c in m[0])
    return re.sub(r'"(?:[^"\\]|\\.)*"', lit, text)


# --------------------------------------------------------------------- batch

class Batch:
    def __init__(self, label, antt_root):
        self.label = label
        self.manifest = json.loads((HERE / "translated" / (label + ".json")).read_text())
        self.antt_root = antt_root
        self.files = {}
        for rel, h in self.manifest["files"].items():
            self.files[rel] = (HERE / "store" / h[:2] / h).read_bytes()
        prefix = f"src/{LIB}"
        self.modules = {rel: Module(rel, data.decode("utf-8")) for rel, data in self.files.items()
                        if rel.startswith(prefix) and rel.endswith(".antt")}
        self.checks = 0
        declared = {}
        for rel, data in self.files.items():
            if rel.startswith("src/") and rel.endswith(".antt") and rel not in self.modules:
                path = "ml." + rel.removeprefix("src/").removesuffix(".antt").replace("/", ".")
                declared[path] = data.decode("utf-8")
        self.instances = []
        for entry in LOCAL_INSTANCES:
            if all(re.search(r"(?<!" + NAME_CHAR + r")" + re.escape(name) + r"(?!" + NAME_CHAR + r")", declared.get(module, ""))
                   for module, name in entry[1]):
                users = [m for m in self.modules.values() if not m.plain and
                         re.search(r"(?<!" + NAME_CHAR + r")" + re.escape(entry[0]) + r"(?!" + NAME_CHAR + r")", m.stock)]
                if users:
                    self.instances.append(entry)
                    for m in users:
                        m.local.append(entry)

    def tree(self):
        out = {rel: data for rel, data in self.files.items()
               if not rel.startswith("reading/") and rel not in self.modules}
        if self.antt_root:
            project = json.loads(out["antt-project.json"])
            project["mounts"] = {k: v.replace("/opt/antt", str(self.antt_root)) for k, v in project["mounts"].items()}
            self.project_bytes = out["antt-project.json"]
            out["antt-project.json"] = json.dumps(project).encode()
        companions = {}
        for rel, module in self.modules.items():
            if module.plain:
                out[rel] = module.stock.encode()
                continue
            # A line as long as a verse wraps differently once its escapes are
            # written out, so lay the file out on the readable text.
            out[rel] = encode(module.render()).encode()
            comp = module.companion()
            if comp:
                companions[rel.replace(f"src/{LIB}/", f"src/{LIB}/Translated/")] = comp
        children = {}
        for rel in companions:
            parts = rel.removeprefix("src/").removesuffix(".antt").split("/")
            for depth in range(1, len(parts)):
                children.setdefault("/".join(parts[:depth]), set()).add(parts[depth])
        for parent, names in children.items():
            if parent == LIB:
                continue
            out[f"src/{parent}.antt"] = "".join(f"pub mod {n}\n" for n in sorted(names)).encode()
        for rel, text in companions.items():
            out[rel] = text.encode()
        root = out[f"src/{LIB}.antt"].decode()
        extra = "pub mod Notation\n" + ("pub mod Translated\n" if companions else "")
        if self.instances:
            needs = {}
            for entry in self.instances:
                for module, name in entry[1]:
                    needs.setdefault(module, set()).add(name)
            head = "-- Library instances this batch passes by name, declared so that AnTT finds them.\n\n" + \
                show_header([(k, sorted(v)) for k, v in needs.items()])
            out[f"src/{LIB}/Instances.antt"] = (head + "\n\n" + "\n\n".join(e[3] for e in self.instances) + "\n").encode()
            extra += "pub mod Instances\n"
        out[f"src/{LIB}.antt"] = (extra + root).encode()
        out[f"src/{LIB}/Notation.antt"] = NOTATION.read_bytes()
        self.companions = companions
        return out

    def write(self, work):
        if work.exists():
            shutil.rmtree(work)
        tree = self.tree()
        for rel, data in tree.items():
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            (work / rel).write_bytes(data)
        return tree

    def elaborates(self, work):
        self.write(work)
        cache = work / "cache"
        cache.mkdir()
        env = {**os.environ, "ANTT_CACHE_DIR": str(cache), "TERM": "dumb"}
        p = subprocess.run(["antt", "check", "-j", "2", *replaying.LIMITS, "src"], cwd=work, env=env,
                           capture_output=True, text=True)
        self.checks += 1
        if os.environ.get("READABLE_DEBUG") and p.returncode:
            print("refused:", (p.stdout + p.stderr).split("\n")[0][:300], file=sys.stderr)
        self.output = p.stdout + p.stderr
        lines = self.output.split("\n")
        self.errors = "\n".join(x[:400] for i, x in enumerate(lines) if (re.match(r"\S+:\d+:\d+: (?!warning|note)", x)
                                or (x.startswith("  ") and i and "warning" not in lines[i - 1])))[:3000]
        return p.returncode == 0

    def settle(self, work):
        """Leave out as much as AnTT can put back. Try everything at once,
        then give ground declaration by declaration."""
        if self.elaborates(work):
            return
        first = self.output
        modules = [m for m in self.modules.values() if not m.plain]
        for m in modules:
            m.prune = False
        if self.elaborates(work):
            return
        for m in modules:
            for d in m.decls:
                d.reset(False)
                d.infix = False
        if not self.elaborates(work):
            raise SystemExit(f"{self.label}: the translator's own text with a companion is refused\n{self.errors}")
        for m in modules:
            for d in m.decls:
                if d.fixed or not d.name:
                    continue
                d.reset(True)
                if self.elaborates(work):
                    continue
                d.reset(False)
                for name in d.lets:
                    d.set_inlined(d.inlined | {name})
                    if not self.elaborates(work):
                        d.set_inlined(d.inlined - {name})

                def descend(n, nodes):
                    for a, b, inner in nodes:
                        d.removed[n].add((a, b))
                        if not self.elaborates(work):
                            d.removed[n].discard((a, b))
                            descend(n, inner)
                for n, t in enumerate(d.trees):
                    descend(n, t)
                d.infix = self.attempt(work, d, "infix", True, False)
                if d.infix:
                    d.chain = self.attempt(work, d, "chain", True, False)
        for m in modules:
            m.prune = True
            if not self.elaborates(work):
                m.prune = False
        if not self.elaborates(work):
            raise SystemExit(f"{self.label}: the settled text is refused\n{self.errors}")

    def attempt(self, work, decl, field, value, fallback):
        setattr(decl, field, value)
        if self.elaborates(work):
            return value
        setattr(decl, field, fallback)
        return fallback


def run(label, antt_root, base):
    started = time.time()
    batch = Batch(label, antt_root)
    work = Path(tempfile.mkdtemp(prefix=f"{label}-", dir=base))
    try:
        batch.settle(work / "try")
        tree = batch.write(work / "final")
        record = replaying.check(label, work / "final", batch.manifest, expect_items=False)
        if not record["passed"]:
            raise SystemExit(f"{label}: {json.dumps(record)}")
    finally:
        keep = os.environ.get("READABLE_KEEP")
        if not keep:
            shutil.rmtree(work, ignore_errors=True)
    if antt_root:
        tree["antt-project.json"] = batch.project_bytes
    for rel in list(tree):
        if rel.startswith(f"src/{LIB}") and rel.endswith(".antt"):
            tree["reading/" + rel + ".in"] = decode(tree[rel].decode("utf-8")).encode("utf-8")
    files = {}
    for rel, data in tree.items():
        h = hashlib.sha256(data).hexdigest()
        path = HERE / "store" / h[:2] / h
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.{label}")
            tmp.write_bytes(data)
            tmp.replace(path)
        files[rel] = h
    stock_index = json.loads((HERE / "translated" / "theorems.json").read_text())
    theorems = {}
    for name in batch.manifest["targets"]:
        old = stock_index[name]
        symbol = old["symbol"]
        rel = old["file"]
        comp = rel.replace(f"src/{LIB}/", f"src/{LIB}/Translated/")

        def line(path):
            text = tree[path].decode("utf-8")
            found = [m.start() for m in re.finditer(r"(?m)^pub " + re.escape(symbol) + r" :", text)]
            if len(found) != 1:
                raise SystemExit(f"{name}: {symbol} is declared {len(found)} times in {path}")
            return text.count("\n", 0, found[0]) + 1
        module = batch.modules[rel]
        decl = next(d for d in module.decls if d.name == symbol)
        if "\n".join(decl.signature_lines) not in tree[comp].decode("utf-8"):
            raise SystemExit(f"{name}: the companion does not hold the translator's statement")
        theorems[name] = {"batch": label, "symbol": symbol, "file": rel, "line": line(rel),
                          "reading": "reading/" + rel + ".in", "reading_line": line("reading/" + rel + ".in"),
                          "translated": comp, "translated_line": line(comp), "axioms": old["axioms"]}
    old = batch.manifest
    manifest = {
        "label": label, "modules": old["modules"], "targets": old["targets"], "sources": old["sources"],
        "lean": old["lean"], "tools": {k: v for k, v in old["tools"].items() if not k.endswith(".py")}
        | {"readable.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "Notation.antt": hashlib.sha256(NOTATION.read_bytes()).hexdigest()},
        "extensions": old["extensions"], "allowed_axioms": old["allowed_axioms"],
        "items": record["items"], "parallel": record["parallel"],
        "kernels": {"new": {"items": record["items"], "exit": 0, "threads": 1},
                    "proved": {"items": record["items"], "exit": 0, "threads": 1}},
        "verdict": f"PASSED: {len(old['targets'])} of {len(old['targets'])} targets; each kernel checked {record['items']} items.",
        "translated": {"manifest": f"translated/{label}.json", "items": old["items"],
                       "archive_sha256": old["archive_sha256"]},
        "elaborations_tried": batch.checks,
        "files": dict(sorted(files.items())), "theorems": theorems,
    }
    (HERE / "batches").mkdir(exist_ok=True)
    (HERE / "batches" / (label + ".json")).write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    return {"label": label, "targets": len(old["targets"]), "items": record["items"], "new": record["new"],
            "proved": record["proved"], "parallel": record["parallel"], "passed": True,
            "elaborations": batch.checks, "seconds": round(time.time() - started, 1)}


def index():
    theorems, items, batches = {}, 0, 0
    for path in sorted((HERE / "batches").glob("*.json")):
        b = json.loads(path.read_text())
        for name, entry in b["theorems"].items():
            if name in theorems:
                raise SystemExit(f"{name} is in two batches")
            theorems[name] = entry
        items += b["items"]
        batches += 1
    (HERE / "theorems.json").write_text(json.dumps(dict(sorted(theorems.items())), ensure_ascii=False, indent=0) + "\n")
    by_axioms = {}
    for t in theorems.values():
        key = t["axioms"] if isinstance(t["axioms"], str) else json.dumps(t["axioms"])
        by_axioms[key] = by_axioms.get(key, 0) + 1
    used = set()
    for folder in ("batches", "translated"):
        for path in (HERE / folder).glob("*.json"):
            used |= set(json.loads(path.read_text()).get("files", {}).values())
    for path in (HERE / "store").glob("*/*"):
        if path.name not in used:
            path.unlink()
    summary = {"batches": batches, "targets": len(theorems), "items": items,
               "store_files": sum(1 for _ in (HERE / "store").glob("*/*")), "by_axioms": by_axioms}
    (HERE / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("labels", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--antt-root")
    parser.add_argument("--index-only", action="store_true")
    opts = parser.parse_args()
    labels = sorted(p.stem for p in (HERE / "translated").glob("*.json") if p.stem not in ("theorems", "summary")) if opts.all else opts.labels
    if not labels and not opts.index_only:
        parser.error("Name a batch or pass --all")
    base = Path(tempfile.mkdtemp(prefix="verifiedmuwatta-readable-"))
    failed = []

    def one(label):
        try:
            return run(label, opts.antt_root, base)
        except SystemExit as e:
            return {"label": label, "passed": False, "detail": str(e)[-3000:]}
    with ThreadPoolExecutor(opts.jobs) as pool:
        for record in pool.map(one, labels):
            print(json.dumps(record, ensure_ascii=False), flush=True)
            if not record["passed"]:
                failed.append(record["label"])
    if not os.environ.get("READABLE_KEEP"):
        shutil.rmtree(base, ignore_errors=True)
    print(json.dumps({"index": index(), "failed": failed}), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
