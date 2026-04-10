import io
import re
import time
import datetime
from flask import (Blueprint, render_template, request, redirect,
                   url_for, abort, send_file, jsonify)
from flask_login import login_required, current_user
from . import get_db

def _ai_enabled():
    try:
        row = get_db().execute('SELECT ai_enabled FROM admin WHERE id=1').fetchone()
        return bool(row['ai_enabled']) if row else False
    except Exception:
        return False


bp = Blueprint('notes', __name__)


def today_slug():
    return datetime.date.today().strftime('%d%m%Y')


# ── Tag filter helpers ───────────────────────────────────────────

def parse_tag_syntax(q):
    include_tags = []
    exclude_tags = []
    clean = q
    m = re.search(r't\(([^)]*)\)', q)
    if m:
        clean = (q[:m.start()] + q[m.end():]).strip()
        for part in m.group(1).split():
            part = part.strip().lower()
            if part.startswith('-'):
                t = part[1:]
                if t: exclude_tags.append(t)
            elif part:
                include_tags.append(part)
    return clean, include_tags, exclude_tags


def apply_tag_filters(db, note_ids, include_tags, exclude_tags):
    if not note_ids:
        return note_ids
    if include_tags:
        for tag in include_tags:
            rows = db.execute(
                'SELECT note_id FROM note_tags WHERE tag=? AND note_id IN ({})'.format(
                    ','.join('?' * len(note_ids))),
                [tag] + list(note_ids)
            ).fetchall()
            note_ids = {r['note_id'] for r in rows}
            if not note_ids:
                return set()
    if exclude_tags:
        for tag in exclude_tags:
            rows = db.execute(
                'SELECT note_id FROM note_tags WHERE tag=? AND note_id IN ({})'.format(
                    ','.join('?' * len(note_ids))),
                [tag] + list(note_ids)
            ).fetchall()
            note_ids = note_ids - {r['note_id'] for r in rows}
    return note_ids


def get_all_tags(db):
    return [r['tag'] for r in db.execute(
        'SELECT DISTINCT tag FROM note_tags ORDER BY tag'
    ).fetchall()]


# ── Browse ───────────────────────────────────────────────────────

@bp.route('/')
def index():
    return redirect(url_for('notes.browse_viewer'))


@bp.route('/v')
def browse_viewer():
    db = get_db()
    subject_filter = request.args.get('subject', '').strip()
    user_filter    = request.args.get('user', '').strip()
    status_filter  = request.args.get('status', '').strip()
    include_tags   = [t.strip().lower() for t in request.args.getlist('itag') if t.strip()]
    exclude_tags   = [t.strip().lower() for t in request.args.getlist('xtag') if t.strip()]

    q = (
        'SELECT n.id, n.slug, n.title, n.status, n.class_date, n.updated_at, '
        'u.username, s.slug AS subject_slug, s.name AS subject_name '
        'FROM notes n JOIN users u ON n.user_id=u.id '
        'LEFT JOIN subjects s ON n.subject_id=s.id WHERE n.is_public=1'
    )
    params = []
    if subject_filter: q += ' AND s.slug=?'; params.append(subject_filter)
    if user_filter:    q += ' AND u.username=?'; params.append(user_filter)
    if status_filter:  q += ' AND n.status=?'; params.append(status_filter)
    q += ' ORDER BY n.updated_at DESC'
    notes = db.execute(q, params).fetchall()

    if include_tags or exclude_tags:
        note_ids = apply_tag_filters(db, {n['id'] for n in notes}, include_tags, exclude_tags)
        notes = [n for n in notes if n['id'] in note_ids]

    subjects = db.execute('SELECT * FROM subjects ORDER BY name').fetchall()
    users    = db.execute(
        'SELECT DISTINCT u.username FROM users u '
        'JOIN notes n ON u.id=n.user_id WHERE n.is_public=1 ORDER BY u.username'
    ).fetchall()
    all_tags = get_all_tags(db)

    return render_template('notes/browse.html',
        notes=notes, subjects=subjects, users=users, all_tags=all_tags,
        subject_filter=subject_filter, user_filter=user_filter,
        status_filter=status_filter,
        include_tags=include_tags, exclude_tags=exclude_tags, mode='viewer')


