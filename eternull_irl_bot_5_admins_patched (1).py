# ETERNULL | IRL - Rubika shop bot
# Standard-library only: no pip installation required.
#
# IMPORTANT:
# 1) The token previously posted in chat is exposed. Revoke/regenerate it in Rubika BotFather.
# 2) Put the NEW token below.
# 3) Run the bot, then from the intended admin account (@Eternull_irl)
#    send: /setadmin odin1313 (up to five accounts)
#    The bot will save that account's chat_id automatically.

import json
import secrets
import random
import sqlite3
import time
import urllib.request
import urllib.error

TOKEN = "PASTE_NEW_TOKEN_HERE"
ADMIN_USERNAME = "@Eternull_irl"  # Display/reference only; Rubika sends messages using chat_id.
ADMIN_SETUP_CODE = "odin1313"

API_BASE = "https://botapi.rubika.ir/v3/"
DB = sqlite3.connect("eternull_orders.db")
DB.execute("""
CREATE TABLE IF NOT EXISTS orders (
    tracking TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    total INTEGER NOT NULL,
    status TEXT NOT NULL,
    created TEXT NOT NULL
)
""")
DB.execute("""
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
""")
DB.execute("""
CREATE TABLE IF NOT EXISTS admins (
    chat_id TEXT PRIMARY KEY,
    added_at TEXT NOT NULL
)
""")
DB.execute("""
CREATE TABLE IF NOT EXISTS wheel_spins (
    chat_id TEXT PRIMARY KEY,
    last_spin REAL NOT NULL,
    prize TEXT NOT NULL
)
""")

# Migrate the previous single-admin setting without losing the existing admin.
legacy_admin = DB.execute(
    "SELECT value FROM settings WHERE key='admin_chat_id'"
).fetchone()
if legacy_admin:
    DB.execute(
        "INSERT OR IGNORE INTO admins (chat_id, added_at) VALUES (?, ?)",
        (str(legacy_admin[0]), time.strftime("%Y-%m-%d %H:%M:%S"))
    )
DB.commit()


def get_admin_chat_ids():
    rows = DB.execute(
        "SELECT chat_id FROM admins ORDER BY added_at, chat_id"
    ).fetchall()
    return [row[0] for row in rows]


def add_admin_chat_id(chat_id):
    DB.execute(
        "INSERT OR IGNORE INTO admins (chat_id, added_at) VALUES (?, ?)",
        (str(chat_id), time.strftime("%Y-%m-%d %H:%M:%S"))
    )
    DB.commit()


# Prices are in toman, as supplied.
PRODUCTS = {
    "elytra": ("✈️ الایترا", 200),
    "skeleton": ("🩻 اسپانر اسکلتون", 15),
    "iron_golem": ("🧲 اسپانر آیرون گالم", 25),
    "netherite_kit": ("🥋 کیت ندرایتی", 35),
    "diamond_kit": ("🎽 کیت دایموندی", 20),
    "netherite_block": ("⬛ بلاک ندرایت", 40),
    "gilded_block": ("🧱 بلاک گیلدد", 5),
}
sessions = {}


def api(method, payload=None):
    url = API_BASE + TOKEN + "/" + method
    body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError("Network/API connection error: " + str(exc))

    if result.get("status") != "OK":
        raise RuntimeError("Rubika API error: " + str(result))
    return result.get("data") or {}


def keypad(rows):
    return {
        "rows": [
            {"buttons": [
                {"button_text": label, "id": button_id, "type": "Simple"}
                for label, button_id in row
            ]}
            for row in rows
        ],
        "resize_keyboard": True,
        "one_time_keyboard": False
    }


MAIN_KEYBOARD = keypad([
    [("🛒 خرید آیتم", "buy")],
    [("🎫 پیگیری سفارش", "track"), ("📞 پشتیبانی", "support")],
    [("گردونه شانسی⭕️", "wheel")]
])

