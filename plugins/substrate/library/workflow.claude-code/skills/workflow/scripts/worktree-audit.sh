#!/usr/bin/env bash
# Read-only worktree prune audit. Classifies every git worktree by size, merge
# state, uncommitted work, remote/PR state, and the most recent chat that
# operated in it. Emits a table sorted by size with a suggested bucket. Never
# deletes anything; deletion stays a human-gated step in the playbook.
#
# Usage: worktree-audit.sh [-b|--base <ref>] [repo-path]
#        worktree-audit.sh --check <worktree> [<list>]
#   repo-path defaults to the current repo.
#   -b sets the ref the MERGED column checks against (e.g. origin/integration).
#   Without it the base is origin/HEAD, then origin/main, then origin/master.
#   origin/HEAD is the remote's default branch, not necessarily the branch PRs
#   merge into; pass -b when they differ.
#   --check lists what would be lost with one worktree, and exits 0 only when that
#   is nothing. With <list>, a file that holds the output of an earlier --check, it
#   exits 0 only when nothing in the worktree has changed since.
set -u

base=""; check=""; seen=""
while [ $# -gt 0 ]; do
	case "$1" in
	-b|--base) [ $# -ge 2 ] || { echo "error: $1 needs a ref" >&2; exit 2; }; base="$2"; shift 2 ;;
	--check) [ $# -ge 2 ] || { echo "error: $1 needs a worktree" >&2; exit 2; }; check="$2"; seen="${3:-}"; break ;;
	-h|--help) sed -n '2,/^set -u/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
	-*) echo "error: unknown option: $1" >&2; exit 2 ;;
	*) break ;;
	esac
done

# Prints a line for each thing in a checkout that no commit holds: what `git status`
# lists, then what a paused rebase, merge or `git am` keeps, then the same for each
# submodule. The flags override a git config that hides some of them.
files_in() {
	local dir f
	if ! git -C "$1" status --porcelain --ignored --untracked-files=normal --ignore-submodules=none 2>/dev/null \
		|| ! dir=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null); then echo "unreadable $1"; return; fi
	for f in rebase-merge/autostash rebase-apply MERGE_AUTOSTASH; do
		[ -e "$dir/$f" ] && echo "paused $dir/$f"
	done
	git -C "$1" -c core.quotePath=false ls-files -s | awk -F'\t' '/^160000 /{print $2}' | while IFS= read -r f; do
		[ -e "$1/$f/.git" ] || continue
		{ files_in "$1/$f"; [ -d "$1/$f/.git" ] && unpushed_in "$1/$f/.git"; } \
			| awk -v name="$f" '{print $0 " (in submodule " name ")"}'
	done
}

# Prints the commits of a submodule's git folder that its remote does not have. The
# folder goes with the worktree, and its branches and stashes go too.
unpushed_in() {
	git --git-dir="$1" --work-tree="$1" rev-list --oneline HEAD --all --not --remotes 2>/dev/null \
		| sed 's/^/commit /'
	[ "${PIPESTATUS[0]}" = 0 ] || echo "unreadable $1"
	left_in --git-dir="$1" --work-tree="$1"
}

# Prints the commits that HEAD was on and moved away from, and that no ref holds. Only
# this checkout's own log still knows them. An amend or a rebase keeps the author, the
# time and the subject, so a commit that lives on in a newer version is left out.
left_in() {
	local old lost
	old=$(git "$@" log -g --format=%H HEAD 2>/dev/null | sort -u)
	[ -n "$old" ] || return
	# shellcheck disable=SC2086
	lost=$(git "$@" log --format='%at %ae %s%x09%h %s' $old --not HEAD --branches --tags --remotes 2>/dev/null)
	[ -n "$lost" ] || return
	git "$@" log --format='%at %ae %s' HEAD --branches --tags --remotes 2>/dev/null \
		| awk -F'\t' 'NR == FNR {lost[++n] = $0; next} {kept[$0]} END {
			for (i = 1; i <= n; i++) { split(lost[i], c, "\t"); if (!(c[1] in kept)) print "commit " c[2] } }' \
			<(printf '%s\n' "$lost") -
}

# Prints all that goes with a worktree, except the commits on its own HEAD.
held_in() {
	local dir g
	files_in "$1"
	left_in -C "$1"
	dir=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null) || return
	find "$dir/modules" -type d -name objects 2>/dev/null | while IFS= read -r g; do
		unpushed_in "${g%/objects}" | awk -v dir="${g%/objects}" '{print $0 " (in " dir ")"}'
	done
}

