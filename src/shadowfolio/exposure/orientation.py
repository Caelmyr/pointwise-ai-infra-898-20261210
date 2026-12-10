"""Paper-orientation reconciliation for one teaching exposure scope.

The three jig marks only report *squared* spacings to the ruler, so a mirror
placement produces an identical ruler report.  The handedness of the raw
marker triangle and the active observer's face endorsement together establish
which observation face the current class is watching.  This module keeps that
cross-check explicit and fails the scope verdict when valid re-checks contradict
one another.

Evidence rules (all enforced here, never by the caller's intuition):

* only records of the exact ``(lesson, cabinet, rig, take)`` scope count;
* only records with ``at <= through`` are visible (future readings cannot
  backfill the current exposure);
* inactive images/witnesses are withdrawn and do not vote;
* an image needs all three valid marks, a non-collapsed triangle and a
  ``clear`` ruler reading before its chirality may vote;
* only active witnesses vote with their endorsed ``face``;
* old takes (for example the previous side-switch test ``w-one``) are different
  scopes and can never settle the current take (``w-two``).

The desk's jig convention follows ``gauge.ruler.specimen``: with the canonical
mark order hinge/pin/notch, ``hinge -> pin`` points along +Y and
``hinge -> notch`` along +X, giving a negative signed cross product.  That
``direct`` handedness is the front observation; the mirrored triangle is the
rear observation.
"""

import json

from ..desk import DeskError, number
from .records import scope as valid_scope

DIRECT = 'direct'
MIRRORED = 'mirrored'
CHIRALITIES = (DIRECT, MIRRORED)
FACES = ('front', 'rear')

#: Geometry handedness implied by the fixed wood-jig mark layout.
FACE_BY_CHIRALITY = {DIRECT: 'front', MIRRORED: 'rear'}
CHIRALITY_BY_FACE = {face: chirality for chirality, face in FACE_BY_CHIRALITY.items()}

STATUS_CONSISTENT = 'consistent'
STATUS_CONTRADICTION = 'contradiction'
STATUS_INSUFFICIENT = 'insufficient'

CONFLICT_CODE = 'evidence-conflict'


def signed_cross(points):
    """Signed area cross of (pin-hinge) x (notch-hinge)."""
    hinge, pin, notch = points
    return ((pin[0] - hinge[0]) * (notch[1] - hinge[1])
            - (pin[1] - hinge[1]) * (notch[0] - hinge[0]))


def chirality_of(image):
    """Return ``(chirality, signed_cross)`` for a raw camera image.

    ``chirality`` is ``None`` when a valid three-mark triangle cannot be read
    and ``'collapsed'`` when the marks are collinear.
    """
    points = {item['mark']: item['point'] for item in image['marks'] if item.get('valid')}
    if set(points) != {'hinge', 'pin', 'notch'}:
        return None, None
    cross = signed_cross([points['hinge'], points['pin'], points['notch']])
    if cross == 0:
        return 'collapsed', 0
    return (DIRECT if cross < 0 else MIRRORED), cross


def orientation_reading(image, ruler):
    """Classify one raw image as an orientation vote or an exclusion."""
    chirality, cross = chirality_of(image)
    row = {
        'image': image['id'], 'at': image['at'], 'active': image['active'],
        'reader': image.get('reader'), 'chirality': chirality,
        'signed_cross': cross, 'ruler_state': None, 'usable': False,
        'supported_face': None,
    }
    if not image['active']:
        row['ruler_state'] = 'withdrawn'
        return row
    if chirality is None:
        row['ruler_state'] = 'partial'
        return row
    if chirality == 'collapsed':
        row['ruler_state'] = 'collapsed'
        return row
    if ruler is not None:
        from ..gauge.ruler import reading as ruler_reading

        gauge_row = ruler_reading(image, ruler)
        row['ruler_state'] = gauge_row['state']
        if gauge_row['state'] != 'clear':
            return row
    row['usable'] = True
    row['supported_face'] = FACE_BY_CHIRALITY[chirality]
    return row


def _cabinet_body(db, cabinet_id):
    row = db.execute('SELECT body FROM cabinets WHERE id=?', (cabinet_id,)).fetchone()
    return json.loads(row['body']) if row is not None else None


