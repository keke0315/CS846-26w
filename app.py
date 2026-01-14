from flask import Flask, request, render_template, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from datetime import datetime
import os
import logging
import json
from urllib.parse import quote

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///microblog.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('MICROBLOG_SECRET', 'dev-secret')

# setup logging
os.makedirs('logs', exist_ok=True)
logger = logging.getLogger('microblog')
logger.setLevel(logging.DEBUG)
fh = logging.FileHandler('logs/app.log')
fh.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
fh.setFormatter(formatter)
logger.addHandler(fh)

# json log helper
json_logs = []

db = SQLAlchemy()
login_manager = LoginManager()
# register extensions for the module-level app
db.init_app(app)
login_manager.init_app(app)

# models
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    bio = db.Column(db.String(280), default='')
    password = db.Column(db.String(128), nullable=False)
    posts = db.relationship('Post', backref='author', lazy=True)

    def to_dict(self):
        return {"id": self.id, "username": self.username, "bio": self.bio}

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.String(280), nullable=False)
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    likes = db.relationship('Like', backref='post', lazy=True, cascade='all, delete-orphan')
    replies = db.relationship('Reply', backref='parent_post', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {"id": self.id, "body": self.body, "timestamp": self.timestamp.isoformat(), "user_id": self.user_id}

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)

class Reply(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.String(280), nullable=False)
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None


def client_wants_json(req=None):
    """Return True when the incoming request should be treated as an API/JSON request.

    Heuristics:
    - request.is_json is True
    - Accept header prefers application/json over text/html
    - Accept header explicitly contains application/json
    Otherwise treat as a browser/form request.
    """
    if req is None:
        req = request
    if getattr(req, 'is_json', False):
        return True
    # if the form explicitly indicates it's from the web UI, treat as browser request
    try:
        if getattr(req, 'form', None) and req.form.get('from_web'):
            return False
    except Exception:
        pass
    # treat requests that have no form data (common in API tests/clients) as JSON/API
    if req.method in ('POST', 'PUT', 'PATCH', 'DELETE') and not getattr(req, 'form', None):
        return True
    accept = req.headers.get('Accept', '')
    # best_match may return None if headers absent
    try:
        best = req.accept_mimetypes.best_match(['application/json', 'text/html'])
    except Exception:
        best = None
    if best == 'application/json':
        # prefer JSON when it's the best match
        return True
    if 'application/json' in accept:
        return True
    return False


def make_ui_url(payload_dict):
    # produce a url to /action with the payload encoded as a query parameter
    try:
        s = json.dumps(payload_dict, ensure_ascii=False)
    except Exception:
        s = json.dumps({'message': 'unserializable payload'})
    # quote will be applied by url_for but ensure compactness
    return url_for('action_result', payload=s)

# simple routes (JSON API)
@app.route('/register', methods=['GET', 'POST'])
def register():
    # GET -> show registration UI; POST -> process registration (API or form)
    if request.method == 'GET':
        return render_template('register.html')

    def _payload():
        if request.is_json:
            return request.get_json(silent=True) or {}
        # convert ImmutableMultiDict to dict
        return request.form.to_dict() if request.form else {}

    data = _payload()
    username = data.get('username')
    password = data.get('password')
    bio = data.get('bio', '')
    logger.debug(f'register payload: {data}')
    if not username or not password:
        if client_wants_json():
            return jsonify({'error': 'username and password required'}), 400
        flash('username and password required')
        return redirect(url_for('web_register'))
    existing = User.query.filter_by(username=username).first()
    logger.debug(f'existing user check for {username}: {existing}')
    if existing:
        if client_wants_json():
            return jsonify({'error': 'username taken'}), 400
        flash('username taken')
        return redirect(url_for('web_register'))
    user = User(username=username, password=password, bio=bio)
    db.session.add(user)
    db.session.commit()
    logger.info(f'User registered: {username}')
    json_logs.append({"event": "register", "username": username})
    if client_wants_json():
        payload = {'user': user.to_dict()}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload), 201
    # browser flow -> show action page then return to index
    return redirect(url_for('action_result', message='registered successfully', redirect_to=url_for('web_index')))

