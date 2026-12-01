#!/bin/bash
set -e

echo "Running Django collectstatic..."

python3 -m pip install --break-system-packages -r requirements.txt

python3 manage.py collectstatic --noinput --clear
python3 manage.py migrate --noinput

echo "Static collection and database migrations completed."