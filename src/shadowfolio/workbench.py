from . import artwork, booking, edition, exposure, folio, gauge, handoff
from .desk import Desk, DeskError


ACTIONS = {
    'exercise': (folio.CabinetBook, 'write_sheet', True),
    'cabinet': (folio.CabinetBook, 'write_lamp', True),
    'receive': (folio.CabinetBook, 'receive', True),
    'stock': (folio.CabinetBook, 'stock', False),
    'find-stock': (folio.CabinetBook, 'find_clear', False),
    'catalog': (folio.CabinetBook, 'catalog', False),
    'capture': (exposure.CameraArchive, 'register', True),
    'transfer': (exposure.CameraArchive, 'load_transfer', True),
    'export-capture': (exposure.CameraArchive, 'dump', False),
    'capture-evidence': (exposure.CameraArchive, 'exact', False),
    'orientation-review': (exposure.CameraArchive, 'orientation_review', False),
    'evidence-conflicts': (exposure.CameraArchive, 'conflicts', False),
    'custody': (exposure.CameraArchive, 'custody', False),
    'timeline': (exposure.CameraArchive, 'timeline', False),
    'witnessed-by': (exposure.CameraArchive, 'witnessed_by', False),
    'ruler': (gauge.GaugeBook, 'file_ruler', True),
    'survey': (gauge.GaugeBook, 'survey', True),
    'surveys-compare': (gauge.GaugeBook, 'repeat', False),
    'survey-result': (gauge.GaugeBook, 'result', False),
    'ruler-profiles': (gauge.GaugeBook, 'profiles', False),
    'mount': (artwork.DrawingDesk, 'mount', True),
    'proof': (artwork.DrawingDesk, 'proof', False),
    'preview': (artwork.DrawingDesk, 'preview', False),
    'tool-budget': (artwork.DrawingDesk, 'controller_budget', False),
    'sheet-orientation': (artwork.DrawingDesk, 'sheet_orientation_proof', False),
    'schedule': (booking.LampCalendar, 'schedule', True),
    'itinerary': (booking.LampCalendar, 'itinerary', False),
    'vacancies': (booking.LampCalendar, 'vacancies', False),
    'find-rotation': (booking.LampCalendar, 'find_rotation', False),
    'day-summary': (booking.LampCalendar, 'day_summary', False),
    'authorize': (edition.TransparencyPress, 'authorize', True),
    'estimate': (edition.TransparencyPress, 'estimate', False),
    'ticket': (edition.TransparencyPress, 'get', False),
    'coverage': (edition.TransparencyPress, 'coverage', False),
    'editions': (edition.TransparencyPress, 'editions', False),
    'docket': (edition.TransparencyPress, 'docket', False),
    'claim': (handoff.PickUpCounter, 'claim', True),
    'reload': (handoff.PickUpCounter, 'reload_plot', False),
    'return': (handoff.PickUpCounter, 'return_sheet', True),
    'receipt': (handoff.PickUpCounter, 'read_receipt', False),
    'register': (handoff.PickUpCounter, 'register', False),
    'board': (handoff.PickUpCounter, 'advance_board', False),
    'shift-totals': (handoff.PickUpCounter, 'shift_totals', False),
    'cabinet-log': (handoff.PickUpCounter, 'cabinet_log', False),
}


class Workbench:
    def __init__(self, filename):
        self.desk = Desk(filename)
        self.initialize()

    def initialize(self):
        with self.desk.connect(write=True) as db:
            for module in (folio, exposure, gauge, artwork, booking, edition, handoff):
                for statement in module.SCHEMA:
                    db.execute(statement)

    def run(self, action, *items):
        if action not in ACTIONS:
            raise DeskError('action', 'unknown workbench action')
        factory, method, write = ACTIONS[action]
        with self.desk.connect(write=write) as db:
            return getattr(factory(db), method)(*items)
