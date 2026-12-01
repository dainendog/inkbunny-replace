# /// script
# requires-python = ">=3.9"
# dependencies = ["httpx"]
# ///
"""
IB-Replace (the program itself)

People using the tool never need to open this file. They fill in the .txt files in the main
folder and double-click the numbered .bat files, which run this program like this:

    uv run app/IB-Replace.py preview    <- "1 - Preview changes (safe).bat"
    uv run app/IB-Replace.py apply      <- "2 - Apply changes.bat"
    uv run app/IB-Replace.py restore    <- "3 - Restore from backup.bat"

Safety rules this program follows:
  - Preview never changes anything on Inkbunny. It only reads.
  - Apply and Restore always show what is about to happen (in the browser and in the
    window) and do nothing until the person types YES.
  - Before ANY submission is edited, by Apply or by Restore, the way it looked at that
    moment is saved in backups/, as a plain text file anyone can open in Notepad.
    Nothing in backups/ is ever deleted or overwritten, so every older version stays there.
  - Because Restore also saves a backup first, a Restore can itself be undone.
  - After editing, the submissions are read again to confirm the change was really saved.
"""

import difflib
import html
import json
import re
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import httpx

BASE = "https://inkbunny.net/"
APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent                              # the folder the person actually sees

LOGIN_FILE = ROOT / "Login.txt"
OLD_LOGIN_FILE = ROOT / "credentials.txt"          # the name IB-Backup uses, accepted too
FIND_FILE = ROOT / "Find and replace.txt"
TOP_FILE = ROOT / "Add to top.txt"
BOTTOM_FILE = ROOT / "Add to bottom.txt"
OPTIONS_FILE = ROOT / "Options.txt"
PREVIEW_FILE = ROOT / "Preview.html"
BACKUP_DIR = ROOT / "backups"
HISTORY_FILE = BACKUP_DIR / "History.txt"
DATA_DIR = BACKUP_DIR / ".restore-data"            # exact copies used by Restore

BATCH = 100              # most submissions the site returns per request
EDIT_DELAY = 0.5         # seconds between two edits, to be gentle with the site.
                         # Inkbunny documents no limit for edits; one at a time with a pause
                         # keeps the tool from being blocked halfway. Don't set it to 0.
MAX_FAILS_IN_A_ROW = 5   # stop if the site refuses this many edits in a row
SHORT_FIND = 4           # a FIND shorter than this gets a warning

# Friendly name -> (name when reading from the site, name when editing on the site)
FIELDS = {"title": ("title", "title"),
          "description": ("description", "desc"),
          "story": ("writing", "story")}
LABEL = {"title": "Title", "description": "Description", "story": "Story"}

# Lines that separate the parts of a backup file.
MARK = {f: f"########## {f.upper()} ##########" for f in FIELDS}
MARK_END = "########## END ##########"

# In the three text files, the person's own text starts under this line.
BELOW_LINE = re.compile(r"^\s*=+\s*WRITE YOUR TEXT BELOW THIS LINE\s*=+\s*$", re.I)
FIND_LINE = re.compile(r"^\s*=+\s*FIND\s*=+\s*$", re.I)
REPLACE_LINE = re.compile(r"^\s*=+\s*REPLACE(\s+WITH)?\s*=+\s*$", re.I)
BELOW = "======= WRITE YOUR TEXT BELOW THIS LINE ======="

# BBCode tags checked for "opened but never closed" mistakes.
BB_TAGS = ("b", "i", "u", "s", "url", "color", "size", "center", "left", "right",
           "justify", "q", "quote", "spoiler", "sub", "sup", "t", "code")


# ================================================================== text file templates
# These are written to the main folder if a file is missing, so the tool can always repair
# itself. They are also the files shipped with the tool.

LOGIN_TEMPLATE = """\
# Your Inkbunny login. Write it right after the = sign, with no extra spaces.
# This file stays on your computer. It is only sent to Inkbunny, to log in.
#
# Your account also needs "Enable API Access" turned on (only once), here:
#   https://inkbunny.net/account.php#misc
#
username=
password=
"""

FIND_TEMPLATE = f"""\
FIND AND REPLACE
================

Use this file to swap one piece of text for another in all your submissions at once.
For example, to update a link that moved to a new address, like SubscribeStar did
when it changed from subscribestar.adult to subscribestar.art.

How to fill it in:

  1. On Inkbunny, open one of your submissions and click "Edit".
     Copy the old text from the description box THERE, not from the normal page.
     The edit box shows the real text, with codes like [b] and [url=...], and the
     text you write here must match that real text.

  2. Paste it under the line that says FIND.

  3. Under the line that says REPLACE WITH, write the new text.
     Leave it empty if you just want to delete the old text.

  4. Need more than one swap? Copy the two lines (FIND and REPLACE WITH) again,
     below the ones you already have, and fill them in. They are done in order,
     from top to bottom.

Good to know:
  - The text can have several lines, links and codes like [b] or [url=...].
  - It must match EXACTLY, including spaces and line breaks. If the preview says
    some text was "found nowhere", copy it again from the Edit page.
  - Empty lines right under FIND or REPLACE WITH, and at the end, are ignored, so you
    can leave some space to make it easier to read.
  - Don't change the lines with ===== signs, only the text between them.
  - Leave everything empty if you only want to use "Add to top" or "Add to bottom".

Example (this one is just to look at, it is not used because it is above the line):

===== FIND =====
[url=https://subscribestar.adult/dainendog]Support me on SubscribeStar[/url]

===== REPLACE WITH =====
[url=https://subscribestar.art/dainendog]Support me on SubscribeStar[/url]

{BELOW}

===== FIND =====


===== REPLACE WITH =====


"""

