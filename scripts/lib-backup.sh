#!/usr/bin/env bash
# Shared helpers for scripts/backup.sh: optional encryption + rotation. Sourced, not run.
#
# Encryption is on when BACKUP_PASSPHRASE is set (in .env or the environment; never commit it).
# Files become *.gpg (AES256, gpg symmetric). Decrypt:
#   gpg --batch --pinentry-mode loopback --passphrase "$BACKUP_PASSPHRASE" -d db_X.dump.gpg > db_X.dump
# Lose the passphrase = lose the backups. Keep a copy of it somewhere safe, away from the server.

# backup_encrypt FILE -> replaces FILE with FILE.gpg when BACKUP_PASSPHRASE is set; prints the final path.
backup_encrypt() {
  local f="$1"
  if [ -z "${BACKUP_PASSPHRASE:-}" ]; then
    echo "$f"
    return 0
  fi
  command -v gpg >/dev/null 2>&1 || { echo "Backup FAILED: BACKUP_PASSPHRASE is set but gpg is not installed" >&2; return 1; }
  # Passphrase goes through a file descriptor, never the command line (not visible in ps).
  gpg --batch --yes --quiet --pinentry-mode loopback --symmetric --cipher-algo AES256 \
    --passphrase-fd 3 -o "$f.gpg" "$f" 3<<<"$BACKUP_PASSPHRASE"
  [ -s "$f.gpg" ] || { echo "Backup FAILED: $f.gpg is empty" >&2; return 1; }
  rm -f "$f"
  echo "$f.gpg"
}

# backup_rotate DIR DAYS -> deletes db_/files_ backups (plain or .gpg) older than DAYS days.
backup_rotate() {
  local dir="$1" days="$2"
  case "$days" in '' | *[!0-9]*) echo "BACKUP_KEEP_DAYS must be a whole number" >&2; return 1 ;; esac
  find "$dir" -maxdepth 1 -type f \( -name 'db_*.dump' -o -name 'db_*.dump.gpg' \
    -o -name 'files_*.tgz' -o -name 'files_*.tgz.gpg' \) -mtime +"$days" -delete
}
