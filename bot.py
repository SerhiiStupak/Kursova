import os
import re
import asyncio
import sqlite3
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, FSInputFile, InputMediaPhoto
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# ===================== CONFIG =====================
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
BANK_BASE_URL = os.getenv("BANK_BASE_URL")
PRICE_UAH = 20
PRICE_CENTS = PRICE_UAH * 100

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "donate.db")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
OUT_DIR = os.path.join(BASE_DIR, "out")
os.makedirs(OUT_DIR, exist_ok=True)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ===================== TEXTS =====================
PRESET_TEXTS = [
    "Текст 1",
    "Текст 2",
    "Текст 3",
    "Текст 4",
    "Текст 5",
    "Текст 6",
    "Текст 7",
    "Текст 8",
    "Текст 9",
    "Текст 10",
]

TEXT_1 = (
    "Привіт! Я бот для благодійного збору 🤝\n\n"
    "Ти можеш відправити персоналізоване медіаповідомлення будь-якому користувачу ""або підтримати когось добрим словом 💌"
)
TEXT_2 = (
    "Вартість відправки — 20 грн (донат). Після донатe ти можеш робити необмежену кількість медіаповідомлень! "
    "Усі зібрані кошти підуть на збір для військових.\n\n"
    "⚠️ Зверни увагу: медіаповідомлення можна надіслати лише користувачу з відкритими особистими повідомленнями. "
    "Якщо повідомлення неможливо доставити через обмежений доступ — оплата не повертається."
)
TEXT_3 = (
    "Зібрані кошти підуть на важливі речі для Захисників:\n"
    "🧦 теплі шкарпетки \n"
    "☕️ каву та чай\n"
    "🍪 печиво\n"
    "💧 вологі серветки\n"
    "🍜 їжу швидкого приготування\n\n"
    "Після підтвердження донату тобі відкриється доступ до створення медіаповідомлень 💌"
)
TEXT_4 = "Дякуємо! Донат отримано 🩷"
TEXT_5 = (
    "Тепер ти можеш створити свою медіаповідомлення 💌\n\n"
    "Бажаємо натхнення та романтичного настрою ✨\n\n"
    "💘 Як хочеш створити медіаповідомлення? Обери варіант 👇"
)
TEXT_6 = (
    "Ти обрав шаблон від організації. Клас!\n\n"
    "💌 Маємо для тебе 6 готових шаблонів медіаповідомлень.\n\n"
    "Обирай той, який сподобався найбільше 😻🥰"
)
TEXT_7 = (
    "💌Добре, тепер обери текст для своєї медіаповідомлення.\n\n"
    "Ми підготували 10 готових варіантів, якщо потрібне натхнення ✨\n"
    "Можеш обрати будь-який із них або написати власний текст — як підкаже серце ❤️"
)
TEXT_8 = (
    "💞 Добре, от 10 варіантів, які ми підготували для тебе!\n\n"
    + "\n\n".join([f"{i}. {t}" for i, t in enumerate(PRESET_TEXTS, 1)])
)
TEXT_9 = "Надішли свій текст для медіаповідомлення наступним повідомленням 🫶🎀"
TEXT_10 = (
    "💌 Ось твоя Медіаповідомлення\n\n"
    "Переглянь, чи все виглядає так, як ти бажаєш ✨\n\n"
    "Обери, що робимо далі:"
)
TEXT_11 = (
    "💌 Введи тег користувача, якому хочеш надіслати медіаповідомлення (наприклад: @username)\n\n"
    "Якщо в отримувача немає юзернейму — введи номер телефону у форматі +380XXXXXXXXX.\n\n"
    "Переконайся, що в отримувача відкриті особисті повідомлення в Telegram 🩷"
)
TEXT_12 = "Як підписати медіаповідомлення? Обери варіант 👇"
TEXT_13 = "Ти можеш додати ще один текст, який буде доданий до медіаповідомлення ✨"
TEXT_14 = "Надішли свій підпис для медіаповідомлення наступним повідомленням 💌"
TEXT_15 = "Якщо готовий(а) відправити натисни нижче 👇"
TEXT_16 = (
    "💌 Чудово! Медіаповідомлення в дорозі\n\n"
    "Незабаром вона з’явиться в повідомленнях отримувача (якщо в нього відкриті особисті повідомлення в Telegram) 🩷✨"
)

DEFAULT_ORG_HEADER = ""

