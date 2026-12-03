"""DEF-001: los errores de configuración y de conexión con MariaDB se muestran en una línea, sin traza de Python
y sin la contraseña. No se conecta a ninguna base real: se usa un puerto local cerrado."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from src.database import connection
from src.database.connection import ErrorConfiguracionBD, get_engine, mensaje_error_bd

RAIZ = Path(__file__).resolve().parents[1]
CLAVE = "clave_de_prueba_def001"


class _ErrorMariaDB(Exception):
    pass


def _operational(codigo):
    return OperationalError("SELECT 1", {}, _ErrorMariaDB(codigo, "mensaje original"))


@pytest.mark.parametrize("puerto", ["abc", "0", "70000", "-1", "33 06"])
def test_puerto_invalido_es_error_de_configuracion(monkeypatch, puerto):
    monkeypatch.setenv("DB_PASSWORD", CLAVE)
    monkeypatch.setenv("DB_PORT", puerto)
    with pytest.raises(ErrorConfiguracionBD, match="DB_PORT"):
        get_engine()


def test_falta_la_contrasena(monkeypatch):
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    with pytest.raises(ErrorConfiguracionBD, match="DB_PASSWORD"):
        get_engine()


def test_contrasena_con_caracteres_especiales_no_rompe_la_url(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "a@b:c/d")
    monkeypatch.setenv("DB_PORT", "3306")
    assert get_engine().url.password == "a@b:c/d"


@pytest.mark.parametrize("codigo, variables", [(1045, "DB_USER y DB_PASSWORD"), (2003, "DB_HOST y DB_PORT"),
                                               (1049, "DB_NAME"), (2005, "DB_HOST")])
def test_mensaje_de_conexion_indica_la_variable(codigo, variables):
    mensaje = mensaje_error_bd(_operational(codigo))
    assert mensaje.startswith(f"Error de conexión con MariaDB ({codigo})")
    assert variables in mensaje
    assert "\n" not in mensaje


def test_otros_errores_conservan_la_traza():
    assert mensaje_error_bd(ValueError("otro")) is None


def _exportar(cache, **variables):
    env = {**os.environ, "PYTHONPATH": str(RAIZ), "DB_PASSWORD": CLAVE, "DB_HOST": "127.0.0.1",
           "ATLAS_CACHE": str(cache), **variables}
    return subprocess.run([sys.executable, "scripts/export_atlas_cache.py"], cwd=RAIZ, env=env,
                          capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("variables, esperado", [({"DB_PORT": "abc"}, "DB_PORT"),
                                                ({"DB_PORT": "1"}, "DB_HOST y DB_PORT")])
def test_exportacion_falla_con_una_linea(tmp_path, variables, esperado):
    cache = tmp_path / "cache"
    r = _exportar(cache, **variables)
    salida = r.stdout + r.stderr
    assert r.returncode != 0
    assert "Traceback" not in salida
    assert CLAVE not in salida
    assert esperado in r.stderr
    # python-dotenv puede avisar de una línea mal escrita en .env; ese aviso no es parte del mensaje
    lineas = [l for l in r.stderr.strip().splitlines() if not l.startswith("python-dotenv")]
    assert len(lineas) == 1
    assert not cache.exists() or not any(cache.iterdir())  # sin caché parcial


def test_el_modulo_no_conecta_al_importarse():
    assert not hasattr(connection, "SessionLocal")
