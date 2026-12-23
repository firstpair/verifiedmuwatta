# Handoff

State on 2026-12-23 (America/Los_Angeles), Capitola.

- Witness: OpenITI `0179MalikIbnAnas.Muwatta.Shamela0001699-ara1` at OpenITI/0200AH revision `2ed08acc15faa3f8211023528b4d9732b4483db3`, SHA-256 `1402840d20bf094e127d75450d0e77df82ca2f056c9c426300f6758a3ca1d3fb`. CC BY-NC-SA 4.0.
- Lean 4.35.0 builds 124 modules natively on Capitola. 4,894 theorems: 1,952 text, 2,936 link, 6 argument.
- AnTT: 122 of 122 batches pass both kernels, in the translator's form (`AnTT/translated`) and in the readable form (`AnTT/batches`). `AnTT/replay.jsonl` is a clean replay of the readable form. `python3 AnTT/audit.py` passes.
- Worker: Docker container `muwatta-antt` on Capitola, volume `verifiedmuwatta-work`, image `verifiedquran-antt:lean4.35.0-3237c14`. `scripts/worker.sh up|sync|run`. Results come back with `docker exec muwatta-antt tar -C /work/src -cf - AnTT/translated AnTT/batches AnTT/store AnTT/theorems.json AnTT/summary.json | tar -xf -`.
- Reader: `quran.town/muwatta`, built in the private `firstpair/qurantown` checkout (`~/src/quran`) by `scripts/muwatta_data.py` from a committed checkout of this repository.

## Notes for the next change

- The readable rewrite takes seconds for a text or link batch and about half an hour for `Transmission` (574 trial elaborations). An inductive proposition in an argument module makes it far slower: `Reaches` is stated without one for that reason.
- The translator writes a camel-case name with underscores (`oneHearing` became `one_hearing`), and `AnTT/collect.py` then cannot find it. Name definitions in lower case or with underscores.
- Twelve text modules set `maxRecDepth`, for books with a report over 400 tokens or more than 200 reports.
- A numbered unit is what the edition prints under one number. Some hold more than one report (9.40 has two openings).

## Not done

- Comparison with the other OpenITI versions and with the page scans.
- Name identities for the 526 link spellings. An audit of `scripts/chains.py` report by report.
- English. No translation with clear reuse terms was found.
- A byte comparison of the witness files with the Zenodo release archive.
