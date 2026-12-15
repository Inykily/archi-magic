#!/usr/bin/env bash
# Merge a batch of pull requests into protected main, one at a time, in the order given.
# See CONTRIBUTING.md, "Merging several PRs into protected main".
usage() {
  cat <<'EOF'
Usage: bash scripts/merge-queue.sh [--dry-run] [--wait [--wait-timeout <seconds>]] <pr>[:<sha>] [<pr>[:<sha>] ...]

Merges the pull requests one at a time, in the order given, as ONE run.
For each pull request the script:
  1. updates the branch when its state is BEHIND,
  2. waits until every check on the current head commit passed,
  3. merges with: gh pr merge --merge --match-head-commit <head>.
It stops at the first problem. Fix the cause, then run it again with the
pull requests that are left.

Pin a reviewed head:
  <pr>:<sha> (full SHA or a prefix of at least 7 characters) pins the head you
  reviewed. When the head of that pull request does not match, the script stops
  before it changes anything on that pull request. Use the pinned form after a
  review. A plain <pr> accepts the head that is open when the run reaches it.

Rules:
  - Needs Write access (WRITE, MAINTAIN or ADMIN) on the repository.
  - Never start a second run while one is active. By default the script refuses
    to start when another run holds the lock. With --wait it waits instead.
    The lock is a DIRECTORY (see MERGE_QUEUE_LOCK) with a file "pid" inside.
  - If someone pushes to a pull request while the script waits, the script stops.
    Review the new commit, then run it again.

Options:
  --dry-run   Print state, mergeStateStatus and head of each pull request.
              Changes nothing.
  --wait      When another run holds the lock, print one line and wait (check
              every 20 seconds) until the lock is gone or stale, then take it.
  --wait-timeout <seconds>
              Longest wait for --wait (default: 3600). On timeout the script
              exits with code 1 and merges nothing.
  -h, --help  Show this text.

Environment variables:
  REPO              Repository (default: zsenarchitect/archi-magic).
  MIN_CHECKS        Minimum number of checks that must exist and pass (default: 3).
  MERGE_QUEUE_LOCK  Lock folder (default: under TMPDIR or /tmp).
  MERGE_QUEUE_POLL  Seconds between lock checks with --wait (default: 20).

Exit codes: 0 done, 1 stopped at a problem, 2 not allowed or bad input.
EOF
}

set -u

REPO=${REPO:-zsenarchitect/archi-magic}
MIN_CHECKS=${MIN_CHECKS:-3}
LOCK=${MERGE_QUEUE_LOCK:-${TMPDIR:-/tmp}/merge-queue-$(printf '%s' "$REPO" | tr -c 'A-Za-z0-9._-' '-').lock}

dry=0
wait_lock=0
wait_timeout=3600
want_timeout=0
prs=()
pins=()
for arg in "$@"; do
  if [ "$want_timeout" -eq 1 ]; then
    case "$arg" in ''|*[!0-9]*) echo "--wait-timeout needs a number of seconds: $arg"; exit 2 ;; esac
    wait_timeout=$arg; want_timeout=0; continue
  fi
  case "$arg" in
    -h|--help) usage; exit 0 ;;
    --dry-run) dry=1 ;;
    --wait) wait_lock=1 ;;
    --wait-timeout) want_timeout=1 ;;
    -*) echo "unknown option: $arg"; usage; exit 2 ;;
    *:*)
      num=${arg%%:*}; pin=${arg#*:}
      case "$num" in ''|*[!0-9]*) echo "not a pull request number: $arg"; exit 2 ;; esac
      case "$pin" in
        *[!0-9a-fA-F]*|'') echo "not a commit SHA in: $arg"; exit 2 ;;
      esac
      if [ "${#pin}" -lt 7 ] || [ "${#pin}" -gt 40 ]; then echo "SHA must have 7 to 40 characters: $arg"; exit 2; fi
      prs+=("$num"); pins+=("$(printf '%s' "$pin" | tr 'A-F' 'a-f')") ;;
    ''|*[!0-9]*) echo "not a pull request number: $arg"; exit 2 ;;
    *) prs+=("$arg"); pins+=("") ;;
  esac
