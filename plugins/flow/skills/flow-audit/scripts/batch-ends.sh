#!/usr/bin/env bash
# batch-ends.sh — the last N batch ends of the project in the working directory,
# newest first: its `batch/<date>` tags, and a release (`v*` tag) that closed work no
# batch tag closes. A release cut on a batch's end is left out: the commit before it is
# already an end, and between the two there is the release's own commit alone.
#
# Use, from the project's checkout:   bash <skill>/scripts/batch-ends.sh [N]   (default 1)
set -euo pipefail
git fetch -q origin --tags
wanted="${1:-1}"
mapfile -t tags < <(git for-each-ref --sort=-creatordate --format='%(refname:short)' 'refs/tags/v*' refs/tags/batch/)
for tag in "${tags[@]}"; do
    [ "$wanted" -gt 0 ] || break
    if [[ "$tag" == v* ]]; then
        before=$(git rev-parse -q --verify "$tag^{commit}^" || true)
        if [ -n "$before" ] && [ -n "$(git tag --points-at "$before" --list 'v*' 'batch/*')" ]; then
            continue
        fi
    fi
    echo "$tag"
    wanted=$((wanted - 1))
done
