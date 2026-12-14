"""Canonical, inert receipt data. No network, execution, or authentication.

Adapted from the Nexus coordination admission rehearsal's bounded JSON helpers.
The caller supplies labels; a digest binds bytes, not a person's identity.
"""
import hashlib
import json
import re

MAX_BYTES = 8192
HEX = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}', re.ASCII)
SHA = re.compile(r'[0-9a-f]{64}', re.ASCII)
IDENT = re.compile(r'[a-z0-9][a-z0-9-]{0,47}', re.ASCII)

class Rejected(ValueError):
    pass


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejected('duplicate field')
        result[key] = value
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=True,
                       separators=(',', ':'), allow_nan=False) + '\n').encode('ascii')


def ident(value):
    if type(value) is not str or not IDENT.fullmatch(value):
        raise Rejected('expected identifier: 1-48 lowercase letters, digits or hyphens')
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Rejected(f'expected integer {low}..{high}')
    return value


def text(value, maximum):
    if type(value) is not str or not value.strip() or len(value) > maximum or any(ord(c) < 32 and c not in '\n\t' for c in value):
        raise Rejected(f'expected nonempty text up to {maximum} characters')
    return value


def candidate(value):
    if type(value) is not str or not HEX.fullmatch(value):
        raise Rejected('expected 40- or 64-character lowercase hex candidate identifier')
    return value


def sha256(value):
    if type(value) is not str or not SHA.fullmatch(value):
        raise Rejected('expected SHA-256 hex digest')
    return value


def decode(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise Rejected('invalid receipt size or type')
    try:
        obj = json.loads(raw.decode('ascii'), object_pairs_hook=_pairs,
                         parse_constant=lambda _: (_ for _ in ()).throw(Rejected('nonfinite value')))
        if type(obj) is not dict or canonical(obj) != raw:
            raise Rejected('expected canonical object')
        return obj
    except (UnicodeError, TypeError, RecursionError, ValueError) as exc:
        raise Rejected('invalid canonical receipt') from exc


def delivery(task, attempt, owner, build, passed, total):
    ident(task); ident(owner); integer(attempt, 1, 10000); candidate(build)
    integer(total, 0, 100000); integer(passed, 0, total)
    return {'schema': 1, 'kind': 'delivery', 'task': task, 'attempt': attempt,
            'owner': owner, 'candidate': build, 'tests_passed': passed, 'tests_total': total}


def review(task, attempt, reviewer, build, delivery_sha, verdict, note):
    ident(task); ident(reviewer); integer(attempt, 1, 10000); candidate(build); sha256(delivery_sha)
    if verdict not in ('PASS', 'REVISE', 'BLOCKED'):
        raise Rejected('invalid review verdict')
    text(note, 1000)
    obj = {'schema': 1, 'kind': 'review', 'task': task, 'attempt': attempt,
           'reviewer': reviewer, 'candidate': build, 'delivery_sha256': delivery_sha,
           'verdict': verdict, 'note': note}
    if len(canonical(obj)) > MAX_BYTES:
        raise Rejected('review receipt too large')
    return obj
