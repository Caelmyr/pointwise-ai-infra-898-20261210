import inspect
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .desk import DeskError, encode
from .workbench import ACTIONS


class WorkbenchHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = urlsplit(self.path).path
        if route == '/healthz':
            self.reply(200, {'service': 'shadowfolio', 'ok': True})
        elif route == '/routes':
            self.reply(200, sorted('/api/' + item for item in ACTIONS))
        else:
            self.reply(404, {'error': 'route'})

    def do_POST(self):
        route = urlsplit(self.path).path
        name = route.removeprefix('/api/')
        if not route.startswith('/api/') or name not in ACTIONS:
            self.reply(404, {'error': 'route'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1_000_000:
                raise DeskError('body', 'expected a JSON body up to 1 MB')
            args = json.loads(self.rfile.read(length))
            if not isinstance(args, list):
                raise DeskError('body', 'body must be the JSON list of arguments')
            owner, method, _ = ACTIONS[name]
            try:
                inspect.signature(getattr(owner, method)).bind(None, *args)
            except TypeError as exc:
                raise DeskError('arguments', str(exc)) from exc
            output = self.server.workbench.run(name, *args)
        except DeskError as exc:
            status = 404 if exc.code == 'missing' else 409 if exc.code in {
                'conflict', 'claimed', 'in-use', 'evidence-conflict'} else 422
            self.reply(status, {'error': exc.code, 'message': str(exc)})
        except (ValueError, UnicodeError) as exc:
            self.reply(400, {'error': 'json', 'message': str(exc)})
        else:
            self.reply(200, output)

    def reply(self, status, value):
        raw = encode(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def server(workbench, host, port):
    listener = ThreadingHTTPServer((host, port), WorkbenchHandler)
    listener.workbench = workbench
    return listener
