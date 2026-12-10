import json

from ..desk import DeskError, keep, key, listing, number, required
from .records import capture_bundle, custody, pack, scope, unpack


SCHEMA = (
    'CREATE TABLE IF NOT EXISTS images(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS witnesses(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    '''CREATE TABLE IF NOT EXISTS exposure_index(
        kind TEXT NOT NULL, id TEXT NOT NULL, lesson TEXT NOT NULL, cabinet TEXT NOT NULL,
        rig TEXT NOT NULL, take TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(kind,id))''',
    '''CREATE INDEX IF NOT EXISTS exposure_scope ON exposure_index(lesson,cabinet,rig,take,at)''',
)


class CameraArchive:
    def __init__(self, db):
        self.db = db

    def register(self, envelope):
        images, witnesses = capture_bundle(envelope)
        return {
            'images': self._register('images', images),
            'witnesses': self._register('witnesses', witnesses),
        }

    def _register(self, kind, entries):
        stored = []
        for entry in entries:
            clip = keep(self.db, kind, entry, 'exposure record')
            location = clip['scope']
            self.db.execute(
                'INSERT OR IGNORE INTO exposure_index VALUES(?,?,?,?,?,?,?)',
                (kind, clip['id'], location['lesson'], location['cabinet'], location['rig'], location['take'], clip['at']),
            )
            stored.append(clip['id'])
        return sorted(stored)

    def exact(self, location, through):
        location = scope(location)
        through = number(through, 0, 1_000_000_000)
        filters = (location['lesson'], location['cabinet'], location['rig'], location['take'], through)
        return {
            table: [json.loads(row['body']) for row in self.db.execute(
                f'''SELECT t.body FROM exposure_index e JOIN {table} t ON t.id=e.id
                    WHERE e.kind=? AND e.lesson=? AND e.cabinet=? AND e.rig=? AND e.take=? AND e.at<=?
                    ORDER BY e.at,e.id''', (table, *filters),
            )]
            for table in ('images', 'witnesses')
        }

    def image(self, image_id):
        row = required(self.db.execute('SELECT body FROM images WHERE id=?', (key(image_id),)), 'image is unknown')
        return json.loads(row['body'])

    def timeline(self, lesson, cabinet):
        location = (key(lesson), key(cabinet))
        query = '''SELECT rig,take,MIN(at) AS first_at,MAX(at) AS last_at,
                   SUM(kind='images') AS images,SUM(kind='witnesses') AS witnesses FROM exposure_index
                   WHERE lesson=? AND cabinet=? GROUP BY rig,take ORDER BY first_at,rig,take'''
        return [dict(row) for row in self.db.execute(query, location)]

    def dump(self, location, through):
        return ''.join(pack(self.exact(location, through)))

    def load_transfer(self, transfer):
        if not isinstance(transfer, str) or len(transfer) > 256_000:
            raise DeskError('capture', 'camera transfer must be at most 256,000 characters')
        return self.register(unpack(transfer.splitlines()))

    def custody(self, location, through):
        return custody(self.exact(location, through))

    def witnessed_by(self, location, through, observers):
        matched = set(key(observer) for observer in listing(observers, 1, 128))
        result = self.exact(location, through)['witnesses']
        return [entry for entry in result if entry['observer'] in matched and entry['active']]

    def orientation_review(self, location, through):
        from .orientation import build_review
        location = scope(location)
        through = number(through, 0, 1_000_000_000)
        return build_review(self.db, location, through)

    def conflicts(self, through=1_000_000_000, lesson=None, cabinet=None):
        from .orientation import conflict_scan
        return conflict_scan(self.db, through, lesson, cabinet)
