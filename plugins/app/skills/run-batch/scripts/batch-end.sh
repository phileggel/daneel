#!/usr/bin/env bash
# batch-end.sh — end a batch: tag the fresh `main` of the project in the working directory
# and push the tag, then clean the repository (`clean-repo.py`, its lines printed; what it
# leaves, or cannot read, changes no exit code). Nothing is published.
#
# The tag is `batch/<the batch's Batch on the Project>`, read with `project.py batch
# --name`, so a batch has one name on the board and in its tag. Where the project sets no
# Project, or no item holds a Batch, the tag is `batch/<UTC date>` (`batch/<UTC date>.2`
# for a second one that day).
#
# Refused (exit 1, the reason printed, nothing tagged): `main` is not checked out and even
# with `origin/main`; a batch ended already at this commit (a `batch/*` tag, a release cut
# on one, any release of a project with no `batch/*` tag: `flow`'s `batch-ends.sh` counts
# these the same way); `main` is red now, or its runs cannot be read (`main-state.py`: the
# last finished run counts, one in progress is named, not waited for); the Project is set and
# cannot be read; a tag already holds its Batch (the fix is printed: another Batch for the
# items of the batch that ends), or its Batch is no tag name.
#
# Use, from the project's checkout:   bash <skill>/scripts/batch-end.sh
set -euo pipefail
git fetch -q origin main --tags
head=$(git rev-parse HEAD)
if [ "$(git rev-parse --abbrev-ref HEAD)" != main ] || [ "$head" != "$(git rev-parse origin/main)" ]; then
    echo "batch-end: check out a fresh main first" >&2
    exit 1
fi
ended=$(git tag --points-at "$head" --list 'batch/*' | head -n 1)
release=$(git tag --points-at "$head" --list 'v*' | head -n 1)
if [ -z "$ended" ] && [ -n "$release" ]; then
    before=$(git rev-parse -q --verify "$head^" || true)
    if [ -z "$(git tag --list 'batch/*')" ] || { [ -n "$before" ] && [ -n "$(git tag --points-at "$before" --list 'batch/*')" ]; }; then
        ended=$release
    fi
fi
if [ -n "$ended" ]; then
    echo "batch-end: $ended already ends a batch at this commit" >&2
    exit 1
fi
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if ! python3 "$here/../../../scripts/main-state.py"; then
    echo "batch-end: nothing is tagged" >&2
    exit 1
fi
if ! board=$(python3 "$here/../../../scripts/project.py" batch --name); then
    echo "batch-end: the batch's name could not be read from the Project; nothing is tagged" >&2
    exit 1
fi
tag="batch/$board"
if [ -z "$board" ]; then
    day="batch/$(date -u +%F)"
    tag=$day
    n=2
    while git rev-parse -q --verify "refs/tags/$tag" >/dev/null; do
        tag="$day.$n"
        n=$((n + 1))
    done
elif git rev-parse -q --verify "refs/tags/$tag" >/dev/null; then
    echo "batch-end: $tag already ends a batch; nothing is tagged" >&2
    echo "batch-end: on the Project, the owner gives the items of the batch that ends now a Batch no tag holds; this script then tags it" >&2
    exit 1
elif ! git check-ref-format "refs/tags/$tag"; then
    echo "batch-end: the Project's Batch \"$board\" is no tag name; nothing is tagged" >&2
    exit 1
fi
git tag -a "$tag" -m "Batch ended"
git push -q origin "refs/tags/$tag"
echo "batch-end: $tag pushed"
python3 "$here/clean-repo.py" || true # the batch has ended, whatever is left
