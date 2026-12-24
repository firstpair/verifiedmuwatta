# Handoff

State on 2026-12-23 (America/Los_Angeles), Capitola.

- Witness: OpenITI `0179MalikIbnAnas.Muwatta.Shamela0001699-ara1` at OpenITI/0200AH revision `2ed08acc15faa3f8211023528b4d9732b4483db3`, SHA-256 `1402840d20bf094e127d75450d0e77df82ca2f056c9c426300f6758a3ca1d3fb`. CC BY-NC-SA 4.0.
- Second witness: OpenITI `0179MalikIbnAnas.Muwatta.Shamela0028107-ara1` (al-A'zami's edition), same revision, SHA-256 `1304b951c657f5f69b66051fd9d60be0faafed9d47a9c49da650c7ae629ca34b`. Parsed by `scripts/parse_azami.py` into 2,948 units in 58 books, aligned by `scripts/align.py` into `index/alignment.json`.
- Lean 4.35.0 builds 182 modules natively on Capitola. 7,900 theorems: 4,958 text, 2,936 link, 6 argument.
- AnTT: 180 of 180 batches pass both kernels, in the translator's form (`AnTT/translated`) and in the readable form (`AnTT/batches`). `AnTT/replay.jsonl` is a clean replay of the readable form. `python3 AnTT/audit.py` passes.
- Worker: Docker container `muwatta-antt` on Capitola, volume `verifiedmuwatta-work`, image `verifiedquran-antt:lean4.35.0-3237c14`. `scripts/worker.sh up|sync|run`. Results come back with `docker exec muwatta-antt tar -C /work/src -cf - AnTT/translated AnTT/batches AnTT/store AnTT/theorems.json AnTT/summary.json | tar -xf -`.
- Reader: `quran.town/muwatta`, built in the private `firstpair/qurantown` checkout (`~/src/quran`) by `scripts/muwatta_data.py` from a committed checkout of this repository.

## Notes for the next change

- The readable rewrite takes seconds for a text or link batch and about half an hour for `Transmission` (574 trial elaborations). An inductive proposition in an argument module makes it far slower: `Reaches` is stated without one for that reason.
- The translator writes a camel-case name with underscores (`oneHearing` became `one_hearing`), and `AnTT/collect.py` then cannot find it. Name definitions in lower case or with underscores.
- Twelve text modules set `maxRecDepth`, for books with a report over 400 tokens or more than 200 reports. The al-A'zami modules set it above 100 units or 300 tokens, because three books of 139 to 177 units failed without it.
- Order of generation: `parse.py`, `parse_azami.py`, `chains.py`, `align.py`, `build_azami.py`, `build_lean.py`. The last writes the root import file and reads the al-A'zami inventory for it.
- The OpenITI file of al-A'zami's edition wraps lines inside a mark (`[ش:` at a line end, `35]` on the next), so marks are taken out per paragraph, not per line. One heading (3455) has its number on the line before it.
- The aligner drops a match of one or two words in a unit that otherwise belongs elsewhere, then looks for unmatched runs of six or more words out of order. Report 23.3 is the one large moved passage.
- A numbered unit is what the edition prints under one number. Some hold more than one report (9.40 has two openings).

## Not done

- A reading of the 3,530 differences of wording between the two printings, and a statement in Lean of what the alignment says. Comparison with the other two transmissions and with the page scans.
- Name identities for the 526 link spellings. An audit of `scripts/chains.py` report by report.
- A review of the translation. No published English or Russian translation has reuse terms, so on 2026-12-23 the user chose a new machine translation into both, kept under `translations/` and checked by `scripts/translations.py`. All 61 books were done by 2026-12-24. No scholar has reviewed it, and terms were not harmonised across books (Russian has both «Шам» and «Сирия», for one).
- The parser leaves residue that the translators met: 13 chapter headings carry a markup token such as `ms076`, a few reports hold a printed page number as a paragraph of its own (5.18, 20.255, 21.41, 31.77), 49.15 has a stray numeral, and 36.c40.u1 is the first word of the next report's chain. Fixing these changes the index and so the Lean and AnTT text statements of those books.
- A byte comparison of the witness files with the Zenodo release archive.
