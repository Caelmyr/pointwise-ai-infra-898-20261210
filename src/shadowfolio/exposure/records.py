import json

from ..desk import DeskError, choice, encode, flag, key, listing, number, record, unique

MARKS = ('hinge', 'pin', 'notch')


def scope(value):
    record(value, 'lesson', 'cabinet', 'rig', 'take')
    return {field: key(value[field]) for field in ('lesson', 'cabinet', 'rig', 'take')}


def coordinates(value):
    if not isinstance(value, list) or len(value) != 2:
        raise DeskError('point', 'a calibration mark needs two coordinates')
    return [number(coordinate, -100_000, 100_000) for coordinate in value]


def mark(value):
    record(value, 'mark', 'point', 'valid')
    return {
        'mark': choice(value['mark'], MARKS),
        'point': coordinates(value['point']),
        'valid': flag(value['valid']),
    }


def image(value):
    record(value, 'id', 'scope', 'at', 'marks', 'reader', 'active')
    marks = [mark(item) for item in listing(value['marks'], 0, len(MARKS))]
    unique([item['mark'] for item in marks], 'camera mark')
    return {
        'id': key(value['id']),
        'scope': scope(value['scope']),
        'at': number(value['at'], 0, 1_000_000_000),
        'marks': sorted(marks, key=lambda item: item['mark']),
        'reader': key(value['reader']),
        'active': flag(value['active']),
    }


def witness(value):
    record(value, 'id', 'scope', 'at', 'face', 'observer', 'active')
    return {
        'id': key(value['id']),
        'scope': scope(value['scope']),
        'at': number(value['at'], 0, 1_000_000_000),
        'face': choice(value['face'], ('front', 'rear')),
        'observer': key(value['observer']),
        'active': flag(value['active']),
    }


def capture_bundle(value):
    record(value, 'images', 'witnesses')
    images = [image(item) for item in listing(value['images'], 0, 128)]
    witnesses = [witness(item) for item in listing(value['witnesses'], 0, 128)]
    if not images and not witnesses:
        raise DeskError('capture', 'the camera envelope is empty')
    unique([item['id'] for item in images], 'image envelope ID')
    unique([item['id'] for item in witnesses], 'witness envelope ID')
    return images, witnesses


def unpack(lines):
    group = {'images': [], 'witnesses': []}
    for lineno, line in enumerate(lines, 1):
        if lineno > 256:
            raise DeskError('capture', 'camera transfer exceeds 256 records')
        if not isinstance(line, str) or len(line) > 8192:
            raise DeskError('capture', f'invalid camera line {lineno}')
        try:
            row = record(json.loads(line), 'kind', 'record')
        except (json.JSONDecodeError, DeskError) as exc:
            raise DeskError('capture', f'invalid camera line {lineno}') from exc
        kind = row['kind']
        if kind not in ('images', 'witnesses'):
            raise DeskError('capture', f'unknown camera record kind at line {lineno}')
        group[kind].append(row['record'])
    return group


def pack(envelope):
    for kind in ('images', 'witnesses'):
        for row in envelope[kind]:
            yield encode({'kind': kind, 'record': row}) + '\n'


def custody(envelope):
    ordering = []
    for kind, entries in envelope.items():
        source_field = 'reader' if kind == 'images' else 'observer'
        for entry in entries:
            ordering.append({'kind': kind, 'id': entry['id'], 'source': entry[source_field],
                             'at': entry['at'], 'active': entry['active']})
    return sorted(ordering, key=lambda row: (row['at'], row['kind'], row['id']))
