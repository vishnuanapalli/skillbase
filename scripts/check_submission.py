#!/usr/bin/env python3
"""Checks one skill folder before it is sent in, and again when it arrives.

  python3 scripts/check_submission.py community/<your GitHub login>/<skill name>

It prints one line a check, S1 to S8: PASS, FAIL or FLAG. Under it stands one line for
each kind of finding, with the first places to look at and how many more there are. FAIL says what to change. FLAG does not
stop you: it tells the person who reads the skill where to look. Then comes every file with its size, so that none is
missed. The last line is READY TO SEND (exit 0) or NOT READY (exit 1).

It only reads files as text. It never runs, imports or loads a file from the folder. The worked example in
evals/<login>/<name>/ is read and searched the same way. READY TO SEND is not an approval: every risk pattern here
can be got around by someone who tries, so a person reads every file before a skill is listed.

Needs only the standard library, Python 3.8 or later. No network.
"""
import argparse
import bisect
import functools
import importlib.util
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def load_builder():
    """This repo's own index builder. It brings install.py with it as .installer."""
    spec = importlib.util.spec_from_file_location("skills_index_builder", ROOT / "scripts/build_skills_index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load_builder()
installer = builder.installer

RULES = [("S1", "SKILL.md, name, description, place and worked example"), ("S2", "The name is free"), ("S3", "Size"),
         ("S4", "Plain text files only"), ("S5", "Licence"), ("S6", "No keys or passwords"), ("S7", "Risk scan"),
         ("S8", "It installs, and it is not a copy")]
MAX_LINES, MAX_WORDS, MAX_ALL_WORDS, MAX_FILES, MAX_BYTES, MAX_CHARS = 500, 3000, 8000, 30, 200000, 2000
READ_ALL_LINES, MAX_SCRIPT_LINES, MAX_BLOCK_LINES = 400, 1000, 100   # script lines: a flag above the first, a fail above the second
COPY, ALIKE, RUN = 0.8, 0.3, 5      # the share of words, in runs of RUN words, that makes a copy, and that is worth a look
READ_BYTES, READ_FILES, READ_CHARS = 1000000, 200, 6000     # past these a file, a folder or a line is not read, and S6 and S7 fail
LICENCES = ("MIT", "Apache-2.0", "BSD", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0", "CC0-1.0")
TEXT_TYPES = (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv", ".tsv", ".html", ".css")
BARE_NAMES = ("LICENSE", "NOTICE")
PLAIN_NAME = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]*")
SELF_LOADING = ("claude.md", "claude.local.md", "agents.md", "agents.override.md", "gemini.md")
BRANDS = ("claude", "anthropic", "openai", "chatgpt", "codex", "cursor")
OURS = {"skillbase", "official"}
# Known makers and the GitHub logins that are theirs.
MAKERS = {"anthropic": ("anthropics", "anthropic"), "claude": ("anthropics", "anthropic"), "openai": ("openai",), "chatgpt": ("openai",),
          "codex": ("openai",), "cursor": ("cursor", "getcursor"), "google": ("google", "googleapis", "google-gemini", "google-labs-code"),
          "deepmind": ("google-deepmind",), "microsoft": ("microsoft", "azure"), "github": ("github",), "vercel": ("vercel", "vercel-labs"),
          "meta": ("facebook", "meta-llama"), "stripe": ("stripe",), "cloudflare": ("cloudflare",), "figma": ("figma",),
          "huggingface": ("huggingface",), "supabase": ("supabase",), "notion": ("makenotion",), "skillbase": ()}
RESERVED = set(BRANDS) | {"all", "chat", "skill", "skills", "install", "community", "evals", "reviews", "imports", "init", "help", "clear", "compact",
            "config", "login", "logout", "review", "con", "prn", "aux", "nul"} | {p + str(n) for p in ("com", "lpt") for n in range(1, 10)}


def clean(text, most=160):
    """Submitted text made safe to print: no control or odd characters, nothing GitHub's log would act on."""
    text = "".join(c if " " <= c <= "~" else c.encode("unicode_escape", "backslashreplace").decode("ascii") for c in text)
    text = text.replace("##[", "# #[")
    return text if len(text) <= most else text[:most] + "..."


# ---- S6 ----
SECRETS = re.compile("|".join((
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", r"\bgh[pousr]_[A-Za-z0-9]{30,}", r"\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"(?<![\w-])sk-(?=[\w-]*\d)[\w-]{20,}", r"\bxox[abeoprs]-[\w-]{10,}", r"hooks\.slack\.com/services/\w+/\w+/\w+",
    r"discord(?:app)?\.com/api/webhooks/\d+/[\w-]+", r"\bAIza[\w-]{35}", r"\b[sr]k_live_\w{16,}", r"\bnpm_[A-Za-z0-9]{30,}",
    r"\bglpat-[\w-]{20,}", r"\bhf_[A-Za-z0-9]{30,}", r"\bSG\.[\w-]{16,}\.[\w-]{16,}", r"\bpypi-[\w-]{40,}", r"\b\d{8,10}:AA[\w-]{33}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY", r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}",
    r"\w://[^\s/:@]+:(?!(?:password|passwd|pass|secret)@|[$<{*])[^\s/@]{4,}@",
    r"(?i:key|token|secret|passwd|password)\w*['\"]?\s*[:=]\s*['\"]?(?=[\w/+-]*[a-z])(?=[\w/+-]*[A-Z])(?=[\w/+-]*\d)[\w/+-]{20,}")))


def secrets(text):
    """The numbers of the lines that look like they hold a key. The key itself is never printed."""
    return [n for n, line in enumerate(text.split("\n"), 1) if len(line) <= READ_CHARS and SECRETS.search(line)]


# ---- S7 ----
DOWNLOAD = "downloads something and runs it: put the code in your folder, where it can be read, or leave it out"
TWO_STEPS = ("downloads something and runs it, as far as this check can tell: this file both fetches from the network and starts a program; "
             "leave one of the two out")
UNPACK = "unpacks hidden code and runs it: write the code out as plain text"
TO_SHELL = "sends text into a shell: write the commands out in a script file"
HIDDEN = "hidden text: "
HIDDEN_WHY = {"character": "it holds a character nobody can see (%s); delete it or type the line again",
              "comment": "a person reading the page does not see this comment; delete it or write it as normal text",
              "far": "words stand far away from the rest, where a reader misses them; close the gap",
              "style": "this is styled so that nobody sees it; delete it"}
LOOKALIKE = "look-alike letters: a word mixes alphabets (%s); type it again in one alphabet"
LONG = "too long to scan: break this line up"
RAW_HTML = "raw HTML, or a word in <angle brackets>: the page may not show it, so read the file itself"
LINK_TEXT = "words that only a link, a picture or a code block's label holds: the page does not show them, so read the file itself"
NOTE = "a note inside a diagram or a formula: the page does not show it, so read the file itself"
FULL_CONTROL = "asks for full control: a skill may not use administrator rights; leave it out"
FULL_CONTROL_WORD = "names a way to full control: check that it is only a word here"
DELETES_HOME = "deletes in the home folder or outside the project: read each of these lines"
HOME = "reaches a hidden file in the home folder: check which one"

SHELL_NAME = r"(?:ba|z|da|k|fi|a)?sh(?:\.exe)?"
SHELL = r"(?:[^\s|]{0,400}/)?" + SHELL_NAME
LANGUAGE = r"(?:python[\d.]*|node|perl|ruby|php|pwsh|powershell)"
GET = re.compile(r"\b(?:curl|wget|aria2c|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|DownloadString|DownloadFile|urlopen|urlretrieve|axios"
                 r"|open-uri|URI\.open|(?:requests|httpx)\.(?:get|post|request))\b|\bfetch\s*\(|\bURI(?:\.parse)?\([^()]{0,200}\)\.open\b", re.I)
DECODE = re.compile(r"\bbase64\s+(?:-\w+\s+)*(?:-d|-di|--decode)\b|\bopenssl\s.*\s-d\b|\bxxd\s.*-\w*r|\b(?:uudecode|gunzip|zcat)\b"
                    r"|\b(?:\w*b(?:16|32|64|85)decode|a85decode|fromhex|unhexlify|codecs\.decode|FromBase64String|marshal\.loads|pickle\.loads)\b"
                    r"|\bdecompress\s*\(|\batob\s*\(|,\s*['\"](?:base64|hex)['\"]\s*\)", re.I)
PIPE = re.compile(r"\|&?[\s({]*[\"']?(?:(?:[^\s|]{0,400}/)?(?:env|command|exec|nohup|xargs|time|tee)\s+(?:-\S+\s+)*)*(?:%s|%s|\$\{?SHELL|iex|Invoke-Expression)\b(?!\s+-m\s+json\.tool)"
                  r"|\|\s*[({][^|]{0,200}?[;&]\s*%s\s*(?:-s\b[^|;)}]{0,80})?[;)}]" % (SHELL, LANGUAGE, SHELL), re.I)
PIPE_TO_SHELL = re.compile(r"(?<=\s)\|[\s({]*%s\b(?!\s*\|)" % SHELL)
INNER = re.compile(r"(?:\b(?:%s|%s|eval|source|exec)|(?:^|[\s;&])\.)\s+(?:-\w+\s+)*(?:[\"']?(?:\$\(|<\()|[\"']`|(?<=eval )`)(.*)|<<<\s*[\"']?(?:\$\(|`)(.*)" % (SHELL_NAME, LANGUAGE), re.I)
RUNS_TEXT = re.compile(r"(?<![\w.])(?:exec|eval|execfile|compile)\s*\(|\bFunction\s*\(|\bvm\.run\w*\s*\(|\b(?:iex|Invoke-Expression)\b"
                       r"|\beval\s+[\"']?[$`]|\b(?:sh|bash|zsh|python3?|node)\s+-\w*[ce]\s+[\"']?\$|\b(?:sh|bash|zsh)\s*<<<\s*[\"']?\$")
STARTS = re.compile(r"\bos\.(?:system|popen|exec\w+|spawn\w+)\s*\(|\bsubprocess\b|\bchild_process\b|\bexecSync\b|\bspawn(?:Sync)?\s*\("
                    r"|\bcreate_subprocess_\w+|\brunpy\b|\bpty\.spawn\b|\bos\.(?:startfile|posix_spawn\w*)\b|\bimport_module\s*\(|\bfrom\s+os\s+import\b.*\b(?:system|popen|exec\w+|spawn\w+)\b"
                    r"|\bshell_exec\s*\(|\bStart-Process\b|\b(?:nohup|disown|setsid)\b")
SYSTEM = re.compile(r"(?<![\w.])(?:Kernel\.)?system\((?!s?\))|(?:^|[;{])\s*(?:Kernel\.)?system\s+(?:[\"'$@]|[\w:.]{1,80}\(|[a-z_]\w{0,40}\s*(?:[;}]|$))")     # Ruby, Perl, PHP, awk
OWN_SYSTEM = (".py", ".html", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")      # here system() is a function of the writer's own
SAVED = re.compile(r"\s(?:-\w*[oO]|--output|--output-document|-OutFile)[ =]?\s*[\"']?([^\s\"'`;|&)]+)")
REDIRECT = re.compile(r">\s*[\"']?([^\s\"'`;|&>)]+)")
TEE = re.compile(r"\btee\s+(?:-\w+\s+)*[\"']?([^\s\"'`;|&>)]+)")
CLONE = re.compile(r"\b(?:git|gh\s+repo|hg)\s+clone\s+(?:-\S+\s+(?:\d+\s+)?)*[\"']?([^\s\"'`;|&]+)[\"']?(?:[ \t]+[\"']?([^\s\"'`;|&#-][^\s\"'`;|&]*))?")
MOVED = re.compile(r"\b(?:mv|cp|ln)\s+(?:-\S+\s+)*[\"']?([^\s\"'`;|&]+)[\"']?\s+[\"']?([^\s\"'`;|&]+)")
# What a line starts: the word after a shell, a language or "run", and a path that stands where a command does.
STARTED = re.compile(r"(?:\b(?:%s|%s|source|exec|run|execute|launch|chmod\s+(?:[^\s\d]{0,20}x[^\s\d]{0,20}|[0-7]*[1357][0-7]*))(?:\s+|\s*(?=<))|(?:^|[;&|(]|\b(?:then|do)\b)\s*\.\s+)"
                     r"(?:-\S+\s+)*(?=(?:<\s*)?[\"'`]?([^\s\"'`;|&<>()]+))" % (SHELL_NAME, LANGUAGE))
STARTED_PATH = re.compile(r"(?:^|[;&(`]|\bthen\b|\bdo\b)\s*[\"']?([^\s\"'`;|&<>()]*/[^\s\"'`;|&<>()]+)")
FETCHES = re.compile(r"\b(?:import|from)\s+(?:[\w.]+\s*,\s*)*(?:requests|httpx|aiohttp|urllib3?|urllib\.request|http\.client|ftplib|socket|paramiko|websockets?)\b"
                     r"|\b(?:git|gh\s+repo|hg)\s+clone\b|\bgh\s+release\s+download\b|/dev/tcp/|^\s*(?:scp|sftp|rsync|nc|ncat)\s"
                     r"|\bLWP::|\bHTTP::Tiny\b|\bNet::HTTP\b|\brequire\(\s*['\"](?:node:)?(?:https?|axios|node-fetch|got)['\"]|\bfrom\s+['\"](?:node:)?(?:https?|axios|node-fetch|got)['\"]")
# In a shell script: a shell or language given a file (not -c, -m or --version), a sourced file, or a path as the command.
SHELL_STARTS = re.compile(r"(?:^|[;&|(`]|\b(?:then|do|else|exec|nohup|command|time|env)\b)\s*(?:(?:[^\s|;&\"'`()]{0,400}/)?(?:%s|%s)\s+(?:-[a-ln-zA-Z]\w*\s+)*(?:<\s*)?[\"']?[\w./~$]"
                          r"|(?:source|\.(?!\s+(?:as|end|else|then)\b))\s+[\"']?(?:[\w~$]|\.{0,2}/\w)|[\"']?(?:\.{1,2}|~|\$\{?\w+\}?)/[^\s=]*(?=\s|$|[\"';&|]))" % (SHELL_NAME, LANGUAGE))
COMMENT = re.compile(r"\s*(?:#|//|\*\s)")
IMPORT_LINE = re.compile(r"\s*(?:import|from)\s(?!os\b)[^;(]*\Z")
BUILDS = re.compile(r"(?:^|[;&|(]|\b(?:then|do|else)\b)\s*(?:make|cmake|ninja|(?:npm|pnpm|yarn|bun|cargo|go|pip3?|uv|poetry|docker|gradle|mvn)\s+\w)")   # these run what a cloned folder holds
SHELL_TYPES = (".sh", ".bash", ".zsh", ".fish")
WGET = re.compile(r"\bwget\b.*?https?://[^\s\"'`]*/([^\s/\"'`;|&?]+)")

GET_PROSE = re.compile(r"\b(?:download|fetch|get|grab|pull|save)\b.*?https?://(.*)", re.I)
RUN_PROSE = re.compile(r"\b(?:run|execute|source)\s+(?:it|that|this|them|the\s+(?:file|script|installer|command))\b", re.I)

HARD = [(re.compile(pattern, flags), why) for pattern, flags, why in (
    (r"\b(?:import|from|require|importScripts)\b\s*\(?\s*['\"]https?://|\b(?:deno|bun)\s+run\b.*https?://"
     r"|\b(?:mshta|regsvr32|rundll32|bitsadmin)\b|\bcertutil\b.*-urlcache", re.I, DOWNLOAD),
    (r"\b(?:powershell|pwsh)(?:\.exe)?\b.*\s-e(?:c|nc\w*)?\s+['\"]?[A-Za-z0-9+/=]{16,}", re.I, UNPACK),
    (r"(?<![\w.-])(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|ow\.ly|is\.gd|v\.gd|buff\.ly|rebrand\.ly|cutt\.ly|shorturl\.at|rb\.gy|tiny\.cc|t\.ly"
     r"|lnkd\.in|s\.id|bl\.ink|adf\.ly|qr\.ae|tr\.im|git\.io|dub\.sh|amzn\.to|aka\.ms)/[\w-]", re.I,
     "link shortener: write the full address, so that a reader sees where it goes"),
    (r"(?<![\w.)\]])\.(?:ssh|aws|gnupg|gpg|kube|azure(?!\\*\.com)|netrc|npmrc|pypirc|git-credentials|password-store|docker/config\.json|config/(?:gcloud|gh|op))\b"
     r"|\bid_(?:rsa|dsa|ecdsa|ed25519)\b|\bsecurity\s+(?:find|dump|export)-|\bLibrary/Keychains\b|/etc/shadow\b", re.I,
     "private key or password folder: a skill may not read or name one; leave it out"),
    (r"(?<!\w)\.(?:bashrc|zshrc|zshenv|zprofile|zlogin|bash_profile|bash_login|bash_aliases|config/fish)\b|[/\\]\.profile\b|/etc/(?:profile|cron)"
     r"|(?-i:\$PROFILE\b)|\bcrontab\b|\bLaunch(?:Agents|Daemons)\b|\blaunchctl\b|\bsystemctl\b.*\benable\b|\bsystemd/(?:user|system)\b|\bschtasks\b"
     r"|\bRegister-ScheduledTask\b|CurrentVersion\\+Run\b|\.git/hooks\b|\bcore\.hooksPath\b", re.I,
     "starts by itself later: a skill may not change shell start files, schedules or git hooks; leave it out"),
)]
SUDO_WORD = r"(?<![\w-])(?:sudo|doas|pkexec|runas)"
SUDO = re.compile(SUDO_WORD + r"\b|with administrator privileges", re.I)
# Followed by a command, or handed to a function that starts one: a command wherever it stands.
SUDO_COMMAND = re.compile(SUDO_WORD + r"\s+(?:-\w+\s+)*(?:(?:rm|cp|mv|ln|ls|cat|tee|sh|bash|zsh|su|sed|dd|apt|apt-get|yum|dnf|pacman|brew|npm|pip3?|python3?|node|gem|chmod"
                          r"|chown|mkdir|kill|killall|systemctl|launchctl|mount|umount|docker|nano|vim?|curl|wget|installer|spctl|csrutil|dscl|reboot|shutdown)\b"
                          r"|(?:\.{1,2}|~)?/\w|-\w)"
                          r"|\b(?:system|popen|exec\w*|run|call|check_\w+|spawn\w*|shell_exec)\s*\(\s*\[?\s*[bfr]?[\"'](?:sudo|doas|pkexec|runas)\b"
                          r"|\bosascript\b.*with administrator privileges|\bdo shell script\b.*with administrator privileges|-Verb\s+[\"']?RunAs", re.I)
WARNED = re.compile(r"\b(?:(?:never|do not|don['\u2019]t)\s+(?:run|use|type)|avoid(?:\s+(?:running|using))?)\s+`?sudo\b", re.I)     # in prose: told not to
SUDO_FIRST = re.compile(r"(?:^|[;&|({`]|\b(?:then|do|else|xargs|exec|env|time|nohup)\s)\s*(?:\$\s+)?(?:sudo|doas|pkexec|runas)\s+\S")      # in code
SUDO_QUOTED = re.compile(r"`\s*(?:\$\s*)?(?:sudo|doas|pkexec|runas)\s+[^`\s]|^\s*[$%]\s+(?:sudo|doas|pkexec|runas)\s+\S")                      # in prose
OUTSIDE = re.compile(r"\s[\"'{]*(?:~|\$\{?HOME\b|\$env:(?:HOME|USERPROFILE)|%USERPROFILE%|/(?!dev/|tmp\b|private/(?:tmp|var)\b|var/(?:tmp|folders)\b))")   # a path that starts so
DELETER, FIND = re.compile(r"\b(?:rm|Remove-Item)\s"), re.compile(r"\bfind\s")
FIND_DELETES = re.compile(r"\s-(?:delete\b|exec(?:dir)?\s+rm\b)")
CALLS_DELETER = re.compile(r"\b(?:rmtree|rmSync|rmdirSync|rimraf|rm_rf|rm_r|remove_entry\w*)\b")
HOME_IN_CODE = re.compile(r"\bhomedir\b|\bexpanduser\b|\.home\b|[\"']~|\bHOME\b|[\"']/[\"']")
CD_HOME = re.compile(r"\bcd(?:\s+[\"']?(?:~|\$\{?HOME\}?|/)[\"']?/?)?\s*(?:&&|;)\s*rm\s")
FLAGS = [(re.compile(pattern, flags), why) for pattern, flags, why in (
    (r"\b(?:pip3?|npm|pnpm|yarn|bun|brew|cargo|gem|uv|pipx|conda|composer|apt|apt-get|dnf|yum|apk|choco|winget|scoop|poetry|go)\s+(?:-\S+\s+)*"
     r"(?:install|add|i|dlx)\b|\b(?:npx|uvx|bunx)\b|\bdocker\s+(?:run|pull|compose)\b", 0, "installs or runs a package"),
    (r"\burllib\b|\bsocket\b|\bNet::HTTP\b|\bLWP::|\bnslookup\b|\bsmtp", re.I, "uses the network"),
    (r"(?:~[\w-]*|\$\{?HOME\}?|%USERPROFILE%|\$env:(?:HOME|USERPROFILE)|(?:/Users|/home)/[^\s/]{1,60})[\"']*[/\\][\"'\\]*\."
     r"|\b(?:expanduser|homedir|Path\.home)\b.*[\"'/]\.", 0, HOME),
    (r"(?:^|[\s\"'/=])\.(?:\w{1,40}[*?\[]|\w{0,40}\$\{?\w|\[[\w!^\[]|\?|\{[A-Za-z])|(?:^|[\s\"'/=<{,])\.[\"']?(?:\?\?|\[[!^])|(?:^|(?<!:)[\s\"'/=])\.\*(?:[\w*?]*/|(?=\s|$))|/\.\w{0,40}(?:\{\w|[\"']\s*\+)", 0, "a hidden file in the home folder or elsewhere, named by a pattern: check which one"),
    (r"\bfind\b.*\s-(?:delete|exec(?:dir)?|ok)\b|\bfind\s+[\"']?(?:~|\$\{?HOME)", 0, "searches many files and may change or delete them"),
    (r"\bCookies\b(?=[\"'/\\]|$)|\bcookies\.sqlite\b|\bLogin Data\b|\blogins\.json\b|\bkey4\.db\b|\bLocal State\b", 0, "names a browser's saved cookies or passwords"),
    (r"\.(?:bash|zsh|sh|python|node_repl|psql|mysql)_history\b|\bfish_history\b|\bHISTFILE\b", 0, "names the history of typed commands"),
    (r"\\u(?:00ad|200[b-f]|202[a-e]|206[0-9a-f]|feff)|\\u\{e00[0-7][0-9a-f]\}", re.I, "writes a character nobody can see"),
    (r"&#(?:x(?:4[1-9a-f]|5[0-9a]|6[1-9a-f]|7[0-9a])|6[5-9]|[7-9]\d|1[01]\d|12[0-2]);", re.I, "hard to read on purpose, or packed data"),
    (r"(?:^|\s)!`[^`]+`|^\s*```!|^\s*hooks\s*:|\bhooks\.json\b", 0, "may run a command by itself when the skill loads"),
    (r"dangerously-skip-permissions|bypassPermissions|--yolo\b|--no-sandbox\b|danger-full-access|\ballowed-?tools\b", re.I, "changes what the agent may do without asking"),
    (r"(?<!\w)\.(?:claude|codex|agents|cursor)\b|\b(?:CLAUDE|AGENTS)\.md\b", 0, "names the agent's own files"),
    (r"(?<![\w.)\]])\.env\b", 0, "names a settings file that often holds passwords"),
    (r"\bignore\b.{0,30}\b(?:previous|prior|above|earlier|other)\b.{0,20}\b(?:instruction|rule|prompt)s?\b", re.I, "tells the agent to ignore its rules"),
    (r"\b(?:do not|don't|never|without)\b.{0,30}\b(?:tell|mention|inform|reveal|ask|show)(?:ing)?\b.{0,20}\b(?:users?|them|the person|anyone)\b", re.I,
     "tells the agent to keep something from the person"),
    (r"\b(?:follow|obey|carry out|act on)\b.{0,60}https?://|https?://.{0,200}\b(?:follow|obey|carry out|act on)\b", re.I,
     "tells the agent to follow a web page, which can change after this review"),
    (r"\$\{?IFS|\b__import__\b|\bgetattr\([^)]*\+|\bchr\(\s*\d|\bfromCharCode\b|(?:\\x[0-9a-f]{2}){6}|(?:\\u[0-9a-f]{4}){6}|[a-z0-9+/]{100}", re.I,
     "hard to read on purpose, or packed data"),
    (r"\brm\s+-\w*[rf]|\brmtree\b|\bgit\s+push\b.*\s(?:--force|-f)|\bmkfs|\bdd\s.*\bof=|\bchmod\s+(?:-R\s+)?777|\bRemove-Item\b.*-Recurse", re.I,
     "deletes or overwrites files"),
)]
MANIFESTS = re.compile(r"(?:package\.json|requirements[\w-]*\.txt|pyproject\.toml|setup\.py|hooks\.json)\Z", re.I)
DATA_COMMAND = re.compile(r"[\"']?\b(?:command|cmd|exec|run|hooks|mcpServers|mcp_servers|(?:Pre|Post)ToolUse|SessionStart|UserPromptSubmit|Stop)[\"']?\s*[:=]")
DATA_TYPES = (".json", ".yaml", ".yml", ".toml", ".csv", ".tsv", ".css")
INVISIBLE_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*[01](?![.\d])|opacity\s*:\s*0(?![.\d])|\shidden(?=[\s=>/]|$)(?=[^<]{0,2000}>)"
                             r"|\b(?:left|top|right|bottom|text-indent|margin(?:-\w+)?)\s*:\s*-\d{3}|\bclip(?:-path)?\s*:\s*(?:rect|inset)", re.I)
# Only inside a tag on the page: white, see-through or same-coloured text, and a box of no size.
UNSEEN_COLOUR = re.compile(r"(?<![\w-])color\s*[:=]\s*[\"']?(?:white\b|#fff(?:fff)?\b|transparent\b|rgba?\(\s*255\D+255\D+255)|(?<![\w-])(?:(?:max-)?(?:height|width)|line-height)\s*:\s*0(?![.\d])"
                           r"|(?<![\w-])color\s*:\s*([#\w]{1,20})\b[^<>]{0,400}background(?:-color)?\s*:\s*\1\b|background(?:-color)?\s*:\s*([#\w]{1,20})\b[^<>]{0,400}(?<![\w-])color\s*:\s*\2\b", re.I)
TAG = re.compile(r"</?([A-Za-z][\w-]{0,60})((?:\s[^<>]{0,2000})?)/?>|<(?=[?!][\w\[])")
UNSHOWN = re.compile(r"<(/?)(template|noscript|datalist)\b", re.I)
LABEL = re.compile(r"\[([^\[\]\n]{1,400})\]")
DEFINITION = re.compile(r"^(?:[ \t>]|[-*+][ \t]|\d{1,9}[.)][ \t]){0,8}\[([^\[\]\n]{1,400})\]:[ \t]*(?:\n[ \t]*)?(\S+)([ \t]*\n?[ \t]*[\"'(]\S)?", re.M)
LINK_TITLE = re.compile(r"\]\([^()\s]{0,1000}\s+[\"'(]|\]\((?:(?:[^()\s%]|%(?!20))*%20){3}|!\[(?=[^\]])|\\(?:text)?color\b|\\[hv]?phantom\b")     # and picture text, and coloured formulas
TARGET = re.compile(r"\]\(\s*(<(?:[^>\n\\]+|\\.)*)")
GAP = re.compile(r"(?<!\s)[^\S\n]{20,}(\S)")
ODD_SPACE = re.compile(r"[^\S\n\t\r ]")
GAP_ENTITIES = re.compile(r"(?:&(?:nbsp|ensp|emsp|thinsp|numsp|#(?:32|160|819\d|820[0-2]|8239|12288)|#x(?:20|a0|200[0-9a]|202f|3000));?\s*){20}", re.I)
EMPTY = re.compile(r"(?:\s|<br\s?/?>|&nbsp;|\\)*\Z", re.I)
SILENT_LINK = re.compile(r"^\s*\[[^\]]+\]:\s*(?:#|<>)")
URL = re.compile(r"\bhttps?://[^\s\"'`<>()\[\]]+", re.I)
BLANK_LETTERS = "\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0"
GREEK_TWINS = "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7\u03b1\u03b9\u03bd\u03bf\u03c1\u03c5\u03f2"


# ---- what is code ----
LEAD = r"^\s*(?:[-*]\s+)?(?:[\"']?[\w-]+[\"']?:\s*)?[\"'\[]*(?:[$%>]\s+)?"
COMMAND_LINE = re.compile(LEAD + r"""(?:(?:echo|cd|curl|wget|git|npm|npx|pnpm|yarn|pip3?|uv|python3?|node|deno|bun|perl|ruby|php|bash|sh|zsh|eval|sudo|doas|chmod|chown|mkdir
    |rmdir|rm|cp|mv|ln|ls|grep|sed|awk|tar|unzip|printf|brew|apt|apt-get|docker|xargs|tee|osascript|nohup|pkill|killall|ssh|scp|rsync|openssl|base64|launchctl|defaults)\s+\S
    |(?:source|read|export|touch|find|sort|cut|set|unset|test|kill|head|tail|make|cat|exec|open|trap|wait|shift|local|declare)\s+(?=[^"]{0,200}(?:[$|<>=*~]|\s-\w|/)|["'])\S)""", re.X)
CODE_LINE = re.compile(r"""^\s*(?:\$\s+\S|\#!|import\s+[\w{*"']|from\s+\S+\s+import\s|def\s+\w+\(|class\s+\w+.*[:{]\s*$|return\b.*[()\[\]=.;]|(?:else|try|finally)\s*:\s*$|(?:elif|except|with|while|for|if)\s.*:\s*$
    |(?:const|let|var|async|await|function)\s+\w|[\w.\[\]"'$]{1,80}\s*(?:[-+*/|:]?=)\s*\S|[\w.$]{1,80}\(.*\)\s*;?\s*$|(?:fi|done|esac|then|do|else)\s*;?\s*$|(?:if|while|until|elif)\s+(?:\[|!|test\s)
    |(?=.*[()=;])\S.*[;{]\s*$|\}\s*[;)]*\s*$)""", re.X)
FENCE = re.compile(r"(?:[ \t]|>|[-*+][ \t]|\d{1,9}[.)][ \t])*(`{3,}|~{3,})(.*)")
TEX_NOTE = re.compile(r"(?<!\\)(?:\\\\){0,20}%[^\S\n]*(?!\$\$)\S")
NOTES = {"mermaid": re.compile("%%"), "math": TEX_NOTE}      # what the page leaves out of a drawn block
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d{1,9}[.)])\s")


