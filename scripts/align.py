#!/usr/bin/env python3
"""Align the Beirut printing with al-A'zami's edition, word by word.

Usage: python3 scripts/align.py [--check]

Reads index/books/NN.json (Beirut, addresses like 9.74) and
index/azami/units/NN.json (al-A'zami, running numbers). Both are printings of
the transmission of Yahya ibn Yahya, so most of the wording is shared, but
the two number the text differently and cut it into different units.

Words are compared by a key that keeps only Arabic letters: punctuation,
quotation marks, the editor's square brackets and tatweel are dropped, and a
token with no letter left is skipped. Nothing else is folded, so a different
hamza seat or a different spelling counts as a difference. The key is used for
matching only. Every word shown in a difference is the witness's own token.

Method: word runs of ANCHOR tokens that occur once in each text fix the
shared order; between them the gap is compared directly. Text that stands in
a different place in the two printings is then looked for out of order.

Writes index/alignment.json. With --check, fails if it is stale.
"""
import bisect
from collections import Counter, defaultdict
import difflib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index/alignment.json"
ALIGNER = "muwatta-align-v1"
ANCHOR = 5
MOVED_MIN = 6  # shortest run of words accepted as the same text in another place
LETTER = re.compile(r"[^\u0621-\u063a\u0641-\u064a\u0671-\u06d3]")
OPENING = {"حدثني", "وحدثني", "يحيى", "حدثنا", "وحدثنا", "عن", "قال", "وحدثناه", "وحدثنيه"}
YAHYA = {"قال", "يحيى", "وقال"}
QURAN = re.compile(r"\[[^\]\d]+:")  # the worded half of "[البقرة: 187]", which the Beirut file adds


def key(token):
    return LETTER.sub("", token)


def load():
    beirut, azami = [], []
    for p in sorted((ROOT / "index/books").glob("*.json")):
        for r in json.loads(p.read_text(encoding="utf-8"))["reports"]:
            beirut.append((r["address"], " ".join(r["paragraphs"]).split()))
    for p in sorted((ROOT / "index/azami/units").glob("*.json")):
        for u in json.loads(p.read_text(encoding="utf-8"))["units"]:
            azami.append((u["address"], " ".join(u["paragraphs"]).split()))
    return beirut, azami


def stream(units):
    """Flat list of (key, unit index, token index) for tokens that have letters."""
    return [(k, n, t) for n, (_, tokens) in enumerate(units) for t, tok in enumerate(tokens) if (k := key(tok))]


def lis(pairs):
    """Longest run of pairs increasing in both coordinates. Pairs are sorted by the first."""
    tails, back, at = [], [], []
    for n, (_, j) in enumerate(pairs):
        k = bisect.bisect_left(tails, j)
        if k == len(tails):
            tails.append(j)
            at.append(n)
        else:
            tails[k] = j
            at[k] = n
        back.append(at[k - 1] if k else -1)
    out, n = [], at[-1] if at else -1
    while n >= 0:
        out.append(pairs[n])
        n = back[n]
    return out[::-1]


def grams(keys, n, lo, hi):
    found = defaultdict(list)
    for i in range(lo, hi - n + 1):
        found[tuple(keys[i:i + n])].append(i)
    return found


def anchors(a, b, alo, ahi, blo, bhi, n):
    ga, gb = grams(a, n, alo, ahi), grams(b, n, blo, bhi)
    pairs = sorted((v[0], gb[g][0]) for g, v in ga.items() if len(v) == 1 and len(gb.get(g, ())) == 1)
    return lis(pairs)


