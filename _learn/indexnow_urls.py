"""Which addresses changed in this push? Prints them as a JSON list for the IndexNow job.

IndexNow asks sites to send only pages that were added, changed or removed, not the whole sitemap
every time (system audit Dec 2026, report 3, finding T5).

Usage:  python3 _learn/indexnow_urls.py BASE HEAD     addresses whose built file differs between the 2 commits
        python3 _learn/indexnow_urls.py --all         every address in sitemap.xml (manual full resend only)

Rules:  a changed or new file counts only if its address is in sitemap.xml (so redirect stubs under tools/,
        the taste test and other unlisted pages are never sent); a deleted page under blogs/ or pages/ is sent
        once so search engines drop it. If BASE is missing or unknown (first push, forced push), the last
        commit alone is compared.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://www.pawiqpets.com"
REMOVABLE = ("blogs/", "pages/")


def sitemap_urls():
    s = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()
    return [u.strip() for u in re.findall(r"<loc>([^<]*)</loc>", s) if u.strip()]


def address(path):
    """Built file path -> public address, or None for anything that is not a page."""
    if not path.endswith(".html"):
        return None
    if path == "index.html":
        return SITE + "/"
    if path.endswith("/index.html"):
        return SITE + "/" + path[:-len("index.html")]
    return SITE + "/" + path[:-len(".html")]


def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)


def changed_files(base, head):
    """[(status letter, path)] between base and head; falls back to the last commit alone."""
    ok = base and not re.fullmatch(r"0+", base) and git("cat-file", "-e", base + "^{commit}").returncode == 0
    if not ok:
        base = head + "~1"
        if git("cat-file", "-e", base + "^{commit}").returncode != 0:
            return None
    r = git("diff", "--name-status", "--no-renames", base, head)
    if r.returncode != 0:
        return None
    out = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            out.append((parts[0][:1], parts[1]))
    return out


def main(argv):
    listed = sitemap_urls()
    if argv[:1] == ["--all"]:
        print(json.dumps(listed))
        return 0
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    files = changed_files(argv[0], argv[1])
    if files is None:
        print("could not compare commits; sending nothing (run the job by hand with 'all' if needed)", file=sys.stderr)
        print("[]")
        return 0
    urls = []
    for status, path in files:
        u = address(path)
        if not u or u in urls:
            continue
        if status == "D":
            if path.startswith(REMOVABLE) and not os.path.exists(os.path.join(ROOT, path)):
                urls.append(u)
        elif u in listed:
            urls.append(u)
    print(json.dumps(urls))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