@bp.route('/e')
@login_required
def browse_editor():
    db = get_db()
    subject_filter = request.args.get('subject', '').strip()
    status_filter  = request.args.get('status', '').strip()
    include_tags   = [t.strip().lower() for t in request.args.getlist('itag') if t.strip()]
    exclude_tags   = [t.strip().lower() for t in request.args.getlist('xtag') if t.strip()]

    q = (
        'SELECT n.id, n.slug, n.title, n.status, n.class_date, n.updated_at, '
        's.slug AS subject_slug, s.name AS subject_name '
        'FROM notes n LEFT JOIN subjects s ON n.subject_id=s.id WHERE n.user_id=?'
    )
    params = [current_user.id]
    if subject_filter: q += ' AND s.slug=?'; params.append(subject_filter)
    if status_filter:  q += ' AND n.status=?'; params.append(status_filter)
    q += ' ORDER BY n.updated_at DESC'
    notes = db.execute(q, params).fetchall()

    if include_tags or exclude_tags:
        note_ids = apply_tag_filters(db, {n['id'] for n in notes}, include_tags, exclude_tags)
        notes = [n for n in notes if n['id'] in note_ids]

    subjects = db.execute('SELECT * FROM subjects ORDER BY name').fetchall()
    all_tags = get_all_tags(db)

    return render_template('notes/browse.html',
        notes=notes, subjects=subjects, users=[], all_tags=all_tags,
        subject_filter=subject_filter, user_filter=None,
        status_filter=status_filter,
        include_tags=include_tags, exclude_tags=exclude_tags, mode='editor')


# ── View ─────────────────────────────────────────────────────────

@bp.route('/v/<subject_slug>/<note_slug>')
def view_short(subject_slug, note_slug):
    db = get_db()
    subject = db.execute('SELECT * FROM subjects WHERE slug=?', [subject_slug]).fetchone()
    if not subject:
        abort(404)
    matches = db.execute(
        'SELECT n.*, u.username FROM notes n JOIN users u ON n.user_id=u.id '
        'WHERE n.subject_id=? AND n.slug=? AND n.is_public=1',
        [subject['id'], note_slug]
    ).fetchall()
    if not matches:
        abort(404)
    if len(matches) == 1:
        return redirect(url_for('notes.view_note',
            username=matches[0]['username'],
            subject_slug=subject_slug,
            note_slug=note_slug))
    return render_template('notes/disambig.html',
        matches=matches, subject_slug=subject_slug, note_slug=note_slug)


@bp.route('/v/<username>/<subject_slug>/<note_slug>')
def view_note(username, subject_slug, note_slug):
    db = get_db()
    row = db.execute(
        'SELECT n.*, u.username, s.slug AS subject_slug, s.name AS subject_name '
        'FROM notes n JOIN users u ON n.user_id=u.id '
        'LEFT JOIN subjects s ON n.subject_id=s.id '
        'WHERE u.username=? AND s.slug=? AND n.slug=? AND n.is_public=1',
        [username, subject_slug, note_slug]
    ).fetchone()
    if not row:
        abort(404)
    tags = [r['tag'] for r in db.execute(
        'SELECT tag FROM note_tags WHERE note_id=? ORDER BY tag', [row['id']]
    ).fetchall()]
    similar = []
    if row['status'] in ('incomplete', 'in-progress') and row['subject_id']:
        similar = db.execute(
            'SELECT n.slug, n.title, u.username, s.slug AS subject_slug '
            'FROM notes n JOIN users u ON n.user_id=u.id '
            'LEFT JOIN subjects s ON n.subject_id=s.id '
            'WHERE n.subject_id=? AND n.status=? AND n.id!=? AND n.is_public=1 '
            'ORDER BY n.updated_at DESC LIMIT 5',
            [row['subject_id'], 'done', row['id']]
        ).fetchall()
    return render_template('notes/view.html', note=row, tags=tags, similar=similar)


# ── Editor ───────────────────────────────────────────────────────

@bp.route('/e/new')
@login_required
def new_note():
    subjects = get_db().execute('SELECT * FROM subjects ORDER BY name').fetchall()
    return render_template('notes/editor.html',
        note=None, subjects=subjects, tags=[], default_slug=today_slug(),
        fork_parent=None, ai_enabled=_ai_enabled())


