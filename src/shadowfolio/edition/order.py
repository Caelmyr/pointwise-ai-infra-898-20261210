from ..desk import DeskError, key, number, record, text


def order(value):
    record(value, 'id', 'lesson', 'layout', 'lot', 'operator', 'issued', 'assignments')
    if not isinstance(value['assignments'], dict) or not 1 <= len(value['assignments']) <= 16:
        raise DeskError('assignment', 'expected between one and sixteen sitting assignments')
    return {
        'id': key(value['id']),
        'lesson': key(value['lesson']),
        'layout': key(value['layout']),
        'lot': key(value['lot']),
        'operator': text(value['operator']),
        'issued': number(value['issued'], 0, 1_000_000_000),
        'assignments': {key(sitting): key(sheet) for sitting, sheet in value['assignments'].items()},
    }


def packet(request, lesson, pages, surveys):
    sittings = []
    for entry in lesson['sittings']:
        sitting_id = entry['id']
        sheet_id = request['assignments'][sitting_id]
        page = pages[sheet_id]
        survey = surveys[sitting_id]
        sittings.append({
            'sitting': sitting_id, 'sheet': sheet_id, 'cabinet': entry['scope']['cabinet'],
            'begin': entry['begin'], 'end': entry['end'], 'scope': entry['scope'],
            'survey': survey['id'], 'ruler': survey['ruler'], 'digest': page['digest'],
            'exercises': [layer['exercise'] for layer in page['meta']['exercises']],
        })
    return {'order': request, 'mode': lesson['mode'], 'sittings': sittings,
            'sheet_count': len(set(request['assignments'].values()))}


def choose_sitting(ticket, sitting_id):
    key(sitting_id)
    for sitting in ticket['sittings']:
        if sitting['sitting'] == sitting_id:
            return sitting
    raise DeskError('missing', 'sitting is absent from the print ticket')


def print_queue(ticket):
    sheets = {}
    for sitting in ticket['sittings']:
        sheet = sitting['sheet']
        if sheet not in sheets:
            sheets[sheet] = {'sheet': sheet, 'digest': sitting['digest'], 'destinations': []}
        sheets[sheet]['destinations'].append(sitting['cabinet'])
    return list(sheets.values())


def estimate(press, request):
    lesson = press.calendar.get(request['lesson'])
    used = press.calendar.assign(lesson['id'], request['assignments'])
    pages = press.art.sheets(request['layout'])
    missing = used.difference(pages.keys())
    if missing:
        raise DeskError('assignment', 'missing sheets: ' + ', '.join(sorted(missing)))
    stock = press.book.clear_lot(request['lot'])
    drafts = []
    for sitting in lesson['sittings']:
        name = request['assignments'][sitting['id']]
        page = pages[name]['meta']
        cabinet = sitting['scope']['cabinet']
        press.book.check_fit(stock['id'], cabinet, page['surface'])
        drafts.append({'sitting': sitting['id'], 'cabinet': cabinet, 'sheet': name,
                       'exercise_ids': [item['exercise'] for item in page['exercises']]})
    return {'sheet_count': len(used), 'spare_sheets': stock['left'] - len(used),
            'total_strokes': sum(pages[name]['meta']['strokes'] for name in used), 'sittings': drafts}


def distribution(ticket):
    coverage = {}
    for sitting in ticket['sittings']:
        for exercise in sitting['exercises']:
            coverage.setdefault(exercise, set()).add(sitting['cabinet'])
    return {'ticket': ticket['order']['id'], 'sheets': ticket['sheet_count'],
            'coverage': {exercise: sorted(cabinets) for exercise, cabinets in sorted(coverage.items())}}
