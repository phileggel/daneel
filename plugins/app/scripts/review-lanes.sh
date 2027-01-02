#!/usr/bin/env bash
# review-lanes.sh — the reviewers a change needs, and only those, for the project in the
# working directory.
#
# Reads changed paths on stdin (one per line) and prints one lane per line, in this order:
# backend, frontend, arch, sql, infra, security, e2e, spec, adr, guides. Nothing
# for a change no reviewer reads. `--json` prints {"backend":true,...} for CI.
#
# A lane fires only on files its reviewer takes (its `branch.sh files` filter, or the files
# its agent names), so it never starts on a change it would refuse. Defaults, for a
# Tauri + React app:
#   backend   any .rs                                       reviewer-backend
#   frontend  src/**/*.ts(x)                                reviewer-frontend
#   arch      backend or frontend                           reviewer-arch
#   sql       (src-tauri/)migrations/**/*.sql               reviewer-sql
#   infra     workflows, hooks, scripts/*.{sh,bat,py,mjs}, justfile, package.json,
#             Cargo.toml, tauri.conf.json, capabilities, required-checks.json,
#             arch-allowlist.json, coverage-gates.json, .claude/settings.json
#                                                           reviewer-infra
#   security  the IPC boundary: api.rs, capabilities, the command registry
#             (specta_builder.rs); with `--since`, also a .rs, .ts or .tsx file whose
#             added lines do what its reviewer checks (below)
#                                                           reviewer-security
#   e2e       e2e/**/*.ts, the tests and their helpers      reviewer-e2e
#   spec      docs/spec/*.md but README.md                  spec-reviewer
#   adr       docs/adr/*.md                                 adr-reviewer
#             (these two folders follow the first path of `review.rules.spec`
#             and `.adr` when a project sets them)
#   guides    the `flow-audit.guides` globs (reviewer-guides reads the same list)
#
# The project adds its own paths per lane in `.claude/daneel.json`, under `review.lanes`:
# extended regular expressions, matched against the path from the repository root
# (`{"review": {"lanes": {"infra": ["^tools/[^/]*\\.sh$"]}}}`). A pattern only adds:
# a lane's defaults always hold. A lane name not listed above is an error (exit 2).
#
# `--since <ref>` reads, for the `security` lane alone, the lines the change adds to the
# paths given: from where the branch left <ref> to the working tree, a file git does not
# track whole. The lane fires on a line that
#   in .rs         reads or writes a file, starts a process, reads an environment variable,
#                  opens a socket, is `unsafe`, or builds SQL from text;
#   in .ts, .tsx   uses the browser's storage, opens a socket, imports Tauri's file or shell
#                  plugin, or runs text as code or HTML.
# Test files, `src/bindings.ts` and comment lines are left out. Without `--since`, paths
# alone decide.
#
# Use, from the project's checkout:
#   bash <plugin>/scripts/branch.sh files | bash <plugin>/scripts/review-lanes.sh --since main
# Exit codes: 0 the lanes are printed; 2 a usage error, a setting it does not know, or a
# <ref> git does not know.
# In CI, give it the base branch's `.claude/daneel.json`, so a pull request cannot turn its
# own reviewers off.
set -euo pipefail

LANES=(backend frontend arch sql infra security e2e spec adr guides)

usage() {
    echo "usage: <paths> | bash review-lanes.sh [--json] [--since <ref>]" >&2
    exit 2
}
JSON='' SINCE=''
while [ "$#" -gt 0 ]; do
    case "$1" in
    --json) JSON=1 ;;
    --since)
        [ "$#" -ge 2 ] || usage
        SINCE=$2
        shift
        ;;
    *) usage ;;
    esac
    shift
done

ROOT=$(git rev-parse --show-toplevel 2>/dev/null || pwd)