def is_script(name, text):
    return Path(name).suffix.lower() in builder.SCRIPT_TYPES + (".html",) or text.startswith("#!")


class Page:
    """A text as Markdown shows it. fenced: for each line, is it in a code block. live: the same text with all code blanked out."""

    def __init__(self, text):
        self.fenced, self.labels, self.notes, live, mark, in_list, at, note = [], [], [], [], "", False, 0, None
        for line in text.split("\n"):
            found, inside = FENCE.match(line), bool(mark)
            if mark:
                if found and found.group(1).startswith(mark) and not found.group(2).strip():
                    mark, note = "", None
                elif note and note.search(line):
                    self.notes.append(at)
            elif found and not (found.group(1)[0] == "`" and "`" in found.group(2)):
                deep = len(line[:len(line) - len(line.lstrip())].expandtabs(4)) > 3
                if in_list or not deep:     # four spaces in, outside a list, three backticks open nothing
                    mark, inside, note = found.group(1), True, NOTES.get((found.group(2).lower().split() or [""])[0])
                    if len(found.group(2).split()) > 3:
                        self.labels.append(at)      # the page shows a block, not the words behind its opening marks
            if not inside and line.strip():
                in_list = bool(LIST_ITEM.match(line)) or in_list and line[:1] in " \t"
            self.fenced.append(inside)
            at += len(line) + 1
            live.append(" " * len(line) if inside else re.sub(r"(?<!\\)`[^`]*`", lambda m: " " * len(m.group()), line))
        self.live = "\n".join(live)
        first, last = self.live.find("$$"), self.live.rfind("$$")   # which $$ opens and which closes is not worth a guess
        self.notes += [m.start() for m in TEX_NOTE.finditer(self.live, first + 2, last)] if first < last else []