@bp.route('/e/<subject_slug>/<note_slug>')
@login_required
def edit_note(subject_slug, note_slug):
    db = get_db()
    row = db.execute(
        'SELECT n.*, s.slug AS subject_slug FROM notes n '
        'LEFT JOIN subjects s ON n.subject_id=s.id '
        'WHERE n.user_id=? AND s.slug=? AND n.slug=?',
        [current_user.id, subject_slug, note_slug]
    ).fetchone()
    if not row:
        abort(404)
    tags = [r['tag'] for r in db.execute(
        'SELECT tag FROM note_tags WHERE note_id=? ORDER BY tag', [row['id']]
    ).fetchall()]
    subjects = db.execute('SELECT * FROM subjects ORDER BY name').fetchall()

    # Fetch fork parent info if exists
    fork_parent = None
    if row['forked_from']:
        fp = db.execute(
            'SELECT n.slug, n.title, u.username, s.slug AS subject_slug '
            'FROM notes n JOIN users u ON n.user_id=u.id '
            'LEFT JOIN subjects s ON n.subject_id=s.id '
            'WHERE n.id=?', [row['forked_from']]
        ).fetchone()
        fork_parent = dict(fp) if fp else None

    return render_template('notes/editor.html',
        note=row, subjects=subjects, tags=tags,
        default_slug=today_slug(), fork_parent=fork_parent,
        ai_enabled=_ai_enabled())


# ── Save API ─────────────────────────────────────────────────────

@bp.route('/api/notes/save', methods=['POST'])
@login_required
def save_note():
    data      = request.get_json(silent=True) or {}
    note_id   = data.get('id')
    subj_slug = (data.get('subject_slug') or '').strip()
    slug      = (data.get('slug') or '').strip() or today_slug()
    title     = (data.get('title') or '').strip() or None
    content   = data.get('content', '')
    status    = data.get('status', 'incomplete')
    classdate = data.get('class_date') or None
    is_public = int(data.get('is_public', 1))
    tags      = [t.strip().lower() for t in data.get('tags', []) if t.strip()]
    now       = int(time.time())

    if status not in ('incomplete', 'in-progress', 'done'):
        status = 'incomplete'
    if not subj_slug:
        return jsonify(error='subject_required'), 400

    db = get_db()
    s = db.execute('SELECT id FROM subjects WHERE slug=?', [subj_slug]).fetchone()
    if not s:
        return jsonify(error='subject_not_found'), 400
    subject_id = s['id']

    if note_id:
        existing = db.execute('SELECT user_id FROM notes WHERE id=?', [note_id]).fetchone()
        if not existing or existing['user_id'] != current_user.id:
            return jsonify(error='forbidden'), 403
        db.execute(
            'UPDATE notes SET subject_id=?, slug=?, title=?, content=?, status=?, '
            'class_date=?, is_public=?, updated_at=? WHERE id=?',
            [subject_id, slug, title, content, status, classdate, is_public, now, note_id]
        )
    else:
        cur = db.execute(
            'INSERT INTO notes (user_id, subject_id, slug, title, content, status, '
            'class_date, is_public, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)',
            [current_user.id, subject_id, slug, title, content, status,
             classdate, is_public, now, now]
        )
        note_id = cur.lastrowid

    db.execute('DELETE FROM note_tags WHERE note_id=?', [note_id])
    for tag in tags:
        db.execute('INSERT OR IGNORE INTO note_tags (note_id, tag) VALUES (?,?)', [note_id, tag])
    db.commit()

    return jsonify(ok=True, id=note_id, slug=slug, subject_slug=subj_slug)


# ── Delete API ───────────────────────────────────────────────────

@bp.route('/api/notes/delete/<int:note_id>', methods=['DELETE'])
@login_required
def delete_note(note_id):
    db = get_db()
    row = db.execute('SELECT user_id FROM notes WHERE id=?', [note_id]).fetchone()
    if not row or row['user_id'] != current_user.id:
        return jsonify(error='forbidden'), 403
    db.execute('DELETE FROM notes WHERE id=?', [note_id])
    db.commit()
    return jsonify(ok=True)


# ── Fork API ─────────────────────────────────────────────────────

