# Document consistency checker

A Python script that reads a set of documents about the same thing, such as a CV, a cover letter and an online profile, and runs two checks:

1. **Dissonance check.** Finds facts that contradict each other between the documents.
2. **Human check.** Flags wording that reads as machine-written.

## Why

When the same facts are written out in several places, they drift. One file gets a new end date, a rounded number or a reworded job title and the others do not. A reader who sees two versions trusts neither. This script finds those differences before a reader does.

## Try it

No installation is needed beyond Python 3.

```bash
python check_docs.py sample/config.json sample/cv.md sample/profile.md
```

```
DISSONANCE CHECK (2 files)
  CONFLICT Dates for "Northfield" differ: "March 2021 to June 2025" in cv.md, "March 2021 to May 2025" in profile.md
  CONFLICT Different numbers of "lesson sets": [300] in cv.md; [250] in profile.md
  CONFLICT More than one email address: sam.reyes@example.com in ['cv.md']; samreyes@example.com in ['profile.md']
  CONFLICT profile.md still says "supervised the site". An intern assists with supervision.
  NOTE     cv.md: "Northfield" (March 2021 to June 2025) overlaps "Delta Builders" (June to August 2021); be ready to explain

HUMAN CHECK
  cv.md: 0 flags in 41 words (0.0 per 1,000)
  profile.md: 3 flags in 52 words (57.7 per 1,000)
    line 3: AI vocabulary: 'leveraged'
    line 3: AI vocabulary: 'robust'
    line 4: stock transition: 'Moreover,'
```

The script exits with code 1 when it finds a conflict, so it can block a commit or a release.

It reads `.txt`, `.md`, `.html` and `.docx` files.

## What it checks

| Check | How it works |
|---|---|
| Dates | For each name in `date_anchors`, collects the date ranges written on the same line or the next line, and compares them across files. "2021 - 2025" agrees with "March 2021 to June 2025"; a different month or year is a conflict. |
| Overlaps | Two anchors whose date ranges overlap in one file are reported as a note, not a conflict. |
| Counts | For each noun in `counts`, collects the number written before it ("300+ lesson sets", "six senior textbooks") and reports files that give different numbers. |
| Email | Reports more than one email address across the files. |
| Banned phrases | Reports any file that still contains a phrase you have decided not to use. |
| Wording | Each `pick_one` group lists different names for the same thing. Using more than one is reported as a note. |
| Style | Em dashes, common AI vocabulary, filler phrases, stock transitions and "not only ... but also" framing, with line numbers. |

## Config

```json
{
  "date_anchors": ["Northfield", "Delta Builders"],
  "counts": ["lesson sets", "editions"],
  "banned_phrases": [{"phrase": "supervised the site", "why": "An intern assists with supervision."}],
  "pick_one": [["Quality Analyst", "QA Analyst"]]
}
```

## Limits

- It compares only what the config names. It does not understand meaning, so "led a team of five" and "worked alone" pass.
- A count is matched by its noun, so "134 duplicate items" and "450 tracking items" are reported as different numbers of "items". Use a more specific noun to avoid this.
- The style check is a word list. A clean result means none of the listed patterns appear, not that the text reads well.

## Tests

```bash
python -m unittest
```
