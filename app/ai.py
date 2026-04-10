import json
import base64
import requests
from flask import Blueprint, render_template, request, Response, stream_with_context, abort
from flask_login import login_required
from . import get_db

bp = Blueprint('ai', __name__, url_prefix='/ai')

TEXT_PROMPT = """You are a markdown formatter. The user will give you plain text notes.
Your job is to format them into clean, well-structured markdown.
Rules:
- Do NOT change any content, facts, or wording
- Add appropriate headings, bullet points, bold, code blocks where they make sense
- Keep the language exactly as-is (Slovak, English, mixed — do not translate)
- Output ONLY the formatted markdown, nothing else"""

IMAGE_PROMPT = """You are a markdown transcription assistant.
The user has uploaded a photo of a whiteboard or handwritten notes.
Your job is to transcribe everything visible into clean markdown.
Rules:
- Transcribe ALL text you can see, including headings, bullet points, formulas, diagrams described in text
- For diagrams or graphs you cannot transcribe, write a brief [diagram: description] placeholder
- Keep the original language
- Output ONLY the markdown transcription, nothing else"""

CHAT_PROMPT = """You are a helpful study assistant. The user is working on a markdown note.
You have access to the note content, which will be provided in the message.
Help the user understand, summarize, quiz, or work with the content.
Rules:
- Be concise and helpful
- Format your response in clean markdown
- Keep the language the user uses (Slovak, English, or mixed)
- For flashcards, use Q: / A: format
- For quizzes, number the questions"""


def get_ai_config():
    row = get_db().execute('SELECT * FROM admin WHERE id=1').fetchone()
    if not row or not row['ai_enabled'] or not row['ollama_url']:
        return None
    return {
        'url':            row['ollama_url'].rstrip('/'),
        'model':          row['ollama_model'] or 'qwen2.5:latest',
        'vision_enabled': bool(row['vision_enabled']),
    }


def stream_ollama(ollama_url, model, prompt, images=None):
    """Generator that streams tokens from Ollama and yields SSE messages."""
    payload = {
        'model':  model,
        'prompt': prompt,
        'stream': True,
    }
    if images:
        payload['images'] = images

    try:
        resp = requests.post(
            f'{ollama_url}/api/generate',
            json=payload,
            stream=True,
            timeout=120
        )
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        yield 'data: {"error": "Cannot connect to Ollama. Check the URL in admin settings."}\n\n'
        return
    except Exception as e:
        yield f'data: {{"error": "{str(e)}"}}\n\n'
        return

    total_tokens = 0
    import time
    start = time.time()

    for line in resp.iter_lines():
        if not line:
            continue
        try:
            chunk = json.loads(line)
        except Exception:
            continue

        token = chunk.get('response', '')
        done  = chunk.get('done', False)
        total_tokens += 1
        elapsed = time.time() - start
        tps = round(total_tokens / elapsed, 1) if elapsed > 0 else 0

        payload_out = json.dumps({
            'token':  token,
            'done':   done,
            'tokens': total_tokens,
            'tps':    tps,
        })
        yield f'data: {payload_out}\n\n'

        if done:
            break


@bp.route('/')
@login_required
def ai_page():
    cfg = get_ai_config()
    if not cfg:
        abort(404)
    return render_template('ai.html', vision_enabled=cfg['vision_enabled'])


@bp.route('/format-text', methods=['POST'])
@login_required
def format_text():
    cfg = get_ai_config()
    if not cfg:
        return Response('AI not enabled', status=403)

    text = request.form.get('text', '').strip()
    if not text:
        return Response('No text provided', status=400)

    full_prompt = f"{TEXT_PROMPT}\n\n---\n\n{text}"

    return Response(
        stream_with_context(stream_ollama(cfg['url'], cfg['model'], full_prompt)),
        mimetype='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    )


@bp.route('/chat', methods=['POST'])
@login_required
def chat():
    cfg = get_ai_config()
    if not cfg:
        return Response('AI not enabled', status=403)

    text = request.form.get('text', '').strip()
    if not text:
        return Response('No message provided', status=400)

    full_prompt = f"{CHAT_PROMPT}\n\n---\n\n{text}"

    return Response(
        stream_with_context(stream_ollama(cfg['url'], cfg['model'], full_prompt)),
        mimetype='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    )


@bp.route('/format-image', methods=['POST'])
@login_required
def format_image():
    cfg = get_ai_config()
    if not cfg:
        return Response('AI not enabled', status=403)
    if not cfg['vision_enabled']:
        return Response('Vision not enabled', status=403)

    file = request.files.get('image')
    if not file:
        return Response('No image provided', status=400)

    image_data = base64.b64encode(file.read()).decode('utf-8')

    return Response(
        stream_with_context(stream_ollama(cfg['url'], cfg['model'], IMAGE_PROMPT, images=[image_data])),
        mimetype='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    )