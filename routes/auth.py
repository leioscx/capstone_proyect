"""
Rutas de autenticación: login, logout, carga de usuario.
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash

from models.database import get_connection, get_user_by_username

auth_bp = Blueprint('auth', __name__)


class User:
    """Wrapper de usuario para Flask-Login."""

    def __init__(self, row):
        self.id = row['id']
        self.username = row['username']
        self.password_hash = row['password_hash']
        self.rol = row['rol']
        self.estudiante_id = row['estudiante_id']

    @property
    def is_authenticated(self):
        return True

    @property
    def is_active(self):
        return True

    @property
    def is_anonymous(self):
        return False

    def get_id(self):
        return str(self.id)


def load_user_by_id(user_id):
    """Callback para Flask-Login user_loader."""
    from flask import current_app
    db = get_connection(current_app.config.get('DATABASE_PATH'))
    try:
        from models.database import get_user_by_id
        row = get_user_by_id(db, int(user_id))
        if row:
            return User(row)
        return None
    finally:
        db.close()


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return _redirect_by_role(current_user.rol)

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        from flask import current_app
        db = get_connection(current_app.config.get('DATABASE_PATH'))
        try:
            row = get_user_by_username(db, username)
        finally:
            db.close()

        if row and check_password_hash(row['password_hash'], password):
            user = User(row)
            login_user(user)
            flash('Inicio de sesión exitoso.', 'success')
            return _redirect_by_role(user.rol)
        else:
            flash('Usuario o contraseña incorrectos.', 'danger')

    return render_template('login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Sesión cerrada correctamente.', 'info')
    return redirect(url_for('auth.login'))


def _redirect_by_role(rol: str):
    if rol == 'docente':
        return redirect(url_for('docente.dashboard'))
    return redirect(url_for('estudiante.inicio'))
