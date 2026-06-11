#!/usr/bin/env python3
"""spa-harness — an agent-native CLI for extracting content from JS-rendered
single-page applications (Vite/React/Lovable-style) without a browser.

Built following the CLI-Anything methodology (HKUDS): probe before you pull,
pull before you parse, every command available in --json for agent consumption.

Intended use: auditing sites you own or are authorized to analyze.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

__version__ = "0.1.0"

CACHE_ROOT = os.environ.get("SPA_HARNESS_CACHE", os.path.expanduser("~/.spa_harness"))
UA = {"User-Agent": f"spa-harness/{__version__} (site content audit; +https://github.com/)"}


# ---------------------------------------------------------------- fetch layer

def fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def robots_allows(base_url: str) -> bool:
    """Courtesy check: refuse if robots.txt disallows everything for *.
    Deliberately minimal — this tool is for sites you're authorized to audit."""
    try:
        robots = fetch(urllib.parse.urljoin(base_url, "/robots.txt"), timeout=10)
    except Exception:
        return True  # no robots.txt -> proceed
    block = False
    for line in robots.splitlines():
        line = line.split("#")[0].strip()
        if line.lower().startswith("user-agent:"):
            block = line.split(":", 1)[1].strip() == "*"
        elif block and line.lower().startswith("disallow:"):
            if line.split(":", 1)[1].strip() == "/":
                return False
    return True


# ---------------------------------------------------------------- cache layer

def site_dir(base_url: str) -> str:
    host = urllib.parse.urlparse(base_url).netloc or "unknown"
    path = os.path.join(CACHE_ROOT, re.sub(r"[^A-Za-z0-9.-]", "_", host))
    os.makedirs(path, exist_ok=True)
    return path