@app.route('/login', methods=['POST'])
def login():
    def _payload():
        if request.is_json:
            return request.get_json(silent=True) or {}
        return request.form.to_dict() if request.form else {}

    data = _payload()
    username = data.get('username')
    password = data.get('password')
    user = User.query.filter_by(username=username, password=password).first()
    if not user:
        if client_wants_json():
            return jsonify({'error': 'invalid credentials'}), 401
        flash('invalid credentials')
        return redirect(url_for('web_login'))
    login_user(user)
    logger.info(f'User logged in: {username}')
    json_logs.append({"event": "login", "username": username})
    if client_wants_json():
        payload = {'message': 'logged in', 'user': user.to_dict()}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload)
    return redirect(url_for('action_result', message='logged in', redirect_to=url_for('web_index')))

@app.route('/logout', methods=['POST'])
@login_required
def logout():
    username = current_user.username
    logout_user()
    logger.info(f'User logged out: {username}')
    json_logs.append({"event": "logout", "username": username})
    if client_wants_json():
        payload = {'message': 'logged out'}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload)
    # after logout, show page and auto-redirect home after 2s
    return redirect(url_for('action_result', message='logged out', redirect_to=url_for('web_index'), delay=2))

@app.route('/posts', methods=['POST'])
@login_required
def create_post():
    if client_wants_json():
        data = request.get_json(silent=True) or {}
    else:
        data = request.form.to_dict() if request.form else {}
    body = (data.get('body') or '').strip()
    if not body:
        return jsonify({'error': 'body required'}), 400
    if len(body) > 280:
        return jsonify({'error': 'body too long'}), 400
    post = Post(body=body, author=current_user)
    db.session.add(post)
    db.session.commit()
    logger.info(f'Post created by {current_user.username}: {post.id}')
    json_logs.append({"event": "create_post", "user": current_user.username, "post_id": post.id})
    if client_wants_json():
        payload = {'post': post.to_dict()}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload), 201
    # browser: go to post detail page
    return redirect(url_for('web_post_detail', post_id=post.id))

@app.route('/posts', methods=['GET'])
def feed():
    posts = Post.query.order_by(Post.timestamp.desc()).all()
    result = []
    for p in posts:
        result.append({
            'post': p.to_dict(),
            'author': p.author.to_dict(),
            'likes': len(p.likes),
            'replies': [ {'reply': r.body, 'user_id': r.user_id, 'timestamp': r.timestamp.isoformat()} for r in p.replies ]
        })
    return jsonify({'posts': result})

@app.route('/posts/<int:post_id>/like', methods=['POST'])
@login_required
def like_post(post_id):
    post = Post.query.get_or_404(post_id)
    if Like.query.filter_by(user_id=current_user.id, post_id=post_id).first():
        if client_wants_json():
            return jsonify({'error': 'already liked'}), 400
        flash('already liked')
        return redirect(url_for('web_index'))
    like = Like(user_id=current_user.id, post_id=post_id)
    db.session.add(like)
    db.session.commit()
    logger.info(f'Post liked: {post_id} by {current_user.username}')
    json_logs.append({"event": "like", "user": current_user.username, "post_id": post_id})
    if client_wants_json():
        payload = {'message': 'liked', 'post_id': post_id}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload)
    return redirect(url_for('web_post_detail', post_id=post_id))

@app.route('/posts/<int:post_id>/reply', methods=['POST'])
@login_required
def reply_post(post_id):
    post = Post.query.get_or_404(post_id)
    if client_wants_json():
        data = request.get_json(silent=True) or {}
    else:
        data = request.form.to_dict() if request.form else {}
    body = (data.get('body') or '').strip()
    if not body:
        return jsonify({'error': 'body required'}), 400
    if len(body) > 280:
        return jsonify({'error': 'body too long'}), 400
    reply = Reply(body=body, user_id=current_user.id, post_id=post_id)
    db.session.add(reply)
    db.session.commit()
    logger.info(f'Reply created on {post_id} by {current_user.username}')
    json_logs.append({"event": "reply", "user": current_user.username, "post_id": post_id, "reply_id": reply.id})
    if client_wants_json():
        payload = {'reply': {'id': reply.id, 'body': reply.body}}
        payload['ui_url'] = make_ui_url(payload)
        return jsonify(payload), 201
    return redirect(url_for('web_post_detail', post_id=post_id))

