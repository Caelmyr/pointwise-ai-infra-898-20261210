#!/usr/bin/env bash
# Reproduce the double-sided shadow-puppet class handoff drill.
# Run from anywhere:  bash run/run_all.sh
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src" PYTHONDONTWRITEBYTECODE=1
PY=python3
DB=run/db
OUT=run/out
SESS=run/sessions
rm -rf "$DB" "$OUT"
mkdir -p "$DB" "$OUT"

run_session() { # db session out-json [err-file]
  local db="$1"
  local sess="$2"
  local out="$3"
  local err="${4:-}"
  if [ -z "$err" ]; then
    err="$OUT/$(basename "$out" .json).err"
  fi
  "$PY" -m shadowfolio --db "$db" session "$sess" >"$out" 2>"$err"
}

echo "== 1. demo (ordinary intro class, repeatable) =="
"$PY" -m shadowfolio demo >"$OUT/demo.json" 2>"$OUT/demo.err"
echo "demo exit=$? (var/shadowfolio.db keeps the intro receipt)"

echo "== 2. two fresh libraries: lesson.json vs lesson-control.json =="
run_session "$DB/lesson.db"          fixtures/lesson.json          "$OUT/lesson-import.json"
run_session "$DB/lesson-control.db"   fixtures/lesson-control.json  "$OUT/lesson-control-import.json"
run_session "$DB/lesson.db"          "$SESS/compare-reads.json"    "$OUT/lesson-compare.json"
run_session "$DB/lesson-control.db" "$SESS/compare-reads.json"    "$OUT/control-compare.json"

echo "== 3. main double-box class: rotate one lantern sheet, east 30-40 / west 40-50 =="
run_session "$DB/main.db" fixtures/lesson.json   "$OUT/main-import.json"
run_session "$DB/main.db" "$SESS/dual-print.json" "$OUT/main-print.json"
run_session "$DB/main.db" "$SESS/main-claims.json" "$OUT/main-claims.json"
run_session "$DB/main.db" "$SESS/proof.json"      "$OUT/proof.json"

echo "== 4. signed-and-printed but unclaimed snapshot, duplicated =="
run_session "$DB/base.db" fixtures/lesson.json    "$OUT/base-import.json"
run_session "$DB/base.db" "$SESS/dual-print.json" "$OUT/base-print.json"
cp "$DB/base.db" "$DB/replay-other.db"
cp "$DB/base.db" "$DB/replay-current.db"

echo "== 5a. replay A: append recheck-other (old w-one take) -> west claim survives =="
run_session "$DB/replay-other.db" fixtures/recheck-other.json "$OUT/replay-other-append.json"
run_session "$DB/replay-other.db" "$SESS/replay-other-claim.json" "$OUT/replay-other-claim.json"

echo "== 5b. replay B: append recheck-current (same w-two contradiction) -> claim blocked =="
run_session "$DB/replay-current.db" fixtures/recheck-current.json "$OUT/replay-current-append.json"
set +e
"$PY" -m shadowfolio --db "$DB/replay-current.db" session "$SESS/replay-current-claim.json" \
  >"$OUT/replay-current-claim.stdout" 2>"$OUT/replay-current-claim.stderr"
RC=$?
set -e
echo "replay-current claim CLI exit=$RC (expect 2)"
test "$RC" -eq 2
grep -q '"error":"evidence-conflict"' "$OUT/replay-current-claim.stderr"
run_session "$DB/replay-current.db" "$SESS/replay-current-verify.json" "$OUT/replay-current-verify.json"

echo "== 6. fresh-process restart re-check + idempotent repeat claims =="
"$PY" run/recheck.py >"$OUT/restart-recheck.stdout.json" 2>"$OUT/recheck.err"
"$PY" run/http_check.py >"$OUT/http-check.stdout.json" 2>"$OUT/http-check.err"

echo "== 7. full unit suite =="
"$PY" -m unittest discover -s tests >"$OUT/unittest.log" 2>&1
tail -3 "$OUT/unittest.log"

echo "ALL STEPS COMPLETE. Transcripts in $OUT, databases in $DB."
