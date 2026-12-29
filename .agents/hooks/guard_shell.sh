#!/usr/bin/env bash
# PreToolUse destructive-command guardrail hook for coding agents.
# Reads hook JSON on stdin; exits 2 to block dangerous shell patterns, 0 otherwise.
set -euo pipefail

payload="$(cat)"

if printf '%s' "${payload}" | grep -Eiq \
  'rm[[:space:]]+-rf[[:space:]]+/($|[[:space:]"])|terraform[[:space:]]+destroy|gcloud[[:space:]]+projects[[:space:]]+delete|git[[:space:]]+push[[:space:]]+.*--force'; then
  echo "BLOCKED by guard_shell.sh: destructive shell command detected." >&2
  exit 2
fi

exit 0
