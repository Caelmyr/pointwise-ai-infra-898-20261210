from ..desk import DeskError, choice, key, listing, number, record, text, unique


def exercise(data):
    record(data, 'id', 'title', 'sheet', 'strokes')
    sheet = record(data['sheet'], 'width', 'height', 'axis')
    width = number(sheet['width'], 8, 512)
    height = number(sheet['height'], 8, 512)
    axis = number(sheet['axis'], 1, width - 1)
    strokes = [stroke(raw, width, height) for raw in listing(data['strokes'], 1, 64)]
    unique([item['id'] for item in strokes], 'stroke label')
    return {
        'id': key(data['id']),
        'title': text(data['title']),
        'sheet': {'width': width, 'height': height, 'axis': axis},
        'strokes': strokes,
    }


def stroke(data, width, height):
    record(data, 'id', 'tool', 'vertices')
    vertices = []
    for point in listing(data['vertices'], 2, 256):
        if not isinstance(point, list) or len(point) != 2:
            raise DeskError('point', 'each trace vertex needs column and row')
        vertices.append([number(point[0], 0, width), number(point[1], 0, height)])
    if all(vertex == vertices[0] for vertex in vertices[1:]):
        raise DeskError('stroke', 'trace stroke has no motion')
    return {'id': key(data['id']), 'tool': choice(data['tool'], ('trace', 'guide')), 'vertices': vertices}


def cabinet(data):
    record(data, 'id', 'label', 'bed', 'face')
    bed = record(data['bed'], 'width', 'height')
    return {
        'id': key(data['id']),
        'label': text(data['label']),
        'face': choice(data['face'], ('front', 'rear')),
        'bed': {name: number(bed[name], 8, 512) for name in ('width', 'height')},
    }


def stock_card(data):
    record(data, 'id', 'kind', 'width', 'height', 'sheets')
    return {
        'id': key(data['id']),
        'kind': choice(data['kind'], ('clear', 'frosted')),
        'width': number(data['width'], 8, 512),
        'height': number(data['height'], 8, 512),
        'sheets': number(data['sheets'], 1, 10_000),
    }


def requirements(raw):
    record(raw, 'cabinets', 'width', 'height', 'sheets')
    cabinets = [key(lamp) for lamp in listing(raw['cabinets'], 1, 16)]
    return {
        'cabinets': unique(cabinets, 'target cabinet'),
        'width': number(raw['width'], 8, 512),
        'height': number(raw['height'], 8, 512),
        'sheets': number(raw['sheets'], 1, 64),
    }


def available_clear(book, input_spec):
    spec = requirements(input_spec)
    lamps = [book.lamp(cabinet) for cabinet in spec['cabinets']]
    for lamp in lamps:
        if spec['width'] > lamp['bed']['width'] or spec['height'] > lamp['bed']['height']:
            raise DeskError('fit', f"sheet is too large for {lamp['id']}")
    candidates = []
    for card in book.cards():
        if card['kind'] != 'clear' or card['left'] < spec['sheets']:
            continue
        if card['width'] < spec['width'] or card['height'] < spec['height']:
            continue
        excess = card['width'] * card['height'] - spec['width'] * spec['height']
        candidates.append({'lot': card['id'], 'surplus_area': excess, 'left': card['left']})
    candidates.sort(key=lambda candidate: (candidate['surplus_area'], -candidate['left'], candidate['lot']))
    return {'required': spec, 'lots': candidates}
