#!/bin/bash
set -e

# activate virtualenv if present
if [ -f .venv/bin/activate ]; then
  . .venv/bin/activate
fi

# run the app (app.py will create DB and start the server)
exec python app.py
