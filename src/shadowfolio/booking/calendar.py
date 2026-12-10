import json

from ..desk import DeskError, keep, key, number, required
from ..folio import CabinetBook
from ..gauge import GaugeBook
from .times import free_windows, occupancy_minutes, plan_assignments, programme, rotating_openings, travel_plan


SCHEMA = (
    'CREATE TABLE IF NOT EXISTS lessons(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    '''CREATE TABLE IF NOT EXISTS lamp_occupancy(
        lesson TEXT NOT NULL REFERENCES lessons(id), sitting TEXT NOT NULL,
        cabinet TEXT NOT NULL REFERENCES cabinets(id), begin INTEGER NOT NULL, end INTEGER NOT NULL,
        PRIMARY KEY(lesson,sitting))''',
    'CREATE INDEX IF NOT EXISTS lamp_time ON lamp_occupancy(cabinet,begin,end)',
)


class LampCalendar:
    def __init__(self, db):
        self.db = db
        self.book = CabinetBook(db)
        self.gauges = GaugeBook(db)

    def schedule(self, raw):
        lesson = programme(raw)
        for sitting in lesson['sittings']:
            location = sitting['scope']
            self.book.lamp(location['cabinet'])
            survey = self.gauges.require_clear(sitting['survey'], location)
            if survey['through'] > sitting['begin']:
                raise DeskError('schedule', 'the survey must precede the class')
            clash = self.db.execute(
                '''SELECT lesson FROM lamp_occupancy WHERE cabinet=? AND lesson<>? AND begin<? AND end>?
                   ORDER BY begin LIMIT 1''',
                (location['cabinet'], lesson['id'], sitting['end'], sitting['begin']),
            ).fetchone()
            if clash:
                raise DeskError('occupied', f"lamp already reserved for {clash['lesson']}")
        keep(self.db, 'lessons', lesson, 'lesson plan')
        for sitting in lesson['sittings']:
            self.db.execute('INSERT OR IGNORE INTO lamp_occupancy VALUES(?,?,?,?,?)',
                            (lesson['id'], sitting['id'], sitting['scope']['cabinet'], sitting['begin'], sitting['end']))
        return lesson

    def get(self, lesson_id):
        row = required(self.db.execute('SELECT body FROM lessons WHERE id=?', (key(lesson_id),)), 'lesson is not booked')
        return json.loads(row['body'])

    def assign(self, lesson_id, mapping):
        return plan_assignments(self.get(lesson_id), mapping)

    def cabinet_day(self, cabinet_id, start, end):
        self.book.lamp(cabinet_id)
        start = number(start, 0, 1_000_000_000)
        end = number(end, start + 1, 1_000_000_001)
        rows = self.db.execute(
            '''SELECT lesson,sitting,begin,end FROM lamp_occupancy
               WHERE cabinet=? AND begin<? AND end>? ORDER BY begin,lesson,sitting''', (cabinet_id, end, start),
        )
        return [dict(row) for row in rows]

    def itinerary(self, lesson_id):
        return travel_plan(self.get(lesson_id))

    def vacancies(self, cabinet_id, start, end, duration):
        table = self.cabinet_day(cabinet_id, start, end)
        return free_windows(table, start, end, number(duration, 1, end - start))

    def find_rotation(self, cabinets, start, end, duration):
        return rotating_openings(self, cabinets, start, end, duration)

    def day_summary(self, cabinet_id, start, end):
        slots = self.cabinet_day(cabinet_id, start, end)
        return {'cabinet': cabinet_id, 'from': start, 'until': end, **occupancy_minutes(slots, start, end)}
