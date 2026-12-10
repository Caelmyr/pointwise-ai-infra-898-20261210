from desk_case import DeskCase
from shadowfolio.desk import DeskError


class TestBooking(DeskCase):
    def test_rotation_sorts_sittings_and_allows_touching_windows(self):
        self.load()
        plan = self.class_plan()
        plan['sittings'].reverse()
        self.desk.run('schedule', plan)
        self.assertEqual(self.desk.run('itinerary', 'lesson'), [
            {'sitting': 'east-class', 'cabinet': 'east', 'pickup': 30, 'release': 40},
            {'sitting': 'west-class', 'cabinet': 'west', 'pickup': 40, 'release': 50},
        ])

    def test_overlap_invalid_for_rotation_but_valid_on_dedicated_cabinets(self):
        self.load()
        plan = self.class_plan()
        plan['sittings'][1]['begin'] = 39
        with self.assertRaisesRegex(DeskError, 'concurrent'):
            self.desk.run('schedule', plan)
        self.assertEqual(self.desk.run('vacancies', 'east', 30, 45, 5), [{'open': 30, 'close': 45}])
        plan['mode'] = 'dedicated'
        self.assertEqual(len(self.desk.run('schedule', plan)['sittings']), 2)

    def test_booked_lamp_rejects_second_plan_and_keeps_calendar(self):
        self.load()
        self.desk.run('schedule', self.class_plan())
        intro = self.step('intro', 'camera')
        self.desk.run('capture', intro)
        self.desk.run('survey', self.step('intro', 'gauge'))
        other = self.step('intro', 'lesson')
        other['sittings'][0]['end'] = 35
        with self.assertRaisesRegex(DeskError, 'already reserved'):
            self.desk.run('schedule', other)
        self.assertEqual(self.desk.run('day-summary', 'east', 31, 45)['reserved'], 9)

    def test_wrong_survey_cannot_cover_other_cabinet(self):
        self.load()
        plan = self.class_plan()
        plan['sittings'][1]['survey'] = 'east-gauge'
        with self.assertRaisesRegex(DeskError, 'different teaching exposure'):
            self.desk.run('schedule', plan)
        self.assertEqual(self.desk.run('day-summary', 'east', 30, 55)['sittings'], 0)

    def test_next_rotation_slot_propagates_lamp_release_time(self):
        self.load()
        self.desk.run('schedule', self.class_plan())
        ordered = self.desk.run('find-rotation', ['east', 'west'], 29, 64, 8)
        self.assertEqual(ordered, [{'cabinet': 'east', 'begin': 40, 'end': 48},
                                   {'cabinet': 'west', 'begin': 50, 'end': 58}])
        self.assertIsNone(self.desk.run('find-rotation', ['east', 'west'], 29, 57, 8))

    def test_calibration_snapshot_must_precede_booking(self):
        self.load()
        plan = self.class_plan('dedicated')
        plan['sittings'][0]['begin'] = 17
        with self.assertRaisesRegex(DeskError, 'must precede'):
            self.desk.run('schedule', plan)
        self.assertEqual(self.desk.run('vacancies', 'west', 15, 27, 8), [{'open': 15, 'close': 27}])

    def test_report_intersects_requested_calendar_window(self):
        self.load()
        self.desk.run('schedule', self.class_plan('dedicated'))
        result = self.desk.run('day-summary', 'west', 36, 45)
        self.assertEqual(result, {'cabinet': 'west', 'from': 36, 'until': 45,
                                  'sittings': 1, 'reserved': 5, 'unreserved': 4})
        self.assertEqual(self.desk.run('vacancies', 'west', 36, 45, 4), [{'open': 36, 'close': 40}])
