import json

from ..desk import DeskError, encode, fingerprint, key, required
from ..edition import TransparencyPress
from ..exposure import CameraArchive
from ..exposure.orientation import CONFLICT_CODE, compact_review, conflict_message
from .receipts import acknowledgement, claim_form, claim_row, count_states, deliver_owned, pickup, receipt_form, status


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS claims(
        id TEXT PRIMARY KEY, ticket TEXT NOT NULL REFERENCES print_tickets(id),
        sitting TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(ticket,sitting))''',
    '''CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY REFERENCES claims(id), body TEXT NOT NULL)''',
)


class PickUpCounter:
    def __init__(self, db):
        self.db = db
        self.press = TransparencyPress(db)

    def claim(self, raw):
        request = claim_form(raw)
        destination, page = self.press.delivery(request['ticket'], request['sitting'])
        pickup(request, destination)
        review = CameraArchive(self.db).orientation_review(destination['scope'], request['at'])
        if review['status'] == 'contradiction':
            raise DeskError(CONFLICT_CODE, conflict_message(review))
        orientation = compact_review(review)
        existing = self.db.execute('SELECT body FROM claims WHERE ticket=? AND sitting=?',
                                   (request['ticket'], request['sitting'])).fetchone()
        if existing:
            token = json.loads(existing['body'])
            if request != token['request']:
                raise DeskError('claimed', 'another pickup already holds this sitting')
        else:
            self._check_return(request, destination)
            claim_id = 'take-' + fingerprint([request['ticket'], request['sitting']])[:30]
            token = claim_row(claim_id, request, destination)
            self.db.execute('INSERT INTO claims VALUES(?,?,?,?)',
                            (claim_id, request['ticket'], request['sitting'], encode(token)))
        return {'claim': token, 'drawing': page['instructions'],
                'exercises': destination['exercises'], 'orientation': orientation}

    def _check_return(self, request, destination):
        occupied = self.db.execute('SELECT c.body,r.body AS released FROM claims c LEFT JOIN receipts r ON r.id=c.id '
                                   'WHERE c.ticket=?', (request['ticket'],))
        for row in occupied:
            active = json.loads(row['body'])
            if active['sheet'] != destination['sheet']:
                continue
            if active['request']['at'] > request['at']:
                raise DeskError('chronology', 'the rotating sheet already moved on to a later class')
            if row['released'] is None or json.loads(row['released'])['at'] > request['at']:
                raise DeskError('in-use', 'the preceding class has not returned the rotating sheet')

    def token(self, claim_id):
        row = required(self.db.execute('SELECT body FROM claims WHERE id=?', (key(claim_id),)), 'pickup is unknown')
        return json.loads(row['body'])

    def return_sheet(self, raw):
        request = receipt_form(raw)
        token = self.token(request['claim'])
        body = acknowledgement(request, token)
        prior = self.db.execute('SELECT body FROM receipts WHERE id=?', (request['claim'],)).fetchone()
        if prior and json.loads(prior['body']) != body:
            raise DeskError('conflict', 'an earlier receipt exists for that claim')
        self.db.execute('INSERT OR IGNORE INTO receipts VALUES(?,?)', (request['claim'], encode(body)))
        return body

    def read_receipt(self, claim_id):
        row = required(self.db.execute('SELECT body FROM receipts WHERE id=?', (key(claim_id),)),
                       'the lamp has not returned this transparency')
        return json.loads(row['body'])

    def register(self, ticket_id):
        self.press.get(ticket_id)
        entries = self.db.execute('SELECT c.body,r.body AS receipt FROM claims c LEFT JOIN receipts r ON r.id=c.id '
                                  'WHERE c.ticket=? ORDER BY c.sitting', (ticket_id,))
        return [{'claim': json.loads(row['body']), 'receipt': json.loads(row['receipt']) if row['receipt'] else None}
                for row in entries]

    def has_return(self, claim_id):
        return self.db.execute('SELECT 1 FROM receipts WHERE id=?', (key(claim_id),)).fetchone() is not None

    def advance_board(self, ticket_id, now):
        return status(self.press.get(ticket_id), self.register(ticket_id), now)

    def reload_plot(self, claim_id, cabinet_id, now):
        return deliver_owned(self, claim_id, cabinet_id, now)

    def cabinet_log(self, ticket_id, cabinet_id):
        key(cabinet_id)
        ticket = self.press.get(ticket_id)
        if all(sitting['cabinet'] != cabinet_id for sitting in ticket['sittings']):
            raise DeskError('cabinet', 'that lamp was not assigned this edition')
        return [entry for entry in self.register(ticket_id) if entry['claim']['request']['cabinet'] == cabinet_id]

    def shift_totals(self, ticket_id, now):
        return {'ticket': ticket_id, 'totals': count_states(self.advance_board(ticket_id, now))}
