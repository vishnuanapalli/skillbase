#!/usr/bin/env python3
"""Check the form of a finished research answer (markdown).

  check_report.py REPORT.md [--pages DIR]      (reads stdin when the file is `-` or left out)

A helper, not a judge. It checks what a script can count:

  R1  a `Depth:` line (quick, standard or deep) sits above the first `##` heading
  R2  `## Answer` is the first section, has a `How sure:` line, and is under its word cap
  R3  each key claim cites enough sources for the depth (one is enough when marked `(origin)`),
      and any quote has 3 to 25 words (fewer if it holds a number) and comes from a cited source
  R4  each source line has a title, a locator, a published date and the date it was read
  R5  every source cited is listed, and every source listed is cited
  R6  `How sure: High` is not used while a key claim is marked `(unconfirmed)`
  R7  the counts stay under the depth's caps: sources, key claims, words
  R8  with --pages DIR: each quote is found in the saved copy of its source, when one is saved
  R9  the last line is `The hole:` and the biggest thing not found, 25 words at most. `none that
      matters` is allowed, unless a key claim is marked `(unconfirmed)` or nothing was found

It warns, without failing, on a missing quote at standard or deep, on a key claim whose sources
share one site, on `High` with nothing stronger than one source, and on a read date after today.

It cannot tell whether a source is real, was opened, or says what the claim says. A PASS means
the form is sound, so a person can check the claims quickly. It does not mean they are true.

Caps by depth:           quick   standard   deep
  sources listed           5        12       25
  key claims               3         6       10
  sources per key claim    1         2        2
  quote on a key claim     no    if exact words exist
  words in `## Answer`    80       150      250
  words above Sources    250       800     2000

Shapes it reads:
  - K1 [S1][S2] The claim in one sentence. | S1: "words copied from S1"
  - K2 [S3] (unconfirmed) A claim only one source supports. | S3: "words copied from S3"
  - S1 | Title | https://site.example/page | published 2026-03-10 | read 2026-12-23 | note
  The hole: no price for teams over 50.
A locator is an http(s) URL, `file:<path>` or `pasted:<label>`. `published` takes a year, a
month, a day, or `undated`. The note is optional. Text inside ``` or ~~~ fences is ignored.

Exit codes: 0 = no rule broken (warnings may print). 1 = a rule is broken. 2 = the command is
wrong. 3 = the report is missing, empty or not text.

Standard library only. Reads files and writes nothing. Python 3.8+.
"""
import argparse
import datetime
import html
import os
import re
import sys
from urllib.parse import urlsplit

EXIT_BROKEN, EXIT_USAGE, EXIT_REPORT = 1, 2, 3
CAPS = {
    "quick": {"sources": 5, "claims": 3, "per_claim": 1, "quote": False, "answer": 80, "body": 250},
    "standard": {"sources": 12, "claims": 6, "per_claim": 2, "quote": True, "answer": 150, "body": 800},
    "deep": {"sources": 25, "claims": 10, "per_claim": 2, "quote": True, "answer": 250, "body": 2000},
}
QUOTE_WORDS = (3, 25)
HOLE_WORDS = 25
PAGE_TYPES = (".txt", ".md", ".html", ".htm")
CLAIM_SHAPE = '`- K1 [S1][S2] Claim. | S1: "words copied from S1"`'
SOURCE_SHAPE = "`- S1 | Title | https://... | published 2026-03-10 | read 2026-12-23`"