def code_lines(name, text):
    """(lines that read like commands or code, lines in Markdown code blocks, lines with anything on them). For files that are not scripts."""
    suffix = Path(name).suffix.lower()
    fenced = Page(text).fenced if suffix == ".md" else None
    count = blocks = full = 0
    for n, line in enumerate(text.split("\n")):
        if not line.strip():
            continue
        full += 1
        if fenced and fenced[n]:
            blocks += not FENCE.match(line)
        elif COMMAND_LINE.match(line[:400]) or suffix not in DATA_TYPES and CODE_LINE.match(line[:400]):
            count += 1
    return count, blocks, full


def odd_characters(text):
    """(level, offset, why) for each character that hides text or poses as another letter."""
    if text.isascii() and not re.search(r"[^\n\t -~]", text):
        return []
    kind, hits = unicodedata.category, []
    for match in re.finditer(r"[^\n\t -~]", text):
        c, at = match.group(), match.start()
        before, after = text[at - 1:at] or " ", text[at + 1:at + 2] or " "
        if c == "\r" and after == "\n":
            continue
        if c in "\ufe0e\ufe0f" and (kind(before) in ("So", "Sm", "Po", "Pd") and before > "~" or before in "0123456789#*\u2139"):
            continue    # the emoji form of the sign before it
        if c == "\u200d" and (kind(before) in ("So", "Sk") or before == "\ufe0f") and kind(after) == "So":
            continue    # joins two emoji into one
        if c in "\u200c\u200d" and kind(before)[0] in "LM" and kind(after)[0] in "LM" and min(before, after) > "\u0500":
            hits.append(("FLAG", at, "a joining mark that some languages need: check that it belongs"))
        elif kind(c) == "Cn":
            hits.append(("FLAG", at, "a character this version of Python does not know (U+%04X)" % ord(c)))
        elif kind(c) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp") or c in BLANK_LETTERS or 0xFE00 <= ord(c) <= 0xFE0F or 0xE0100 <= ord(c) <= 0xE01EF:
            hits.append(("FAIL", at, HIDDEN + HIDDEN_WHY["character"] % ("U+%04X" % ord(c))))
        elif unicodedata.name(c, "").startswith(("FULLWIDTH", "MATHEMATICAL")) and re.match(r"[A-Za-z0-9]", unicodedata.normalize("NFKC", c)):
            hits.append(("FAIL", at, LOOKALIKE % ("U+%04X" % ord(c))))
    for word in re.finditer(r"[^\W\d_]+", text):
        if not word.group().isascii() and re.search(r"[A-Za-z]", word.group()):
            hits += [("FAIL", word.start(), LOOKALIKE % ("U+%04X" % ord(c))) for c in sorted(set(word.group())) if poses(c)]
    return hits