def save_meta(base_url: str, meta: dict) -> None:
    with open(os.path.join(site_dir(base_url), "_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)


def load_meta(base_url: str) -> dict:
    p = os.path.join(site_dir(base_url), "_meta.json")
    if not os.path.exists(p):
        sys.exit(f"No cache for {base_url}. Run: spa-harness pull {base_url}")
    with open(p) as f:
        return json.load(f)


# ------------------------------------------------------------- discover layer

def discover(base_url: str):
    idx = fetch(base_url)
    assets = set()
    for m in re.finditer(r'(?:src|href)="([^"]+\.(?:js|css))"', idx):
        assets.add(urllib.parse.urljoin(base_url, m.group(1)))
    for m in re.finditer(r'"(/assets/[^"]+\.js)"', idx):  # vite chunk manifests
        assets.add(urllib.parse.urljoin(base_url, m.group(1)))
    metas = dict(re.findall(
        r'<meta[^>]+(?:name|property)="([^"]+)"[^>]+content="([^"]*)"', idx))
    title_m = re.search(r"<title>(.*?)</title>", idx, re.S)
    title = title_m.group(1).strip() if title_m else ""
    return idx, sorted(assets), metas, title


# -------------------------------------------------------------- extract layer

def decode_js_string(s: str) -> str:
    """Decode a JS string literal body without unicode_escape's pitfalls."""
    try:
        return json.loads('"' + s.replace('"', '\\"') + '"')
    except Exception:
        return s


def bundle_text(base_url: str) -> tuple[dict, str]:
    meta = load_meta(base_url)
    parts = []
    for f in meta["files"]:
        if f["file"].endswith(".js"):
            with open(os.path.join(site_dir(base_url), f["file"])) as fh:
                parts.append(fh.read())
    return meta, "\n".join(parts)


def extract_routes(txt: str) -> list[str]:
    routes = set(re.findall(r'path\s*:\s*"(/[^"]*)"', txt))
    routes |= set(re.findall(r'"(/[a-z][a-z0-9-]{1,40})"\s*,?\s*element', txt))
    return sorted(routes)


CODE_SMELLS = re.compile(r'[{};=<>]|className|https?://|</?[a-z]+>|\\n[a-z]+\(')


def extract_strings(txt: str, min_len: int = 25) -> list[str]:
    pattern = re.compile(r'"((?:[^"\\\n]|\\.){%d,}?)"' % min_len)
    out, seen = [], set()
    for m in pattern.finditer(txt):
        s = decode_js_string(m.group(1))
        s = html.unescape(s).strip()
        if s in seen or " " not in s:
            continue
        letters = sum(c.isalpha() or c.isspace() for c in s)
        if letters / max(len(s), 1) < 0.75 or CODE_SMELLS.search(s):
            continue
        seen.add(s)
        out.append(s)
    return out


# ------------------------------------------------------------------- commands

def cmd_probe(args):
    if not args.ignore_robots and not robots_allows(args.url):
        sys.exit("robots.txt disallows crawling this site. Use --ignore-robots "
                 "ONLY if you own or are authorized to audit it.")
    _, assets, metas, title = discover(args.url)
    out = {"url": args.url, "title": title, "assets": assets, "meta_tags": metas}
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"title: {title}")
        print(f"assets ({len(assets)}):")
        for a in assets:
            print("  " + a)
        print("meta tags: " + ", ".join(metas))


def cmd_pull(args):
    if not args.ignore_robots and not robots_allows(args.url):
        sys.exit("robots.txt disallows crawling this site. Use --ignore-robots "
                 "ONLY if you own or are authorized to audit it.")
    _, assets, metas, title = discover(args.url)
    files = []
    for a in assets:
        name = re.sub(r"[^A-Za-z0-9._-]", "_", a.split("/")[-1])
        data = fetch(a)
        with open(os.path.join(site_dir(args.url), name), "w") as f:
            f.write(data)
        files.append({"url": a, "file": name, "bytes": len(data)})
    save_meta(args.url, {"base_url": args.url, "title": title,
                         "meta_tags": metas, "files": files})
    if args.json:
        print(json.dumps({"pulled": files}, indent=2))
    else:
        for f in files:
            print(f"pulled {f['file']} ({f['bytes']:,} bytes)")


def cmd_routes(args):
    _, txt = bundle_text(args.url)
    routes = extract_routes(txt)
    print(json.dumps({"routes": routes}, indent=2) if args.json
          else "\n".join(routes))


def cmd_strings(args):
    _, txt = bundle_text(args.url)
    strs = extract_strings(txt, args.min)
    print(json.dumps({"strings": strs}, indent=2) if args.json
          else "\n".join(strs))


def cmd_grep(args):
    _, txt = bundle_text(args.url)
    pat = re.escape(args.pattern) if args.fixed else args.pattern
    hits = []
    for m in re.finditer(pat, txt, re.I):
        s = max(0, m.start() - args.context)
        e = min(len(txt), m.end() + args.context)
        hits.append(txt[s:e].replace("\n", " "))
        if len(hits) >= args.max:
            break
    print(json.dumps({"pattern": args.pattern, "hits": hits}, indent=2)
          if args.json else ("\n---\n".join(hits) or "(no hits)"))


def cmd_dump(args):
    meta, txt = bundle_text(args.url)
    out = {
        "base_url": meta["base_url"],
        "title": meta["title"],
        "meta_tags": meta["meta_tags"],
        "routes": extract_routes(txt),
        "strings": extract_strings(txt, 25),
    }
    out["string_count"] = len(out["strings"])
    print(json.dumps(out, indent=2))


def main():
    p = argparse.ArgumentParser(
        prog="spa-harness",
        description="Extract routes, copy, and metadata from a JS-rendered SPA "
                    "— no browser required. For sites you own or are authorized to audit.")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--ignore-robots", action="store_true",
                   help="skip robots.txt courtesy check (authorized audits only)")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    for name, fn, needs_url in [("probe", cmd_probe, True), ("pull", cmd_pull, True),
                                ("routes", cmd_routes, True), ("strings", cmd_strings, True),
                                ("grep", cmd_grep, True), ("dump", cmd_dump, True)]:
        s = sub.add_parser(name)
        s.add_argument("url", help="site base URL")
        if name == "strings":
            s.add_argument("--min", type=int, default=25)
        if name == "grep":
            s.add_argument("pattern")
            s.add_argument("--fixed", action="store_true", help="literal match")
            s.add_argument("--context", type=int, default=120)
            s.add_argument("--max", type=int, default=20)
        s.set_defaults(fn=fn)

    args = p.parse_args()
    try:
        args.fn(args)
    except BrokenPipeError:
        # Output piped to head/grep etc. closed early — exit quietly like a good CLI.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)


if __name__ == "__main__":
    main()
