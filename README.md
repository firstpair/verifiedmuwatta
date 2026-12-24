# Verified Muwatta

Machine-checked statements about the text of Malik ibn Anas's *Muwatta*, in Lean 4 and in AnTT.

The text is the transmission of Yahya ibn Yahya al-Laythi as transcribed in the [OpenITI corpus](https://github.com/OpenITI/0200AH), kept unchanged under [sources/openiti](sources/openiti). Two printings are here: the two-volume Beirut printing of 1985, which gives the addresses, and Muhammad Mustafa al-A'zami's edition of 2004, aligned with it word by word. OpenITI licenses it CC BY-NC-SA 4.0, and this repository carries the same terms: see [LICENSE.md](LICENSE.md). The witness has no vowel marks.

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
| Units of al-A'zami's edition with a wording theorem, in Lean and both AnTT kernels | 2,948 |
| Book count theorems for al-A'zami's edition | 58 |
| Theorems in all | 7,900 |
| AnTT batches, all passed | 180 |
| Items each kernel checked | 895,369 |

A wording theorem is a transcription check. It says that the report at place *k* of a book is exactly a given list of tokens. A link theorem says that certain words stand at a certain place in a report. Neither says anything about meaning, about who a name refers to, or about whether a report is sound.

## What a proof here does and does not show

A proof shows that a statement follows from its definitions and premises. It does not certify that a report goes back to the person it names, that a chain of transmitters is unbroken, that this printing is the best text of the Muwatta, or any legal conclusion drawn from a report.

[Transmission.lean](VerifiedMuwatta/Transmission.lean) is the one argument so far. A chain in the Muwatta is a list of names: Malik, from one man, from another. The text fixes the list. That each man received the report from the next is a premise about the world. The module proves that with that premise the report reached the first name from the last, and shows with an invented three-person case that the written list alone does not give it. It makes no claim about which chains of the Muwatta are unbroken.

## Chains are leads, not identities

[index/chains.json](index/chains.json) nominates the chain at the head of each report: the runs of words between occurrences of the word for "from" after Malik's name. 1,522 reports open with a chain of one to five links. 194 say the report "reached" Malik with no chain, 162 have Malik speaking or reporting with no chain, and 13 do not name him in the opening.

A link is a spelling. There are 526 distinct ones. "His father" depends on the link before it, and bare names such as Nafi are shared between people. No identity has been reviewed, and the extractor has been spot-checked on a sample, not audited report by report. Each link theorem proves only that the words are where the chain file says.

## Two printings, aligned

| Witness | Printing | Units | Tokens |
| --- | --- | --- | --- |
| `Shamela0001699` | Dar Ihya al-Turath al-Arabi, Beirut, 1985, two volumes | 1,891 reports and passages in 61 books | 142,933 |
| `Shamela0028107` | Muhammad Mustafa al-A'zami, Zayed Foundation, Abu Dhabi, 2004 | 2,948 units in 58 books | 140,005 |

Both print the transmission of Yahya ibn Yahya. Al-A'zami's edition was made from manuscripts and is the one OpenITI marks as primary. It numbers headings and text in one sequence from 1 to 3,676, cuts the text into smaller units, and gives a hadith its own second number. The OpenITI file carries the edition's footnote calls and manuscript folio marks, but not the footnotes. [scripts/parse_azami.py](scripts/parse_azami.py) reads only the text between the editor's introduction and his dictionary of narrators, and takes out 4,431 footnote calls, 1,042 folio marks and 126 Quran references, recording each beside its unit. The editor's square brackets around words stay.

[index/alignment.json](index/alignment.json) pairs the two word by word. Words are compared by their Arabic letters only, so punctuation and brackets do not count and nothing else is folded.

| | Count |
| --- | --- |
| Words in the Beirut printing | 141,750 |
| Of those, found in al-A'zami's text in the same order | 133,376 |
| Found in another place | 84 |
| Not found | 8,290 |
| Words of al-A'zami's text with no match | 4,438 |
| Beirut reports with the same words | 7 |
| The same words apart from opening formulas and references | 710 |
| Differing somewhere | 1,173 |
| With no parallel | 1 |
| Differences listed | 5,586 |
| Units of al-A'zami's text with no parallel, all of them book openings and closings | 59 |

Of the 5,586 differences, 1,757 are the Beirut printing's opening formula ("he told me, from"), 192 are places where al-A'zami's text names Yahya as the speaker, and 107 are Quran references that the Beirut file adds in brackets. The other 3,530 are differences of wording, of which the most common are a dropped or added "he said" and "Malik said".

The alignment is made by a program. A second routine in the same script, which does not use the matcher, checks every row against both parsed texts: each matched run is the same words on both sides, no word is used twice, each difference quotes its witness, and runs and differences together account for every word of every Beirut report. Lean does not check the alignment. No one has read the differences, and neither printing has been compared with its page scans.

In Lean, unit 581 of al-A'zami's edition is `Muwatta.Azami.K04.u581`, in the module of the edition's fourth book, and unnumbered text under heading 749 is `Muwatta.Azami.K11.h749u1`.

## Addresses

`book.number`, as printed, for example `9.74`. Five numbers are printed more than once (20.13, 20.48, 21.49, 31.14, 31.37) and get a letter: `20.13a`. Text under a chapter heading with no printed number, mostly Malik's own rulings, is `book.cCHAPTER.uORDER`. In Lean, `9.74` is `Muwatta.B09.r74` and `20.c5.u2` would be `Muwatta.B20.c5u2`.

## Layout

| Path | Contents |
| --- | --- |
| `sources/openiti/` | Four OpenITI versions of the Muwatta at a pinned revision, byte for byte, with [manifest.json](sources/openiti/manifest.json): hashes, printed editions, scans, import commands. The working witness is `Shamela0001699` and the second is `Shamela0028107` |
| `index/inventory.json` | Books, chapters, counts and the numbering anomalies |
| `index/books/NN.json` | Each report: address, printed number, chapter, printed page, witness lines, paragraphs |
| `index/azami/` | Al-A'zami's edition: inventory with headings, and each unit with its numbers, page mark, witness lines, paragraphs and the marks taken out |
| `index/alignment.json` | The word-by-word pairing of the two printings, with every difference |
| `index/chains.json` | The nominated chain of each report, each link with its token span |
| `VerifiedMuwatta/Text/B01.lean` … `B61.lean` | Generated. Each report as a list of tokens and a theorem fixing it at its place in the book |
| `VerifiedMuwatta/Azami/K01.lean` … `K58.lean` | Generated. Each unit of al-A'zami's edition as a list of tokens and a theorem fixing it at its place |
| `VerifiedMuwatta/Links/B01.lean` … | Generated. One theorem per chain link |
| `VerifiedMuwatta/Chain.lean`, `Transmission.lean` | What a link states, and the argument about written chains |
| `statements/` | One row per public theorem: title, source lines in the witness, note, premises |
| `AnTT/` | The AnTT sources the kernels read, a manifest per batch and the replay tools. See [AnTT/README.md](AnTT/README.md) |
| `scripts/` | Parsers for both printings, aligner, chain reader, Lean generators, exporter and the Lean to AnTT batch runner |

## Check it yourself

Lean, on a Mac or Linux machine with [elan](https://github.com/leanprover/elan):

```sh
python3 scripts/parse.py --check        # the index is what the witness produces, letter for letter
python3 scripts/chains.py --check       # the chain file is what the index produces
python3 scripts/parse_azami.py --check  # the same for al-A'zami's edition
python3 scripts/align.py --check        # the alignment is what the two indexes produce, and every row holds
python3 scripts/build_lean.py --check   # the generated modules and rows are what the index produces
python3 scripts/build_azami.py --check  # the same for al-A'zami's edition
lake build                              # Lean 4.35.0 checks all 182 modules
python3 scripts/export.py > .lake/statements.json   # every theorem is registered, axioms audited
python3 AnTT/audit.py                   # reports decode to the witness; short statements match the translator
python3 scripts/translations.py --check # each translated report is tied to the Arabic it was made from
```

AnTT, on Linux with `antt` and `antt-core` from Rattle revision 3237c14 on PATH:

```sh
python3 AnTT/replay.py B09              # one batch, both kernels at once
python3 AnTT/replay.py --all --jobs 3 > replay.jsonl
```

## Not done

- The differences between the two printings are listed and not read. No comparison with the transmissions of Abu Mus'ab and al-Shaybani (both are under `sources/openiti`), or with the page scans of either printing.
- The Beirut file names no editor in its header. The footnotes of al-A'zami's edition, where he gives his manuscript readings, are not in the OpenITI file.
- No name index. The chain links are unreviewed spellings.
- The English and Russian translation under `translations/` covers all 61 books. It is a machine translation that no scholar has reviewed, and nothing checks that it is right. See [translations/README.md](translations/README.md). The reader is at quran.town/muwatta.
- The files were taken from OpenITI's GitHub repository at the pinned revision. They have not been compared byte for byte with the Zenodo release archive on which the licence is stated.
