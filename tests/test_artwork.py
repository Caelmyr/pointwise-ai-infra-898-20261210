import csv
import io

from desk_case import DeskCase
from shadowfolio.artwork.plot import segments
from shadowfolio.desk import DeskError


class TestArtwork(DeskCase):
    def test_authored_path_reversed_on_the_paper_axis(self):
        self.load(limit=5)
        drawing = self.desk.run('mount', self.layout(separate=True))
        preview = self.desk.run('preview', 'layout', 'reversed', 0, 2)
        self.assertEqual(preview['strokes'][0]['path'], [[32, 14], [20, 18], [17, 24], [21, 27]])
        self.assertEqual(preview['digest'], drawing['sheets'][1]['digest'])
        self.assertIsNone(preview['next'])

    def test_controller_pagination_keeps_final_stroke(self):
        self.load(limit=5)
        plan = self.layout()
        plan['sheets'][0]['layers'].append({'exercise': 'sleeve', 'direction': 'paper'})
        self.desk.run('mount', plan)
        first = self.desk.run('preview', 'layout', 'common', 0, 3)
        tail = self.desk.run('preview', 'layout', 'common', first['next'], 3)
        self.assertEqual([entry['stroke'] for entry in first['strokes'] + tail['strokes']], ['rim', 'wick', 'cuff', 'elbow'])
        self.assertIsNone(tail['next'])
        self.assertEqual(self.desk.run('preview', 'layout', 'common', 4, 1)['strokes'], [])

    def test_controller_rejects_adjacent_unfinished_paths(self):
        lines = 'action,group,stroke,tool,x,y\nmove,lantern,rim,trace,0,0\nmove,lantern,wick,trace,2,3\n'
        with self.assertRaisesRegex(DeskError, 'illegal motion'):
            list(segments(lines))
        with self.assertRaisesRegex(DeskError, 'unfinished'):
            list(segments(lines.rsplit('\nmove', 1)[0] + '\n'))

    def test_layout_rejects_bad_alignment_and_remains_unfiled(self):
        self.load(limit=5)
        crooked = self.step('lesson', 'sleeve')
        crooked['id'] = 'crooked'
        crooked['sheet']['axis'] = 18
        self.desk.run('exercise', crooked)
        plan = self.layout(separate=True)
        plan['sheets'][1]['layers'][0]['exercise'] = 'crooked'
        with self.assertRaisesRegex(DeskError, 'falls off'):
            self.desk.run('mount', plan)
        with self.assertRaisesRegex(DeskError, 'unknown'):
            self.desk.run('proof', 'layout')

    def test_stream_lifts_once_per_path_and_reports_pen_budget(self):
        self.load(limit=5)
        pages = self.desk.run('mount', self.layout(separate=True))['sheets']
        instructions = list(csv.DictReader(io.StringIO(pages[1]['instructions'])))
        self.assertEqual([item['action'] for item in instructions].count('lift'), 2)
        self.assertEqual([item['action'] for item in instructions].count('draw'), 5)
        budget = self.desk.run('tool-budget', 'layout', 'reversed')['tools']
        self.assertEqual(budget['trace'], {'pen_down_grid_units': 32, 'lifts': 1})
        self.assertEqual(budget['guide']['lifts'], 1)

    def test_layer_order_is_visible_in_actual_plot(self):
        self.load(limit=5)
        plan = self.layout()
        plan['sheets'][0]['layers'].insert(0, {'exercise': 'sleeve', 'direction': 'paper'})
        page = self.desk.run('mount', plan)['sheets'][0]
        self.assertEqual([row['exercise'] for row in segments(page['instructions'])], ['sleeve', 'sleeve', 'lantern', 'lantern'])
        self.restart()
        proof = self.desk.run('proof', 'layout')
        self.assertEqual(proof['sheets'][0]['vertices'], 17)

    def test_multiple_strokes_must_use_same_sheet_grid(self):
        self.load(limit=5)
        offset = self.step('lesson', 'sleeve')
        offset['id'] = 'offset'
        offset['sheet']['axis'] = 33
        self.desk.run('exercise', offset)
        plan = self.layout()
        plan['sheets'][0]['layers'].append({'exercise': 'offset', 'direction': 'paper'})
        with self.assertRaisesRegex(DeskError, 'share paper coordinates'):
            self.desk.run('mount', plan)