TOP_TEMPLATE = f"""\
ADD TO THE TOP
==============

Whatever you write under the line at the bottom of this file is placed at the very top
of every description, followed by one empty line.

  - Leave it empty if you don't want anything added at the top.
  - It can have several lines, links and codes like [b] or [url=...].
  - It is never added twice: if a description already starts with it, that one is
    skipped. So it is safe to use the tool again later.
  - Want to change it later? Put the OLD text in "Find and replace.txt" under FIND,
    with nothing under REPLACE WITH (that removes it), and write the NEW text here.
    Both can be done at the same time.
  - Don't change the line with ===== signs. Everything under it is used exactly as
    you write it.

{BELOW}

"""

BOTTOM_TEMPLATE = f"""\
ADD TO THE BOTTOM
=================

Whatever you write under the line at the bottom of this file is placed at the very end
of every description, after one empty line.

  - Leave it empty if you don't want anything added at the bottom.
  - It can have several lines, links and codes like [b] or [url=...].
  - It is never added twice: if a description already ends with it, that one is
    skipped. So it is safe to use the tool again later.
  - Want to change it later? Put the OLD text in "Find and replace.txt" under FIND,
    with nothing under REPLACE WITH (that removes it), and write the NEW text here.
    Both can be done at the same time.
  - Don't change the line with ===== signs. Everything under it is used exactly as
    you write it.

{BELOW}

"""

OPTIONS_TEMPLATE = """\
# OPTIONS
# You usually don't need to change anything here.
# Only change what comes after the = sign. Lines starting with # are just notes.

# Only work on some submissions? Leave it empty to work on ALL of them.
# Otherwise write their numbers or links, separated by commas, for example:
#   only_these = 1234567, https://inkbunny.net/s/7654321
# Tip: the first time you apply changes, try it on just one or two submissions.
only_these =

# Where should "Find and replace" look?  Any of: description, story, title
# (separate them with commas). "story" is the text of writing submissions.
find_in = description, story

# Where should "Add to top" and "Add to bottom" go?  Any of: description, story
# A submission that has no story text never gets one added.
add_to = description

# Should UPPER and lower case matter when finding?
#   yes = "SubscribeStar" and "subscribestar" are different (safer)
#   no  = they count as the same
match_case = yes
"""

TEMPLATES = {LOGIN_FILE: LOGIN_TEMPLATE, FIND_FILE: FIND_TEMPLATE, TOP_FILE: TOP_TEMPLATE,
             BOTTOM_FILE: BOTTOM_TEMPLATE, OPTIONS_FILE: OPTIONS_TEMPLATE}


# ================================================================== small helpers
def say(text=""):
    print(text, flush=True)


def stop(text):
    """Explain the problem in plain words and quit. Nothing was changed when this runs."""
    say()
    say(text)
    sys.exit(1)


def nl(text):
    """Line breaks as \\n only, so comparing and searching is predictable."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def crlf(text):
    """Windows/website style line breaks, used when writing files and sending text."""
    return nl(text).replace("\n", "\r\n")


def read_text(path):
    """Reads a text file saved by Notepad, whatever encoding it chose."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return nl(raw.decode(enc))
        except UnicodeDecodeError:
            pass
    return nl(raw.decode("utf-8", "replace"))


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(crlf(text), encoding="utf-8", newline="")


def block_text(lines):
    """Joins lines, dropping empty lines at the very start and end only."""
    lines = list(lines)
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def safe_name(title, limit=60):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title or "").strip(" .")
    title = re.sub(r"\s+", " ", title)[:limit].strip(" .")
    return title or "untitled"


def short(text, limit=60):
    text = nl(text).replace("\n", " / ")
    return text if len(text) <= limit else text[:limit - 3] + "..."


def pretty(run):
    """'2026-12-01 14-30-00' -> '2026-12-01 14:30:00'"""
    return run[:10] + " " + run[11:].replace("-", ":")


