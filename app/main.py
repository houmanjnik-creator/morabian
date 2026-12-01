import sys, os, shutil, sqlite3, subprocess, csv, base64, hashlib, hmac, secrets
from pathlib import Path
from datetime import datetime, date
from PySide6.QtCore import (
    Qt, QByteArray, QRectF, QPointF, QPoint, QSize, QTimer, QDate, QLocale, Signal, QVariantAnimation,
    QPropertyAnimation, QEasingCurve
)
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem,
    QDialog, QFormLayout, QTextEdit, QFileDialog, QHeaderView, QFrame,
    QTabWidget, QGroupBox, QGraphicsOpacityEffect, QStyledItemDelegate,
    QStyle, QStyleOptionViewItem, QSizePolicy, QStackedWidget, QDateEdit, QCheckBox, QCalendarWidget, QMenu, QScrollArea
)

APP_NAME = "سامانه مربیان و ثبت‌نام‌شدگان اماکن فرهنگی"
STATUSES = ["در انتظار بررسی", "تأیید اولیه", "نیازمند تکمیل رزومه", "رد شده", "غیرفعال"]
STUDENT_STATUSES = ["در حال آموزش", "اتمام دوره", "انصراف"]
CATEGORIES = ["خوشنویسی", "موسیقی", "هنرهای تجسمی", "نمایش و تئاتر", "صنایع‌دستی", "ادبیات و شعر", "قرآن و معارف", "مهارت‌های فرهنگی", "ورزش و تندرستی", "سایر"]
ALLOWED = "رزومه و سوابق (*.pdf *.doc *.docx *.rtf *.odt *.jpg *.jpeg *.png);;همه فایل‌ها (*.*)"

# رنگ نشان وضعیت‌ها در جدول: (رنگ متن, رنگ پس‌زمینه)
STATUS_COLORS = {
    "در انتظار بررسی": ("#8a5a00", "#fff1cf"),
    "تأیید اولیه": ("#0f6b3a", "#dcf4e6"),
    "نیازمند تکمیل رزومه": ("#1d4f91", "#e0ecfb"),
    "رد شده": ("#a12a2a", "#fde2e2"),
    "غیرفعال": ("#5b6672", "#e8ecf0"),
    "در حال آموزش": ("#1d4f91", "#e0ecfb"),
    "اتمام دوره": ("#0f6b3a", "#dcf4e6"),
    "انصراف": ("#a12a2a", "#fde2e2"),
}

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def fa(n):
    return str(n).translate(FA_DIGITS)


# ----------------------------------------------------------------------------
# تاریخ شمسی: در پایگاه داده تاریخ میلادی (yyyy-MM-dd) ذخیره می‌شود و فقط نمایش و ورودی شمسی است
# ----------------------------------------------------------------------------
JALALI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]


