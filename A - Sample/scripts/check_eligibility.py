"""Screen the shuffled frame and select the study and development samples.

Purpose
    Repositories are screened in shuffled order, and ineligible repositories are
    skipped, until 200 eligible repositories (study set) and a further 20
    (development set) have been selected.

Criteria
    The SEART search already applied: at least 100 stars, at least 200 commits,
    a commit in the 12 months before 29 November 2026, not a fork, and a licence.
    These values are taken as recorded by SEART on the export date.
    This script verifies the following through the GitHub REST API:
      1. the repository is still publicly available;
      2. it is neither archived nor a fork;
      3. its main language is still Python, JavaScript or TypeScript;
      4. its licence, as identified by GitHub, is OSI-approved according to the
         SPDX licence list; licences GitHub cannot identify (NOASSERTION) are excluded;
      5. its README is located in the repository root and written in Markdown
         (.md and equivalent extensions);
      6. the README contains at least one fenced or indented Markdown code block,
         as parsed by markdown-it-py (HTML <pre> and <code> elements are not counted);
      7. the README is written in English, according to english_rule().

Usage
    python "A - Sample/scripts/check_eligibility.py"
    Requires an authenticated GitHub CLI (gh auth token); dependencies are
    listed in requirements.txt.

Input
    A - Sample/shuffled_frame.csv
Output
    A - Sample/eligibility_results.csv     every screened repository, with the reason for exclusion
    A - Sample/final_sample.csv            the 200 study and 20 development repositories
    A - Sample/eligibility_log.txt         summary counts
    A - Sample/cache/                      stored API responses, which make the results reproducible
    A - Sample/reference/spdx_licenses.json   the SPDX licence list used
"""
import base64
import csv
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests
from markdown_it import MarkdownIt

STUDY_SIZE, DEV_SIZE = 200, 20
LANGUAGES = {"Python", "JavaScript", "TypeScript"}
MARKDOWN_EXTENSIONS = {".md", ".markdown", ".mdown", ".mkdn", ".mkd"}
SPDX_URL = ("https://raw.githubusercontent.com/spdx/license-list-data/"
            "main/json/licenses.json")

base = Path(__file__).resolve().parent.parent          # the "A - Sample" folder
cache_dir = base / "cache"
cache_dir.mkdir(exist_ok=True)
(base / "reference").mkdir(exist_ok=True)


# ---------- GitHub access ------------------------------------------------------
token = subprocess.run(["gh", "auth", "token"], capture_output=True,
                       text=True).stdout.strip()
if not token:
    sys.exit("GitHub CLI is not logged in. Run: gh auth login")
session = requests.Session()
session.headers.update({"Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"})


def github_get(url):
    """GET, waiting if the rate limit is reached. Returns (status, json)."""
    for attempt in range(5):
        r = session.get(url, timeout=30)
        if r.status_code in (403, 429) and r.headers.get("X-RateLimit-Remaining") == "0":
            wait = int(r.headers.get("X-RateLimit-Reset", time.time() + 60)) - time.time()
            print(f"  rate limit reached, waiting {int(wait) + 5} s")
            time.sleep(max(wait, 0) + 5)
            continue
        if r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        return r.status_code, (r.json() if r.content else {})
    return r.status_code, {}


