import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import inspect

from app import create_app
from database import db
from models import Role, Subcategory, User


class MySQLReadTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['MAIL_ENABLED'] = False
        self.client = self.app.test_client()

    def test_tables(self):
        with self.app.app_context():
            tables = set(inspect(db.engine).get_table_names())
        self.assertTrue({'users', 'roles', 'reports', 'report_attachments', 'worker_assignments',
                         'upvotes', 'ratings', 'notifications', 'sla_policies'} <= tables)

    def test_pages(self):
        for path in ['/dashboard', '/reports/new', '/tracking', '/worker', '/reports/export.csv']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_report_workflow_rolled_back(self):
        with self.app.app_context():
            try:
                student = User.query.join(Role, User.role_id == Role.id).filter(Role.name == 'Student').first()
                worker = User.query.join(Role, User.role_id == Role.id).filter(Role.name == 'Worker').first()
                sub = Subcategory.query.first()
                with patch.object(db.session, 'commit', side_effect=db.session.flush):
                    response = self.client.post('/reports/new', data={
                        'reporter_id': student.id, 'subcategory_id': sub.id, 'severity': 'Medium',
                        'title': 'Workflow test', 'description': 'Temporary test record', 'location': 'Test room',
                    })
                    report_id = int(urlsplit(response.headers['Location']).path.rsplit('/', 1)[1])
                    self.assertEqual(self.client.post(f'/reports/{report_id}/assign',
                                                      data={'worker_id': worker.id}).status_code, 302)
                    self.assertEqual(self.client.post(f'/reports/{report_id}/progress',
                                                      data={'note': 'Completed', 'completed': 'on'}).status_code, 302)
                    self.assertEqual(self.client.post(f'/reports/{report_id}/resolve').status_code, 302)
                    self.assertEqual(self.client.post(f'/reports/{report_id}/rating',
                                                      data={'rating': 5}).status_code, 302)
                    self.assertEqual(self.client.get(f'/reports/{report_id}').status_code, 200)
            finally:
                db.session.rollback()


if __name__ == '__main__':
    unittest.main()
