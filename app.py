"""
Punto de entrada de la aplicación Flask.

Configura la app, registra blueprints, Flask-Login y protección CSRF.
"""

import os
from flask import Flask, redirect, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from config import Config
from models.database import init_db, set_default_db_path
from services.ml_model import set_model_path


def create_app(config_override: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    if config_override:
        app.config.update(config_override)

    # Configurar rutas de BD y modelo
    set_default_db_path(app.config['DATABASE_PATH'])
    set_model_path(app.config['MODEL_PATH'])

    # Inicializar BD (crea tablas si no existen)
    init_db(app.config['DATABASE_PATH'])

    # CSRF
    csrf = CSRFProtect(app)

    # Flask-Login
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Inicia sesión para continuar.'
    login_manager.login_message_category = 'info'

    from routes.auth import load_user_by_id
    login_manager.user_loader(load_user_by_id)

    # Registrar blueprints
    from routes.auth import auth_bp
    from routes.docente import docente_bp
    from routes.estudiante import estudiante_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(docente_bp)
    app.register_blueprint(estudiante_bp)

    # Ruta raíz → login
    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        return redirect(url_for('auth.login'))

    return app


# Para ejecución directa: python app.py
app = create_app()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