def ask_yes(question):
    say()
    try:
        answer = input(f"{question}\nType YES and press Enter to continue, or just press Enter to cancel: ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() == "yes"


def ask_number(question, maximum):
    """Asks for a number from 1 to maximum. Returns None if the person cancels."""
    while True:
        try:
            answer = input(f"{question} (1-{maximum}, or press Enter to cancel): ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not answer or answer == "0":
            return None
        if answer.isdigit() and 1 <= int(answer) <= maximum:
            return int(answer)
        say(f"Please type a number from 1 to {maximum}.")


def bbcode_balance(text):
    """For each tag, how many more times it is opened than closed."""
    out = {}
    for tag in BB_TAGS:
        opened = len(re.findall(rf"\[{tag}(?:=[^\]]*)?\]", text, re.I))
        closed = len(re.findall(rf"\[/{tag}\]", text, re.I))
        out[tag] = opened - closed
    return out


# ================================================================== reading the person's files
def ensure_files():
    """Re-creates any of the person's files that went missing. Returns their names."""
    created = []
    for path, template in TEMPLATES.items():
        if path == LOGIN_FILE and OLD_LOGIN_FILE.exists():
            continue
        if not path.exists():
            write_text(path, template)
            created.append(path.name)
    return created


def text_below_line(path):
    lines = read_text(path).split("\n")
    for i, line in enumerate(lines):
        if BELOW_LINE.match(line):
            return lines[i + 1:]
    stop(f'"{path.name}" is missing the line "{BELOW}".\n'
         f"That line tells me where your text starts, so I can't use the file without it.\n"
         f"Fix: copy your text somewhere safe, delete \"{path.name}\", run this again to get\n"
         f"a fresh copy, and paste your text under that line.")


def read_find_and_replace():
    pairs, cur = [], None
    lines = text_below_line(FIND_FILE)
    for line in lines:
        if FIND_LINE.match(line):
            if cur is not None and cur["replace"] is None:
                stop(f'In "{FIND_FILE.name}", FIND number {len(pairs)} has no REPLACE WITH line '
                     f"under it.\nEvery FIND needs its own REPLACE WITH line, even if nothing "
                     f"is written under it.")
            cur = {"find": [], "replace": None}
            pairs.append(cur)
        elif REPLACE_LINE.match(line):
            if cur is None or cur["replace"] is not None:
                stop(f'In "{FIND_FILE.name}" there is a REPLACE WITH line without a FIND line '
                     f"above it.\nThey always go in pairs: first FIND, then REPLACE WITH.")
            cur["replace"] = []
        elif cur is not None:
            (cur["find"] if cur["replace"] is None else cur["replace"]).append(line)
        elif line.strip():
            stop(f'In "{FIND_FILE.name}", there is text under the "WRITE YOUR TEXT BELOW" line '
                 f"but before the first FIND line:\n    {short(line)}\n"
                 f"Please put the old text under a FIND line.")
    if cur is not None and cur["replace"] is None:
        stop(f'In "{FIND_FILE.name}", the last FIND has no REPLACE WITH line under it.')

    rules = []
    for n, p in enumerate(pairs, 1):
        find, replace = block_text(p["find"]), block_text(p["replace"])
        if find:
            rules.append({"n": len(rules) + 1, "find": find, "replace": replace})
        elif replace:
            say(f'Note: FIND number {n} in "{FIND_FILE.name}" is empty, so its REPLACE WITH text '
                f"was ignored.")
    return rules


def read_options():
    raw = {"only_these": "", "find_in": "description, story", "add_to": "description",
           "match_case": "yes"}
    for line in read_text(OPTIONS_FILE).split("\n"):
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower().replace(" ", "_")
        if key in raw:
            raw[key] = value.strip()
        elif key:
            stop(f'In "{OPTIONS_FILE.name}", I don\'t know the option "{key}".\n'
                 f"Check the spelling, or delete the file and run again to get a fresh copy.")

    def names(key, allowed):
        got = [x.strip().lower() for x in raw[key].split(",") if x.strip()]
        for x in got:
            if x not in allowed:
                stop(f'In "{OPTIONS_FILE.name}", {key} has "{x}", which I don\'t know.\n'
                     f"It can only have: {', '.join(allowed)}.")
        return got

    case = raw["match_case"].lower()
    if case not in ("yes", "no"):
        stop(f'In "{OPTIONS_FILE.name}", match_case must be yes or no.')
    return {"only_these": list(dict.fromkeys(re.findall(r"\d+", raw["only_these"]))),
            "find_in": names("find_in", ("description", "story", "title")),
            "add_to": names("add_to", ("description", "story")),
            "match_case": case == "yes"}


def read_settings():
    created = ensure_files()
    if created == [LOGIN_FILE.name]:             # the normal very first run
        stop(f'Welcome! I created "{LOGIN_FILE.name}" for you, next to the .bat files.\n'
             f"Open it, write your Inkbunny username and password, save it, and run this again.")
    if created:
        stop("These files were missing, so I created them:\n    " + "\n    ".join(created) +
             "\nOpen them, fill them in (each one explains itself), and run this again.")
    cfg = read_options()
    cfg["rules"] = read_find_and_replace()
    cfg["top"] = block_text(text_below_line(TOP_FILE))
    cfg["bottom"] = block_text(text_below_line(BOTTOM_FILE))
    if not cfg["rules"] and not cfg["top"] and not cfg["bottom"]:
        stop("There is nothing to do yet.\n"
             f'Fill in at least one of these: "{FIND_FILE.name}", "{TOP_FILE.name}" '
             f'or "{BOTTOM_FILE.name}".')
    return cfg


def settings_warnings(cfg):
    """Common mistakes that are worth a second look before applying."""
    warns = []
    for r in cfg["rules"]:
        tag = f"FIND number {r['n']}"
        if len(r["find"].strip()) < SHORT_FIND:
            warns.append(f'{tag} is very short ("{r["find"]}"), so it may also match in places '
                         f"you did not expect. Check the preview carefully.")
        if r["replace"] and (r["find"] in r["replace"] if cfg["match_case"]
                             else r["find"].lower() in r["replace"].lower()):
            warns.append(f"In {tag}, the new text contains the old text. That works once, but "
                         f"if you use Apply again later with the same settings, it will be "
                         f"changed again (and again). Empty this pair after using it.")
        old_bal, new_bal = bbcode_balance(r["find"]), bbcode_balance(r["replace"])
        bad = [t for t in BB_TAGS if old_bal[t] != new_bal[t]]
        if bad:
            warns.append(f"In {tag}, the codes {', '.join('[' + t + ']' for t in bad)} are opened "
                         f"and closed a different number of times in the old and the new text. "
                         f"A missing [/...] can break the look of the whole description.")
    for name, text in (("Add to top", cfg["top"]), ("Add to bottom", cfg["bottom"])):
        bad = [t for t, v in bbcode_balance(text).items() if v]
        if bad:
            warns.append(f'In "{name}", the codes {", ".join("[" + t + "]" for t in bad)} are not '
                         f"closed the same number of times they are opened.")
    return warns


def read_login():
    path = LOGIN_FILE if LOGIN_FILE.exists() or not OLD_LOGIN_FILE.exists() else OLD_LOGIN_FILE
    if not path.exists():
        write_text(LOGIN_FILE, LOGIN_TEMPLATE)
        stop(f'I created "{LOGIN_FILE.name}". Open it, write your Inkbunny username and '
             f"password, save it and run this again.")
    data = {}
    for line in read_text(path).split("\n"):
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)            # split on the FIRST "=" only
        data[key.strip().lower()] = value          # password kept exactly as typed
    user, password = data.get("username", "").strip(), data.get("password", "")
    if not user or not password or user.startswith("YOUR_"):
        stop(f'Please open "{path.name}" and write your Inkbunny username and password '
             f"after the = signs.")
    return user, password


# ================================================================== talking to Inkbunny
class IB:
    def __init__(self, username, password):
        self.client = httpx.Client(base_url=BASE, timeout=60, follow_redirects=True,
                                   headers={"User-Agent": "IB-Replace/1.0"})
        self.username, self.password = username, password
        self.sid = self.user_id = None
        self.mask = ""

    def login(self):
        try:
            d = self.client.post("api_login.php", data={"username": self.username,
                                                        "password": self.password}).json()
        except httpx.HTTPError:
            stop("I could not reach Inkbunny. Check your internet connection and try again.")
        except ValueError:
            stop("Inkbunny gave an unexpected answer. The site may be down; try again later.")
        if "sid" not in d:
            stop(f"Inkbunny did not accept the login: {d.get('error_message', 'unknown reason')}\n"
                 f"Check:\n"
                 f'  - the username and password in "{LOGIN_FILE.name}" (no extra spaces at the end)\n'
                 f'  - that "Enable API Access" is turned on: https://inkbunny.net/account.php#misc')
        self.sid = d["sid"]
        self.user_id = str(d.get("user_id", ""))
        self.mask = str(d.get("ratingsmask", ""))
        self.password = None                        # not needed anymore

    def call(self, endpoint, params, tries=4):
        last = None
        for attempt in range(tries):
            try:
                d = self.client.post(endpoint, data={"sid": self.sid, **params}).json()
                if isinstance(d, dict) and "error_message" in d:
                    raise RuntimeError(d["error_message"])
                return d
            except Exception as e:                  # network hiccup, odd answer, site error
                last = e
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(str(last))


def list_my_submissions(ib):
    """Numbers of every submission of the logged in account, scraps included."""
    ids, rid, page, pages = [], None, 1, 1
    while page <= pages:
        if rid is None:
            d = ib.call("api_search.php", {"user_id": ib.user_id, "submissions_per_page": 100,
                                           "get_rid": "yes", "submission_ids_only": "yes",
                                           "scraps": "both", "page": 1})
            rid = d.get("rid")
        else:
            d = ib.call("api_search.php", {"rid": rid, "page": page, "submissions_per_page": 100,
                                           "submission_ids_only": "yes"})
        pages = int(d.get("pages_count", 1) or 1)
        ids += [str(s["submission_id"]) for s in d.get("submissions", [])]
        page += 1
    return list(dict.fromkeys(ids))


def fetch(ib, ids):
    """Title, description and story of each submission: {number: {title, description, story}}."""
    out = {}
    for i in range(0, len(ids), BATCH):
        d = ib.call("api_submissions.php", {"submission_ids": ",".join(ids[i:i + BATCH]),
                                            "show_description": "yes", "show_writing": "yes"})
        for s in d.get("submissions", []):
            out[str(s["submission_id"])] = {f: s.get(src) or "" for f, (src, _) in FIELDS.items()}
    return out


def same(a, b):
    return all(nl(a[f]) == nl(b[f]) for f in FIELDS)


# ================================================================== the find / replace work
def transform(text, cfg, field):
    """Applies the swaps, then the top and bottom texts, to one piece of text.
    Returns (new text, how many times each FIND matched). Keeps the line break style."""
    # Keep the text's own line break style; the website itself uses \r\n.
    eol = "\n" if ("\n" in (text or "") and "\r\n" not in text) else "\r\n"
    t = nl(text)
    counts = [0] * len(cfg["rules"])

    if field in cfg["find_in"]:
        for i, r in enumerate(cfg["rules"]):
            if cfg["match_case"]:
                counts[i] = t.count(r["find"])
                t = t.replace(r["find"], r["replace"])
            else:
                t, counts[i] = re.subn(re.escape(r["find"]), lambda m, x=r["replace"]: x, t,
                                       flags=re.I)

    # A submission with no story never gets a story just for the top/bottom texts.
    if field in cfg["add_to"] and not (field == "story" and not t.strip()):
        top, bottom = cfg["top"], cfg["bottom"]
        if top and not (t == top or t.startswith(top + "\n")):
            t = top + ("\n\n" + t.lstrip("\n") if t.strip() else "")
        if bottom and not (t == bottom or t.endswith("\n" + bottom)):
            t = (t.rstrip() + "\n\n" if t.strip() else "") + bottom

    return (crlf(t) if eol == "\r\n" else t), counts


def plan(subs, cfg):
    changes, totals = [], [0] * len(cfg["rules"])
    for sid, before in subs.items():
        after = dict(before)
        for field in FIELDS:
            if field in cfg["find_in"] or field in cfg["add_to"]:
                after[field], counts = transform(before[field], cfg, field)
                totals = [a + b for a, b in zip(totals, counts)]
        if not same(before, after):
            changes.append({"id": sid, "before": before, "after": after})
    return changes, totals


# ================================================================== the preview page
# Same look as the IB-Backup galleries: dark theme in the colors of dainendog.com.
CSS = """
:root{color-scheme:dark;--bg:#181818;--surface:#222222;--surface-2:#1d1d1d;--border:#333333;
--text:#ece6df;--muted:#a59e96;--accent:#d0843c;--on-accent:#ffffff;
--del:#3a2323;--del-mark:#ff8a80;--ins:#1f3324;--ins-mark:#8fd19e;--safe:#5fae6e;--warn:#f0a35e}
*{box-sizing:border-box}
body{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Oxygen-Sans,Ubuntu,Cantarell,"Helvetica Neue",sans-serif;
background:var(--bg);color:var(--text)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
header{position:sticky;top:0;background:rgba(24,24,24,.94);backdrop-filter:blur(6px);padding:14px 20px;
border-bottom:1px solid var(--border);display:flex;gap:14px;align-items:center;flex-wrap:wrap;z-index:2}
h1{font-size:20px;margin:0}.count{color:var(--muted)}
main{max-width:1000px;margin:0 auto;padding:20px;display:flex;flex-direction:column;gap:16px}
.banner{padding:14px 18px;border-radius:12px;font-weight:600;font-size:16px;border:1px solid}
.safe{background:#1c2a1f;border-color:var(--safe)}
.danger{background:#2e2216;border-color:var(--accent)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 18px;
transition:border-color .15s}
.card:hover{border-color:var(--accent)}
.card p{margin:8px 0}
.warn{color:var(--warn);font-weight:600}
h2{font-size:16px;margin:4px 0 8px;overflow-wrap:anywhere}h2 a{color:var(--text)}h2 a:hover{color:var(--accent)}
.id{color:var(--muted);font-weight:400;font-size:13px;margin-left:6px}
h3{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin:14px 0 6px}
.diff,pre{font:13px/1.5 Consolas,"Cascadia Mono",Menlo,monospace;background:var(--surface-2);
border:1px solid var(--border);border-radius:8px}
.diff{overflow:hidden}
.diff div{white-space:pre-wrap;overflow-wrap:anywhere;padding:1px 10px 1px 28px;position:relative}
.diff div::before{position:absolute;left:10px;font-weight:700}
.del{background:var(--del)}.del::before{content:"-";color:var(--del-mark)}
.ins{background:var(--ins)}.ins::before{content:"+";color:var(--ins-mark)}
.ctx{color:var(--muted)}
.diff .gap{color:var(--muted);text-align:center;padding:2px 10px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:8px 10px;margin:6px 0 0;max-height:160px;overflow:auto}
.key-del,.key-ins{padding:0 6px;border-radius:4px;font-weight:600}
.key-del{background:var(--del);color:var(--del-mark)}.key-ins{background:var(--ins);color:var(--ins-mark)}
footer{color:var(--muted);padding:4px 20px 28px;font-size:13px;line-height:1.7;max-width:1000px;margin:0 auto}
"""

CREDIT = ('Made with <a href="https://github.com/dainendog/inkbunny-replace" target="_blank" '
          'rel="noopener">IB-Replace</a>, created by <a href="https://dainendog.com" target="_blank" '
          'rel="noopener">Dainen the Dog</a>.')


def diff_html(old, new):
    rows = []
    old_lines = nl(old).split("\n") if nl(old) else []    # an empty text has no lines at all
    new_lines = nl(new).split("\n") if nl(new) else []
    for line in difflib.unified_diff(old_lines, new_lines, lineterm="", n=2):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            if rows:                                # ". . ." only between two separate parts
                rows.append('<div class="gap">. . .</div>')
            continue
        cls = {"-": "del", "+": "ins"}.get(line[0], "ctx")
        rows.append(f'<div class="{cls}">{html.escape(line[1:]) or "&nbsp;"}</div>')
    return '<div class="diff">' + "\n".join(rows) + "</div>"


def write_preview(heading, safe_banner, banner, info, changes):
    """Writes Preview.html and opens it in the browser."""
    e = html.escape
    count = f"{len(changes)} submission{'' if len(changes) == 1 else 's'} to change"
    out = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           f"<title>{e(heading)} - IB-Replace</title><style>{CSS}</style></head><body>",
           f'<header><h1>{e(heading)}</h1><span class="count">{count}</span></header><main>',
           f'<div class="banner {"safe" if safe_banner else "danger"}">{e(banner)}</div>',
           '<div class="card">' + "".join(f"<p>{x}</p>" for x in info) +
           '<p>Lines in <span class="key-del">red</span> are removed, lines in '
           '<span class="key-ins">green</span> are added, grey lines stay the same.</p></div>']
    for c in changes:
        link = f"https://inkbunny.net/s/{c['id']}"
        out.append(f'<div class="card"><h2><a href="{link}" target="_blank" rel="noopener">'
                   f'{e(c["before"]["title"]) or "(no title)"}</a><span class="id">#{c["id"]}</span></h2>')
        for f in FIELDS:
            if nl(c["before"][f]) != nl(c["after"][f]):
                out.append(f"<h3>{LABEL[f]}</h3>" + diff_html(c["before"][f], c["after"][f]))
        out.append("</div>")
    if not changes:
        out.append('<div class="card"><p>No submission needs to change.</p></div>')
    out.append("</main><footer>Click a title to open that submission on Inkbunny. This page is only "
               "a preview: nothing on it changes anything, and it is made again every time you use "
               f"the tool.<br>{CREDIT}</footer></body></html>")
    PREVIEW_FILE.write_text("\n".join(out), encoding="utf-8")
    try:
        webbrowser.open(PREVIEW_FILE.as_uri())
    except Exception:
        pass


