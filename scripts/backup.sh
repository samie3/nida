#!/usr/bin/env bash
# Back up Nida: the whole database + uploaded files + call recordings, into ./backups/.
#
#   bash scripts/backup.sh            # on the server, inside the nida folder
#   crontab: 30 3 * * * cd /opt/nida && bash scripts/backup.sh >> backups/backup.log 2>&1
#
# Keeps the last BACKUP_KEEP_DAYS days (default 14). Copy ./backups to another place too (e.g. your PC:
#   scp -r root@SERVER:/opt/nida/backups .) - a backup that lives only on the same server is not a backup.
# Encryption: set BACKUP_PASSPHRASE (in .env, never committed) and every file is saved as *.gpg (AES256).
# Restore (overwrites the current data!): docs/DEPLOY.md, "Restore a backup".
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib-backup.sh
. scripts/lib-backup.sh
if [ -z "${BACKUP_PASSPHRASE:-}" ] && [ -f .env ]; then
  BACKUP_PASSPHRASE="$(sed -n 's/^BACKUP_PASSPHRASE=//p' .env | tail -n1)"
fi
if [ -z "${BACKUP_KEEP_DAYS:-}" ] && [ -f .env ]; then
  BACKUP_KEEP_DAYS="$(sed -n 's/^BACKUP_KEEP_DAYS=\([0-9]*\).*/\1/p' .env | tail -n1)"
fi

compose() {
  if [ -f docker-compose.prod.yml ] && grep -q '^DOMAIN=.\+' .env 2>/dev/null; then
    docker compose -f docker-compose.yml -f docker-compose.prod.yml "$@"
  else
    docker compose "$@"
  fi
}

keep="${BACKUP_KEEP_DAYS:-14}"
stamp="$(date +%Y-%m-%d_%H%M)"
mkdir -p backups
chmod 700 backups

# Database (custom format: compressed, restore with pg_restore). Uses the db container's own login.
compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"backups/db_${stamp}.dump"
# Files: uploads + recordings (read through the api container, which mounts both volumes).
compose exec -T api tar -C /data -czf - uploads recordings >"backups/files_${stamp}.tgz"

for f in "backups/db_${stamp}.dump" "backups/files_${stamp}.tgz"; do
  [ -s "$f" ] || { echo "Backup FAILED: $f is empty" >&2; exit 1; }
done
db_out="$(backup_encrypt "backups/db_${stamp}.dump")"
files_out="$(backup_encrypt "backups/files_${stamp}.tgz")"
backup_rotate backups "$keep"
echo "Backup OK: $db_out ($(du -h "$db_out" | cut -f1)), $files_out ($(du -h "$files_out" | cut -f1))"
