#!/usr/bin/env bash
# Self-test for scripts/lib-backup.sh (encryption round-trip + rotation). No Docker needed:
#   bash scripts/test-backup-lib.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/lib-backup.sh
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# 1. No passphrase: file is left as is.
echo "hello nida" >"$t/db_2026-01-01_0330.dump"
out="$(BACKUP_PASSPHRASE='' backup_encrypt "$t/db_2026-01-01_0330.dump")"
[ "$out" = "$t/db_2026-01-01_0330.dump" ] && [ -f "$out" ] || fail "plain path"

# 2. Passphrase: .gpg replaces the plain file, decrypts back, wrong passphrase fails.
out="$(BACKUP_PASSPHRASE='s3cret pass' backup_encrypt "$t/db_2026-01-01_0330.dump")"
[ "$out" = "$t/db_2026-01-01_0330.dump.gpg" ] || fail "gpg path: $out"
[ ! -e "$t/db_2026-01-01_0330.dump" ] || fail "plain file left behind"
grep -q "hello nida" "$out" && fail "ciphertext contains plaintext"
dec="$(gpg --batch --quiet --pinentry-mode loopback --passphrase 's3cret pass' -d "$out")"
[ "$dec" = "hello nida" ] || fail "round-trip"
if gpg --batch --quiet --pinentry-mode loopback --passphrase 'wrong' -d "$out" >/dev/null 2>&1; then fail "wrong passphrase decrypted"; fi

# 3. Rotation: old files (plain + gpg) go, new ones and unrelated files stay.
for f in db_old.dump files_old.tgz db_old2.dump.gpg files_old2.tgz.gpg notes.txt; do echo x >"$t/$f"; touch -d '40 days ago' "$t/$f"; done
echo x >"$t/db_new.dump.gpg"
backup_rotate "$t" 30
for f in db_old.dump files_old.tgz db_old2.dump.gpg files_old2.tgz.gpg; do [ ! -e "$t/$f" ] || fail "rotate kept $f"; done
[ -e "$t/db_new.dump.gpg" ] && [ -e "$t/notes.txt" ] || fail "rotate removed too much"
backup_rotate "$t" abc 2>/dev/null && fail "bad keep days accepted"
echo "backup lib: all tests passed"
