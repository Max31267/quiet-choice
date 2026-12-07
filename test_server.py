"""Run with: python -m unittest -v test_server.py (isolated temporary database)."""
import concurrent.futures
import hashlib
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import server


class PilotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_root = Path(__file__).resolve().parent / 'data'
        test_root.mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=test_root)
        server.DB = Path(cls.temp.name) / 'test.sqlite3'
        server.initialize()
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.base = 'http://127.0.0.1:' + str(cls.http.server_port)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def setUp(self):
        with server.closing(server.connect()) as con, con:
            con.execute('DELETE FROM audit')
            con.execute('DELETE FROM applications')
            con.execute('DELETE FROM sessions')
            con.execute('DELETE FROM users')
            con.execute('DELETE FROM places')
        server.initialize()
        with server.closing(server.connect()) as con, con:
            for role in ('admin', 'operator'):
                con.execute('INSERT INTO users VALUES(?,?,?,?)', (role,'test-salt',server.password_hash('test-password-123','test-salt'),role))
                con.execute('INSERT INTO sessions VALUES(?,?,?)', (hashlib.sha256(role.encode()).hexdigest(),role,server.time.time()+3600))

    def call(self, path, data=None, role=None, origin=None):
        headers = {'Content-Type':'application/json'}
        if role:
            headers['Cookie']='session='+role
        if origin:
            headers['Origin']=origin
        req = urllib.request.Request(self.base+path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        try:
            response=urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            response=e
        with response:
            return response.status,json.loads(response.read())

    def application(self, place=1, **extra):
        code,r=self.call('/api/applications',{'place_id':place,'contact':'test@example.test','channel':'email',**extra})
        self.assertEqual(code,200,r)
        return r

    def test_public_projection_and_unpublished(self):
        code,places=self.call('/api/places')
        self.assertEqual(code,200)
        self.assertEqual(len(places),48)
        self.assertNotIn('internal_note',places[0])
        self.assertEqual(self.call('/api/places/49')[0],404)
        code,p=self.call('/api/places/1')
        self.assertTrue(p['neighbors'])
        self.assertEqual(set(p['neighbors'][0]),{'number','status'})
        self.assertEqual(self.call('/data/quiet-choice.sqlite3')[0],404)

    def test_dimensions_and_unverified(self):
        self.assertEqual(self.call('/api/check',{'place_id':1,'length_cm':200,'width_cm':90})[0],200)
        self.assertIn('предварительно соответствуют',self.call('/api/check',{'place_id':1,'length_cm':200,'width_cm':90})[1]['message'])
        self.assertEqual(self.call('/api/check',{'place_id':6,'length_cm':20,'width_cm':20})[1]['message'],'Требуется проверка сотрудником')
        for n in (0,-1,1001,True,'200',float('nan')):
            self.assertEqual(self.call('/api/check',{'place_id':1,'length_cm':n,'width_cm':50})[0],400)
        self.assertIn('превышают',self.call('/api/check',{'place_id':1,'length_cm':300,'width_cm':90})[1]['message'])

    def test_create_track_and_persistence(self):
        r=self.application(length_cm=200,width_cm=80)
        self.assertEqual(self.call('/api/track',{'number':r['number'],'token':r['token']})[1]['status'],'pending')
        self.assertEqual(self.call('/api/track',{'number':r['number'],'token':'wrong'})[0],404)
        with server.closing(server.connect()) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM applications').fetchone()[0],1)
        self.assertEqual(self.call('/api/applications',{'place_id':3,'contact':'test@example.test','channel':'email'})[0],409)
        self.assertEqual(self.call('/api/applications',{'place_id':49,'contact':'test@example.test','channel':'email'})[0],404)

    def test_auth_and_roles(self):
        self.assertEqual(self.call('/api/staff/applications')[0],401)
        self.assertEqual(self.call('/api/admin/places',role='operator')[0],403)
        self.assertEqual(self.call('/api/admin/audit',role='operator')[0],403)
        self.assertEqual(self.call('/api/login',{'username':'admin','password':'wrong'})[0],401)
        self.assertEqual(self.call('/api/login',{'username':'admin','password':'test-password-123'})[0],200)
        self.assertEqual(self.call('/api/check',{'place_id':1,'length_cm':20,'width_cm':20},origin='https://outside.test')[0],403)

    def test_atomic_confirmation_and_audit(self):
        for _ in range(20):
            self.application()
        rows=self.call('/api/staff/applications',role='operator')[1]
        def confirm(a):
            return self.call('/api/staff/decision',{'id':a['id'],'version':a['version'],'place_version':a['place_version'],'status':'approved','reason':'Сверены документы и очный замер','documents_checked':True,'site_checked':True},role='operator')[0]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            codes=list(pool.map(confirm,rows))
        self.assertEqual(codes.count(200),1)
        self.assertEqual(codes.count(409),19)
        with server.closing(server.connect()) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM applications WHERE status='approved'").fetchone()[0],1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM audit WHERE action='conflict'").fetchone()[0],19)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM audit WHERE action='decision'").fetchone()[0],1)

    def test_unverified_cannot_be_approved(self):
        self.application(6)
        a=self.call('/api/staff/applications',role='operator')[1][0]
        code,r=self.call('/api/staff/decision',{'id':a['id'],'version':a['version'],'place_version':a['place_version'],'status':'approved','reason':'Проверка','documents_checked':True,'site_checked':True},role='operator')
        self.assertEqual(code,400)
        self.assertIn('непроверенным',r['error'])

    def test_admin_edit_version_and_history(self):
        p=self.call('/api/admin/places',role='admin')[1][0]
        p.update(dimensions_verified=True,published=True,length_cm=255,sector='  А  ')
        self.assertEqual(self.call('/api/admin/place',p,role='admin')[0],200)
        self.assertEqual(self.call('/api/admin/place',p,role='admin')[0],409)
        events=self.call('/api/admin/audit',role='admin')[1]
        edit=next(e for e in events if e['action']=='place_edit')
        self.assertEqual(json.loads(edit['before_json'])['length_cm'],240)
        self.assertEqual(json.loads(edit['after_json'])['length_cm'],255)
        self.assertEqual(json.loads(edit['after_json'])['sector'],'А')


if __name__=='__main__':
    unittest.main()
