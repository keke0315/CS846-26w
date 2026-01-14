#!/bin/bash
. .venv/bin/activate
python - <<'PY'
from app import app, db, login_manager
db.init_app(app); login_manager.init_app(app)
with app.app_context():
    db.create_all()
app.run(debug=True, use_reloader=False, host='127.0.0.1', port=5001)
PY
