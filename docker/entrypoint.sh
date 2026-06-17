#!/usr/bin/env bash
set -e

python manage.py migrate --no-input
python manage.py collectstatic --no-input 2>/dev/null || true
python manage.py createcachetable 2>/dev/null || true

exec "$@"
