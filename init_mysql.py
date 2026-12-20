import re

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
import os

load_dotenv()
url = make_url(os.environ['DATABASE_URL'])
if url.get_backend_name() != 'mysql' or not url.database or not re.fullmatch(r'[A-Za-z0-9_]+', url.database):
    raise SystemExit('DATABASE_URL must name a MySQL database using letters, numbers or underscores.')

engine = create_engine(url.set(database='mysql'))
try:
    with engine.begin() as connection:
        connection.execute(text(f'CREATE DATABASE IF NOT EXISTS `{url.database}` CHARACTER SET utf8mb4'))
finally:
    engine.dispose()
print('MySQL database is available. Run flask db upgrade next.')
