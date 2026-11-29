#!/usr/bin/env bash
# publish.sh — publish a design proposal's mocks and note, never on the project's `main`.
#
#   publish.sh repo <owner/name> <clone> <id>   commit <clone>/proposals/<id> (laid out by
#                                               view), else <clone>/<id>, and push the
#                                               clone's `main`; the clone's origin must be
#                                               <owner/name>, never the project's own
#   publish.sh promote <owner/name> <clone> <id> <views-doc>
#                                               the validated proposal becomes its views'
#                                               current mock: each proposals/<id>/
#                                               <view>-<theme>-<state>.png but `-current`
#                                               copied to views/<view>/<state>-<theme>.png,
#                                               the README's index of views rewritten, then
#                                               the clone's `main` pushed. A promoted
#                                               proposal is marked (proposals/<id>/
#                                               .promoted) and never promoted again, so an
#                                               older one never overwrites a newer mock;
#                                               marked, or no proposals/<id>, nothing is
#                                               pushed
#   publish.sh branch <id>                      from the project's `main`: commit
#                                               screenshots/design on `design/<id>`, push
#                                               it, and switch back to `main`
#
# The capture's `.console-errors.json` is never committed. Prints the commit's sha.
# The index is the README's lines between `<!-- views -->` and `<!-- /views -->`, one row
# per folder of views/ with its section of <views-doc>; a README without them gets them.
# Exit codes: 0 published, or for `promote` nothing to push (the sha printed is the clone's
# HEAD); 1 refused or failed; 2 usage error.
set -euo pipefail

usage() { echo "usage: publish.sh repo <owner/name> <clone> <id> | publish.sh promote <owner/name> <clone> <id> <views-doc> | publish.sh branch <id>" >&2; exit 2; }
refuse() { echo "publish: $*" >&2; exit 1; }

origin_of() { git -C "$1" config remote.origin.url | sed -E 's#^(https://github\.com/|git@github\.com:)##; s#\.git$##'; }

checked_clone() {
    [ "$(origin_of "$2")" = "$1" ] || refuse "$2 is not a clone of $1"
    [ "$(origin_of .)" != "$1" ] || refuse "$1 is the project itself; it takes no push to main"
    [ "$(git -C "$2" branch --show-current)" = main ] || refuse "$2 is not on main"
}

index() {
    local clone=$1 doc=$2 rows="" view
    for view in "$clone"/views/*/; do
        view=$(basename "$view")
        rows+="| \`$view\` | [views/$view/](views/$view/) | $doc § $view |"$'\n'
    done
    local table=$'<!-- views -->\n| View | Current mock | Spec |\n|---|---|---|\n'"$rows"'<!-- /views -->'
    local readme="$clone/README.md"
    if [ -f "$readme" ] && grep -q '^<!-- views -->$' "$readme" && grep -q '^<!-- /views -->$' "$readme"; then
        TABLE="$table" awk '/^<!-- views -->$/ { print ENVIRON["TABLE"]; skip = 1; next }
            /^<!-- \/views -->$/ { skip = 0; next } !skip' "$readme" > "$readme.new"
        mv "$readme.new" "$readme"
    else
        printf '\n## Views\n\n%s\n' "$table" >> "$readme"
    fi
}

case "${1:-}" in
repo)
    [ $# -eq 4 ] || usage
    repo=$2 clone=$3 id=$4 dir=proposals/$4
    [ -d "$clone/$dir" ] || dir=$id
    [ -d "$clone/$dir" ] || refuse "neither $clone/proposals/$id nor $clone/$id exists"
    checked_clone "$repo" "$clone"
    git -C "$clone" add -- "$dir" ":!$dir/.console-errors.json"
    git -C "$clone" commit -q -m "design: $id"
    git -C "$clone" push -q origin main
    git -C "$clone" rev-parse HEAD
    ;;
promote)
    [ $# -eq 5 ] || usage
    repo=$2 clone=$3 id=$4 doc=$5
    checked_clone "$repo" "$clone"
    if [ ! -d "$clone/proposals/$id" ]; then
        echo "publish: no $clone/proposals/$id: nothing to promote" >&2
        git -C "$clone" rev-parse HEAD
        exit 0
    fi
    if [ -e "$clone/proposals/$id/.promoted" ]; then
        echo "publish: proposals/$id was promoted already" >&2
        git -C "$clone" rev-parse HEAD
        exit 0
    fi
    shopt -s nullglob
    found=0
    for image in "$clone/proposals/$id"/*.png; do
        name=$(basename "$image")
        [[ $name =~ ^(.+)-(light|dark)-(.+)\.png$ ]] || continue
        view=${BASH_REMATCH[1]} theme=${BASH_REMATCH[2]} state=${BASH_REMATCH[3]}
        [[ $state == *-current ]] && continue
        mkdir -p "$clone/views/$view"
        cp "$image" "$clone/views/$view/$state-$theme.png"
        found=1
    done
    [ "$found" = 1 ] || refuse "$clone/proposals/$id holds no <view>-<theme>-<state>.png"
    index "$clone" "$doc"
    touch "$clone/proposals/$id/.promoted"
    git -C "$clone" add -- views README.md "proposals/$id/.promoted"
    git -C "$clone" commit -q -m "design: $id validated"
    git -C "$clone" push -q origin main
    git -C "$clone" rev-parse HEAD
    ;;
branch)
    [ $# -eq 2 ] || usage
    id=$2
    [ "$(git branch --show-current)" = main ] || refuse "start from main"
    git switch -q -c "design/$id"
    if git add -- screenshots/design ":!screenshots/design/.console-errors.json" &&
        git commit -q -m "design: $id" &&
        git push -q -u origin "refs/heads/design/$id"; then
        git rev-parse HEAD
        git switch -q main
    else
        git switch -q main
        refuse "design/$id was not published"
    fi
    ;;
*) usage ;;
esac
