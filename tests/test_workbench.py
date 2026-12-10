import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from desk_case import DeskCase
from shadowfolio.desk import DeskError
from shadowfolio.httpdesk import server
from shadowfolio.session import interpret


class TestWorkbench(DeskCase):
    def test_session_references_resolve_before_committing_operation(self):
        with self.assertRaisesRegex(DeskError, 'unavailable value'):
            interpret(self.desk, {'operations': [{'as': 'broken', 'op': 'receipt', 'args': [{'from': ['unwritten']}]}]})
        original = self.load('intro')
        self.assertEqual(original['returned']['claim'], original['picked']['claim']['id'])

    def test_http_exposes_business_routes_and_reports_domain_errors(self):
        with server(self.desk, '127.0.0.1', 0) as listener:
            thread = threading.Thread(target=listener.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            thread.start()
            origin = 'http://127.0.0.1:' + str(listener.server_address[1])
            try:
                with urlopen(origin + '/healthz', timeout=2) as response:
                    self.assertTrue(json.load(response)['ok'])
                with urlopen(origin + '/routes', timeout=2) as response:
                    self.assertIn('/api/claim', json.load(response))
                with self.assertRaises(HTTPError) as failure:
                    urlopen(Request(origin + '/api/stock', data=b'["unfiled"]'), timeout=2)
                self.assertEqual(failure.exception.code, 404)
                with failure.exception as response:
                    self.assertEqual(json.load(response)['error'], 'missing')
            finally:
                listener.shutdown()
                thread.join(2)

    def test_session_labels_are_unique_before_second_write(self):
        card = self.step('lesson', 'stock')
        operations = [{'as': 'supplies', 'op': 'receive', 'args': [card]},
                      {'as': 'supplies', 'op': 'receive', 'args': [dict(card, id='unexpected')]}]
        with self.assertRaisesRegex(DeskError, 'distinct'):
            interpret(self.desk, {'operations': operations})
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 2)
        with self.assertRaisesRegex(DeskError, 'not received'):
            self.desk.run('stock', 'unexpected')
