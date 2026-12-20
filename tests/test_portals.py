import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from app import create_app
from database import db
from db import query
from models import Role, Subcategory, User


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['MAIL_ENABLED'] = False
        self.client = self.app.test_client()

    def test_portal_pages(self):
        for path in ['/', '/portals', '/student', '/student?tab=issues', '/college', '/reports/new']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, follow_redirects=True).status_code, 200)
        response = self.client.get('/reports/similar?location=Lab%20204')
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.get_json(), list)

    def test_student_workflow_rolled_back(self):
        with self.app.app_context():
            try:
                students = User.query.join(Role, User.role_id == Role.id).filter(Role.name == 'Student').order_by(User.id).all()
                sub = Subcategory.query.first()
                self.assertGreaterEqual(len(students), 2)
                student, supporter = students[:2]
                with patch.object(db.session, 'commit', side_effect=db.session.flush):
                    response = self.client.post(f'/reports/new?student_id={student.id}', data={
                        'reporter_id': student.id, 'subcategory_id': sub.id, 'severity': 'Medium',
                        'title': 'Portal workflow test', 'description': 'Temporary test report', 'location': 'Portal test room',
                    })
                    location = urlsplit(response.headers['Location'])
                    self.assertTrue(location.path.startswith('/student/reports/'))
                    self.assertEqual(parse_qs(location.query)['student_id'], [str(student.id)])
                    report_id = int(location.path.rsplit('/', 1)[1])
                    self.assertEqual(self.client.get(response.headers['Location']).status_code, 200)
                    self.assertEqual(self.client.post(f'/student/issues/{report_id}/upvote',
                                                      data={'student_id': supporter.id}).status_code, 302)
                    votes = query('SELECT COUNT(*) AS total FROM upvotes WHERE report_id=%s', (report_id,), one=True)
                    self.assertEqual(votes['total'], 1)
                    self.client.post(f'/reports/{report_id}/resolve')
                    self.client.post(f'/student/reports/{report_id}/rating', data={'student_id': student.id, 'rating': '4'})
                    rating = query('SELECT rating FROM ratings WHERE report_id=%s', (report_id,), one=True)
                    self.assertEqual(rating['rating'], 4)
                    self.client.post(f'/student/reports/{report_id}/reopen',
                                     data={'student_id': student.id, 'note': 'The problem returned'})
                    status = query('SELECT s.name FROM reports r JOIN statuses s ON s.id=r.status_id WHERE r.id=%s',
                                   (report_id,), one=True)
                    self.assertEqual(status['name'], 'Open')
            finally:
                db.session.rollback()

    def test_sample_seed_rolled_back(self):
        with self.app.app_context():
            try:
                sample = [('Temporary seed workflow', 'Projectors', 'Test lab', 'High', 'Open', True)]
                with patch('seed_database.SAMPLE_REPORTS', sample), patch.object(db.session, 'commit', side_effect=db.session.flush):
                    runner = self.app.test_cli_runner()
                    first = runner.invoke(args=['seed-db'])
                    self.assertEqual(first.exit_code, 0, first.output)
                    second = runner.invoke(args=['seed-db'])
                    self.assertEqual(second.exit_code, 0, second.output)
                    count = query('SELECT COUNT(*) AS total FROM reports WHERE title=%s', ('Temporary seed workflow',), one=True)
                    self.assertEqual(count['total'], 1)
            finally:
                db.session.rollback()


if __name__ == '__main__':
    unittest.main()
