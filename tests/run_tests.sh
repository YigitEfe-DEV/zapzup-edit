#!/usr/bin/env bash
# Run every test suite in tests/ and report a summary. Exit nonzero if any suite fails.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "== py_compile =="
python3 -m py_compile "$ROOT"/scripts/*.py || exit 1

failed=()
for suite in "$ROOT"/tests/test_*.sh; do
  echo "== $(basename "$suite") =="
  if bash "$suite"; then
    echo "SUITE PASS: $(basename "$suite")"
  else
    echo "SUITE FAIL: $(basename "$suite")"
    failed+=("$(basename "$suite")")
  fi
done

if ((${#failed[@]})); then
  echo "FAILED: ${failed[*]}"
  exit 1
fi
echo "ALL SUITES PASSED"
