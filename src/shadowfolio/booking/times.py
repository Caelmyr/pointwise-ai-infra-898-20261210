from itertools import combinations

from ..desk import DeskError, choice, key, listing, number, record, unique
from ..exposure import scope


def sitting(value):
    record(value, 'id', 'scope', 'begin', 'end', 'survey')
    begin = number(value['begin'], 0, 1_000_000_000)
    end = number(value['end'], begin + 1, 1_000_000_001)
    return {'id': key(value['id']), 'scope': scope(value['scope']),
            'begin': begin, 'end': end, 'survey': key(value['survey'])}


def programme(value):
    record(value, 'id', 'mode', 'sittings')
    name = key(value['id'])
    sittings = [sitting(raw) for raw in listing(value['sittings'], 1, 16)]
    unique([s['id'] for s in sittings], 'class sitting')
    if any(s['scope']['lesson'] != name for s in sittings):
        raise DeskError('lesson', 'a sitting points to a different lesson')
    mode = choice(value['mode'], ('dedicated', 'rotate'))
    check_motion(sittings, mode)
    return {'id': name, 'mode': mode, 'sittings': sorted(sittings, key=lambda s: (s['begin'], s['id']))}


def overlap(first, second):
    return first['begin'] < second['end'] and second['begin'] < first['end']


def check_motion(sittings, mode):
    for first, second in combinations(sittings, 2):
        if overlap(first, second):
            if first['scope']['cabinet'] == second['scope']['cabinet']:
                raise DeskError('occupied', 'two classes overlap at the same lamp')
            if mode == 'rotate':
                raise DeskError('rotation', 'a circulating transparency cannot serve concurrent classes')


def plan_assignments(program, book):
    expected = {sitting['id'] for sitting in program['sittings']}
    if set(book) != expected:
        raise DeskError('assignment', 'each scheduled sitting needs a sheet assignment')
    distinct = set(book.values())
    if program['mode'] == 'rotate' and len(distinct) != 1:
        raise DeskError('assignment', 'the rotation uses one physical transparency')
    if program['mode'] == 'dedicated' and len(distinct) != len(expected):
        raise DeskError('assignment', 'dedicated sittings each require their own transparency')
    return distinct


def travel_plan(program):
    return [{'sitting': s['id'], 'cabinet': s['scope']['cabinet'], 'pickup': s['begin'],
             'release': s['end']} for s in program['sittings']]


def free_windows(occupancies, after, before, duration):
    cursor = after
    options = []
    for slot in occupancies:
        occupied_start = min(slot['begin'], before)
        if occupied_start >= cursor + duration:
            options.append({'open': cursor, 'close': occupied_start})
        cursor = max(cursor, slot['end'])
        if cursor >= before:
            break
    if cursor + duration <= before:
        options.append({'open': cursor, 'close': before})
    return options


def rotating_openings(calendar, cabinets, after, before, minutes):
    after = number(after, 0, 1_000_000_000)
    before = number(before, after + 1, 1_000_000_001)
    minutes = number(minutes, 1, before - after)
    path = unique([key(cabinet) for cabinet in listing(cabinets, 1, 16)], 'lamp on itinerary')
    cursor = after
    result = []
    for cabinet in path:
        if cursor + minutes > before:
            return None
        windows = free_windows(calendar.cabinet_day(cabinet, cursor, before), cursor, before, minutes)
        if not windows:
            return None
        begin = windows[0]['open']
        cursor = begin + minutes
        result.append({'cabinet': cabinet, 'begin': begin, 'end': cursor})
    return result


def occupancy_minutes(slots, start, end):
    total = 0
    for slot in slots:
        total += max(0, min(end, slot['end']) - max(start, slot['begin']))
    return {'reserved': total, 'unreserved': end - start - total, 'sittings': len(slots)}