WHEEL_COOLDOWN_SECONDS = 5 * 24 * 60 * 60
WHEEL_PRIZES = [
    "4 میل پول اترنال ام سی",
    "پوچ",
    "5 عدد کلید common",
    "1 اکانت نان اکسس",
    "پوچ",
]

# Inline/glass-style button shown beneath the welcome message.
FAQ_INLINE_KEYBOARD = {
    "rows": [
        {"buttons": [
            {"button_text": "❓ سوال", "id": "faq_why_buy", "type": "Simple"}
        ]}
    ]
}

FAQ_ANSWER = """چرا از ETERNULL IRL خرید کنید؟

1. ارائه آیتم‌های متنوع و باکیفیت سرور با قیمت مناسب.
2. خریدی سریع، آسان و مطمئن را تجربه می‌کنید.
3. تلاش می‌کنیم بهترین خدمات را به مشتریان ارائه دهیم.
4. رضایت و اعتماد شما اولویت اصلی ماست.
5. با خرید از ETERNULL IRL، تجربه‌ای بهتر و لذت‌بخش‌تر از بازی داشته باشید!"""


def send(chat_id, text, keys=None, inline_keys=None):
    payload = {"chat_id": str(chat_id), "text": text}
    if keys:
        payload["chat_keypad_type"] = "New"
        payload["chat_keypad"] = keys
    if inline_keys:
        payload["inline_keypad"] = inline_keys
    api("sendMessage", payload)


def products_keyboard():
    rows = []
    items = list(PRODUCTS.items())
    for i in range(0, len(items), 2):
        rows.append([
            (PRODUCTS[key][0], "product:" + key)
            for key, _price in items[i:i + 2]
        ])
    rows += [
        [("💵 پول گیم", "product:money")],
        [("🙏 آیتم درخواستی", "product:custom")],
        [("🔙 منوی اصلی", "home")]
    ]
    return keypad(rows)


def tracking_code():
    while True:
        code = "ETR-" + secrets.token_hex(4).upper()
        if DB.execute("SELECT 1 FROM orders WHERE tracking=?", (code,)).fetchone() is None:
            return code


def create_order(chat_id, state):
    code = tracking_code()
    created = time.strftime("%Y-%m-%d %H:%M:%S")
    status = state.get("status", "در انتظار ارسال رسید" if state.get("total", 0) > 0 else "در انتظار تأیید")
    product = state["product"]
    quantity = state["quantity"]
    total = state["total"]

    DB.execute(
        "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
        (code, str(chat_id), product, quantity, total, status, created)
    )
    DB.commit()

    if total > 0:
        state["step"] = "receipt"
        state["tracking"] = code
        send(chat_id, f"""✅ سفارش شما ثبت شد

🏪 eternull|IRL
📦 محصول: {product}
🔢 تعداد: {quantity}
💰 مبلغ: {total:,} تومان
🎫 کد پیگیری: {code}

💳 اطلاعات پرداخت:
6219861939713581
بنام: حمیدرضا محمدی

📸 لطفاً تصویر رسید پرداخت را همین‌جا ارسال کنید.
رسید حتماً باید ارسال شود!

❗️مهم❗️ ارسال رسید جعلی باعث مسدود شدن شما از سایت، کانال و ربات خواهد شد.

پس از ارسال، تصویر رسید برای ادمین جهت بررسی فرستاده می‌شود.
📌 وضعیت سفارش: {status}
📩 پشتیبانی: @Eternull_irl""")
    else:
        send(chat_id, f"""✅ سفارش ثبت شد

🏪 eternull|IRL
📦 محصول: {product}
🔢 تعداد: {quantity}
💰 مبلغ: {total:,} تومان

🎫 کد پیگیری: {code}
📌 وضعیت: {status}
📩 پشتیبانی: @Eternull_irl""", MAIN_KEYBOARD)

    admin_chat_ids = get_admin_chat_ids()
    if admin_chat_ids:
        admin_message = f"""🔥 سفارش جدید eternull|IRL

🎫 کد پیگیری: {code}
👤 شناسه چت مشتری: {chat_id}
📦 محصول: {product}
🔢 تعداد: {quantity}
💰 مبلغ: {total:,} تومان
📌 وضعیت: {status}
🕒 زمان: {created}

تکمیل: /done {code}
لغو: /reject {code}"""
        for admin_id in admin_chat_ids:
            try:
                send(admin_id, admin_message)
            except Exception as exc:
                print(f"Could not notify admin {admin_id}: {exc}")
    else:
        print("No admins linked yet. Send /setadmin odin1313 from each admin account.")