def match(a, b, alo, ahi, blo, bhi, n, out):
    """Append matched (i, j) pairs for a[alo:ahi] against b[blo:bhi], in order."""
    if alo >= ahi or blo >= bhi:
        return
    if (ahi - alo) * (bhi - blo) <= 250_000 or n < 2:
        if (ahi - alo) * (bhi - blo) > 4_000_000:
            return
        sm = difflib.SequenceMatcher(None, a[alo:ahi], b[blo:bhi], autojunk=False)
        for x, y, size in sm.get_matching_blocks():
            out.extend((alo + x + k, blo + y + k) for k in range(size))
        return
    found = anchors(a, b, alo, ahi, blo, bhi, n)
    if not found:
        match(a, b, alo, ahi, blo, bhi, n - 1, out)
        return
    pa, pb = alo, blo
    k = 0
    while k < len(found):
        i, j = found[k]
        if i < pa or j < pb:
            k += 1
            continue
        match(a, b, pa, i, pb, j, n - 1 if (i - pa) * (j - pb) > 250_000 else n, out)
        out.extend((i + d, j + d) for d in range(n))
        pa, pb = i + n, j + n
        k += 1
    match(a, b, pa, ahi, pb, bhi, n - 1, out)


def moved(a, b, pairs):
    """Runs of unmatched Beirut words found, in full, among unmatched A'zami words elsewhere."""
    used_a = {i for i, _ in pairs}
    used_b = {j for _, j in pairs}
    index = defaultdict(list)
    for j in range(len(b) - MOVED_MIN + 1):
        if not any(j + d in used_b for d in range(MOVED_MIN)):
            index[tuple(b[j:j + MOVED_MIN])].append(j)
    extra, i = [], 0
    while i <= len(a) - MOVED_MIN:
        if any(i + d in used_a for d in range(MOVED_MIN)):
            i += 1
            continue
        best = (0, None)
        for j in index.get(tuple(a[i:i + MOVED_MIN]), ()):
            d = 0
            while (i + d < len(a) and j + d < len(b) and a[i + d] == b[j + d]
                   and i + d not in used_a and j + d not in used_b):
                d += 1
            if d > best[0]:
                best = (d, j)
        if best[1] is None:
            i += 1
            continue
        d, j = best
        extra.extend((i + x, j + x) for x in range(d))
        used_a.update(range(i, i + d))
        used_b.update(range(j, j + d))
        i += d
    return extra


def exact_runs(hit, sb):
    """Split matched pairs into runs that are consecutive on both sides and stay in one A'zami unit."""
    runs = []
    for i, j in hit:
        if runs and runs[-1][-1] == (i - 1, j - 1) and sb[j][1] == sb[j - 1][1]:
            runs[-1].append((i, j))
        else:
            runs.append([(i, j)])
    return runs


def verify(data):
    """Check the written alignment against the two parsed witnesses, without the matcher.

    Every run must be the same words on both sides, no word may be used twice,
    every difference must quote the witness, and runs plus differences must
    account for every word of every Beirut report."""
    beirut, azami = load()
    B, A = dict(beirut), dict(azami)
    lettered = lambda tokens: [(t, tok) for t, tok in enumerate(tokens) if key(tok)]
    LB, LA = {k: lettered(v) for k, v in B.items()}, {k: lettered(v) for k, v in A.items()}
    pos_b = {k: {t: n for n, (t, _) in enumerate(v)} for k, v in LB.items()}
    pos_a = {k: {t: n for n, (t, _) in enumerate(v)} for k, v in LA.items()}
    used, matched = set(), 0
    assert [r["address"] for r in data["reports"]] == [k for k, _ in beirut]
    for r in data["reports"]:
        mine = set()
        for run in r.get("runs", []):
            x, y = pos_b[r["address"]][run["at"]], pos_a[run["unit"]][run["unit_at"]]
            left, right = LB[r["address"]][x:x + run["words"]], LA[run["unit"]][y:y + run["words"]]
            assert len(left) == len(right) == run["words"], r["address"]
            assert [key(t) for _, t in left] == [key(t) for _, t in right], r["address"]
            for (t, _), (u, _) in zip(left, right):
                assert t not in mine and (run["unit"], u) not in used, r["address"]
                mine.add(t)
                used.add((run["unit"], u))
        assert len(mine) == r["matched"], r["address"]
        matched += len(mine)
        for d in r["differences"]:
            if d["beirut"]:
                x = pos_b[r["address"]][d["at"]]
                got = LB[r["address"]][x:x + len(d["beirut"])]
                assert [t for _, t in got] == d["beirut"] and not mine & {t for t, _ in got}, r["address"]
                mine |= {t for t, _ in got}
            if d["azami"]:
                y = pos_a[d["azami_unit"]][d["azami_at"]]
                # A difference may run on into the next unit of al-A'zami's text.
                rest = [tok for _, tok in LA[d["azami_unit"]][y:]]
                assert rest[:len(d["azami"])] == d["azami"][:len(rest)], r["address"]
        assert len(mine) == r["words"] == len(LB[r["address"]]), r["address"]
    t = data["totals"]
    assert matched == t["matched_in_order"] + t["matched_out_of_order"] == len(used)
    assert sum(u["matched"] for u in data["azami_units"]) == matched
    return matched