# ===================== VALIDATION =====================
USERNAME_RE = re.compile(r"^@[A-Za-z0-9_]{5,32}$")
UA_PHONE_RE = re.compile(r"^\+380\d{9}$")

# ===================== PIL (TEMPLATES) =====================
TEMPLATE_BOXES = {
    1: (227, 537, 814, 1502),
    2: (227, 537, 814, 1502),
    3: (227, 537, 814, 1502),
    4: (227, 537, 814, 1502),
    5: (227, 537, 814, 1502),
    6: (227, 537, 814, 1502),
}

TEXT_COLORS = {
    "black": ("🖤 Чорний", (0, 0, 0)),
    "white": ("🤍 Білий", (255, 255, 255)),
    "red": ("❤️ Червоний", (220, 0, 0)),
    "pink": ("🩷 Рожевий", (255, 70, 150)),
    "blue": ("💙 Синій", (80, 194, 240)),
}

TEXT_SIZES = {
    "s": ("S", 60),
    "m": ("M", 80),
    "l": ("L", 100),
    "xl": ("XL", 120),
}

DEFAULT_COLOR_KEY = "black"
DEFAULT_SIZE_KEY = "xl"


FONT_PATH = os.path.join(BASE_DIR, "fonts", "Pangolin-Regular.ttf")
FONT_SIZE = 100


def wrap_text(text: str, font, max_width: int, draw: ImageDraw.ImageDraw) -> str:
    words = text.split()
    lines = []
    current = ""
    for w in words:
        test = current + (" " if current else "") + w
        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return "\n".join(lines)


def render_template_with_text(template_idx: int, text: str, color_rgb=(0,0,0), font_size: int = 36) -> str:
    tpl_path = os.path.join(TEMPLATES_DIR, f"t{template_idx}.png")
    if not os.path.exists(tpl_path):
        raise FileNotFoundError(tpl_path)

    img = Image.open(tpl_path).convert("RGBA")
    draw = ImageDraw.Draw(img)

    if os.path.exists(FONT_PATH):
        font = ImageFont.truetype(FONT_PATH, font_size)
    else:
        font = ImageFont.load_default()

    box = TEMPLATE_BOXES.get(template_idx)
    if not box:
        raise ValueError(f"No text box configured for template {template_idx}")

    x1, y1, x2, y2 = box
    max_width = x2 - x1

    wrapped = wrap_text(text, font, max_width, draw)
    draw.multiline_text((x1, y1), wrapped, font=font, fill=color_rgb, spacing=6, align="center")

    out_path = os.path.join(OUT_DIR, f"preview_{template_idx}_{int(datetime.utcnow().timestamp())}.png")
    img.save(out_path)
    return out_path


# ===================== DB =====================
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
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

    cur.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL,
        recipient_username TEXT,
        recipient_phone TEXT,
        image_kind TEXT NOT NULL,
        image_value TEXT NOT NULL,
        main_text TEXT,
        note_text TEXT,
        is_anonymous INTEGER NOT NULL,
        signature_text TEXT,
        org_header TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)
    con.commit()
    con.close()


def ensure_user(user: types.User) -> None:
    con = db()
    cur = con.cursor()
    cur.execute("""
        INSERT INTO users (user_id, username, full_name, paid_cents)
        VALUES (?, ?, ?, 0)
        ON CONFLICT(user_id) DO UPDATE SET
            username=excluded.username,
            full_name=excluded.full_name
    """, (user.id, user.username, user.full_name))
    con.commit()
    con.close()


