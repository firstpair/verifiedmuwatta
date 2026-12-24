# Terms

The Arabic text here is from the OpenITI corpus:

> Nigst, Romanov, Savant, Seydi, Verkinderen and others. *OpenITI: a Machine-Readable Corpus of Islamicate Texts*, release 2025.1.9. doi:[10.5281/zenodo.17767721](https://doi.org/10.5281/zenodo.17767721)

OpenITI publishes it under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International licence ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode)).

Everything in this repository is offered under the same licence. That covers the witness files under `sources/openiti`, which are unchanged, and what is derived from them: the parsed reports and chain file under `index`, the Lean modules under `VerifiedMuwatta`, the statement rows and the AnTT sources under `AnTT`. The scripts and the hand-written Lean modules are under it too, so that the whole can be reused on one set of terms.

In short: you may copy and adapt this for non-commercial purposes, you must credit OpenITI and this repository and say what you changed, and what you build from it must carry the same licence. The licence text is the authority, not this summary.

Changes made to the OpenITI text: the working witness is divided into books, chapters and reports, and OpenITI's markup (line prefixes, page markers, milestone tags) is removed from the derived files. No letter of the text is changed. `scripts/parse.py --check` confirms that every Arabic letter of the witness is in exactly one report or heading. The second witness, al-A'zami's edition, is read only between the editor's introduction and his dictionary of narrators, and is divided into its numbered units. Besides OpenITI's markup, the edition's page marks, footnote calls, manuscript folio marks and Quran references are removed from the derived files and recorded beside each unit in `index/azami`. No letter is changed there either. `index/alignment.json` is a new comparison of the two witnesses made for this repository.

The English and Russian under `translations` are a new machine translation of the Beirut text, made for this repository and offered under the same licence. No published translation was copied.
