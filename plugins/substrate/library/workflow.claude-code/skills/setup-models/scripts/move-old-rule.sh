#!/usr/bin/env bash
# Move the model rule from its name before the rename, pstack-models, to substrate-models.
# Usage: move-old-rule.sh <rules-dir>
# Moves pstack-models.mdc and pstack-models.md in <rules-dir>, each with its lines as they are,
# when the new name is free. When both names exist, it changes nothing and says so.
set -euo pipefail

if [ "$#" -ne 1 ]; then
	printf 'usage: move-old-rule.sh <rules-dir>\n' >&2
	exit 1
fi

for ext in mdc md; do
	old="$1/pstack-models.$ext"
	new="$1/substrate-models.$ext"
	[ -f "$old" ] || continue
	if [ -e "$new" ]; then
		printf 'kept both %s and %s: the new one is the rule, so delete the old one unless another plugin reads it\n' "$old" "$new"
	else
		mv "$old" "$new"
		printf 'moved %s to %s\n' "$old" "$new"
	fi
done