def g2j(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600: jy = 979; gy -= 1600
    else: jy = 0; gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186: jm = 1 + days // 31; jd = 1 + days % 31
    else: jm = 7 + (days - 186) // 30; jd = 1 + (days - 186) % 30
    return jy, jm, jd


def j2g(jy, jm, jd):
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097); days %= 146097
    if days > 36524:
        days -= 1; gy += 100 * (days // 36524); days %= 36524
        if days >= 365: days += 1
    gy += 4 * (days // 1461); days %= 1461
    if days > 365:
        gy += (days - 1) // 365; days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    months = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > months[gm]:
        gd -= months[gm]; gm += 1
    return gy, gm, gd


def jalali_month_days(jy, jm):
    if jm <= 6: return 31
    if jm <= 11: return 30
    return 30 if g2j(*j2g(jy, 12, 30)) == (jy, 12, 30) else 29


def today_jalali():
    t = date.today()
    return g2j(t.year, t.month, t.day)


def jdate_str(iso, digits=True):
    """«2026-11-21» یا «2026-11-21 16:57» ← «۱۴۰۵/۰۸/۳۰» (فقط بخش تاریخ)."""
    try:
        jy, jm, jd = g2j(int(iso[0:4]), int(iso[5:7]), int(iso[8:10]))
    except (ValueError, IndexError):
        return iso or ""
    text = f"{jy:04d}/{jm:02d}/{jd:02d}"
    return fa(text) if digits else text


def jdatetime_str(ts, digits=True):
    """«2026-11-21 16:57» ← «۱۴۰۵/۰۸/۳۰ ۱۶:۵۷»."""
    if not ts: return ""
    out = jdate_str(ts, digits)
    if len(ts) >= 16 and ts[10] == " ":
        out += " " + (fa(ts[11:16]) if digits else ts[11:16])
    return out


def data_root():
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    root = base / "BankMorabianFardis"
    (root / "Resumes").mkdir(parents=True, exist_ok=True)
    (root / "StudentFiles").mkdir(exist_ok=True)
    (root / "Backup").mkdir(exist_ok=True)
    return root

ROOT = data_root()
DB_PATH = ROOT / "coaches.db"


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS coaches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_code TEXT UNIQUE,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            phone TEXT,
            specialty TEXT,
            education TEXT,
            experience TEXT,
            availability TEXT,
            status TEXT DEFAULT 'در انتظار بررسی',
            notes TEXT,
            created_at TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coach_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            added_at TEXT,
            FOREIGN KEY(coach_id) REFERENCES coaches(id) ON DELETE CASCADE
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_code TEXT UNIQUE,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            phone TEXT,
            birth_year TEXT,
            birth_date TEXT,
            field TEXT,
            coach_id INTEGER,
            registered_at TEXT,
            status TEXT DEFAULT 'در حال آموزش',
            drop_reason TEXT,
            notes TEXT,
            created_at TEXT,
            FOREIGN KEY(coach_id) REFERENCES coaches(id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS student_attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            added_at TEXT,
            FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
        )""")
        con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        # سازگاری با پایگاه داده نسخه آزمایشی قبلی، در صورت وجود
        columns = {r["name"] for r in con.execute("PRAGMA table_info(coaches)").fetchall()}
        if "availability" not in columns:
            con.execute("ALTER TABLE coaches ADD COLUMN availability TEXT")
        scols = {r["name"] for r in con.execute("PRAGMA table_info(students)").fetchall()}
        if "birth_date" not in scols:   # مهاجرت از نسخه‌ی ۱.۲ که فقط «سال تولد» داشت
            con.execute("ALTER TABLE students ADD COLUMN birth_date TEXT")


# ----------------------------------------------------------------------------
# رمز عبور: فقط هش (PBKDF2) ذخیره می‌شود، نه خود رمز
# ----------------------------------------------------------------------------
PBKDF2_ROUNDS = 200_000
RC_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # بدون حروف شبیه هم (O/0 و I/1)
MIN_PASSWORD = 6


def get_setting(key):
    with connect() as con:
        r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def put_setting(key, value):
    with connect() as con:
        con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def _derive(secret, salt):
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ROUNDS)


def set_secret(prefix, secret):
    salt = os.urandom(16)
    put_setting(prefix + "_salt", salt.hex())
    put_setting(prefix + "_hash", _derive(secret, salt).hex())


def check_secret(prefix, secret):
    salt, digest = get_setting(prefix + "_salt"), get_setting(prefix + "_hash")
    if not salt or not digest:
        return False
    return hmac.compare_digest(_derive(secret, bytes.fromhex(salt)).hex(), digest)


def has_password():
    return get_setting("pw_hash") is not None


def norm_code(text):
    return "".join(ch for ch in text.upper() if ch.isalnum())


def new_recovery_code():
    raw = "".join(secrets.choice(RC_ALPHABET) for _ in range(16))
    set_secret("rc", raw)
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def password_problem(p1, p2):
    if len(p1) < MIN_PASSWORD:
        return f"رمز عبور باید دست‌کم {fa(MIN_PASSWORD)} نویسه باشد."
    if p1 != p2:
        return "تکرار رمز عبور با رمز واردشده یکسان نیست."
    return None


# ----------------------------------------------------------------------------
# ظاهر برنامه: فونت، پالت رنگ ثابت (مستقل از حالت تیره/روشن سیستم) و استایل
# ----------------------------------------------------------------------------
FONT_FAMILY = "Vazirmatn"


def load_fonts():
    """فونت وزیرمتن داخل برنامه ذخیره شده تا روی هر سیستمی فارسی یکسان دیده شود."""
    try:
        from fonts_data import FONT_REGULAR, FONT_MEDIUM, FONT_BOLD
        ok = False
        for data in (FONT_REGULAR, FONT_MEDIUM, FONT_BOLD):
            if QFontDatabase.addApplicationFontFromData(QByteArray(base64.b64decode(data))) != -1:
                ok = True
        return ok
    except Exception:
        return False


def light_palette():
    """پالت روشن صریح؛ علت باگ «متن سفید روی کادر سفید» در حالت Dark مک همین بود که
    رنگ متن از سیستم می‌آمد ولی پس‌زمینه کادرها سفید ثابت بود."""
    p = QPalette()
    roles = {
        QPalette.Window: "#f3f6fa", QPalette.WindowText: "#1f2d3a",
        QPalette.Base: "#ffffff", QPalette.AlternateBase: "#f7fafc",
        QPalette.Text: "#1f2d3a", QPalette.PlaceholderText: "#8a99a8",
        QPalette.Button: "#e6eef3", QPalette.ButtonText: "#17324d",
        QPalette.ToolTipBase: "#17324d", QPalette.ToolTipText: "#ffffff",
        QPalette.Highlight: "#176b75", QPalette.HighlightedText: "#ffffff",
        QPalette.Link: "#176b75", QPalette.BrightText: "#ffffff",
    }
    for role, color in roles.items():
        p.setColor(QPalette.Active, role, QColor(color))
        p.setColor(QPalette.Inactive, role, QColor(color))
        p.setColor(QPalette.Disabled, role, QColor(color))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor("#9aa8b5"))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor("#9aa8b5"))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#9aa8b5"))
    return p


STYLE = """
* { font-family: "Vazirmatn"; font-size: 14px; color: #1f2d3a; }
QMainWindow, QDialog { background: #f3f6fa; }
QWidget#page { background: transparent; }

QFrame#banner { background: #ffffff; border: 1px solid #dbe4ec; border-radius: 16px; }
QFrame#bannerBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0f8f56, stop:1 #3fc489);
    border: 0; border-bottom-left-radius: 15px; border-bottom-right-radius: 15px;
}
QLabel#header { background: transparent; color: #17324d; font-size: 26px; font-weight: 700; }
QLabel#subtitle { background: transparent; color: #526579; font-size: 13px; }
QLabel#count { background: #e1edf2; color: #17324d; border-radius: 12px; padding: 4px 14px; font-weight: 600; }
QLabel#selected { color: #526579; }
QLabel#hint { background: #fff6e8; color: #7b4b16; border: 1px solid #f1d9b0; border-radius: 12px; padding: 14px; }
QLabel#error { color: #b93636; font-weight: 500; }
QLabel#dlgTitle { color: #17324d; font-size: 19px; font-weight: 700; }
QLabel#boxText { color: #33475b; line-height: 160%; }
QLabel#noticeText { color: #1f2d3a; font-size: 14px; }
QLabel#noticeTitle { color: #17324d; font-size: 16px; font-weight: 700; }

QLineEdit, QTextEdit, QComboBox, QDateEdit {
    background: #ffffff; color: #1f2d3a;
    border: 1.5px solid #d3dde6; border-radius: 10px; padding: 7px 12px;
    selection-background-color: #176b75; selection-color: #ffffff;
}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover, QDateEdit:hover { border: 1.5px solid #a9bfcd; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QDateEdit:focus { border: 1.5px solid #176b75; }
QLineEdit[invalid="true"] { border: 1.5px solid #d64545; background: #fff7f7; }
QComboBox, QDateEdit { padding-left: 34px; }
QComboBox::drop-down, QDateEdit::drop-down { border: 0; width: 30px; subcontrol-origin: padding; subcontrol-position: center left; }
QComboBox::down-arrow, QDateEdit::down-arrow { image: none; width: 0px; height: 0px; }
QComboBox QAbstractItemView {
    background: #ffffff; color: #1f2d3a; border: 1px solid #d3dde6; border-radius: 8px;
    selection-background-color: #d3ebee; selection-color: #0f3d44; outline: 0; padding: 4px;
}

QTabWidget::pane { border: 0; background: transparent; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent; color: #526579; padding: 10px 24px; margin: 0 0 8px 8px;
    border-radius: 12px; font-weight: 600;
}
QTabBar::tab:selected { background: #ffffff; color: #176b75; }
QTabBar::tab:hover:!selected { background: #e3edf2; }

QTableWidget {
    background: #ffffff; alternate-background-color: #f7fafc; color: #1f2d3a;
    border: 1px solid #dbe4ec; border-radius: 14px; gridline-color: transparent; outline: 0;
}
QTableWidget::item { padding: 4px 8px; border: 0; }
QTableWidget::item:hover { background: #eef6f8; }
QTableWidget::item:selected { background: #d3ebee; color: #0f3d44; }
QHeaderView { background: transparent; }
QHeaderView::section {
    background: #eaf1f5; color: #17324d; padding: 11px 8px; border: 0; font-weight: 700;
}
QTableCornerButton::section { background: #eaf1f5; border: 0; }

QGroupBox {
    background: #ffffff; border: 1px solid #dbe4ec; border-radius: 14px;
    margin-top: 18px; padding: 22px 18px 16px 18px; font-weight: 700;
}
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top right; padding: 0 12px; margin-right: 14px; background: #f3f6fa; color: #176b75; font-size: 15px; }

QScrollBar:vertical { background: transparent; width: 12px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #c3d0db; border-radius: 4px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: #9fb3c3; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px 4px; }
QScrollBar::handle:horizontal { background: #c3d0db; border-radius: 4px; min-width: 36px; }
QScrollBar::handle:horizontal:hover { background: #9fb3c3; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background: #ffffff; border: 1px solid #dbe4ec; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 9px 28px; border-radius: 6px; color: #1f2d3a; }
QMenu::item:selected { background: #d3ebee; color: #0f3d44; }
QMenu::separator { height: 1px; background: #e3ebf1; margin: 4px 8px; }
QScrollArea { background: transparent; border: 0; }
QComboBox[invalid="true"] { border: 1.5px solid #d64545; }
QToolTip { background: #17324d; color: #ffffff; border: 0; padding: 6px 10px; }

QFrame#card { background: #ffffff; border: 1px solid #dbe4ec; border-radius: 20px; }
QFrame#chip { background: #ffffff; border-radius: 16px; }
QLabel#sectionTitle { color: #17324d; font-size: 21px; font-weight: 700; }
QLabel#homeTitle { color: #17324d; font-size: 22px; font-weight: 700; }
QLabel#cardTitle { background: transparent; color: #17324d; font-size: 24px; font-weight: 700; }
QLabel#cardText { background: transparent; color: #526579; font-size: 14px; }
QLabel#cardGo { background: transparent; color: #176b75; font-weight: 600; }
QLabel#subtitleDark { color: #526579; }
QLabel#codeBox { background: #f3f6fa; border: 2px dashed #176b75; border-radius: 12px; padding: 16px; font-size: 22px; font-weight: 700; color: #17324d; }
QPushButton#link { background: transparent; border: 0; color: #176b75; font-weight: 600; padding: 4px 10px; }
QPushButton#link:hover { color: #0f545c; text-decoration: underline; }
QCheckBox { spacing: 10px; color: #1f2d3a; }
QCalendarWidget QWidget { background: #ffffff; color: #1f2d3a; }
QCalendarWidget QAbstractItemView:enabled { background: #ffffff; color: #1f2d3a; selection-background-color: #176b75; selection-color: #ffffff; outline: 0; }
QCalendarWidget QAbstractItemView:disabled { color: #a9b6c2; }
QCalendarWidget QToolButton { color: #17324d; background: transparent; border: 0; padding: 4px 10px; font-weight: 600; }
QCalendarWidget QToolButton:hover { background: #e3edf2; border-radius: 6px; }
QCalendarWidget QSpinBox { background: #ffffff; color: #1f2d3a; border: 1px solid #d3dde6; border-radius: 6px; padding: 2px 6px; }
QCalendarWidget #qt_calendar_navigationbar { background: #eaf1f5; }
"""


def apply_theme(app):
    load_fonts()
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    app.setFont(QFont(FONT_FAMILY, 10))
    app.setStyleSheet(STYLE)


def fade_in(widget, duration=240, start=0.0):
    """محو شدن نرم هنگام نمایش یک بخش."""
    eff = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(duration); anim.setStartValue(start); anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.finished.connect(lambda: QTimer.singleShot(0, lambda: widget.setGraphicsEffect(None)))
    widget._fade_anim = anim
    anim.start()


def fade_window(win, duration=200):
    win.setWindowOpacity(0.0)
    anim = QPropertyAnimation(win, b"windowOpacity", win)
    anim.setDuration(duration); anim.setStartValue(0.0); anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    win._win_anim = anim
    anim.start()


class AnimButton(QPushButton):
    """دکمه با تغییر رنگ نرم هنگام قرار گرفتن ماوس و کلیک."""
    COLORS = {  # عادی، هاور، فشرده، متن
        "primary": ("#176b75", "#1e8591", "#10535b", "#ffffff"),
        "secondary": ("#e3edf2", "#d3e2ea", "#c2d6e1", "#17324d"),
        "danger": ("#d64545", "#e25a5a", "#b53636", "#ffffff"),
    }

    def __init__(self, text, kind="primary", parent=None):
        super().__init__(text, parent)
        self.kind = kind
        self._base, self._hover, self._press, self._fg = [QColor(c) for c in self.COLORS[kind]]
        self._cur = QColor(self._base)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._set_color)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(40)

    def _set_color(self, c):
        self._cur = QColor(c); self.update()

    def _go(self, target):
        self._anim.stop()
        self._anim.setStartValue(self._cur)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, e): self._go(self._hover); super().enterEvent(e)
    def leaveEvent(self, e): self._go(self._base); super().leaveEvent(e)
    def mousePressEvent(self, e): self._go(self._press); super().mousePressEvent(e)
    def mouseReleaseEvent(self, e):
        self._go(self._hover if self.rect().contains(e.position().toPoint()) else self._base)
        super().mouseReleaseEvent(e)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 40, 42)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        enabled = self.isEnabled()
        p.setPen(Qt.NoPen)
        p.setBrush(self._cur if enabled else QColor("#d5dee6"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        f = self.font(); f.setWeight(QFont.Medium); p.setFont(f)
        p.setPen(self._fg if enabled else QColor("#8a99a8"))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        if self.hasFocus() and self.focusPolicy() != Qt.NoFocus:
            p.setPen(QColor(23, 107, 117, 140)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 8, 8)


class ArrowCombo(QComboBox):
    """لیست کشویی با فلش رسم‌شده (فلش پیش‌فرض Qt با استایل سفارشی نمایش داده نمی‌شود)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#5b6b7b")); pen.setWidthF(2.0); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = 20, self.height() / 2 + 1
        p.drawPolyline([QPointF(cx - 5, cy - 3), QPointF(cx, cy + 2), QPointF(cx + 5, cy - 3)])


class StatusDelegate(QStyledItemDelegate):
    """نمایش وضعیت به‌صورت برچسب رنگی داخل جدول."""
    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        fg, bg = STATUS_COLORS.get(text, ("#334155", "#e8ecf0"))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        fm = painter.fontMetrics()
        width = min(fm.horizontalAdvance(text) + 28, option.rect.width() - 10)
        r = QRectF(0, 0, width, 28)
        r.moveCenter(QRectF(option.rect).center())
        painter.setPen(Qt.NoPen); painter.setBrush(QColor(bg))
        painter.drawRoundedRect(r, 14, 14)
        painter.setPen(QColor(fg))
        painter.drawText(r, Qt.AlignCenter, fm.elidedText(text, Qt.ElideRight, int(r.width()) - 14))
        painter.restore()


class Notice(QDialog):
    """پنجره پیام فارسی و هماهنگ با ظاهر برنامه (جایگزین QMessageBox)."""
    KINDS = {
        "info": ("i", "#176b75", "#dff1f3"), "ok": ("✓", "#0f6b3a", "#dcf4e6"),
        "warn": ("!", "#9a6a00", "#fff1cf"), "ask": ("?", "#176b75", "#dff1f3"),
        "danger": ("!", "#a12a2a", "#fde2e2"),
    }

    def __init__(self, parent, kind, title, text, buttons):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(440)
        glyph, fg, bg = self.KINDS[kind]
        root = QVBoxLayout(self); root.setContentsMargins(26, 24, 26, 20); root.setSpacing(18)
        row = QHBoxLayout(); row.setSpacing(16)
        icon = QLabel(glyph); icon.setFixedSize(46, 46); icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:23px; font-size:22px; font-weight:700;")
        row.addWidget(icon, 0, Qt.AlignTop)
        col = QVBoxLayout(); col.setSpacing(6)
        t = QLabel(title); t.setObjectName("noticeTitle"); col.addWidget(t)
        m = QLabel(text); m.setObjectName("noticeText"); m.setWordWrap(True)
        m.setTextInteractionFlags(Qt.TextSelectableByMouse); col.addWidget(m)
        row.addLayout(col, 1)
        root.addLayout(row)
        bar = QHBoxLayout(); bar.setSpacing(10)
        for label, btn_kind, result in buttons:
            b = AnimButton(label, btn_kind); b.setMinimumWidth(96)
            b.clicked.connect(lambda checked=False, r=result: self.done(r))
            bar.addWidget(b)
        bar.addStretch(1)
        root.addLayout(bar)

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 170)


def notify(parent, kind, title, text):
    Notice(parent, kind, title, text, [("تأیید", "primary", 1)]).exec()


def confirm(parent, title, text, yes="بله", no="خیر", danger=False):
    d = Notice(parent, "danger" if danger else "ask", title, text,
               [(yes, "danger" if danger else "primary", 1), (no, "secondary", 0)])
    return d.exec() == 1




def mark(widget, bad):
    widget.setProperty("invalid", bad)
    widget.style().unpolish(widget); widget.style().polish(widget)


def draw_chevron(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor("#5b6b7b")); pen.setWidthF(2.0); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    cx, cy = 20, widget.height() / 2 + 1
    p.drawPolyline([QPointF(cx - 5, cy - 3), QPointF(cx, cy + 2), QPointF(cx + 5, cy - 3)])


class JalaliDateEdit(QWidget):
    """انتخاب تاریخ شمسی با سه لیست کشویی (روز، ماه، سال). با optional=True می‌توان آن را خالی گذاشت."""
    def __init__(self, optional=False, min_year=1380, parent=None):
        super().__init__(parent)
        self.optional = optional; self.min_year = min_year
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        self.day = ArrowCombo(); self.month = ArrowCombo(); self.year = ArrowCombo()
        self.day.setMinimumWidth(88)
        lay.addWidget(self.day, 2); lay.addWidget(self.month, 3); lay.addWidget(self.year, 3)
        if optional: self.month.addItem("—", None)
        for i, name in enumerate(JALALI_MONTHS, 1): self.month.addItem(name, i)
        self._fill_years()
        if optional: self.set_empty()
        else: self.set_jalali(*today_jalali())
        self.year.currentIndexChanged.connect(self._fill_days)
        self.month.currentIndexChanged.connect(self._fill_days)

    def _fill_years(self, y=None):
        cur = today_jalali()[0]
        hi, lo = cur + (0 if self.optional else 5), self.min_year
        if y: hi, lo = max(hi, y), min(lo, y)
        self.year.blockSignals(True); self.year.clear()
        if self.optional: self.year.addItem("—", None)
        for v in range(hi, lo - 1, -1): self.year.addItem(str(v), v)
        self.year.blockSignals(False)

    def _fill_days(self, *_):
        y, m = self.year.currentData(), self.month.currentData()
        keep = self.day.currentData()
        n = jalali_month_days(y, m) if (y and m) else 31
        self.day.blockSignals(True); self.day.clear()
        if self.optional: self.day.addItem("—", None)
        for v in range(1, n + 1): self.day.addItem(str(v), v)
        idx = self.day.findData(min(keep, n)) if keep else -1
        self.day.setCurrentIndex(idx if idx >= 0 else 0)
        self.day.blockSignals(False)

    def set_empty(self):
        for c in (self.year, self.month): c.blockSignals(True); c.setCurrentIndex(0); c.blockSignals(False)
        self._fill_days(); self.day.setCurrentIndex(0)

    def set_jalali(self, y, m, d):
        if self.year.findData(y) < 0: self._fill_years(y)
        self.year.blockSignals(True); self.month.blockSignals(True)
        self.year.setCurrentIndex(self.year.findData(y)); self.month.setCurrentIndex(self.month.findData(m))
        self.year.blockSignals(False); self.month.blockSignals(False)
        self._fill_days()
        self.day.setCurrentIndex(self.day.findData(min(d, self.day.count() - (1 if self.optional else 0))))

    def set_iso(self, iso):
        try: self.set_jalali(*g2j(int(iso[0:4]), int(iso[5:7]), int(iso[8:10])))
        except (ValueError, IndexError):
            if self.optional: self.set_empty()

    def is_partial(self):
        vals = (self.year.currentData(), self.month.currentData(), self.day.currentData())
        return any(v is None for v in vals) and any(v is not None for v in vals)

    def iso(self):
        vals = (self.year.currentData(), self.month.currentData(), self.day.currentData())
        if any(v is None for v in vals): return ""
        gy, gm, gd = j2g(*vals)
        return f"{gy:04d}-{gm:02d}-{gd:02d}"


class LogoLabel(QWidget):
    """نمایش لوگو (PNG شفاف) با اندازه‌ی ثابت و کیفیت بالا روی هر تراکم پیکسلی."""
    def __init__(self, b64, height, parent=None):
        super().__init__(parent)
        self._pm = QPixmap()
        self._pm.loadFromData(QByteArray(base64.b64decode(b64)), "PNG")
        self.setFixedSize(round(self._pm.width() * height / self._pm.height()), height)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        p.drawPixmap(self.rect(), self._pm)


class ChoiceCard(QFrame):
    """کارت بزرگ صفحه‌ی اصلی؛ با ماوس نرم تغییر رنگ می‌دهد."""
    clicked = Signal()

    def __init__(self, title, accent="#176b75", parent=None):
        super().__init__(parent)
        self._accent = QColor(accent)
        self._t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180); self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._tick)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(300, 170); self.setMaximumWidth(440)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(170)
        lay = QVBoxLayout(self); lay.setContentsMargins(28, 40, 28, 28); lay.setSpacing(16)
        t = QLabel(title); t.setObjectName("cardTitle"); t.setAlignment(Qt.AlignCenter)
        go = QLabel("ورود"); go.setObjectName("cardGo"); go.setAlignment(Qt.AlignCenter)
        for w in (t, go): w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(t, 1); lay.addWidget(go)

    def _tick(self, v):
        self._t = float(v); self.update()

    def _go(self, target):
        self._anim.stop(); self._anim.setStartValue(self._t); self._anim.setEndValue(target); self._anim.start()

    def enterEvent(self, e): self._go(1.0); super().enterEvent(e)
    def leaveEvent(self, e): self._go(0.0); super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self._t
        def mix(a, b):
            a, b = QColor(a), QColor(b)
            return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t), int(a.blue() + (b.blue() - a.blue()) * t))
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        pen = QPen(mix("#dbe4ec", self._accent.name())); pen.setWidthF(1.5 + t * 1.0)
        p.setPen(pen); p.setBrush(mix("#ffffff", "#f1f9fa"))
        p.drawRoundedRect(r, 20, 20)
        bar = QRectF(r.left() + 28, r.top(), r.width() - 56, 5)
        p.setPen(Qt.NoPen); p.setBrush(self._accent)
        p.drawRoundedRect(bar, 2.5, 2.5)


# ----------------------------------------------------------------------------
# پنجره‌های ورود و رمز عبور
# ----------------------------------------------------------------------------
class RecoveryCodeDialog(QDialog):
    """نمایش کد بازیابی؛ تا تأیید «یادداشت کردم» نمی‌توان بست."""
    def __init__(self, parent, code):
        super().__init__(parent)
        self.setWindowTitle("کد بازیابی رمز عبور")
        self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(500)
        self.code = code
        root = QVBoxLayout(self); root.setContentsMargins(28, 24, 28, 22); root.setSpacing(14)
        t = QLabel("کد بازیابی شما"); t.setObjectName("dlgTitle"); root.addWidget(t)
        m = QLabel("این کد تنها راه ورود در صورت فراموشی رمز عبور است. آن را همین حالا در جای امنی یادداشت کنید؛ این کد دوباره نمایش داده نمی‌شود.")
        m.setWordWrap(True); m.setObjectName("boxText"); root.addWidget(m)
        box = QLabel(code); box.setObjectName("codeBox"); box.setAlignment(Qt.AlignCenter)
        box.setLayoutDirection(Qt.LeftToRight); box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(box)
        copy = AnimButton("کپی کد", "secondary")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(code))
        root.addWidget(copy)
        self.ack = QCheckBox("کد بازیابی را در جای امنی یادداشت کردم")
        root.addWidget(self.ack)
        self.go = AnimButton("ادامه", "primary"); self.go.setEnabled(False)
        self.ack.toggled.connect(self.go.setEnabled); self.go.clicked.connect(self.accept)
        root.addWidget(self.go)

    def reject(self):
        if self.ack.isChecked():
            super().reject()

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 180)


class SimpleForm(QDialog):
    """قالب مشترک پنجره‌های کوچک رمز: عنوان، چند کادر، پیام خطا و دکمه."""
    def __init__(self, parent, title, heading, fields, ok_text):
        super().__init__(parent)
        self.setWindowTitle(title); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        root = QVBoxLayout(self); root.setContentsMargins(28, 24, 28, 22); root.setSpacing(12)
        h = QLabel(heading); h.setObjectName("dlgTitle"); root.addWidget(h)
        self.edits = {}
        for key, placeholder, secret in fields:
            e = QLineEdit(); e.setPlaceholderText(placeholder); e.setMinimumHeight(42)
            if secret: e.setEchoMode(QLineEdit.Password)
            e.textChanged.connect(lambda _=None, e=e: mark(e, False))
            self.edits[key] = e; root.addWidget(e)
        self.error = QLabel(""); self.error.setObjectName("error"); self.error.setWordWrap(True); self.error.hide()
        root.addWidget(self.error)
        row = QHBoxLayout(); row.setSpacing(10)
        ok = AnimButton(ok_text, "primary"); ok.setDefault(True); ok.setMinimumWidth(140)
        cancel = AnimButton("انصراف", "secondary")
        ok.clicked.connect(self.try_accept); cancel.clicked.connect(self.reject)
        row.addWidget(ok); row.addWidget(cancel); row.addStretch(1); root.addLayout(row)

    def val(self, key): return self.edits[key].text()

    def fail(self, msg, *keys):
        self.error.setText(msg); self.error.show()
        for k in keys: mark(self.edits[k], True)
        if keys: self.edits[keys[0]].setFocus()

    def validate(self):  # در زیرکلاس‌ها بازنویسی می‌شود؛ True یعنی معتبر
        return True

    def try_accept(self):
        if self.validate(): self.accept()

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 180)


class ChangePasswordDialog(SimpleForm):
    def __init__(self, parent):
        super().__init__(parent, "تغییر رمز عبور", "تغییر رمز عبور",
                         [("old", "رمز عبور فعلی", True), ("new", "رمز عبور جدید", True), ("rep", "تکرار رمز عبور جدید", True)],
                         "ذخیره رمز جدید")

    def validate(self):
        if not check_secret("pw", self.val("old")):
            self.fail("رمز عبور فعلی درست نیست.", "old"); return False
        problem = password_problem(self.val("new"), self.val("rep"))
        if problem:
            self.fail(problem, "new", "rep"); return False
        set_secret("pw", self.val("new"))
        return True


class ResetPasswordDialog(SimpleForm):
    """تعیین رمز جدید با کد بازیابی."""
    def __init__(self, parent):
        super().__init__(parent, "بازیابی رمز عبور", "بازیابی رمز عبور",
                         [("code", "کد بازیابی (مثلاً ABCD-EFGH-JKLM-NPQR)", False), ("new", "رمز عبور جدید", True), ("rep", "تکرار رمز عبور جدید", True)],
                         "تعیین رمز جدید")
        self.edits["code"].setLayoutDirection(Qt.LeftToRight)
        self.new_code = None

    def validate(self):
        if not check_secret("rc", norm_code(self.val("code"))):
            self.fail("کد بازیابی درست نیست.", "code"); return False
        problem = password_problem(self.val("new"), self.val("rep"))
        if problem:
            self.fail(problem, "new", "rep"); return False
        set_secret("pw", self.val("new"))
        self.new_code = new_recovery_code()
        return True


class LoginDialog(QDialog):
    """صفحه ورود (یا تعیین رمز در اولین اجرا). نام کاربری فعلاً بررسی نمی‌شود؛ فقط رمز عبور اعتبار دارد."""
    def __init__(self, first_run=False):
        super().__init__()
        self.first_run = first_run
        self.setWindowTitle(APP_NAME)
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(900, 640); self.setMinimumSize(780, 600)
        root = QVBoxLayout(self); root.setContentsMargins(36, 28, 36, 28)
        top = QHBoxLayout()
        from logos_data import LOGO_ORG, LOGO_EMBLEM
        top.addWidget(LogoLabel(LOGO_ORG, 128), 0, Qt.AlignTop)       # سمت راست: سازمان فرهنگی
        top.addStretch(1)
        top.addWidget(LogoLabel(LOGO_EMBLEM, 128), 0, Qt.AlignTop)    # سمت چپ: نشان شهرداری
        root.addLayout(top)
        root.addStretch(1)
        card = QFrame(); card.setObjectName("card"); card.setFixedWidth(430)
        cl = QVBoxLayout(card); cl.setContentsMargins(32, 30, 32, 26); cl.setSpacing(12)
        title = QLabel("تعیین رمز عبور" if first_run else "ورود به سامانه"); title.setObjectName("dlgTitle")
        title.setAlignment(Qt.AlignCenter); cl.addWidget(title)
        sub = QLabel("برای محافظت از اطلاعات، یک رمز عبور تعیین کنید." if first_run else APP_NAME)
        sub.setObjectName("subtitleDark"); sub.setAlignment(Qt.AlignCenter); sub.setWordWrap(True); cl.addWidget(sub)
        self.user = None
        if not first_run:
            self.user = QLineEdit(); self.user.setPlaceholderText("نام کاربری"); self.user.setMinimumHeight(44); cl.addWidget(self.user)
        self.pw = QLineEdit(); self.pw.setPlaceholderText("رمز عبور"); self.pw.setEchoMode(QLineEdit.Password); self.pw.setMinimumHeight(44)
        cl.addWidget(self.pw)
        self.pw2 = None
        if first_run:
            self.pw2 = QLineEdit(); self.pw2.setPlaceholderText("تکرار رمز عبور"); self.pw2.setEchoMode(QLineEdit.Password); self.pw2.setMinimumHeight(44)
            cl.addWidget(self.pw2)
            hint = QLabel(f"حداقل {fa(MIN_PASSWORD)} نویسه. پس از تعیین رمز، یک کد بازیابی نشان داده می‌شود."); hint.setObjectName("selected"); hint.setWordWrap(True)
            cl.addWidget(hint)
        self.error = QLabel(""); self.error.setObjectName("error"); self.error.setAlignment(Qt.AlignCenter); self.error.setWordWrap(True); self.error.hide()
        cl.addWidget(self.error)
        self.go = AnimButton("ذخیره و ادامه" if first_run else "ورود", "primary"); self.go.setMinimumHeight(46); self.go.setDefault(True)
        self.go.clicked.connect(self.submit); cl.addWidget(self.go)
        self.pw.returnPressed.connect(self.submit)
        if self.pw2: self.pw2.returnPressed.connect(self.submit)
        if self.user: self.user.returnPressed.connect(self.pw.setFocus)
        if not first_run:
            forgot = QPushButton("فراموشی رمز عبور"); forgot.setObjectName("link"); forgot.setCursor(Qt.PointingHandCursor)
            forgot.clicked.connect(self.forgot); cl.addWidget(forgot, 0, Qt.AlignHCenter)
        for e in (self.pw, self.pw2):
            if e: e.textChanged.connect(lambda _=None, e=e: mark(e, False))
        root.addWidget(card, 0, Qt.AlignHCenter)
        root.addStretch(2)
        (self.user or self.pw).setFocus()

    def show_error(self, msg, *fields):
        self.error.setText(msg); self.error.show()
        for f in fields: mark(f, True)

    def submit(self):
        if self.first_run:
            problem = password_problem(self.pw.text(), self.pw2.text())
            if problem: self.show_error(problem, self.pw, self.pw2); return
            set_secret("pw", self.pw.text())
            code = new_recovery_code()
            RecoveryCodeDialog(self, code).exec()
            self.accept(); return
        if check_secret("pw", self.pw.text()):
            self.accept(); return
        self.show_error("رمز عبور نادرست است.", self.pw)
        self.pw.clear(); self.pw.setFocus()
        self.go.setEnabled(False); QTimer.singleShot(1500, lambda: self.go.setEnabled(True))  # کند کردن حدس‌زدن

    def forgot(self):
        d = ResetPasswordDialog(self)
        if d.exec() == QDialog.Accepted:
            RecoveryCodeDialog(self, d.new_code).exec()
            notify(self, "ok", "رمز عبور تغییر کرد", "رمز عبور جدید ثبت شد. اکنون با رمز جدید وارد شوید.")
            self.pw.clear(); self.error.hide()

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 240)


# ----------------------------------------------------------------------------
# فرم‌های ثبت و ویرایش
# ----------------------------------------------------------------------------
class RecordDialog(QDialog):
    """پایه‌ی فرم‌ها: عنوان، فرم، خطای داخل پنجره، دکمه‌ها."""
    def __init__(self, parent, title, heading):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(640)
        self.setLayoutDirection(Qt.RightToLeft)
        self.root = QVBoxLayout(self); self.root.setContentsMargins(28, 24, 28, 22); self.root.setSpacing(16)
        h = QLabel(heading); h.setObjectName("dlgTitle"); self.root.addWidget(h)
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(18); self.form.setVerticalSpacing(12)
        self.form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.root.addLayout(self.form)
        self.error = QLabel(""); self.error.setObjectName("error"); self.error.hide(); self.root.addWidget(self.error)

    def add_buttons(self):
        buttons = QHBoxLayout(); buttons.setSpacing(10)
        save = AnimButton("ذخیره پرونده", "primary"); cancel = AnimButton("انصراف", "secondary")
        save.setMinimumWidth(130); cancel.setMinimumWidth(100); save.setDefault(True)
        save.clicked.connect(self.accept); cancel.clicked.connect(self.reject)
        buttons.addWidget(save); buttons.addWidget(cancel); buttons.addStretch(1)
        self.root.addLayout(buttons)

    def problems(self):
        """فهرست (پیام، کادرهای نامعتبر)؛ خالی یعنی معتبر."""
        return []

    def accept(self):
        found = self.problems()
        for w in self.watched: mark(w, False)
        if found:
            msg, widgets = found[0]
            for w in widgets: mark(w, True)
            self.error.setText(msg); self.error.show()
            if widgets: widgets[0].setFocus()
            return
        super().accept()

    watched = ()

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 200)


class CoachDialog(RecordDialog):
    def __init__(self, parent=None, row=None):
        super().__init__(parent, "ثبت / ویرایش اطلاعات استاد یا مربی",
                         "ویرایش پرونده استاد / مربی" if row else "ثبت پرونده استاد / مربی جدید")
        self.row = row
        self.first = QLineEdit()
        self.last = QLineEdit()
        self.phone = QLineEdit()
        self.specialty = ArrowCombo(); self.specialty.setEditable(True); self.specialty.addItems(CATEGORIES)
        self.education = QLineEdit()
        self.experience = QTextEdit(); self.experience.setFixedHeight(96); self.experience.setTabChangesFocus(True)
        self.availability = QLineEdit(); self.availability.setPlaceholderText("مثلاً صبح‌ها، عصرها، روزهای زوج...")
        self.status = ArrowCombo(); self.status.addItems(STATUSES)
        self.notes = QTextEdit(); self.notes.setFixedHeight(76); self.notes.setTabChangesFocus(True)
        for label, widget in [
            ("نام *", self.first), ("نام خانوادگی *", self.last),
            ("شماره تماس", self.phone), ("رشته / تخصص اصلی", self.specialty),
            ("تحصیلات و مدارک تخصصی", self.education),
            ("خلاصه سوابق تدریس و فعالیت", self.experience),
            ("زمان‌های همکاری", self.availability), ("وضعیت بررسی", self.status),
            ("یادداشت کارشناسی", self.notes)
        ]: self.form.addRow(label, widget)
        self.watched = (self.first, self.last)
        self.add_buttons()
        for w in self.watched:
            w.textChanged.connect(lambda _=None, w=w: mark(w, False))
        if row:
            self.first.setText(row["first_name"] or "")
            self.last.setText(row["last_name"] or "")
            self.phone.setText(row["phone"] or "")
            self.specialty.setCurrentText(row["specialty"] or "")
            self.education.setText(row["education"] or "")
            self.experience.setPlainText(row["experience"] or "")
            self.availability.setText(row["availability"] or "")
            self.status.setCurrentText(row["status"] or STATUSES[0])
            self.notes.setPlainText(row["notes"] or "")

    def problems(self):
        missing = [w for w in (self.first, self.last) if not w.text().strip()]
        return [("نام و نام خانوادگی الزامی است.", missing)] if missing else []

    def values(self):
        return [self.first.text().strip(), self.last.text().strip(), self.phone.text().strip(),
                self.specialty.currentText().strip(), self.education.text().strip(),
                self.experience.toPlainText().strip(), self.availability.text().strip(),
                self.status.currentText(), self.notes.toPlainText().strip()]


class StudentDialog(RecordDialog):
    NO_COACH = "— انتخاب نشده —"

    def __init__(self, parent=None, row=None):
        super().__init__(parent, "ثبت / ویرایش اطلاعات ثبت‌نام",
                         "ویرایش اطلاعات ثبت‌نام" if row else "ثبت‌نام جدید")
        self.first = QLineEdit()
        self.last = QLineEdit()
        self.phone = QLineEdit()
        self.birth = JalaliDateEdit(optional=True, min_year=1300)
        self.field = ArrowCombo(); self.field.setEditable(True); self.field.addItems(CATEGORIES)
        self.coach = ArrowCombo(); self.coach.addItem(self.NO_COACH, None)
        with connect() as con:
            for c in con.execute("SELECT id,file_code,first_name,last_name FROM coaches ORDER BY last_name, first_name").fetchall():
                self.coach.addItem(f'{c["first_name"]} {c["last_name"]} — {c["file_code"]}', c["id"])
        self.reg_date = JalaliDateEdit()
        self.status = ArrowCombo(); self.status.addItems(STUDENT_STATUSES)
        self.reason = QLineEdit(); self.reason.setPlaceholderText("دلیل انصراف را بنویسید")
        self.notes = QTextEdit(); self.notes.setFixedHeight(76); self.notes.setTabChangesFocus(True)
        for label, widget in [
            ("نام *", self.first), ("نام خانوادگی *", self.last), ("شماره تماس", self.phone),
            ("تاریخ تولد", self.birth), ("رشته / کلاس", self.field), ("مربی", self.coach),
            ("تاریخ ثبت‌نام", self.reg_date), ("وضعیت", self.status),
            ("دلیل انصراف *", self.reason), ("یادداشت", self.notes)
        ]: self.form.addRow(label, widget)
        self.watched = (self.first, self.last, self.reason, self.birth.day, self.birth.month, self.birth.year)
        self.add_buttons()
        for w in self.watched:
            if isinstance(w, QLineEdit):
                w.textChanged.connect(lambda _=None, w=w: mark(w, False))
            else:
                w.currentIndexChanged.connect(lambda _=None, w=w: mark(w, False))
        self.status.currentTextChanged.connect(self._status_changed)
        if row:
            self.first.setText(row["first_name"] or "")
            self.last.setText(row["last_name"] or "")
            self.phone.setText(row["phone"] or "")
            self.birth.set_iso(row["birth_date"] or "")
            self.field.setCurrentText(row["field"] or "")
            i = self.coach.findData(row["coach_id"])
            self.coach.setCurrentIndex(i if i >= 0 else 0)
            self.reg_date.set_iso(row["registered_at"] or "")
            self.status.setCurrentText(row["status"] or STUDENT_STATUSES[0])
            self.reason.setText(row["drop_reason"] or "")
            self.notes.setPlainText(row["notes"] or "")
        self._status_changed(self.status.currentText())

    def _status_changed(self, text):
        self.form.setRowVisible(self.reason, text == "انصراف")

    def problems(self):
        found = []
        missing = [w for w in (self.first, self.last) if not w.text().strip()]
        if missing: found.append(("نام و نام خانوادگی الزامی است.", missing))
        if self.birth.is_partial():
            found.append(("تاریخ تولد را کامل انتخاب کنید، یا هر سه بخش آن را خالی بگذارید.", [self.birth.day, self.birth.month, self.birth.year]))
        if self.status.currentText() == "انصراف" and not self.reason.text().strip():
            found.append(("برای وضعیت «انصراف»، دلیل انصراف را بنویسید.", [self.reason]))
        return found

    def values(self):
        return [self.first.text().strip(), self.last.text().strip(), self.phone.text().strip(),
                self.birth.iso(), self.field.currentText().strip(),
                self.coach.currentData(), self.reg_date.iso(),
                self.status.currentText(),
                self.reason.text().strip() if self.status.currentText() == "انصراف" else "",
                self.notes.toPlainText().strip()]


# ----------------------------------------------------------------------------
# بخش‌های برنامه
# ----------------------------------------------------------------------------


# ----------------------------------------------------------------------------
# پیامک و تولد
# ----------------------------------------------------------------------------
SMS_SIGNATURE = "سازمان فرهنگی اجتماعی و ورزشی شهرداری فردیس"
SMS_KINDS = [("birthday", "تبریک تولد"), ("schedule", "تغییر زمان کلاس"), ("cancel", "لغو کلاس"), ("tuition", "سررسید شهریه")]


class SmsNotConfigured(Exception):
    pass


def send_sms(number, text):
    """نقطه‌ی اتصال به سرویس پیامک (مثلاً کاوه‌نگار). تا زمانی که سرویسی متصل نشده، پیامی ارسال نمی‌شود."""
    raise SmsNotConfigured()


def sms_text(kind, name, field="", old="", new="", date_text="", amount=""):
    if kind == "birthday":
        body = f"{name} عزیز در سالروز تولدتان بهترین‌ها را برای شما آرزو می‌کنیم."
    elif kind == "schedule":
        body = f"{name} عزیز، زمان کلاس {field} از {old} به {new} تغییر کرد."
    elif kind == "cancel":
        body = f"{name} عزیز، کلاس {field} در تاریخ {date_text} برگزار نمی‌شود."
    else:
        amt = f" به مبلغ {amount}" if amount else ""
        body = f"{name} عزیز، سررسید شهریه کلاس {field}{amt} {date_text} می‌باشد."
    return body + "\n" + SMS_SIGNATURE


def birthday_today(iso, today=None):
    """تولد به‌صورت ماه و روز شمسی سنجیده می‌شود. متولد ۳۰ اسفند در سال غیرکبیسه ۲۹ اسفند جشن می‌گیرد."""
    try: jy, jm, jd = g2j(int(iso[0:4]), int(iso[5:7]), int(iso[8:10]))
    except (ValueError, IndexError): return False
    ty, tm, td = today or today_jalali()
    if (jm, jd) == (tm, td): return True
    return (jm, jd) == (12, 30) and (tm, td) == (12, 29) and jalali_month_days(ty, 12) == 29


class SmsDialog(QDialog):
    """پیش‌نمایش و ارسال پیامک برای یک هنرجو؛ شماره از پرونده‌ی او خوانده می‌شود."""
    def __init__(self, parent, student, kind):
        super().__init__(parent)
        self.kind = kind
        self.name = f'{student["first_name"]} {student["last_name"]}'.strip()
        self.phone = (student["phone"] or "").strip()
        self.setWindowTitle("ارسال پیامک"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(620)
        root = QVBoxLayout(self); root.setContentsMargins(28, 24, 28, 22); root.setSpacing(14)
        h = QLabel("ارسال پیامک: " + dict(SMS_KINDS)[kind]); h.setObjectName("dlgTitle"); root.addWidget(h)
        to = QLabel(f"گیرنده: {self.name} — " + (ltr(self.phone) if self.phone else "شماره‌ای ثبت نشده است"))
        to.setObjectName("selected"); root.addWidget(to)
        form = QFormLayout(); form.setHorizontalSpacing(18); form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter); form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.field = QLineEdit(student["field"] or ""); self.old = QLineEdit(); self.new = QLineEdit(); self.amount = QLineEdit()
        self.date = JalaliDateEdit()
        self.old.setPlaceholderText("مثلاً شنبه ساعت ۱۶"); self.new.setPlaceholderText("مثلاً یکشنبه ساعت ۱۷")
        self.amount.setPlaceholderText("مثلاً ۱٬۲۰۰٬۰۰۰ تومان (اختیاری)")
        rows = {"schedule": [("رشته / کلاس *", self.field), ("زمان قبلی *", self.old), ("زمان جدید *", self.new)],
                "cancel": [("رشته / کلاس *", self.field), ("تاریخ لغو *", self.date)],
                "tuition": [("رشته / کلاس *", self.field), ("تاریخ سررسید *", self.date), ("مبلغ", self.amount)],
                "birthday": []}[kind]
        for label, w in rows: form.addRow(label, w)
        if rows: root.addLayout(form)
        root.addWidget(QLabel("پیش‌نمایش پیام"))
        self.preview = QTextEdit(); self.preview.setReadOnly(True); self.preview.setLayoutDirection(Qt.RightToLeft); self.preview.setFixedHeight(128); root.addWidget(self.preview)
        self.error = QLabel(""); self.error.setObjectName("error"); self.error.setWordWrap(True); self.error.hide(); root.addWidget(self.error)
        row = QHBoxLayout(); row.setSpacing(10)
        send = AnimButton("ارسال پیامک", "primary"); send.setMinimumWidth(140); send.setDefault(True)
        cancel = AnimButton("انصراف", "secondary")
        send.clicked.connect(self.send); cancel.clicked.connect(self.reject)
        row.addWidget(send); row.addWidget(cancel); row.addStretch(1); root.addLayout(row)
        for e in (self.field, self.old, self.new, self.amount): e.textChanged.connect(self.update_preview)
        for c in (self.date.day, self.date.month, self.date.year): c.currentIndexChanged.connect(self.update_preview)
        self.update_preview()

    def compose(self, placeholders=True):
        def val(w, ph): return w.text().strip() or (ph if placeholders else "")
        return sms_text(self.kind, self.name, field=val(self.field, "[رشته]"), old=val(self.old, "[زمان قبلی]"),
                        new=val(self.new, "[زمان جدید]"), date_text=jdate_str(self.date.iso()), amount=self.amount.text().strip())

    def update_preview(self, *_):
        self.preview.setPlainText(self.compose())

    def send(self):
        need = {"schedule": [self.field, self.old, self.new], "cancel": [self.field], "tuition": [self.field], "birthday": []}[self.kind]
        if not self.phone:
            self.error.setText("برای این هنرجو شماره تماس ثبت نشده است. ابتدا شماره را در پرونده وارد کنید."); self.error.show(); return
        if any(not w.text().strip() for w in need):
            self.error.setText("فیلدهای ستاره‌دار را کامل کنید."); self.error.show(); return
        try:
            send_sms(self.phone, self.compose(placeholders=False))
        except SmsNotConfigured:
            notify(self, "warn", "سرویس پیامک متصل نیست", "اتصال به سرویس پیامک هنوز انجام نشده است؛ پیامی ارسال نشد."); return
        except Exception as e:
            notify(self, "danger", "خطا در ارسال", str(e)); return
        notify(self, "ok", "ارسال پیامک", "پیامک ارسال شد."); self.accept()

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 180)


class BirthdayDialog(QDialog):
    """فهرست تولدهای امروز هنگام ورود به برنامه."""
    def __init__(self, parent, rows):
        super().__init__(parent)
        self.setWindowTitle("تولد امروز"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(560)
        root = QVBoxLayout(self); root.setContentsMargins(28, 24, 28, 22); root.setSpacing(14)
        t = QLabel(f"امروز تولد {fa(len(rows))} نفر از ثبت‌نام‌شدگان است"); t.setObjectName("dlgTitle"); root.addWidget(t)
        inner = QWidget(); il = QVBoxLayout(inner); il.setContentsMargins(0, 0, 0, 0); il.setSpacing(10)
        for r in rows:
            line = QFrame(); line.setObjectName("card")
            hl = QHBoxLayout(line); hl.setContentsMargins(16, 12, 16, 12); hl.setSpacing(12)
            info = QLabel(f'{r["first_name"]} {r["last_name"]}' + (f' — {r["field"]}' if r["field"] else "") + f' ({r["status"]})')
            hl.addWidget(info, 1)
            b = AnimButton("ارسال تبریک", "primary")
            b.clicked.connect(lambda checked=False, row=r: SmsDialog(self, row, "birthday").exec())
            hl.addWidget(b)
            il.addWidget(line)
        il.addStretch(1)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(inner)
        scroll.setMaximumHeight(360); root.addWidget(scroll)
        close = AnimButton("بستن", "secondary"); close.clicked.connect(self.accept)
        row = QHBoxLayout(); row.addWidget(close); row.addStretch(1); root.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e); fade_window(self, 200)


def open_path(parent, path):
    if not Path(path).exists():
        notify(parent, "warn", "فایل پیدا نشد", "فایل یا پوشه در مسیر ذخیره‌شده وجود ندارد."); return
    if os.name == "nt": os.startfile(str(path))
    elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
    else: subprocess.Popen(["xdg-open", str(path)])


class ListSection(QWidget):
    """پایه‌ی هر دو بخش: جدول، جست‌وجو، فیلتر وضعیت، ویرایش، حذف، پیوست، پشتیبان‌گیری."""
    back_requested = Signal()
    TITLE = ""; HEADERS = []; STATUS_COL = 0; ALL_STATUSES = []
    SEARCH_HINT = ""; ADD_LABEL = ""; COUNT_TEXT = ""; SCOPE_TITLE = ""; SCOPE_TEXT = ""; CSV_BUTTON = ""
    TABLE = ""; ATT_TABLE = ""; ATT_FK = ""; ATT_DIR = ""; DELETE_ASK = ""
    SHRINK_COLS = (0,)
    ATT_ADD_LABEL = "افزودن رزومه / سوابق"; ATT_DIALOG_TITLE = "انتخاب رزومه و سوابق"
    NO_SELECTION = "برای افزودن یا مشاهده رزومه، ابتدا یک پرونده را انتخاب کنید."

    def __init__(self):
        super().__init__()
        self.current_id = None
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(10)
        head = QHBoxLayout(); head.setSpacing(14)
        back = AnimButton("بازگشت به صفحه اصلی", "secondary"); back.clicked.connect(self.back_requested.emit)
        head.addWidget(back)
        title = QLabel(self.TITLE); title.setObjectName("sectionTitle"); head.addWidget(title); head.addStretch(1)
        root.addLayout(head)
        self.tabs = QTabWidget(); root.addWidget(self.tabs, 1)

        page = QWidget(); page.setObjectName("page")
        layout = QVBoxLayout(page); layout.setContentsMargins(0, 4, 0, 0); layout.setSpacing(12)
        tools = QHBoxLayout(); tools.setSpacing(10)
        self.search = QLineEdit(); self.search.setPlaceholderText(self.SEARCH_HINT)
        self.search.setClearButtonEnabled(True); self.search.setMinimumHeight(40)
        self.search.textChanged.connect(self.load_rows); tools.addWidget(self.search, 1)
        self.filter_status = ArrowCombo(); self.filter_status.addItems(["همه وضعیت‌ها"] + self.ALL_STATUSES)
        self.filter_status.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); self.filter_status.setMinimumWidth(190)
        self.filter_status.currentTextChanged.connect(self.load_rows); tools.addWidget(self.filter_status)
        add = AnimButton(self.ADD_LABEL, "primary"); add.clicked.connect(self.add_record); tools.addWidget(add)
        edit = AnimButton("ویرایش", "secondary"); edit.clicked.connect(self.edit_record); tools.addWidget(edit)
        delete = AnimButton("حذف", "danger"); delete.clicked.connect(self.delete_record); tools.addWidget(delete)
        layout.addLayout(tools)
        counter = QHBoxLayout()
        self.count_label = QLabel(""); self.count_label.setObjectName("count")
        counter.addWidget(self.count_label); counter.addStretch(1); layout.addLayout(counter)
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows); self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Stretch)
        for c in self.SHRINK_COLS: hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setMinimumSectionSize(90); hh.setHighlightSections(False)
        self.table.verticalHeader().setVisible(False); self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setShowGrid(False); self.table.setAlternatingRowColors(True)
        self.table.setMouseTracking(True)
        self.table.setItemDelegateForColumn(self.STATUS_COL, StatusDelegate(self.table))
        self.table.itemSelectionChanged.connect(self.selection_changed); self.table.doubleClicked.connect(self.edit_record)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu); self.table.customContextMenuRequested.connect(self.context_menu)
        layout.addWidget(self.table, 1)
        filebar = QHBoxLayout(); filebar.setSpacing(10)
        self.selected_label = QLabel(self.NO_SELECTION); self.selected_label.setObjectName("selected")
        filebar.addWidget(self.selected_label, 1)
        addfile = AnimButton(self.ATT_ADD_LABEL, "secondary"); addfile.clicked.connect(self.add_attachment); filebar.addWidget(addfile)
        for extra in self.extra_filebar_widgets(): filebar.addWidget(extra)
        viewfile = AnimButton("مشاهده فایل‌های پرونده", "secondary"); viewfile.clicked.connect(self.view_attachments); filebar.addWidget(viewfile)
        layout.addLayout(filebar)
        self.tabs.addTab(page, self.TITLE)
        self.tabs.addTab(self.build_info_tab(), "پشتیبان‌گیری و راهنما")
        self.tabs.currentChanged.connect(lambda i: fade_in(self.tabs.widget(i), 260, 0.1))
        self.load_rows()

    def build_info_tab(self):
        info = QWidget(); info.setObjectName("page")
        il = QVBoxLayout(info); il.setContentsMargins(0, 4, 0, 0); il.setSpacing(12)
        box = QGroupBox(self.SCOPE_TITLE)
        bl = QVBoxLayout(box)
        txt = QLabel(self.SCOPE_TEXT); txt.setWordWrap(True); txt.setObjectName("boxText"); bl.addWidget(txt)
        il.addWidget(box)
        backup = AnimButton("تهیه نسخه پشتیبان از پایگاه داده و همه‌ی فایل‌ها", "primary"); backup.clicked.connect(self.backup); il.addWidget(backup)
        export = AnimButton(self.CSV_BUTTON, "secondary"); export.clicked.connect(self.export_csv); il.addWidget(export)
        openfolder = AnimButton("باز کردن پوشه اطلاعات نرم‌افزار", "secondary"); openfolder.clicked.connect(lambda: open_path(self, ROOT)); il.addWidget(openfolder)
        chpw = AnimButton("تغییر رمز عبور", "secondary"); chpw.clicked.connect(self.change_password); il.addWidget(chpw)
        for b in (backup, export, openfolder, chpw): b.setMinimumHeight(46)
        warning = QLabel("نکته: اطلاعات فقط روی همین رایانه ذخیره می‌شود. از پوشه پشتیبان در محل امن نگهداری کنید."); warning.setWordWrap(True); warning.setObjectName("hint"); il.addWidget(warning)
        il.addStretch()
        return info

    # --- بخش‌هایی که زیرکلاس‌ها پر می‌کنند ---
    def fetch(self, q, status): raise NotImplementedError
    def cells(self, r): raise NotImplementedError
    def status_tip(self, r): return ""
    def open_dialog(self, row): raise NotImplementedError
    def insert(self, v): raise NotImplementedError
    def update(self, id_, v): raise NotImplementedError
    def can_delete(self, id_): return True
    def export_csv(self): raise NotImplementedError

    def extra_filebar_widgets(self): return []
    def context_menu(self, pos): pass

    def reload(self):
        self.load_rows()

    def load_rows(self):
        q = self.search.text().strip() if hasattr(self, "search") else ""
        status = self.filter_status.currentText() if hasattr(self, "filter_status") else "همه وضعیت‌ها"
        rows = self.fetch(q, status)
        self.table.setRowCount(0)
        for r in rows:
            i = self.table.rowCount(); self.table.insertRow(i)
            for c, v in enumerate(self.cells(r)):
                item = QTableWidgetItem(str(v or "")); item.setTextAlignment(Qt.AlignCenter); self.table.setItem(i, c, item)
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
            tip = self.status_tip(r)
            if tip: self.table.item(i, self.STATUS_COL).setToolTip(tip)
        self.count_label.setText(f"{self.COUNT_TEXT} {fa(len(rows))}")
        self.current_id = None; self.selected_label.setText(self.NO_SELECTION)

    def selection_changed(self):
        items = self.table.selectedItems()
        self.current_id = self.table.item(items[0].row(), 0).data(Qt.UserRole) if items else None
        self.selected_label.setText(f"کد پرونده انتخاب‌شده: {self.table.item(items[0].row(), 0).text()}" if items else "پرونده‌ای انتخاب نشده است.")

    def need_selection(self):
        notify(self, "info", "انتخاب پرونده", "ابتدا یک پرونده را انتخاب کنید.")

    def get_row(self, id_):
        with connect() as con: return con.execute(f"SELECT * FROM {self.TABLE} WHERE id=?", (id_,)).fetchone()

    def add_record(self):
        d = self.open_dialog(None)
        if d.exec() == QDialog.Accepted:
            self.insert(d.values()); self.load_rows()

    def edit_record(self):
        if not self.current_id: self.need_selection(); return
        d = self.open_dialog(self.get_row(self.current_id))
        if d.exec() == QDialog.Accepted:
            self.update(self.current_id, d.values()); self.load_rows()

    def delete_record(self):
        if not self.current_id: self.need_selection(); return
        if not self.can_delete(self.current_id): return
        if confirm(self, "تأیید حذف", self.DELETE_ASK, yes="بله، حذف شود", no="انصراف", danger=True):
            with connect() as con: con.execute(f"DELETE FROM {self.TABLE} WHERE id=?", (self.current_id,))
            self.load_rows()

    def add_attachment(self):
        if not self.current_id: self.need_selection(); return
        files, _ = QFileDialog.getOpenFileNames(self, self.ATT_DIALOG_TITLE, "", ALLOWED)
        if not files: return
        with connect() as con:
            row = con.execute(f"SELECT file_code FROM {self.TABLE} WHERE id=?", (self.current_id,)).fetchone()
            folder = ROOT / self.ATT_DIR / row["file_code"]; folder.mkdir(parents=True, exist_ok=True)
            for src in files:
                srcp = Path(src); dest = folder / srcp.name; n = 1
                while dest.exists(): dest = folder / f"{srcp.stem}_{n}{srcp.suffix}"; n += 1
                shutil.copy2(srcp, dest)
                con.execute(f"INSERT INTO {self.ATT_TABLE}({self.ATT_FK},title,stored_path,added_at) VALUES(?,?,?,?)", (self.current_id, srcp.name, str(dest), datetime.now().isoformat(timespec="minutes")))
        notify(self, "ok", "ثبت فایل", "فایل‌های انتخاب‌شده به پرونده پیوست شدند.")

    def view_attachments(self):
        if not self.current_id: self.need_selection(); return
        with connect() as con: docs = con.execute(f"SELECT * FROM {self.ATT_TABLE} WHERE {self.ATT_FK}=? ORDER BY id DESC", (self.current_id,)).fetchall()
        if not docs: notify(self, "info", "فایل‌های پرونده", "برای این پرونده رزومه یا فایلی ثبت نشده است."); return
        dlg = QDialog(self); dlg.setWindowTitle("رزومه و سوابق پرونده"); dlg.setLayoutDirection(Qt.RightToLeft); dlg.resize(540, 340)
        lay = QVBoxLayout(dlg); lay.setContentsMargins(26, 22, 26, 22); lay.setSpacing(10)
        t = QLabel("فایل‌های پیوست‌شده به پرونده"); t.setObjectName("dlgTitle"); lay.addWidget(t)
        for doc in docs:
            b = AnimButton(doc["title"], "secondary"); b.clicked.connect(lambda checked=False, p=doc["stored_path"]: open_path(self, p)); lay.addWidget(b)
        lay.addStretch(1)
        dlg.showEvent = lambda e, d=dlg: (QDialog.showEvent(d, e), fade_window(d, 180))
        dlg.exec()

    def backup(self):
        dest = QFileDialog.getExistingDirectory(self, "محل ذخیره نسخه پشتیبان")
        if not dest: return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = Path(dest) / f"Backup_BankMorabian_{stamp}"
        shutil.copytree(ROOT, target)
        notify(self, "ok", "پشتیبان‌گیری", f"نسخه پشتیبان با موفقیت ایجاد شد:\n{target}")

    def change_password(self):
        if ChangePasswordDialog(self).exec() == QDialog.Accepted:
            notify(self, "ok", "تغییر رمز عبور", "رمز عبور جدید ثبت شد.")

    def write_csv(self, default_name, headers, rows):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره فهرست", default_name, "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f); writer.writerow(headers)
            for r in rows: writer.writerow(list(r))
        notify(self, "ok", "خروجی", "فهرست با موفقیت ذخیره شد.")


def ltr(text):
    """تاریخ و عدد را داخل متن راست‌چین به همان ترتیب درست نشان می‌دهد (فقط برای نمایش)."""
    return ("‪" + text + "‬") if text else ""


class CoachSection(ListSection):
    TITLE = "اساتید و مربیان"
    HEADERS = ["کد پرونده", "نام", "نام خانوادگی", "تخصص", "شماره تماس", "تحصیلات", "وضعیت", "تاریخ ثبت"]
    STATUS_COL = 6; ALL_STATUSES = STATUSES; SHRINK_COLS = (0, 7)
    SEARCH_HINT = "جست‌وجو: نام، نام خانوادگی، تخصص، شماره تماس یا کد پرونده"
    ADD_LABEL = "＋ پرونده جدید"; COUNT_TEXT = "تعداد پرونده‌های نمایش‌داده‌شده:"
    SCOPE_TITLE = "دامنه این بخش"
    SCOPE_TEXT = ("این بخش برای شناسایی و ارزیابی اولیه اساتید و مربیان همه‌ی رشته‌ها (موسیقی، مهدکودک، خوشنویسی و ...) طراحی شده است. "
                  "فقط اطلاعات حرفه‌ای، تخصص‌ها، تحصیلات، سوابق و رزومه دریافت می‌شود. هیچ فیلد یا بخشی برای کد ملی و مدارک هویتی وجود ندارد. "
                  "مدارک هویتی در صورت انعقاد قرارداد، توسط واحد حقوقی دریافت خواهد شد.")
    CSV_BUTTON = "خروجی اکسل‌خوان (CSV) از فهرست اساتید و مربیان"
    TABLE = "coaches"; ATT_TABLE = "attachments"; ATT_FK = "coach_id"; ATT_DIR = "Resumes"
    DELETE_ASK = "پرونده استاد / مربی و پیوند فایل‌های رزومه آن حذف شود؟"

    def fetch(self, q, status):
        sql = "SELECT * FROM coaches WHERE (first_name LIKE ? OR last_name LIKE ? OR specialty LIKE ? OR phone LIKE ? OR file_code LIKE ?)"
        args = [f"%{q}%"] * 5
        if status != "همه وضعیت‌ها": sql += " AND status=?"; args.append(status)
        sql += " ORDER BY id DESC"
        with connect() as con: return con.execute(sql, args).fetchall()

    def cells(self, r):
        return [r["file_code"], r["first_name"], r["last_name"], r["specialty"], r["phone"], r["education"], r["status"], ltr(jdatetime_str(r["created_at"] or "", digits=False))]

    def open_dialog(self, row): return CoachDialog(self, row)

    def insert(self, v):
        with connect() as con:
            cur = con.execute("""INSERT INTO coaches(first_name,last_name,phone,specialty,education,experience,availability,status,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""", v + [datetime.now().strftime("%Y-%m-%d %H:%M")])
            con.execute("UPDATE coaches SET file_code=? WHERE id=?", (f"ART-{cur.lastrowid:05d}", cur.lastrowid))

    def update(self, id_, v):
        with connect() as con:
            con.execute("""UPDATE coaches SET first_name=?,last_name=?,phone=?,specialty=?,education=?,experience=?,availability=?,status=?,notes=? WHERE id=?""", v + [id_])

    def can_delete(self, id_):
        with connect() as con:
            n = con.execute("SELECT COUNT(*) FROM students WHERE coach_id=?", (id_,)).fetchone()[0]
        if n:
            notify(self, "warn", "حذف ممکن نیست",
                   f"این مربی {fa(n)} ثبت‌نام‌شده دارد. ابتدا مربی آن‌ها را تغییر دهید یا پرونده‌شان را حذف کنید، سپس دوباره تلاش کنید.")
            return False
        return True

    def export_csv(self):
        with connect() as con:
            rows = con.execute("SELECT file_code,first_name,last_name,phone,specialty,education,experience,availability,status,notes,created_at FROM coaches ORDER BY id").fetchall()
        rows = [list(r) for r in rows]
        for r in rows: r[10] = jdatetime_str(r[10] or "", digits=False)
        self.write_csv("فهرست_اساتید_و_مربیان.csv", ["کد پرونده", "نام", "نام خانوادگی", "تلفن", "تخصص", "تحصیلات", "سوابق", "زمان همکاری", "وضعیت", "یادداشت", "تاریخ ثبت"], rows)


class StudentSection(ListSection):
    TITLE = "ثبت‌نام‌شدگان"
    HEADERS = ["کد پرونده", "نام", "نام خانوادگی", "شماره تماس", "تاریخ تولد", "رشته", "مربی", "تاریخ ثبت‌نام", "وضعیت"]
    STATUS_COL = 8; ALL_STATUSES = STUDENT_STATUSES; SHRINK_COLS = (0, 4, 7)
    SEARCH_HINT = "جست‌وجو: نام، نام خانوادگی، رشته، مربی، شماره تماس یا کد پرونده"
    ADD_LABEL = "＋ ثبت‌نام جدید"; COUNT_TEXT = "تعداد ثبت‌نام‌شدگان نمایش‌داده‌شده:"
    SCOPE_TITLE = "دامنه این بخش"
    SCOPE_TEXT = ("در این بخش اطلاعات ثبت‌نام‌شدگان کلاس‌ها نگهداری می‌شود: مشخصات تماس، تاریخ تولد، رشته، مربی، تاریخ ثبت‌نام و وضعیت آموزش "
                  "(در حال آموزش، اتمام دوره یا انصراف همراه با دلیل). هیچ فیلدی برای کد ملی و مدارک هویتی وجود ندارد.")
    CSV_BUTTON = "خروجی اکسل‌خوان (CSV) از فهرست ثبت‌نام‌شدگان"
    TABLE = "students"; ATT_TABLE = "student_attachments"; ATT_FK = "student_id"; ATT_DIR = "StudentFiles"
    DELETE_ASK = "پرونده ثبت‌نام و پیوند فایل‌های آن حذف شود؟"
    NO_SELECTION = "برای افزودن سوابق یا ارسال پیامک، ابتدا یک پرونده را انتخاب کنید."
    ATT_ADD_LABEL = "افزودن سوابق"; ATT_DIALOG_TITLE = "انتخاب سوابق"

    def fetch(self, q, status):
        sql = ("SELECT s.*, c.first_name AS c_first, c.last_name AS c_last FROM students s LEFT JOIN coaches c ON c.id=s.coach_id "
               "WHERE (s.first_name LIKE ? OR s.last_name LIKE ? OR s.phone LIKE ? OR s.field LIKE ? OR s.file_code LIKE ? OR c.first_name LIKE ? OR c.last_name LIKE ?)")
        args = [f"%{q}%"] * 7
        if status != "همه وضعیت‌ها": sql += " AND s.status=?"; args.append(status)
        sql += " ORDER BY s.id DESC"
        with connect() as con: return con.execute(sql, args).fetchall()

    def cells(self, r):
        coach = f'{r["c_first"] or ""} {r["c_last"] or ""}'.strip()
        birth = ltr(jdate_str(r["birth_date"], digits=False)) if r["birth_date"] else (r["birth_year"] or "")
        return [r["file_code"], r["first_name"], r["last_name"], r["phone"], birth, r["field"], coach, ltr(jdate_str(r["registered_at"] or "", digits=False)), r["status"]]

    def status_tip(self, r):
        return f'دلیل انصراف: {r["drop_reason"]}' if r["status"] == "انصراف" and r["drop_reason"] else ""

    def open_dialog(self, row): return StudentDialog(self, row)

    def insert(self, v):
        with connect() as con:
            cur = con.execute("""INSERT INTO students(first_name,last_name,phone,birth_date,field,coach_id,registered_at,status,drop_reason,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""", v + [datetime.now().strftime("%Y-%m-%d %H:%M")])
            con.execute("UPDATE students SET file_code=? WHERE id=?", (f"STU-{cur.lastrowid:05d}", cur.lastrowid))

    def update(self, id_, v):
        with connect() as con:
            con.execute("""UPDATE students SET first_name=?,last_name=?,phone=?,birth_date=?,field=?,coach_id=?,registered_at=?,status=?,drop_reason=?,notes=?,
                birth_year=CASE WHEN ?<>'' THEN '' ELSE birth_year END WHERE id=?""", v + [v[3], id_])

    def export_csv(self):
        with connect() as con:
            rows = con.execute("""SELECT s.file_code,s.first_name,s.last_name,s.phone,COALESCE(NULLIF(s.birth_date,''), s.birth_year),s.field,
                TRIM(COALESCE(c.first_name,'')||' '||COALESCE(c.last_name,'')),s.registered_at,s.status,s.drop_reason,s.notes,s.created_at
                FROM students s LEFT JOIN coaches c ON c.id=s.coach_id ORDER BY s.id""").fetchall()
        rows = [list(r) for r in rows]
        for r in rows:
            if r[4] and len(str(r[4])) == 10 and "-" in str(r[4]): r[4] = jdate_str(r[4], digits=False)
            r[7] = jdate_str(r[7] or "", digits=False); r[11] = jdatetime_str(r[11] or "", digits=False)
        self.write_csv("فهرست_ثبت‌نام‌شدگان.csv", ["کد پرونده", "نام", "نام خانوادگی", "تلفن", "تاریخ تولد", "رشته", "مربی", "تاریخ ثبت‌نام", "وضعیت", "دلیل انصراف", "یادداشت", "تاریخ ایجاد"], rows)

    # --- پیامک ---
    def extra_filebar_widgets(self):
        self.sms_btn = AnimButton("ارسال پیامک", "secondary")
        self.sms_btn.clicked.connect(self.sms_button_clicked)
        return [self.sms_btn]

    def build_sms_menu(self):
        menu = QMenu(self); menu.setLayoutDirection(Qt.RightToLeft)
        menu.addSection("ارسال پیامک")
        for kind, label in SMS_KINDS:
            act = menu.addAction(label); act.triggered.connect(lambda checked=False, k=kind: self.open_sms(k))
        return menu

    def open_sms(self, kind):
        if not self.current_id: self.need_selection(); return
        SmsDialog(self, self.get_row(self.current_id), kind).exec()

    def sms_button_clicked(self):
        if not self.current_id: self.need_selection(); return
        menu = self.build_sms_menu()
        menu.exec(self.sms_btn.mapToGlobal(QPoint(0, -menu.sizeHint().height() - 6)))

    def context_menu(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid(): return
        self.table.setCurrentCell(idx.row(), 0)
        self.build_sms_menu().exec(self.table.viewport().mapToGlobal(pos))

    def birthday_rows(self, today=None):
        with connect() as con:
            rows = con.execute("SELECT * FROM students WHERE birth_date IS NOT NULL AND birth_date<>'' ORDER BY last_name, first_name").fetchall()
        return [r for r in rows if birthday_today(r["birth_date"], today)]


class HomePage(QWidget):
    open_coaches = Signal()
    open_students = Signal()

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(2)
        t = QLabel("بخش مورد نظر را انتخاب کنید"); t.setObjectName("homeTitle"); t.setAlignment(Qt.AlignCenter)
        root.addWidget(t)
        root.addSpacing(18)
        row = QHBoxLayout(); row.setSpacing(30); row.addStretch(1)
        c1 = ChoiceCard("اساتید و مربیان", "#176b75")
        c2 = ChoiceCard("ثبت‌نام‌شدگان", "#2f6bb0")
        c1.clicked.connect(self.open_coaches.emit); c2.clicked.connect(self.open_students.emit)
        row.addWidget(c1, 1); row.addWidget(c2, 1); row.addStretch(1)
        root.addLayout(row)
        root.addStretch(3)


class MainWindow(QMainWindow):
    def __init__(self, show_birthdays=False):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1240, 820)
        self.setMinimumSize(1000, 680)
        from logos_data import LOGO_STAR, LOGO_EMBLEM
        central = QWidget(); central.setLayoutDirection(Qt.RightToLeft); self.setCentralWidget(central)
        root = QVBoxLayout(central); root.setContentsMargins(24, 20, 24, 18); root.setSpacing(14)

        banner = QFrame(); banner.setObjectName("banner")
        outer = QVBoxLayout(banner); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        body = QHBoxLayout(); body.setContentsMargins(22, 14, 22, 12); body.setSpacing(18)
        body.addWidget(LogoLabel(LOGO_STAR, 76))          # سمت راست: نماد سازمان فرهنگی
        mid = QVBoxLayout(); mid.setSpacing(4)
        header = QLabel(APP_NAME); header.setObjectName("header"); header.setAlignment(Qt.AlignCenter)
        mid.addWidget(header)
        subtitle = QLabel("سامانه شناسایی، ارزیابی و ساماندهی مربیان و فعالان فرهنگی و هنری سازمان فرهنگی شهرداری فردیس")
        subtitle.setAlignment(Qt.AlignCenter); subtitle.setObjectName("subtitle"); mid.addWidget(subtitle)
        body.addLayout(mid, 1)
        body.addWidget(LogoLabel(LOGO_EMBLEM, 76))        # سمت چپ: نشان شهرداری
        outer.addLayout(body)
        bar = QFrame(); bar.setObjectName("bannerBar"); bar.setFixedHeight(6); outer.addWidget(bar)
        root.addWidget(banner)

        self.stack = QStackedWidget(); root.addWidget(self.stack, 1)
        self.home = HomePage(); self.coaches = CoachSection(); self.students = StudentSection()
        for w in (self.home, self.coaches, self.students): self.stack.addWidget(w)
        self.home.open_coaches.connect(lambda: self.go(self.coaches))
        self.home.open_students.connect(lambda: self.go(self.students))
        self.coaches.back_requested.connect(lambda: self.go(self.home))
        self.students.back_requested.connect(lambda: self.go(self.home))
        if show_birthdays: QTimer.singleShot(700, self.check_birthdays)

    def check_birthdays(self):
        rows = self.students.birthday_rows()
        if rows: BirthdayDialog(self, rows).exec()

    def go(self, page):
        if hasattr(page, "reload"): page.reload()
        self.stack.setCurrentWidget(page)
        fade_in(page, 240, 0.1)

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_shown_once", False):
            self._shown_once = True; fade_window(self, 260)


def main():
    init_db()
    app = QApplication(sys.argv); app.setLayoutDirection(Qt.RightToLeft)
    apply_theme(app)
    login = LoginDialog(first_run=not has_password())
    if login.exec() != QDialog.Accepted:
        sys.exit(0)
    window = MainWindow(show_birthdays=True); window.show(); sys.exit(app.exec())

if __name__ == "__main__": main()
