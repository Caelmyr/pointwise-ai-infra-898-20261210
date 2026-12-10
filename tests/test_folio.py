from copy import deepcopy

from desk_case import DeskCase
from shadowfolio.desk import DeskError
from shadowfolio.folio import CabinetBook


class TestFolio(DeskCase):
    def test_catalog_preserves_authored_path_order(self):
        supplied = self.load(limit=3)
        found = self.desk.run('catalog')
        self.assertEqual([item['id'] for item in found['exercises']], ['lantern', 'sleeve'])
        self.assertEqual(found['exercises'][0]['strokes'], supplied['lantern']['strokes'])
        self.assertEqual([item['id'] for item in found['cabinets']], ['east'])

    def test_bool_cannot_be_a_coordinate(self):
        exercise = self.step('lesson', 'lantern')
        exercise['strokes'][0]['vertices'][0][0] = False
        with self.assertRaisesRegex(DeskError, 'integer'):
            self.desk.run('exercise', exercise)
        self.assertEqual(self.desk.run('catalog')['exercises'], [])

    def test_same_id_changed_drawings_conflict(self):
        original = self.step('lesson', 'lantern')
        self.desk.run('exercise', original)
        changed = deepcopy(original)
        changed['title'] = 'alternate light'
        with self.assertRaisesRegex(DeskError, 'different contents'):
            self.desk.run('exercise', changed)
        self.assertEqual(self.desk.run('catalog')['exercises'], [original])

    def test_stock_replay_uses_actual_consumption(self):
        card = self.step('lesson', 'stock')
        self.desk.run('receive', card)
        with self.desk.desk.connect(write=True) as db:
            book = CabinetBook(db)
            self.assertEqual(book.debit('class-stock', 'order', 1)['left'], 1)
            self.assertEqual(book.debit('class-stock', 'order', 1)['left'], 1)
        self.restart()
        self.assertEqual(self.desk.run('receive', card)['usage'], [{'ticket': 'order', 'amount': 1}])

    def test_fit_checks_actual_bed_and_material(self):
        self.load(limit=5)
        with self.desk.desk.connect() as db:
            book = CabinetBook(db)
            self.assertEqual(book.check_fit('class-stock', 'east', {'width': 64, 'height': 48})['face'], 'front')
            with self.assertRaisesRegex(DeskError, 'height'):
                book.check_fit('class-stock', 'east', {'width': 64, 'height': 49})

    def test_stock_options_respect_fit_size_and_count(self):
        self.load(limit=5)
        self.desk.run('receive', {'id': 'frosted', 'kind': 'frosted', 'width': 64, 'height': 48, 'sheets': 3})
        self.desk.run('receive', {'id': 'bigger', 'kind': 'clear', 'width': 65, 'height': 48, 'sheets': 4})
        self.desk.run('receive', {'id': 'short', 'kind': 'clear', 'width': 64, 'height': 47, 'sheets': 9})
        spec = {'cabinets': ['east', 'west'], 'width': 64, 'height': 48, 'sheets': 2}
        self.assertEqual([entry['lot'] for entry in self.desk.run('find-stock', spec)['lots']], ['class-stock', 'bigger'])
        self.assertEqual([entry['lot'] for entry in self.desk.run('find-stock', dict(spec, sheets=3))['lots']], ['bigger'])

    def test_stock_catalog_disqualifies_consumed_lots(self):
        self.print_lesson(separate=True)
        self.restart()
        self.assertEqual(self.desk.run('find-stock', {'cabinets': ['east'], 'width': 64, 'height': 48, 'sheets': 1})['lots'], [])