@app.route('/users/<string:username>', methods=['GET'])
def view_profile(username):
    user = User.query.filter_by(username=username).first_or_404()
    posts = Post.query.filter_by(user_id=user.id).order_by(Post.timestamp.desc()).all()
    return jsonify({'user': user.to_dict(), 'posts': [p.to_dict() for p in posts]})

@app.teardown_appcontext
def shutdown_session(exception=None):
    # write json logs to file on shutdown
    if json_logs:
        with open('logs/events.json', 'w') as f:
            json.dump(json_logs, f, indent=2)
        with open('logs/events.md', 'w') as f:
            for e in json_logs:
                f.write(f"- {e}\n")

# Web UI routes (simple Jinja2 templates)
@app.route('/', methods=['GET'])
def web_index():
    posts = Post.query.order_by(Post.timestamp.desc()).all()
    result = []
    for p in posts:
        result.append({
            'post': p.to_dict(),
            'author': p.author.to_dict(),
            'likes': len(p.likes),
            'replies': p.replies
        })
    return render_template('index.html', posts=result, current_user=current_user)

@app.route('/web/register', methods=['GET'])
def web_register():
    return render_template('register.html')

@app.route('/web/login', methods=['GET'])
def web_login():
    return render_template('login.html')

@app.route('/web/users/<string:username>', methods=['GET'])
def web_view_profile(username):
    user = User.query.filter_by(username=username).first_or_404()
    posts = Post.query.filter_by(user_id=user.id).order_by(Post.timestamp.desc()).all()
    return render_template('profile.html', user=user, posts=posts, current_user=current_user)


@app.route('/web/posts/<int:post_id>', methods=['GET'])
def web_post_detail(post_id):
    post = Post.query.get_or_404(post_id)
    author = post.author
    likes = len(post.likes)
    replies = post.replies
    return render_template('post_detail.html', post=post, author=author, likes=likes, replies=replies, current_user=current_user)


@app.route('/action', methods=['GET', 'POST'])
def action_result():
    # Generic action result page. If a JSON payload is POSTed or a 'payload' query
    # parameter is provided, show a pretty-printed JSON view with a Return button.
    payload = None
    if request.method == 'POST' and request.is_json:
        payload = request.get_json(silent=True)
    elif 'payload' in request.args:
        raw = request.args.get('payload')
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {'raw': raw}

    if payload is not None:
        # Show JSON payload in a friendly UI
        payload_str = json.dumps(payload, indent=2, ensure_ascii=False)
        message = None
        redirect_to = None
        if isinstance(payload, dict):
            message = payload.get('message')
            redirect_to = payload.get('redirect_to')
        return render_template('action_view.html', payload_str=payload_str, payload_obj=payload, message=message, redirect_to=redirect_to or url_for('web_index'))

    # fallback to simple message + optional delay
    message = request.args.get('message', 'Done')
    redirect_to = request.args.get('redirect_to', url_for('web_index'))
    try:
        delay = int(request.args.get('delay', '0'))
    except Exception:
        delay = 0
    return render_template('action_result.html', message=message, redirect_to=redirect_to, delay=delay)
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    # disable reloader when running directly to make backgrounding/nohup reliable
    import os
    port = int(os.environ.get('PORT', '5001'))
    app.run(debug=True, use_reloader=False, host='127.0.0.1', port=port)

# factory for tests
def create_app(test_config=None):
    cfg = {}
    if test_config:
        cfg.update(test_config)
    test_app = Flask(__name__)
    test_app.config.update(cfg)
    # register extensions and blueprints by reusing current module's objects
    db.init_app(test_app)
    login_manager.init_app(test_app)
    # import routes by referencing this module
    with test_app.app_context():
        db.create_all()
    return test_app
