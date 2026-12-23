"""Check a set of documents for facts that contradict each other and for signs of machine-written text.

Usage:
    python check_docs.py config.json file1 file2 ...

Reads .txt, .md, .html and .docx files. Standard library only.
Exits with code 1 when a contradiction or a banned phrase is found.
"""
import html
import json
import re
import sys
import zipfile
from pathlib import Path

MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]
MONTH_RE = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|" \
           r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
SEP_RE = r"\s*(?:to|until|–|—|-)\s*"
# "May 2022 to December 2026", "2022 – 2026", "May 2022 - present"
RANGE_RE = re.compile(rf"(?:\b({MONTH_RE})\s+)?\b(\d{{4}}){SEP_RE}(?:({MONTH_RE})\s+)?(\d{{4}}|present|now)\b", re.I)
# "July to September 2022"
SAME_YEAR_RE = re.compile(rf"\b({MONTH_RE}){SEP_RE}({MONTH_RE})\s+(\d{{4}})\b", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}

STYLE_PATTERNS = [
    ("em dash", r"—"),
    ("AI vocabulary", r"\b(?:delve[sd]?|leverag(?:e|es|ed|ing)|seamless(?:ly)?|robust|tapestry|testament|pivotal|"
                      r"foster(?:s|ed|ing)?|showcas(?:e|es|ed|ing)|underscor(?:e|es|ed|ing)|ever-evolving|"
                      r"cutting-edge|game-chang(?:er|ing)|synerg(?:y|ies)|holistic|passionate|spearhead(?:ed|ing)?)\b"),
    ("filler phrase", r"\b(?:it is (?:important|worth) (?:to note|noting)|in order to|in today's|"
                      r"at the end of the day|when it comes to|plays? a (?:key|crucial|vital) role)\b"),
    ("stock transition", r"(?:^|(?<=[.!?]\s))(?:Moreover|Furthermore|Additionally|In conclusion|Overall),"),
    ("not-only framing", r"\bnot (?:only|just)\b[^.]{0,80}\bbut(?: also)?\b"),
]