# ================================================================== backups
def new_run_name():
    while True:
        run = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        if not (DATA_DIR / f"{run}.json").exists():
            return run
        time.sleep(1)


def submission_folder(sid, title):
    """One folder per submission, found again by its number even if the title changes."""
    for p in BACKUP_DIR.glob(f"{sid} - *"):
        if p.is_dir():
            return p
    return BACKUP_DIR / f"{sid} - {safe_name(title)}"


def backup_text(sid, before, run, about):
    parts = ["IB-Replace backup",
             f"This is how the submission looked BEFORE the change made on {pretty(run)}",
             f"({about}).",
             "",
             'To put it back automatically, double-click "3 - Restore from backup.bat".',
             "To put it back by hand: open the link below, click Edit, and copy each part",
             "into its box (only the text between the ##### lines).",
             "",
             f"Link: https://inkbunny.net/s/{sid}",
             ""]
    for f in FIELDS:
        parts += [MARK[f], nl(before[f])]
    parts += [MARK_END, ""]
    return "\n".join(parts)


def parse_backup_text(path):
    """Reads a backup file back. Used only if the exact copy in .restore-data is missing."""
    lines, got, cur = read_text(path).split("\n"), {}, None
    for line in lines:
        if line == MARK_END:
            break
        hit = [f for f in FIELDS if line == MARK[f]]
        if hit:
            cur = hit[0]
            got[cur] = []
        elif cur:
            got[cur].append(line)
    if set(got) != set(FIELDS):
        return None
    return {f: crlf("\n".join(got[f])) for f in FIELDS}


