from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from shadowfolio.session import interpret, read_document
from shadowfolio.workbench import Workbench

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


class DeskCase(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'class.db'
        self.desk = Workbench(self.path)

    def load(self, name='lesson', limit=None):
        value = read_document(FIXTURES / f'{name}.json')
        if limit is not None:
            value['operations'] = value['operations'][:limit]
        return interpret(self.desk, value)

    def step(self, fixture, label):
        session = read_document(FIXTURES / f'{fixture}.json')
        return deepcopy(next(step['args'][0] for step in session['operations'] if step['as'] == label))

    def class_plan(self, mode='rotate'):
        east = self.step('lesson', 'east-gauge')['scope']
        west = self.step('lesson', 'west-gauge')['scope']
        return {'id': 'lesson', 'mode': mode, 'sittings': [
            {'id': 'east-class', 'scope': east, 'begin': 30, 'end': 40, 'survey': 'east-gauge'},
            {'id': 'west-class', 'scope': west, 'begin': 40, 'end': 50, 'survey': 'west-gauge'},
        ]}

    def layout(self, separate=False):
        layers = [{'exercise': 'lantern', 'direction': 'paper'}]
        pages = [{'id': 'common', 'layers': layers}]
        if separate:
            pages.append({'id': 'reversed', 'layers': [{'exercise': 'sleeve', 'direction': 'reverse'}]})
        return {'id': 'layout', 'title': '习作', 'sheets': pages}

    def order(self, separate=False):
        return {'id': 'ticket', 'lesson': 'lesson', 'layout': 'layout', 'lot': 'class-stock', 'operator': '梅',
                'issued': 21, 'assignments': {'east-class': 'common',
                                             'west-class': 'reversed' if separate else 'common'}}

    def print_lesson(self, separate=False):
        self.load()
        self.desk.run('schedule', self.class_plan('dedicated' if separate else 'rotate'))
        self.desk.run('mount', self.layout(separate))
        return self.desk.run('authorize', self.order(separate))

    def claim(self, cabinet='east', at=None, staff='mei'):
        return {'ticket': 'ticket', 'sitting': f'{cabinet}-class', 'cabinet': cabinet, 'staff': staff,
                'at': (33 if cabinet == 'east' else 43) if at is None else at}

    def give_back(self, received, at):
        token = received['claim']
        return self.desk.run('return', {'claim': token['id'], 'digest': token['digest'], 'at': at})

    def restart(self):
        self.desk = Workbench(self.path)
