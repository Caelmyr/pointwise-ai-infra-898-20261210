import argparse
import json
import sys
from pathlib import Path

from .desk import DeskError, encode
from .httpdesk import server
from .gauge import benchmark, replay_faults
from .session import interpret, read_document
from .workbench import Workbench


def arguments():
    root = argparse.ArgumentParser(description='Run the shadow theatre transparency desk')
    root.add_argument('--db', default='var/shadowfolio.db', help='persistent SQLite file')
    modes = root.add_subparsers(dest='command', required=True)
    demo = modes.add_parser('demo', help='run the standard introductory sitting')
    demo.add_argument('--fixture', default='fixtures/intro.json')
    inputs = modes.add_parser('session', help='run ordered desk actions from a JSON session')
    inputs.add_argument('file')
    online = modes.add_parser('serve', help='start the JSON HTTP desk')
    online.add_argument('--host', default='127.0.0.1')
    online.add_argument('--port', type=int, default=18960)
    bench = modes.add_parser('bench', help='measure the integer ruler on repeat exposures')
    bench.add_argument('--rounds', type=int, default=80)
    modes.add_parser('fault-replay', help='replay partial and collapsed readings')
    return root


def main():
    root = arguments()
    args = root.parse_args()
    try:
        if args.command == 'bench':
            if not 1 <= args.rounds <= 10_000:
                root.error('rounds must be between 1 and 10,000')
            output = benchmark(args.rounds)
        elif args.command == 'fault-replay':
            output = replay_faults()
        else:
            workbench = Workbench(Path(args.db))
            if args.command == 'serve':
                with server(workbench, args.host, args.port) as listener:
                    try:
                        listener.serve_forever()
                    except KeyboardInterrupt:
                        pass
                return 0
            output = interpret(workbench, read_document(args.fixture if args.command == 'demo' else args.file))
        print(encode(output))
        return 0
    except (DeskError, json.JSONDecodeError, OSError) as exc:
        print(encode({'error': getattr(exc, 'code', 'input'), 'message': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
