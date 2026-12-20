from sqlalchemy import text

from database import db


def get_db():
    return db.session


def statement(sql, params):
    parts = sql.split('%s')
    if len(parts) != len(params) + 1:
        raise ValueError('Query parameter count does not match')
    names = {f'p{i}': value for i, value in enumerate(params)}
    sql = parts[0] + ''.join(f':p{i}{part}' for i, part in enumerate(parts[1:]))
    return text(sql), names


def query(sql, params=(), one=False):
    sql, values = statement(sql, params)
    rows = db.session.execute(sql, values).mappings()
    if one:
        row = rows.first()
        return dict(row) if row else None
    return [dict(row) for row in rows]


def execute(sql, params=()):
    sql, values = statement(sql, params)
    result = db.session.execute(sql, values)
    return result.lastrowid