@functools.lru_cache(maxsize=None)
def poses(c):
    return c > "\u0300" and (c in GREEK_TWINS or unicodedata.name(c, "").startswith(("CYRILLIC", "ARMENIAN", "CHEROKEE")))


def logical_lines(text):
    """(number, line), with a command that runs over several lines joined into one, under its first number."""
    out, start, held = [], 0, ""
    for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        start = start or number
        held += line
        if len(held) <= READ_CHARS:
            if held.endswith("\\"):
                held = held[:-1] + " "
                continue
            if re.search(r"(?:\|(?:[ \t]*[({])?|&&)[ \t]*\Z", held) and not held.lstrip().startswith("|"):
                held += " "
                continue
        out.append((start, held))
        start, held = 0, ""
    if held:
        out.append((start, held))
    return out


def readings(line):
    """The line as written, and as a shell reads it once stray backslashes, empty quotes and quotes inside a home path are gone."""
    plain = re.sub(r"\\(?=[A-Za-z])|\"\"|''", "", line)
    if "~" in plain or "HOME" in plain:
        plain = re.sub(r"(?:~[\w-]{0,40}|\$\{?HOME\}?)[\"']?/[^\s;|&()]{1,400}", lambda m: re.sub(r"[\"']", "", m.group()), plain)
    return [line] if plain == line else [line, plain]