def read_text(path):
    """Return the plain text of a .txt, .md, .html or .docx file."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        xml = re.sub(r"</w:p>|<w:br/>", "\n", xml)
        return html.unescape(re.sub(r"<[^>]+>", "", xml))
    text = path.read_text(encoding="utf-8")
    if suffix in (".html", ".htm"):
        text = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", text)
        text = re.sub(r"(?i)</(?:p|div|li|h\d|tr|section|br)>|<br\s*/?>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return text


def month_number(word):
    if not word:
        return None
    key = word.lower().rstrip(".")[:3]
    return next(i + 1 for i, m in enumerate(MONTHS) if m.startswith(key))


def find_ranges(text):
    """Return date ranges as ((start_year, start_month), (end_year, end_month), original text).

    A missing month is None. An open end ("present") has year 9999.
    """
    found = []
    for m in RANGE_RE.finditer(text):
        end = m.group(4).lower()
        end_year = 9999 if end in ("present", "now") else int(end)
        found.append(((int(m.group(2)), month_number(m.group(1))), (end_year, month_number(m.group(3))), m.group(0)))
    for m in SAME_YEAR_RE.finditer(text):
        year = int(m.group(3))
        found.append(((year, month_number(m.group(1))), (year, month_number(m.group(2))), m.group(0)))
    return found


def same_range(a, b):
    """Two ranges agree when the years match and the months match wherever both give one."""
    for (ya, ma), (yb, mb) in ((a[0], b[0]), (a[1], b[1])):
        if ya != yb or (ma and mb and ma != mb):
            return False
    return True


def overlaps(a, b):
    start = lambda r: (r[0][0], r[0][1] or 1)
    end = lambda r: (r[1][0], r[1][1] or 12)
    return start(a) <= end(b) and start(b) <= end(a)


def anchored_ranges(text, anchor):
    """Date ranges on a line that mentions the anchor, or on the line after it."""
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines):
        if anchor.lower() in line.lower():
            for r in find_ranges(line) or find_ranges(lines[i + 1] if i + 1 < len(lines) else ""):
                if not any(r[2] == f[2] for f in found):
                    found.append(r)
    return found


def find_counts(text, noun):
    """Numbers stated just before a noun, such as '450+ lesson sets' or 'six senior textbooks'."""
    # The lookbehind skips the end of a range such as "Years 7 to 10 textbooks".
    pattern = re.compile(rf"(?<!to )(?<![–-])\b(\d[\d,]*|{'|'.join(NUMBER_WORDS)})\+?\s+(?:[a-z-]+\s+){{0,2}}?{re.escape(noun)}\b", re.I)
    out = set()
    for m in pattern.finditer(text):
        raw = m.group(1).lower().replace(",", "")
        out.add(NUMBER_WORDS.get(raw, int(raw) if raw.isdigit() else None))
    out.discard(None)
    return out


def check_facts(texts, config):
    """Compare the documents with each other. Returns (problems, notes)."""
    problems, notes = [], []

    for anchor in config.get("date_anchors", []):
        seen = [(name, r) for name, text in texts.items() for r in anchored_ranges(text, anchor)]
        for i, (name_a, a) in enumerate(seen):
            for name_b, b in seen[i + 1:]:
                if not same_range(a, b):
                    problems.append(f'Dates for "{anchor}" differ: "{a[2]}" in {name_a}, "{b[2]}" in {name_b}')
    problems = list(dict.fromkeys(problems))

    anchors = config.get("date_anchors", [])
    for name, text in texts.items():
        per_anchor = {a: anchored_ranges(text, a) for a in anchors}
        for i, a in enumerate(anchors):
            for b in anchors[i + 1:]:
                for ra in per_anchor[a]:
                    for rb in per_anchor[b]:
                        if ra[2] != rb[2] and overlaps(ra, rb):
                            notes.append(f'{name}: "{a}" ({ra[2]}) overlaps "{b}" ({rb[2]}); be ready to explain')

    for noun in config.get("counts", []):
        per_file = {name: find_counts(text, noun) for name, text in texts.items()}
        values = set().union(*per_file.values())
        if len(values) > 1:
            detail = "; ".join(f"{sorted(v)} in {n}" for n, v in per_file.items() if v)
            problems.append(f'Different numbers of "{noun}": {detail}')

    emails = {}
    for name, text in texts.items():
        for e in EMAIL_RE.findall(text):
            emails.setdefault(e.lower(), []).append(name)
    if len(emails) > 1:
        problems.append("More than one email address: " + "; ".join(f"{e} in {sorted(set(n))}" for e, n in emails.items()))

    for item in config.get("banned_phrases", []):
        for name, text in texts.items():
            if item["phrase"].lower() in text.lower():
                problems.append(f'{name} still says "{item["phrase"]}". {item.get("why", "")}'.strip())

    for group in config.get("pick_one", []):
        used = {p: [n for n, t in texts.items() if p.lower() in t.lower()] for p in group}
        used = {p: n for p, n in used.items() if n}
        if len(used) > 1:
            notes.append("Mixed wording: " + "; ".join(f'"{p}" in {n}' for p, n in used.items()))
    return problems, notes


def check_style(text):
    """Return (label, line number, matched text) for each sign of machine-written text."""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        for label, pattern in STYLE_PATTERNS:
            for m in re.finditer(pattern, line, re.I if label != "stock transition" else 0):
                hits.append((label, number, m.group(0).strip()))
    return hits


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    config = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    paths = [Path(p) for p in argv[2:]]
    names = [p.name for p in paths]
    # Files with the same name in different folders are shown with their folder.
    texts = {(p.name if names.count(p.name) == 1 else str(p)): read_text(p) for p in paths}

    problems, notes = check_facts(texts, config)
    print(f"DISSONANCE CHECK ({len(texts)} files)")
    for p in problems:
        print("  CONFLICT", p)
    for n in notes:
        print("  NOTE    ", n)
    if not problems and not notes:
        print("  No contradictions found.")

    print("\nHUMAN CHECK")
    for name, text in texts.items():
        hits = check_style(text)
        words = max(len(text.split()), 1)
        print(f"  {name}: {len(hits)} flags in {words} words ({1000 * len(hits) / words:.1f} per 1,000)")
        for label, line, match in hits:
            print(f"    line {line}: {label}: {match!r}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
