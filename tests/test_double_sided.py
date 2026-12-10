from pathlib import Path

from desk_case import DeskCase, FIXTURES
from shadowfolio.desk import DeskError
from shadowfolio.session import interpret, read_document
from shadowfolio.workbench import Workbench


def west_scope():
    return {'lesson': 'lesson', 'cabinet': 'west', 'rig': 'wood-jig', 'take': 'w-two'}


def east_scope():
    return {'lesson': 'lesson', 'cabinet': 'east', 'rig': 'wood-jig', 'take': 'e-two'}


class TestOrientationReconciliation(DeskCase):
    def test_identical_ruler_reports_support_opposite_west_faces(self):
        self.load('lesson')
        lesson_review = self.desk.run('orientation-review', west_scope(), 18)
        self.assertEqual(lesson_review['status'], 'consistent')
        self.assertEqual(lesson_review['supported_face'], 'rear')
        self.assertEqual(lesson_review['recommended_direction'], 'reverse')
        self.assertTrue(lesson_review['cabinet_agrees'])
        lesson_report = self.desk.run('survey-result', 'west-gauge')
        self.assertEqual(lesson_report['state'], 'clear')
        self.assertEqual(lesson_report['peak_error'], 0)
        self.assertEqual(lesson_report['readings'][0]['squares'],
                         {'hinge-pin': 16, 'hinge-notch': 9, 'pin-notch': 25})

        control = Workbench(self.path.with_name('lesson-control.db'))
        interpret(control, read_document(FIXTURES / 'lesson-control.json'))
        control_review = control.run('orientation-review', west_scope(), 18)
        self.assertEqual(control_review['status'], 'consistent')
        self.assertEqual(control_review['supported_face'], 'front')
        self.assertEqual(control_review['recommended_direction'], 'paper')
        self.assertFalse(control_review['cabinet_agrees'])
        control_report = control.run('survey-result', 'west-gauge')
        self.assertEqual(control_report['readings'][0]['squares'],
                         lesson_report['readings'][0]['squares'])
        self.assertEqual(control_report['peak_error'], lesson_report['peak_error'])
        self.assertNotEqual(control_report['exposure_digest'], lesson_report['exposure_digest'])
        self.assertEqual(control_review['images'][0]['chirality'], 'direct')
        self.assertEqual(lesson_review['images'][0]['chirality'], 'mirrored')

    def test_east_front_orientation_matches_cabinet(self):
        self.load('lesson')
        review = self.desk.run('orientation-review', east_scope(), 18)
        self.assertEqual((review['status'], review['supported_face']), ('consistent', 'front'))
        self.assertEqual(review['recommended_direction'], 'paper')
        self.assertTrue(review['cabinet_agrees'])

    def test_other_take_recheck_corroborates_old_scope_without_touching_current(self):
        self.load('lesson')
        self.load('recheck-other')
        current = self.desk.run('orientation-review', west_scope(), 43)
        self.assertEqual((current['status'], current['supported_face']), ('consistent', 'rear'))
        old = self.desk.run('orientation-review', {**west_scope(), 'take': 'w-one'}, 43)
        self.assertEqual(old['status'], 'consistent')
        self.assertEqual(old['supported_face'], 'front')
        self.assertEqual(old['geometry_support']['front'], ['offtake-camera', 'west-old-a'])
        self.assertEqual(old['witness_support']['front'], ['offtake-note', 'west-old-note'])
        self.assertEqual(self.desk.run('evidence-conflicts', 43)['conflicts'], [])

    def test_current_scope_recheck_is_a_traceable_contradiction(self):
        self.load('lesson')
        self.load('recheck-current')
        review = self.desk.run('orientation-review', west_scope(), 43)
        self.assertEqual(review['status'], 'contradiction')
        self.assertIsNone(review['supported_face'])
        self.assertEqual(set(review['affected_images']), {'west-a', 'onscope-camera'})
        self.assertEqual(set(review['affected_witnesses']), {'west-note', 'onscope-note'})
        faces = {position['face']: position for position in review['positions']}
        self.assertEqual(faces['rear']['geometry_images'], ['west-a'])
        self.assertEqual(faces['front']['geometry_images'], ['onscope-camera'])

        scan = self.desk.run('evidence-conflicts', 43)
        self.assertEqual(scan['scopes_checked'], 3)
        self.assertEqual(len(scan['conflicts']), 1)
        conflict = scan['conflicts'][0]
        self.assertEqual(conflict['lesson'], 'lesson')
        self.assertEqual(conflict['cabinet'], 'west')
        self.assertEqual(conflict['take'], 'w-two')
        self.assertEqual(set(conflict['affected_images']), {'west-a', 'onscope-camera'})

    def test_cutoff_excludes_records_that_have_not_happened(self):
        self.load('lesson')
        self.load('recheck-current')
        early = self.desk.run('orientation-review', west_scope(), 18)
        self.assertEqual(early['status'], 'consistent')
        self.assertEqual(early['supported_face'], 'rear')
        self.assertEqual([row['image'] for row in early['images']], ['west-a'])
        late = self.desk.run('orientation-review', west_scope(), 22)
        self.assertEqual(late['status'], 'consistent')
        self.assertEqual([row['image'] for row in late['images']], ['west-a'])

    def test_inactive_and_partial_records_do_not_vote(self):
        self.load('lesson')
        scope = west_scope()
        self.desk.run('capture', {'images': [
            {'id': 'dead-shot', 'scope': scope, 'at': 20, 'active': False, 'reader': 'scanner',
             'marks': [
                 {'mark': 'hinge', 'point': [19, 37], 'valid': True},
                 {'mark': 'pin', 'point': [19, 41], 'valid': True},
                 {'mark': 'notch', 'point': [22, 37], 'valid': True}]},
            {'id': 'partial-shot', 'scope': scope, 'at': 21, 'active': True, 'reader': 'scanner',
             'marks': [
                 {'mark': 'hinge', 'point': [19, 37], 'valid': True},
                 {'mark': 'pin', 'point': [19, 41], 'valid': True},
                 {'mark': 'notch', 'point': [22, 37], 'valid': False}]},
        ], 'witnesses': [
            {'id': 'dead-note', 'scope': scope, 'at': 22, 'active': False,
             'observer': 'mei', 'face': 'front'},
        ]})
        review = self.desk.run('orientation-review', scope, 25)
        self.assertEqual(review['status'], 'consistent')
        self.assertEqual(review['supported_face'], 'rear')
        excluded = {(row['kind'], row['id'], row['reason']) for row in review['excluded']}
        self.assertIn(('image', 'dead-shot', 'withdrawn'), excluded)
        self.assertIn(('image', 'partial-shot', 'partial'), excluded)
        self.assertIn(('witness', 'dead-note', 'withdrawn'), excluded)


