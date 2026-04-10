import bcrypt
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from . import get_db
from .subjects import valid_subject_slug

bp = Blueprint('admin', __name__, url_prefix='/admin')


def _admin_ok():
    return session.get('_admin', False)


def _require_admin():
    if not _admin_ok():
        return redirect(url_for('admin.login'))


def get_ai_settings():
    db = get_db()
    row = db.execute('SELECT * FROM admin WHERE id=1').fetchone()
    if not row:
        return {'ai_enabled': False, 'ollama_url': '', 'ollama_model': 'qwen2.5:latest', 'vision_enabled': False}
    return {
        'ai_enabled':     bool(row['ai_enabled']),
        'ollama_url':     row['ollama_url'] or '',
        'ollama_model':   row['ollama_model'] or 'qwen2.5:latest',
        'vision_enabled': bool(row['vision_enabled']),
    }


@bp.route('/')
def index():
    return redirect(url_for('admin.dashboard'))


@bp.route('/setup', methods=['GET', 'POST'])
def setup():
    db = get_db()
    if db.execute('SELECT id FROM admin WHERE id=1').fetchone():
        return redirect(url_for('admin.login'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if not username or len(password) < 8:
            flash('Username required, password must be 8+ characters.')
            return render_template('admin/setup.html')
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        db.execute(
            'INSERT INTO admin (id, username, password_hash, private_mode, '
            'ai_enabled, ollama_url, ollama_model, vision_enabled) '
            'VALUES (1,?,?,0,0,\'\',\'qwen2.5:latest\',0)',
            [username, pw_hash]
        )
        db.commit()
        flash('Admin account created.')
        return redirect(url_for('admin.login'))
    return render_template('admin/setup.html')


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if _admin_ok():
        return redirect(url_for('admin.dashboard'))
    db = get_db()
    if not db.execute('SELECT id FROM admin WHERE id=1').fetchone():
        return redirect(url_for('admin.setup'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').encode()
        row = db.execute('SELECT * FROM admin WHERE id=1').fetchone()
        if row and row['username'] == username and bcrypt.checkpw(password, row['password_hash'].encode()):
            session['_admin'] = True
            return redirect(url_for('admin.dashboard'))
        flash('Invalid credentials.')
    return render_template('admin/login.html')


@bp.route('/logout')
def logout():
    session.pop('_admin', None)
    return redirect(url_for('admin.login'))


@bp.route('/dashboard')
def dashboard():
    r = _require_admin()
    if r: return r
    db = get_db()

    # Notes search/filter
    q              = request.args.get('q', '').strip()
    subject_filter = request.args.get('subject', '').strip()
    status_filter  = request.args.get('status', '').strip()
    user_filter    = request.args.get('user', '').strip()

    notes_query = (
        'SELECT n.id, n.slug, n.title, n.status, n.class_date, n.updated_at, n.is_public, '
        'u.username, s.slug AS subject_slug, s.name AS subject_name '
        'FROM notes n JOIN users u ON n.user_id=u.id '
        'LEFT JOIN subjects s ON n.subject_id=s.id WHERE 1=1'
    )
    params = []
    if subject_filter:
        notes_query += ' AND s.slug=?'; params.append(subject_filter)
    if status_filter:
        notes_query += ' AND n.status=?'; params.append(status_filter)
    if user_filter:
        notes_query += ' AND u.username=?'; params.append(user_filter)
    if q:
        notes_query += ' AND (n.title LIKE ? OR n.slug LIKE ?)'; params += [f'%{q}%', f'%{q}%']
    notes_query += ' ORDER BY n.updated_at DESC LIMIT 50'
    notes = db.execute(notes_query, params).fetchall()

    subjects = db.execute(
        'SELECT s.id, s.slug, s.name, GROUP_CONCAT(sa.alias, \', \') AS aliases '
        'FROM subjects s LEFT JOIN subject_aliases sa ON s.id=sa.subject_id '
        'GROUP BY s.id ORDER BY s.name'
    ).fetchall()
    pending = db.execute(
        'SELECT u.id, u.username, u.email, u.created_at '
        'FROM pending_users pu JOIN users u ON pu.user_id=u.id '
        'ORDER BY pu.created_at DESC'
    ).fetchall()
    users = db.execute(
        'SELECT id, username, email, is_approved, is_banned, created_at '
        'FROM users ORDER BY created_at DESC'
    ).fetchall()
    admin = db.execute('SELECT * FROM admin WHERE id=1').fetchone()
    private_mode = bool(admin['private_mode']) if admin else False
    ai = get_ai_settings()

    all_tags = [r['tag'] for r in db.execute(
        'SELECT DISTINCT tag FROM note_tags ORDER BY tag'
    ).fetchall()]
    all_users = db.execute('SELECT username FROM users ORDER BY username').fetchall()

    return render_template('admin/dashboard.html',
        notes=notes, subjects=subjects, pending=pending, users=users,
        private_mode=private_mode, ai=ai,
        q=q, subject_filter=subject_filter, status_filter=status_filter,
        user_filter=user_filter, all_tags=all_tags, all_users=all_users)


# ── Private mode ─────────────────────────────────────────────────

@bp.route('/private-mode', methods=['POST'])
def toggle_private_mode():
    r = _require_admin()
    if r: return r
    db = get_db()
    row = db.execute('SELECT private_mode FROM admin WHERE id=1').fetchone()
    new_val = 0 if (row and row['private_mode']) else 1
    db.execute('UPDATE admin SET private_mode=? WHERE id=1', [new_val])
    db.commit()
    flash(f'Private mode {"enabled" if new_val else "disabled"}.')
    return redirect(url_for('admin.dashboard'))


# ── AI settings ───────────────────────────────────────────────────

@bp.route('/ai-settings', methods=['POST'])
def save_ai_settings():
    r = _require_admin()
    if r: return r
    db = get_db()
    ai_enabled     = 1 if request.form.get('ai_enabled') else 0
    ollama_url     = request.form.get('ollama_url', '').strip().rstrip('/')
    ollama_model   = request.form.get('ollama_model', 'qwen2.5:latest').strip()
    vision_enabled = 1 if request.form.get('vision_enabled') else 0
    db.execute(
        'UPDATE admin SET ai_enabled=?, ollama_url=?, ollama_model=?, vision_enabled=? WHERE id=1',
        [ai_enabled, ollama_url, ollama_model, vision_enabled]
    )
    db.commit()
    flash('AI settings saved.')
    return redirect(url_for('admin.dashboard'))


# ── User management ───────────────────────────────────────────────

@bp.route('/users/<int:user_id>/approve', methods=['POST'])
def approve_user(user_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('UPDATE users SET is_approved=1 WHERE id=?', [user_id])
    db.execute('DELETE FROM pending_users WHERE user_id=?', [user_id])
    db.commit()
    flash('User approved.')
    return redirect(url_for('admin.dashboard'))


@bp.route('/users/<int:user_id>/ban', methods=['POST'])
def ban_user(user_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('UPDATE users SET is_banned=1, is_approved=0 WHERE id=?', [user_id])
    db.execute('DELETE FROM pending_users WHERE user_id=?', [user_id])
    db.commit()
    flash('User banned.')
    return redirect(url_for('admin.dashboard'))


@bp.route('/users/<int:user_id>/unban', methods=['POST'])
def unban_user(user_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('UPDATE users SET is_banned=0, is_approved=1 WHERE id=?', [user_id])
    db.commit()
    flash('User unbanned.')
    return redirect(url_for('admin.dashboard'))


# ── Note management ───────────────────────────────────────────────

@bp.route('/notes/<int:note_id>/delete', methods=['POST'])
def delete_note(note_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('DELETE FROM notes WHERE id=?', [note_id])
    db.commit()
    flash('Note deleted.')
    return redirect(request.referrer or url_for('admin.dashboard'))


# ── Subjects ──────────────────────────────────────────────────────

@bp.route('/subjects/add', methods=['POST'])
def add_subject():
    r = _require_admin()
    if r: return r
    slug    = request.form.get('slug', '').strip().lower()
    name    = request.form.get('name', '').strip()
    aliases = request.form.get('aliases', '').strip()
    if not valid_subject_slug(slug):
        flash('Slug must be 1-5 lowercase alphanumeric characters.')
        return redirect(url_for('admin.dashboard'))
    if not name:
        flash('Name is required.')
        return redirect(url_for('admin.dashboard'))
    db = get_db()
    if db.execute('SELECT id FROM subjects WHERE slug=?', [slug]).fetchone():
        flash(f'Slug "{slug}" already exists.')
        return redirect(url_for('admin.dashboard'))
    cur = db.execute('INSERT INTO subjects (slug, name) VALUES (?,?)', [slug, name])
    _save_aliases(db, cur.lastrowid, aliases)
    db.commit()
    flash(f'Subject "{name}" added.')
    return redirect(url_for('admin.dashboard'))


@bp.route('/subjects/<int:subject_id>/aliases', methods=['POST'])
def update_aliases(subject_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('DELETE FROM subject_aliases WHERE subject_id=?', [subject_id])
    _save_aliases(db, subject_id, request.form.get('aliases', ''))
    db.commit()
    flash('Aliases updated.')
    return redirect(url_for('admin.dashboard'))


@bp.route('/subjects/<int:subject_id>/delete', methods=['POST'])
def delete_subject(subject_id):
    r = _require_admin()
    if r: return r
    db = get_db()
    db.execute('DELETE FROM subjects WHERE id=?', [subject_id])
    db.commit()
    flash('Subject deleted.')
    return redirect(url_for('admin.dashboard'))


def _save_aliases(db, subject_id, raw):
    for alias in [a.strip().lower() for a in raw.split(',') if a.strip()]:
        try:
            db.execute(
                'INSERT INTO subject_aliases (subject_id, alias) VALUES (?,?)',
                [subject_id, alias]
            )
        except Exception:
            pass