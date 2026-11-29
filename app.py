#!/usr/bin/env python3
import json
import subprocess
import os
import signal
from flask import Flask, render_template, jsonify
from memecoin_desk import equity, load, C

app = Flask(__name__)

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

@app.route('/')
def index():
    return render_template('index.html')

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
    state = load()
    return jsonify(state['pos'])

@app.route('/api/closed')
def closed():
    state = load()
    return jsonify(state['closed'][-50:])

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
    if is_running():
        return jsonify({'error': 'Already running'}), 400
    subprocess.Popen(
        ['nohup', 'python', SCRIPT, '&'],
        stdout=open('nohup.out', 'a'),
        stderr=subprocess.STDOUT
    )
    return jsonify({'success': True})

@app.route('/api/stop', methods=['POST'])
def stop():
    pid = get_pid()
    if pid:
        os.kill(int(pid), signal.SIGTERM)
        return jsonify({'success': True})
    return jsonify({'error': 'Not running'}), 400

@app.route('/api/reset', methods=['POST'])
def reset():
    if is_running():
        return jsonify({'error': 'Stop bot first'}), 400
    for f in [STATE_FILE, LOG_FILE, 'nohup.out']:
        if os.path.exists(f):
            os.remove(f)
    return jsonify({'success': True})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
