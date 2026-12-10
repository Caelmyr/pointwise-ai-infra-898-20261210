import json

from ..desk import DeskError, keep, key, number, required, rows
from .forms import available_clear, cabinet, exercise, stock_card


SCHEMA = (
    'CREATE TABLE IF NOT EXISTS exercises(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS cabinets(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS blank_cards(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    '''CREATE TABLE IF NOT EXISTS sheet_usage(
        lot TEXT NOT NULL REFERENCES blank_cards(id), ticket TEXT NOT NULL,
        amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(lot,ticket))''',
)


class CabinetBook:
    def __init__(self, db):
        self.db = db

    def write_sheet(self, value):
        return keep(self.db, 'exercises', exercise(value), 'exercise')

    def write_lamp(self, value):
        return keep(self.db, 'cabinets', cabinet(value), 'cabinet')

    def receive(self, value):
        card = stock_card(value)
        keep(self.db, 'blank_cards', card, 'blank stock card')
        return self.stock(card['id'])

    def sheet(self, name):
        return self._get('exercises', name, 'exercise was not filed')

    def lamp(self, name):
        return self._get('cabinets', name, 'cabinet was not filed')

    def _get(self, table, name, missing):
        found = required(self.db.execute(f'SELECT body FROM {table} WHERE id=?', (key(name),)), missing)
        return json.loads(found['body'])

    def catalog(self):
        return {
            'exercises': [json.loads(row['body']) for row in self.db.execute('SELECT body FROM exercises ORDER BY id')],
            'cabinets': [json.loads(row['body']) for row in self.db.execute('SELECT body FROM cabinets ORDER BY id')],
        }

    def stock(self, lot):
        card = self._get('blank_cards', lot, 'stock lot was not received')
        uses = rows(self.db.execute('SELECT ticket,amount FROM sheet_usage WHERE lot=? ORDER BY ticket', (lot,)))
        card['left'] = card['sheets'] - sum(item['amount'] for item in uses)
        card['usage'] = uses
        return card

    def debit(self, lot, ticket, count):
        key(ticket)
        number(count, 1, 64)
        current = self.stock(lot)
        for use in current['usage']:
            if use['ticket'] == ticket:
                if use['amount'] != count:
                    raise DeskError('conflict', 'print ticket already used a different sheet count')
                return current
        if current['left'] < count:
            raise DeskError('stock', 'lot has too few clear sheets for this print run')
        self.db.execute('INSERT INTO sheet_usage(lot,ticket,amount) VALUES(?,?,?)', (lot, ticket, count))
        return self.stock(lot)

    def check_fit(self, lot, cabinet_id, sheet):
        card = self.stock(lot)
        lamp = self.lamp(cabinet_id)
        for edge in ('width', 'height'):
            if sheet[edge] > min(card[edge], lamp['bed'][edge]):
                raise DeskError('fit', f'trace exceeds usable {edge}')
        return lamp

    def clear_lot(self, lot):
        card = self.stock(lot)
        if card['kind'] != 'clear':
            raise DeskError('material', 'the lesson requires transparent stock')
        return card

    def cards(self):
        ids = [row['id'] for row in self.db.execute('SELECT id FROM blank_cards ORDER BY id')]
        return [self.stock(name) for name in ids]

    def find_clear(self, specification):
        return available_clear(self, specification)

    def needs_for(self, exercise_ids, cabinets, copies):
        if not exercise_ids:
            raise DeskError('exercise', 'choose at least one exercise to plan stock')
        sheets = [self.sheet(name)['sheet'] for name in exercise_ids]
        return self.find_clear({'width': max(sheet['width'] for sheet in sheets),
                                'height': max(sheet['height'] for sheet in sheets),
                                'cabinets': cabinets, 'sheets': copies})