HEADING = re.compile(r"^##\s+(.+?)\s*:?\s*#*\s*$")
DEPTH = re.compile(r"^\s*(?:\*\*)?Depth:(?:\*\*)?\s*\**(\w+)", re.I)
HOW_SURE = re.compile(r"^\s*(?:\*\*)?How sure:(?:\*\*)?\s*\**(\w+)", re.I)
# Scripts written without spaces (Thai, Lao, Burmese, Khmer, Japanese, Chinese): two letters count as a word.
UNSPACED = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
HOLE = re.compile(r"^\W*The hole\W*:\s*(.*)$", re.I)
NO_HOLE = re.compile(r"^\W*none(?: that matters)?\W*$", re.I)
NONE_FOUND = re.compile(r"^- none found\b", re.I)
CITE = re.compile(r"\[(S\d+)\]")
# `[S1, S2]`, `[S1-S3]` and `[S1 S2]` look like citations but would be missed, so they fail.
BAD_CITE = re.compile(r"\[S\d+\s*[,;\u2013\u2014 -]\s*S?\d+[^\]]*\]")
CLAIM = re.compile(r"^- (K\d+)\b\s*(.*)$")
CLAIM_BODY = re.compile(r"^((?:\[S\d+\]\s*)+)(\((?:unconfirmed|origin)\)\s*)?(.*)$", re.I)
# Straight, English, German, French and East Asian marks. Only the first quote on a claim is checked.
QUOTE = re.compile(r"^(.*?)\s*\|\s*(S\d+):\s*[\"\u201c\u201d\u201e\u00ab\u300c]\s*(.+?)"
                   r"\s*[\"\u201c\u201d\u00bb\u300d][\s.]*(?:\|\s*S\d+:.*)?$")
PUBLISHED = re.compile(r"^published\s+(undated|\d{4}(?:-\d{2}(?:-\d{2})?)?)$", re.I)
READ = re.compile(r"^read\s+(\d{4}-\d{2}-\d{2})$", re.I)
# Country domains where the owner's name is the third label from the right (bbc.co.uk).
SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "or", "ne", "go"}
PUNCT = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
         "\u00a0": " "}


class ReportError(Exception):
    """The report cannot be read at all."""


def count_words(text):
    """A word is anything between spaces that holds a letter or a digit. See UNSPACED for the rest."""
    unspaced = len(UNSPACED.findall(text))
    spaced = UNSPACED.sub(" ", text)
    return sum(1 for token in spaced.split() if any(ch.isalnum() for ch in token)) + (unspaced + 1) // 2


def split_sections(text):
    """Return (preamble lines, [(heading, lines)]) with fenced code removed."""
    preamble, sections, current, fenced = [], [], None, False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING.match(line)
        if match:
            current = (match.group(1).strip(), [])
            sections.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current[1].append(line)
    return preamble, sections


def take_hole(text, problems):
    """Cut the hole off the end. Returns (the text above it, what it says), or (text, None) without one."""
    lines = text.rstrip().splitlines()
    match = HOLE.match(lines[-1]) if lines else None
    if match:
        said = match.group(1)
        words = count_words(said)
        if words == 0:
            problems.append("R9 `The hole:` says nothing. Name the biggest gap, or write `none that matters`")
        elif words > HOLE_WORDS:
            problems.append("R9 `The hole:` has %d words. Keep it to %d" % (words, HOLE_WORDS))
        return "\n".join(lines[:-1]), said
    if any(HOLE.match(line) for line in lines):
        problems.append("R9 `The hole:` must be the last line, after the sources, on one line")
    else:
        problems.append("R9 the last line must be `The hole: <the biggest thing you could not find>`, "
                        "or `The hole: none that matters.`")
    return text, None


def find_section(sections, name):
    for heading, lines in sections:
        if heading.lower() == name:
            return lines
    return None


def valid_day(value):
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def valid_published(value):
    if value.lower() == "undated":
        return True
    parts = value.split("-")
    if len(parts) == 3:
        return valid_day(value)
    return len(parts) == 1 or 1 <= int(parts[1]) <= 12


def locator_problem(locator):
    """Return None when the locator is usable, else what is wrong with it."""
    low = locator.lower()
    for prefix in ("file:", "pasted:"):
        if low.startswith(prefix):
            return None if locator[len(prefix):].strip() else "nothing after `%s`" % prefix
    if any(ch.isspace() for ch in locator):
        return "a locator has no spaces"
    try:
        parts = urlsplit(locator)
        host = parts.hostname
    except ValueError:
        return "not a URL"
    if parts.scheme.lower() not in ("http", "https") or not host:
        return "not an http(s) URL, `file:<path>` or `pasted:<label>`"
    if "." not in host and host != "localhost":
        return "the URL has no site name"
    return None


