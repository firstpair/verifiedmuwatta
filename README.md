# Verified Muwatta

Machine-checked statements about the text of Malik ibn Anas's *Muwatta*, in Lean 4 and in AnTT.

The text is the transmission of Yahya ibn Yahya al-Laythi as transcribed in the [OpenITI corpus](https://github.com/OpenITI/0200AH), kept unchanged under [sources/openiti](sources/openiti). OpenITI licenses it CC BY-NC-SA 4.0, and this repository carries the same terms: see [LICENSE.md](LICENSE.md). The witness has no vowel marks.

| | Count |
| --- | --- |
| Books | 61 |
| Chapters | 702 |
| Numbered reports | 1,832 |
| Unnumbered passages, mostly Malik's own rulings | 59 |
| Tokens | 142,933 |
| Reports and passages with a wording theorem checked in Lean | 1,891 |
| Of those, accepted by both AnTT kernels | 1,891 |
| Book count theorems | 61 |
| Chain links, each with a theorem fixing its words and place | 2,936 |
| Statements arguing about chains of transmitters | 6 |
| Theorems in all | 4,894 |
| AnTT batches, all passed | 122 |
| Items each kernel checked | 600,511 |

A wording theorem is a transcription check. It says that the report at place *k* of a book is exactly a given list of tokens. A link theorem says that certain words stand at a certain place in a report. Neither says anything about meaning, about who a name refers to, or about whether a report is sound.

## What a proof here does and does not show

A proof shows that a statement follows from its definitions and premises. It does not certify that a report goes back to the person it names, that a chain of transmitters is unbroken, that this printing is the best text of the Muwatta, or any legal conclusion drawn from a report.

[Transmission.lean](VerifiedMuwatta/Transmission.lean) is the one argument so far. A chain in the Muwatta is a list of names: Malik, from one man, from another. The text fixes the list. That each man received the report from the next is a premise about the world. The module proves that with that premise the report reached the first name from the last, and shows with an invented three-person case that the written list alone does not give it. It makes no claim about which chains of the Muwatta are unbroken.

## Chains are leads, not identities

[index/chains.json](index/chains.json) nominates the chain at the head of each report: the runs of words between occurrences of the word for "from" after Malik's name. 1,522 reports open with a chain of one to five links. 194 say the report "reached" Malik with no chain, 162 have Malik speaking or reporting with no chain, and 13 do not name him in the opening.

A link is a spelling. There are 526 distinct ones. "His father" depends on the link before it, and bare names such as Nafi are shared between people. No identity has been reviewed, and the extractor has been spot-checked on a sample, not audited report by report. Each link theorem proves only that the words are where the chain file says.

## Addresses

`book.number`, as printed, for example `9.74`. Five numbers are printed more than once (20.13, 20.48, 21.49, 31.14, 31.37) and get a letter: `20.13a`. Text under a chapter heading with no printed number, mostly Malik's own rulings, is `book.cCHAPTER.uORDER`. In Lean, `9.74` is `Muwatta.B09.r74` and `20.c5.u2` would be `Muwatta.B20.c5u2`.

## Layout

| Path | Contents |
| --- | --- |
| `sources/openiti/` | Four OpenITI versions of the Muwatta at a pinned revision, byte for byte, with [manifest.json](sources/openiti/manifest.json): hashes, printed editions, scans, import commands. The working witness is `Shamela0001699` |
| `index/inventory.json` | Books, chapters, counts and the numbering anomalies |
| `index/books/NN.json` | Each report: address, printed number, chapter, printed page, witness lines, paragraphs |
| `index/chains.json` | The nominated chain of each report, each link with its token span |
| `VerifiedMuwatta/Text/B01.lean` … `B61.lean` | Generated. Each report as a list of tokens and a theorem fixing it at its place in the book |
| `VerifiedMuwatta/Links/B01.lean` … | Generated. One theorem per chain link |
| `VerifiedMuwatta/Chain.lean`, `Transmission.lean` | What a link states, and the argument about written chains |
| `statements/` | One row per public theorem: title, source lines in the witness, note, premises |
| `AnTT/` | The AnTT sources the kernels read, a manifest per batch and the replay tools. See [AnTT/README.md](AnTT/README.md) |
| `scripts/` | Parser, chain reader, Lean generator, exporter and the Lean to AnTT batch runner |

## Check it yourself

Lean, on a Mac or Linux machine with [elan](https://github.com/leanprover/elan):

```sh
python3 scripts/parse.py --check        # the index is what the witness produces, letter for letter
python3 scripts/chains.py --check       # the chain file is what the index produces
python3 scripts/build_lean.py --check   # the generated modules and rows are what the index produces
lake build                              # Lean 4.35.0 checks all 124 modules
python3 scripts/export.py > .lake/statements.json   # every theorem is registered, axioms audited
python3 AnTT/audit.py                   # reports decode to the witness; short statements match the translator
```

AnTT, on Linux with `antt` and `antt-core` from Rattle revision 3237c14 on PATH:

```sh
python3 AnTT/replay.py B09              # one batch, both kernels at once
python3 AnTT/replay.py --all --jobs 3 > replay.jsonl
```

## Not done

- No comparison with OpenITI's other Yahya version, with the transmissions of Abu Mus'ab and al-Shaybani (all three are under `sources/openiti`), or with the page scans.
- No name index. The chain links are unreviewed spellings.
- No translation and no reader.
- The files were taken from OpenITI's GitHub repository at the pinned revision. They have not been compared byte for byte with the Zenodo release archive on which the licence is stated.
