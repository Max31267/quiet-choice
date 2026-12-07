"""Local educational pilot of Тихий выбор. Python 3.10+, standard library only."""
import argparse
import datetime as dt
import getpass
import hashlib
import hmac
import json
import math
import re
import secrets
import sqlite3
import time
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'data' / 'quiet-choice.sqlite3'
STATUSES = {'free', 'occupied', 'review', 'unavailable', 'unknown'}
APP_LABELS = {'pending': 'Ожидает проверки', 'approved': 'Подтверждено дальнейшее оформление', 'rejected': 'Отказ', 'measurement': 'Требуется очный замер'}
PUBLIC = 'id,sector,row,number,type,status,length_cm,width_cm,dimensions_verified,verified_at,version'

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')

def connect():
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 310000).hex()

def demo_place_size(place_id, place_type):
    """Illustrative length and width in centimetres for the fictional map."""
    if place_type == 'niche':
        sizes = [(35, 30), (40, 35), (45, 35), (42, 38), (45, 40), (50, 40)]
    else:
        sizes = [(240, 120), (250, 130), (240, 110), (260, 140),
                 (250, 120), (230, 110), (270, 150), (240, 130)]
    return sizes[(place_id - 1) % len(sizes)]


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as con, con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS places (
          id INTEGER PRIMARY KEY, sector TEXT NOT NULL, row INTEGER NOT NULL,
          number INTEGER NOT NULL, type TEXT NOT NULL, status TEXT NOT NULL,
          length_cm REAL, width_cm REAL, dimensions_verified INTEGER NOT NULL DEFAULT 0,
          verified_at TEXT, published INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1,
          internal_note TEXT NOT NULL DEFAULT '', UNIQUE(sector,row,number));
        CREATE TABLE IF NOT EXISTS applications (
          id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, token_hash TEXT NOT NULL,
          place_id INTEGER NOT NULL REFERENCES places(id), contact TEXT NOT NULL, channel TEXT NOT NULL,
          length_cm REAL, width_cm REAL, status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT NOT NULL, decided_at TEXT, decided_by TEXT, reason TEXT, alternative TEXT,
          version INTEGER NOT NULL DEFAULT 1);
        CREATE UNIQUE INDEX IF NOT EXISTS one_approval_per_place ON applications(place_id) WHERE status='approved';
        CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username), expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, entity TEXT NOT NULL, before_json TEXT, after_json TEXT);
        ''')
        if not con.execute('SELECT 1 FROM places LIMIT 1').fetchone():
            states = ['free', 'free', 'occupied', 'review', 'free', 'unknown', 'occupied', 'free', 'unavailable', 'free', 'occupied', 'free']
            for i in range(48):
                niche = i >= 36
                verified = i % 7 != 5
                place_type = 'niche' if niche else 'plot'
                length_cm, width_cm = demo_place_size(i + 1, place_type) if verified else (None, None)
                con.execute('INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (i + 1, 'А' if i < 24 else 'Б', i % 24 // 6 + 1, i % 24 + 1,
                     place_type, states[i % len(states)], length_cm, width_cm,
                     int(verified), '2026-11-02', 1, 1, 'Вымышленные данные для учебного стенда'))
            con.execute("INSERT INTO places VALUES (49,'В',1,1,'plot','unknown',NULL,NULL,0,NULL,0,1,'Не публиковать: карточка не сверена')")

def audit(con, actor, action, entity, before=None, after=None):
    con.execute('INSERT INTO audit(at,actor,action,entity,before_json,after_json) VALUES(?,?,?,?,?,?)',
                (now(), actor, action, str(entity), json.dumps(before, ensure_ascii=False), json.dumps(after, ensure_ascii=False)))

class Failure(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code

def dimensions(data, required=False):
    l, w = data.get('length_cm'), data.get('width_cm')
    if l is None and w is None and not required:
        return None, None
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 1 <= v <= 1000 for v in (l, w)):
        raise Failure('Укажите оба размера числами от 1 до 1000 см.')
    return l, w

def public_place(con, place_id):
    p = con.execute(f'SELECT {PUBLIC} FROM places WHERE id=? AND published=1 AND verified_at IS NOT NULL', (place_id,)).fetchone()
    if not p:
        raise Failure('Место не найдено или не разрешено к публикации.', 404)
    return dict(p)

def comparison(p, l, w):
    if not p['dimensions_verified'] or not p['length_cm'] or not p['width_cm'] or p['status'] == 'unknown':
        return 'Требуется проверка сотрудником'
    if p['status'] in ('occupied', 'unavailable'):
        return 'Место недоступно для заявки. Выберите другое место.'
    if l <= p['length_cm'] and w <= p['width_cm']:
        return 'Габариты предварительно соответствуют. Необходимы очный замер и решение уполномоченного сотрудника.'
    return 'Введённые габариты превышают размеры карточки. Требуется проверка сотрудником.'

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Do not log contacts, tokens or request bodies.

    def respond(self, data, status=200, cookie=None):
        blob = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(blob)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(blob)

    def body(self):
        host = self.headers.get('Host')
        allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if host not in allowed or self.headers.get('Origin') not in (None, 'http://' + host):
            raise Failure('Источник запроса не разрешён.', 403)
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            raise Failure('Требуется JSON.', 415)
        length = int(self.headers.get('Content-Length', '0'))
        if not 0 < length <= 16384:
            raise Failure('Неверный размер запроса.', 413)
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise Failure('Неверный формат запроса.')
        return data

    def user(self, con, admin=False):
        cookie = SimpleCookie(self.headers.get('Cookie', ''))
        token = cookie['session'].value if 'session' in cookie else ''
        user = con.execute('SELECT u.username,u.role FROM users u JOIN sessions s ON s.username=u.username WHERE s.token_hash=? AND s.expires>?',
                           (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
        if not user:
            raise Failure('Войдите в кабинет сотрудника.', 401)
        if admin and user['role'] != 'admin':
            raise Failure('Доступно только администратору.', 403)
        return dict(user)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if not path.startswith('/api/'):
                files = {'/':'index.html', '/index.html':'index.html', '/app.js':'app.js', '/styles.css':'styles.css', '/staff.html':'staff.html', '/staff.js':'staff.js'}
                if path not in files:
                    raise Failure('Не найдено.', 404)
                f = ROOT / files[path]
                blob = f.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', {'html':'text/html','js':'text/javascript','css':'text/css'}[f.suffix[1:]] + '; charset=utf-8')
                self.send_header('Content-Length', str(len(blob)))
                self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(blob)
                return
            with closing(connect()) as con:
                if path == '/api/places':
                    result = [dict(p) for p in con.execute(f'SELECT {PUBLIC} FROM places WHERE published=1 AND verified_at IS NOT NULL ORDER BY sector,row,number')]
                elif re.fullmatch(r'/api/places/\d+', path):
                    result = public_place(con, int(path.rsplit('/', 1)[1]))
                    result['neighbors'] = [dict(n) for n in con.execute('SELECT number,status FROM places WHERE sector=? AND published=1 AND verified_at IS NOT NULL AND ((row=? AND ABS(number-?)=1) OR (ABS(row-?)=1 AND ABS(number-?)=6)) ORDER BY row,number',
                        (result['sector'], result['row'], result['number'], result['row'], result['number']))]
                elif path == '/api/me':
                    result = self.user(con)
                elif path == '/api/staff/applications':
                    self.user(con)
                    result = [dict(r) for r in con.execute('''SELECT a.id,a.number,a.place_id,a.contact,a.channel,a.length_cm,a.width_cm,a.status,a.created_at,a.reason,a.alternative,a.version,
                      p.sector,p.row,p.number AS place_number,p.status AS place_status,p.length_cm AS place_length,p.width_cm AS place_width,p.dimensions_verified,p.version AS place_version
                      FROM applications a JOIN places p ON p.id=a.place_id ORDER BY a.id DESC''')]
                elif path == '/api/admin/places':
                    self.user(con, True)
                    result = [dict(p) for p in con.execute('SELECT * FROM places ORDER BY id')]
                elif path == '/api/admin/audit':
                    self.user(con, True)
                    result = [dict(r) for r in con.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 200')]
                else:
                    raise Failure('Не найдено.', 404)
            self.respond(result)
        except Failure as e:
            self.respond({'error': str(e)}, e.code)

    def do_POST(self):
        try:
            d = self.body()
            path = urlsplit(self.path).path
            with closing(connect()) as con, con:
                if path == '/api/check':
                    p = public_place(con, d.get('place_id'))
                    l, w = dimensions(d, True)
                    result = {'message': comparison(p, l, w)}
                elif path == '/api/applications':
                    con.execute('BEGIN IMMEDIATE')
                    p = public_place(con, d.get('place_id'))
                    if p['status'] in ('occupied', 'unavailable'):
                        raise Failure('Статус места изменился. Выберите другое место.', 409)
                    l, w = dimensions(d)
                    contact, channel = d.get('contact', ''), d.get('channel')
                    if not isinstance(contact, str) or not 5 <= len(contact.strip()) <= 120:
                        raise Failure('Укажите контакт для ответа длиной от 5 до 120 символов.')
                    if channel not in ('email', 'phone'):
                        raise Failure('Выберите канал ответа.')
                    if channel == 'email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', contact.strip()):
                        raise Failure('Проверьте адрес электронной почты.')
                    if channel == 'phone' and not re.fullmatch(r'\+?[\d ()-]{7,25}', contact.strip()):
                        raise Failure('Проверьте номер телефона.')
                    number, token = 'TV-' + secrets.token_hex(6).upper(), secrets.token_urlsafe(24)
                    con.execute('INSERT INTO applications(number,token_hash,place_id,contact,channel,length_cm,width_cm,created_at) VALUES(?,?,?,?,?,?,?,?)',
                        (number, hashlib.sha256(token.encode()).hexdigest(), p['id'], contact.strip(), channel, l, w, now()))
                    audit(con, 'applicant', 'application_created', number, None, {'place_id': p['id'], 'status': 'pending'})
                    result = {'number': number, 'token': token, 'status': 'pending'}
                elif path == '/api/track':
                    r = con.execute('SELECT number,status,reason,alternative FROM applications WHERE number=? AND token_hash=?',
                        (d.get('number'), hashlib.sha256(str(d.get('token', '')).encode()).hexdigest())).fetchone()
                    if not r:
                        raise Failure('Неверный номер заявки или ключ просмотра.', 404)
                    result = dict(r)
                    result['status_label'] = APP_LABELS[r['status']]
                elif path == '/api/login':
                    u = con.execute('SELECT * FROM users WHERE username=?', (d.get('username'),)).fetchone()
                    candidate = password_hash(str(d.get('password', '')), u['salt'] if u else 'invalid-user')
                    if not u or not hmac.compare_digest(candidate, u['password_hash']):
                        raise Failure('Неверный логин или пароль.', 401)
                    token = secrets.token_urlsafe(32)
                    con.execute('DELETE FROM sessions WHERE expires<?', (time.time(),))
                    con.execute('INSERT INTO sessions VALUES(?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), u['username'], time.time()+28800))
                    con.commit()
                    self.respond({'username':u['username'], 'role':u['role']}, cookie=f'session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800')
                    return
                elif path == '/api/logout':
                    cookie = SimpleCookie(self.headers.get('Cookie', ''))
                    if 'session' in cookie:
                        con.execute('DELETE FROM sessions WHERE token_hash=?', (hashlib.sha256(cookie['session'].value.encode()).hexdigest(),))
                    con.commit()
                    self.respond({'ok':True}, cookie='session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
                    return
                elif path == '/api/staff/decision':
                    u = self.user(con)
                    con.execute('BEGIN IMMEDIATE')
                    a = con.execute('SELECT * FROM applications WHERE id=?', (d.get('id'),)).fetchone()
                    if not a:
                        raise Failure('Заявка не найдена.', 404)
                    p = con.execute('SELECT * FROM places WHERE id=?', (a['place_id'],)).fetchone()
                    if d.get('version') != a['version'] or d.get('place_version') != p['version'] or a['status'] not in ('pending', 'measurement'):
                        audit(con, u['username'], 'conflict', a['number'], {'application_version': a['version'], 'place_version': p['version']}, {'requested_version':d.get('version'), 'requested_place_version':d.get('place_version')})
                        con.commit()
                        raise Failure('Данные изменились. Обновите очередь и повторите проверку.', 409)
                    status, reason, alternative = d.get('status'), d.get('reason', ''), d.get('alternative', '')
                    if status not in ('approved', 'rejected', 'measurement') or not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 2000 or not isinstance(alternative, str) or len(alternative)>500:
                        raise Failure('Укажите решение и основание (3–2000 символов).')
                    if status == 'approved':
                        if not p['dimensions_verified'] or not p['length_cm'] or not p['width_cm'] or not p['verified_at']:
                            raise Failure('Нельзя подтвердить пригодность по непроверенным размерам.')
                        if p['status'] != 'free' or con.execute("SELECT 1 FROM applications WHERE place_id=? AND status='approved'", (p['id'],)).fetchone():
                            audit(con, u['username'], 'conflict', a['number'], {'place_status': p['status']}, {'requested_status':'approved'})
                            con.commit()
                            raise Failure('Место уже недоступно для подтверждения. Обновите карточку.', 409)
                        if d.get('documents_checked') is not True or d.get('site_checked') is not True:
                            raise Failure('Подтвердите сверку документов и очную проверку условий.')
                        if a['length_cm'] and (a['length_cm'] > p['length_cm'] or a['width_cm'] > p['width_cm']):
                            raise Failure('Габариты заявки превышают подтверждённые размеры. Требуется повторная сверка.')
                        con.execute("UPDATE places SET status='review',version=version+1 WHERE id=?", (p['id'],))
                        audit(con, u['username'], 'place_status', p['id'], {'status':p['status']}, {'status':'review','reason':reason})
                    con.execute('UPDATE applications SET status=?,reason=?,alternative=?,decided_at=?,decided_by=?,version=version+1 WHERE id=?', (status, reason.strip(), alternative, now(), u['username'], a['id']))
                    audit(con, u['username'], 'decision', a['number'], {'status':a['status']}, {'status':status,'reason':reason,'alternative':alternative})
                    result = {'ok':True}
                elif path == '/api/admin/place':
                    u = self.user(con, True)
                    con.execute('BEGIN IMMEDIATE')
                    p = con.execute('SELECT * FROM places WHERE id=?', (d.get('id'),)).fetchone()
                    if not p:
                        raise Failure('Место не найдено.', 404)
                    if d.get('version') != p['version']:
                        audit(con, u['username'], 'conflict', p['id'], dict(p), {'version':d.get('version')})
                        con.commit()
                        raise Failure('Карточка изменена другим сотрудником. Обновите данные.', 409)
                    l, w = dimensions(d)
                    verified, published = d.get('dimensions_verified') is True, d.get('published') is True
                    date = d.get('verified_at') or None
                    if date:
                        try:
                            dt.date.fromisoformat(date)
                        except (ValueError, TypeError):
                            raise Failure('Некорректная дата сверки.')
                    if d.get('status') not in STATUSES or d.get('type') not in ('plot','niche'):
                        raise Failure('Некорректный статус или тип.')
                    raw_sector = d.get('sector')
                    sector = raw_sector.strip() if isinstance(raw_sector, str) else ''
                    if not 1 <= len(sector) <= 20 or any(type(d.get(k)) is not int or not 1 <= d[k] <= 10000 for k in ('row','number')):
                        raise Failure('Проверьте сектор, ряд и номер.')
                    if (verified and (not l or not w or not date)) or (published and not date):
                        raise Failure('Для публикации нужна дата сверки, для подтверждения размеров — дата и оба размера.')
                    if d['status']=='free' and con.execute("SELECT 1 FROM applications WHERE place_id=? AND status='approved'", (p['id'],)).fetchone():
                        raise Failure('По месту уже подтверждено дальнейшее оформление.', 409)
                    con.execute('UPDATE places SET sector=?,row=?,number=?,type=?,status=?,length_cm=?,width_cm=?,dimensions_verified=?,verified_at=?,published=?,version=version+1 WHERE id=?',
                        (sector,d['row'],d['number'],d['type'],d['status'],l,w,int(verified),date,int(published),p['id']))
                    updated = dict(con.execute('SELECT * FROM places WHERE id=?', (p['id'],)).fetchone())
                    audit(con, u['username'], 'place_edit', p['id'], dict(p), updated)
                    result = {'ok':True}
                else:
                    raise Failure('Не найдено.', 404)
            self.respond(result)
        except Failure as e:
            self.respond({'error':str(e)}, e.code)
        except (ValueError, TypeError, sqlite3.IntegrityError):
            self.respond({'error':'Некорректные данные или конфликт записи. Обновите данные и повторите.'}, 400)
        except sqlite3.Error:
            self.respond({'error':'Хранилище временно недоступно. Повторите позже.'}, 503)

def main():
    global DB
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--db', type=Path, default=DB)
    parser.add_argument('--create-user')
    parser.add_argument('--role', choices=('admin','operator'), default='operator')
    args = parser.parse_args()
    DB = args.db.resolve()
    initialize()
    if args.create_user:
        password = getpass.getpass('Password (at least 12 characters): ')
        if len(password) < 12:
            raise SystemExit('Password too short')
        salt = secrets.token_hex(16)
        with closing(connect()) as con, con:
            con.execute('INSERT INTO users VALUES(?,?,?,?)', (args.create_user,salt,password_hash(password,salt),args.role))
            audit(con, 'local_setup', 'user_created', args.create_user, None, {'role':args.role})
        print('User created')
        return
    print(f'Tikhiy vybor: http://127.0.0.1:{args.port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()

if __name__ == '__main__':
    main()
