import json
from inspect import signature
from pathlib import Path

from .desk import DeskError, listing, record
from .workbench import ACTIONS


def read_document(filename):
    path = Path(filename)
    if path.stat().st_size > 4_000_000:
        raise DeskError('session', 'an input document can contain up to 4 MB')
    return json.loads(path.read_text(encoding='utf-8'))


def interpret(workbench, envelope):
    record(envelope, 'operations')
    results = {}
    for step in listing(envelope['operations'], 1, 256):
        record(step, 'as', 'op', 'args')
        name = step['as']
        if not isinstance(name, str) or not name or name in results:
            raise DeskError('session', 'step labels must be distinct nonempty strings')
        if not isinstance(step['op'], str):
            raise DeskError('session', 'operation name must be a string')
        args = resolve(step['args'], results, 0)
        if not isinstance(args, list):
            raise DeskError('session', 'operation arguments must be an array')
        if step['op'] in ACTIONS:
            owner, method, _ = ACTIONS[step['op']]
            try:
                signature(getattr(owner, method)).bind(None, *args)
            except TypeError as exc:
                raise DeskError('session', f'arguments for {name}: {exc}') from exc
        results[name] = workbench.run(step['op'], *args)
    return results


def resolve(value, results, depth):
    if depth > 32:
        raise DeskError('session', 'operation values are nested too deeply')
    if isinstance(value, list):
        return [resolve(item, results, depth + 1) for item in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {'from'}:
        path = listing(value['from'], 1, 12)
        if not all(isinstance(segment, str) or type(segment) is int for segment in path):
            raise DeskError('session', 'result paths use field names and array indices')
        try:
            cursor = results
            for segment in path:
                cursor = cursor[segment]
        except (IndexError, KeyError, TypeError) as exc:
            raise DeskError('session', 'operation references an unavailable value') from exc
        return cursor
    return {key: resolve(item, results, depth + 1) for key, item in value.items()}
