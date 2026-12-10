import csv
import io
import json
from itertools import islice

from ..desk import DeskError, fingerprint, keep, key, number, required
from ..folio import CabinetBook
from .composition import assemble, layout, summary


SCHEMA = ('CREATE TABLE IF NOT EXISTS layouts(id TEXT PRIMARY KEY, body TEXT NOT NULL)',)
HEADER = ('action', 'group', 'stroke', 'tool', 'x', 'y')


def print_stream(program):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(HEADER)
    for stroke in program['strokes']:
        for index, (x, y) in enumerate(stroke['vertices']):
            writer.writerow(('move' if index == 0 else 'draw', stroke['exercise'], stroke['stroke'], stroke['tool'], x, y))
        writer.writerow(('lift', stroke['exercise'], stroke['stroke'], stroke['tool'], '', ''))
    return buffer.getvalue()


def spool_sheet(program):
    metadata = summary(program)
    instructions = print_stream(program)
    if sum(1 for _ in segments(instructions)) != metadata['strokes']:
        raise DeskError('plot', 'print stream changed the number of strokes')
    return {'meta': metadata, 'instructions': instructions,
            'digest': fingerprint({'meta': metadata, 'instructions': instructions})}


class DrawingDesk:
    def __init__(self, db):
        self.db = db
        self.book = CabinetBook(db)

    def mount(self, raw):
        request = layout(raw)
        pages = [spool_sheet(assemble(sheet, self.book.sheet)) for sheet in request['sheets']]
        final = {'id': request['id'], 'title': request['title'], 'sheets': pages}
        return keep(self.db, 'layouts', final, 'print layout')

    def get(self, name):
        row = required(self.db.execute('SELECT body FROM layouts WHERE id=?', (key(name),)), 'layout is unknown')
        return json.loads(row['body'])

    def sheets(self, name):
        return {page['meta']['sheet']: page for page in self.get(name)['sheets']}

    def page(self, name, sheet):
        page = self.sheets(name).get(key(sheet))
        if page is None:
            raise DeskError('missing', 'the sheet was not in this layout')
        return page

    def proof(self, name):
        draft = self.get(name)
        return {'id': draft['id'], 'title': draft['title'], 'sheets': [sheet['meta'] for sheet in draft['sheets']],
                'moves': sum(sheet['meta']['vertices'] + sheet['meta']['strokes'] for sheet in draft['sheets'])}

    def preview(self, layout_id, sheet_id, offset, size):
        page = self.page(layout_id, sheet_id)
        return {'sheet': sheet_id, 'digest': page['digest'], **page_strokes(page['instructions'], offset, size)}

    def controller_budget(self, name, sheet_id):
        page = self.page(name, sheet_id)
        return {'sheet': sheet_id, 'digest': page['digest'], 'tools': tool_budget(page['instructions'])}

    def sheet_orientation_proof(self, name, sheet_id):
        """Prove from the real controller stream which strokes survive a flip.

        The check parses the exact CSV that ``claim`` hands to the lamp and
        compares each stroke's undirected pen edges with their reflection about
        the sheet's flip axis.  A mirror-invariant sheet (for example the
        symmetric lantern) contains no action that an orientation contradiction
        could change; an asymmetric cuff stroke is reported as affected.
        """
        page = self.page(name, sheet_id)
        axis = page['meta']['surface']['axis']
        strokes = []
        affected = []
        for stroke in segments(page['instructions']):
            invariant = stroke_mirror_invariant(stroke['path'], axis)
            item = {
                'exercise': stroke['exercise'], 'stroke': stroke['stroke'],
                'tool': stroke['tool'], 'points': stroke['path'],
                'mirror_invariant': invariant,
                'mirrored_points': reflected_path(stroke['path'], axis),
            }
            strokes.append(item)
            if not invariant:
                affected.append({'exercise': stroke['exercise'], 'stroke': stroke['stroke'],
                                 'tool': stroke['tool']})
        return {'layout': name, 'sheet': sheet_id, 'digest': page['digest'], 'axis': axis,
                'strokes': strokes, 'all_mirror_invariant': not affected,
                'affected_actions': affected}


def segments(stream):
    reader = csv.reader(io.StringIO(stream))
    if tuple(next(reader, ())) != HEADER:
        raise DeskError('plot', 'drawing lacks the controller header')
    active = None
    points = []
    seen = set()
    for row in reader:
        if len(row) != len(HEADER):
            raise DeskError('plot', 'incomplete plot command')
        action, group, stroke, tool, column, line = row
        mark = (group, stroke, tool)
        if action == 'move' and active is None and mark not in seen:
            active = mark
            points = [point(column, line)]
        elif action == 'draw' and active == mark:
            points.append(point(column, line))
        elif action == 'lift' and active == mark and len(points) >= 2 and not column and not line:
            yield {'exercise': group, 'stroke': stroke, 'tool': tool, 'path': points}
            seen.add(mark)
            active = None
        else:
            raise DeskError('plot', 'illegal motion for this controller state')
    if active is not None:
        raise DeskError('plot', 'unfinished pen stroke')


def point(x, y):
    if not x.isascii() or not x.isdecimal() or not y.isascii() or not y.isdecimal():
        raise DeskError('plot', 'controller coordinates must be unsigned decimal')
    if max(len(x), len(y)) > 3:
        raise DeskError('plot', 'controller coordinate is beyond the drawing bed')
    return [number(int(x), 0, 512), number(int(y), 0, 512)]


def page_strokes(stream, offset, size):
    offset = number(offset, 0, 1536)
    size = number(size, 1, 64)
    batch = list(islice(segments(stream), offset, offset + size + 1))
    cursor = offset + size if len(batch) > size else None
    return {'strokes': batch[:size], 'next': cursor}


def tool_budget(stream):
    totals = {}
    for stroke in segments(stream):
        tool = stroke['tool']
        moves = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(stroke['path'], stroke['path'][1:]))
        current = totals.setdefault(tool, {'pen_down_grid_units': 0, 'lifts': 0})
        current['pen_down_grid_units'] += moves
        current['lifts'] += 1
    return totals


def edge_set(path):
    """Undirected pen edges of a plotted path, order independent."""
    points = [(int(x), int(y)) for x, y in path]
    return {tuple(sorted((first, second))) for first, second in zip(points, points[1:])}


def reflected_path(path, axis):
    return [[2 * axis - x, y] for x, y in path]


def stroke_mirror_invariant(path, axis):
    """True when mirroring the stroke about the paper axis redraws the same edges."""
    return edge_set(path) == edge_set(reflected_path(path, axis))