# The project's part: "<lane> <regex>" per line, the guides globs turned into regexes
# (`*` crosses `/`, as flow-audit's fnmatch does).
extras=$(python3 -c '
import json, re, sys
from pathlib import Path
lanes = sys.argv[2].split()
path = Path(sys.argv[1]) / ".claude" / "daneel.json"
settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
review = settings.get("review", {})
# The keys of `review` some piece reads: lanes here, rules by the lanes, the rest by the protocol.
strange = sorted(set(review) - {"lanes", "rules", "owners", "setup", "glossary"})
if strange:
    sys.exit(f"review-lanes: unknown review settings in {path}: {chr(44).join(strange)}")
own = review.get("lanes", {})
unknown = sorted(set(own) - set(lanes))
if unknown:
    sys.exit(f"review-lanes: unknown lanes in {path} review.lanes: {chr(44).join(unknown)}")
for lane, patterns in own.items():
    for pattern in patterns:
        print(lane, pattern)
# The spec and ADR lanes watch the folder of the README of their kind, the first
# path of `review.rules.<kind>`; a spec README holds conventions, never a document
# to review, while the ADR README is the index the adr lane reads, so it does fire.
rules = review.get("rules", {})
for kind, default in (("spec", "docs/spec"), ("adr", "docs/adr")):
    first = (rules.get(kind) or [None])[0]
    folder = first.rsplit("/", 1)[0] if first and "/" in first else default
    if folder != default:
        print(kind, "^" + re.escape(folder) + ("/[^/]*\\.md$" if kind == "adr" else "/.*\\.md$"))
    if kind != "adr":
        print("readme", "^" + re.escape(folder) + "/README\\.md$")
guides = settings.get("flow-audit", {}).get("guides") or [
    "CLAUDE.md", ".claude/skills/*/SKILL.md", ".claude/agents/*.md", ".claude/rules/*.md"]
for glob in guides:
    ere = "".join(".*" if c == "*" else "." if c == "?" else re.sub(r"([][.^$+(){}|\\])", r"\\\1", c) for c in glob)
    print("guides", "^" + ere + "$")
' "$ROOT" "${LANES[*]}") || exit 2

files=$(cat)

# The lane fires when a path matches its default or one of the project's patterns.
fires() {
    local lane=$1 pattern=$2 paths=${3-$files} extra
    while IFS=' ' read -r name extra; do
        [[ "$name" == "$lane" ]] && pattern="$pattern|($extra)"
    done <<<"$extras"
    grep -Eq "$pattern" <<<"$paths" && echo true || echo false
}

NEVER='^$.'
backend=$(fires backend '\.rs$')
frontend=$(fires frontend '^src/.*\.(ts|tsx)$')
arch=$(fires arch "$NEVER")
if [[ "$backend" == true || "$frontend" == true ]]; then arch=true; fi
sql=$(fires sql '^(src-tauri/)?migrations/.*\.sql$')
infra=$(fires infra '^(\.github/workflows/[^/]*\.ya?ml|\.githooks/.*|scripts/[^/]*\.(sh|bat|py|mjs)|justfile|package\.json|required-checks\.json|arch-allowlist\.json|coverage-gates\.json|\.claude/settings\.json|src-tauri/Cargo\.toml|src-tauri/tauri\.conf\.json|src-tauri/capabilities/.*\.json)$')
security=$(fires security '^src-tauri/(src/.*/api\.rs|src/(.*/)?specta_builder\.rs|capabilities/.*\.json)$')
if [[ "$security" == false && -n "$SINCE" ]]; then
    START=$(git -C "$ROOT" merge-base "$SINCE" HEAD 2>/dev/null) || {
        echo "review-lanes: git finds no common commit of '$SINCE' and HEAD" >&2
        exit 2
    }
    # The lines the change adds to the files given of one kind, comments left out.
    added() {
        local kind=$1 tests=$2 path
        while IFS= read -r path; do
            [[ "$path" =~ $kind && ! "$path" =~ $tests ]] || continue
            if git -C "$ROOT" ls-files --error-unmatch -- "$path" >/dev/null 2>&1; then
                git -C "$ROOT" diff --no-ext-diff --no-color -U0 "$START" -- ":(literal)$path" | sed -n '/^@@/,$p' | sed -n 's/^+//p'
            elif [[ -f "$ROOT/$path" ]]; then
                cat -- "$ROOT/$path"
            fi
        done <<<"$files" | grep -Ev '^[[:space:]]*(//|/\*|\*([[:space:]/]|$))' || true
    }
    RUST='\b(std|tokio|async_std)::(fs|process|net)\b|\bfs::[a-z_]+|\bFile::[a-z_]+\(|\bOpenOptions\b|\bCommand::new\b|\.sidecar\('
    RUST+='|\benv::(var|vars)(_os)?\b|\b(Tcp|Udp|Unix)(Stream|Listener|Socket|Datagram)\b|\bunsafe\b'
    # SQL built from text: a statement with a placeholder in it, or a query given a reference to a string.
    RUST+='|"[^"]*\b(SELECT|INSERT|UPDATE|DELETE|REPLACE|CREATE|DROP|ALTER|PRAGMA|ATTACH)\b[^"]*\{|\bquery(_as|_scalar)?(::<.*>)?\(&'
    WEB='\b(localStorage|sessionStorage|indexedDB|document\.cookie|WebSocket|EventSource)\b'
    WEB+='|\bdangerouslySetInnerHTML\b|\b(inner|outer)HTML\b|\bdocument\.write|\beval\(|\bnew Function\(|javascript:'
    WEB+='|@tauri-apps/plugin-(fs|shell)\b'
    # Each grep reads to the end: one that stops at the first match breaks the pipe, and
    # `pipefail` calls that a failure.
    if added '\.rs$' '(^|/)tests?/|(^|/|_)tests?\.rs$' | grep -E "$RUST" >/dev/null ||
        added '\.tsx?$' '(^|/)(e2e|tests?|__[a-z]+__)/|\.(test|spec)\.tsx?$|^src/bindings\.ts$' | grep -E "$WEB" >/dev/null; then
        security=true
    fi
fi
e2e=$(fires e2e '^e2e/.*\.ts$')
# The spec folder's README.md is its conventions, not a spec.
readmes=$(grep '^readme ' <<<"$extras" | cut -d' ' -f2 | paste -sd'|')
not_readme=$(grep -Ev "$readmes" <<<"$files" || true)
spec=$(fires spec '^docs/spec/.*\.md$' "$not_readme")
adr=$(fires adr '^docs/adr/[^/]*\.md$')
guides=$(fires guides "$NEVER")

if [[ -n "$JSON" ]]; then
    sep='{'
    for lane in "${LANES[@]}"; do
        printf '%s"%s":%s' "$sep" "$lane" "${!lane}"
        sep=','
    done
    printf '}\n'
    exit 0
fi
for lane in "${LANES[@]}"; do
    if [[ "${!lane}" == true ]]; then echo "$lane"; fi
done