def build_review(db, location, through, envelope=None):
    """Reconcile geometry and endorsements for one scope and cutoff."""
    location = valid_scope(location)
    through = number(through, 0, 1_000_000_000)
    if envelope is None:
        from .archive import CameraArchive
        envelope = CameraArchive(db).exact(location, through)

    ruler = None
    try:
        from ..gauge import GaugeBook
        ruler = GaugeBook(db).active_ruler(location['rig'])
    except DeskError:
        ruler = None

    images = [orientation_reading(image, ruler) for image in envelope['images']]
    usable_images = [row for row in images if row['usable']]

    witnesses = [
        {'witness': item['id'], 'at': item['at'], 'active': item['active'],
         'observer': item['observer'], 'face': item['face']}
        for item in envelope['witnesses']
    ]
    active_witnesses = [row for row in witnesses if row['active']]

    geometry_support = {
        face: sorted(row['image'] for row in usable_images if row['supported_face'] == face)
        for face in FACES
    }
    witness_support = {
        face: sorted(row['witness'] for row in active_witnesses if row['face'] == face)
        for face in FACES
    }

    votes = (
        [{'channel': 'geometry', 'face': row['supported_face'], 'record': row['image'], 'at': row['at']}
         for row in usable_images]
        + [{'channel': 'witness', 'face': row['face'], 'record': row['witness'], 'at': row['at']}
           for row in active_witnesses]
    )
    faces_present = sorted({vote['face'] for vote in votes})

    excluded = []
    for row in images:
        if not row['usable']:
            excluded.append({'kind': 'image', 'id': row['image'], 'at': row['at'],
                             'reason': row['ruler_state'] or 'unusable'})
    for row in witnesses:
        if not row['active']:
            excluded.append({'kind': 'witness', 'id': row['witness'], 'at': row['at'],
                             'reason': 'withdrawn'})

    cabinet = _cabinet_body(db, location['cabinet'])
    cabinet_face = cabinet['face'] if cabinet else None
    cabinet_agrees = None
    if cabinet_face is not None and len(faces_present) == 1:
        cabinet_agrees = cabinet_face == faces_present[0]

    if not votes:
        status = STATUS_INSUFFICIENT
        supported_face = None
        recommended_direction = None
        positions = []
    elif len(faces_present) > 1:
        status = STATUS_CONTRADICTION
        supported_face = None
        recommended_direction = None
        positions = []
        for face in FACES:
            positions.append({
                'face': face,
                'geometry_images': geometry_support[face],
                'witnesses': witness_support[face],
                'records': sorted(
                    [vote['record'] for vote in votes if vote['face'] == face],
                ),
            })
    else:
        status = STATUS_CONSISTENT
        supported_face = faces_present[0]
        recommended_direction = 'paper' if supported_face == 'front' else 'reverse'
        positions = [{
            'face': supported_face,
            'geometry_images': geometry_support[supported_face],
            'witnesses': witness_support[supported_face],
            'records': sorted(vote['record'] for vote in votes),
        }]

    affected_images = sorted(row['image'] for row in usable_images) if status == STATUS_CONTRADICTION else []
    affected_witnesses = sorted(row['witness'] for row in active_witnesses) if status == STATUS_CONTRADICTION else []

    return {
        'scope': location,
        'through': through,
        'ruler': ruler.id if ruler is not None else None,
        'convention': {'direct': 'front', 'mirrored': 'rear'},
        'status': status,
        'supported_face': supported_face,
        'recommended_direction': recommended_direction,
        'cabinet': {'id': cabinet['id'], 'label': cabinet['label'], 'face': cabinet_face} if cabinet else None,
        'cabinet_face': cabinet_face,
        'cabinet_agrees': cabinet_agrees,
        'images': images,
        'witnesses': witnesses,
        'geometry_support': geometry_support,
        'witness_support': witness_support,
        'positions': positions,
        'excluded': excluded,
        'affected_images': affected_images,
        'affected_witnesses': affected_witnesses,
        'lessons': sorted({location['lesson']}),
    }


def compact_review(review):
    """Small deterministic verdict embedded in handoff responses."""
    return {
        'status': review['status'],
        'supported_face': review['supported_face'],
        'recommended_direction': review['recommended_direction'],
        'cabinet_face': review['cabinet_face'],
        'cabinet_agrees': review['cabinet_agrees'],
        'geometry_support': review['geometry_support'],
        'witness_support': review['witness_support'],
        'affected_images': review['affected_images'],
        'affected_witnesses': review['affected_witnesses'],
    }


def conflict_message(review):
    """Human-readable, traceable guard message for the claim entry."""
    scope = review['scope']
    descriptions = []
    for position in review['positions']:
        geometry = ','.join(position['geometry_images']) or '-'
        notes = ','.join(position['witnesses']) or '-'
        descriptions.append(f"观察面 {position['face']}（几何读数 {geometry}；签注 {notes}）")
    return (
        f"同一曝光范围 {scope['lesson']}/{scope['cabinet']}/{scope['rig']}/{scope['take']} "
        f"在截止 {review['through']} 前的有效复测支持互相矛盾的纸面朝向："
        + '；'.join(descriptions)
        + f"。受影响曝光记录 images={','.join(review['affected_images'])} "
        f"witnesses={','.join(review['affected_witnesses'])}；"
        "请先用 orientation-review/evidence-conflicts 与 surveys-compare 核查受影响曝光和课程，"
        "矛盾消解前领取入口不发放该范围的描线片"
    )


def conflict_scan(db, through=1_000_000_000, lesson=None, cabinet=None):
    """Scan every indexed exposure scope and return the contradictory ones."""
    from ..desk import key

    through = number(through, 0, 1_000_000_000)
    if lesson is not None:
        lesson = key(lesson)
    if cabinet is not None:
        cabinet = key(cabinet)
    rows = db.execute(
        '''SELECT DISTINCT lesson, cabinet, rig, take FROM exposure_index
           ORDER BY lesson, cabinet, rig, take''',
    ).fetchall()
    conflicts = []
    checked = 0
    for row in rows:
        location = {'lesson': row['lesson'], 'cabinet': row['cabinet'],
                    'rig': row['rig'], 'take': row['take']}
        if lesson is not None and location['lesson'] != lesson:
            continue
        if cabinet is not None and location['cabinet'] != cabinet:
            continue
        checked += 1
        review = build_review(db, location, through)
        if review['status'] == STATUS_CONTRADICTION:
            conflicts.append({
                'scope': review['scope'],
                'lesson': review['scope']['lesson'],
                'cabinet': review['scope']['cabinet'],
                'take': review['scope']['take'],
                'status': review['status'],
                'positions': review['positions'],
                'affected_images': review['affected_images'],
                'affected_witnesses': review['affected_witnesses'],
                'excluded': review['excluded'],
                'cabinet_face': review['cabinet_face'],
            })
    return {'through': through, 'scopes_checked': checked, 'conflicts': conflicts}
