#!/bin/bash
# Fails if a migration added or changed since <base commit>:
#   - is not named NNNN_short_name.py (CLAUDE.md);
#   - drops or renames a table or column in upgrade(). A failed release switches back to the previous API image without
#     undoing migrations, which only works while the old code still finds every table and column it uses. Removing
#     something takes two releases: stop using it, then remove it later (deployment.md §5.5);
#   - changes, deletes or truncates activity-log rows, or drops or disables the trigger that protects them
#     (architecture.md §4), or the same for log_anchor. Nothing may ever do that, so there is no override.
#   ./check-migrations.sh <base commit>
set -euo pipefail
cd "$(dirname "$0")/.."
base="${1:?usage: check-migrations.sh <base commit>}"
status=0
for file in $(git diff --name-only --diff-filter=AM "$base" HEAD -- 'server/migrations/versions/*.py'); do
  name="$(basename "$file")"
  if ! [[ "$name" =~ ^[0-9]{4}_[a-z0-9_]+\.py$ ]]; then
    echo "$file: migration files are named NNNN_short_name.py." >&2
    status=1
  fi
  upgrade="$(awk '/^def upgrade/{u=1} /^def downgrade/{u=0} u' "$file")"
  found="$(grep -nEi 'drop_column|drop_table|rename_table|new_column_name|drop (column|table)|rename (column|to)' <<<"$upgrade" || true)"
  if [ -n "$found" ]; then
    echo "$file drops or renames something in upgrade():" >&2
    echo "$found" >&2
    status=1
  fi
  protected='(audit_log|log_anchor)'
  found="$(grep -nEi "update +(only +)?$protected|delete +from +(only +)?$protected|truncate( +table)? +(only +)?$protected|drop +(trigger|table)[^;]*$protected|drop +function[^;]*append_only|disable +trigger" <<<"$upgrade" || true)"
  if [ -n "$found" ]; then
    echo "$file touches activity-log rows or their protection in upgrade():" >&2
    echo "$found" >&2
    status=1
  fi
done
[ "$status" = 0 ] && echo "Migrations since ${base:0:7}: only additive changes, activity log untouched."
exit "$status"
