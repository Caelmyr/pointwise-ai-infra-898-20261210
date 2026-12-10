from desk_case import DeskCase
from shadowfolio.desk import DeskError


class TestHandoff(DeskCase):
    def test_full_intro_claim_and_return_are_saved(self):
        result = self.load('intro')
        self.restart()
        stored = self.desk.run('receipt', result['picked']['claim']['id'])
        self.assertEqual(stored, result['returned'])
        self.assertIn('draw,lantern,rim', result['picked']['drawing'])
        self.assertEqual(self.load('intro')['inventory']['left'], 1)

    def test_rotating_sheet_requires_prior_return(self):
        self.print_lesson()
        first = self.desk.run('claim', self.claim())
        with self.assertRaisesRegex(DeskError, 'has not returned'):
            self.desk.run('claim', self.claim('west'))
        self.give_back(first, 40)
        self.restart()
        second = self.desk.run('claim', self.claim('west'))
        self.assertEqual(first['drawing'], second['drawing'])
        self.assertNotEqual(first['claim']['id'], second['claim']['id'])

    def test_pickup_must_use_own_lamp_and_open_window(self):
        self.print_lesson()
        with self.assertRaisesRegex(DeskError, 'different lamp'):
            self.desk.run('claim', dict(self.claim(), cabinet='west'))
        with self.assertRaisesRegex(DeskError, 'outside its pickup'):
            self.desk.run('claim', self.claim(at=40))
        self.assertEqual(self.desk.run('register', 'ticket'), [])

    def test_returns_match_draw_digest_and_keep_first_receipt(self):
        self.print_lesson(separate=True)
        first = self.desk.run('claim', self.claim())
        with self.assertRaisesRegex(DeskError, 'different drawing'):
            self.desk.run('return', {'claim': first['claim']['id'], 'digest': '0' * 64, 'at': 35})
        self.give_back(first, 38)
        with self.assertRaisesRegex(DeskError, 'earlier receipt'):
            self.give_back(first, 39)
        self.assertEqual(self.desk.run('receipt', first['claim']['id'])['at'], 38)
        self.assertEqual(self.desk.run('shift-totals', 'ticket', 41)['totals'], {'returned': 1, 'awaiting-pickup': 1})

    def test_shift_log_and_plot_reload_follow_current_holder(self):
        self.print_lesson()
        first = self.desk.run('claim', self.claim())
        claim_id = first['claim']['id']
        self.assertEqual(self.desk.run('reload', claim_id, 'east', 36)['drawing'], first['drawing'])
        with self.assertRaisesRegex(DeskError, 'does not hold'):
            self.desk.run('reload', claim_id, 'west', 36)
        self.give_back(first, 37)
        with self.assertRaisesRegex(DeskError, 'has been returned'):
            self.desk.run('reload', claim_id, 'east', 38)
        self.assertEqual(self.desk.run('cabinet-log', 'ticket', 'east')[0]['receipt']['at'], 37)

    def test_shared_edition_does_not_move_back_in_time(self):
        self.print_lesson()
        west = self.desk.run('claim', self.claim('west'))
        self.give_back(west, 46)
        with self.assertRaisesRegex(DeskError, 'moved on'):
            self.desk.run('claim', self.claim())
        self.assertEqual([item['state'] for item in self.desk.run('board', 'ticket', 49)], ['missed', 'returned'])

    def test_active_pickup_is_idempotent_but_cannot_transfer_owner(self):
        self.print_lesson()
        request = self.claim()
        initial = self.desk.run('claim', request)
        self.restart()
        self.assertEqual(initial, self.desk.run('claim', request))
        with self.assertRaisesRegex(DeskError, 'another pickup'):
            self.desk.run('claim', dict(request, staff='lin'))
        self.assertEqual(len(self.desk.run('register', 'ticket')), 1)
