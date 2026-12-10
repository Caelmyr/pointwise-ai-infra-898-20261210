import re

from ..desk import DeskError, key, number, record


def claim_form(value):
    record(value, 'ticket', 'sitting', 'cabinet', 'staff', 'at')
    return {**{name: key(value[name]) for name in ('ticket', 'sitting', 'cabinet', 'staff')},
            'at': number(value['at'], 0, 1_000_000_000)}


def receipt_form(value):
    record(value, 'claim', 'digest', 'at')
    digest = value['digest']
    if not isinstance(digest, str) or re.fullmatch(r'[0-9a-f]{64}', digest) is None:
        raise DeskError('digest', 'receipt needs the printed sheet digest')
    return {'claim': key(value['claim']), 'digest': digest, 'at': number(value['at'], 0, 1_000_000_000)}


def pickup(request, destination):
    if destination['cabinet'] != request['cabinet']:
        raise DeskError('cabinet', 'the sheet was assigned to a different lamp')
    if not destination['begin'] <= request['at'] < destination['end']:
        raise DeskError('window', 'the lamp is outside its pickup window')


def acknowledgement(request, token):
    if request['digest'] != token['digest']:
        raise DeskError('digest', 'receipt points to a different drawing')
    if not token['request']['at'] <= request['at'] <= token['return_by']:
        raise DeskError('window', 'receipt time is outside the sitting')
    return {'claim': request['claim'], 'digest': request['digest'], 'at': request['at'],
            'sitting': token['request']['sitting'], 'cabinet': token['request']['cabinet'],
            'ticket': token['request']['ticket'], 'sheet': token['sheet']}


def claim_row(claim_id, request, destination):
    return {'id': claim_id, 'request': request, 'sheet': destination['sheet'],
            'digest': destination['digest'], 'return_by': destination['end']}


def status(ticket, register, now):
    now = number(now, 0, 1_000_000_000)
    recorded = {entry['claim']['request']['sitting']: entry for entry in register}
    out = []
    for sitting in ticket['sittings']:
        entry = recorded.get(sitting['sitting'])
        level = 'awaiting-pickup'
        claim_id = None
        if entry:
            claim_id = entry['claim']['id']
            if entry['receipt']:
                level = 'returned'
            else:
                level = 'overdue' if now >= sitting['end'] else 'in-cabinet'
        elif now >= sitting['end']:
            level = 'missed'
        elif now < sitting['begin']:
            level = 'scheduled'
        out.append({'sitting': sitting['sitting'], 'cabinet': sitting['cabinet'], 'sheet': sitting['sheet'],
                    'claim': claim_id, 'state': level, 'end': sitting['end']})
    return out


def deliver_owned(counter, claim_id, cabinet_id, now):
    token = counter.token(claim_id)
    who = token['request']
    if who['cabinet'] != key(cabinet_id):
        raise DeskError('cabinet', 'that cabinet does not hold the pickup')
    now = number(now, 0, 1_000_000_000)
    if not who['at'] <= now < token['return_by']:
        raise DeskError('window', 'the lamp pickup is no longer active')
    if counter.has_return(claim_id):
        raise DeskError('returned', 'the transparency has been returned')
    _, page = counter.press.delivery(who['ticket'], who['sitting'])
    return {'id': token['id'], 'digest': token['digest'], 'drawing': page['instructions']}


def count_states(lines):
    total = {}
    for item in lines:
        state = item['state']
        total[state] = total.get(state, 0) + 1
    return total
