#!/usr/bin/env bash
# batch-ends.sh — the last N batch ends of the project in the working directory,
# newest first: its `batch/<date>` tags, then the releases (`v*` tags) older than the
# oldest of them, from the time a release ended a batch. A release made since is none:
# what it holds beside a batch is counted in the next one. With no `batch/*` tag, every
# release is a batch end.
#
# Use, from the project's checkout:   bash <skill>/scripts/batch-ends.sh [N]   (default 1)
set -euo pipefail
git fetch -q origin --tags
wanted="${1:-1}"
mapfile -t tags < <(git for-each-ref --sort=-creatordate --format='%(refname:short)' 'refs/tags/v*' refs/tags/batch/)
left=0  # the batch tags not reached yet
for tag in "${tags[@]}"; do
    if [[ "$tag" == batch/* ]]; then left=$((left + 1)); fi
done
for tag in "${tags[@]}"; do
    [ "$wanted" -gt 0 ] || break
    if [[ "$tag" == batch/* ]]; then
        left=$((left - 1))
    elif [ "$left" -gt 0 ]; then
        continue
    fi
    echo "$tag"
    wanted=$((wanted - 1))
done