def save_record(record):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / f"{record['run']}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")


def add_history(line):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_FILE.exists():
        write_text(HISTORY_FILE, "IB-Replace history: every time something was changed on Inkbunny.\n"
                                 "The backups are in the folders next to this file, one per submission.\n\n")
    with HISTORY_FILE.open("a", encoding="utf-8", newline="") as fh:
        fh.write(crlf(line + "\n"))


def load_runs():
    """Every earlier change, oldest first. Uses the exact copies in .restore-data, and falls
    back to the readable backup files if those are missing."""
    runs = {}
    if DATA_DIR.exists():
        for p in DATA_DIR.glob("*.json"):
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
                runs[r["run"]] = r
            except Exception:
                pass
    if BACKUP_DIR.exists():
        for folder in BACKUP_DIR.iterdir():
            m = re.match(r"(\d+)", folder.name)
            if not (folder.is_dir() and m):
                continue
            for f in folder.glob("*.txt"):
                r = runs.setdefault(f.stem, {"run": f.stem, "about": "details not available",
                                             "submissions": {}})
                if m.group(1) not in r["submissions"]:
                    before = parse_backup_text(f)
                    if before:
                        r["submissions"][m.group(1)] = {"before": before}
    return [runs[k] for k in sorted(runs) if runs[k]["submissions"]]