def fetch(full_name):
    """Repository metadata and README, stored in cache/ for reproducibility."""
    path = cache_dir / (full_name.replace("/", "__") + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    status, repo = github_get(f"https://api.github.com/repos/{full_name}")
    data = {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status, "repo": None, "readme_name": None,
            "readme_path": None, "readme_text": None}
    if status == 200:
        data["repo"] = {k: repo.get(k) for k in
                        ("id", "full_name", "archived", "fork", "language",
                         "default_branch", "stargazers_count", "pushed_at")}
        data["repo"]["license_spdx"] = (repo.get("license") or {}).get("spdx_id")
        rs, readme = github_get(f"https://api.github.com/repos/{repo['full_name']}/readme")
        if rs == 200:
            data["readme_name"] = readme.get("name")
            data["readme_path"] = readme.get("path")
            data["readme_text"] = base64.b64decode(readme.get("content", "")).decode(
                "utf-8", errors="replace")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


# ---------- OSI licence list ----------------------------------------------------
spdx_file = base / "reference" / "spdx_licenses.json"
if not spdx_file.exists():
    spdx_file.write_text(requests.get(SPDX_URL, timeout=30).text, encoding="utf-8")
spdx = json.loads(spdx_file.read_text(encoding="utf-8"))
OSI = {l["licenseId"] for l in spdx["licenses"] if l.get("isOsiApproved")}


# ---------- README checks -------------------------------------------------------
md = MarkdownIt("commonmark")


def count_code_blocks(text):
    return sum(t.type in ("fence", "code_block") for t in md.parse(text))


# English rule. A README counts as English when, in its prose (the README with
# code blocks, inline code, HTML tags, image and badge text, link targets and
# URLs removed), all three hold:
#   (a) more than half of the letters are Latin-script letters;
#   (b) common English function words are at least 5% of the Latin-script words;
#   (c) English function words outnumber the common function words of Spanish,
#       Portuguese, French, German and Italian.
# Calibration: among the 350 Markdown READMEs of the first 369 shuffled
# repositories (29 November 2026), READMEs judged non-English by manual reading
# scored at most 0.8% on (b) when they passed (a); English READMEs scored at
# least 5.9%.
ENGLISH_WORDS = {"the", "and", "of", "to", "is", "for", "with", "you", "this",
                 "that", "are", "your", "from", "will", "can", "be", "it", "on",
                 "by", "if", "or", "use", "install", "should", "have", "not",
                 "which", "when", "how", "using", "run"}
OTHER_WORDS = {  # Spanish, Portuguese, French, German, Italian; none is English
    "de", "la", "que", "el", "en", "los", "del", "las", "por", "para", "con",
    "una", "es", "se", "su", "al", "como", "más", "da", "os", "das", "dos",
    "não", "uma", "com", "em", "ao", "na", "é", "você", "le", "les", "des",
    "du", "et", "est", "une", "pour", "dans", "avec", "sur", "au", "vous",
    "pas", "ce", "der", "und", "ist", "nicht", "mit", "den", "eine", "zu",
    "von", "für", "auf", "sie", "wird", "il", "di", "che", "della", "sono",
    "gli", "anche"}


def prose(text):
    t = re.sub(r"(```|~~~)[\s\S]*?\1", " ", text)   # fenced code blocks
    t = re.sub(r"`[^`]*`", " ", t)                  # inline code
    t = re.sub(r"<[^>]+>", " ", t)                   # HTML tags
    t = re.sub(r"!\[[^\]]*\]", " ", t)               # image and badge text
    t = re.sub(r"\]\([^)]*\)|https?://\S+", " ", t)  # link targets and URLs
    return t


def is_latin(char):
    return "LATIN" in unicodedata.name(char, "")


def english_rule(text):
    """Returns (True/False, detail) following rules (a), (b) and (c)."""
    p = prose(text)
    letters = [c for c in p if c.isalpha()]
    words = [w for w in re.findall(r"[^\W\d_]+", p.lower()) if all(map(is_latin, w))]
    if not letters or not words:
        return False, "no prose"
    latin = sum(map(is_latin, letters)) / len(letters)
    en = sum(w in ENGLISH_WORDS for w in words)
    other = sum(w in OTHER_WORDS for w in words)
    density = en / len(words)
    ok = latin > 0.5 and density >= 0.05 and en > other
    return ok, (f"Latin letters {latin:.0%}; English words {density:.1%} of "
                f"{len(words)}; English {en} vs other languages {other}")


def decide(row):
    """Returns (status, reason, facts). status: eligible | ineligible."""
    data = fetch(row["name"])
    facts = {"checked_at": data["checked_at"]}
    if data["status"] != 200:
        return "ineligible", f"not available on GitHub (HTTP {data['status']})", facts
    repo = data["repo"]
    facts.update(current_name=repo["full_name"], language_now=repo["language"],
                 licence_spdx=repo["license_spdx"], archived=repo["archived"],
                 readme=data["readme_path"], repo_id=repo["id"])
    if repo["archived"]:
        return "ineligible", "archived", facts
    if repo["fork"]:
        return "ineligible", "fork", facts
    if repo["language"] not in LANGUAGES:
        return "ineligible", f"main language now {repo['language']}", facts
    if repo["license_spdx"] in (None, "NOASSERTION"):
        return "ineligible", "licence not identified by GitHub (NOASSERTION)", facts
    if repo["license_spdx"] not in OSI:
        return "ineligible", f"licence not OSI-approved ({repo['license_spdx']})", facts
    if data["readme_text"] is None:
        return "ineligible", "no README", facts
    if data["readme_path"] and "/" in data["readme_path"]:
        return "ineligible", f"README not in root ({data['readme_path']})", facts
    if Path(data["readme_name"]).suffix.lower() not in MARKDOWN_EXTENSIONS:
        return "ineligible", f"README not Markdown ({data['readme_name']})", facts
    blocks = count_code_blocks(data["readme_text"])
    facts["code_blocks"] = blocks
    if blocks == 0:
        return "ineligible", "README has no code block", facts
    ok, detail = english_rule(data["readme_text"])
    facts["english"] = detail
    if not ok:
        return "ineligible", "README not in English", facts
    return "eligible", "", facts


# ---------- main loop -----------------------------------------------------------
with open(base / "shuffled_frame.csv", newline="", encoding="utf-8") as f:
    frame = list(csv.DictReader(f))

results, eligible, seen_ids = [], [], set()
for row in frame:
    status, reason, facts = decide(row)
    if status == "eligible" and facts.get("repo_id") in seen_ids:
        status, reason = "ineligible", "same repository as an earlier one (renamed)"
    if facts.get("repo_id"):
        seen_ids.add(facts["repo_id"])
    results.append({"rank": row["rank"], "name": row["name"],
                    "language_seart": row["mainLanguage"], **facts,
                    "status": status, "reason": reason})
    if status == "eligible":
        eligible.append(row | facts)
    label = "INCLUDED" if status == "eligible" else f"EXCLUDED: {reason}"
    print(f"{row['rank']:>6} {row['name']:<55} {label}")
    if len(eligible) >= STUDY_SIZE + DEV_SIZE:
        break

fields = ["rank", "name", "language_seart", "current_name", "language_now",
          "licence_spdx", "archived", "readme", "code_blocks", "english",
          "checked_at", "status", "reason"]
with open(base / "eligibility_results.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(results)

with open(base / "final_sample.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["set", "order", "rank", "name", "name_in_seart",
                                      "url", "language", "licence_spdx", "stargazers",
                                      "commits", "lastCommit", "default_branch"])
    w.writeheader()
    for i, e in enumerate(eligible, start=1):
        w.writerow({"set": "study" if i <= STUDY_SIZE else "development", "order": i,
                    "rank": e["rank"], "name": e["current_name"], "name_in_seart": e["name"],
                    "url": f"https://github.com/{e['current_name']}",
                    "language": e["mainLanguage"], "licence_spdx": e["licence_spdx"],
                    "stargazers": e["stargazers"], "commits": e["commits"],
                    "lastCommit": e["lastCommit"], "default_branch": e["defaultBranch"]})

# ---------- log --------------------------------------------------------------------
reasons = Counter(re.sub(r" \(.*", "", r["reason"]) for r in results
                  if r["status"] == "ineligible")
study, dev = eligible[:STUDY_SIZE], eligible[STUDY_SIZE:]
renamed = sum(e["current_name"].lower() != e["name"].lower() for e in eligible)
lines = [f"Eligibility check run on {datetime.now():%Y-%m-%d %H:%M}",
         f"SPDX licence list version {spdx['licenseListVersion']} "
         f"({len(OSI)} OSI-approved licences)",
         f"Repositories checked in shuffled order: {len(results)} "
         f"(ranks 1 to {results[-1]['rank']})",
         f"Included: {len(eligible)} (study {len(study)}, development {len(dev)}); "
         f"{renamed} renamed since the SEART export (current names used)",
         f"Excluded: {sum(reasons.values())}",
         *[f"    {k}: {v}" for k, v in reasons.most_common()],
         "Study set by language: " + str(dict(Counter(e["mainLanguage"] for e in study))),
         "Study set by licence: " + str(dict(Counter(e["licence_spdx"] for e in study).most_common()))]
if len(eligible) < STUDY_SIZE + DEV_SIZE:
    lines.append("NOT FINAL: the list ran out before 220 eligible repositories.")
else:
    lines.append("FINAL: final_sample.csv holds the 200 study and 20 development repositories.")
(base / "eligibility_log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n" + "\n".join(lines))
