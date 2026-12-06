import os
import requests

BOT_TOKEN = os.environ.get('TG_BOT_TOKEN', '')
CHAT_ID = os.environ.get('TG_CHAT_ID', '')

def _send(text):
    if not BOT_TOKEN or not CHAT_ID:
        return
    try:
        url = f'https://api.telegram.org/bot{BOT_TOKEN}/sendMessage'
        requests.post(url, json={
            'chat_id': CHAT_ID,
            'text': text,
            'parse_mode': 'HTML'
        }, timeout=5)
    except Exception as e:
        print(f"TG send error: {e}")

def notify_buy(symbol, amount, price, total):
    _send(f"🟢 <b>ПОКУПКА</b>\n"
          f"Токен: <code>{symbol}</code>\n"
          f"Количество: {amount}\n"
          f"Цена: ${price:.6f}\n"
          f"Сумма: ${total:.2f}")

def notify_sell(symbol, amount, price, total, pnl, pnl_pct):
    emoji = "🟢" if pnl >= 0 else "🔴"
    sign = "+" if pnl >= 0 else ""
    _send(f"{emoji} <b>ПРОДАЖА</b>\n"
          f"Токен: <code>{symbol}</code>\n"
          f"Количество: {amount}\n"
          f"Цена: ${price:.6f}\n"
          f"Сумма: ${total:.2f}\n"
          f"P&L: {sign}${pnl:.2f} ({sign}{pnl_pct:.1f}%)")

def notify_signal(symbol, reason):
    _send(f"🎯 <b>СИГНАЛ</b>\n"
          f"Токен: <code>{symbol}</code>\n"
          f"Причина: {reason}")

def notify_error(err):
    _send(f"🚨 <b>ОШИБКА БОТА</b>\n"
          f"<code>{str(err)[:200]}</code>")

def daily_report(stats):
    _send(f"📊 <b>ЕЖЕДНЕВНЫЙ ОТЧЁТ</b>\n"
          f"Сделок: {stats.get('total_trades', 0)}\n"
          f"Win Rate: {stats.get('win_rate', 0)}%\n"
          f"P&L: ${stats.get('total_pnl', 0):.2f}\n"
          f"Profit Factor: {stats.get('profit_factor', 0)}")
