import json
from dataclasses import asdict

from ..desk import DeskError, fingerprint, keep, key, number, record, required
from ..exposure import CameraArchive, scope
from .ruler import Ruler, compare, measure


SCHEMA = (
    'CREATE TABLE IF NOT EXISTS rulers(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
    '''CREATE TABLE IF NOT EXISTS ruler_index(
        rig TEXT NOT NULL, revision INTEGER NOT NULL, id TEXT NOT NULL REFERENCES rulers(id),
        PRIMARY KEY(rig,revision))''',
    'CREATE TABLE IF NOT EXISTS surveys(id TEXT PRIMARY KEY, body TEXT NOT NULL)',
)


class GaugeBook:
    def __init__(self, db):
        self.db = db

    def file_ruler(self, body):
        ruler = Ruler.load(body)
        current = self.db.execute('SELECT id FROM ruler_index WHERE rig=? AND revision=?',
                                  (ruler.rig, ruler.revision)).fetchone()
        if current is not None and current['id'] != ruler.id:
            raise DeskError('ruler', 'that rig revision already has a ruler')
        result = keep(self.db, 'rulers', asdict(ruler), 'ruler')
        self.db.execute('INSERT OR IGNORE INTO ruler_index VALUES(?,?,?)', (ruler.rig, ruler.revision, ruler.id))
        return result

    def ruler(self, ruler_id):
        row = required(self.db.execute('SELECT body FROM rulers WHERE id=?', (key(ruler_id),)), 'ruler is unknown')
        return Ruler.load(json.loads(row['body']))

    def active_ruler(self, rig):
        row = required(self.db.execute('SELECT id FROM ruler_index WHERE rig=? ORDER BY revision DESC LIMIT 1',
                                       (key(rig),)), 'rig has no filed ruler')
        return self.ruler(row['id'])

    def survey(self, request):
        record(request, 'id', 'scope', 'through', 'ruler')
        location = scope(request['scope'])
        through = number(request['through'], 0, 1_000_000_000)
        profile = self.ruler(request['ruler'])
        if profile.rig != location['rig']:
            raise DeskError('ruler', 'the survey uses a different rig')
        envelope = CameraArchive(self.db).exact(location, through)
        result = measure(envelope['images'], profile)
        result.update(id=key(request['id']), scope=location, through=through,
                      ruler=profile.id, revision=profile.revision, exposure_digest=fingerprint(envelope['images']))
        return keep(self.db, 'surveys', result, 'survey')

    def result(self, survey_id):
        row = required(self.db.execute('SELECT body FROM surveys WHERE id=?', (key(survey_id),)), 'survey is unknown')
        return json.loads(row['body'])

    def require_clear(self, survey_id, location):
        survey = self.result(survey_id)
        if survey['scope'] != location:
            raise DeskError('survey', 'survey belongs to a different teaching exposure')
        if survey['state'] != 'clear':
            raise DeskError('survey', 'the exposure has no clear ruler result')
        if survey['ruler'] != self.active_ruler(location['rig']).id:
            raise DeskError('survey', 'the survey used an older ruler revision')
        return survey

    def repeat(self, before, after):
        return compare(self.result(before), self.result(after))

    def profiles(self, rig):
        index = self.db.execute('SELECT id FROM ruler_index WHERE rig=? ORDER BY revision', (key(rig),))
        return [asdict(self.ruler(row['id'])) for row in index]