done
if [ "$want_timeout" -eq 1 ]; then echo "--wait-timeout needs a number of seconds"; exit 2; fi
if [ "${#prs[@]}" -eq 0 ]; then usage; exit 2; fi
case "$MIN_CHECKS" in ''|*[!0-9]*) echo "MIN_CHECKS must be a number"; exit 2 ;; esac

command -v gh >/dev/null 2>&1 || { echo "STOP: gh is not installed"; exit 2; }

perm=$(gh repo view "$REPO" --json viewerPermission --jq .viewerPermission | tr -d '\r')
case "$perm" in
  WRITE|MAINTAIN|ADMIN) ;;
  *)
    if [ "$dry" -eq 1 ]; then
      echo "note: permission is $perm; a real run would stop here"
    else
      echo "STOP: permission is $perm, not WRITE. Nothing merged."; exit 2
    fi ;;
esac

field() { gh pr view "$1" --repo "$REPO" --json "$2" --jq ".$2" | tr -d '\r'; }

if [ "$dry" -eq 1 ]; then
  echo "dry run: repo=$REPO min_checks=$MIN_CHECKS order=${prs[*]}"
  for i in "${!prs[@]}"; do
    n=${prs[$i]}
    [ -n "${pins[$i]}" ] && echo "#$n pinned=${pins[$i]}"
    echo "#$n state=$(field "$n" state) mergeStateStatus=$(field "$n" mergeStateStatus) head=$(field "$n" headRefOid)"
  done
  echo "dry run: nothing changed"
  exit 0
fi

# Single-run lock. Several runs at the same time make each other BEHIND again.
have_lock=0
release_lock() { if [ "$have_lock" -eq 1 ]; then rm -rf "$LOCK"; have_lock=0; fi; }
acquire_lock() {
  local try pid waited=0 told=0
  while :; do
    for try in 1 2; do
      if mkdir "$LOCK" 2>/dev/null; then
        echo "$$" > "$LOCK/pid"; have_lock=1; return 0
      fi
      pid=$(cat "$LOCK/pid" 2>/dev/null || true)
      if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then break; fi
      echo "removing stale lock $LOCK (pid ${pid:-unknown} is gone)"
      rm -rf "$LOCK"
      pid=""
    done
    if [ -z "$pid" ]; then
      echo "STOP: cannot take the lock $LOCK"; return 1
    fi
    if [ "$wait_lock" -ne 1 ]; then
      echo "STOP: another merge-queue run is active (pid $pid, lock $LOCK). Wait for it, or use --wait."
      return 1
    fi
    if [ "$told" -eq 0 ]; then
      echo "waiting: another merge-queue run is active (pid $pid, lock $LOCK); checking every 20 s, timeout ${wait_timeout} s"
      told=1
    fi
    if [ "$waited" -ge "$wait_timeout" ]; then
      echo "STOP: timeout after ${waited} s; the lock $LOCK is still held by pid $pid. Nothing merged."
      return 1
    fi
    sleep "${MERGE_QUEUE_POLL:-20}"; waited=$((waited + ${MERGE_QUEUE_POLL:-20}))
  done
}
acquire_lock || exit 1
trap release_lock EXIT
trap 'echo "interrupted"; exit 1' INT TERM