# ================================================================== making the changes
def perform(ib, changes, about, settings=None):
    """Saves the backups, edits the submissions, checks the result, and writes History.txt."""
    run = new_run_name()
    record = {"run": run, "about": about, "settings": settings, "edited": [], "submissions": {}}
    try:
        for c in changes:
            folder = submission_folder(c["id"], c["before"]["title"])
            write_text(folder / f"{run}.txt", backup_text(c["id"], c["before"], run, about))
            record["submissions"][c["id"]] = {"before": c["before"], "after": c["after"]}
        save_record(record)
    except OSError as e:
        stop(f"I could not save the backup, so I did NOT change anything.\n({e})\n"
             f"Check that the folder is not read-only and that the disk is not full.")
    add_history(f"{pretty(run)}  {about}: {len(changes)} submission(s) to change. Backups saved.")
    say(f"Backups saved in the \"{BACKUP_DIR.name}\" folder.\n")

    ok, failed, in_a_row = [], [], 0
    try:
        for n, c in enumerate(changes, 1):
            params = {FIELDS[f][1]: c["after"][f] for f in FIELDS
                      if nl(c["after"][f]) != nl(c["before"][f])}
            try:
                ib.call("api_editsubmission.php", {"submission_id": c["id"], "output_mode": "json",
                                                   **params})
                ok.append(c)
                in_a_row = 0
            except RuntimeError as e:
                failed.append(c)
                in_a_row += 1
                say(f"  Could not change #{c['id']} ({short(c['before']['title'], 40)}): {e}")
                if in_a_row >= MAX_FAILS_IN_A_ROW:
                    say(f"\nInkbunny refused {MAX_FAILS_IN_A_ROW} changes in a row, so I stopped "
                        f"to be safe.\nThe rest were not touched.")
                    break
            if n % 10 == 0 or n == len(changes):
                say(f"  {n} of {len(changes)} done")
            time.sleep(EDIT_DELAY)
    except KeyboardInterrupt:
        say("\nStopped by you. The submissions changed so far stay changed (and have backups).")
    finally:
        record["edited"] = [c["id"] for c in ok]
        save_record(record)

    say("\nChecking on Inkbunny that the changes were saved...")
    try:
        now = fetch(ib, [c["id"] for c in ok])
        wrong = [c for c in ok if c["id"] not in now or not same(now[c["id"]], c["after"])]
    except RuntimeError:
        wrong = None
    untouched = len(changes) - len(ok) - len(failed)

    add_history(f"{pretty(run)}  Result: {len(ok)} changed, {len(failed)} failed"
                + (f", {untouched} not done" if untouched else "") + ".")
    say(f"\nFinished. {len(ok)} changed, {len(failed)} could not be changed"
        + (f", {untouched} not done." if untouched else "."))
    if wrong is None:
        say("I could not read the submissions again to double check. Please look at a few on Inkbunny.")
    elif wrong:
        say("These look different from what I sent. Please check them on Inkbunny:")
        for c in wrong:
            say(f"  https://inkbunny.net/s/{c['id']}")
    else:
        say("Double check OK: Inkbunny shows exactly what was sent.")
    say('Made a mistake? "3 - Restore from backup.bat" puts things back.')