class TestClaimOrientationGate(DeskCase):
    def test_other_scope_recheck_still_allows_the_original_rotation_claim(self):
        self.print_lesson()
        self.load('recheck-other')
        received = self.desk.run('claim', self.claim('west'))
        self.assertIn('move,lantern,rim', received['drawing'])
        self.assertNotIn('sleeve', received['drawing'])
        self.assertEqual(received['orientation']['status'], 'consistent')
        self.assertEqual(received['orientation']['supported_face'], 'rear')
        self.give_back(received, 47)
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 1)

        self.restart()
        repeat = self.desk.run('claim', self.claim('west'))
        self.assertEqual(repeat['claim']['id'], received['claim']['id'])
        self.assertEqual(repeat['drawing'], received['drawing'])
        self.assertEqual(self.desk.run('receipt', received['claim']['id'])['at'], 47)
        self.assertEqual(self.desk.run('stock', 'class-stock')['usage'],
                         [{'ticket': 'ticket', 'amount': 1}])

    def test_current_contradiction_blocks_the_claim_and_keeps_books_clean(self):
        self.print_lesson()
        self.load('recheck-current')
        with self.assertRaisesRegex(DeskError, 'evidence-conflict|矛盾') as failure:
            self.desk.run('claim', self.claim('west'))
        self.assertEqual(failure.exception.code, 'evidence-conflict')
        self.assertIn('onscope-camera', str(failure.exception))
        self.assertIn('west-a', str(failure.exception))
        self.assertEqual(self.desk.run('register', 'ticket'), [])
        stock = self.desk.run('stock', 'class-stock')
        self.assertEqual((stock['left'], stock['usage']), (1, [{'ticket': 'ticket', 'amount': 1}]))

        self.restart()
        with self.assertRaises(DeskError) as again:
            self.desk.run('claim', self.claim('west'))
        self.assertEqual(again.exception.code, 'evidence-conflict')
        self.assertEqual(self.desk.run('register', 'ticket'), [])
        self.assertEqual(self.desk.run('stock', 'class-stock')['left'], 1)

    def test_east_claim_is_not_blocked_by_west_scope_contradiction(self):
        self.print_lesson()
        self.load('recheck-current')
        east = self.desk.run('claim', self.claim('east'))
        self.assertIn('move,lantern,rim', east['drawing'])
        self.assertEqual(east['orientation']['status'], 'consistent')
        self.give_back(east, 40)
        self.assertEqual(self.desk.run('receipt', east['claim']['id'])['at'], 40)


class TestDrawingOrientationProof(DeskCase):
    def test_lantern_rotation_stream_has_no_mirror_sensitive_action(self):
        self.print_lesson()
        proof = self.desk.run('sheet-orientation', 'layout', 'common')
        self.assertTrue(proof['all_mirror_invariant'])
        self.assertEqual([(stroke['exercise'], stroke['stroke']) for stroke in proof['strokes']],
                         [('lantern', 'rim'), ('lantern', 'wick')])
        self.assertEqual(proof['affected_actions'], [])

    def test_cuff_stream_is_orientation_sensitive(self):
        self.load()
        plan = self.layout(separate=True)
        plan['id'] = 'sleeve-layout'
        self.desk.run('mount', plan)
        proof = self.desk.run('sheet-orientation', 'sleeve-layout', 'reversed')
        self.assertFalse(proof['all_mirror_invariant'])
        self.assertEqual({item['stroke'] for item in proof['affected_actions']}, {'cuff', 'elbow'})

    def test_proof_parses_the_same_stream_the_claim_delivers(self):
        self.print_lesson()
        received = self.desk.run('claim', self.claim('east'))
        proof = self.desk.run('sheet-orientation', 'layout', 'common')
        self.assertEqual(proof['digest'], received['claim']['digest'])
        self.assertTrue(proof['all_mirror_invariant'])