def site_of(locator):
    """The site a URL belongs to, as far as its name shows. None for files and pasted text."""
    if not locator.lower().startswith(("http://", "https://")):
        return None
    host = (urlsplit(locator).hostname or "").lower()
    labels = [label for label in host.split(".") if label]
    if labels and labels[0] == "www":
        labels = labels[1:]
    keep = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in SECOND_LEVEL else 2
    return ".".join(labels[-keep:])


def page_key(locator):
    """One key per page: scheme, `www.`, the case of the site name and a `#place` do not make a new page."""
    if locator_problem(locator) or site_of(locator) is None:
        return locator
    parts = urlsplit(locator)
    host = parts.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    place = "#" + parts.fragment if parts.fragment.startswith(("/", "!")) else ""
    return host + parts.path.rstrip("/") + ("?" + parts.query if parts.query else "") + place


def parse_sources(lines, problems):
    """Read the Sources section. Every line that is not blank must be a source line."""
    sources = {}
    for line in lines:
        if not line.strip():
            continue
        parts = [part.strip() for part in line.strip().split(" | ")]
        head = re.match(r"^- (S\d+)$", parts[0])
        if not head:
            problems.append("R4 Sources: cannot read `%s`. Shape: %s" % (line.strip()[:60], SOURCE_SHAPE))
            continue
        sid = head.group(1)
        if sid in sources:
            problems.append("R4 %s: listed twice" % sid)
            continue
        entry = {"locator": "", "read": None}
        sources[sid] = entry
        if len(parts) < 5:
            problems.append("R4 %s: needs 5 fields split by ` | `. Shape: %s" % (sid, SOURCE_SHAPE))
            continue
        # Page titles often hold ` | `, so the locator is the field just before `published ...`.
        at = next((i for i in range(3, len(parts) - 1) if PUBLISHED.match(parts[i])), 3)
        title = " | ".join(parts[1:at - 1])
        locator, published, read = parts[at - 1:at + 2]
        if locator.startswith("<") and locator.endswith(">"):
            locator = locator[1:-1]
        entry["locator"] = locator
        if not title:
            problems.append("R4 %s: no title" % sid)
        wrong = locator_problem(locator)
        if wrong:
            problems.append("R4 %s: locator `%s`: %s" % (sid, locator[:60], wrong))
        pub = PUBLISHED.match(published)
        if not pub or not valid_published(pub.group(1)):
            problems.append("R4 %s: `%s` is not `published <year, month or day>` or `published undated`"
                            % (sid, published[:40]))
            pub = None
        got = READ.match(read)
        if not got or not valid_day(got.group(1)):
            problems.append("R4 %s: `%s` is not `read YYYY-MM-DD` with a real date" % (sid, read[:40]))
        else:
            entry["read"] = got.group(1)
            stamp = pub.group(1) if pub else "undated"
            if stamp.lower() != "undated" and stamp > got.group(1)[:len(stamp)]:
                problems.append("R4 %s: published %s is after it was read (%s)" % (sid, stamp, got.group(1)))
    seen = {}
    for sid, entry in sources.items():
        key = page_key(entry["locator"])
        if not key:
            continue
        if key in seen:
            problems.append("R4 %s: same locator as %s. One page is one source" % (sid, seen[key]))
        else:
            seen[key] = sid
    return sources


