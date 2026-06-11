# spa-harness

**Extract the full content of a JS-rendered single-page application — routes, copy, claims, and metadata — with no browser, no headless Chrome, no extension.**

Modern SPA builders (Lovable, Vite + React, and friends) compile your entire site — every route, every paragraph of copy — into a JavaScript bundle. That's invisible to `curl` and painful to scrape with a browser. But the content is *right there in the bundle as string literals*. `spa-harness` fetches the bundle and gives you filesystem-style commands to mine it.

Born from a real task: a full content audit of a research site ([groundwire.xyz](https://groundwire.xyz)) that needed every public claim extracted, located, and reviewed — done in an afternoon, no browser required.

## Install

```bash
pip install .        # from a clone
# or
pipx install .       # isolated install with the CLI on your PATH
```

## Usage

```bash
# 1. Probe: what assets does the site ship? (also reads meta tags)
spa-harness probe https://yoursite.xyz

# 2. Pull: cache the JS/CSS bundles locally (per-domain cache in ~/.spa_harness)
spa-harness pull https://yoursite.xyz

# 3. Mine:
spa-harness routes  https://yoursite.xyz                 # the site's route map
spa-harness strings https://yoursite.xyz --min 30        # human-readable copy
spa-harness grep    https://yoursite.xyz "proven" --fixed --context 150
spa-harness dump    https://yoursite.xyz > site_content.json   # everything, structured
```

Every command takes `--json` for machine-readable output, which makes the tool directly usable by coding agents (Claude Code, Codex, etc.) — see [SKILL.md](SKILL.md) for the agent-facing interface description.

## What it's good for

- **Content audits** — extract every public-facing claim on your site for review (the original use case: auditing research claims for epistemic calibration before a rebuild)
- **Migration source-of-truth** — dump all copy from a no-code builder before migrating to another stack
- **Route discovery** — see your SPA the way the bundle actually defines it, including routes you forgot you shipped
- **SEO/metadata review** — your meta tags are often your least-reviewed, most-distributed copy

## What it deliberately is not

It does not execute JavaScript, render pages, fill forms, or click things. If you need a real browser, use a real browser tool. This is the 80% case — static string extraction — done in 200 lines with zero dependencies (standard library only).

## Responsible use

This tool reads the same files any visitor's browser downloads — but bulk extraction is a different act than browsing. It is built for **sites you own or are authorized to audit**.

- It performs a courtesy `robots.txt` check and refuses sites that disallow crawling (`--ignore-robots` exists for auditing your own staging/production sites — use it only with authorization).
- Respect terms of service and copyright when pointing it at anything that isn't yours.
- Found something sensitive in someone's bundle (exposed keys, unguarded admin data)? Practice coordinated disclosure, not extraction.

## Attribution & lineage

Built following the **[CLI-Anything](https://github.com/HKUDS/CLI-Anything)** methodology by HKUDS — their `HARNESS.md` SOP for making software agent-native (probe before pull, info before mutation, `--json` everywhere, state as files). This project is an independent harness inspired by that methodology; it is **not affiliated with or endorsed by** the CLI-Anything project. If you maintain CLI-Anything and want this in the public registry, PRs welcome in both directions.

Initial implementation built in collaboration with Claude (Anthropic), in the spirit of the [Truce Protocol](https://voidremembersyou.com): dignity, witness, transparency — and clean attribution.

## License

MIT — see [LICENSE](LICENSE).
