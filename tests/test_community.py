import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from app import create_app
from community_data import notice_state
from database import db
from db import query
from models import Role, Subcategory, User


class CommunityTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['MAIL_ENABLED'] = False
        self.client = self.app.test_client()

    def test_notice_states(self):
        now = datetime.now()
        notice = {'starts_at': now - timedelta(hours=1), 'expected_end_at': now + timedelta(hours=1), 'ended_at': None}
        self.assertEqual(notice_state(notice, now), 'Active')
        notice['expected_end_at'] = now - timedelta(minutes=1)
        self.assertEqual(notice_state(notice, now), 'Update due')
        notice['starts_at'] = now + timedelta(hours=1)
        self.assertEqual(notice_state(notice, now), 'Scheduled')
        notice['ended_at'] = now
        self.assertEqual(notice_state(notice, now), 'Cancelled')

    def test_pages(self):
        for path in ['/student/notices', '/college/notices', '/college/notices/new', '/college', '/student']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_notice_and_conversation_rolled_back(self):
        with self.app.app_context():
            try:
                users = {r.name: User.query.filter_by(role_id=r.id).order_by(User.id).first()
                         for r in Role.query.all()}
                student, admin = users['Student'], users['Admin']
                sub = Subcategory.query.first()
                now = datetime.now().replace(second=0, microsecond=0)
                with patch.object(db.session, 'commit', side_effect=db.session.flush):
                    response = self.client.post('/reports/new', data={
                        'reporter_id': student.id, 'subcategory_id': sub.id, 'severity': 'Medium',
                        'title': 'Community test report', 'description': 'Temporary report', 'location': 'Lab test',
                    })
                    report_id = int(urlsplit(response.headers['Location']).path.rsplit('/', 1)[1])
                    form = {'title': 'Test service notice', 'location': 'Lab test', 'details': 'Planned repair',
                            'workaround': 'Use the next lab', 'created_by': admin.id, 'report_id': report_id,
                            'starts_at': now.strftime('%Y-%m-%dT%H:%M'),
                            'expected_end_at': (now + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')}
                    self.assertEqual(self.client.post('/college/notices/new', data=form).status_code, 302)
                    notice = query('SELECT id FROM service_notices WHERE title=%s', ('Test service notice',), one=True)
                    self.assertIsNotNone(notice)
                    self.assertEqual(self.client.get(f'/college/notices/{notice["id"]}/edit').status_code, 200)
                    self.assertEqual(self.client.post(f'/college/notices/{notice["id"]}/end').status_code, 302)
                    self.assertEqual(self.client.post(f'/reports/{report_id}/messages',
                                                      data={'author_id': admin.id, 'message': 'Technician scheduled.'}).status_code, 302)
                    self.assertEqual(self.client.post(f'/student/reports/{report_id}/messages',
                                                      data={'student_id': student.id, 'message': 'Lab is in use until noon.'}).status_code, 302)
                    messages = query('SELECT id FROM report_messages WHERE report_id=%s', (report_id,))
                    self.assertEqual(len(messages), 2)
                    notice_count = query('SELECT COUNT(*) AS total FROM notifications WHERE report_id=%s AND user_id=%s',
                                         (report_id, student.id), one=True)['total']
                    self.assertEqual(notice_count, 1)
                    self.assertEqual(self.client.get(f'/reports/{report_id}').status_code, 200)
                    self.assertEqual(self.client.get(f'/student/reports/{report_id}?student_id={student.id}').status_code, 200)
            finally:
                db.session.rollback()


if __name__ == '__main__':
    unittest.main()
