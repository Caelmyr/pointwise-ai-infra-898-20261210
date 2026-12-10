import json

from ..artwork import DrawingDesk
from ..booking import LampCalendar
from ..desk import DeskError, encode, key, required
from ..folio import CabinetBook
from ..gauge import GaugeBook
from .order import choose_sitting, distribution, estimate, order, packet, print_queue


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS print_tickets(
       id TEXT PRIMARY KEY, lesson TEXT NOT NULL REFERENCES lessons(id),
       layout TEXT NOT NULL REFERENCES layouts(id), body TEXT NOT NULL)''',
    'CREATE INDEX IF NOT EXISTS lesson_editions ON print_tickets(lesson,id)',
)


class TransparencyPress:
    def __init__(self, db):
        self.db = db
        self.art = DrawingDesk(db)
        self.calendar = LampCalendar(db)
        self.book = CabinetBook(db)
        self.gauge = GaugeBook(db)

    def authorize(self, raw):
        request = order(raw)
        existing = self.db.execute('SELECT body FROM print_tickets WHERE id=?', (request['id'],)).fetchone()
        if existing is not None:
            ticket = json.loads(existing['body'])
            if ticket['order'] != request:
                raise DeskError('conflict', 'print ticket already authorized with different instructions')
            return ticket
        lesson = self.calendar.get(request['lesson'])
        sheets = self.calendar.assign(request['lesson'], request['assignments'])
        pages = self.art.sheets(request['layout'])
        if not sheets.issubset(pages):
            raise DeskError('assignment', 'sheet assignment is missing from the layout')
        self.book.clear_lot(request['lot'])
        surveys = {}
        for sitting in lesson['sittings']:
            self._validate(request, sitting, pages, surveys)
        ticket = packet(request, lesson, pages, surveys)
        self.book.debit(request['lot'], request['id'], ticket['sheet_count'])
        self.db.execute('INSERT INTO print_tickets VALUES(?,?,?,?)',
                        (request['id'], request['lesson'], request['layout'], encode(ticket)))
        return ticket

    def _validate(self, request, sitting, pages, surveys):
        where = sitting['scope']
        survey = self.gauge.require_clear(sitting['survey'], where)
        if not survey['through'] <= request['issued'] <= sitting['begin']:
            raise DeskError('issued', 'ticket must be authorized between survey and class')
        assignment = request['assignments'][sitting['id']]
        page = pages[assignment]['meta']
        self.book.check_fit(request['lot'], where['cabinet'], page['surface'])
        surveys[sitting['id']] = survey

    def get(self, ticket_id):
        row = required(self.db.execute('SELECT body FROM print_tickets WHERE id=?', (key(ticket_id),)),
                       'print ticket has not been authorized')
        return json.loads(row['body'])

    def delivery(self, ticket_id, sitting_id):
        ticket = self.get(ticket_id)
        sitting = choose_sitting(ticket, sitting_id)
        page = self.art.page(ticket['order']['layout'], sitting['sheet'])
        if sitting['digest'] != page['digest']:
            raise DeskError('digest', 'sheet no longer matches its ticket')
        return sitting, page

    def docket(self, ticket_id):
        return print_queue(self.get(ticket_id))

    def editions(self, lesson_id):
        self.calendar.get(lesson_id)
        return [row['id'] for row in self.db.execute('SELECT id FROM print_tickets WHERE lesson=? ORDER BY id', (lesson_id,))]

    def estimate(self, raw):
        return estimate(self, order(raw))

    def coverage(self, ticket_id):
        return distribution(self.get(ticket_id))
