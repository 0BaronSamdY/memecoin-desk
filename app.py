#!/usr/bin/env python3
"""
Memecoin Desk — Flask server (Render + Termux compatible).
Исправлено по аудиту от 8 декабря 2026:
  - /api/news: try/except + кэш RSS + fallback на [] вместо 500
  - /api/equity_history: убрана дата 1/1/1970, добавлен empty state
  - /api/logs: шум rate_limited свёрнут, добавлен статус источника
  - /api/health: endpoint для cron-job.org (пинг Render)
  - /api/data_status: индикатор состояния данных для верхней панели
  - /api/status: добавлен last_update timestamp
"""
import json
import os
import time
import signal
import subprocess
import threading
from flask import Flask, render_template, jsonify, request, redirect, url_for, flash
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from memecoin_desk import equity, load, C

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'fallback-secret-key-change-me')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ------------------------------ USERS ------------------------------
USERS_FILE = "users.json"

def load_users():
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            return {}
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
    print("✅ Создан админ: BaronSamday")

STATE_FILE = "paper_state.json"
LOG_FILE = "desk_log.jsonl"
SCRIPT = "memecoin_desk.py"

# ------------------------------ HELPERS ------------------------------
def get_pid():
    try:
        result = subprocess.run(['pgrep', '-f', SCRIPT],
                                capture_output=True, text=True)
        return result.stdout.strip()
    except Exception:
        return None

def is_running():
    return get_pid() is not None

def safe_load_state():
    """Загрузка состояния с fallback на пустой state (защита от битого JSON)."""
    try:
        s = load()
        # Гарантируем наличие ключей
        s.setdefault('cash', C.equity)
        s.setdefault('pos', {})
        s.setdefault('closed', [])
        s.setdefault('holders', {})
        s.setdefault('seen', {})
        return s
    except Exception as e:
        print(f"[state] load error: {e}")
        return dict(cash=C.equity, pos={}, closed=[], holders={}, seen={})

# ------------------------------ RSS CACHE ------------------------------
_news_cache = {"data": [], "ts": 0}
NEWS_TTL = 300  # 5 минут — не парсим RSS чаще

# ------------------------------ PAGES ------------------------------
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

# ------------------------------ API: BRAIN ------------------------------
@app.route('/api/brain')
def api_brain():
    try:
        import brain as _b
        b = _b.load()
        return jsonify(ok=True, brain=b, prior=_b.PRIOR, buckets=_b.BUCKETS,
                       size_cap_pct=8,
                       size_now_pct=round(8 * _b.size_coef(), 2))
    except Exception as e:
        print(f"[brain] error: {e}")
        return jsonify(ok=False, error=str(e), brain={}, prior=[], buckets={},
                       size_cap_pct=8, size_now_pct=8.0)

# ------------------------------ API: STATUS ------------------------------
@app.route('/api/status')
def status():
    state = safe_load_state()
    # last_update = mtime файла состояния
    try:
        last_update = int(os.path.getmtime(STATE_FILE)) if os.path.exists(STATE_FILE) else 0
    except Exception:
        last_update = 0
    return jsonify({
        'running': is_running(),
        'equity': equity(state),
        'cash': state['cash'],
        'open_positions': len(state['pos']),
        'closed_positions': len(state['closed']),
        'wins': sum(1 for c in state['closed'] if c.get('pnl', 0) > 0),
        'last_update': last_update,
        'last_update_ago': int(time.time() - last_update) if last_update else None,
    })

