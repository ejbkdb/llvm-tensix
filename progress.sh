#!/usr/bin/env bash
# Shows where every package stands.   ./progress.sh        one line each
#                                     ./progress.sh <ID>   its checklist
# Reads progress/<ID>.md in each package's worktree, without one on its branch, and in a clone on origin's. A ticked item is the agent's own claim. "verified" means that the integrator
# rebuilt and re-ran the checks (tag done/<ID>), "card" that the merge also passed on the card (tag hw/<ID>).
set -euo pipefail
cd "$(dirname "$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)")"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
file() {
  local f=work/wt/$1/progress/$1.md b
  if [ ! -f "$f" ]; then
    f=$TMP/$1.md
    for b in "pkg/$1" "origin/pkg/$1" HEAD; do git show "$b:progress/$1.md" > "$f" 2>/dev/null && break; done
  fi
  echo "$f"
}
if [ $# -gt 0 ]; then cat "$(file "$1")"; exit; fi
now=$(date +%s)
printf '%-4s %-9s %-7s %-12s %-6s %s\n' ID STATE ITEMS 'LAST COMMIT' UNSAVED NOW
for b in packages/*.md; do
  id=$(basename "$b" .md); f=$(file "$id"); state=waiting; items=-; last=-; dirty=-; doing=
  if git show-ref -q --verify "refs/heads/pkg/$id"; then
    state=started
    last="$(( (now - $(git log -1 --format=%ct "pkg/$id")) / 60 )) min ago"
    [ -d "work/wt/$id" ] && dirty=$(git -C "work/wt/$id" status --porcelain | wc -l)
  fi
  if [ -f "$f" ]; then
    items="$(grep -c '^- \[x\]' "$f" || true)/$(grep -c '^- \[[x ]\]' "$f" || true)"
    doing=$(sed -n 's/^Now: //p' "$f" | head -1)
    block=$(sed -n 's/^Blocked: //p' "$f" | head -1)
    [ -z "$block" ] || [ "$block" = no ] || { state=BLOCKED; doing=$block; }
  fi
  ! git show-ref -q --verify "refs/tags/done/$id" || state=verified
  ! git show-ref -q --verify "refs/tags/hw/$id" || state=card
  printf '%-4s %-9s %-7s %-12s %-6s %.90s\n' "$id" "$state" "$items" "$last" "$dirty" "$doing"
done
