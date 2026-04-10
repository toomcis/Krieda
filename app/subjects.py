import re
from flask import Blueprint, redirect, url_for, abort
from . import get_db

bp = Blueprint('subjects', __name__)


@bp.route('/<alias>')
def alias_redirect(alias):
    db = get_db()
    row = db.execute('SELECT slug FROM subjects WHERE slug=?', [alias]).fetchone()
    if row:
        return redirect(url_for('notes.browse_viewer', subject=alias))
    row = db.execute(
        'SELECT s.slug FROM subject_aliases sa JOIN subjects s ON sa.subject_id=s.id WHERE sa.alias=?',
        [alias]
    ).fetchone()
    if row:
        return redirect(url_for('notes.browse_viewer', subject=row['slug']))
    abort(404)


def valid_subject_slug(slug):
    return bool(re.match(r'^[a-z0-9]{1,5}$', slug))