def process_update(update):
    kind = update.get("type")
    chat_id = update.get("chat_id")

    if not chat_id:
        return

    chat_id = str(chat_id)
    if chat_id not in sessions:
        sessions[chat_id] = {}

    state = sessions[chat_id]

    if kind == "StartedBot":
        print("Rubika chat_id:", chat_id)
        send(chat_id, "🔥 به فروشگاه eternull|IRL خوش آمدید!", MAIN_KEYBOARD, FAQ_INLINE_KEYBOARD)
        return

    if kind != "NewMessage":
        return

    message = update.get("new_message") or {}
    if message.get("sender_type") == "Bot":
        return

    text = (message.get("text") or "").strip()
    aux = message.get("aux_data") or {}
    button = aux.get("button_id")

    # While an order awaits payment proof, forward the customer's image message
    # itself to the registered admins (so they receive the original attachment).
    if state.get("step") == "receipt":
        file_info = message.get("file") or message.get("photo") or message.get("media")
        message_id = message.get("message_id")
        is_image = bool(file_info or message.get("file_id"))
        if isinstance(file_info, dict):
            file_name = str(file_info.get("file_name", "")).lower()
            file_type = str(file_info.get("type", "")).lower()
            if file_name and not file_name.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                is_image = False
            if file_type and file_type not in ("image", "photo", "file"):
                is_image = False

        if not is_image or not message_id:
            send(chat_id, "📸 لطفاً فقط تصویر رسید پرداخت را به‌صورت عکس ارسال کنید.")
            return

        admin_ids = get_admin_chat_ids()
        if not admin_ids:
            send(chat_id, "⚠️ هنوز ادمینی به ربات متصل نشده است. لطفاً با پشتیبانی تماس بگیرید.")
            return

        tracking = state.get("tracking", "")
        for admin_id in admin_ids:
            try:
                send(admin_id, f"""🧾 رسید پرداخت جدید

🎫 کد پیگیری: {tracking}
👤 شناسه چت مشتری: {chat_id}
📩 تصویر رسید در پیام بعدی ارسال می‌شود.""")
                api("forwardMessage", {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "to_chat_id": admin_id
                })
            except Exception as exc:
                print(f"Could not forward receipt to admin {admin_id}: {exc}")

        send(chat_id, f"✅ تصویر رسید شما برای ادمین ارسال شد و در انتظار بررسی است.\n🎫 کد پیگیری: {tracking}", MAIN_KEYBOARD)
        state.clear()
        return

    # Register up to five admin accounts using the shared setup code.
    if text.startswith("/setadmin"):
        parts = text.split(maxsplit=1)
        if len(parts) != 2 or parts[1] != ADMIN_SETUP_CODE:
            send(chat_id, "❌ کد اتصال ادمین اشتباه است.")
            return

        admin_ids = get_admin_chat_ids()
        if chat_id in admin_ids:
            send(chat_id, f"ℹ️ این حساب از قبل ادمین است. تعداد ادمین‌ها: {len(admin_ids)}/5")
            return
        if len(admin_ids) >= 5:
            send(chat_id, "❌ ظرفیت ادمین‌ها تکمیل است؛ حداکثر ۵ ادمین می‌توانند ثبت شوند.")
            return

        add_admin_chat_id(chat_id)
        new_count = len(get_admin_chat_ids())
        send(chat_id, f"✅ حساب شما با موفقیت ادمین شد. از این به بعد اعلان سفارش‌ها را دریافت می‌کنید و می‌توانید با /done CODE سفارش را تکمیل، با /reject CODE لغو، و با /m CHAT_ID پیام مستقیم ارسال کنید.\n\n👥 تعداد ادمین‌های ثبت‌شده: {new_count}/5", MAIN_KEYBOARD)
        print(f"Admin linked. Total admins: {new_count}/5")
        return

    # Every registered admin can manage order statuses.
    if chat_id in get_admin_chat_ids():
        parts = text.split(maxsplit=2)
        if len(parts) == 3 and parts[0] == "/m":
            target_chat_id, outgoing_text = parts[1], parts[2]
            try:
                send(target_chat_id, outgoing_text, MAIN_KEYBOARD)
                send(chat_id, f"✅ پیام از طریق خود ربات برای شناسه {target_chat_id} ارسال شد.")
            except Exception as exc:
                send(chat_id, f"❌ ارسال پیام انجام نشد: {exc}")
            return

        parts = text.split()
        if len(parts) == 2 and parts[0] in ("/done", "/reject"):
            code = parts[1].upper()
            row = DB.execute(
                "SELECT customer FROM orders WHERE tracking=?", (code,)
            ).fetchone()
            if not row:
                send(chat_id, "❌ کد سفارش پیدا نشد.")
                return
            new_status = "تکمیل شده" if parts[0] == "/done" else "لغو شده"
            DB.execute("UPDATE orders SET status=? WHERE tracking=?", (new_status, code))
            DB.commit()
            send(chat_id, f"وضعیت سفارش {code}: {new_status}")
            send(row[0], f"📦 وضعیت سفارش {code} تغییر کرد: {new_status}", MAIN_KEYBOARD)
            return

    if text == "/start":
        send(chat_id, "🔥 به فروشگاه eternull|IRL خوش آمدید!", MAIN_KEYBOARD, FAQ_INLINE_KEYBOARD)
        return

    if button == "home":
        sessions[chat_id] = {}
        send(chat_id, "🏠 منوی اصلی فروشگاه", MAIN_KEYBOARD)
        return

    if button == "buy" or text == "🛒 خرید آیتم":
        state.clear()
        send(chat_id, "🛒 محصول موردنظر را انتخاب کنید:", products_keyboard())
        return

    if button == "support" or text == "📞 پشتیبانی":
        send(chat_id, "📩 پشتیبانی: @Eternull_irl", MAIN_KEYBOARD)
        return

    if button == "wheel" or text == "گردونه شانسی⭕️":
        now = time.time()
        previous = DB.execute(
            "SELECT last_spin FROM wheel_spins WHERE chat_id=?", (chat_id,)
        ).fetchone()
        if previous and now - previous[0] < WHEEL_COOLDOWN_SECONDS:
            remaining = int(WHEEL_COOLDOWN_SECONDS - (now - previous[0]))
            days = remaining // 86400
            hours = (remaining % 86400) // 3600
            send(chat_id, f"""⏳ هر ۵ روز فقط یک بار می‌توانی گردونه را بچرخانی.
زمان باقی‌مانده: {days} روز و {hours} ساعت""", MAIN_KEYBOARD)
            return

        prize = random.choice(WHEEL_PRIZES)
        DB.execute(
            "INSERT OR REPLACE INTO wheel_spins (chat_id, last_spin, prize) VALUES (?, ?, ?)",
            (chat_id, now, prize)
        )
        DB.commit()
        send(chat_id, f"""⭕️ گردونه چرخید...

🎉 جایزه شما: {prize}

برای شرکت دوباره باید ۵ روز صبر کنی.""", MAIN_KEYBOARD)

        admin_ids = get_admin_chat_ids()
        admin_notice = f"#گردونه | جایزه: {prize} | آیدی: {chat_id}"
        for admin_id in admin_ids:
            try:
                send(admin_id, admin_notice)
            except Exception as exc:
                print(f"Could not notify admin {admin_id} about wheel spin: {exc}")
        return

    if button == "track" or text == "🎫 پیگیری سفارش":
        state["step"] = "tracking"
        send(chat_id, "🎫 کد پیگیری سفارش را بفرستید:")
        return

    if state.get("step") == "tracking":
        order = DB.execute(
            """SELECT product, quantity, total, status, created
               FROM orders WHERE tracking=? AND customer=?""",
            (text.upper(), chat_id)
        ).fetchone()
        if order:
            send(chat_id, f"""📦 اطلاعات سفارش
🎫 کد: {text.upper()}
📦 محصول: {order[0]}
🔢 تعداد: {order[1]}
💰 مبلغ: {order[2]:,} تومان
📌 وضعیت: {order[3]}
🕒 زمان: {order[4]}""", MAIN_KEYBOARD)
        else:
            send(chat_id, "❌ سفارشی با این کد برای حساب شما پیدا نشد.", MAIN_KEYBOARD)
        state.clear()
        return

    if button and button.startswith("product:"):
        key = button.split(":", 1)[1]
        state.clear()

        if key == "custom":
            state["step"] = "custom_name"
            send(chat_id, "🙏 نام آیتم درخواستی را بنویسید:")
            return

        if key == "money":
            state.update({
                "product": "💵 پول گیم (هر ۱ میلیون)",
                "unit_price": 8,
                "step": "quantity"
            })
            send(chat_id, "چند میلیون پول گیم می‌خواهید؟ فقط عدد را بفرستید؛ مثلاً 5:")
            return

        if key in PRODUCTS:
            name, price = PRODUCTS[key]
            state.update({"product": name, "unit_price": price, "step": "quantity"})
            send(chat_id, f"📦 {name}\n💰 قیمت هر عدد: {price:,} تومان\n\nتعداد را وارد کنید:")
            return

    if state.get("step") == "custom_name":
        if not text:
            return
        state.update({
            "product": "🙏 آیتم درخواستی: " + text[:100],
            "quantity": 1,
            "total": 0,
            "status": "در انتظار قیمت‌گذاری"
        })
        create_order(chat_id, state)
        state.clear()
        return

    if state.get("step") == "quantity":
        try:
            quantity = int(text)
            if quantity < 1 or quantity > 100000:
                raise ValueError
        except ValueError:
            send(chat_id, "❌ لطفاً تعداد معتبر (عدد مثبت) بفرستید.")
            return

        total = quantity * state["unit_price"]
        state.update({"quantity": quantity, "total": total, "step": "confirm"})
        send(chat_id, f"""🧾 پیش‌نمایش سفارش

📦 محصول: {state['product']}
🔢 تعداد: {quantity}
💰 قیمت کل: {total:,} تومان

برای ثبت سفارش تأیید کنید:""",
             keypad([[("✅ تأیید سفارش", "confirm")], [("❌ لغو", "cancel")]]))
        return

    if button == "confirm" and state.get("step") == "confirm":
        create_order(chat_id, state)
        if state.get("total", 0) <= 0:
            state.clear()
        return

    if button == "cancel":
        state.clear()
        send(chat_id, "❌ سفارش لغو شد.", MAIN_KEYBOARD)
        return


def main():
    if TOKEN == "PASTE_NEW_TOKEN_HERE":
        print("اول توکن جدید ربات را در ابتدای فایل وارد کن.")
        return
    print("Checking Rubika bot token...")
    api("getMe")
    print("Bot connected.")
    print("From each of up to 5 admin accounts, open the bot and send /setadmin odin1313")
    offset_id = None

    while True:
        try:
            params = {"limit": 20}
            if offset_id:
                params["offset_id"] = offset_id

            data = api("getUpdates", params)
            for update in data.get("updates", []):
                try:
                    process_update(update)
                except Exception as exc:
                    print("Update error:", exc)

            next_offset = data.get("next_offset_id")
            if next_offset:
                offset_id = next_offset

            time.sleep(2)

        except KeyboardInterrupt:
            print("Bot stopped.")
            break
        except Exception as exc:
            print("Connection error:", exc)
            time.sleep(5)


if __name__ == "__main__":
    main()
