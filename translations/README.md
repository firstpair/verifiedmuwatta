# Translations

A new English and Russian translation of the Muwatta, made for this library from the Arabic of the Beirut printing in `index/books/`. It is a machine translation: the translator is Claude Fable 5.2, a language model. No scholar has reviewed it.

It is published under the same terms as the Arabic it derives from, [CC BY-NC-SA 4.0](../LICENSE.md).

## Why a new translation

No published translation could be copied. Aisha Bewley's and Muhammad Rahimuddin's English translations and the Harvard translation by Mohammad Fadel and Connell Monette are in copyright, and none states terms that allow redistribution. No complete Russian translation was found. None of them was used as a source here.

## Coverage

All 61 books: 1,891 reports and passages, in both languages, about 240,000 English and 197,000 Russian words with 982 translator's notes. Run `python3 scripts/translations.py` for the current count.

Book 1 was translated first, as a pilot. Books 2 to 61 were translated on 2026-12-24 in 92 pieces of up to 2,600 Arabic words, by 27 separate runs of the same model working from one written brief. Each run saw only its own pieces, so the wording of a rarer term or name can differ from one book to another. A sample of six reports was read against the Arabic afterwards; the rest has been checked for form only.

## Layout

`<language>/NN.json` holds one book:

- `title` and `chapters`: the translated headings, keyed by chapter number.
- `reports`: for each address, `text` (one translated paragraph for each Arabic paragraph), `notes` (the translator's notes) and `source_sha256` (the SHA-256 of the Arabic paragraphs the translation was made from, joined by a newline).

## Conventions

- The translation follows the Arabic sentence by sentence and keeps each chain of transmitters in full.
- The blessing on the Prophet is translated every time it occurs: "may Allah bless him and grant him peace", «да благословит его Аллах и приветствует».
- The five prayers are named by their times: dawn, noon, afternoon, sunset and night.
- The divine name is kept as "Allah" in English and «Аллах» in Russian, as in the Quran translations of the reader this library serves.
- Where the Beirut file keeps a printed page number or a metre label as a paragraph of its own, the translation keeps it in the same place, as "[p. 111]".
- A term kept in Arabic (mukatab, qirad, li'an) is explained in a note at its first use in a piece.
- Names are transliterated without diacritics. A name is a spelling, as in the Arabic. No person is identified.
- A word that the translator supplied, or a reading that the unvowelled Arabic leaves open, is recorded in a note on that report.
- Square brackets are used only where the Beirut file has them, such as a reference to the Quran.

## What is checked

`python3 scripts/translations.py --check` fails when an address, chapter or paragraph is missing or extra, when the Arabic of a report has changed since it was translated, when a translation holds text in the wrong script, or when the blessing on the Prophet occurs a different number of times in a paragraph and in its translation.

These are checks of form. Nothing checks that a translation is right, and the translations are not part of what Lean or AnTT verify.