def parse_claims(lines, problems):
    """Read the Key claims section. Every line that is not blank must be a claim line."""
    claims = []
    for line in lines:
        if not line.strip():
            continue
        match = CLAIM.match(line.strip())
        if not match:
            problems.append("R3 Key claims: cannot read `%s`. Shape: %s" % (line.strip()[:60], CLAIM_SHAPE))
            continue
        kid = match.group(1)
        if any(claim["id"] == kid for claim in claims):
            problems.append("R3 %s: listed twice" % kid)
            continue
        body = CLAIM_BODY.match(match.group(2))
        if not body:
            problems.append("R3 %s: the sources come right after the id. Shape: %s" % (kid, CLAIM_SHAPE))
            claims.append({"id": kid, "sources": [], "unconfirmed": False, "origin": False, "quote": None,
                           "bad": True})
            continue
        rest = body.group(3).strip()
        quote = QUOTE.match(rest)
        text = quote.group(1).strip() if quote else rest
        claim = {
            "id": kid,
            "sources": list(dict.fromkeys(CITE.findall(body.group(1)))),
            "unconfirmed": (body.group(2) or "").lower().startswith("(unconfirmed"),
            "origin": (body.group(2) or "").lower().startswith("(origin"),
            "unread": quote is None and bool(re.search(r"\|\s*S\d+:", rest)),
            "quote": (quote.group(2), quote.group(3).strip()) if quote else None,
            "bad": False,
        }
        claims.append(claim)
        if not any(ch.isalnum() for ch in text):
            problems.append("R3 %s: no claim text" % kid)
    return claims


def check_claims(claims, sources, caps, problems, warnings):
    for claim in claims:
        if claim["bad"]:
            continue
        kid = claim["id"]
        need = 1 if claim["origin"] else caps["per_claim"]
        have = len(claim["sources"])
        if have < need and not claim["unconfirmed"]:
            problems.append("R3 %s: %d source%s, this depth needs %d. Find another, or mark it `(origin)` or "
                            "`(unconfirmed)` after the sources" % (kid, have, "" if have == 1 else "s", need))
        if have >= 2:
            sites = [site_of(sources[sid]["locator"]) for sid in claim["sources"]
                     if sid in sources and not locator_problem(sources[sid]["locator"])]
            if len(sites) == have and None not in sites and len(set(sites)) == 1:
                warnings.append("%s: all its sources are on %s. Pages on one site count as one source, "
                                "unless the site only hosts other people's work" % (kid, sites[0]))
        quote = claim["quote"]
        if quote is None:
            if claim["unread"]:
                problems.append("R3 %s: cannot read the quote. Shape: %s" % (kid, CLAIM_SHAPE))
            elif caps["quote"]:
                warnings.append("%s: no quote. Add one only if you have the page's exact words. "
                                "If not, leave it out" % kid)
            continue
        qid, words = quote
        if qid not in claim["sources"]:
            problems.append("R3 %s: the quote is from %s, which the claim does not cite" % (kid, qid))
        size = count_words(words)
        least = 1 if any(ch.isdigit() for ch in words) else QUOTE_WORDS[0]
        if not least <= size <= QUOTE_WORDS[1]:
            problems.append("R3 %s: the quote has %d words. Keep it between %d and %d"
                            % (kid, size, QUOTE_WORDS[0], QUOTE_WORDS[1]))


def normalise(text):
    for odd, plain in PUNCT.items():
        text = text.replace(odd, plain)
    return " ".join(text.lower().split())


def page_text(path):
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\x00" in raw:
        return None
    text = raw.decode("utf-8", errors="replace")
    if path.lower().endswith((".html", ".htm")):
        text = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", text)
        text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    return normalise(text)


def check_pages(claims, pages, problems):
    """Look for each quote in the saved copy of its source. Returns (found, quotes, not saved)."""
    found = quotes = missing = 0
    for claim in claims:
        if claim["bad"] or claim["quote"] is None:
            continue
        quotes += 1
        qid, words = claim["quote"]
        path = next((os.path.join(pages, qid + ext) for ext in PAGE_TYPES
                     if os.path.isfile(os.path.join(pages, qid + ext))), None)
        if path is None:
            missing += 1
            continue
        text = page_text(path)
        if text is None:
            problems.append("R8 %s: %s is not text, so the quote cannot be looked up" % (claim["id"], path))
        elif normalise(words).replace(" ", "") in text.replace(" ", ""):  # tags can split "$49"
            found += 1
        else:
            problems.append("R8 %s: the quote is not in %s. Copy the words exactly, in one piece"
                            % (claim["id"], path))
    return found, quotes, missing


