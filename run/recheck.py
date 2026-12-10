#!/usr/bin/env python3
"""Fresh-process re-check of the double-sided class run.

Opens the persistent SQLite libraries created by the CLI sessions in separate
processes, re-reads claims/receipts/stock, repeats the replay claim (must be
idempotent and must not debit sheets twice) and re-attempts the contradicted
claim (must stay blocked).  Writes run/out/restart-recheck.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from shadowfolio.desk import DeskError  # noqa: E402
from shadowfolio.workbench import Workbench  # noqa: E402

RUN = ROOT / 'run'
OUT = RUN / 'out'
OUT.mkdir(parents=True, exist_ok=True)

WEST_REQUEST = {'ticket': 'dual-ticket', 'sitting': 'west-class',
               'cabinet': 'west', 'staff': 'mei', 'at': 43}
WEST_SCOPE = {'lesson': 'lesson', 'cabinet': 'west', 'rig': 'wood-jig', 'take': 'w-two'}


def stock_summary(wb):
    card = wb.run('stock', 'class-stock')
    return {'left': card['left'], 'sheets': card['sheets'], 'usage': card['usage']}


def register_summary(wb):
    rows = wb.run('register', 'dual-ticket')
    return [
        {'sitting': entry['claim']['request']['sitting'],
         'cabinet': entry['claim']['request']['cabinet'],
         'claim_id': entry['claim']['id'],
         'sheet': entry['claim']['sheet'],
         'digest': entry['claim']['digest'],
         'claim_at': entry['claim']['request']['at'],
         'receipt': (None if entry['receipt'] is None else {
             'at': entry['receipt']['at'], 'digest': entry['receipt']['digest'],
             'sheet': entry['receipt']['sheet']})}
        for entry in rows
    ]


def main():
    report = {'process': 'recheck.py', 'databases': {}}

    # --- Main double-box class: both sittings claimed and returned ----------
    main_db = RUN / 'db' / 'main.db'
    wb = Workbench(main_db)
    main_reg = register_summary(wb)
    main_stock = stock_summary(wb)
    main_receipts_ok = []
    for row in main_reg:
        receipt = wb.run('receipt', row['claim_id'])
        main_receipts_ok.append({'claim_id': row['claim_id'], 'at': receipt['at'],
                                 'digest_matches_token': receipt['digest'] == row['digest']})
    main_proof = wb.run('sheet-orientation', 'dual-layout', 'common-lantern')
    report['databases']['main'] = {
        'path': str(main_db), 'register': main_reg, 'stock': main_stock,
        'receipts': main_receipts_ok,
        'chosen_rotate_sheet': {'sheet': 'common-lantern',
                                'all_mirror_invariant': main_proof['all_mirror_invariant'],
                                'strokes': [(s['exercise'], s['stroke'], s['mirror_invariant'])
                                            for s in main_proof['strokes']],
                                'affected_actions': main_proof['affected_actions']},
    }

    # --- Replay A: recheck-other (old take) appended -> west claim survives --
    other_db = RUN / 'db' / 'replay-other.db'
    wb = Workbench(other_db)
    before = stock_summary(wb)
    first_reg = register_summary(wb)
    repeat = wb.run('claim', WEST_REQUEST)  # repeated pickup in a new process
    after = stock_summary(wb)
    repeat_reg = register_summary(wb)
    receipt = wb.run('receipt', repeat['claim']['id'])
    other_review = wb.run('orientation-review', WEST_SCOPE, 43)
    report['databases']['replay-other'] = {
        'path': str(other_db),
        'register_before_repeat': first_reg,
        'repeat_claim_id': repeat['claim']['id'],
        'repeat_matches_stored': repeat['claim']['id'] == first_reg[0]['claim_id'],
        'repeat_drawing_has_lantern_rim': 'move,lantern,rim' in repeat['drawing'],
        'repeat_drawing_has_no_sleeve': 'sleeve' not in repeat['drawing'],
        'receipt': {'at': receipt['at'], 'digest': receipt['digest'], 'sheet': receipt['sheet']},
        'orientation': {'status': other_review['status'],
                        'supported_face': other_review['supported_face'],
                        'recommended_direction': other_review['recommended_direction']},
        'stock_before_repeat': before, 'stock_after_repeat': after,
        'debited_twice': before['usage'] != after['usage'] or before['left'] != after['left'],
        'register_after_repeat': repeat_reg,
    }

    # --- Replay B: recheck-current (same scope contradiction) -> blocked ----
    current_db = RUN / 'db' / 'replay-current.db'
    wb = Workbench(current_db)
    before = stock_summary(wb)
    blocked = None
    try:
        wb.run('claim', WEST_REQUEST)
    except DeskError as exc:
        blocked = {'code': exc.code, 'message': str(exc)}
    after = stock_summary(wb)
    review = wb.run('orientation-review', WEST_SCOPE, 43)
    scan = wb.run('evidence-conflicts', 43)
    report['databases']['replay-current'] = {
        'path': str(current_db),
        'repeat_claim_attempt': blocked,
        'register': register_summary(wb),
        'stock_before_repeat': before, 'stock_after_repeat': after,
        'orientation': {'status': review['status'],
                        'supported_face': review['supported_face'],
                        'affected_images': review['affected_images'],
                        'affected_witnesses': review['affected_witnesses'],
                        'positions': review['positions']},
        'conflicts': scan['conflicts'],
        'scopes_checked': scan['scopes_checked'],
    }

    target = OUT / 'restart-recheck.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
                      encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    print('\n[recheck] wrote', target, file=sys.stderr)


if __name__ == '__main__':
    main()