def get_paid(user_id: int) -> int:
    con = db()
    cur = con.cursor()
    cur.execute("SELECT paid_cents FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    con.close()
    return int(row["paid_cents"]) if row else 0


def save_message(data: dict) -> int:
    con = db()
    cur = con.cursor()
    cur.execute("""
    INSERT INTO transactions (
        sender_id, recipient_username, recipient_phone,
        image_kind, image_value,
        main_text, note_text,
        is_anonymous, signature_text,
        org_header, status, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data["sender_id"],
        data.get("recipient_username"),
        data.get("recipient_phone"),
        data["image_kind"],
        data["image_value"],
        data.get("main_text"),
        data.get("note_text"),
        1 if data.get("is_anonymous") else 0,
        data.get("signature_text"),
        data.get("org_header", ""),
        data.get("status", "pending"),
        data.get("created_at", datetime.utcnow().isoformat()),
    ))
    con.commit()
    vid = cur.lastrowid
    con.close()
    return vid


# ===================== UI (KEYBOARDS) =====================

def donate_keyboard(user_id: int) -> InlineKeyboardMarkup:
    url = f"{BANK_BASE_URL}{user_id}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Підтримати (Monobank)", url=url)],
        [InlineKeyboardButton(text="✅ Перевірити донат", callback_data="paid_check")],
        ])


def menu_kb_text5() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👉 Завантажити свою медіаповідомлення", callback_data="choose_upload")],
        [InlineKeyboardButton(text="👉 Обрати наш шаблон", callback_data="choose_template")],
    ])


def templates_kb() -> InlineKeyboardMarkup:
    rows = []
    btns = []
    for i in range(1, 7):
        btns.append(InlineKeyboardButton(text=str(i), callback_data=f"tpl_{i}"))
        if len(btns) == 3:
            rows.append(btns)
            btns = []
    if btns:
        rows.append(btns)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def text_mode_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💟 Обрати готовий варіант", callback_data="text_mode_preset")],
        [InlineKeyboardButton(text="✍️ Додати свій текст", callback_data="text_mode_custom")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_menu")],
    ])


def preset10_kb() -> InlineKeyboardMarkup:
    rows = []
    row = []
    for i in range(1, 11):
        row.append(InlineKeyboardButton(text=str(i), callback_data=f"preset_{i}"))
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_text_mode")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def upload_text_option_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✍️ Додати текст", callback_data="upload_add_text")],
        [InlineKeyboardButton(text="Пропустити", callback_data="upload_skip_text")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_menu")],
    ])


def preview_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👉 Переробити", callback_data="redo_to_menu")],
        [InlineKeyboardButton(text="👉 Надіслати", callback_data="to_recipient")],
    ])


def sign_kb(has_username: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="👀 «Анонімно» (Анонімно)", callback_data="sign_anon")],
    ]
    if has_username:
        rows.append([InlineKeyboardButton(text="👉 З підписом відправника (твій @username)", callback_data="sign_default")])
    rows.append([InlineKeyboardButton(text="✍️ Ввести інший підпис", callback_data="sign_custom")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_preview")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def note_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✍️ Додати текст", callback_data="note_add")],
        [InlineKeyboardButton(text="Пропустити", callback_data="note_skip")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_signature")],
    ])


def send_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✉️ Відправити", callback_data="confirm_send")],
        [InlineKeyboardButton(text="😔 Переробити", callback_data="redo_to_menu")],
    ])


def recipient_cta_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📸 Поділитися", url="https://www.instagram.com/")],
        [InlineKeyboardButton(text="💌 Створити свою медіаповідомлення", url="https://t.me/")],
    ])

def style_kb(selected_color: str, selected_size: str) -> InlineKeyboardMarkup:
    rows = []

    color_btns = []
    for key, (label, _) in TEXT_COLORS.items():
        prefix = "✅ " if key == selected_color else ""
        color_btns.append(InlineKeyboardButton(text=prefix + label, callback_data=f"color_{key}"))
        if len(color_btns) == 2:
            rows.append(color_btns)
            color_btns = []
    if color_btns:
        rows.append(color_btns)


    size_row = []
    for key, (label, _) in TEXT_SIZES.items():
        prefix = "✅ " if key == selected_size else ""
        size_row.append(InlineKeyboardButton(text=prefix + label, callback_data=f"size_{key}"))
    rows.append(size_row)

    # actions
    rows.append([InlineKeyboardButton(text="➡️ Далі", callback_data="style_next")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="redo_to_text_mode")])

    return InlineKeyboardMarkup(inline_keyboard=rows)


# ===================== FSM =====================
class VState(StatesGroup):
    Choosing = State()

    WaitingPhoto = State()          # upload: чекаємо фото
    WaitingUploadTextChoice = State()  # upload: додати текст чи ні

    WaitingTemplate = State()       # template: показали 6 шаблонів, чекаємо вибір
    WaitingTextMode = State()       # текст 7
    WaitingPresetPick = State()     # текст 8
    WaitingCustomText = State()     # текст 9

    WaitingPreview = State()        # текст 10

    WaitingRecipient = State()      # текст 11
    WaitingSignature = State()      # текст 12
    WaitingCustomSignature = State()  # текст 14

    WaitingNoteMode = State()       # текст 13
    WaitingNoteText = State()       # введення note

    WaitingFinalConfirm = State()   # текст 15

    WaitingStyle = State()


# ===================== HELPERS =====================
async def go_to_preview(message: types.Message, state: FSMContext):
    data = await state.get_data()
    kind = data.get("image_kind")

    await state.set_state(VState.WaitingPreview)

    if kind == "template":
        template_idx = data["template_idx"]
        main_text = data.get("main_text", "")
        color_key = data.get("text_color_key", DEFAULT_COLOR_KEY)
        size_key = data.get("text_size_key", DEFAULT_SIZE_KEY)

        color_rgb = TEXT_COLORS.get(color_key, TEXT_COLORS[DEFAULT_COLOR_KEY])[1]
        font_size = TEXT_SIZES.get(size_key, TEXT_SIZES[DEFAULT_SIZE_KEY])[1]

        out_path = render_template_with_text(template_idx, main_text, color_rgb=color_rgb, font_size=font_size)

        await state.update_data(preview_path=out_path)
        await message.answer_photo(FSInputFile(out_path), caption=TEXT_10, reply_markup=preview_kb())
    else:
        file_id = data["image_value"]
        await message.answer_photo(file_id, caption=TEXT_10, reply_markup=preview_kb())


async def enter_style_step(message: types.Message, state: FSMContext):
    data = await state.get_data()
    kind = data.get("image_kind")

    if kind != "template":
        await go_to_preview(message, state)
        return

    await state.update_data(
        text_color_key=data.get("text_color_key", DEFAULT_COLOR_KEY),
        text_size_key=data.get("text_size_key", DEFAULT_SIZE_KEY),
    )
    await state.set_state(VState.WaitingStyle)

    data = await state.get_data()
    await message.answer(
        "🎨 Обери колір та розмір тексту для шаблону 👇",
        reply_markup=style_kb(data["text_color_key"], data["text_size_key"])
    )



def safe_sender_signature(u: types.User) -> str:
    if u.username:
        return f"@{u.username}"
    return u.full_name or "Відправник"


# ===================== HANDLERS =====================
@dp.message(Command("start"))
async def start(message: types.Message, state: FSMContext):
    ensure_user(message.from_user)
    await state.clear()

    await message.answer(TEXT_1)
    await message.answer(TEXT_2)
    await message.answer(TEXT_3, reply_markup=donate_keyboard(message.from_user.id))


@dp.callback_query(F.data == "paid_check")
async def paid_check(call: types.CallbackQuery, state: FSMContext):
    if get_paid(call.from_user.id) >= PRICE_CENTS:
        await state.set_state(VState.Choosing)
        await call.message.edit_text(TEXT_4)
        await call.message.answer(TEXT_5, reply_markup=menu_kb_text5())
        await call.answer()
    else:
        await call.answer("Донат ще не підтверджено. Спробуйте перевірити через 10-20 сек.", show_alert=True)


@dp.callback_query(VState.WaitingStyle, F.data.startswith("color_"))
async def pick_color(call: types.CallbackQuery, state: FSMContext):
    key = call.data.split("_", 1)[1]
    if key not in TEXT_COLORS:
        return await call.answer("Невідомий колір", show_alert=True)

    data = await state.get_data()
    await state.update_data(text_color_key=key)
    await call.message.edit_reply_markup(reply_markup=style_kb(key, data.get("text_size_key", DEFAULT_SIZE_KEY)))
    await call.answer()


@dp.callback_query(VState.WaitingStyle, F.data.startswith("size_"))
async def pick_size(call: types.CallbackQuery, state: FSMContext):
    key = call.data.split("_", 1)[1]
    if key not in TEXT_SIZES:
        return await call.answer("Невідомий розмір", show_alert=True)

    data = await state.get_data()
    await state.update_data(text_size_key=key)
    await call.message.edit_reply_markup(reply_markup=style_kb(data.get("text_color_key", DEFAULT_COLOR_KEY), key))
    await call.answer()


@dp.callback_query(VState.WaitingStyle, F.data == "style_next")
async def style_next(call: types.CallbackQuery, state: FSMContext):
    await go_to_preview(call.message, state)
    await call.answer()

# ---- choose upload ----
@dp.callback_query(F.data == "choose_upload")
async def choose_upload(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(image_kind="upload")
    await state.set_state(VState.WaitingPhoto)
    await call.message.edit_text("Надішли свою медіаповідомлення фото/зображенням 💌📷")
    await call.answer()


@dp.message(VState.WaitingPhoto, F.photo)
async def got_upload_photo(message: types.Message, state: FSMContext):
    file_id = message.photo[-1].file_id
    await state.update_data(image_value=file_id)
    await state.set_state(VState.WaitingUploadTextChoice)
    await message.answer(TEXT_13, reply_markup=upload_text_option_kb())


@dp.callback_query(VState.WaitingUploadTextChoice, F.data == "upload_add_text")
async def upload_add_text(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingCustomText)
    await call.message.answer(TEXT_9)
    await call.answer()


@dp.callback_query(VState.WaitingUploadTextChoice, F.data == "upload_skip_text")
async def upload_skip_text(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(main_text="")
    await go_to_preview(call.message, state)
    await call.answer()


# ---- choose template ----
@dp.callback_query(F.data == "choose_template")
async def choose_template(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(image_kind="template")
    await state.set_state(VState.WaitingTemplate)

    await call.message.edit_text(TEXT_6)

    media = []
    missing = []
    for i in range(1, 7):
        path = os.path.join(TEMPLATES_DIR, f"t{i}.png")
        if not os.path.exists(path):
            missing.append(path)
        else:
            media.append(InputMediaPhoto(media=FSInputFile(path)))

    if missing:
        await call.message.answer("❌ Не знайшов файли:\n" + "\n".join(missing))
        await call.answer()
        return

    await call.message.answer_media_group(media)
    await call.message.answer("Обери варіант (1–6) 👇", reply_markup=templates_kb())
    await call.answer()


@dp.callback_query(VState.WaitingTemplate, F.data.startswith("tpl_"))
async def template_selected(call: types.CallbackQuery, state: FSMContext):
    idx = int(call.data.split("_")[1])
    await state.update_data(template_idx=idx)
    await state.set_state(VState.WaitingTextMode)
    await call.message.answer(TEXT_7, reply_markup=text_mode_kb())
    await call.answer()


# ---- text mode ----
@dp.callback_query(VState.WaitingTextMode, F.data == "text_mode_preset")
async def mode_preset(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingPresetPick)
    await call.message.answer(TEXT_8, reply_markup=preset10_kb())
    await call.answer()


@dp.callback_query(VState.WaitingTextMode, F.data == "text_mode_custom")
async def mode_custom(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingCustomText)
    await call.message.answer(TEXT_9)
    await call.answer()


@dp.callback_query(VState.WaitingPresetPick, F.data.startswith("preset_"))
async def got_preset(call: types.CallbackQuery, state: FSMContext):
    idx = int(call.data.split("_")[1])
    await state.update_data(main_text=PRESET_TEXTS[idx - 1])
    await enter_style_step(call.message, state)
    await call.answer()


@dp.message(VState.WaitingCustomText)
async def got_custom_text(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text:
        return await message.answer("Напиши текст одним повідомленням 🙂")
    await state.update_data(main_text=text)
    await enter_style_step(message, state)


# ---- preview ----
@dp.callback_query(VState.WaitingPreview, F.data == "redo_to_menu")
async def redo_to_menu(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.Choosing)
    await call.message.answer(TEXT_5, reply_markup=menu_kb_text5())
    await call.answer()


@dp.callback_query(VState.WaitingPreview, F.data == "to_recipient")
async def to_recipient(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingRecipient)
    await call.message.answer(TEXT_11)
    await call.answer()


@dp.callback_query(F.data == "redo_to_preview")
async def redo_to_preview(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    kind = data.get("image_kind")
    await state.set_state(VState.WaitingPreview)

    if kind == "template":
        path = data.get("preview_path")
        if path and os.path.exists(path):
            await call.message.answer_photo(FSInputFile(path), caption=TEXT_10, reply_markup=preview_kb())
        else:
            await call.message.answer("Не знайшов превʼю. Спробуй переробити і згенерувати ще раз.")
    else:
        file_id = data.get("image_value")
        if file_id:
            await call.message.answer_photo(file_id, caption=TEXT_10, reply_markup=preview_kb())
        else:
            await call.message.answer("Не знайшов фото. Спробуй переробити.")
    await call.answer()


# ---- recipient ----
@dp.message(VState.WaitingRecipient)
async def recipient_msg(message: types.Message, state: FSMContext):
    val = (message.text or "").strip()

    rec_username = None
    rec_phone = None

    if USERNAME_RE.match(val):
        rec_username = val
    elif UA_PHONE_RE.match(val):
        rec_phone = val
    else:
        return await message.answer("Некоректно 😕\nВведи @username або телефон +380XXXXXXXXX.")

    await state.update_data(recipient_username=rec_username, recipient_phone=rec_phone)
    await state.set_state(VState.WaitingSignature)

    await message.answer(TEXT_12, reply_markup=sign_kb(has_username=bool(message.from_user.username)))


# ---- signature ----
@dp.callback_query(VState.WaitingSignature, F.data == "sign_anon")
async def sign_anon(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(is_anonymous=True, signature_text=None)
    await state.set_state(VState.WaitingNoteMode)
    await call.message.answer(TEXT_13, reply_markup=note_kb())
    await call.answer()


@dp.callback_query(VState.WaitingSignature, F.data == "sign_default")
async def sign_default(call: types.CallbackQuery, state: FSMContext):
    if not call.from_user.username:
        await call.answer("У тебе немає @username. Обери інший варіант підпису.", show_alert=True)
        return
    await state.update_data(is_anonymous=False, signature_text=f"@{call.from_user.username}")
    await state.set_state(VState.WaitingNoteMode)
    await call.message.answer(TEXT_13, reply_markup=note_kb())
    await call.answer()


@dp.callback_query(VState.WaitingSignature, F.data == "sign_custom")
async def sign_custom(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingCustomSignature)
    await call.message.answer(TEXT_14)
    await call.answer()


@dp.message(VState.WaitingCustomSignature)
async def got_custom_signature(message: types.Message, state: FSMContext):
    sig = (message.text or "").strip()
    if not sig:
        return await message.answer("Напиши підпис одним повідомленням 🙂")
    await state.update_data(is_anonymous=False, signature_text=sig)
    await state.set_state(VState.WaitingNoteMode)
    await message.answer(TEXT_13, reply_markup=note_kb())


@dp.callback_query(F.data == "redo_to_signature")
async def redo_to_signature(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingSignature)
    await call.message.answer(TEXT_12, reply_markup=sign_kb(has_username=bool(call.from_user.username)))
    await call.answer()


# ---- note ----
@dp.callback_query(VState.WaitingNoteMode, F.data == "note_add")
async def note_add(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(VState.WaitingNoteText)
    await call.message.answer("Надішли додатковий текст одним повідомленням ✨")
    await call.answer()


@dp.callback_query(VState.WaitingNoteMode, F.data == "note_skip")
async def note_skip(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(note_text=None)
    await state.set_state(VState.WaitingFinalConfirm)
    await call.message.answer(TEXT_15, reply_markup=send_kb())
    await call.answer()


@dp.message(VState.WaitingNoteText)
async def note_text(message: types.Message, state: FSMContext):
    note = (message.text or "").strip()
    await state.update_data(note_text=note if note else None)
    await state.set_state(VState.WaitingFinalConfirm)
    await message.answer(TEXT_15, reply_markup=send_kb())


# ---- final confirm ----
@dp.callback_query(VState.WaitingFinalConfirm, F.data == "confirm_send")
async def confirm_send(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()

    rec_username = data.get("recipient_username")
    rec_phone = data.get("recipient_phone")
    image_kind = data.get("image_kind")

    if image_kind == "template":
        image_value = data.get("preview_path") or ""
    else:
        image_value = data.get("image_value") or ""

    record = {
        "sender_id": call.from_user.id,
        "recipient_username": rec_username,
        "recipient_phone": rec_phone,
        "image_kind": image_kind,
        "image_value": image_value,
        "main_text": data.get("main_text", ""),
        "note_text": data.get("note_text"),
        "is_anonymous": data.get("is_anonymous", True),
        "signature_text": data.get("signature_text"),
        "org_header": DEFAULT_ORG_HEADER,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
    }

    vid = save_message(record)

    await state.set_state(VState.Choosing)
    await call.message.answer(TEXT_16)
    await call.message.answer(f"ID твоєї медіаповідомлення: {vid}\nМожеш створити ще одне 💌", reply_markup=menu_kb_text5())
    await call.answer()

async def main():
    init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

