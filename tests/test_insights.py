import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from app import create_app
from database import db
from db import query
from models import Role, Subcategory, User


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['MAIL_ENABLED'] = False
        self.client = self.app.test_client()

    def test_insight_pages(self):
        for path in ['/college', '/student/followed', '/student/notifications']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_follow_notifications_rolled_back(self):
        with self.app.app_context():
            try:
                students = User.query.join(Role, User.role_id == Role.id).filter(Role.name == 'Student').order_by(User.id).all()
                self.assertGreaterEqual(len(students), 2)
                owner, follower = students[:2]
                sub = Subcategory.query.first()
                with patch.object(db.session, 'commit', side_effect=db.session.flush):
                    response = self.client.post(f'/reports/new?student_id={owner.id}', data={
                        'reporter_id': owner.id, 'subcategory_id': sub.id, 'severity': 'Medium',
                        'title': 'Notification workflow test', 'description': 'Temporary report', 'location': 'Test room',
                    })
                    report_id = int(urlsplit(response.headers['Location']).path.rsplit('/', 1)[1])
                    self.client.post(f'/student/issues/{report_id}/upvote', data={'student_id': follower.id})
                    self.client.post(f'/reports/{report_id}/resolve')
                    notices = query('SELECT id,user_id,read_at FROM notifications WHERE report_id=%s', (report_id,))
                    self.assertEqual({n['user_id'] for n in notices}, {owner.id, follower.id})
                    self.assertEqual(len(notices), 2)
                    notice = next(n for n in notices if n['user_id'] == follower.id)
                    self.assertEqual(self.client.get(f'/student/followed?student_id={follower.id}').status_code, 200)
                    response = self.client.post(f"/student/notifications/{notice['id']}/open", data={'student_id': follower.id})
                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(self.client.get(response.headers['Location']).status_code, 200)
                    read = query('SELECT read_at FROM notifications WHERE id=%s', (notice['id'],), one=True)
                    self.assertIsNotNone(read['read_at'])
                    self.client.post(f'/student/issues/{report_id}/unfollow', data={'student_id': follower.id})
                    self.assertEqual(self.client.get(response.headers['Location']).status_code, 200)
                    self.client.post('/student/notifications/read-all', data={'student_id': follower.id})
                    unread = query('SELECT COUNT(*) AS total FROM notifications WHERE user_id=%s AND read_at IS NULL',
                                   (follower.id,), one=True)
                    self.assertEqual(unread['total'], 0)
            finally:
                db.session.rollback()


if __name__ == '__main__':
    unittest.main()
