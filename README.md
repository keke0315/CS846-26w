Microblog (Twitter-like) — Minimal Flask app

Features:
- Create user profiles
- Post short text updates (280-character limit)
- Global chronological feed
- Like posts
- Reply to posts (one level deep)
- Login (simple session-based)
- View user profiles and their posts

Constraints:
- No private messages
- No retweets/reposts
- No follower graph

Run:
- Create virtualenv, install requirements from requirements.txt
- Start the server (default now uses port 5001 to avoid macOS port conflicts):

```bash
cd '/Users/xiangruike/Desktop/846 code/microblog'
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# start server (foreground)
python app.py
# open http://127.0.0.1:5001/
```

Tests:
- pytest included

Logs:
- JSON and Markdown logs written to `logs/` after tests run