# ------------------------------ API: DATA STATUS (индикатор) ------------------------------
@app.route('/api/data_status')
def data_status():
    """
    Для верхней панели: 🟢 свежо / 🟡 rate limit / 🔴 недоступно.
    Считывает последние события из desk_log.jsonl.
    """
    try:
        state = safe_load_state()
        last_update = int(os.path.getmtime(STATE_FILE)) if os.path.exists(STATE_FILE) else 0
        age = int(time.time() - last_update) if last_update else 9999

        # Читаем последние 50 строк лога
        rate_limited_recent = 0
        last_error_ts = 0
        if os.path.exists(LOG_FILE):
            with open(LOG_FILE, 'r') as f:
                lines = f.readlines()[-50:]
            for ln in lines:
                try:
                    ev = json.loads(ln)
                    if ev.get('err') == 'rate limited' and ev.get('ts', 0) > time.time() - 120:
                        rate_limited_recent += 1
                    if ev.get('event') == 'error':
                        last_error_ts = max(last_error_ts, ev.get('ts', 0))
                except Exception:
                    continue

        if not is_running():
            level, msg = 'red', 'Сервис остановлен'
        elif rate_limited_recent >= 3:
            level, msg = 'yellow', f'Источник ограничил запросы ({rate_limited_recent}× за 2 мин)'
        elif age > 300:
            level, msg = 'red', f'Нет обновлений {age // 60} мин'
        elif age > 180:
            level, msg = 'yellow', f'Данные обновлены {age} сек назад'
        else:
            level, msg = 'green', f'Данные обновлены {age} сек назад'

        return jsonify({
            'level': level,
            'message': msg,
            'age_sec': age,
            'rate_limited_count': rate_limited_recent,
            'running': is_running(),
        })
    except Exception as e:
        print(f"[data_status] error: {e}")
        return jsonify({'level': 'red', 'message': 'Не удалось прочитать статус',
                        'age_sec': None, 'rate_limited_count': 0, 'running': False})

# ------------------------------ API: POSITIONS / CLOSED ------------------------------
@app.route('/api/positions')
def positions():
    state = safe_load_state()
    return jsonify(state.get('pos', {}))

@app.route('/api/closed')
def closed():
    state = safe_load_state()
    return jsonify(state.get('closed', [])[-50:])

# ------------------------------ API: LOGS (с фильтрацией шума) ------------------------------
@app.route('/api/logs')
def logs():
    """Возвращает последние события, сворачивая подряд идущие rate_limited в одну запись."""
    try:
        if not os.path.exists(LOG_FILE):
            return jsonify([])
        with open(LOG_FILE, 'r') as f:
            lines = f.readlines()
        recent = lines[-100:] if len(lines) > 100 else lines
        events = []
        rl_streak = 0
        for line in recent:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            # Сворачиваем подряд идущие rate_limited
            if ev.get('err') == 'rate limited':
                rl_streak += 1
                continue
            if rl_streak > 0:
                events.append({
                    'ts': ev.get('ts', 0),
                    'event': 'rate_limited_summary',
                    'count': rl_streak,
                    'note': f'Источник ограничил запросы ×{rl_streak}, система ждёт',
                })
                rl_streak = 0
            events.append(ev)
        if rl_streak > 0:
            events.append({
                'ts': int(time.time()),
                'event': 'rate_limited_summary',
                'count': rl_streak,
                'note': f'Источник ограничил запросы ×{rl_streak}, система ждёт',
            })
        return jsonify(events)
    except Exception as e:
        print(f"[logs] error: {e}")
        return jsonify([])

# ------------------------------ API: NEWS (исправлено) ------------------------------
@app.route('/api/news')
def news():
    """
    RSS-лента новостей. Кэш 5 минут. При ошибке — [] вместо 500.
    """
    global _news_cache
    now = time.time()

    # Отдаём кэш, если свежий
    if _news_cache['data'] and (now - _news_cache['ts'] < NEWS_TTL):
        return jsonify(_news_cache['data']), 200

    try:
        import feedparser
    except ImportError:
        print("[news] feedparser не установлен — вернули пустой список")
        return jsonify([]), 200

    feeds = [
        ('https://cointelegraph.com/rss', 'Cointelegraph'),
        ('https://www.coindesk.com/arc/outboundfeeds/rss/', 'CoinDesk'),
    ]
    all_news = []
    errors = []
    for feed_url, source in feeds:
        try:
            feed = feedparser.parse(feed_url)
            if not feed.entries:
                errors.append(f"{source}: нет записей")
                continue
            for entry in feed.entries[:15]:
                all_news.append({
                    'title': entry.get('title', ''),
                    'link': entry.get('link', ''),
                    'published': entry.get('published', ''),
                    'source': source,
                })
        except Exception as e:
            errors.append(f"{source}: {e}")
            continue

    # Сортировка по published (обратно), берём топ-30
    all_news.sort(key=lambda x: x.get('published', ''), reverse=True)
    all_news = all_news[:30]

    # Обновляем кэш (даже если пусто — чтобы не долбить RSS каждые 5 сек)
    _news_cache = {"data": all_news, "ts": now}

    if errors:
        print(f"[news] partial errors: {errors}")

    return jsonify(all_news), 200

