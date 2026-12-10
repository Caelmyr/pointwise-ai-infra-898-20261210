from ..desk import DeskError, choice, key, listing, record, text, unique


def layout(value):
    record(value, 'id', 'title', 'sheets')
    sheets = []
    for raw in listing(value['sheets'], 1, 16):
        record(raw, 'id', 'layers')
        layers = []
        for layer in listing(raw['layers'], 1, 24):
            record(layer, 'exercise', 'direction')
            layers.append({'exercise': key(layer['exercise']),
                           'direction': choice(layer['direction'], ('paper', 'reverse'))})
        unique([layer['exercise'] for layer in layers], 'exercise within sheet')
        sheets.append({'id': key(raw['id']), 'layers': layers})
    unique([sheet['id'] for sheet in sheets], 'layout sheet')
    return {'id': key(value['id']), 'title': text(value['title']), 'sheets': sheets}


def projected(stroke, axis, width, reverse):
    vertices = [[2 * axis - x if reverse else x, y] for x, y in stroke['vertices']]
    if any(not 0 <= x <= width for x, _ in vertices):
        raise DeskError('trace', 'a reversed point falls off the transparency')
    return vertices


def assemble(sheet, load_exercise):
    surface = None
    strokes = []
    materials = []
    for layer in sheet['layers']:
        drawing = load_exercise(layer['exercise'])
        if surface is None:
            surface = drawing['sheet']
        elif drawing['sheet'] != surface:
            raise DeskError('layout', 'all exercises on a sheet must share paper coordinates')
        direction = layer['direction']
        materials.append({'exercise': drawing['id'], 'direction': direction})
        for stroke in drawing['strokes']:
            vertices = projected(stroke, surface['axis'], surface['width'], direction == 'reverse')
            strokes.append({'exercise': drawing['id'], 'stroke': stroke['id'], 'tool': stroke['tool'],
                            'vertices': vertices})
    return {'id': sheet['id'], 'surface': surface, 'materials': materials, 'strokes': strokes}


def extent(program):
    points = [point for stroke in program['strokes'] for point in stroke['vertices']]
    columns, lines = zip(*points)
    return {'left': min(columns), 'top': min(lines), 'right': max(columns), 'bottom': max(lines)}


def summary(program):
    return {'sheet': program['id'], 'surface': program['surface'], 'bounds': extent(program),
            'exercises': program['materials'], 'strokes': len(program['strokes']),
            'vertices': sum(len(stroke['vertices']) for stroke in program['strokes'])}