if [ -n "$check" ]; then
	case "$seen" in ""|/*) ;; *) seen="$PWD/$seen" ;; esac
	[ -z "$seen" ] || [ -f "$seen" ] || { echo "error: no such list: $seen" >&2; exit 2; }
	# A worktree whose folder is gone is looked up in the repo this runs in.
	[ -d "$check" ] && { cd "$check" || exit 2; check=$(pwd -P); }
	head=$(git worktree list --porcelain 2>/dev/null | wt="$check" awk '
		/^worktree /{n++; found = n > 1 && $0 == "worktree " ENVIRON["wt"]} found && /^HEAD /{print $2}')
	[ -n "$head" ] || { echo "error: not a linked worktree: $check" >&2; exit 2; }
	now=$(held_in "$check"
		git rev-list --oneline "$head" --not --branches --tags --remotes | sed 's/^/commit /'
		[ "${PIPESTATUS[0]}" = 0 ] || echo "unreadable $head")
	[ -n "$now" ] && printf '%s\n' "$now"
	[ -d "$check" ] || echo "The folder is gone. If it was moved, run: git worktree repair <new path>. If not, git drops \
this worktree after three months, so save commits listed here now: git branch <name> $head" >&2
	[ -n "$seen" ] || { [ -z "$now" ]; exit; }
	[ "$now" = "$(cat "$seen")" ] && { [ ! -d "$check" ] || [ -z "$(find "$check" -cnewer "$seen" 2>&1)" ]; } && exit
	echo "changed since $seen" >&2; exit 1
fi

repo="${1:-$(git rev-parse --show-toplevel 2>/dev/null)}"
[ -z "$repo" ] && { echo "not in a git repo; pass a repo path" >&2; exit 1; }
cd "$repo" || exit 1
git rev-parse --git-dir >/dev/null 2>&1 || { echo "error: not a git repo: $repo" >&2; exit 1; }

# Main worktree is the first entry; everything else is a candidate.
main_wt=$(git worktree list --porcelain | awk '/^worktree /{print substr($0, 10); exit}')

if [ -z "$base" ]; then
	for cand in "$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null)" origin/main origin/master; do
		[ -n "$cand" ] && git rev-parse --verify --quiet "$cand^{commit}" >/dev/null && { base="$cand"; break; }
	done
	[ -z "$base" ] && { echo "error: no base ref (origin/HEAD, origin/main, origin/master all missing); pass -b <ref>" >&2; exit 1; }
	echo "warn: no -b given; MERGED checks against $base" >&2
fi

# The base drives the merge check. The fetch is best-effort (stale is fine for
# a first pass) and runs before the check, since -b may name a branch not
# fetched yet. The explicit refspec creates it even in a single-branch clone.
case "$base" in
origin/*) git fetch origin "+refs/heads/${base#origin/}:refs/remotes/$base" --quiet 2>/dev/null \
	|| echo "warn: could not fetch $base; merged column may be stale" >&2 ;;
esac
git rev-parse --verify --quiet "$base^{commit}" >/dev/null 2>&1 || { echo "error: base ref not found: $base" >&2; exit 1; }

# GNU coreutils (Linux, Homebrew gnubin) reads `stat -f` as file system status
# and `date -r` as a file, so pick the stat and date flags once.
if stat -c %Y / >/dev/null 2>&1; then
	stat_fmt=(-c '%Y %n'); fmt_day() { date -d "@$1" '+%Y-%m-%d'; }
else
	stat_fmt=(-f '%m %N'); fmt_day() { date -r "$1" '+%Y-%m-%d'; }
fi

# PR state by branch, fetched once as [{number, state, head}] with a lowercase
# state. Origin when its CLI can read this repo's PRs, otherwise gh. Empty when
# neither can.
prs=$(mktemp)
if command -v origin >/dev/null 2>&1 \
	&& raw=$(origin pr list --author "@me" --state all --limit 1000 \
		--json number,status,headRef 2>/dev/null); then
	printf '%s' "$raw" | jq '[.[] | {number, state: .status, head: .headRef}]' > "$prs" 2>/dev/null
elif raw=$(gh pr list --author "@me" --state all --limit 1000 \
	--json number,state,headRefName 2>/dev/null); then
	printf '%s' "$raw" | jq '[.[] | {number, state: (.state | ascii_downcase), head: .headRefName}]' > "$prs" 2>/dev/null
fi
[ -s "$prs" ] || echo "[]" > "$prs"

# Transcripts dir: ${CLAUDE_CONFIG_DIR:-~/.claude}/projects/<repo path, each / and . changed to ->.
slug=$(printf '%s' "$main_wt" | sed 's#[/.]#-#g')
transcripts="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects/$slug"
now=$(date +%s)

echo "# base: $base"
printf "SIZE\tAGE\tMERGED\tDIRTY\tREMOTE\tPR\tLAST_CHAT\tBUCKET\tWORKTREE\n"

# HEAD comes from the list, since git still holds the commits of a worktree whose
# folder is gone.
git worktree list --porcelain | awk '/^worktree /{wt=substr($0, 10)} /^HEAD /{print $2 "\t" wt}' | while IFS=$'\t' read -r head wt; do
	[ "$wt" = "$main_wt" ] && continue

	size=$(du -sh "$wt" 2>/dev/null | awk '{print $1}')
	head_ts=$(git -C "$wt" log -1 --format='%ct' HEAD 2>/dev/null || echo 0)
	age=$([ "$head_ts" -gt 0 ] 2>/dev/null && echo "$(( (now - head_ts) / 86400 ))d" || echo "?")

	# Squash-merged branches are not ancestors of the base, so PR state is the
	# real signal; merge-base only catches fast-forward/rebase merges.
	git merge-base --is-ancestor "$head" "$base" 2>/dev/null && merged=YES || merged=no

	# Tracked edits, commits HEAD moved away from, and what a rebase or a submodule
	# holds, then new files, then
	# ignored files. A worktree git cannot read is not clean.
	held=$(held_in "$wt")
	if [ -z "$held" ]; then dirty=clean
	elif printf '%s\n' "$held" | grep -q '^unreadable '; then dirty=unreadable
	elif n=$(printf '%s\n' "$held" | grep -c '^[^?!]'); then dirty="wip:$n"
	elif n=$(printf '%s\n' "$held" | grep -c '^??'); then dirty="scratch:$n"
	else dirty="ignored:$(printf '%s\n' "$held" | grep -c '^!!')"; fi

	branch=$(git -C "$wt" symbolic-ref --quiet --short HEAD 2>/dev/null || echo "")
	if [ -z "$branch" ]; then
		# Commits that no ref holds are lost with the worktree.
		n=$(git rev-list --count "$head" --not --branches --tags --remotes 2>/dev/null)
		[ "$n" = 0 ] && remote=detached || remote="detached:${n:-?}"
	elif git -C "$wt" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
		[ "$(git -C "$wt" rev-parse "origin/$branch" 2>/dev/null)" = "$head" ] \
			&& remote=pushed \
			|| remote="ahead$(git -C "$wt" rev-list --count "origin/$branch..HEAD" 2>/dev/null)"
	else remote=no-remote; fi

	pr=$([ -n "$branch" ] && jq -r --arg b "$branch" \
		'.[] | select(.head==$b) | "#\(.number)/\(.state)"' "$prs" 2>/dev/null | head -1)
	[ -z "$pr" ] && pr="-"

	# Most recent chat whose transcript operated in this worktree. Match path
	# followed by "/" or a quote so glint-482 does not match glint-482-r37.
	last="-"; last_ts=0
	if [ -d "$transcripts" ]; then
		# rg where it is installed, else grep: without either the column would read "-" and a
		# worktree with a recent chat would look safe to remove.
		if command -v rg >/dev/null 2>&1; then search=(rg -l -F -e "${wt}/" -e "${wt}\"")
		else search=(grep -rlF -e "${wt}/" -e "${wt}\""); fi
		f=$("${search[@]}" "$transcripts" 2>/dev/null \
			| xargs stat "${stat_fmt[@]}" 2>/dev/null | sort -rn | head -1)
		if [ -n "$f" ]; then last_ts=$(echo "$f" | awk '{print $1}')
			last=$(fmt_day "$last_ts" 2>/dev/null); fi
	fi
	recent=$([ "$last_ts" -gt 0 ] 2>/dev/null && [ $(( (now - last_ts) / 86400 )) -le 4 ] && echo yes || echo no)

	case "$dirty:$remote" in wip:*|scratch:*|*:detached:*) bucket=hold-wip ;; *)
		case "$pr" in */open|*/draft) bucket=hold-open-pr ;; *)
			if [ "$recent" = yes ]; then bucket=verify-recent-chat
			elif [ "$dirty" = clean ] && { [ "$merged" = YES ] || [ "$pr" != "-" ]; }; then bucket=safe
			else bucket=review; fi ;;
		esac ;;
	esac

	printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
		"$size" "$age" "$merged" "$dirty" "$remote" "$pr" "$last" "$bucket" "$wt"
done | sort -t$'\t' -k1,1 -rh

rm -f "$prs"