def build():
    beirut, azami = load()
    sa, sb = stream(beirut), stream(azami)
    a, b = [k for k, _, _ in sa], [k for k, _, _ in sb]
    pairs = []
    match(a, b, 0, len(a), 0, len(b), ANCHOR, pairs)
    assert all(x[0] < y[0] and x[1] < y[1] for x, y in zip(pairs, pairs[1:]))
    assert all(a[i] == b[j] for i, j in pairs)
    # A word or two matched in a unit that otherwise belongs elsewhere is chance, not a parallel.
    share = Counter((sa[i][1], sb[j][1]) for i, j in pairs)
    size_a, size_b = Counter(n for _, n, _ in sa), Counter(n for _, n, _ in sb)
    pairs = [(i, j) for i, j in pairs
             if (c := share[(sa[i][1], sb[j][1])]) >= 3 or 2 * c >= min(size_a[sa[i][1]], size_b[sb[j][1]])]
    extra = moved(a, b, pairs)
    assert all(a[i] == b[j] for i, j in extra)
    b_of = dict(pairs)
    b_of.update(extra)
    moved_a = {i for i, _ in extra}
    a_of = {j: i for i, j in b_of.items()}

    # Stream positions of each unit.
    def spans(s):
        out = {}
        for pos, (_, n, _) in enumerate(s):
            lo, _ = out.get(n, (pos, pos))
            out[n] = (lo, pos + 1)
        return out
    span_a, span_b = spans(sa), spans(sb)

    reports = []
    for n, (address, tokens) in enumerate(beirut):
        if n not in span_a:
            reports.append({"address": address, "words": 0, "matched": 0, "relation": "no words", "azami": [], "differences": []})
            continue
        lo, hi = span_a[n]
        hit = [(i, b_of[i]) for i in range(lo, hi) if i in b_of]
        row = {"address": address, "words": hi - lo, "matched": len(hit), "moved": sum(i in moved_a for i, _ in hit)}
        if not hit:
            row.update(relation="no parallel", azami=[], runs=[], differences=[{
                "at": sa[lo][2], "beirut": [tokens[sa[i][2]] for i in range(lo, hi)],
                "azami_unit": None, "azami_at": None, "azami": []}])
            reports.append(row)
            continue
        # Runs of this report's words that are consecutive in al-A'zami's order.
        runs = []
        for i, j in hit:
            if runs and j > runs[-1][-1][1] and not any(a_of.get(x, lo) < lo or a_of.get(x, lo) >= hi
                                                        for x in range(runs[-1][-1][1] + 1, j)):
                runs[-1].append((i, j))
            else:
                runs.append([(i, j)])
        diffs, parts = [], Counter()
        prev_i = lo
        for run in runs:
            for (i0, j0), (i1, j1) in zip([(None, None)] + run, run):
                gap_a = list(range(prev_i, i1))
                gap_b = list(range(j0 + 1, j1)) if j0 is not None else []
                if gap_a or gap_b:
                    diffs.append((gap_a, gap_b))
                prev_i = i1 + 1
            for _, j in run:
                parts[sb[j][1]] += 1
        if prev_i < hi:
            diffs.append((list(range(prev_i, hi)), []))
        # Unmatched A'zami words at the edges, inside units that hold no other report's words.
        first_j, last_j = runs[0][0][1], runs[-1][-1][1]
        j = first_j - 1
        lead = []
        while j >= 0 and j not in a_of and sb[j][1] == sb[first_j][1]:
            lead.append(j)
            j -= 1
        if lead and (j < 0 or sb[j][1] != sb[first_j][1]):
            lead.reverse()
            if diffs and diffs[0][0] and diffs[0][0][0] == lo and not diffs[0][1]:
                diffs[0] = (diffs[0][0], lead)
            else:
                diffs.insert(0, ([], lead))
        j = last_j + 1
        tail = []
        while j < len(sb) and j not in a_of and sb[j][1] == sb[last_j][1]:
            tail.append(j)
            j += 1
        if tail and (j >= len(sb) or sb[j][1] != sb[last_j][1]):
            if diffs and diffs[-1][0] and diffs[-1][0][-1] == hi - 1 and not diffs[-1][1]:
                diffs[-1] = (diffs[-1][0], tail)
            else:
                diffs.append(([], tail))
        out = []
        for gap_a, gap_b in diffs:
            d = {"at": sa[gap_a[0]][2] if gap_a else None,
                 "beirut": [beirut[n][1][sa[i][2]] for i in gap_a],
                 "azami_unit": azami[sb[gap_b[0]][1]][0] if gap_b else None,
                 "azami_at": sb[gap_b[0]][2] if gap_b else None,
                 "azami": [azami[sb[j][1]][1][sb[j][2]] for j in gap_b]}
            if gap_a and gap_a[0] == lo and not gap_b and all(key(t) in OPENING for t in d["beirut"]):
                d["kind"] = "opening formula"
            elif gap_a and not gap_b and QURAN.fullmatch(" ".join(d["beirut"])):
                d["kind"] = "Quran reference added in the Beirut file"
            elif gap_b and not gap_a and all(key(t) in YAHYA for t in d["azami"]) and any(key(t) == "يحيى" for t in d["azami"]):
                d["kind"] = "Yahya named as the speaker"
            out.append(d)
        row["azami"] = [{"unit": azami[u][0], "words": c, "of": span_b[u][1] - span_b[u][0]} for u, c in sorted(parts.items())]
        row["runs"] = [{"at": sa[run[0][0]][2], "unit": azami[sb[run[0][1]][1]][0], "unit_at": sb[run[0][1]][2],
                        "words": len(run)} for run in exact_runs(hit, sb)]
        row["relation"] = ("same words" if not out else "same words apart from formulas and references"
                           if all("kind" in d for d in out) else "differs")
        row["differences"] = out
        reports.append(row)

    units = []
    for u, (address, tokens) in enumerate(azami):
        if u not in span_b:
            units.append({"unit": address, "words": 0, "matched": 0, "beirut": []})
            continue
        lo, hi = span_b[u]
        c = Counter(beirut[sa[a_of[j]][1]][0] for j in range(lo, hi) if j in a_of)
        order = {r["address"]: k for k, r in enumerate(reports)}
        units.append({"unit": address, "words": hi - lo, "matched": sum(c.values()),
                      "beirut": [{"address": x, "words": c[x]} for x in sorted(c, key=order.get)]})

    rel = Counter(r["relation"] for r in reports)
    data = {
        "aligner": ALIGNER,
        "beirut": "openiti-0179MalikIbnAnas.Muwatta.Shamela0001699-ara1",
        "azami": "openiti-0179MalikIbnAnas.Muwatta.Shamela0028107-ara1",
        "key": "Arabic letters only; nothing else folded",
        "totals": {
            "beirut_words": len(a), "azami_words": len(b),
            "matched_in_order": len(pairs), "matched_out_of_order": len(extra),
            "beirut_unmatched": len(a) - len(b_of), "azami_unmatched": len(b) - len(b_of),
            "reports": dict(sorted(rel.items())),
            "differences": sum(len(r["differences"]) for r in reports),
            "azami_units_with_no_parallel": sum(1 for x in units if x["words"] and not x["matched"]),
        },
        "reports": reports,
        "azami_units": units,
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n", data


def main():
    text, data = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{OUT} is stale")
    else:
        OUT.write_text(text, encoding="utf-8")
    verify(json.loads(text))
    print(json.dumps({"totals": data["totals"], "verified": True, "written": "--check" not in sys.argv}, ensure_ascii=False))


if __name__ == "__main__":
    main()
