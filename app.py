import re
import sqlite3
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "secret-key"

DB_PATH = "database.db"

ADMIN_LOGIN = "adminka"
ADMIN_PASSWORD = "cleanservic"

SERVICES = [
    "Общий клининг",
    "Генеральная уборка",
    "Послестроительная уборка",
    "Химчистка ковров и мебели",
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            fio TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            fio TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            address TEXT NOT NULL,
            service TEXT NOT NULL,
            other_service INTEGER NOT NULL DEFAULT 0,
            other_service_text TEXT,
            desired_dt TEXT NOT NULL,
            payment_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'новая заявка',
            cancel_reason TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


def is_logged_in():
    return bool(session.get("user_id"))


def is_admin():
    return bool(session.get("is_admin"))


def validate_login(login: str):
    if not login or len(login.strip()) < 3:
        return "Логин слишком короткий"
    return None


def validate_password(pw: str):
    if not pw or len(pw) < 8:
        return "Пароль должен быть не меньше 8 символов"
    return None


def validate_fio(fio: str):
    if not fio or not re.fullmatch(r"[А-Яа-яЁё\s]+", fio.strip()):
        return "ФИО: только кириллица и пробелы"
    return None


def validate_phone(phone: str):
    if not phone or not re.fullmatch(r"\+7\(\d{3}\)-\d{3}-\d{2}-\d{2}", phone.strip()):
        return "Телефон в формате +7(XXX)-XXX-XX-XX"
    return None


def validate_email(email: str):
    if not email:
        return "Email обязателен"
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        return "Некорректный email"
    return None


def validate_payment(pt: str):
    if pt not in ("наличные", "банковская карта"):
        return "Выберите тип оплаты"
    return None


def validate_service(service: str, other_checked: bool, other_text: str):
    if other_checked:
        if not other_text or len(other_text.strip()) < 3:
            return "Опишите, какая именно нужна услуга (минимум 3 символа)"
        return None

    if service not in SERVICES:
        return "Выберите услугу из списка или отметьте «Иная услуга»"
    return None


def validate_datetime_string(dt: str):
    if not dt:
        return "Дата и время обязательны"
    try:
        datetime.fromisoformat(dt)
        return None
    except Exception:
        return "Некорректная дата/время"


@app.before_request
def _ensure_db():
    init_db()


@app.route("/")
def index():
    if is_admin():
        return redirect(url_for("admin_panel"))
    if is_logged_in():
        return redirect(url_for("requests_page"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    login = request.form.get("login", "").strip()
    password = request.form.get("password", "")
    fio = request.form.get("fio", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()

    errors = {}
    for field, msg in (
        ("login", validate_login(login)),
        ("password", validate_password(password)),
        ("fio", validate_fio(fio)),
        ("phone", validate_phone(phone)),
        ("email", validate_email(email)),
    ):
        if msg:
            errors[field] = msg

    if errors:
        return render_template("register.html", errors=errors, values=request.form)

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (login, password_hash, fio, phone, email, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                login,
                generate_password_hash(password),
                fio,
                phone,
                email,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        errors["login"] = "Этот логин уже занят"
        conn.close()
        return render_template("register.html", errors=errors, values=request.form)

    conn.close()
    flash("Пользователь зарегистрирован. Теперь войдите.", "ok")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    login_ = request.form.get("login", "").strip()
    password = request.form.get("password", "")

    errors = {}
    if not login_:
        errors["login"] = "Введите логин"
    if not password:
        errors["password"] = "Введите пароль"

    if errors:
        return render_template("login.html", errors=errors, values=request.form)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE login = ?", (login_,))
    user = cur.fetchone()
    conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Неверный логин или пароль", "err")
        return render_template("login.html", values=request.form)

    session.clear()
    session["user_id"] = user["id"]
    session["user_login"] = user["login"]
    session["user_fio"] = user["fio"]
    flash("Вход выполнен", "ok")
    return redirect(url_for("requests_page"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/requests", methods=["GET", "POST"])
def requests_page():
    if not is_logged_in():
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()

    if request.method == "POST":
        fio = request.form.get("fio", session.get("user_fio", "")).strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()
        desired_dt = request.form.get("desired_dt", "").strip()
        payment_type = request.form.get("payment_type", "").strip()

        service = request.form.get("service", "").strip()
        other_service = request.form.get("other_service") == "on"
        other_service_text = request.form.get("other_service_text", "").strip()

        errors = {}
        for field, msg in (
            ("fio", validate_fio(fio)),
            ("phone", validate_phone(phone)),
            ("email", validate_email(email)),
            ("address", "Адрес обязателен" if not address else None),
            ("desired_dt", validate_datetime_string(desired_dt)),
            ("payment_type", validate_payment(payment_type)),
            ("service", validate_service(service, other_service, other_service_text)),
        ):
            if msg:
                errors[field] = msg

        if errors:
            cur.execute(
                "SELECT * FROM requests WHERE user_id = ? ORDER BY id DESC",
                (session["user_id"],),
            )
            items = cur.fetchall()
            conn.close()
            return render_template(
                "requests.html",
                items=items,
                services=SERVICES,
                errors=errors,
                values=request.form,
            )

        cur.execute(
            """
            INSERT INTO requests
            (user_id, fio, phone, email, address, service, other_service, other_service_text, desired_dt, payment_type, status, cancel_reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'новая заявка', NULL, ?)
            """,
            (
                session["user_id"],
                fio,
                phone,
                email,
                address,
                service if not other_service else "Иная услуга",
                1 if other_service else 0,
                other_service_text if other_service else None,
                desired_dt,
                payment_type,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        flash("Заявка создана", "ok")

    cur.execute(
        "SELECT * FROM requests WHERE user_id = ? ORDER BY id DESC",
        (session["user_id"],),
    )
    items = cur.fetchall()
    conn.close()

    return render_template(
        "requests.html",
        items=items,
        services=SERVICES,
        values={},
    )


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "GET":
        return render_template("admin_login.html")

    login_ = request.form.get("login", "").strip()
    password = request.form.get("password", "")

    if login_ != ADMIN_LOGIN or password != ADMIN_PASSWORD:
        flash("Неверный логин или пароль администратора", "err")
        return render_template("admin_login.html", values=request.form)

    session.clear()
    session["is_admin"] = True
    flash("Вход в админ-панель выполнен", "ok")
    return redirect(url_for("admin_panel"))


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
def admin_panel():
    if not is_admin():
        return redirect(url_for("admin_login"))

    status = request.args.get("status", "").strip()
    q = request.args.get("q", "").strip()
    page = request.args.get("page", "1").strip()

    try:
        page = int(page)
        if page < 1:
            page = 1
    except Exception:
        page = 1

    per_page = 10
    offset = (page - 1) * per_page

    where = []
    params = []

    if status:
        where.append("status = ?")
        params.append(status)

    if q:
        where.append("(fio LIKE ? OR phone LIKE ? OR email LIKE ? OR address LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like, like])

    where_sql = ""
    if where:
        where_sql = "WHERE " + " AND ".join(where)

    conn = get_db()
    cur = conn.cursor()

    cur.execute(f"SELECT COUNT(*) as cnt FROM requests {where_sql}", tuple(params))
    total = cur.fetchone()["cnt"]
    total_pages = (total + per_page - 1) // per_page

    cur.execute(
        f"""
        SELECT * FROM requests
        {where_sql}
        ORDER BY id DESC
        LIMIT ? OFFSET ?
        """,
        tuple(params + [per_page, offset]),
    )
    items = cur.fetchall()
    conn.close()

    statuses = ["новая заявка", "в работе", "выполнено", "отменено"]

    return render_template(
        "admin.html",
        items=items,
        statuses=statuses,
        selected_status=status,
        q=q,
        page=page,
        total_pages=total_pages,
    )


@app.route("/admin/update/<int:req_id>", methods=["POST"])
def admin_update(req_id):
    if not is_admin():
        return redirect(url_for("admin_login"))

    new_status = request.form.get("status", "").strip()
    cancel_reason = request.form.get("cancel_reason", "").strip()

    allowed = {"в работе", "выполнено", "отменено"}

    if new_status not in allowed:
        flash("Некорректный статус", "err")
        return redirect(url_for("admin_panel"))

    if new_status == "отменено" and not cancel_reason:
        flash("При отмене обязательно укажите причину", "err")
        return redirect(url_for("admin_panel"))

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT status FROM requests WHERE id = ?", (req_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("Заявка не найдена", "err")
        return redirect(url_for("admin_panel"))

    cur.execute(
        "UPDATE requests SET status = ?, cancel_reason = ? WHERE id = ?",
        (new_status, cancel_reason if new_status == "отменено" else None, req_id),
    )
    conn.commit()
    conn.close()

    flash("Статус обновлён", "ok")
    return redirect(url_for("admin_panel"))


if __name__ == "__main__":
    app.run(debug=True)
