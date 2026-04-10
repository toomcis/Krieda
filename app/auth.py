import time
import secrets
import bcrypt
import pyotp
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from . import get_db
from .models import User

bp = Blueprint('auth', __name__)


def _private_mode():
    row = get_db().execute('SELECT private_mode FROM admin WHERE id=1').fetchone()
    return bool(row['private_mode']) if row else False


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('notes.browse_viewer'))
    if request.method == 'POST':
        identity = request.form.get('identity', '').strip()
        password = request.form.get('password', '').encode()
        remember = bool(request.form.get('remember'))
        row = get_db().execute(
            'SELECT * FROM users WHERE username=? OR email=?', [identity, identity]
        ).fetchone()
        if not row or not bcrypt.checkpw(password, row['password_hash'].encode()):
            flash('Invalid username or password.')
            return render_template('auth/login.html')
        user = User(row)
        if user.is_banned:
            flash('This account has been banned.')
            return render_template('auth/login.html')
        if not user.is_approved:
            flash('Your account is pending approval.')
            return render_template('auth/login.html')
        if user.totp_enabled:
            session['_2fa_uid'] = user.id
            session['_2fa_remember'] = remember
            return redirect(url_for('auth.verify_2fa'))
        login_user(user, remember=remember)
        return redirect(session.pop('_next', None) or url_for('notes.browse_viewer'))
    return render_template('auth/login.html')


@bp.route('/login/2fa', methods=['GET', 'POST'])
def verify_2fa():
    uid = session.get('_2fa_uid')
    if not uid:
        return redirect(url_for('auth.login'))
    row = get_db().execute('SELECT * FROM users WHERE id=?', [uid]).fetchone()
    if not row:
        return redirect(url_for('auth.login'))
    if request.method == 'POST':
        code = request.form.get('code', '').strip()
        if not pyotp.TOTP(row['totp_secret']).verify(code, valid_window=1):
            flash('Invalid code.')
            return render_template('auth/2fa_verify.html')
        user = User(row)
        remember = session.pop('_2fa_remember', False)
        session.pop('_2fa_uid', None)
        login_user(user, remember=remember)
        return redirect(session.pop('_next', None) or url_for('notes.browse_viewer'))
    return render_template('auth/2fa_verify.html')


@bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('notes.browse_viewer'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')
        errors = []
        if len(username) < 3:
            errors.append('Username must be at least 3 characters.')
        if '@' not in email:
            errors.append('Valid email required.')
        if len(password) < 8:
            errors.append('Password must be at least 8 characters.')
        if password != confirm:
            errors.append('Passwords do not match.')
        if errors:
            for e in errors:
                flash(e)
            return render_template('auth/register.html', username=username, email=email)
        db = get_db()
        if db.execute(
            'SELECT id FROM users WHERE username=? OR email=?', [username, email]
        ).fetchone():
            flash('Username or email already taken.')
            return render_template('auth/register.html', username=username, email=email)

        private = _private_mode()
        is_approved = 0 if private else 1

        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        cur = db.execute(
            'INSERT INTO users (username, email, password_hash, is_approved) VALUES (?,?,?,?)',
            [username, email, pw_hash, is_approved]
        )
        user_id = cur.lastrowid

        if private:
            db.execute('INSERT INTO pending_users (user_id) VALUES (?)', [user_id])

        db.commit()

        if private:
            flash('Account created. You will be able to sign in once an admin approves your account.')
        else:
            flash('Account created. You can now sign in.')
        return redirect(url_for('auth.login'))
    return render_template('auth/register.html', username='', email='')


@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))


@bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    sent = False
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        db = get_db()
        row = db.execute('SELECT id FROM users WHERE email=?', [email]).fetchone()
        if row:
            token = secrets.token_urlsafe(40)
            expires = int(time.time()) + 3600
            db.execute(
                'UPDATE users SET reset_token=?, reset_token_expires=? WHERE id=?',
                [token, expires, row['id']]
            )
            db.commit()
            reset_url = url_for('auth.reset_password', token=token, _external=True)
            flash(f'Reset link (dev): {reset_url}')
        else:
            flash('If that email exists, a reset link has been sent.')
        sent = True
    return render_template('auth/forgot.html', sent=sent)


@bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    db = get_db()
    row = db.execute(
        'SELECT * FROM users WHERE reset_token=? AND reset_token_expires>?',
        [token, int(time.time())]
    ).fetchone()
    if not row:
        flash('This reset link is invalid or expired.')
        return redirect(url_for('auth.login'))
    if request.method == 'POST':
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')
        if len(password) < 8:
            flash('Password must be at least 8 characters.')
            return render_template('auth/reset_password.html', token=token)
        if password != confirm:
            flash('Passwords do not match.')
            return render_template('auth/reset_password.html', token=token)
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        db.execute(
            'UPDATE users SET password_hash=?, reset_token=NULL, reset_token_expires=NULL WHERE id=?',
            [pw_hash, row['id']]
        )
        db.commit()
        flash('Password updated. You can now sign in.')
        return redirect(url_for('auth.login'))
    return render_template('auth/reset_password.html', token=token)


@bp.route('/settings/2fa', methods=['GET', 'POST'])
@login_required
def setup_2fa():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'enable':
            secret = request.form.get('secret', '')
            code = request.form.get('code', '').strip()
            if not pyotp.TOTP(secret).verify(code, valid_window=1):
                flash('Invalid code. Try again.')
                qr = pyotp.TOTP(secret).provisioning_uri(
                    current_user.email, issuer_name='m.toomcis.eu'
                )
                return render_template('auth/2fa_setup.html', secret=secret, qr_url=qr)
            db.execute(
                'UPDATE users SET totp_secret=?, totp_enabled=1 WHERE id=?',
                [secret, current_user.id]
            )
            db.commit()
            flash('Two-factor authentication enabled.')
            return redirect(url_for('notes.browse_editor'))
        elif action == 'disable':
            db.execute(
                'UPDATE users SET totp_secret=NULL, totp_enabled=0 WHERE id=?',
                [current_user.id]
            )
            db.commit()
            flash('Two-factor authentication disabled.')
            return redirect(url_for('notes.browse_editor'))
    secret = pyotp.random_base32()
    qr = pyotp.TOTP(secret).provisioning_uri(
        current_user.email, issuer_name='m.toomcis.eu'
    )
    return render_template('auth/2fa_setup.html', secret=secret, qr_url=qr)