# ------------------------------ API: HEALTH (для cron-job.org) ------------------------------
@app.route('/health')
def health():
    """Пинг для cron-job.org — держит Render awake. Ответ <10ms."""
    return jsonify({'status': 'ok', 'ts': int(time.time()),
                    'running': is_running()}), 200

# ------------------------------ API: CONTROL (admin only) ------------------------------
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
        try:
            os.kill(int(pid), signal.SIGTERM)
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    return jsonify({'error': 'Not running'}), 400

@app.route('/api/reset', methods=['POST'])
def reset():
    if current_user.username != 'BaronSamday':
        return jsonify({'error': 'Admin only'}), 403
    if is_running():
        return jsonify({'error': 'Stop bot first'}), 400
    for f in [STATE_FILE, LOG_FILE, 'nohup.out']:
        if os.path.exists(f):
            try:
                os.remove(f)
            except Exception as e:
                print(f"[reset] cannot remove {f}: {e}")
    return jsonify({'success': True})

@app.route('/api/current_user')
def current_user_api():
    if current_user.is_authenticated:
        return jsonify({
            'username': current_user.username,
            'authenticated': True,
            'is_admin': current_user.username == 'BaronSamday',
        })
    return jsonify({'authenticated': False, 'is_admin': False})

# ------------------------------ API: STATS ------------------------------
@app.route('/api/stats')
def stats():
    state = safe_load_state()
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
    durs = [(c['ts'] - c['entry_ts']) for c in closed
            if 'ts' in c and 'entry_ts' in c]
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
        'equity': equity(state), 'cash': state.get('cash', C.equity),
        'open_positions': len(pos),
        # Для empty state на фронте
        'has_data': total > 0,
        'empty_reason': None if total else 'История появится после первой сделки',
    })

# ------------------------------ API: EQUITY HISTORY (исправлено) ------------------------------
@app.route('/api/equity_history')
def equity_history():
    """
    Исправлено: убрана точка ts=0 (1/1/1970).
    Если сделок нет — возвращаем только текущую точку с реальным ts.
    """
    state = safe_load_state()
    closed = sorted([c for c in state.get('closed', []) if 'ts' in c],
                    key=lambda c: c['ts'])
    now = int(time.time())

    if not closed:
        # Нет сделок — одна точка с текущим временем и стартовым капиталом
        return jsonify([{'ts': now, 'equity': round(C.equity, 2)}]), 200

    history = [{'ts': closed[0]['ts'], 'equity': round(C.equity, 2)}]
    eq = C.equity
    for c in closed:
        eq += c.get('pnl', 0)
        history.append({'ts': c['ts'], 'equity': round(eq, 2)})
    history.append({'ts': now, 'equity': round(equity(state), 2)})
    return jsonify(history), 200

# ------------------------------ BACKGROUND BOT (Render) ------------------------------
def start_bot_in_background():
    """Запуск бота в фоновом потоке (для Render)."""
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

# ------------------------------ MAIN ------------------------------
if __name__ == '__main__':
    # Автозапуск бота на Render
    if os.environ.get('PORT'):
        start_bot_in_background()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