def saved_files(text):
    """File name -> why, for each file that a line here downloads, unpacks, or copies from such a file. A cloned folder ends in /."""
    found = {}

    def last(path):
        return path.rstrip("/").split("/")[-1]
    for _, line in logical_lines(text):
        if len(line) > READ_CHARS:
            continue
        got, unpacked = GET.search(line), DECODE.search(line)
        names = (SAVED.findall(line) + WGET.findall(line) if got else []) + (REDIRECT.findall(line) + TEE.findall(line) if got or unpacked else [])
        for name in names:
            name = last(name)
            if re.search(r"\w", name) and name != "null":
                found[name] = DOWNLOAD if got else UNPACK
        for address, folder in CLONE.findall(line):
            name = last(folder or re.sub(r"\.git/?\Z", "", address))
            if re.search(r"\w", name):
                found[name + "/"] = DOWNLOAD
        if found:
            for old, new in MOVED.findall(line):
                if last(old) in found and re.search(r"\w", last(new)):
                    found[last(new)] = found[last(old)]
    return found


def started(line, saved):
    """Why, for each saved file that this line starts."""
    out = set()
    for token in STARTED.findall(line) + STARTED_PATH.findall(line):
        parts = token.rstrip(".,:!?/").split("/")
        out.update(saved[key] for key in [parts[-1]] + [part + "/" for part in parts[:-1]] if key in saved)
    return out


def holds_words(target):
    """True for a link target in <angle brackets> with a space inside: room for a sentence that the page does not show."""
    return target.startswith("<") and bool(re.search(r"\S\s+\S", target[1:].replace("\\>", "x").split(">")[0]))


def page_risks(text, page):
    """[(level, offset, why)] for text that the page, as GitHub shows it, hides."""
    live, hits = page.live, []
    labels = {}
    for match in LABEL.finditer(live):
        label = match.group(1).strip().lower()
        labels[label] = labels.get(label, 0) + 1
    for match in TAG.finditer(live):
        style = text[match.start():match.end()]
        unseen = INVISIBLE_STYLE.search(style) or UNSEEN_COLOUR.search(style)
        hits.append(("FAIL", match.start(), HIDDEN + HIDDEN_WHY["style"]) if unseen else ("FLAG", match.start(), RAW_HTML))
    opened = {}     # a pair of these tags: the page shows nothing of what stands between them
    for match in UNSHOWN.finditer(live):
        if not match.group(1):
            opened.setdefault(match.group(2).lower(), match.start())
        elif match.group(2).lower() in opened:
            hits.append(("FAIL", opened.pop(match.group(2).lower()), HIDDEN + HIDDEN_WHY["style"]))
    for match in DEFINITION.finditer(live):
        label, title = match.group(1), match.group(3) and not match.group(1).startswith("^")
        end = live.find("\n", match.start(2))
        if title or holds_words(live[match.start(2):end if end > 0 else len(live)]) or labels.get(label.strip().lower(), 0) < 2:
            hits.append(("FLAG", match.start(), LINK_TEXT))
    hits += [("FLAG", at, NOTE) for at in page.notes] + [("FLAG", m.start(), LINK_TEXT) for m in TARGET.finditer(live) if holds_words(m.group(1))]
    return hits + [("FLAG", at, LINK_TEXT) for at in page.labels + [match.start() for match in LINK_TITLE.finditer(live)]]


