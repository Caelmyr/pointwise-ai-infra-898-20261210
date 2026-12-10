#!/usr/bin/env python3
"""HTTP-entry verification for the double-sided drill.

Serves the real JSON desk on an ephemeral loopback port for the two replay
libraries and checks:
  * /api/routes exposes the new orientation actions;
  * the contradicted west claim returns HTTP 409 evidence-conflict;
  * the recheck-other snapshot repeats its claim idempotently with HTTP 200.

Writes run/out/http-check.json.
"""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from shadowfolio.httpdesk import server  # noqa: E402
from shadowfolio.workbench import Workbench  # noqa: E402

OUT = ROOT / 'run' / 'out'
OUT.mkdir(parents=True, exist_ok=True)

CLAIM_BODY = json.dumps([{
    'ticket': 'dual-ticket', 'sitting': 'west-class', 'cabinet': 'west',
    'staff': 'mei', 'at': 43,
}]).encode('utf-8')


def post(base, route, body=CLAIM_BODY):
    request = urllib.request.Request(
        base + route, data=body, headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode('utf-8'))


def get(base, route):
    with urllib.request.urlopen(base + route, timeout=5) as response:
        return response.status, json.loads(response.read().decode('utf-8'))


def check_database(db_name, expect_blocked):
    workbench = Workbench(ROOT / 'run' / 'db' / db_name)
    listener = server(workbench, '127.0.0.1', 0)
    thread = threading.Thread(target=listener.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{listener.server_address[1]}'
    try:
        health, _ = get(base, '/healthz')
        _, routes = get(base, '/routes')
        status, payload = post(base, '/api/claim')
        result = {
            'db': db_name, 'health': health,
            'new_routes_present': [r for r in routes if r in {
                '/api/orientation-review', '/api/evidence-conflicts', '/api/sheet-orientation'}],
            'claim_http_status': status,
        }
        if expect_blocked:
            result['error_code'] = payload.get('error')
            result['message_head'] = payload.get('message', '')[:160]
            _, stock = post(base, '/api/stock', json.dumps(['class-stock']).encode())
            result['stock_after_block'] = {'left': stock['left'], 'usage': stock['usage']}
        else:
            result['claim_id'] = payload['claim']['id']
            result['orientation'] = payload['orientation']
            result['drawing_lantern_rim'] = 'move,lantern,rim' in payload['drawing']
            result['drawing_has_no_sleeve'] = 'sleeve' not in payload['drawing']
        return result
    finally:
        listener.shutdown()
        thread.join(2)
        listener.server_close()


def main():
    report = {
        'replay-current': check_database('replay-current.db', True),
        'replay-other': check_database('replay-other.db', False),
    }
    target = OUT / 'http-check.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    current = report['replay-current']
    other = report['replay-other']
    assert current['claim_http_status'] == 409 and current['error_code'] == 'evidence-conflict'
    assert current['stock_after_block']['left'] == 1
    assert other['claim_http_status'] == 200 and other['drawing_lantern_rim']
    assert other['drawing_has_no_sleeve'] and other['orientation']['status'] == 'consistent'
    print(f'[http-check] wrote {target}', file=sys.stderr)


if __name__ == '__main__':
    main()
