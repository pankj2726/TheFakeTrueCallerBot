"""Stateless Telegram number-validation bot; Truecaller delivery is disabled."""
import hmac
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import quote

import phonenumbers
from phonenumbers import geocoder
from flask import Flask, jsonify, request, make_response

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16384

MENU = {'inline_keyboard': [[{'text': 'Lookup', 'callback_data': 'lookup'}, {'text': 'Verify', 'callback_data': 'verify'}], [{'text': 'Help', 'callback_data': 'help'}, {'text': 'Privacy', 'callback_data': 'privacy'}]]}
TEXT = {
    'start': 'Welcome to Phone Intelligence. Validate a phone number or learn about consent-based verification. Use /lookup to begin.',
    'help': 'Send /lookup followed by a number in international format, for example /lookup +1 202 555 0100. Indian national numbers can be entered without +91. Validation does not identify a person. /verify, /about and /privacy provide more information.',
    'lookup': 'Send /lookup followed by a phone number, including its country code (or an Indian national number).',
    'verify': 'Truecaller consent verification is currently unavailable. Number validation is not a Truecaller lookup and does not identify anyone.',
    'about': 'Phone Intelligence validates telephone numbers using numbering-plan metadata. It does not perform reverse lookups.',
    'privacy': 'No application-level history or database is used. Telegram retains messages under its own policies, and Vercel may retain operational request metadata. Avoid sharing sensitive data in chats.'
}


def number_report(raw):
    if not isinstance(raw, str) or len(raw) > 80 or not re.fullmatch(r'[+0-9 ()\-.]+', raw.strip()):
        raise ValueError('invalid number')
    try:
        num = phonenumbers.parse(raw.strip(), 'IN')
    except phonenumbers.NumberParseException as exc:
        raise ValueError('invalid number') from exc
    if num.extension or not phonenumbers.is_valid_number(num):
        raise ValueError('invalid number')
    number = phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
    region = geocoder.country_name_for_number(num, 'en') or 'Not available'
    types = {phonenumbers.PhoneNumberType.MOBILE: 'Mobile', phonenumbers.PhoneNumberType.FIXED_LINE: 'Fixed line', phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: 'Fixed line or mobile', phonenumbers.PhoneNumberType.VOIP: 'VoIP', phonenumbers.PhoneNumberType.TOLL_FREE: 'Toll free', phonenumbers.PhoneNumberType.PREMIUM_RATE: 'Premium rate'}
    kind = types.get(phonenumbers.number_type(num), 'Other or unknown')
    text = (f'PHONE INFORMATION REPORT\n\nNumber: {number}\n\nNUMBER DETAILS\nCountry: {region}\nCountry code: +{num.country_code}\nNumber validity: Valid\nLine type: {kind}\n\nSource: numbering-plan metadata, not identity verification.\nTruecaller profile: Not requested.\nTags: User supplied')
    digits = number[1:]
    buttons = {'inline_keyboard': [[{'text': 'Open WhatsApp', 'url': 'https://wa.me/' + digits}, {'text': 'Open Telegram', 'url': 'https://t.me/+' + digits}], [{'text': 'Verify with Truecaller', 'callback_data': 'verify'}]]}
    text += '\n\nTelegram discovery depends on the person’s privacy settings. Links do not send a message.'
    return text, buttons


def telegram(method, payload):
    token = os.environ.get('TELEGRAM_BOT_TOKEN', '')
    if not token or not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', token):
        raise RuntimeError('Telegram not configured')
    req = urllib.request.Request('https://api.telegram.org/bot' + token + '/' + method, data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=3) as response:
        data = json.load(response)
        if not data.get('ok'):
            raise RuntimeError('Telegram API failure')


def process(update):
    callback = update.get('callback_query')
    if isinstance(callback, dict):
        callback_id = callback.get('id')
        if not isinstance(callback_id, str):
            return
        telegram('answerCallbackQuery', {'callback_query_id': callback_id})
        msg = callback.get('message') or {}
        chat = msg.get('chat') or {}
        chat_id = chat.get('id')
        action = callback.get('data')
        # A verification link must never be delivered to a shared conversation.
        if type(chat_id) is int and action in TEXT:
            telegram('sendMessage', {'chat_id': chat_id, 'text': TEXT[action], 'reply_markup': MENU})
        return
    msg = update.get('message')
    if not isinstance(msg, dict):
        return
    chat = msg.get('chat') or {}
    chat_id, text = chat.get('id'), msg.get('text')
    if type(chat_id) is not int or not isinstance(text, str) or len(text) > 4096:
        return
    parts = text.strip().split(maxsplit=1)
    if not parts:
        return
    command = parts[0].split('@', 1)[0].lower()
    if command == '/lookup' and len(parts) > 1:
        try:
            result, keyboard = number_report(parts[1])
        except ValueError:
            result, keyboard = 'Invalid number. Enter a valid international number or an Indian national number.', MENU
    elif command.startswith('/') and command[1:] in TEXT:
        result, keyboard = TEXT[command[1:]], MENU
    else:
        result, keyboard = 'Use /lookup followed by a phone number, or /help for instructions.', MENU
    telegram('sendMessage', {'chat_id': chat_id, 'text': result, 'reply_markup': keyboard})


@app.after_request
def security_headers(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@app.get('/')
def home():
    return '<!doctype html><meta name="viewport" content="width=device-width"><title>Phone Intelligence</title><h1>Phone Intelligence</h1><p>Stateless phone-number validation via Telegram. Truecaller verification is not currently available.</p>'


@app.get('/api/health')
def health():
    return jsonify(status='ok')


@app.get('/verify')
def verify():
    return make_response('<!doctype html><meta name="viewport" content="width=device-width"><title>Verification unavailable</title><h1>Verification unavailable</h1><p>Truecaller consent verification is not enabled. No profile data is collected.</p>', 503)


@app.post('/api/truecaller/callback')
def callback():
    return jsonify(error='Verification unavailable'), 503


@app.post('/api/webhook')
def webhook():
    secret = os.environ.get('TELEGRAM_WEBHOOK_SECRET', '')
    supplied = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
    if not secret or not hmac.compare_digest(secret.encode(), supplied.encode()):
        return jsonify(error='Unauthorized'), 401
    if not request.is_json:
        return jsonify(error='Invalid request'), 400
    try:
        update = request.get_json(silent=True)
        if not isinstance(update, dict):
            return jsonify(error='Invalid request'), 400
        process(update)
    except (OSError, RuntimeError, ValueError, TypeError):
        return jsonify(error='Service unavailable'), 503
    return jsonify(ok=True)
