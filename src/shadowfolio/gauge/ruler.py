import time
import tracemalloc
from dataclasses import dataclass, replace
from itertools import combinations

from ..desk import DeskError, key, number, record
from ..exposure import MARKS


PAIRS = tuple((left, right) for left, right in combinations(MARKS, 2))
PAIR_NAMES = tuple(f'{left}-{right}' for left, right in PAIRS)


@dataclass(frozen=True)
class Ruler:
    id: str
    rig: str
    revision: int
    squares: dict
    tolerance: int
    minimum: int

    @classmethod
    def load(cls, entry):
        record(entry, 'id', 'rig', 'revision', 'squares', 'tolerance', 'minimum')
        raw_squares = record(entry['squares'], *PAIR_NAMES)
        squares = {pair: number(raw_squares[pair], 1, 80_000_000_000) for pair in PAIR_NAMES}
        if not spans_plane(squares.values()):
            raise DeskError('ruler', 'reference distances cannot enclose a triangle')
        return cls(
            id=key(entry['id']), rig=key(entry['rig']),
            revision=number(entry['revision'], 1, 10_000),
            squares=squares,
            tolerance=number(entry['tolerance'], 0, 1_000_000),
            minimum=number(entry['minimum'], 1, 32),
        )


def distance_sq(left, right):
    return (left[0] - right[0]) ** 2 + (left[1] - right[1]) ** 2


def spans_plane(squares):
    a, b, c = squares
    return 2 * (a * b + b * c + c * a) > a * a + b * b + c * c


def reading(image, ruler):
    if not image['active']:
        return {'image': image['id'], 'state': 'withdrawn'}
    points = {item['mark']: item['point'] for item in image['marks'] if item['valid']}
    if len(points) != len(MARKS):
        return {'image': image['id'], 'state': 'partial'}
    distances = {name: distance_sq(points[left], points[right]) for name, (left, right) in zip(PAIR_NAMES, PAIRS)}
    if not spans_plane(distances.values()):
        return {'image': image['id'], 'state': 'collapsed', 'squares': distances}
    errors = {name: abs(observed - ruler.squares[name]) for name, observed in distances.items()}
    worst = max(errors.values())
    return {
        'image': image['id'],
        'state': 'clear' if worst <= ruler.tolerance else 'outside-ruler',
        'squares': distances,
        'errors': errors,
        'worst': worst,
    }


def measure(images, ruler):
    if any(image['scope']['rig'] != ruler.rig for image in images):
        raise DeskError('ruler', 'images do not belong to this ruler')
    readings = sorted((reading(image, ruler) for image in images), key=lambda item: item['image'])
    clear = [row for row in readings if row['state'] == 'clear']
    blocked = any(row['state'] in ('collapsed', 'outside-ruler') for row in readings)
    error = max((row['worst'] for row in readings if 'worst' in row), default=None)
    return {
        'state': 'hold' if blocked or len(clear) < ruler.minimum else 'clear',
        'usable': len(clear),
        'required': ruler.minimum,
        'peak_error': error,
        'readings': readings,
    }


def intervals(report):
    named = {}
    for pair in PAIR_NAMES:
        accepted = [row['squares'][pair] for row in report['readings'] if row['state'] == 'clear']
        named[pair] = {'min': min(accepted, default=None), 'max': max(accepted, default=None)}
    return named


def compare(first, second):
    if first['scope'] != second['scope']:
        raise DeskError('survey', 'repeat measurements must refer to the same exposure')
    if first['ruler'] != second['ruler']:
        raise DeskError('survey', 'repeat measurements must use the same ruler')
    first_items = {item['image']: item for item in first['readings']}
    second_items = {item['image']: item for item in second['readings']}
    return {'before': first['id'], 'after': second['id'], 'same_input': first['exposure_digest'] == second['exposure_digest'],
            'added': sorted(second_items.keys() - first_items.keys()),
            'removed': sorted(first_items.keys() - second_items.keys()),
            'before_intervals': intervals(first), 'after_intervals': intervals(second),
            'clear_count_change': second['usable'] - first['usable']}


def specimen(serial, reflection=False, invalid=False):
    dx = 90000 - serial
    dy = -88000 + serial
    xn = -3 if reflection else 3
    points = ((dx, dy), (dx, dy + 4), (dx + xn, dy))
    return {
        'id': f'camera-{serial}', 'scope': {'lesson': 'lesson', 'cabinet': 'east', 'rig': 'rig', 'take': 't-one'},
        'at': serial, 'active': True, 'reader': 'camera',
        'marks': [{'mark': mark, 'point': list(point), 'valid': not (invalid and mark == 'notch')}
                  for mark, point in zip(MARKS, points)],
    }


def reference():
    return Ruler.load({'id': 'ruler', 'rig': 'rig', 'revision': 1,
                       'squares': {'hinge-pin': 16, 'hinge-notch': 9, 'pin-notch': 25}, 'tolerance': 0, 'minimum': 1})


def benchmark(rounds):
    samples = []
    frames = [specimen(i, reflection=i % 2 == 1) for i in range(47)]
    ruler = reference()
    tracemalloc.start()
    try:
        start = time.perf_counter()
        for _ in range(rounds):
            mark = time.perf_counter_ns()
            report = measure(frames, ruler)
            if report['usable'] != len(frames):
                raise RuntimeError('benchmark lost calibration frames')
            samples.append(time.perf_counter_ns() - mark)
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    samples.sort()
    return {'frames_per_second': round(rounds * len(frames) / elapsed, 2),
            'p95_ms': round(samples[(95 * rounds + 99) // 100 - 1] / 1_000_000, 5),
            'peak_bytes': peak, 'frames': rounds * len(frames), 'surveys': rounds,
            'frames_per_survey': len(frames), 'peak_error': report['peak_error']}


def replay_faults():
    ruler = reference()
    partial = measure([specimen(0, invalid=True)], ruler)
    wrong_marks = specimen(1)
    wrong_marks['marks'][2]['point'] = wrong_marks['marks'][0]['point'][:]
    collapsed = measure([wrong_marks], ruler)
    distinct = measure([specimen(2), specimen(3, reflection=True)], replace(ruler, minimum=2))
    return {'partial': partial, 'collapsed': collapsed, 'distance_only_repeat': distinct}
