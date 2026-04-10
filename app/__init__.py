import os
import datetime
import sqlite3
from flask import Flask, g
from flask_login import LoginManager

login_manager = LoginManager()

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,
    email TEXT UNIQUE NOT NULL COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    totp_secret TEXT,
    totp_enabled INTEGER DEFAULT 0,
    is_approved INTEGER DEFAULT 1,
    is_banned INTEGER DEFAULT 0,
    reset_token TEXT,
    reset_token_expires INTEGER,
    created_at INTEGER DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    created_at INTEGER DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS subject_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    alias TEXT UNIQUE NOT NULL COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    slug TEXT NOT NULL,
    title TEXT,
    content TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'incomplete'
        CHECK(status IN ('incomplete','in-progress','done')),
    class_date TEXT,
    is_public INTEGER NOT NULL DEFAULT 1,
    forked_from INTEGER REFERENCES notes(id) ON DELETE SET NULL,
    created_at INTEGER DEFAULT (strftime('%s','now')),
    updated_at INTEGER DEFAULT (strftime('%s','now')),
    UNIQUE(user_id, subject_id, slug)
);

CREATE TABLE IF NOT EXISTS note_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    tag TEXT NOT NULL COLLATE NOCASE,
    UNIQUE(note_id, tag)
);

CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    title,
    content,
    content='notes',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS notes_fts_ai AFTER INSERT ON notes BEGIN
    INSERT INTO notes_fts(rowid, title, content)
    VALUES (new.id, COALESCE(new.title,''), new.content);
END;

CREATE TRIGGER IF NOT EXISTS notes_fts_ad AFTER DELETE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content)
    VALUES ('delete', old.id, COALESCE(old.title,''), old.content);
END;

CREATE TRIGGER IF NOT EXISTS notes_fts_au AFTER UPDATE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content)
    VALUES ('delete', old.id, COALESCE(old.title,''), old.content);
    INSERT INTO notes_fts(rowid, title, content)
    VALUES (new.id, COALESCE(new.title,''), new.content);
END;

CREATE TABLE IF NOT EXISTS admin (
    id INTEGER PRIMARY KEY CHECK(id=1),
    username TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    private_mode INTEGER DEFAULT 0,
    ai_enabled INTEGER DEFAULT 0,
    ollama_url TEXT DEFAULT '',
    ollama_model TEXT DEFAULT 'qwen2.5:latest',
    vision_enabled INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS pending_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER DEFAULT (strftime('%s','now'))
);
'''


def get_db():
    db = getattr(g, '_db', None)
    if db is None:
        from flask import current_app
        db = g._db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA foreign_keys=ON')
    return db


def init_db(app):
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        # Migrate existing DBs
        cols = [r[1] for r in db.execute('PRAGMA table_info(users)').fetchall()]
        if 'is_approved' not in cols:
            db.execute('ALTER TABLE users ADD COLUMN is_approved INTEGER DEFAULT 1')
        if 'is_banned' not in cols:
            db.execute('ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0')

        notes_cols = [r[1] for r in db.execute('PRAGMA table_info(notes)').fetchall()]
        if 'forked_from' not in notes_cols:
            db.execute('ALTER TABLE notes ADD COLUMN forked_from INTEGER REFERENCES notes(id) ON DELETE SET NULL')

        admin_cols = [r[1] for r in db.execute('PRAGMA table_info(admin)').fetchall()]
        for col, defval in [
            ('private_mode', '0'),
            ('ai_enabled', '0'),
            ('ollama_url', "''"),
            ('ollama_model', "'qwen2.5:latest'"),
            ('vision_enabled', '0'),
        ]:
            if col not in admin_cols:
                db.execute(f'ALTER TABLE admin ADD COLUMN {col} DEFAULT {defval}')
        db.commit()


def create_app():
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-secret-change-me'),
        DATABASE=os.path.join(app.instance_path, 'notes.db'),
    )

    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = ''

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        row = get_db().execute('SELECT * FROM users WHERE id=?', [user_id]).fetchone()
        return User(row) if row else None

    @app.teardown_appcontext
    def close_db(_):
        db = getattr(g, '_db', None)
        if db: db.close()

    init_db(app)

    from .auth     import bp as auth_bp
    from .notes    import bp as notes_bp
    from .subjects import bp as subjects_bp
    from .admin    import bp as admin_bp
    from .ai       import bp as ai_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(notes_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ai_bp)

    @app.template_filter('ts')
    def ts_filter(value):
        try:
            return datetime.datetime.fromtimestamp(int(value)).strftime('%d %b %Y')
        except Exception:
            return ''

    @app.errorhandler(404)
    def not_found(_):
        return (
            '<body style="background:#0e0e0e;color:#555;font-family:monospace;'
            'display:flex;align-items:center;justify-content:center;height:100vh">'
            '<span>404 not found</span></body>',
            404
        )

    return app