# ================================================================== Preview and Apply
def preview_or_apply(ib, applying):
    cfg = read_settings()
    warns = settings_warnings(cfg)
    hidden = bool(ib.mask) and set(ib.mask) != {"1"}

    if cfg["only_these"]:
        ids = cfg["only_these"]
        say(f'Only the {len(ids)} submission(s) listed in "{OPTIONS_FILE.name}" will be checked.')
    else:
        say("Looking for all your submissions...")
        ids = list_my_submissions(ib)
    if not ids:
        stop("No submissions were found on this account.")
    say(f"Reading {len(ids)} submission(s)...")
    subs = fetch(ib, ids)
    missing = [i for i in ids if i not in subs]
    changes, totals = plan(subs, cfg)

    # ---- what to tell the person, in the window and on the page
    info = [f"<b>{len(subs)}</b> submission(s) checked, <b>{len(changes)}</b> would change."]
    console = [f"{len(subs)} submission(s) checked, {len(changes)} would change."]
    for r in cfg["rules"]:
        found = totals[r["n"] - 1]
        line = f"FIND number {r['n']}: found {found} time(s)."
        if not found:
            line += " Found nowhere!"
            warns.insert(0, f"FIND number {r['n']} was found nowhere. If you already applied this "
                            f"change before, that is expected. If not, copy the text again from "
                            f"the Edit page of a submission on Inkbunny (not from the normal page).")
        console.append("  " + line + f'   [{short(r["find"], 40)}]')
        info.append(f"{html.escape(line)}<pre>{html.escape(r['find'])}</pre>")
    if cfg["top"]:
        info.append("Add to top: <pre>" + html.escape(cfg["top"]) + "</pre>")
    if cfg["bottom"]:
        info.append("Add to bottom: <pre>" + html.escape(cfg["bottom"]) + "</pre>")
    if missing:
        warns.append(f"These submission numbers were not found: {', '.join(missing)}. "
                     f"Check the numbers in \"{OPTIONS_FILE.name}\".")
    if hidden:
        warns.append("Your Inkbunny account hides some ratings (Mature or Adult), so those "
                     "submissions were NOT checked. To include them, turn those ratings on in "
                     "your Inkbunny settings and run this again.")
    info += [f'<span class="warn">Warning: {html.escape(w)}</span>' for w in warns]

    if applying:
        banner = "These changes are ABOUT TO BE MADE. Go back to the black window to confirm or cancel."
    else:
        banner = "PREVIEW ONLY. Nothing was changed on Inkbunny."
    write_preview("Apply changes" if applying else "Preview", not applying, banner, info, changes)

    say()
    for line in console:
        say(line)
    for w in warns:
        say(f"\nWARNING: {w}")
    say(f'\nThe full list opened in your browser ("{PREVIEW_FILE.name}"). Please read it.')

    if not changes:
        return say("\nNothing needs to change.")
    if not applying:
        return say("\nThis was only a PREVIEW: nothing was changed on Inkbunny.\n"
                   'If everything looks right, use "2 - Apply changes.bat".')

    minutes = max(1, round(len(changes) * (EDIT_DELAY + 0.5) / 60))
    say(f"\nAbout to CHANGE {len(changes)} submission(s) on Inkbunny (about {minutes} minute(s)).")
    say("A backup of each one is saved on this computer first.")
    say("Remember: you use this tool at your own risk (see \"0 - START HERE.txt\").")
    if not load_runs() and not cfg["only_these"] and len(changes) > 3:
        say(f'\nTip: this is your first time. It is safer to try it on one or two submissions first\n'
            f'(write their numbers in "{OPTIONS_FILE.name}", at only_these), check them on\n'
            f"Inkbunny, and then do the rest.")
    if not ask_yes(f"Change {len(changes)} submission(s) now?"):
        return say("Cancelled. Nothing was changed.")

    parts = [f"{len(cfg['rules'])} find and replace"] if cfg["rules"] else []
    parts += ["add to top"] if cfg["top"] else []
    parts += ["add to bottom"] if cfg["bottom"] else []
    perform(ib, changes, "Apply changes: " + ", ".join(parts),
            {"rules": cfg["rules"], "top": cfg["top"], "bottom": cfg["bottom"]})


