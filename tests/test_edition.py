from desk_case import DeskCase
from shadowfolio.desk import DeskError


class TestEdition(DeskCase):
    def test_quote_does_not_debit_and_ticket_debits_distinct_sheets(self):
        self.load()
        self.desk.run('schedule', self.class_plan())
        self.desk.run('mount', self.layout())
        forecast = self.desk.run('estimate', self.order())
        self.assertEqual((forecast['sheet_count'], forecast['spare_sheets']), (1, 1))
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 2)
        ticket = self.desk.run('authorize', self.order())
        self.assertEqual(ticket['sheet_count'], 1)
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 1)
        self.assertEqual(self.desk.run('docket', 'ticket')[0]['destinations'], ['east', 'west'])

    def test_restart_and_replay_do_not_charge_twice(self):
        first = self.print_lesson(separate=True)
        self.restart()
        self.assertEqual(first, self.desk.run('authorize', self.order(separate=True)))
        self.assertEqual(self.desk.run('stock', 'class-stock')['usage'], [{'ticket': 'ticket', 'amount': 2}])
        self.assertEqual(self.desk.run('editions', 'lesson'), ['ticket'])

    def test_material_shortage_rejects_entire_edition(self):
        self.load()
        self.desk.run('receive', {'id': 'one-sheet', 'kind': 'clear', 'width': 64, 'height': 48, 'sheets': 1})
        self.desk.run('schedule', self.class_plan('dedicated'))
        self.desk.run('mount', self.layout(separate=True))
        command = dict(self.order(separate=True), lot='one-sheet')
        with self.assertRaisesRegex(DeskError, 'too few'):
            self.desk.run('authorize', command)
        self.assertEqual(self.desk.run('stock', 'one-sheet')['left'], 1)
        self.assertEqual(self.desk.run('editions', 'lesson'), [])

    def test_changed_order_id_contents_do_not_overwrite(self):
        self.print_lesson()
        with self.assertRaisesRegex(DeskError, 'different instructions'):
            self.desk.run('authorize', dict(self.order(), operator='小禾'))
        self.assertEqual(self.desk.run('ticket', 'ticket')['order']['operator'], '梅')

    def test_file_only_counts_exercises_actually_printed(self):
        self.print_lesson(separate=True)
        self.assertEqual(self.desk.run('coverage', 'ticket')['coverage'], {'lantern': ['east'], 'sleeve': ['west']})
        self.assertNotEqual(*[entry['digest'] for entry in self.desk.run('docket', 'ticket')])

    def test_ticket_validates_assignment_before_any_charge(self):
        self.load()
        self.desk.run('schedule', self.class_plan())
        self.desk.run('mount', self.layout(separate=True))
        with self.assertRaisesRegex(DeskError, 'one physical'):
            self.desk.run('authorize', self.order(separate=True))
        with self.assertRaisesRegex(DeskError, 'between survey and class'):
            self.desk.run('authorize', dict(self.order(), issued=17))
        self.assertEqual(self.desk.run('stock', 'class-stock')['usage'], [])

    def test_printing_old_ruler_is_rejected_after_booking(self):
        self.load()
        self.desk.run('schedule', self.class_plan())
        self.desk.run('mount', self.layout())
        next_ruler = dict(self.step('lesson', 'ruler'), id='revision-two', revision=2)
        self.desk.run('ruler', next_ruler)
        with self.assertRaisesRegex(DeskError, 'older ruler'):
            self.desk.run('authorize', self.order())
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 2)

    def test_concurrent_operators_cannot_overdraw_same_blank_card(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        self.load()
        self.desk.run('schedule', self.class_plan('dedicated'))
        self.desk.run('mount', self.layout(separate=True))
        ready = Barrier(2)

        def submit(number):
            request = dict(self.order(separate=True), id=f'order-{number}')
            ready.wait(timeout=2)
            try:
                self.desk.run('authorize', request)
            except DeskError as error:
                return error.code
            return 'issued'

        with ThreadPoolExecutor(max_workers=2) as threads:
            results = list(threads.map(submit, [1, 2]))
        self.assertEqual(sorted(results), ['issued', 'stock'])
        self.assertEqual(len(self.desk.run('editions', 'lesson')), 1)
        self.assertEqual(sum(entry['amount'] for entry in self.desk.run('stock', 'class-stock')['usage']), 2)
