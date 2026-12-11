
from flask import Blueprint, request, redirect, url_for, flash, render_template
from flask_login import login_user, logout_user, current_user
from werkzeug.security import check_password_hash

from modules.models import User

auth = Blueprint("auth", __name__)


@auth.route("/login", methods=["GET", "POST"])
def proses_login():

    if current_user.is_authenticated:

        if current_user.role == "admin":
            return redirect(url_for("admin_dashboard"))

        elif current_user.role == "guru":
            return redirect(url_for("guru_dashboard"))

    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        flash("Username dan password wajib diisi!", "error")
        return redirect(url_for("auth.proses_login"))

    user = User.query.filter_by(
        username=username
    ).first()

    if user and check_password_hash(user.password, password):

        # Periksa status akun sebelum login
        if not user.aktif:
            flash(
                "Akun Anda sudah dinonaktifkan oleh Admin!",
                "error"
            )
            return redirect(url_for("auth.proses_login"))

        login_user(user)

        flash("Login berhasil!", "success")

        if user.role == "admin":
            return redirect(url_for("admin_dashboard"))

        elif user.role == "guru":
            return redirect(url_for("guru_dashboard"))

        logout_user()

        flash("Role akun tidak dikenali!", "error")
        return redirect(url_for("auth.proses_login"))

    flash("Username atau password salah!", "error")

    return redirect(url_for("auth.proses_login"))


@auth.route("/logout", methods=["GET", "POST"])
def logout():

    logout_user()

    flash("Anda berhasil logout!", "success")

    return redirect(url_for("auth.proses_login"))