# ================================================================== Restore
def restore(ib):
    runs = load_runs()
    if not runs:
        stop('There are no backups yet. They are created the first time "2 - Apply changes.bat" '
             "changes something.")
    last = runs[-1]
    say("What do you want to do?\n")
    say(f"  1) Undo the last change      ({pretty(last['run'])}, {len(last['submissions'])} "
        f"submission(s), {last['about']})")
    say("  2) Undo an earlier change    (choose from a list of dates)")
    say("  3) Restore one submission    (choose the submission and the date)\n")
    choice = ask_number("Your choice", 3)
    if choice is None:
        return say("Cancelled. Nothing was changed.")

    if choice == 1:
        targets, about = {k: v["before"] for k, v in last["submissions"].items()}, \
            f"Restore: undo of the change made on {pretty(last['run'])}"
    elif choice == 2:
        say("\nEvery change made so far, newest first:\n")
        newest = list(reversed(runs))
        for n, r in enumerate(newest, 1):
            say(f"  {n:>3}) {pretty(r['run'])}   {len(r['submissions']):>4} submission(s)   {r['about']}")
        say("\nThe submissions changed on that date go back to how they were just BEFORE it.\n"
            "If they were changed again later, those later changes are undone too.")
        n = ask_number("\nWhich one", len(newest))
        if n is None:
            return say("Cancelled. Nothing was changed.")
        r = newest[n - 1]
        targets = {k: v["before"] for k, v in r["submissions"].items()}
        about = f"Restore: back to before {pretty(r['run'])}"
    else:
        versions = {}                              # submission number -> [(run, before, title)]
        for r in runs:
            for sid, v in r["submissions"].items():
                versions.setdefault(sid, []).append((r["run"], v["before"]))
        sids = sorted(versions, key=lambda s: versions[s][-1][0], reverse=True)
        say("\nSubmissions with backups (most recently changed first):\n")
        for n, sid in enumerate(sids, 1):
            say(f"  {n:>3}) #{sid}  {short(versions[sid][-1][1]['title'], 50)}")
        say("\nTip: the number on the left is not the submission number, it is just its place in this list.")
        n = ask_number("\nWhich submission", len(sids))
        if n is None:
            return say("Cancelled. Nothing was changed.")
        sid = sids[n - 1]
        vers = list(reversed(versions[sid]))
        say(f"\nVersions of #{sid} (newest first):\n")
        for k, (run, before) in enumerate(vers, 1):
            say(f"  {k:>3}) as it was just before {pretty(run)}")
        k = ask_number("\nWhich version", len(vers))
        if k is None:
            return say("Cancelled. Nothing was changed.")
        targets = {sid: vers[k - 1][1]}
        about = f"Restore: #{sid} back to before {pretty(vers[k - 1][0])}"
    restore_to(ib, targets, about, runs)


def restore_to(ib, targets, about, runs):
    say("\nReading how those submissions look now...")
    now = fetch(ib, list(targets))
    # What the tool last left in each submission, to notice edits made by hand afterwards.
    last_written = {}
    for r in runs:
        for sid, v in r["submissions"].items():
            if "after" in v and sid in r.get("edited", r["submissions"]):
                last_written[sid] = v["after"]

    changes, gone, already, by_hand = [], [], 0, []
    for sid, target in targets.items():
        if sid not in now:
            gone.append(sid)
            continue
        if same(now[sid], target):
            already += 1
            continue
        if sid in last_written and not same(now[sid], last_written[sid]):
            by_hand.append(sid)
        changes.append({"id": sid, "before": now[sid], "after": dict(target)})

    if already:
        say(f"{already} submission(s) already look like that backup, so they are skipped.")
    if gone:
        say("These were not found on Inkbunny (deleted, or hidden by your rating settings): "
            + ", ".join(f"#{s}" for s in gone))
    if by_hand:
        say(f"\n{len(by_hand)} submission(s) were edited AFTER the tool last changed them "
            f"(probably by hand on Inkbunny):")
        for sid in by_hand:
            say(f"  https://inkbunny.net/s/{sid}")
        say("Restoring them would also remove those later edits. (How they look right now is\n"
            "saved as a backup first, so you could still get those edits back.)")
        if not ask_yes("Include these submissions too?"):
            changes = [c for c in changes if c["id"] not in by_hand]
            say("OK, those are left as they are.")
    if not changes:
        return say("\nNothing to restore.")

    write_preview("Restore", False,
                  "This is what RESTORE is about to do. Go back to the black window to confirm or cancel.",
                  [f"<b>{len(changes)}</b> submission(s) will go back to the backup. "
                   f"Red is how they are now, green is how they will be."], changes)
    say(f'\nThe list of what will change opened in your browser ("{PREVIEW_FILE.name}").')
    say("Remember: you use this tool at your own risk (see \"0 - START HERE.txt\").")
    if not ask_yes(f"Restore {len(changes)} submission(s) now?"):
        return say("Cancelled. Nothing was changed.")
    perform(ib, changes, about)


# ================================================================== start
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    action = sys.argv[1].lower() if len(sys.argv) > 1 else "preview"
    if action not in ("preview", "apply", "restore"):
        stop("Please start the tool with one of the numbered .bat files.")

    if action != "restore":
        read_settings()                            # find mistakes in the files before logging in
    user, password = read_login()
    ib = IB(user, password)
    ib.login()
    say(f"Logged in as {user}.\n")
    try:
        if action == "restore":
            restore(ib)
        else:
            preview_or_apply(ib, applying=(action == "apply"))
    except RuntimeError as e:
        stop(f"Inkbunny did not answer as expected ({e}).\nTry again in a few minutes.")


if __name__ == "__main__":
    main()
