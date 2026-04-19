from datetime import datetime
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-in-production"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///garage.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class MonthlyCharge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    month_label = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Debt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    charge_id = db.Column(db.Integer, db.ForeignKey("monthly_charge.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="unpaid")
    paid_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", backref="debts")
    charge = db.relationship("MonthlyCharge", backref="debts")


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship("User", backref="notifications")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Bu alana sadece admin erişebilir.", "danger")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)

    return wrapped


def create_notification(user_id: int, title: str, message: str):
    notif = Notification(user_id=user_id, title=title, message=message)
    db.session.add(notif)


@app.context_processor
def inject_globals():
    unread_count = 0
    if session.get("user_id"):
        unread_count = Notification.query.filter_by(user_id=session["user_id"], is_read=False).count()
    return {
        "current_user_id": session.get("user_id"),
        "current_username": session.get("username"),
        "current_role": session.get("role"),
        "unread_count": unread_count,
    }


@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = User.query.filter_by(username=username, is_active=True).first()

        if user and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            session["username"] = user.username
            session["role"] = user.role
            flash("Hoş geldiniz.", "success")
            return redirect(url_for("dashboard"))

        flash("Kullanıcı adı veya şifre hatalı.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("Çıkış yapıldı.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    if session["role"] == "admin":
        users_count = User.query.filter_by(role="user", is_active=True).count()
        unpaid_count = Debt.query.filter_by(status="unpaid").count()
        total_unpaid = db.session.query(db.func.sum(Debt.amount)).filter_by(status="unpaid").scalar() or 0
        latest_charges = MonthlyCharge.query.order_by(MonthlyCharge.created_at.desc()).limit(8).all()
        return render_template(
            "admin_dashboard.html",
            users_count=users_count,
            unpaid_count=unpaid_count,
            total_unpaid=total_unpaid,
            latest_charges=latest_charges,
        )

    debts = (
        Debt.query.filter_by(user_id=session["user_id"])
        .order_by(Debt.status.asc(), Debt.id.desc())
        .all()
    )
    total_unpaid = sum(debt.amount for debt in debts if debt.status == "unpaid")
    return render_template("user_dashboard.html", debts=debts, total_unpaid=total_unpaid)


@app.route("/admin/users", methods=["GET", "POST"])
@login_required
@admin_required
def manage_users():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        full_name = request.form["full_name"].strip()
        password = request.form["password"]
        role = request.form.get("role", "user")

        if User.query.filter_by(username=username).first():
            flash("Bu kullanıcı adı zaten kullanılıyor.", "warning")
            return redirect(url_for("manage_users"))

        new_user = User(
            username=username,
            full_name=full_name,
            password_hash=generate_password_hash(password),
            role=role,
        )
        db.session.add(new_user)
        db.session.commit()
        flash("Kullanıcı oluşturuldu.", "success")

    users = User.query.order_by(User.created_at.desc()).all()
    return render_template("users.html", users=users)


@app.route("/admin/charges", methods=["GET", "POST"])
@login_required
@admin_required
def manage_charges():
    if request.method == "POST":
        month_label = request.form["month_label"].strip()
        amount = float(request.form["amount"])
        description = request.form["description"].strip()

        charge = MonthlyCharge(
            month_label=month_label,
            amount=amount,
            description=description,
            created_by=session["user_id"],
        )
        db.session.add(charge)
        db.session.flush()

        users = User.query.filter_by(role="user", is_active=True).all()
        for user in users:
            debt = Debt(user_id=user.id, charge_id=charge.id, amount=amount, status="unpaid")
            db.session.add(debt)
            create_notification(
                user.id,
                f"Yeni borç eklendi: {month_label}",
                f"{month_label} dönemi için {amount:.2f} TL borç eklendi.",
            )

        db.session.commit()
        flash(f"{month_label} borcu {len(users)} kullanıcıya yansıtıldı.", "success")

    charges = MonthlyCharge.query.order_by(MonthlyCharge.created_at.desc()).all()
    return render_template("charges.html", charges=charges)


@app.route("/admin/debts", methods=["GET", "POST"])
@login_required
@admin_required
def manage_debts():
    if request.method == "POST":
        debt_id = int(request.form["debt_id"])
        action = request.form["action"]
        debt = Debt.query.get_or_404(debt_id)

        if action == "mark_paid":
            debt.status = "paid"
            debt.paid_at = datetime.utcnow()
            create_notification(
                debt.user_id,
                "Ödeme onaylandı",
                f"{debt.charge.month_label} dönemi borcunuz ödendi olarak işaretlendi.",
            )
        elif action == "mark_unpaid":
            debt.status = "unpaid"
            debt.paid_at = None
            create_notification(
                debt.user_id,
                "Borç durumu güncellendi",
                f"{debt.charge.month_label} dönemi borcunuz tekrar ödenmemiş olarak güncellendi.",
            )
        db.session.commit()
        flash("Borç durumu güncellendi.", "info")

    debts = Debt.query.order_by(Debt.status.asc(), Debt.id.desc()).all()
    return render_template("debts.html", debts=debts)


@app.route("/notifications")
@login_required
def notifications():
    notifications_list = (
        Notification.query.filter_by(user_id=session["user_id"]).order_by(Notification.created_at.desc()).all()
    )
    return render_template("notifications.html", notifications=notifications_list)


@app.route("/notifications/read/<int:notif_id>", methods=["POST"])
@login_required
def mark_notification_read(notif_id):
    notif = Notification.query.filter_by(id=notif_id, user_id=session["user_id"]).first_or_404()
    notif.is_read = True
    db.session.commit()
    return redirect(url_for("notifications"))


@app.cli.command("init-db")
def init_db_command():
    db.create_all()
    admin = User.query.filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            full_name="Sistem Yöneticisi",
            password_hash=generate_password_hash("admin123"),
            role="admin",
        )
        db.session.add(admin)
        db.session.commit()
    print("Veritabanı hazır. Varsayılan admin: admin / admin123")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
