import os
import re
import sys
import time
import json
import threading
import subprocess
from datetime import datetime, timezone

import requests
import sqlite3
from flask import Flask, request
from dotenv import load_dotenv

# -------------------------
# CONFIG
# -------------------------
load_dotenv()

LOCAL_PORT = 5000
LOCAL_URL = f"http://localhost:{LOCAL_PORT}"
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/monobank-webhook")

API_TOKEN = os.getenv("API_TOKEN")  # Monobank personal token
DB_PATH = os.getenv("DB_PATH") or "donate.db"

URL_RE = re.compile(r"https://[a-zA-Z0-9\-]+\.trycloudflare\.com")
CLOUDFLARED_CMD = ["cloudflared", "tunnel", "--url", LOCAL_URL, "--protocol", "http2"]

# -------------------------
# DB
# -------------------------
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def ensure_schema():
    """
    Під твою поточну модель: users(user_id, username, full_name, paid_cents)
    Якщо таблиця вже є — нічого не ламаємо.
    """
    con = db()
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            paid_cents INTEGER NOT NULL DEFAULT 0
        )
    """)
    con.commit()
    con.close()

def user_exists(user_id: int) -> bool:
    con = db()
    cur = con.cursor()
    cur.execute("SELECT 1 FROM users WHERE user_id=? LIMIT 1", (user_id,))
    ok = cur.fetchone() is not None
    con.close()
    return ok

def add_paid_cents_if_user_exists(user_id: int, add_cents: int) -> tuple[bool, int]:
    """
    Якщо юзер існує — додає paid_cents += add_cents.
    Повертає (updated, new_paid_cents)
    """
    con = db()
    cur = con.cursor()

    cur.execute("SELECT paid_cents FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        con.close()
        return False, 0

    new_val = int(row["paid_cents"]) + int(add_cents)
    cur.execute("UPDATE users SET paid_cents=? WHERE user_id=?", (new_val, user_id))
    con.commit()
    con.close()
    return True, new_val

# -------------------------
# PRETTY CONSOLE LOGGING
# -------------------------
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
MAGENTA = "\033[35m"

def now_local():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def pretty_json(obj) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        return repr(obj)

def log_block(title: str, color: str, body: str):
    line = "─" * 56
    print(f"{color}{BOLD}{line}{RESET}")
    print(f"{color}{BOLD}{title}{RESET}  {DIM}{now_local()}{RESET}")
    print(f"{color}{BOLD}{line}{RESET}")
    print(body)
    print()

def log_event_header(ok: bool, amount_uah: float | None, comment: str | None):
    status = f"{GREEN}OK{RESET}" if ok else f"{YELLOW}IGNORED{RESET}"
    a = f"{amount_uah:.2f} грн" if amount_uah is not None else "-"
    c = comment if comment is not None else "-"
    print(f"{CYAN}🔔 EVENT{RESET} [{status}]  amount={BOLD}{a}{RESET}  comment={BOLD}{c}{RESET}  {DIM}{now_local()}{RESET}")

# -------------------------
# MONOBANK
# -------------------------
def set_monobank_webhook(webhook_url: str) -> None:
    if not API_TOKEN:
        print("❌ API_TOKEN (Monobank) не заданий у .env — не можу встановити webhook.")
        return

    r = requests.post(
        "https://api.monobank.ua/personal/webhook",
        headers={"X-Token": API_TOKEN},
        json={"webHookUrl": webhook_url},
        timeout=10
    )
    print(f"✅ Monobank webhook set: status={r.status_code}, response={r.text!r}")

def start_cloudflared_and_get_url() -> tuple[subprocess.Popen, str]:
    try:
        proc = subprocess.Popen(
            CLOUDFLARED_CMD,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except FileNotFoundError:
        raise RuntimeError("❌ Не знайдено 'cloudflared' у PATH. Перезапусти консоль або додай у PATH.")

    found = {"base_url": None}

    def reader():
        for line in proc.stdout:
            if not line:
                continue
            print(f"{DIM}[cloudflared]{RESET} {line}", end="")
            m = URL_RE.search(line)
            if m and not found["base_url"]:
                found["base_url"] = m.group(0)

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    deadline = time.time() + 15
    while time.time() < deadline:
        if found["base_url"]:
            return proc, found["base_url"]
        if proc.poll() is not None:
            break
        time.sleep(0.2)

    proc.terminate()
    raise RuntimeError("❌ Не вдалося отримати trycloudflare URL. Перевір, чи cloudflared запускається без помилок.")

def run_flask():
    app.run(port=LOCAL_PORT, threaded=True)

def wait_until_local_ready():
    url = f"http://127.0.0.1:{LOCAL_PORT}{WEBHOOK_PATH}"
    for _ in range(30):
        try:
            r = requests.get(url, timeout=1)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False

def wait_until_public_ready(public_url: str):
    for i in range(60):
        try:
            r = requests.get(public_url, timeout=3)
            print(f"{DIM} public check #{i+1}:{RESET} {r.status_code}")
            if r.status_code == 200:
                return True
        except Exception as e:
            print(f"{DIM} public check #{i+1}:{RESET} exception -> {e}")
        time.sleep(0.5)
    return False

# -------------------------
# WEBHOOK
# -------------------------
app = Flask(__name__)

@app.route(WEBHOOK_PATH, methods=["GET", "POST"])
def monobank_webhook():
    if request.method == "GET":
        return "OK", 200

    data = request.get_json(silent=True) or {}

    event = (data.get("data") or {})
    item = (event.get("statementItem") or {})

    amount_cents = int(item.get("amount") or 0)      # в копійках
    amount_uah = amount_cents / 100.0
    comment = str(item.get("comment") or "").strip()

    # ЛОГ: все що прийшло
    log_event_header(ok=False, amount_uah=amount_uah, comment=comment)
    log_block("RAW PAYLOAD", MAGENTA, pretty_json(data))

    # Фільтр: тільки позитивні суми
    if amount_cents <= 0:
        log_block("SKIP", YELLOW, "amount_cents <= 0")
        return "OK", 200

    # Фільтр: comment має бути user_id
    if not comment.isdigit():
        log_block("SKIP", YELLOW, "comment is not numeric user_id")
        return "OK", 200

    user_id = int(comment)
    now_iso = datetime.now(timezone.utc).isoformat()

    updated, new_paid = add_paid_cents_if_user_exists(user_id=user_id, add_cents=amount_cents)

    if updated:
        body = (
            f"✅ user_id: {user_id}\n"
            f"💸 add: {amount_uah:.2f} грн ({amount_cents} cents)\n"
            f"🧾 new paid_cents: {new_paid}\n"
            f"🕒 at: {now_iso}"
        )
        log_block("BOT PAYMENT MATCHED (UPDATED)", GREEN, body)
    else:
        body = (
            f"⚠️ user_id: {user_id}\n"
            f"💸 amount: {amount_uah:.2f} грн ({amount_cents} cents)\n"
            f"❌ user not found in DB -> ignore\n"
            f"🕒 at: {now_iso}"
        )
        log_block("PAYMENT IGNORED (USER NOT FOUND)", RED, body)

    return "OK", 200

# -------------------------
# MAIN
# -------------------------
def copy_to_clipboard(text: str) -> None:
    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        r.clipboard_clear()
        r.clipboard_append(text)
        r.update()
        r.destroy()
    except Exception:
        pass

def main():
    ensure_schema()
    print("✅ Ініціалізація завершена.")
    print(f"▶️ Flask webhook слухає {LOCAL_URL}{WEBHOOK_PATH}")

    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    if not wait_until_local_ready():
        raise RuntimeError("❌ Flask не піднявся локально (GET не дає 200). Перевір WEBHOOK_PATH і порт.")

    print("\nЗапускаю cloudflared тунель...")
    cloudflared_proc, base_url = start_cloudflared_and_get_url()

    webhook_public_url = f"{base_url}{WEBHOOK_PATH}"
    print("\n✅ Webhook URL для Monobank:", webhook_public_url)
    copy_to_clipboard(webhook_public_url)
    print("Webhook URL скопійовано в буфер обміну.")

    print("Чекаю поки public URL стане доступним (GET -> 200)...")
    if not wait_until_public_ready(webhook_public_url):
        print("❌ Public URL не став доступним. Перезапусти.")
        cloudflared_proc.terminate()
        return

    print("\n🔧 Встановлюю webhook у Monobank...")
    set_monobank_webhook(webhook_public_url)

    print("\n✅ Готово. Ctrl+C щоб зупинити.")
    try:
        while True:
            time.sleep(1)
            if cloudflared_proc.poll() is not None:
                print("❌ cloudflared завершився")
                break
    except KeyboardInterrupt:
        pass
    finally:
        cloudflared_proc.terminate()

if __name__ == "__main__":
    main()
