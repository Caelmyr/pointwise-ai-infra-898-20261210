from copy import deepcopy
from json import loads

from desk_case import DeskCase
from shadowfolio.desk import DeskError


class TestExposure(DeskCase):
    def test_exact_scope_and_cutoff(self):
        evidence = self.load()
        current = evidence['west-evidence']['images'][0]['scope']
        self.assertEqual(self.desk.run('capture-evidence', current, 11), {'images': [], 'witnesses': []})
        self.assertEqual(self.desk.run('capture-evidence', current, 12)['witnesses'], [])
        self.assertEqual([row['id'] for row in self.desk.run('capture-evidence', current, 13)['images']], ['west-a'])
        self.assertEqual([row['take'] for row in self.desk.run('timeline', 'lesson', 'west')], ['w-one', 'w-two'])

    def test_conflicting_bundle_rolls_back_prior_rows(self):
        self.load()
        source = self.step('lesson', 'camera')
        candidate = deepcopy(source['images'][0])
        candidate['id'] = 'extra-shot'
        source['images'][0]['reader'] = 'another'
        source['images'].insert(0, candidate)
        with self.assertRaisesRegex(DeskError, 'different contents'):
            self.desk.run('capture', source)
        current = self.desk.run('capture-evidence', candidate['scope'], 50)
        self.assertEqual([row['id'] for row in current['images']], ['east-a'])

    def test_replay_canonicalizes_marker_order(self):
        self.load()
        source = self.step('lesson', 'camera')
        for row in source['images']:
            row['marks'].reverse()
        self.assertEqual(self.desk.run('capture', source)['images'], ['east-a', 'west-a', 'west-old-a'])
        self.assertEqual([row['images'] for row in self.desk.run('timeline', 'lesson', 'west')], [1, 1])

    def test_ndjson_handoff_round_trips(self):
        self.load()
        current = self.step('lesson', 'west-gauge')['scope']
        transfer = self.desk.run('export-capture', current, 20)
        self.assertEqual([loads(line)['kind'] for line in transfer.splitlines()], ['images', 'witnesses'])
        self.assertEqual(self.desk.run('transfer', transfer)['witnesses'], ['west-note'])
        self.assertEqual(self.desk.run('export-capture', current, 20), transfer)

    def test_invalid_transfer_identifies_row(self):
        self.load(limit=7)
        current = self.step('lesson', 'west-gauge')['scope']
        transfer = self.desk.run('export-capture', current, 30)
        with self.assertRaisesRegex(DeskError, 'line 3'):
            self.desk.run('transfer', transfer + '{"kind":"unknown","record":{}}\n')
        self.assertEqual(self.desk.run('export-capture', current, 30), transfer)

    def test_custody_and_observer_view_honor_active_bit(self):
        self.load()
        scope = self.step('lesson', 'west-gauge')['scope']
        self.desk.run('capture', {'images': [], 'witnesses': [
            {'id': 'withdrawn', 'scope': scope, 'at': 14, 'face': 'front', 'observer': 'mei', 'active': False},
        ]})
        self.restart()
        self.assertEqual([row['active'] for row in self.desk.run('custody', scope, 15)], [True, True, False])
        self.assertEqual([row['id'] for row in self.desk.run('witnessed-by', scope, 15, ['mei'])], ['west-note'])

    def test_disjoint_camera_transfers_produce_identical_snapshot(self):
        full = self.step('lesson', 'camera')
        self.desk.run('capture', full)
        west = self.step('lesson', 'west-gauge')['scope']
        expected = self.desk.run('export-capture', west, 19)
        self.desk = type(self.desk)(self.path.with_name('split.db'))
        first, *tail = full['images']
        self.desk.run('capture', {'images': tail[::-1], 'witnesses': full['witnesses'][::-1]})
        self.desk.run('capture', {'images': [first], 'witnesses': []})
        self.assertEqual(self.desk.run('export-capture', west, 19), expected)