def check(text, pages=None):
    """Return (problems, warnings, summary). Problems break a rule. Warnings do not."""
    problems, warnings = [], []
    text, hole = take_hole(text, problems)
    preamble, sections = split_sections(text)

    depth = None
    for line in preamble:
        match = DEPTH.match(line)
        if match:
            depth = match.group(1).lower()
            break
    if depth is None:
        problems.append("R1 no `Depth:` line above the first `##` heading, so no cap can be checked")
    elif depth not in CAPS:
        problems.append("R1 `Depth: %s` is not quick, standard or deep, so no cap can be checked" % depth)
        depth = None
    caps = CAPS.get(depth)

    names = [heading.lower() for heading, _ in sections]
    for name in ("answer", "key claims", "sources"):
        if names.count(name) > 1:
            problems.append("R2 `## %s` appears %d times. Only the first would be checked, so keep one"
                            % (name.capitalize(), names.count(name)))

    answer = find_section(sections, "answer")
    sure = None
    if answer is None:
        problems.append("R2 no `## Answer` section")
    else:
        if sections[0][0].lower() != "answer":
            problems.append("R2 `## Answer` must be the first section. `## %s` comes before it" % sections[0][0])
        words = count_words("\n".join(answer))
        if words == 0:
            problems.append("R2 `## Answer` is empty")
        elif caps and words > caps["answer"]:
            problems.append("R2 `## Answer` has %d words. The cap at %s depth is %d"
                            % (words, depth, caps["answer"]))
        for line in answer:
            match = HOW_SURE.match(line)
            if match:
                sure = match.group(1).lower()
                break
        if sure is None:
            problems.append("R2 `## Answer` has no `How sure:` line")
        elif sure not in ("high", "medium", "low"):
            problems.append("R2 `How sure: %s` is not High, Medium or Low" % sure)

    source_lines = find_section(sections, "sources")
    sources = {}
    # "I could not find this" is a result: one `- None found: ...` line, and `How sure: Low`.
    told = [line.strip() for line in find_section(sections, "key claims") or [] if line.strip()]
    nothing = len(told) == 1 and bool(NONE_FOUND.match(told[0])) and sure == "low"
    if nothing and not any(line.strip() for line in source_lines or []):
        source_lines = None
    elif source_lines is None:
        problems.append("R4 no `## Sources` section")
    else:
        sources = parse_sources(source_lines, problems)
        if not sources:
            problems.append("R4 `## Sources` lists nothing. An answer from memory is not checked "
                            "by this script: say it is from memory and leave the section out")

    claim_lines = find_section(sections, "key claims")
    claims = []
    if nothing:
        pass
    elif claim_lines is None:
        problems.append("R3 no `## Key claims` section")
    else:
        claims = parse_claims(claim_lines, problems)
        if not claims:
            problems.append("R3 `## Key claims` lists nothing")
        elif caps:
            check_claims(claims, sources, caps, problems, warnings)

    # Everything outside `## Sources` and outside code fences, headings included.
    body = "\n".join("\n".join([heading] + lines) for heading, lines in sections if heading.lower() != "sources")
    body = "\n".join(preamble) + "\n" + body
    citing = body + "\n" + (hole or "")
    for bad in BAD_CITE.findall(citing):
        problems.append("R5 `%s`: write one source per bracket, `[S1][S2]`" % bad)
    cited = set(CITE.findall(citing))
    if source_lines is not None:
        for sid in sorted(cited - set(sources), key=lambda s: int(s[1:])):
            problems.append("R5 %s is cited but not listed under `## Sources`" % sid)
        for sid in sorted(set(sources) - cited, key=lambda s: int(s[1:])):
            problems.append("R5 %s is listed but never cited. Cite it or drop it" % sid)

    unconfirmed = sum(1 for claim in claims if claim["unconfirmed"])
    if sure == "high" and unconfirmed:
        problems.append("R6 `How sure: High` with %d key claim%s marked (unconfirmed). Use Medium or Low"
                        % (unconfirmed, "" if unconfirmed == 1 else "s"))

    if hole and NO_HOLE.match(hole) and (unconfirmed or nothing):
        problems.append("R9 `The hole: none` with %s. That is the hole: name it"
                        % ("nothing found" if nothing else "a key claim marked (unconfirmed)"))

    def backed(claim):
        places = [site_of(sources[sid]["locator"]) or sid for sid in claim["sources"]
                  if sid in sources and not locator_problem(sources[sid]["locator"])]
        return claim["origin"] or len(set(places)) >= 2

    if sure == "high" and claims and not any(backed(claim) for claim in claims):
        warnings.append("`How sure: High`, but no key claim has two separate sources or an `(origin)` mark. "
                        "Medium fits better")
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    for sid, entry in sources.items():
        if entry["read"] and entry["read"] > tomorrow:
            warnings.append("%s: read %s is in the future" % (sid, entry["read"]))

    body_words = count_words(body)
    if caps:
        if len(sources) > caps["sources"]:
            problems.append("R7 %d sources listed. The cap at %s depth is %d" % (len(sources), depth, caps["sources"]))
        if len(claims) > caps["claims"]:
            problems.append("R7 %d key claims. The cap at %s depth is %d" % (len(claims), depth, caps["claims"]))
        if body_words > caps["body"]:
            problems.append("R7 %d words above `## Sources`. The cap at %s depth is %d"
                            % (body_words, depth, caps["body"]))

    summary = "%s, %d key claim%s, %d unconfirmed, %d source%s, %d words" % (
        depth or "depth unknown", len(claims), "" if len(claims) == 1 else "s", unconfirmed,
        len(sources), "" if len(sources) == 1 else "s", body_words)
    if pages is not None:
        found, quotes, missing = check_pages(claims, pages, problems)
        summary += ", %d of %d quotes found in saved pages (%d not saved)" % (found, quotes, missing)
    return problems, warnings, summary


