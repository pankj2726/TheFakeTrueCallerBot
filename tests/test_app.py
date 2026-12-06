import importlib
import pytest
import app as module

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('TELEGRAM_WEBHOOK_SECRET', 'test-secret')
    module.app.config.update(TESTING=True)
    return module.app.test_client()

def test_routes(client):
    assert client.get('/').status_code == 200
    assert client.get('/api/health').json == {'status': 'ok'}
    assert client.get('/verify').status_code == 503
    assert client.post('/api/truecaller/callback', json={}).status_code == 503
    assert client.get('/api/health').headers['Cache-Control'] == 'no-store'

def test_authentication(client, monkeypatch):
    assert client.post('/api/webhook', json={}).status_code == 401
    assert client.post('/api/webhook', headers={'X-Telegram-Bot-Api-Secret-Token': 'wrong'}, json={}).status_code == 401
    monkeypatch.delenv('TELEGRAM_WEBHOOK_SECRET')
    assert client.post('/api/webhook', json={}).status_code == 401

def test_commands_and_callback(client, monkeypatch):
    calls = []
    monkeypatch.setattr(module, 'telegram', lambda method, data: calls.append((method, data)))
    headers = {'X-Telegram-Bot-Api-Secret-Token': 'test-secret'}
    for cmd in ['/start', '/help', '/lookup', '/verify', '/about', '/privacy']:
        assert client.post('/api/webhook', headers=headers, json={'message': {'chat': {'id': 123}, 'text': cmd}}).status_code == 200
    assert len(calls) == 6
    assert 'Welcome' in calls[0][1]['text']
    assert 'international' in calls[1][1]['text']
    assert client.post('/api/webhook', headers=headers, json={'callback_query': {'id': 'q', 'data': 'help', 'message': {'chat': {'id': 123}}}}).status_code == 200
    assert calls[-2][0] == 'answerCallbackQuery'

def test_number_report():
    report, buttons = module.number_report('+1 202-555-0100')
    assert '+12025550100' in report and 'Valid' in report
    assert buttons['inline_keyboard'][0][0]['url'] == 'https://wa.me/12025550100'
    assert buttons['inline_keyboard'][0][1]['url'] == 'https://t.me/+12025550100'
    report, _ = module.number_report('9876543210')
    assert '+919876543210' in report and 'India' in report
    for value in ['hello', '+123', '+1 202 555 0100 ext 12', '9' * 100]:
        with pytest.raises(ValueError): module.number_report(value)

def test_bad_requests_and_failure(client, monkeypatch):
    h = {'X-Telegram-Bot-Api-Secret-Token': 'test-secret'}
    assert client.post('/api/webhook', headers=h, data='bad', content_type='application/json').status_code == 400
    assert client.post('/api/webhook', headers=h, data='x' * 17000, content_type='application/json').status_code == 413
    def fail(*a): raise OSError('sensitive information')
    monkeypatch.setattr(module, 'telegram', fail)
    r = client.post('/api/webhook', headers=h, json={'message': {'chat': {'id': 123}, 'text': '/start'}})
    assert r.status_code == 503 and b'sensitive' not in r.data

def test_stateless(client, monkeypatch):
    calls = []
    monkeypatch.setattr(module, 'telegram', lambda method, data: calls.append(data))
    h = {'X-Telegram-Bot-Api-Secret-Token': 'test-secret'}
    client.post('/api/webhook', headers=h, json={'message': {'chat': {'id': 123}, 'text': '/lookup +1 202 555 0100'}})
    assert '+12025550100' in calls[0]['text']
    assert module.app.test_client().get('/api/health').json == {'status': 'ok'}