# Wait until the PR head is $2 and every check on it passed (SUCCESS, SKIPPED or NEUTRAL).
# Return 1 on a failed check, 2 on timeout (60 min), 3 when the head changed.
wait_checks() {
  local n=$1 sha=$2 i out head states total ok
  for i in $(seq 1 120); do
    out=$(gh pr view "$n" --repo "$REPO" --json headRefOid,statusCheckRollup \
      --jq '.headRefOid + " " + ([.statusCheckRollup[]? | (if (.conclusion // "") == "" then (.status // "PENDING") else .conclusion end)] | join(","))' | tr -d '\r')
    head=${out%% *}; states=${out#* }
    if [ -n "$head" ] && [ "$head" != "$sha" ]; then
      echo "head of #$n changed from $sha to $head"; return 3
    fi
    if [ "$head" = "$sha" ]; then
      case ",$states," in
        *,FAILURE,*|*,CANCELLED,*|*,TIMED_OUT,*|*,ACTION_REQUIRED,*|*,STARTUP_FAILURE,*|*,ERROR,*)
          echo "checks failed on #$n: $states"; return 1 ;;
      esac
      total=$(echo "$states" | tr ',' '\n' | grep -c .)
      ok=$(echo "$states" | tr ',' '\n' | grep -c -E '^(SUCCESS|SKIPPED|NEUTRAL)$')
      if [ "$total" -ge "$MIN_CHECKS" ] && [ "$ok" -eq "$total" ]; then return 0; fi
    fi
    sleep 30
  done
  echo "timeout waiting for checks on #$n"; return 2
}

wait_known() {
  local ms
  ms=$(field "$1" mergeStateStatus)
  while [ "$ms" = "UNKNOWN" ]; do sleep 10; ms=$(field "$1" mergeStateStatus); done
  echo "$ms"
}

head_changed_stop() {
  echo "STOP: head of #$1 changed; review the new commit, then run again."
  exit 1
}

for i in "${!prs[@]}"; do
  n=${prs[$i]}; pin=${pins[$i]}
  echo "=== #$n $(date +%H:%M:%S)"
  if [ "$(field "$n" state)" != "OPEN" ]; then echo "skip: #$n is not open"; continue; fi
  reviewed=$(field "$n" headRefOid)   # the head that was open when this run reached the PR
  if [ -n "$pin" ]; then
    case "$reviewed" in
      "$pin"*) reviewed=$reviewed ;;
      *) echo "STOP: head of #$n is $reviewed, not the reviewed $pin; review again."; exit 1 ;;
    esac
  fi
  merged=0
  for attempt in 1 2 3 4; do
    ms=$(wait_known "$n")
    case "$ms" in
      DIRTY) echo "STOP: #$n has conflicts with main"; exit 1 ;;
      BEHIND)
        echo "update-branch #$n"
        gh pr update-branch "$n" --repo "$REPO" >/dev/null || { echo "STOP: update-branch failed on #$n"; exit 1; }
        # Wait for the new head. It must be the merge commit of our own update:
        # one parent is the head we had before.
        newhead=$reviewed
        for i in $(seq 1 12); do
          sleep 10
          newhead=$(field "$n" headRefOid)
          [ "$newhead" != "$reviewed" ] && break
        done
        if [ "$newhead" = "$reviewed" ]; then echo "STOP: #$n head did not change after update-branch"; exit 1; fi
        if ! gh api "repos/$REPO/commits/$newhead" --jq '.parents[].sha' | tr -d '\r' | grep -q "^$reviewed$"; then
          head_changed_stop "$n"
        fi
        reviewed=$newhead ;;
    esac
    sha=$(field "$n" headRefOid)
    [ "$sha" = "$reviewed" ] || head_changed_stop "$n"
    wait_checks "$n" "$sha"; rc=$?
    if [ "$rc" -eq 3 ]; then head_changed_stop "$n"; fi
    if [ "$rc" -ne 0 ]; then echo "STOP at #$n"; gh pr checks "$n" --repo "$REPO"; exit 1; fi
    ms=$(wait_known "$n")
    if [ "$ms" = "CLEAN" ] || [ "$ms" = "HAS_HOOKS" ]; then
      if gh pr merge "$n" --repo "$REPO" --merge --match-head-commit "$sha"; then
        echo "merged #$n at $sha"; merged=1; sleep 10; break
      fi
      echo "merge refused on #$n; try again"
    elif [ "$ms" = "BEHIND" ]; then
      echo "main moved while #$n waited; try again"
    else
      echo "STOP: #$n is $ms after green checks"; exit 1
    fi
  done
  [ "$merged" -eq 1 ] || { echo "STOP: #$n not merged after 4 tries"; exit 1; }
done
echo "DONE $(date +%H:%M:%S)"
