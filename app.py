"""
智能高考组卷网系统 - 主程序
AI-Powered Exam Generator System
"""
from flask import Flask, render_template, request, jsonify, session
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
import sqlite3
import random
import string
import re
from datetime import datetime
from collections import defaultdict
import json

app = Flask(__name__)
app.secret_key = 'exam-generator-secret-key-2026'

# Flask-Login setup
login_manager = LoginManager()
login_manager.init_app(app)

@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({'error': '未登录，请先登录'}), 401

class User(UserMixin):
    def __init__(self, id, username, password_hash, created_at=None):
        self.id = id
        self.username = username
        self.password_hash = password_hash
        self.created_at = created_at

@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("SELECT id, username, password_hash, created_at FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return User(row[0], row[1], row[2], row[3])
    return None

# 初始化数据库
def init_db():
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    # 题目表
    c.execute('''CREATE TABLE IF NOT EXISTS questions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  subject TEXT,
                  year INTEGER,
                  province TEXT,
                  question_type TEXT,
                  difficulty TEXT,
                  knowledge_point TEXT,
                  question_text TEXT,
                  options TEXT,
                  answer TEXT,
                  analysis TEXT,
                  created_at TIMESTAMP)''')

    # 用户表
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password_hash TEXT NOT NULL,
                  created_at TIMESTAMP)''')

    # 用户记录表
    c.execute('''CREATE TABLE IF NOT EXISTS user_records
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  exam_id TEXT,
                  subject TEXT,
                  score INTEGER,
                  total_questions INTEGER,
                  wrong_questions TEXT,
                  created_at TIMESTAMP,
                  user_id INTEGER)''')

    # Ensure user_id column exists for older databases
    try:
        c.execute("ALTER TABLE user_records ADD COLUMN user_id INTEGER")
    except sqlite3.OperationalError:
        pass  # Column already exists

    # 挑战表
    c.execute('''CREATE TABLE IF NOT EXISTS challenges
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  code TEXT UNIQUE,
                  creator_id INTEGER,
                  subject TEXT,
                  num_questions INTEGER,
                  questions TEXT,
                  status TEXT DEFAULT 'open',
                  created_at TIMESTAMP)''')

    # 挑战记录表
    c.execute('''CREATE TABLE IF NOT EXISTS challenge_records
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  challenge_id INTEGER,
                  user_id INTEGER,
                  score INTEGER,
                  total INTEGER,
                  time_spent INTEGER,
                  answers TEXT,
                  submitted_at TIMESTAMP)''')

    conn.commit()
    conn.close()

# 加载示例题库
def load_sample_questions():
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    # 检查是否已有数据
    c.execute("SELECT COUNT(*) FROM questions")
    count = c.fetchone()[0]
    if count > 0:
        conn.close()
        return

    # 数学题库示例
    math_questions = [
        ("数学", 2023, "全国卷", "选择题", "中等", "函数",
         "已知函数f(x) = x³ - 3x² + 2，求f(x)在区间[0,3]上的最大值为？",
         json.dumps(["A. 0", "B. 2", "C. -2", "D. 4"]), "B",
         "求导得f'(x)=3x²-6x=3x(x-2)，临界点x=0,2。计算f(0)=2, f(2)=-2, f(3)=2，最大值为2。"),

        ("数学", 2023, "全国卷", "选择题", "简单", "三角函数",
         "sin30° + cos60° 的值为？",
         json.dumps(["A. 1", "B. 0.5", "C. 1.5", "D. 0"]), "A",
         "sin30°=0.5, cos60°=0.5，所以和为1。"),

        ("数学", 2022, "北京卷", "填空题", "困难", "数列",
         "等差数列{an}中，a1=1，公差d=2，则a10 = ______。",
         "[]", "19", "an = a1 + (n-1)d = 1 + 9×2 = 19。"),

        ("数学", 2023, "上海卷", "选择题", "中等", "立体几何",
         "正方体的棱长为2，则其外接球的表面积为？",
         json.dumps(["A. 8π", "B. 12π", "C. 16π", "D. 24π"]), "B",
         "体对角线=2√3，半径R=√3，表面积=4πR²=12π。"),

        ("数学", 2021, "浙江卷", "解答题", "困难", "导数应用",
         "已知函数f(x) = lnx - ax，讨论f(x)的单调性。",
         "[]", "见解析", "f'(x)=1/x - a。当a≤0时，f(x)在(0,+∞)单调递增；当a>0时，f(x)在(0,1/a)递增，在(1/a,+∞)递减。"),
    ]

    # 物理题库示例
    physics_questions = [
        ("物理", 2023, "全国卷", "选择题", "中等", "力学",
         "一物体从静止开始做匀加速直线运动，第3秒内的位移为10m，则加速度为？",
         json.dumps(["A. 2m/s²", "B. 4m/s²", "C. 6m/s²", "D. 8m/s²"]), "B",
         "第3秒内位移 = ½a(3²-2²) = 2.5a = 10，得a=4m/s²。"),

        ("物理", 2022, "广东卷", "选择题", "简单", "电磁学",
         "真空中两个点电荷之间的库仑力为F，若距离加倍，则库仑力变为？",
         json.dumps(["A. F/4", "B. F/2", "C. 2F", "D. 4F"]), "A",
         "库仑定律F=kQq/r²，r加倍则F变为1/4。"),
    ]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for q in math_questions + physics_questions:
        c.execute("""INSERT INTO questions
                     (subject, year, province, question_type, difficulty,
                      knowledge_point, question_text, options, answer, analysis, created_at)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                  q + (now,))

    conn.commit()
    conn.close()
    print("示例题库加载完成！")


# ======================================================================
# Smart answer matching
# ======================================================================

def smart_answer_match(user_answer, correct_answer):
    """
    Smart answer matching for fill-in-the-blank questions.
    Handles:
    - Whitespace/case normalization
    - Numeric equivalence: 1/2 == 0.5 == 50%
    - Math symbol normalization: sqrt, pi, powers
    - Unit variations: m/s == m·s-1 == m*s^-1
    - Multiple acceptable answers separated by '/' or alternatives
    """
    if not user_answer or not correct_answer:
        return False

    ua = user_answer.strip()
    ca = correct_answer.strip()

    # Fast path: exact match after basic normalization
    if ua.upper() == ca.upper():
        return True

    # Try direct equivalence first (handles fractions, numbers, etc.)
    if _answers_equivalent(ua, ca):
        return True

    # Check multiple acceptable answers: "A/B" style
    # Only treat '/' as multi-answer separator when parts look like
    # letter/word answers, not numeric fractions (e.g. "1/2")
    if '/' in ca:
        parts = [a.strip() for a in ca.split('/') if a.strip()]
        # If all parts are pure digits, it's a fraction — not multi-answer
        is_fraction = all(re.match(r'^-?\d+$', p) for p in parts)
        if not is_fraction:
            for alt in parts:
                if _answers_equivalent(ua, alt):
                    return True

    return False


def _normalize(s):
    """Normalize whitespace and common substitutions."""
    s = s.strip()
    s = re.sub(r'\s+', ' ', s)
    # Normalize common unicode math chars
    s = s.replace('×', '*').replace('÷', '/').replace('−', '-')
    s = s.replace('（', '(').replace('）', ')')
    s = s.replace('＝', '=').replace('，', ',')
    return s


def _try_parse_number(s):
    """Try to parse a string as a float. Returns float or None."""
    s = s.strip()

    # Percentage: 50% -> 0.5
    m = re.match(r'^(-?[\d.]+)\s*[%％]$', s)
    if m:
        try:
            return float(m.group(1)) / 100
        except ValueError:
            pass

    # Fraction: 1/2, -3/4
    m = re.match(r'^(-?\d+)\s*/\s*(-?\d+)$', s)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if den != 0:
            return num / den

    # Plain number
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _normalize_math_expr(s):
    """Normalize a math expression string for comparison."""
    s = _normalize(s)
    # sqrt(N) -> sqrt(N) canonical form
    s = re.sub(r'sqrt\s*\(\s*(\S+?)\s*\)', r'sqrt(\1)', s, flags=re.IGNORECASE)
    # pi -> pi
    s = s.replace('PI', 'pi')
    # Power notation: ^2 -> ^2 canonical
    # Remove spaces around operators
    s = re.sub(r'\s*([+\-*/=^])\s*', r'\1', s)
    return s


def _normalize_units(s):
    """Normalize unit expressions to a canonical form."""
    unit_variants = [
        ('m·s⁻¹', 'm/s'),
        ('m·s^-1', 'm/s'),
        ('m*s^-1', 'm/s'),
        ('m*s⁻¹', 'm/s'),
        ('m·s²', 'm/s2'),
        ('m·s^-2', 'm/s2'),
        ('m*s^-2', 'm/s2'),
        ('N·m', 'N*m'),
        ('N·m⁻¹', 'N/m'),
        ('N*m^-1', 'N/m'),
        ('kg·m/s', 'kg*m/s'),
    ]
    for variant, canonical in unit_variants:
        s = s.replace(variant, canonical)
    return s


def _strip_units(s):
    """Split a string into (number_part, unit_part)."""
    m = re.match(r'^(-?[\d./]+)\s*(.+)$', s)
    if m:
        return m.group(1), m.group(2)
    return s, ''


def _answers_equivalent(ua, ca):
    """Check if two individual answers are equivalent."""
    # Exact match (case-insensitive)
    if ua.upper() == ca.upper():
        return True

    # Normalize both
    ua_n = _normalize(ua)
    ca_n = _normalize(ca)
    if ua_n.upper() == ca_n.upper():
        return True

    # Math expression normalization
    ua_m = _normalize_math_expr(ua_n)
    ca_m = _normalize_math_expr(ca_n)
    if ua_m.upper() == ca_m.upper():
        return True

    # Numeric comparison
    ua_num = _try_parse_number(ua_n)
    ca_num = _try_parse_number(ca_n)
    if ua_num is not None and ca_num is not None:
        if abs(ua_num - ca_num) < 1e-6:
            return True

    # Unit-aware comparison
    ua_u = _normalize_units(ua_n)
    ca_u = _normalize_units(ca_n)
    if ua_u.upper() == ca_u.upper():
        return True

    # Split number and unit, compare separately
    ua_val, ua_unit = _strip_units(ua_u)
    ca_val, ca_unit = _strip_units(ca_u)
    if ua_unit and ca_unit:
        ua_v = _try_parse_number(ua_val)
        ca_v = _try_parse_number(ca_val)
        if ua_v is not None and ca_v is not None:
            if abs(ua_v - ca_v) < 1e-6 and ua_unit.upper() == ca_unit.upper():
                return True

    # Letter answers: case-insensitive, ignore trailing dot
    if len(ua_n) <= 3 and len(ca_n) <= 3:
        ua_letter = ua_n.upper().replace('.', '').replace(' ', '')
        ca_letter = ca_n.upper().replace('.', '').replace(' ', '')
        if ua_letter == ca_letter:
            return True

    return False


# ======================================================================
# Routes
# ======================================================================

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

@app.route('/')
def index():
    return render_template('index.html')

# ======================================================================
# Authentication routes
# ======================================================================

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    if len(password) < 6:
        return jsonify({'error': '密码长度至少为6位'}), 400
    if len(username) < 2:
        return jsonify({'error': '用户名长度至少为2个字符'}), 400

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pw_hash = generate_password_hash(password, method='pbkdf2:sha256')
    try:
        c.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, pw_hash, now),
        )
        conn.commit()
        user_id = c.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({'error': '用户名已存在'}), 409
    finally:
        conn.close()

    user = User(user_id, username, pw_hash, now)
    login_user(user)
    return jsonify({'message': '注册成功', 'user': {'id': user_id, 'username': username}}), 201

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("SELECT id, username, password_hash, created_at FROM users WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()

    if not row or not check_password_hash(row[2], password):
        return jsonify({'error': '用户名或密码错误'}), 401

    user = User(row[0], row[1], row[2], row[3])
    login_user(user)
    return jsonify({'message': '登录成功', 'user': {'id': row[0], 'username': row[1]}})

@app.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    logout_user()
    return jsonify({'message': '已退出登录'})

@app.route('/api/me')
def api_me():
    if current_user.is_authenticated:
        return jsonify({'user': {'id': current_user.id, 'username': current_user.username}})
    return jsonify({'error': '未登录'}), 401

# ======================================================================
# Protected API routes
# ======================================================================

@app.route('/api/subjects')
def get_subjects():
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("SELECT DISTINCT subject FROM questions")
    subjects = [row[0] for row in c.fetchall()]
    conn.close()
    return jsonify(subjects)

@app.route('/api/generate-exam', methods=['POST'])
@login_required
def generate_exam():
    data = request.json
    subject = data.get('subject', '数学')
    difficulty = data.get('difficulty', '全部')
    num_questions = min(int(data.get('num_questions', 10)), 30)
    mode = data.get('mode', 'random')  # random | balanced | adaptive | weakness

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    if mode == 'balanced':
        from ai_engine import AIGroupEngine
        engine = AIGroupEngine()
        result = engine.generate_balanced_exam(subject, num_questions)
        questions = result['questions']
    elif mode == 'adaptive':
        c.execute(
            "SELECT score, total_questions, wrong_questions FROM user_records "
            "WHERE subject = ? AND (user_id = ? OR user_id IS NULL) ORDER BY created_at DESC LIMIT 5",
            (subject, current_user.id),
        )
        history = [
            {'score': r[0], 'total_questions': r[1], 'wrong_questions': r[2]}
            for r in c.fetchall()
        ]
        from ai_engine import AIGroupEngine
        engine = AIGroupEngine()
        result = engine.generate_adaptive_exam(subject, num_questions, user_history=history)
        questions = result['questions']
    elif mode == 'weakness':
        c.execute(
            "SELECT wrong_questions FROM user_records "
            "WHERE subject = ? AND (user_id = ? OR user_id IS NULL) ORDER BY created_at DESC LIMIT 5",
            (subject, current_user.id),
        )
        weak_points = set()
        for row in c.fetchall():
            try:
                wq = json.loads(row[0]) if row[0] else []
            except (json.JSONDecodeError, TypeError):
                wq = []
            for item in wq:
                q = item.get('question', {}) if isinstance(item, dict) else {}
                kp = q.get('knowledge', '')
                if kp:
                    weak_points.add(kp)
        from ai_engine import AIGroupEngine
        engine = AIGroupEngine()
        result = engine.generate_weakness_exam(subject, num_questions, weak_points=list(weak_points))
        questions = result['questions']
    else:
        # Default random mode (original behavior)
        query = "SELECT * FROM questions WHERE subject = ?"
        params = [subject]
        if difficulty != '全部':
            query += " AND difficulty = ?"
            params.append(difficulty)
        query += " ORDER BY RANDOM() LIMIT ?"
        params.append(num_questions)
        c.execute(query, params)
        questions = []
        for row in c.fetchall():
            questions.append({
                'id': row[0],
                'subject': row[1],
                'year': row[2],
                'province': row[3],
                'type': row[4],
                'difficulty': row[5],
                'knowledge': row[6],
                'text': row[7],
                'options': json.loads(row[8]),
                'answer': row[9],
                'analysis': row[10],
            })

    conn.close()

    exam_id = f"exam_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    session['current_exam'] = {'id': exam_id, 'questions': questions}

    return jsonify({
        'exam_id': exam_id,
        'questions': questions,
        'total': len(questions),
    })

@app.route('/api/submit-exam', methods=['POST'])
@login_required
def submit_exam():
    data = request.json
    answers = data.get('answers', {})

    exam_data = session.get('current_exam', {})
    questions = exam_data.get('questions', [])

    score = 0
    wrong_questions = []

    for q in questions:
        q_id = str(q['id'])
        user_answer = answers.get(q_id, '')
        correct_answer = q['answer']

        # Use smart matching for fill-in-the-blank; exact (case-insensitive) for choice
        qtype = q.get('type', '')
        if qtype == '填空题' or qtype == '解答题':
            matched = smart_answer_match(user_answer, correct_answer)
        else:
            # Choice questions: simple case-insensitive comparison
            matched = user_answer.strip().upper() == correct_answer.strip().upper()

        if matched:
            score += 1
        else:
            wrong_questions.append({
                'question': q,
                'user_answer': user_answer,
                'correct_answer': correct_answer,
            })

    # 保存记录
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute(
        """INSERT INTO user_records
           (exam_id, subject, score, total_questions, wrong_questions, created_at, user_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            exam_data.get('id', ''),
            questions[0]['subject'] if questions else '',
            score,
            len(questions),
            json.dumps(wrong_questions, ensure_ascii=False),
            now,
            current_user.id,
        ),
    )
    conn.commit()
    conn.close()

    return jsonify({
        'score': score,
        'total': len(questions),
        'percentage': round(score / len(questions) * 100, 1) if questions else 0,
        'wrong_questions': wrong_questions,
    })

@app.route('/api/stats')
def get_stats():
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM questions")
    total_questions = c.fetchone()[0]

    c.execute("SELECT subject, COUNT(*) FROM questions GROUP BY subject")
    by_subject = dict(c.fetchall())

    c.execute("SELECT COUNT(*) FROM user_records")
    total_exams = c.fetchone()[0]

    conn.close()

    return jsonify({
        'total_questions': total_questions,
        'by_subject': by_subject,
        'total_exams': total_exams,
    })

@app.route('/exam')
def exam_page():
    return render_template('exam.html')

@app.route('/result')
def result_page():
    return render_template('result.html')

@app.route('/history')
def history_page():
    return render_template('history.html')

@app.route('/api/history')
@login_required
def get_history():
    """Return all exam records for the user"""
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("""SELECT exam_id, subject, score, total_questions, wrong_questions, created_at
                 FROM user_records WHERE user_id = ? OR user_id IS NULL ORDER BY created_at DESC""",
              (current_user.id,))
    records = []
    for row in c.fetchall():
        records.append({
            'exam_id': row[0],
            'subject': row[1],
            'score': row[2],
            'total': row[3],
            'percentage': round(row[2] / row[3] * 100, 1) if row[3] > 0 else 0,
            'wrong_questions': json.loads(row[4]) if row[4] else [],
            'created_at': row[5],
        })
    conn.close()
    return jsonify(records)

@app.route('/api/knowledge-stats')
@login_required
def get_knowledge_stats():
    """Analyze knowledge point mastery from exam history"""
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("SELECT wrong_questions FROM user_records WHERE user_id = ? OR user_id IS NULL",
              (current_user.id,))
    kp_wrong = defaultdict(int)
    kp_total = defaultdict(int)
    for row in c.fetchall():
        wrongs = json.loads(row[0]) if row[0] else []
        for w in wrongs:
            kp = w.get('question', {}).get('knowledge', '未知')
            kp_wrong[kp] += 1
    c.execute("SELECT knowledge_point, COUNT(*) FROM questions GROUP BY knowledge_point")
    for row in c.fetchall():
        kp_total[row[0]] = row[1]
    conn.close()
    return jsonify({'wrong_by_kp': dict(kp_wrong), 'total_by_kp': dict(kp_total)})

# ======================================================================
# Challenge Mode routes
# ======================================================================

@app.route('/challenge')
def challenge_page():
    return render_template('challenge.html')

@app.route('/challenge/<int:challenge_id>')
def challenge_detail_page(challenge_id):
    return render_template('challenge.html', challenge_id=challenge_id)

def _generate_challenge_code():
    """Generate a unique 6-character share code."""
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        c.execute("SELECT id FROM challenges WHERE code = ?", (code,))
        if not c.fetchone():
            break
    conn.close()
    return code

@app.route('/api/challenge/create', methods=['POST'])
@login_required
def create_challenge():
    data = request.json
    subject = data.get('subject', '数学')
    num_questions = min(int(data.get('num_questions', 10)), 30)

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    c.execute(
        "SELECT * FROM questions WHERE subject = ? ORDER BY RANDOM() LIMIT ?",
        (subject, num_questions),
    )
    questions = []
    question_ids = []
    for row in c.fetchall():
        question_ids.append(row[0])
        questions.append({
            'id': row[0],
            'subject': row[1],
            'year': row[2],
            'province': row[3],
            'type': row[4],
            'difficulty': row[5],
            'knowledge': row[6],
            'text': row[7],
            'options': json.loads(row[8]),
            'answer': row[9],
            'analysis': row[10],
        })

    if not questions:
        conn.close()
        return jsonify({'error': '未找到符合条件的题目'}), 400

    code = _generate_challenge_code()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    c.execute(
        """INSERT INTO challenges (code, creator_id, subject, num_questions, questions, status, created_at)
           VALUES (?, ?, ?, ?, ?, 'open', ?)""",
        (code, current_user.id, subject, len(questions), json.dumps(question_ids), now),
    )
    challenge_id = c.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        'challenge_id': challenge_id,
        'code': code,
        'questions': questions,
        'subject': subject,
        'num_questions': len(questions),
    })

@app.route('/api/challenge/join', methods=['POST'])
@login_required
def join_challenge():
    data = request.json
    code = data.get('code', '').strip().upper()

    if not code:
        return jsonify({'error': '请输入挑战码'}), 400

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute("SELECT id, subject, questions, status FROM challenges WHERE code = ?", (code,))
    row = c.fetchone()

    if not row:
        conn.close()
        return jsonify({'error': '挑战码不存在'}), 404

    challenge_id, subject, questions_json, status = row

    if status == 'finished':
        conn.close()
        return jsonify({'error': '该挑战已结束'}), 400

    # Update status to active if it was open
    if status == 'open':
        c.execute("UPDATE challenges SET status = 'active' WHERE id = ?", (challenge_id,))
        conn.commit()

    question_ids = json.loads(questions_json)
    placeholders = ','.join('?' * len(question_ids))
    c.execute(f"SELECT * FROM questions WHERE id IN ({placeholders})", question_ids)
    questions = []
    for qrow in c.fetchall():
        questions.append({
            'id': qrow[0],
            'subject': qrow[1],
            'year': qrow[2],
            'province': qrow[3],
            'type': qrow[4],
            'difficulty': qrow[5],
            'knowledge': qrow[6],
            'text': qrow[7],
            'options': json.loads(qrow[8]),
            'answer': qrow[9],
            'analysis': qrow[10],
        })
    conn.close()

    return jsonify({
        'challenge_id': challenge_id,
        'code': code,
        'questions': questions,
        'subject': subject,
        'num_questions': len(questions),
    })

@app.route('/api/challenge/submit', methods=['POST'])
@login_required
def submit_challenge():
    data = request.json
    challenge_id = data.get('challenge_id')
    answers = data.get('answers', {})
    time_spent = int(data.get('time_spent', 0))

    if not challenge_id:
        return jsonify({'error': '缺少挑战ID'}), 400

    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    # Check if user already submitted
    c.execute(
        "SELECT id FROM challenge_records WHERE challenge_id = ? AND user_id = ?",
        (challenge_id, current_user.id),
    )
    if c.fetchone():
        conn.close()
        return jsonify({'error': '你已经提交过了'}), 400

    # Get challenge questions
    c.execute("SELECT questions FROM challenges WHERE id = ?", (challenge_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': '挑战不存在'}), 404

    question_ids = json.loads(row[0])
    placeholders = ','.join('?' * len(question_ids))
    c.execute(f"SELECT * FROM questions WHERE id IN ({placeholders})", question_ids)

    questions = []
    for qrow in c.fetchall():
        questions.append({
            'id': qrow[0],
            'type': qrow[4],
            'answer': qrow[9],
        })

    # Score answers
    score = 0
    for q in questions:
        q_id = str(q['id'])
        user_answer = answers.get(q_id, '')
        correct_answer = q['answer']
        qtype = q.get('type', '')

        if qtype == '填空题' or qtype == '解答题':
            matched = smart_answer_match(user_answer, correct_answer)
        else:
            matched = user_answer.strip().upper() == correct_answer.strip().upper()

        if matched:
            score += 1

    total = len(questions)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    c.execute(
        """INSERT INTO challenge_records (challenge_id, user_id, score, total, time_spent, answers, submitted_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (challenge_id, current_user.id, score, total, time_spent, json.dumps(answers), now),
    )
    conn.commit()
    conn.close()

    return jsonify({
        'score': score,
        'total': total,
        'percentage': round(score / total * 100, 1) if total > 0 else 0,
        'time_spent': time_spent,
    })

@app.route('/api/challenge/<int:challenge_id>/leaderboard')
@login_required
def challenge_leaderboard(challenge_id):
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()

    c.execute(
        """SELECT cr.score, cr.total, cr.time_spent, cr.submitted_at, u.username, cr.user_id
           FROM challenge_records cr JOIN users u ON cr.user_id = u.id
           WHERE cr.challenge_id = ?
           ORDER BY cr.score DESC, cr.time_spent ASC""",
        (challenge_id,),
    )
    leaderboard = []
    for rank, row in enumerate(c.fetchall(), 1):
        leaderboard.append({
            'rank': rank,
            'username': row[4],
            'score': row[0],
            'total': row[1],
            'time_spent': row[2],
            'submitted_at': row[3],
            'is_current_user': row[5] == current_user.id,
        })
    conn.close()

    return jsonify({'leaderboard': leaderboard})

@app.route('/api/challenge/<int:challenge_id>/status')
@login_required
def challenge_status(challenge_id):
    conn = sqlite3.connect('questions.db')
    c = conn.cursor()
    c.execute(
        "SELECT id, code, creator_id, subject, num_questions, status, created_at FROM challenges WHERE id = ?",
        (challenge_id,),
    )
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': '挑战不存在'}), 404

    c.execute("SELECT COUNT(*) FROM challenge_records WHERE challenge_id = ?", (challenge_id,))
    participant_count = c.fetchone()[0]
    conn.close()

    return jsonify({
        'challenge_id': row[0],
        'code': row[1],
        'creator_id': row[2],
        'subject': row[3],
        'num_questions': row[4],
        'status': row[5],
        'created_at': row[6],
        'participant_count': participant_count,
    })

# ======================================================================
# Learning Path routes
# ======================================================================

@app.route('/learning-path')
def learning_path_page():
    return render_template('learning_path.html')

@app.route('/api/mastery')
@login_required
def get_mastery():
    """Return mastery levels for all knowledge points"""
    from learning_path import LearningPathEngine
    engine = LearningPathEngine()
    mastery = engine.analyze_mastery(current_user.id)
    return jsonify(mastery)

@app.route('/api/learning-path')
@login_required
def get_learning_path():
    """Return full study plan"""
    from learning_path import LearningPathEngine
    engine = LearningPathEngine()
    plan = engine.generate_study_plan(current_user.id)
    return jsonify(plan)

@app.route('/api/recommendation')
@login_required
def get_recommendation():
    """Return next exam recommendation"""
    from learning_path import LearningPathEngine
    engine = LearningPathEngine()
    rec = engine.recommend_next_exam(current_user.id)
    return jsonify(rec)

# Initialize DB on import (for gunicorn)
init_db()
load_sample_questions()

if __name__ == '__main__':
    print("=" * 60)
    print("智能高考组卷网系统启动成功！")
    print("访问地址: http://localhost:5005")
    print("=" * 60)
    debug = os.environ.get('FLASK_ENV') != 'production'
    port = int(os.environ.get('PORT', 5005))
    app.run(host='0.0.0.0', port=port, debug=debug)