@bp.route('/api/notes/fork/<int:note_id>', methods=['POST'])
@login_required
def fork_note(note_id):
    db = get_db()
    row = db.execute(
        'SELECT n.*, s.slug AS subject_slug FROM notes n '
        'LEFT JOIN subjects s ON n.subject_id=s.id WHERE n.id=? AND n.is_public=1',
        [note_id]
    ).fetchone()
    if not row:
        return jsonify(error='not_found'), 404

    now  = int(time.time())
    slug = (row['slug'] or today_slug()) + '-fork'

    # Ensure unique slug for this user+subject combo
    existing = db.execute(
        'SELECT id FROM notes WHERE user_id=? AND subject_id=? AND slug=?',
        [current_user.id, row['subject_id'], slug]
    ).fetchone()
    if existing:
        slug = slug + '-' + str(now)[-4:]

    cur = db.execute(
        'INSERT INTO notes (user_id, subject_id, slug, title, content, status, '
        'class_date, is_public, forked_from, created_at, updated_at) '
        'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
        [current_user.id, row['subject_id'],
         slug,
         (row['title'] or row['slug']) + ' (fork)',
         row['content'],
         'incomplete',
         row['class_date'],
         1,
         note_id,
         now, now]
    )
    new_id = cur.lastrowid

    # Copy tags
    tags = db.execute('SELECT tag FROM note_tags WHERE note_id=?', [note_id]).fetchall()
    for t in tags:
        db.execute('INSERT OR IGNORE INTO note_tags (note_id, tag) VALUES (?,?)',
                   [new_id, t['tag']])
    db.commit()

    return jsonify(ok=True, id=new_id, slug=slug, subject_slug=row['subject_slug'])


# ── Note search API (for inline linking) ─────────────────────────

@bp.route('/api/notes/search')
@login_required
def search_notes_api():
    q  = request.args.get('q', '').strip()
    if not q or len(q) < 2:
        return jsonify(results=[])

    db = get_db()
    rows = db.execute(
        'SELECT n.id, n.slug, n.title, s.slug AS subject_slug '
        'FROM notes_fts '
        'JOIN notes n ON notes_fts.rowid=n.id '
        'LEFT JOIN subjects s ON n.subject_id=s.id '
        'WHERE notes_fts MATCH ? AND n.is_public=1 '
        'ORDER BY rank LIMIT 5',
        [q.replace('"', '') + '*']
    ).fetchall()

    return jsonify(results=[{
        'id':          r['id'],
        'title':       r['title'] or r['slug'],
        'slug':        r['slug'],
        'subject_slug': r['subject_slug'],
    } for r in rows])


# ── Search page ───────────────────────────────────────────────────

@bp.route('/search')
def search():
    db = get_db()
    q              = request.args.get('q', '').strip()
    subject_filter = request.args.get('subject', '').strip()
    status_filter  = request.args.get('status', '').strip()
    include_tags   = [t.strip().lower() for t in request.args.getlist('itag') if t.strip()]
    exclude_tags   = [t.strip().lower() for t in request.args.getlist('xtag') if t.strip()]

    results = []
    clean_q, syn_include, syn_exclude = parse_tag_syntax(q)
    all_include = list(set(include_tags + syn_include))
    all_exclude = list(set(exclude_tags + syn_exclude))

    if clean_q or all_include or subject_filter or status_filter:
        params = []
        if clean_q:
            fts_q = (
                'SELECT n.id, n.slug, n.title, n.status, n.class_date, u.username, '
                's.slug AS subject_slug, '
                "snippet(notes_fts, 1, '<mark>', '</mark>', '…', 24) AS snip "
                'FROM notes_fts '
                'JOIN notes n ON notes_fts.rowid=n.id '
                'JOIN users u ON n.user_id=u.id '
                'LEFT JOIN subjects s ON n.subject_id=s.id '
                'WHERE notes_fts MATCH ? AND n.is_public=1'
            )
            fts_params = [clean_q.replace('"', '') + '*']
            if subject_filter: fts_q += ' AND s.slug=?'; fts_params.append(subject_filter)
            if status_filter:  fts_q += ' AND n.status=?'; fts_params.append(status_filter)
            fts_q += ' ORDER BY rank LIMIT 50'
            rows = db.execute(fts_q, fts_params).fetchall()
        else:
            base_q = (
                'SELECT n.id, n.slug, n.title, n.status, n.class_date, u.username, '
                's.slug AS subject_slug '
                'FROM notes n JOIN users u ON n.user_id=u.id '
                'LEFT JOIN subjects s ON n.subject_id=s.id WHERE n.is_public=1'
            )
            if subject_filter: base_q += ' AND s.slug=?'; params.append(subject_filter)
            if status_filter:  base_q += ' AND n.status=?'; params.append(status_filter)
            base_q += ' ORDER BY n.updated_at DESC LIMIT 50'
            rows = db.execute(base_q, params).fetchall()
            rows = [dict(r) for r in rows]
            for r in rows: r['snip'] = ''

        if all_include or all_exclude:
            note_ids = apply_tag_filters(db, {r['id'] for r in rows}, all_include, all_exclude)
            rows = [r for r in rows if r['id'] in note_ids]

        results = rows

    subjects = db.execute('SELECT * FROM subjects ORDER BY name').fetchall()
    all_tags = get_all_tags(db)

    return render_template('search.html',
        q=q, results=results, subjects=subjects, all_tags=all_tags,
        subject_filter=subject_filter, status_filter=status_filter,
        include_tags=include_tags, exclude_tags=exclude_tags)


