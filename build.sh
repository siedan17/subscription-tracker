#!/usr/bin/env bash
set -e

# Read app_name from config.yml
APP_NAME=$(python3 -c "import yaml; c=yaml.safe_load(open('config.yml')); print(c.get('app_name', 'subscription-tracker'))")

pip install pyinstaller
pyinstaller --onefile --add-data "static:static" --name "$APP_NAME" app.py

# Place config.yml next to the executable so the user can edit it
cp config.yml dist/config.yml

echo "Built: dist/$APP_NAME"
echo "Config: dist/config.yml"