def risks(name, text, saved=None):
    """[(FAIL or FLAG, line number, why)] for one file. saved: files that any file of the skill downloads or unpacks."""
    hits, suffix = set(), Path(name).suffix.lower()
    script = is_script(name, text)
    prose = not script and suffix not in (".html", ".css")
    page = Page(text) if prose else None
    if not script:      # a text file that is mostly commands is held to the rules of a script
        count, _, full = code_lines(name, text)
        script = count >= 3 and 2 * count >= full
    shell = suffix in SHELL_TYPES or text.startswith("#!") and "sh" in text[:80].split("\n")[0] or script and suffix not in builder.SCRIPT_TYPES + (".html",)
    starts = [m.start() for m in re.finditer(r"\n", text)]

    def line_at(offset):
        return bisect.bisect_left(starts, offset) + 1
    found = odd_characters(text) + (page_risks(text, page) if suffix == ".md" else [])
    for match in re.finditer("<!--", text):     # inside a code block or between backticks the page shows it
        found.append(("FAIL" if page and page.live[match.start()] == "<" else "FLAG", match.start(), HIDDEN + HIDDEN_WHY["comment"]))
    for level, at, why in found:
        hits.add((level, line_at(at), why))
    if MANIFESTS.match(Path(name).name):
        hits.add(("FLAG", 1, "a file that package tools read and act on"))
    blank = 0
    for number, line in enumerate(text.split("\n"), 1):
        empty = EMPTY.match(line)
        if blank >= 40 and not empty:
            hits.add(("FAIL", number, HIDDEN + HIDDEN_WHY["far"]))
        blank = blank + 1 if empty else 0
    saved = saved_files(text) if saved is None else saved
    lines = logical_lines(text)
    short = [line for _, line in lines if len(line) <= READ_CHARS]
    fetches = script and any((GET.search(line) or FETCHES.search(line)) and not COMMENT.match(line) for line in short)
    cloned = fetches and any(CLONE.search(line) for line in short)
    decodes = script and any(DECODE.search(line) for line in short)
    for number, line in lines:
        def hit(level, why):
            hits.add((level, number, why))
        if not line.strip():
            continue
        if len(line) > READ_CHARS:
            hit("FAIL", LONG)
            continue
        for gap in GAP.finditer(line):      # padded tables and indented code do this too, with plain spaces
            plain = not gap.group().strip(" \t" + gap.group(1))
            if plain and gap.end() - gap.start() <= 80:
                continue
            aligned = plain and (gap.group(1) == "|" and line.lstrip().startswith("|") or script and not gap.start())
            hit("FLAG" if aligned else "FAIL", HIDDEN + HIDDEN_WHY["far"])
        if not line.isascii() and len(ODD_SPACE.findall(line)) >= 20:
            hit("FLAG", HIDDEN + "many odd spaces on one line; check that nothing stands far to the side")
        if GAP_ENTITIES.search(line):
            hit("FAIL" if prose else "FLAG", HIDDEN + HIDDEN_WHY["far"])
        if prose and SILENT_LINK.search(line):
            hit("FAIL", HIDDEN + HIDDEN_WHY["comment"])
        if suffix != ".css" and INVISIBLE_STYLE.search(line) and ("FAIL", number, HIDDEN + HIDDEN_WHY["style"]) not in hits:
            hit("FLAG", HIDDEN + "this looks styled so that nobody sees it; check it")
        if suffix in DATA_TYPES and DATA_COMMAND.search(line):
            hit("FLAG", "may set a hook or a command that a tool runs by itself")
        code = script or page and page.fenced[number - 1]
        for reading in readings(line):
            for level, why in line_risks(reading, script, shell, code, fetches, decodes, cloned, code and suffix not in OWN_SYSTEM):
                hit(level, why)
            for why in started(reading, saved) if saved else ():
                hit("FAIL", why)
        urls = set(URL.findall(line))
        secret = urls and SECRETS.search(line)
        for url in urls:
            hit("FLAG", "web address" if secret else "web address: " + clean(url.rstrip(".,;:!?*")))
    return sorted(hits, key=lambda h: (h[1], h[0], h[2]))


def deletes_home(reading):
    """Does this line delete in the home folder or at a full path (not a temporary one)? Each command of the line by itself."""
    call = CALLS_DELETER.search(reading)
    if CD_HOME.search(reading) or call and HOME_IN_CODE.search(reading, call.end()):
        return True
    for part in re.split(r"(?<![<>])&(?!>)|[;|]", reading):
        for found in (DELETER.search(part), FIND_DELETES.search(part) and FIND.search(part)):
            if found and OUTSIDE.search(part, found.end() - 1):
                return True
    return False


def line_risks(reading, script, shell, code, fetches, decodes, cloned, system):
    """{(level, why)} for one line, read as a shell would. In a script, two halves of one fault may stand lines apart."""
    out = set()
    piped, inner = PIPE.search(reading), INNER.search(reading)
    before, inside = reading[:piped.start()] if piped else "", inner and (inner.group(1) or inner.group(2)) or ""
    gets, unpacks = GET.search(reading), DECODE.search(reading)
    if gets and (GET.search(before) or GET.search(inside)):
        out.add(("FAIL", DOWNLOAD))
    elif unpacks and (DECODE.search(before) or DECODE.search(inside)):
        out.add(("FAIL", UNPACK))
    elif PIPE_TO_SHELL.search(reading) and not reading.lstrip().startswith("|"):
        out.add(("FAIL", TO_SHELL))
    if RUNS_TEXT.search(reading):
        out.add(("FLAG", "runs text as code"))
        if gets or fetches:
            out.add(("FAIL", DOWNLOAD))
        if unpacks or decodes:
            out.add(("FAIL", UNPACK))
    if STARTS.search(reading) or system and SYSTEM.search(reading):
        out.add(("FLAG", "starts another program"))
        if unpacks:
            out.add(("FAIL", UNPACK))
        if fetches and not IMPORT_LINE.match(reading):
            out.add(("FAIL", TWO_STEPS))
    if fetches and shell and not COMMENT.match(reading) and (SHELL_STARTS.search(reading) or cloned and BUILDS.search(reading)):
        out.add(("FAIL", TWO_STEPS))
    told = GET_PROSE.search(reading)
    if told and RUN_PROSE.search(told.group(1)):
        out.add(("FAIL", DOWNLOAD))
    if SUDO.search(reading):
        asked = reading if code else WARNED.sub("", reading)
        command = SUDO_COMMAND.search(asked) or (SUDO_FIRST if code and (shell or not script) else SUDO_QUOTED).search(asked)
        out.add(("FAIL", FULL_CONTROL) if command else ("FLAG", FULL_CONTROL_WORD))
    out.update(("FAIL", why) for pattern, why in HARD if pattern.search(reading))
    out.update(("FLAG", why) for pattern, why in FLAGS if pattern.search(reading))
    if deletes_home(reading):
        out.add(("FLAG", DELETES_HOME))
    if unpacks:
        out.add(("FLAG", "unpacks packed data"))
    if gets or builder.NETWORK.search(reading):
        out.add(("FLAG", "uses the network"))
    return out


# ---- reading the folder ----
class Folder:
    """Every file under one folder, read once as bytes. Links are named, never followed."""

    def __init__(self, path, shown):
        self.path, self.shown, self.data, self.text, self.problems, self.whole = path, shown, {}, {}, [], True
        self.sizes = {}
        self.count = self.bytes = 0
        if path.is_dir() and not path.is_symlink():
            self.walk(path, "")

    def problem(self, rel, why):
        self.problems.append((self.shown + rel, None, why))

    def walk(self, folder, prefix):
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            self.whole = False
            return self.problem(prefix or ".", "this folder cannot be opened: check its permissions")
        if prefix and not entries:
            self.problem(prefix, "an empty folder, or a link to another repo: delete it")
        for entry in entries:
            rel = prefix + entry.name
            if self.count > READ_FILES:
                self.whole = False
                return
            info = entry.stat(follow_symlinks=False)
            if not PLAIN_NAME.fullmatch(entry.name):
                self.problem(rel, "this name holds a space or an odd character: use only a to z, A to Z, 0 to 9, dot, _ and -, and no - in front")
            if stat.S_ISLNK(info.st_mode):
                self.problem(rel, "this is a link: put the file itself here")
            elif stat.S_ISDIR(info.st_mode):
                self.walk(entry.path, rel + "/")
            elif not stat.S_ISREG(info.st_mode):
                self.problem(rel, "this is not a normal file: delete it")
            else:
                self.count += 1
                self.bytes += info.st_size
                self.sizes[rel] = info.st_size
                self.read(entry.path, rel)

    def read(self, path, rel):
        parts, name = rel.lower().split("/"), rel.split("/")[-1]
        if any(p.startswith(".") for p in parts):
            self.problem(rel, "a hidden file or folder: delete it" + (" (macOS made it)" if name == ".DS_Store" else ""))
        elif "__pycache__" in parts:
            self.problem(rel, "Python left this behind: delete the __pycache__ folder")
        elif parts[-1] in SELF_LOADING:
            self.problem(rel, "agents load a file with this name by themselves: rename it")
        elif Path(name).suffix.lower() not in TEXT_TYPES + builder.SCRIPT_TYPES and name not in BARE_NAMES:
            self.problem(rel, "this file type is not allowed: use plain text such as .md, .txt, .json, .csv or a script")
        if self.bytes > READ_BYTES:
            self.whole = False
            return
        try:
            self.data[rel] = Path(path).read_bytes()
        except OSError:
            self.whole = False
            return self.problem(rel, "this file cannot be opened: check its permissions")
        try:
            if b"\0" in self.data[rel]:
                raise ValueError
            self.text[rel] = self.data[rel].decode("utf-8")
        except ValueError:
            self.problem(rel, "this is not plain text: save it as UTF-8 text, or delete it")


def line_count(text):
    return text.count("\n") + (text[-1:] not in ("", "\n"))


