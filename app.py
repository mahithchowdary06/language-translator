import os
import requests

from flask import Flask, render_template, request, session, jsonify
from deep_translator import GoogleTranslator

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'change-me-for-production')

LANGUAGES = [
    ('auto', 'Detect Language'),
    ('en', 'English'),
    ('hi', 'Hindi'),
    ('te', 'Telugu'),
    ('es', 'Spanish'),
    ('fr', 'French'),
    ('zh-cn', 'Chinese (Simplified)'),
    ('de', 'German'),
    ('ja', 'Japanese'),
    ('ar', 'Arabic'),
    ('ru', 'Russian'),
    ('pt', 'Portuguese'),
    ('it', 'Italian'),
]

def translate_with_azure(text: str, source: str, target: str) -> str:
    """Translate using Microsoft Translator Text API when credentials are provided."""
    key = os.environ.get('MS_TRANSLATOR_KEY') or os.environ.get('AZURE_TRANSLATOR_KEY')
    region = os.environ.get('MS_TRANSLATOR_REGION') or os.environ.get('AZURE_TRANSLATOR_REGION')
    if not key or not region:
        raise RuntimeError('Azure translator credentials not set')

    endpoint = 'https://api.cognitive.microsofttranslator.com/translate?api-version=3.0'
    params = {'to': target}
    if source and source != 'auto':
        params['from'] = source

    headers = {
        'Ocp-Apim-Subscription-Key': key,
        'Ocp-Apim-Subscription-Region': region,
        'Content-Type': 'application/json'
    }

    body = [{'Text': text}]
    resp = requests.post(endpoint, params=params, headers=headers, json=body, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    try:
        return data[0]['translations'][0]['text']
    except Exception as exc:
        raise RuntimeError('Unexpected Azure response') from exc


def translate_text(text: str, source: str, target: str) -> str:
    key = os.environ.get('MS_TRANSLATOR_KEY') or os.environ.get('AZURE_TRANSLATOR_KEY')
    region = os.environ.get('MS_TRANSLATOR_REGION') or os.environ.get('AZURE_TRANSLATOR_REGION')
    if key and region:
        try:
            return translate_with_azure(text, source, target)
        except Exception:
            pass

    if source == 'auto':
        return GoogleTranslator(source='auto', target=target).translate(text)
    return GoogleTranslator(source=source, target=target).translate(text)


@app.before_request
def ensure_session_lists():
    session.setdefault('history', [])
    session.setdefault('favorites', [])


@app.route('/', methods=['GET'])
def home():
    return render_template(
        'index.html',
        languages=LANGUAGES,
        history=session.get('history', []),
        favorites=session.get('favorites', []),
    )


@app.route('/api/translate', methods=['POST'])
def api_translate():
    payload = request.get_json(silent=True) or {}
    text = payload.get('text', '').strip()
    source = payload.get('source', 'auto')
    target = payload.get('target', 'en')
    if not text:
        return jsonify({'error': 'Please enter text to translate.'}), 400

    try:
        translated = translate_text(text, source, target)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500

    entry = {
        'source_text': text,
        'translated_text': translated,
        'source': source,
        'target': target,
    }
    history = session.get('history', [])
    history.insert(0, entry)
    session['history'] = history[:20]

    return jsonify({'translated_text': translated, 'entry': entry})


@app.route('/api/favorite', methods=['POST'])
def api_favorite():
    payload = request.get_json(silent=True) or {}
    source_text = payload.get('source_text', '')
    translated_text = payload.get('translated_text', '')
    source = payload.get('source', 'auto')
    target = payload.get('target', 'en')
    if not source_text or not translated_text:
        return jsonify({'error': 'Favorite requires both source and translated text.'}), 400

    favorite = {
        'source_text': source_text,
        'translated_text': translated_text,
        'source': source,
        'target': target,
    }
    favorites = session.get('favorites', [])
    if favorite not in favorites:
        favorites.insert(0, favorite)
    session['favorites'] = favorites[:20]
    return jsonify({'favorites': session['favorites']})


if __name__ == '__main__':
    app.run(debug=True)
