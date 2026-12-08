#!/usr/bin/env python3
import json
import os
import time
import signal
import subprocess
from flask import Flask, render_template, jsonify, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from memecoin_desk import equity, load, C

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'fallback-secret-key-change-me')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

USERS_FILE = "users.json"

def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_users(users):
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f)

class User(UserMixin):
    def __init__(self, username):
        self.id = username
        self.username = username

@login_manager.user_loader
def load_user(user_id):
    users = load_users()
    if user_id in users:
        return User(user_id)
    return None

# Создаём админа при первом запуске
users = load_users()
if not users:
    users['BaronSamday'] = generate_password_hash('Makedon1981')
    save_users(users)
    print("✅ Создан админ: BaronSamday / Makedon1981")

STATE_FILE = "paper_state.json"
LOG_FILE = "desk_log.jsonl"
SCRIPT = "memecoin_desk.py"

def get_pid():
    try:
        result = subprocess.run(['pgrep', '-f', SCRIPT], capture_output=True, text=True)
        return result.stdout.strip()
    except:
        return None

def is_running():
    return get_pid() is not None

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        users = load_users()
        if username in users and check_password_hash(users[username], password):
            login_user(User(username))
            return redirect(url_for('index'))
        flash('Неверный логин или пароль', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')
        if not username or len(username) < 3:
            flash('Логин должен быть минимум 3 символа', 'error')
        elif len(password) < 6:
            flash('Пароль должен быть минимум 6 символов', 'error')
        elif password != password2:
            flash('Пароли не совпадают', 'error')
        else:
            users = load_users()
            if username in users:
                flash('Пользователь уже существует', 'error')
            else:
                users[username] = generate_password_hash(password)
                save_users(users)
                flash('Регистрация успешна! Войдите в систему', 'success')
                return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
def index():
    return render_template('index.html', current_user=current_user)

@app.route('/api/brain')
def api_brain():
    import brain as _b
    b = _b.load()
    return jsonify(ok=True, brain=b, prior=_b.PRIOR, buckets=_b.BUCKETS, size_cap_pct=8, size_now_pct=round(8 * _b.size_coef(), 2))

@app.route('/api/status')
def status():
    state = load()
    return jsonify({
        'running': is_running(),
        'equity': equity(state),
        'cash': state['cash'],
        'open_positions': len(state['pos']),
        'closed_positions': len(state['closed']),
        'wins': sum(1 for c in state['closed'] if c['pnl'] > 0)
    })

@app.route('/api/positions')
def positions():
    return jsonify(load()['pos'])

@app.route('/api/closed')
def closed():
    return jsonify(load()['closed'][-50:])

@app.route('/api/logs')
def logs():
    try:
        with open(LOG_FILE, 'r') as f:
            lines = f.readlines()
        recent = lines[-100:] if len(lines) > 100 else lines
        events = [json.loads(line) for line in recent]
        return jsonify(events)
    except:
        return jsonify([])

@app.route('/api/news')
def news():
    import feedparser
    feeds = [
        'https://cointelegraph.com/rss',
        'https://www.coindesk.com/arc/outboundfeeds/rss/'
    ]
    all_news = []
    for feed_url in feeds:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries[:15]:
                all_news.append({
                    'title': entry.get('title', ''),
                    'link': entry.get('link', ''),
                    'published': entry.get('published', '')
                })
        except:
            continue
    return jsonify(all_news[:30])

@app.route('/api/start', methods=['POST'])
def start():
    if current_user.username != 'BaronSamday':
        return jsonify({'error': 'Admin only'}), 403
    if is_running():
        return jsonify({'error': 'Already running'}), 400
    subprocess.Popen(
        ['python', SCRIPT],
        stdout=open('nohup.out', 'a'),
        stderr=subprocess.STDOUT
    )
    return jsonify({'success': True})

@app.route('/api/stop', methods=['POST'])
def stop():
    if current_user.username != 'BaronSamday':
        return jsonify({'error': 'Admin only'}), 403
    pid = get_pid()
    if pid:
        os.kill(int(pid), signal.SIGTERM)
        return jsonify({'success': True})
    return jsonify({'error': 'Not running'}), 400

@app.route('/api/reset', methods=['POST'])
def reset():
    if current_user.username != 'BaronSamday':
        return jsonify({'error': 'Admin only'}), 403
    if is_running():
        return jsonify({'error': 'Stop bot first'}), 400
    for f in [STATE_FILE, LOG_FILE, 'nohup.out']:
        if os.path.exists(f):
            os.remove(f)
    return jsonify({'success': True})

@app.route('/api/current_user')
def current_user_api():
    if current_user.is_authenticated:
        return jsonify({
            'username': current_user.username,
            'authenticated': True,
            'is_admin': current_user.username == 'BaronSamday'
        })
    return jsonify({'authenticated': False, 'is_admin': False})

def start_bot_in_background():
    """Запуск бота в фоновом потоке (для Render)"""
    import threading
    import subprocess
    def run_bot():
        try:
            subprocess.run(['python', 'memecoin_desk.py'], 
                          stdout=open('bot.log', 'a'),
                          stderr=subprocess.STDOUT)
        except Exception as e:
            print(f"Bot error: {e}")
    t = threading.Thread(target=run_bot, daemon=True)
    t.start()
    print("✅ Бот запущен в потоке")




@app.route('/api/stats')
def stats():
    state = load()
    closed = state.get('closed', [])
    pos = state.get('pos', {})
    total = len(closed)
    wins = sum(1 for c in closed if c.get('pnl', 0) > 0)
    losses = total - wins
    win_rate = (wins / total * 100) if total else 0
    total_pnl = sum(c.get('pnl', 0) for c in closed)
    gross_profit = sum(c.get('pnl', 0) for c in closed if c.get('pnl', 0) > 0)
    gross_loss = abs(sum(c.get('pnl', 0) for c in closed if c.get('pnl', 0) < 0))
    pf = (gross_profit / gross_loss) if gross_loss > 0 else (999.0 if gross_profit > 0 else 0)
    avg_win = (gross_profit / wins) if wins else 0
    avg_loss = (gross_loss / losses) if losses else 0
    best = max(closed, key=lambda c: c.get('pnl', 0)) if closed else None
    worst = min(closed, key=lambda c: c.get('pnl', 0)) if closed else None
    durs = [(c['ts'] - c['entry_ts']) for c in closed if 'ts' in c and 'entry_ts' in c]
    avg_dur = sum(durs) / len(durs) if durs else 0
    return jsonify({
        'total_trades': total, 'wins': wins, 'losses': losses,
        'win_rate': round(win_rate, 1),
        'total_pnl': round(total_pnl, 2),
        'avg_pnl': round((total_pnl / total) if total else 0, 2),
        'avg_win': round(avg_win, 2), 'avg_loss': round(avg_loss, 2),
        'profit_factor': round(pf, 2),
        'best_trade': best, 'worst_trade': worst,
        'avg_duration_sec': int(avg_dur),
        'equity': equity(state), 'cash': state.get('cash', 1000),
        'open_positions': len(pos)
    })


@app.route('/api/equity_history')
def equity_history():
    state = load()
    closed = sorted([c for c in state.get('closed', []) if 'ts' in c], key=lambda c: c['ts'])
    history = [{'ts': 0, 'equity': 1000.0}]
    eq = 1000.0
    for c in closed:
        eq += c.get('pnl', 0)
        history.append({'ts': c['ts'], 'equity': round(eq, 2)})
    history.append({'ts': int(time.time()), 'equity': round(equity(state), 2)})
    return jsonify(history)


if __name__ == '__main__':
    # Автозапуск бота на Render
    if os.environ.get('PORT'):
        start_bot_in_background()
    
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
