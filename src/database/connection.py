"""Conexión a MariaDB, solo para regenerar la caché (scripts/export_*.py y src/pipeline/export_cache.py).

La API no usa este módulo: lee data/cache/atlas y data/results.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

# Cargar variables de entorno (las de la terminal tienen prioridad sobre .env)
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)


class ErrorConfiguracionBD(RuntimeError):
    """Una variable de conexión falta o no tiene un valor válido."""


def _variable(nombre: str, defecto: str) -> str:
    return str(os.getenv(nombre, defecto)).strip()


def get_engine():
    """Crea la conexión a MariaDB. Valida las variables antes de conectar."""
    password = os.getenv("DB_PASSWORD")
    if not password:
        raise ErrorConfiguracionBD("Falta la variable de entorno DB_PASSWORD (ver .env.example).")
    puerto = _variable("DB_PORT", "3306")
    if not puerto.isdigit() or not 0 < int(puerto) < 65536:
        raise ErrorConfiguracionBD(f"DB_PORT debe ser un número de puerto entre 1 y 65535 (valor actual: '{puerto}').")

    # URL.create escapa la contraseña: funciona aunque tenga caracteres como @, : o /
    url = URL.create(
        "mysql+pymysql",
        username=_variable("DB_USER", "ymoscoso"),
        password=password,
        host=_variable("DB_HOST", "127.0.0.1"),
        port=int(puerto),
        database=_variable("DB_NAME", "regulon_atlas"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_recycle=3600,      # Renueva conexiones cada hora
        pool_pre_ping=True,     # Verifica que la conexión esté viva
        echo=False,             # Cambiar a True para ver el SQL generado en consola
    )


def mensaje_error_bd(exc: BaseException) -> str | None:
    """Mensaje de una línea para un error de configuración o de conexión; None si es otro error.

    No incluye la contraseña: solo el código de MariaDB y las variables que hay que revisar.
    """
    if isinstance(exc, ErrorConfiguracionBD):
        return f"Error de configuración de la base: {exc}"
    if not isinstance(exc, OperationalError):
        return None
    codigo = exc.orig.args[0] if getattr(exc, "orig", None) is not None and exc.orig.args else None
    destino = f"{_variable('DB_HOST', '127.0.0.1')}:{_variable('DB_PORT', '3306')}"
    causas = {
        1045: "acceso denegado. Revisa DB_USER y DB_PASSWORD.",
        1044: "el usuario no tiene permiso sobre la base. Revisa DB_USER y DB_NAME.",
        1049: f"la base '{_variable('DB_NAME', 'regulon_atlas')}' no existe. Revisa DB_NAME.",
        2003: f"no se pudo conectar a {destino}. Revisa DB_HOST y DB_PORT, y que MariaDB esté encendido.",
        2005: f"no se encontró el servidor '{_variable('DB_HOST', '127.0.0.1')}'. Revisa DB_HOST.",
    }
    causa = causas.get(codigo, "no se pudo completar la consulta. Revisa la conexión y las variables DB_*.")
    return f"Error de conexión con MariaDB{f' ({codigo})' if codigo else ''}: {causa}"


def instalar_mensajes_de_error() -> None:
    """Muestra los errores de configuración y de conexión en una línea, sin traza de Python.

    Los demás errores conservan la traza completa (son fallas del programa, no de la configuración).
    """
    anterior = sys.excepthook

    def gancho(tipo, exc, tb):
        mensaje = mensaje_error_bd(exc)
        if mensaje is None:
            anterior(tipo, exc, tb)
        else:
            print(mensaje, file=sys.stderr)

    sys.excepthook = gancho