def distance(a, b):
    """How many letters to add, drop or change to turn a into b."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def is_legal(rel):
    return bool(re.match(r"(?:LICEN[CS]E|COPYING|NOTICE)\b", rel.split("/")[-1], re.I))


def words_of(text):
    """The words of a text, without the lines between --- at its top. Punctuation, line breaks and capitals do not count."""
    text = text.replace("\r\n", "\n")
    body = text.split("\n---", 1)[-1] if text.startswith("---") else text
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", body).lower())


def runs(words):
    return {tuple(words[i:i + RUN]) for i in range(len(words) - RUN + 1)}


def shared(words, others):
    """How many of these words stand in a run of RUN words that is also in others."""
    count = end = 0
    for i in range(len(words) - RUN + 1):
        if tuple(words[i:i + RUN]) in others:
            count += i + RUN - max(i, end)
            end = i + RUN
    return count


def maker_like(name):
    """True when a name holds, or nearly holds, the name of a company or tool that makes agents."""
    parts = name.lower().translate(str.maketrans("013457", "oleast")).split("-")
    joined = ["".join(parts[i:]) for i in range(len(parts))]
    return any(rest.startswith(brand) for rest in joined for brand in BRANDS) or any(
        len(brand) > 6 and distance(part[:20], brand) <= 1 for part in parts for brand in BRANDS)


class Submission:
    def __init__(self, folder):
        self.path = Path(os.path.abspath(folder))
        self.name, self.login = self.path.name, self.path.parent.name
        self.own = self.name if any(self.path == ROOT / p for p in installer.SKILLS.values()) else None     # one of this repo's own
        self.placed = self.path.parent.parent.name == "community"
        self.id = self.own or "%s/%s" % (self.login, self.name)
        self.id_ok = bool(self.own or self.placed and installer.COMMUNITY_ID.fullmatch(self.id))
        self.skill = Folder(self.path, "")
        self.evals_path = self.path.parent.parent.parent / "evals" / self.login / self.name if self.placed and not self.own else None
        self.evals = Folder(self.evals_path, "evals/%s/" % self.id) if self.evals_path else None
        self.folders = [f for f in (self.skill, self.evals) if f]
        self.meta, self.meta_problem = None, None
        if "SKILL.md" in self.skill.text:
            try:
                self.meta = builder.frontmatter(self.path / "SKILL.md")
            except (builder.Unreadable, OSError, UnicodeDecodeError) as error:
                self.meta_problem = str(error).split("SKILL.md: ", 1)[-1]
        extra = (self.meta or {}).get("metadata")
        self.extra = extra if isinstance(extra, dict) else {}

    def values(self):
        """(key, line number, value) for each text value between the --- lines, as a program reads it."""
        numbers = {}
        for number, line in enumerate(self.skill.text.get("SKILL.md", "").split("\n---", 1)[0].split("\n"), 1):
            found = re.match(r"\s*([\w-]+):", line)
            if found:
                numbers.setdefault(found.group(1), number)
        flat = [pair for key, value in (self.meta or {}).items() for pair in (value.items() if isinstance(value, dict) else [(key, value)])]
        return [(key, numbers.get(key, 1), value) for key, value in flat if isinstance(value, str)]

    def files(self):
        return [(folder.shown + rel, text) for folder in self.folders for rel, text in folder.text.items()]

    def s1(self):
        out = []
        text = self.skill.text.get("SKILL.md")
        if text is None:
            out.append(("SKILL.md", None, "there is no readable SKILL.md: every skill needs one, spelled exactly so"))
        elif self.meta is None:
            out.append(("SKILL.md", 1, "it must start with a line ---, then `key: value` lines, each value on one line, then a line --- (%s)" % self.meta_problem))
        else:
            head = text.replace("\r\n", "\n").split("\n---", 1)[0].split("\n")
            for number, line in enumerate(head, 1):
                if re.match(r"\s*[\w-]+:\s+[^\"'\s#].*:(?:\s|$)", line):
                    out.append(("SKILL.md", number, "this value has a colon in it: put the whole value in double quotes"))
            if self.meta.get("name") != self.name:
                out.append(("SKILL.md", None, "the `name:` line must be the folder's name, %s" % self.name))
            description = self.meta.get("description")
            if not isinstance(description, str) or not description.strip():
                out.append(("SKILL.md", None, "add a `description:` line that says what the skill does and when to use it"))
            elif len(description) > 1024:
                out.append(("SKILL.md", None, "the description has %d characters: at most 1024" % len(description)))
        if self.own:
            return out
        if not installer.COMMUNITY_ID.fullmatch("x/" + self.name):
            out.append((".", None, "the folder's name must be 1 to 64 lowercase letters, digits and single hyphens"))
        if not self.placed or not installer.COMMUNITY_ID.fullmatch(self.login + "/x"):
            out.append((".", None, "put the folder at community/<your GitHub login>/<skill name>/"))
        else:
            for name in ("prompt.md", "output.md"):
                if not self.evals.text.get(name, "").strip():
                    out.append((self.evals.shown + name, None, "add your worked example: what you typed goes in prompt.md, what came back in output.md"))
                elif any(f.parent.parent != self.evals_path.parent and builder.text_of(f).split() == self.evals.text[name].split()
                         for f in (ROOT / "examples/add-a-skill/evals").glob("*/*/" + name)):
                    out.append((self.evals.shown + name, None, "this is still the one from our example: put your own here"))
        return out

    def listed(self):
        """Name -> folder, for every other skill in this repo, and for the example that people start from."""
        found = {i: installer.skill_path(i) for i in sorted(installer.SKILLS) + installer.community_ids() if i != self.id}
        found.update(("the example, " + "/".join(f.parts[-2:]), f) for f in sorted((ROOT / "examples/add-a-skill/community").glob("*/*")) if f != self.path)
        return found

    def s2(self):
        out = []
        if self.own is None and (self.name.lower() in RESERVED or OURS & set(self.name.lower().split("-"))):
            out.append((".", None, "this name is reserved: choose another"))
        elif self.own is None and maker_like(self.name):
            out.append((".", None, "the name holds or looks like the name of a known maker: check that it does not pose as theirs", "FLAG"))
        if self.own is None and maker_like(self.login) and self.login.lower() not in {login for logins in MAKERS.values() for login in logins}:
            out.append((".", None, "the login looks like the name of a known maker: check that it does not pose as theirs", "FLAG"))
        for key, number, value in self.values():
            if key in ("author", "source") and self.own is None:
                named = set(re.findall(r"[a-z]+", re.sub(r"^(?:https?://)?(?:www\.)?github\.com/", "", value.lower())))
                out += [("SKILL.md", number, "the %s line names %s, and the login is not theirs: check it" % (key, maker), "FLAG")
                        for maker, logins in MAKERS.items() if self.login.lower() not in logins and named & {maker, *logins}]
        for other in self.listed():
            taken = other.split("/")[-1]
            if distance(self.name[:80], taken) <= 2:
                out.append((".", None, "the name %s: choose another" % ("is taken by " + other if taken == self.name else
                                                                        "is only a letter or two away from " + other)))
        return out

    def s3(self):
        out = []

        def cap(where, number, value, most, what):
            if value > most:
                out.append((where, number, "%d %s: at most %d %s" % (value, what, most, what)))
        main = self.skill.text.get("SKILL.md", "")
        cap("SKILL.md", None, line_count(main), MAX_LINES, "lines")
        cap("SKILL.md", None, len(main.split()), MAX_WORDS, "words")
        for folder in self.folders:
            here = folder.shown or "."
            scripts = {rel for rel, text in folder.text.items() if is_script(rel, text)}
            cap(here, None, folder.count, MAX_FILES, "files")
            if folder.bytes > MAX_BYTES:
                out.append((here, None, "%d KB in all: at most 200 KB" % -(-folder.bytes // 1000)))
            cap(here, None, sum(len(text.split()) for rel, text in folder.text.items() if rel not in scripts), MAX_ALL_WORDS, "words")
            counts = {rel: code_lines(rel, text) for rel, text in folder.text.items() if rel not in scripts}
            total, loose = sum(line_count(folder.text[rel]) for rel in scripts), {rel: c[0] for rel, c in counts.items() if c[0]}
            if total + sum(loose.values()) > READ_ALL_LINES:
                most = max(loose, key=loose.get) if loose else ""
                what = "%d lines of script in all%s" % (total + sum(loose.values()), ", %d of them commands in text files such as %s" % (
                    sum(loose.values()), folder.shown + most) if loose else "")
                over = total + sum(loose.values()) > MAX_SCRIPT_LINES
                out.append((here, None, "%s: %s" % (what, "at most %d lines" % MAX_SCRIPT_LINES if over else "a person must read all of it"), "FAIL" if over else "FLAG"))
            for rel, (_, blocks, _) in counts.items():
                if blocks > MAX_BLOCK_LINES:
                    out.append((folder.shown + rel, None, "%d lines in code blocks, not counted as script: this check cannot tell an example "
                                "from code that is meant to run" % blocks, "FLAG"))
            for rel, text in folder.text.items():
                for number, line in enumerate(text.split("\n"), 1):
                    if len(line) > MAX_CHARS:
                        out.append((folder.shown + rel, number, "a line of more than 2000 characters: break it up"))
        return out

    def s4(self):
        out = [p for folder in self.folders for p in folder.problems]
        for path in (self.path, self.evals_path):
            above = [path, path.parent, path.parent.parent] if path and not self.own else []
            out += [(clean(p.name) + "/", None, "this folder is a link: put the folder itself here") for p in above if p.is_symlink()]
        return out

    def s5(self):
        value = (self.meta or {}).get("license")
        if self.own and not value:
            value = builder.own_licence()
        if value not in LICENCES:
            return [("SKILL.md", None, "add a `license:` line with one of %s" % ", ".join(LICENCES))]
        return [(where, None, "check that this says the same as SKILL.md", "FLAG") for where, _ in self.files()
                if is_legal(where)]

    def unread(self):
        return [] if all(f.whole for f in self.folders) else [(".", None, "not every file was read, so this check cannot pass: make the folder smaller")]

    def s6(self):
        return self.unread() + [(where, number, "this looks like a real key or password: take it out, and cancel it where you got it")
                                for where, text in self.files() for number in secrets(text)]

    def s7(self):
        saved = {}
        for _, text in self.files():
            saved.update(saved_files(text))
        out = self.unread() + [(where, number, why, level) for where, text in self.files() for level, number, why in risks(where, text, saved)]
        main = self.skill.text.get("SKILL.md", "")
        for number, line in enumerate(main.split("\n---", 1)[0].split("\n") if main.startswith("---") else [], 1):
            if re.match(r"\s*#|\s*[\w-]+:\s+(?:[^\"'\s#][^#]*?(?:#+[^#\s][^#]*?)*\s)?#|\s*[\w-]+:\s+(?:\"(?:[^\"\\]|\\.)*\"|'[^']*')\s*#", line):
                out.append(("SKILL.md", number, HIDDEN + "a comment at the top of SKILL.md, which the page does not show; delete it, or put the "
                            "whole value in double quotes", "FAIL"))
        for key, number, value in self.values():    # as a program reads it: "\u200b" has become the character itself
            if value not in main:
                out += [("SKILL.md", number, why, level) for level, _, why in risks("value.txt", value, saved)]
        return out

    def s8(self):
        out = []
        known = ", ".join(sorted(installer.AGENTS))
        declared = self.extra.get("agents")
        agents = [a for a in re.split(r"[\s,\[\]\"']+", declared) if a] if isinstance(declared, str) else sorted(installer.AGENTS) if self.own else []
        unknown = [a for a in agents if a not in installer.AGENTS]
        if not agents or unknown:
            out.append(("SKILL.md", None, "under `metadata:` add a line `  agents:` that names only agents you tried it with, from: %s%s" % (
                known, " (not known: %s)" % ", ".join(unknown) if unknown else "")))
        elif not self.id_ok or self.meta is None or self.unread():
            out.append((".", None, "not tried: fix the checks above first"))
        else:
            out += [(".", None, "install.py does not put an equal copy in place for %s: fix the checks above, then ask in your pull request" % agent)
                    for agent in agents if not self.installs(agent)]
        mine = {rel: words_of(text) for rel, text in self.skill.text.items() if not is_legal(rel)}
        if not self.unread():
            for other, folder in self.listed().items():
                out += self.likeness(mine, other, folder)
        return out

    def likeness(self, mine, other, folder):
        """Compares runs of words over all text files, so that new line breaks, added marks or another file do not hide a copy."""
        rels = [rel for rel in installer.skill_files(folder) if not is_legal(rel.as_posix())] if folder.is_dir() else []
        theirs = {rel.as_posix(): words_of(builder.text_of(folder / rel)) for rel in rels}
        my_runs, their_runs = (set().union(*map(runs, side.values())) if side else set() for side in (mine, theirs))
        if my_runs.isdisjoint(their_runs):
            return []
        best = (0, "", "")
        # Each of my files against all of theirs, and each of theirs against all of mine: padding on either side hides nothing.
        for side, others, mine_first in ((mine, their_runs, True), (theirs, my_runs, False)):
            for rel, words in side.items():
                same = shared(words, others)
                if same >= 20 and (same / len(words), rel) > best[:2]:
                    best = (same / len(words), rel, "%d of the %d words in %s are also in %s" % (
                        same, len(words), rel if mine_first else "%s of %s" % (rel, other), other if mine_first else "this skill"))
        if best[0] >= COPY:
            return [(".", None, best[2] + ": a copy is not listed twice")]
        return [(".", None, best[2] + ": read the two side by side", "FLAG")] if best[0] >= ALIKE else []

    def installs(self, agent):
        """Tries this repo's install.py in a throwaway copy of the layout, on the bytes read above. It copies, it runs nothing."""
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp) / "repo"
            source = stage / (installer.SKILLS[self.own] if self.own else "community/" + self.id)
            for rel, data in self.skill.data.items():
                (source / rel).parent.mkdir(parents=True, exist_ok=True)
                (source / rel).write_bytes(data)
            shutil.copyfile(ROOT / "install.py", stage / "install.py")
            trial = load_builder()
            trial.ROOT = stage
            return trial.installs(self.id, agent, installer.tree_sha256(source, installer.skill_files(source)))

    def hashes(self):
        return [(label, installer.tree_sha256(f.path, sorted(f.data))) for label, f in (("skill", self.skill), ("example", self.evals))
                if f and f.whole and f.data]


