import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class DeskError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def key(value):
    if not isinstance(value, str) or re.fullmatch(r'[a-z][a-z0-9-]{0,47}', value) is None:
        raise DeskError('key', 'expected a lowercase desk identifier')
    return value


def text(value, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise DeskError('text', 'expected a printable label')
    return value


def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise DeskError('range', f'expected an integer in {low}..{high}')
    return value


def flag(value):
    if type(value) is not bool:
        raise DeskError('flag', 'expected a boolean')
    return value


def choice(value, options):
    if value not in options:
        raise DeskError('choice', f'expected one of {", ".join(options)}')
    return value


def record(value, *fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise DeskError('fields', f'expected fields {", ".join(fields)}')
    return value


def listing(value, minimum=1, maximum=128):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise DeskError('list', f'expected {minimum}..{maximum} entries')
    return value


def unique(values, label):
    if len(set(values)) != len(values):
        raise DeskError('duplicate', f'duplicate {label}')
    return values


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(encode(value).encode('utf-8')).hexdigest()


def rows(cursor):
    return [dict(entry) for entry in cursor]


def required(cursor, label):
    row = cursor.fetchone()
    if row is None:
        raise DeskError('missing', label)
    return row


def keep(db, table, value, label):
    current = db.execute(f'SELECT body FROM {table} WHERE id=?', (value['id'],)).fetchone()
    body = encode(value)
    if current is None:
        db.execute(f'INSERT INTO {table}(id,body) VALUES(?,?)', (value['id'], body))
    elif current['body'] != body:
        raise DeskError('conflict', f'{label} already has different contents')
    return value


class Desk:
    def __init__(self, filename):
        self.filename = Path(filename)
        self.filename.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self, *, write=False):
        db = sqlite3.connect(self.filename, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