# ── Export ───────────────────────────────────────────────────────

@bp.route('/v/<username>/<subject_slug>/<note_slug>/export/<fmt>')
def export_note(username, subject_slug, note_slug, fmt):
    db = get_db()
    row = db.execute(
        'SELECT n.*, u.username, s.name AS subject_name '
        'FROM notes n JOIN users u ON n.user_id=u.id '
        'LEFT JOIN subjects s ON n.subject_id=s.id '
        'WHERE u.username=? AND s.slug=? AND n.slug=? AND n.is_public=1',
        [username, subject_slug, note_slug]
    ).fetchone()
    if not row:
        abort(404)

    display_title = row['title'] or row['slug']
    safe_name = re.sub(r'[^\w-]', '_', display_title)[:60]

    if fmt == 'md':
        buf = io.BytesIO(row['content'].encode('utf-8'))
        return send_file(buf, mimetype='text/markdown',
                         as_attachment=True, download_name=f'{safe_name}.md')

    if fmt == 'docx':
        from docx import Document
        from docx.shared import Pt, RGBColor
        import re as _re

        doc = Document()
        doc.add_heading(display_title, 0)

        def parse_inline(para, text):
            # Handle bold+italic, bold, italic, inline code, ==highlight==
            pattern = _re.compile(
                r'(\*\*\*(.+?)\*\*\*)'
                r'|(\*\*(.+?)\*\*)'
                r'|(\*(.+?)\*)'
                r'|(`(.+?)`)'
                r'|(==(.+?)==)'
            )
            last = 0
            for m in pattern.finditer(text):
                if m.start() > last:
                    para.add_run(text[last:m.start()])
                if m.group(1):  # bold+italic
                    r = para.add_run(m.group(2)); r.bold = True; r.italic = True
                elif m.group(3):  # bold
                    r = para.add_run(m.group(4)); r.bold = True
                elif m.group(5):  # italic
                    r = para.add_run(m.group(6)); r.italic = True
                elif m.group(7):  # code
                    r = para.add_run(m.group(8))
                    r.font.name = 'Courier New'; r.font.size = Pt(9)
                elif m.group(9):  # highlight
                    r = para.add_run(m.group(10))
                    r.font.highlight_color = 7  # yellow highlight
                last = m.end()
            if last < len(text):
                para.add_run(text[last:])

        lines = row['content'].split('\n')
        i = 0
        while i < len(lines):
            line = lines[i]

            # Code block
            if line.startswith('```'):
                code_lines = []
                i += 1
                while i < len(lines) and not lines[i].startswith('```'):
                    code_lines.append(lines[i])
                    i += 1
                p = doc.add_paragraph()
                run = p.add_run('\n'.join(code_lines))
                run.font.name = 'Courier New'
                run.font.size = Pt(9)
                i += 1
                continue

            # Headings
            if line.startswith('######'): doc.add_heading(line[6:].strip(), 6); i += 1; continue
            if line.startswith('#####'):  doc.add_heading(line[5:].strip(), 5); i += 1; continue
            if line.startswith('####'):   doc.add_heading(line[4:].strip(), 4); i += 1; continue
            if line.startswith('###'):    doc.add_heading(line[3:].strip(), 3); i += 1; continue
            if line.startswith('##'):     doc.add_heading(line[2:].strip(), 2); i += 1; continue
            if line.startswith('#'):      doc.add_heading(line[1:].strip(), 1); i += 1; continue

            # Horizontal rule
            if _re.match(r'^[-*_]{3,}$', line.strip()):
                doc.add_paragraph('─' * 40); i += 1; continue

            # Blockquote
            if line.startswith('>'):
                p = doc.add_paragraph(style='Quote')
                parse_inline(p, line[1:].strip())
                i += 1; continue

            # Unordered list
            ul_m = _re.match(r'^(\s*)([-*+])\s+(.*)', line)
            if ul_m:
                p = doc.add_paragraph(style='List Bullet')
                parse_inline(p, ul_m.group(3))
                i += 1; continue

            # Ordered list
            ol_m = _re.match(r'^(\s*)\d+\.\s+(.*)', line)
            if ol_m:
                p = doc.add_paragraph(style='List Number')
                parse_inline(p, ol_m.group(2))
                i += 1; continue

            # Empty line
            if not line.strip():
                doc.add_paragraph()
                i += 1; continue

            # Normal paragraph
            p = doc.add_paragraph()
            parse_inline(p, line)
            i += 1

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return send_file(buf,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            as_attachment=True, download_name=f'{safe_name}.docx')

    if fmt == 'pdf':
        import markdown as md_lib
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                        Preformatted, HRFlowable)
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.lib import colors

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf, pagesize=A4,
            leftMargin=20*mm, rightMargin=20*mm,
            topMargin=20*mm, bottomMargin=20*mm
        )
        styles = getSampleStyleSheet()

        # Custom styles
        base_style = ParagraphStyle('base', parent=styles['Normal'],
            fontName='Helvetica', fontSize=10, leading=16,
            textColor=colors.HexColor('#1a1a1a'))
        h1_style = ParagraphStyle('h1', parent=styles['Heading1'],
            fontName='Helvetica-Bold', fontSize=18, leading=24, spaceAfter=10)
        h2_style = ParagraphStyle('h2', parent=styles['Heading2'],
            fontName='Helvetica-Bold', fontSize=14, leading=20, spaceAfter=8)
        h3_style = ParagraphStyle('h3', parent=styles['Heading3'],
            fontName='Helvetica-Bold', fontSize=12, leading=18, spaceAfter=6)
        code_style = ParagraphStyle('code', parent=styles['Code'],
            fontName='Courier', fontSize=9, leading=14,
            backColor=colors.HexColor('#f4f4f4'),
            leftIndent=10, rightIndent=10)
        quote_style = ParagraphStyle('quote', parent=base_style,
            leftIndent=20, textColor=colors.HexColor('#555555'),
            borderPad=5)

        def md_inline_to_rl(text):
            # Convert inline markdown to ReportLab XML
            text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            text = re.sub(r'\*\*\*(.+?)\*\*\*', r'<b><i>\1</i></b>', text)
            text = re.sub(r'\*\*(.+?)\*\*',     r'<b>\1</b>', text)
            text = re.sub(r'\*(.+?)\*',          r'<i>\1</i>', text)
            text = re.sub(r'`(.+?)`',
                r'<font name="Courier" size="9">\1</font>', text)
            text = re.sub(r'==(.+?)==',
                r'<font backColor="#ffff00">\1</font>', text)
            text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',
                r'<link href="\2"><u>\1</u></link>', text)
            return text

        story = [Paragraph(display_title, h1_style), Spacer(1, 6)]
        lines = row['content'].split('\n')
        i = 0
        while i < len(lines):
            line = lines[i]

            if line.startswith('```'):
                code_lines = []
                i += 1
                while i < len(lines) and not lines[i].startswith('```'):
                    code_lines.append(lines[i])
                    i += 1
                story.append(Preformatted('\n'.join(code_lines), code_style))
                story.append(Spacer(1, 6))
                i += 1; continue

            if line.startswith('# '):
                story.append(Paragraph(md_inline_to_rl(line[2:].strip()), h1_style)); i += 1; continue
            if line.startswith('## '):
                story.append(Paragraph(md_inline_to_rl(line[3:].strip()), h2_style)); i += 1; continue
            if line.startswith('### '):
                story.append(Paragraph(md_inline_to_rl(line[4:].strip()), h3_style)); i += 1; continue
            if re.match(r'^[-*_]{3,}$', line.strip()):
                story.append(HRFlowable(width='100%', thickness=0.5,
                    color=colors.HexColor('#cccccc'), spaceAfter=8))
                i += 1; continue
            if line.startswith('>'):
                story.append(Paragraph(md_inline_to_rl(line[1:].strip()), quote_style))
                i += 1; continue
            ul_m = re.match(r'^\s*[-*+]\s+(.*)', line)
            if ul_m:
                story.append(Paragraph('• ' + md_inline_to_rl(ul_m.group(1)), base_style))
                i += 1; continue
            ol_m = re.match(r'^\s*(\d+)\.\s+(.*)', line)
            if ol_m:
                story.append(Paragraph(ol_m.group(1) + '. ' + md_inline_to_rl(ol_m.group(2)), base_style))
                i += 1; continue
            if not line.strip():
                story.append(Spacer(1, 8)); i += 1; continue

            story.append(Paragraph(md_inline_to_rl(line), base_style))
            i += 1

        doc.build(story)
        buf.seek(0)
        return send_file(buf, mimetype='application/pdf',
                         as_attachment=True, download_name=f'{safe_name}.pdf')

    abort(400)