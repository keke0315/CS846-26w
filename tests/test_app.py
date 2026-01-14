import pytest


def register(client, username, password, bio=None):
    payload = {'username': username, 'password': password}
    if bio is not None:
        payload['bio'] = bio
    return client.post('/register', json=payload)


def login(client, username, password):
    return client.post('/login', json={'username': username, 'password': password})


def logout(client):
    return client.post('/logout')


def create_post(client, body):
    return client.post('/posts', json={'body': body})


def like_post(client, post_id):
    return client.post(f'/posts/{post_id}/like')


def reply_post(client, post_id, body):
    return client.post(f'/posts/{post_id}/reply', json={'body': body})


def test_register_validation_and_duplicate(client):
    # missing fields
    rv = register(client, '', '')
    assert rv.status_code == 400

    rv = register(client, 'dave', '')
    assert rv.status_code == 400

    # successful
    rv = register(client, 'dave', 'pw')
    assert rv.status_code == 201
    data = rv.get_json()
    assert 'ui_url' in data

    # duplicate username
    rv = register(client, 'dave', 'pw2')
    assert rv.status_code == 400


def test_login_failures(client):
    # non-existent user
    rv = login(client, 'noone', 'pw')
    assert rv.status_code == 401

    # register then bad password
    register(client, 'erin', 'secret')
    rv = login(client, 'erin', 'wrong')
    assert rv.status_code == 401


def test_register_login_logout_flow(client):
    register(client, 'alice', 'pw')
    rv = login(client, 'alice', 'pw')
    assert rv.status_code == 200
    data = rv.get_json()
    assert data['user']['username'] == 'alice'
    assert 'ui_url' in data

    rv = logout(client)
    assert rv.status_code == 200
    assert 'ui_url' in rv.get_json()


def test_post_validation_and_length(client):
    register(client, 'bob', 'pw')
    login(client, 'bob', 'pw')

    # empty body
    rv = create_post(client, '')
    assert rv.status_code == 400

    # too long
    long_body = 'x' * 281
    rv = create_post(client, long_body)
    assert rv.status_code == 400

    # valid
    rv = create_post(client, 'hello world')
    assert rv.status_code == 201
    assert 'ui_url' in rv.get_json()


def test_feed_ordering_and_author_info(client):
    register(client, 'u1', 'pw')
    login(client, 'u1', 'pw')
    create_post(client, 'first')
    create_post(client, 'second')

    rv = client.get('/posts')
    assert rv.status_code == 200
    data = rv.get_json()
    bodies = [p['post']['body'] for p in data['posts']]
    # newest first
    assert bodies[0] == 'second'
    assert bodies[1] == 'first'

    # author info present
    assert data['posts'][0]['author']['username'] == 'u1'


def test_like_flow_and_duplicate_like(client):
    register(client, 'carol', 'pw')
    login(client, 'carol', 'pw')
    rv = create_post(client, 'likeable')
    post_id = rv.get_json()['post']['id']

    # like
    rv = like_post(client, post_id)
    assert rv.status_code == 200
    assert 'ui_url' in rv.get_json()

    # duplicate like
    rv = like_post(client, post_id)
    assert rv.status_code == 400

    # check likes count in feed
    rv = client.get('/posts')
    feed = rv.get_json()
    assert feed['posts'][0]['likes'] == 1


def test_like_requires_login(client):
    register(client, 'f1', 'pw')
    login(client, 'f1', 'pw')
    rv = create_post(client, 'p1')
    post_id = rv.get_json()['post']['id']
    logout(client)

    rv = like_post(client, post_id)
    assert rv.status_code in (302, 401) or rv.status_code == 401


def test_reply_behaviour_and_limits(client):
    register(client, 'g1', 'pw')
    login(client, 'g1', 'pw')
    rv = create_post(client, 'parent')
    post_id = rv.get_json()['post']['id']

    # empty reply
    rv = reply_post(client, post_id, '')
    assert rv.status_code == 400

    # too long reply
    long_reply = 'y' * 281
    rv = reply_post(client, post_id, long_reply)
    assert rv.status_code == 400

    # valid reply
    rv = reply_post(client, post_id, 'a reply')
    assert rv.status_code == 201
    assert 'ui_url' in rv.get_json()

    # replies appear in feed
    rv = client.get('/posts')
    feed = rv.get_json()
    replies = feed['posts'][0]['replies']
    assert any(r['reply'] == 'a reply' for r in replies)


def test_view_profile_and_posts(client):
    register(client, 'h1', 'pw', bio='hello')
    login(client, 'h1', 'pw')
    create_post(client, 'hp1')
    create_post(client, 'hp2')

    rv = client.get('/users/h1')
    assert rv.status_code == 200
    data = rv.get_json()
    assert data['user']['username'] == 'h1'
    assert len(data['posts']) == 2


def test_register_page_ui(client):
    rv = client.get('/register')
    assert rv.status_code == 200
    data = rv.get_data(as_text=True)
    assert '<form' in data
    assert 'name="username"' in data
    assert 'name="password"' in data


