"""Scan the repository for personal data before publishing.

Generic checks: e-mail addresses, IPv4 addresses (except documentation/loopback ranges), tokens, private keys.
Optional: a private word list kept OUTSIDE the repository (one word per line), passed via the
environment variable DHW_PRIVATE_WORDS=/path/to/words.txt – e.g. your street, names, own entity prefixes.
Exit code 1 if anything is found.
"""
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", ".venv"}
ALLOWED_IP = re.compile(r"^(127\.|0\.0\.0\.0|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.)")
RULES = [
    ("e-mail", re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("ipv4", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")),
    ("token", re.compile(r"(?i)(?:token|password|passwd|api[_-]?key|secret)\s*[:=]\s*['\"]?[A-Za-z0-9/+_.-]{12,}")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
]


def main():
    words = []
    wf = os.environ.get("DHW_PRIVATE_WORDS")
    if wf:
        words = [w.strip().lower() for w in pathlib.Path(wf).read_text().splitlines() if w.strip() and not w.startswith("#")]
    hits = []
    for p in sorted(ROOT.rglob("*")):
        if p.is_dir() or SKIP_DIRS & set(p.relative_to(ROOT).parts):
            continue
        try:
            text = p.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        rel = p.relative_to(ROOT)
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in RULES:
                for m in rx.finditer(line):
                    if name == "ipv4" and (ALLOWED_IP.match(m.group(0)) or rel.name == "privacy_scan.py"):
                        continue
                    if name == "e-mail" and rel.name == "privacy_scan.py":
                        continue
                    hits.append(f"{rel}:{n}: {name}: {m.group(0)[:40]}")
            low = line.lower()
            hits += [f"{rel}:{n}: private word" for w in words if w in low]
    print("\n".join(hits) if hits else f"privacy scan clean ({'with' if words else 'without'} private word list)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