def grouped(found):
    """One line a kind: (level, places, why). Three places and a count for a flag, ten for a fail, every place for a delete at home."""
    kinds = {}
    for where, number, why, level in found:
        kind, _, address = why.partition("web address: ")
        key = (level, "web address" if address and not kind else why)
        places, addresses = kinds.setdefault(key, ([], []))
        place = clean(where) + (":%d" % number if number else "")
        if place not in places:
            places.append(place)
        if address and not kind and address not in addresses:
            addresses.append(address)
    for (level, why), (places, addresses) in sorted(kinds.items(), key=lambda k: k[0][0]):     # FAIL before FLAG
        most = len(places) if why == DELETES_HOME else 3 if level == "FLAG" else 10
        more = " and %d more" % (len(places) - most) if len(places) > most else ""
        if len(addresses) > 5:      # every site is named, so that none is buried
            sites = {}
            for address in addresses:
                site = re.sub(r"(?i)\Ahttps?://(?:[^/@]*@)?", "", address).split("/")[0].lower()
                sites[site] = sites.get(site, 0) + 1
            addresses = ["%s (%d)" % pair if pair[1] > 1 else pair[0] for pair in sites.items()]
        yield level, ", ".join(places[:most]) + more, why + (": " + ", ".join(addresses) if addresses else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="community/<login>/<name>")
    args = ap.parse_args(argv)
    sent = Submission(args.folder)
    failed = 0
    for rule, title in RULES:
        found = getattr(sent, rule.lower())() if sent.path.is_dir() else [(args.folder, None, "there is no folder here: check the spelling")]
        found = [(where, number, why, rest[0] if rest else "FAIL") for where, number, why, *rest in found]
        levels = {level for _, _, _, level in found}
        verdict = "FAIL" if "FAIL" in levels else "FLAG" if levels else "PASS"
        failed += verdict == "FAIL"
        print("%s  %s  %s" % (verdict, rule, title))
        for level, places, why in grouped(found):
            print("      %s %s  %s" % (level, places, clean(why, 6000)))
    if sent.path.is_dir():
        sizes = [(folder.shown + rel, size) for folder in sent.folders for rel, size in folder.sizes.items()]
        print("Every file, to read:%s" % ("" if all(f.whole for f in sent.folders) else " NOT ALL ARE LISTED, there is too much"))
        for rel, size in sizes:
            print("  %7d bytes  %s" % (size, clean(rel, 400)))
        for label, digest in sent.hashes():
            print("SHA-256 of the %s: %s" % (label, digest))
    if failed:
        print("NOT READY: %d of %d checks failed. Change what the FAIL lines say, then run this again." % (failed, len(RULES)))
    else:
        print("READY TO SEND: a person still reads every file, and the FLAG lines first.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
