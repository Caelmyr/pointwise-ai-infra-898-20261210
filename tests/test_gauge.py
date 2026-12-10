from dataclasses import replace

from desk_case import DeskCase
from shadowfolio.desk import DeskError
from shadowfolio.gauge import GaugeBook, measure, reference, replay_faults, specimen


class TestGauge(DeskCase):
    def test_empty_and_masked_sets_are_explicit(self):
        empty = measure([], reference())
        masked = measure([specimen(1, invalid=True)], reference())
        self.assertEqual((empty['state'], empty['peak_error'], empty['usable']), ('hold', None, 0))
        self.assertEqual(masked['readings'], [{'image': 'camera-1', 'state': 'partial'}])
        self.assertEqual(masked['usable'], 0)

    def test_collinear_fiducials_fail_even_with_wide_tolerance(self):
        ruler = replace(reference(), tolerance=100)
        shot = specimen(9)
        a, b, c = shot['marks']
        c['point'] = [a['point'][0], 2 * b['point'][1] - a['point'][1]]
        report = measure([shot], ruler)
        self.assertEqual(report['readings'][0]['state'], 'collapsed')
        self.assertEqual(report['state'], 'hold')

    def test_exact_squared_interval_large_offsets_and_reflection(self):
        fixture = [specimen(3), specimen(8, reflection=True)]
        result = measure(fixture, reference())
        self.assertEqual(result['usable'], 2)
        self.assertEqual(result['peak_error'], 0)
        self.assertEqual(result['readings'][0]['squares'], result['readings'][1]['squares'])
        self.assertEqual(result, measure(fixture[::-1], reference()))

    def test_older_ruler_result_cannot_schedule(self):
        self.load()
        updated = dict(self.step('lesson', 'ruler'), revision=2, id='new-ruler', tolerance=1)
        self.desk.run('ruler', updated)
        with self.desk.desk.connect() as db:
            gauges = GaugeBook(db)
            with self.assertRaisesRegex(DeskError, 'older ruler'):
                gauges.require_clear('west-gauge', self.step('lesson', 'west-gauge')['scope'])
            self.assertEqual(gauges.active_ruler('wood-jig').id, 'new-ruler')
        self.assertEqual([item['revision'] for item in self.desk.run('ruler-profiles', 'wood-jig')], [1, 2])

    def test_late_retake_repeats_comparison_in_its_own_scope(self):
        self.load()
        self.load('recheck-current')
        repeat = dict(self.step('lesson', 'west-gauge'), id='retake', through=27)
        self.assertEqual(self.desk.run('survey', repeat)['usable'], 2)
        diff = self.desk.run('surveys-compare', 'west-gauge', 'retake')
        self.assertEqual(diff['added'], ['onscope-camera'])
        self.assertEqual(diff['before_intervals'], diff['after_intervals'])
        self.assertFalse(diff['same_input'])
        with self.assertRaisesRegex(DeskError, 'same exposure'):
            self.desk.run('surveys-compare', 'east-gauge', 'retake')

    def test_length_fault_replay_holds_only_geometric_failures(self):
        result = replay_faults()
        self.assertEqual(result['collapsed']['state'], 'hold')
        self.assertEqual(result['distance_only_repeat']['state'], 'clear')
        self.assertEqual(result['distance_only_repeat']['usable'], 2)

    def test_wrong_rig_is_explicit_rather_than_numeric_failure(self):
        sample = specimen(4)
        sample['scope']['rig'] = 'other'
        with self.assertRaisesRegex(DeskError, 'do not belong'):
            measure([sample], reference())
        cropped = specimen(5)
        cropped['marks'][2]['point'][0] += 1
        result = measure([cropped], reference())
        self.assertEqual(result['readings'][0]['state'], 'outside-ruler')
        self.assertEqual(result['peak_error'], 7)

    def test_impossible_reference_cannot_displace_active_ruler(self):
        self.load()
        impossible = dict(self.step('lesson', 'ruler'), id='bad-ruler', revision=2)
        impossible['squares'] = {'hinge-pin': 1, 'hinge-notch': 100, 'pin-notch': 1}
        with self.assertRaisesRegex(DeskError, 'cannot enclose'):
            self.desk.run('ruler', impossible)
        self.assertEqual([profile['id'] for profile in self.desk.run('ruler-profiles', 'wood-jig')], ['workshop-ruler'])

    def test_ruler_accepts_full_valid_coordinate_span_without_overflow(self):
        large = dict(self.step('lesson', 'ruler'), id='wide')
        large['squares'] = {'hinge-pin': 40_000_000_000, 'hinge-notch': 40_000_000_000,
                            'pin-notch': 80_000_000_000}
        self.desk.run('ruler', large)
        captured = self.step('lesson', 'camera')['images'][0]
        captured['marks'] = [{'mark': name, 'valid': True, 'point': point} for name, point in [
            ('hinge', [-100_000, -100_000]), ('pin', [-100_000, 100_000]), ('notch', [100_000, -100_000]),
        ]]
        self.desk.run('capture', {'images': [captured], 'witnesses': []})
        result = self.desk.run('survey', dict(self.step('lesson', 'east-gauge'), ruler='wide'))
        self.assertEqual(result['state'], 'clear')
        self.assertEqual(result['readings'][0]['squares']['pin-notch'], 80_000_000_000)
        self.assertEqual(result['peak_error'], 0)