def read_report(path):
    try:
        if path in (None, "-"):
            raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read().encode("utf-8")
        else:
            with open(path, "rb") as handle:
                raw = handle.read()
    except OSError as error:
        raise ReportError("cannot read the report: %s" % error)
    if b"\x00" in raw:
        raise ReportError("the report is not text")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ReportError("the report is not UTF-8 text")
    if not text.strip():
        raise ReportError("the report is empty")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="check_report.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", nargs="?", help="the finished answer, a markdown file. `-` or nothing reads stdin")
    parser.add_argument("--pages", metavar="DIR",
                        help="folder of saved sources named S1.html, S2.txt and so on, to look quotes up in")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else 0
    if args.pages is not None and not os.path.isdir(args.pages):
        print("check_report: --pages %s is not a folder" % args.pages, file=sys.stderr)
        return EXIT_USAGE
    try:
        text = read_report(args.report)
    except ReportError as error:
        print("check_report: %s" % error, file=sys.stderr)
        return EXIT_REPORT

    if hasattr(sys.stdout, "reconfigure"):  # a console that cannot print a letter shows its code instead
        sys.stdout.reconfigure(errors="backslashreplace")
    problems, warnings, summary = check(text, args.pages)
    for line in problems:
        print("FAIL " + line)
    for line in warnings:
        print("WARN " + line)
    if problems:
        print("CHECK: FAIL (%d problem%s; %s)" % (len(problems), "" if len(problems) == 1 else "s", summary))
        return EXIT_BROKEN
    print("CHECK: PASS (%s%s; form only, facts not checked)"
          % (summary, "; %d warning%s" % (len(warnings), "" if len(warnings) == 1 else "s") if warnings else ""))
    print("Form only: this cannot tell whether a source says what the claim says.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
