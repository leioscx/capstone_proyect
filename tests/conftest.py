"""
Fixtures compartidas para las pruebas.
"""

import os
import sys
import tempfile
import pytest

# Asegurar que el directorio raíz del proyecto está en sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app import create_app
from models.database import init_db, get_connection, create_user, create_estudiante, set_desempeno
from werkzeug.security import generate_password_hash


@pytest.fixture
def app(tmp_path):
    """Crea una instancia de la aplicación con BD temporal."""
    db_path = str(tmp_path / 'test.db')
    model_path = str(tmp_path / 'test_model.joblib')

    app = create_app({
        'TESTING': True,
        'DATABASE_PATH': db_path,
        'MODEL_PATH': model_path,
        'WTF_CSRF_ENABLED': False,  # Desactivar CSRF en tests
        'SECRET_KEY': 'test-secret-key',
    })
    yield app


@pytest.fixture
def client(app):
    """Cliente de pruebas Flask."""
    return app.test_client()


@pytest.fixture
def db(app):
    """Conexión a la base de datos de pruebas."""
    conn = get_connection(app.config['DATABASE_PATH'])
    yield conn
    conn.close()


@pytest.fixture
def seeded_db(app, db):
    """BD con datos semilla mínimos para pruebas."""
    # Docente
    create_user(db, 'docente_test', generate_password_hash('pass123'), 'docente')

    # Estudiantes
    est_id = create_estudiante(db, 'EST-T01', '6', 'A', 'moderado', '')
    create_user(db, 'EST-T01', generate_password_hash('pass123'), 'estudiante', est_id)

    est_id2 = create_estudiante(db, 'EST-T02', '6', 'A', 'lento', 'Necesita apoyo')
    create_user(db, 'EST-T02', generate_password_hash('pass123'), 'estudiante', est_id2)

    # Desempeño
    set_desempeno(db, est_id, 'Matemática', 'B')
    set_desempeno(db, est_id, 'Comunicación', 'A')
    set_desempeno(db, est_id, 'Ciencia y Tecnología', 'C')
    set_desempeno(db, est_id2, 'Matemática', 'C')
    set_desempeno(db, est_id2, 'Comunicación', 'B')

    return {
        'est_id': est_id,
        'est_id2': est_id2,
        'db_path': app.config['DATABASE_PATH'],
        'model_path': app.config['MODEL_PATH'],
    }
