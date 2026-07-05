from datetime import datetime, timedelta, timezone
from nanoid import generate

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
CODE_LENGTH = 7
DEFAULT_TTL_HOURS = 720  # 30 días
MIN_TTL_HOURS = 1
MAX_TTL_HOURS = 720  # 30 días


def generate_short_code() -> str:
    """Genera un short code alfanumérico de 7 caracteres usando nanoid."""
    return generate(ALPHABET, CODE_LENGTH)


def validate_long_url(url: str) -> bool:
    """Valida que la URL tenga un formato HTTP/HTTPS válido.

    Usa Pydantic AnyHttpUrl como referencia de formato.
    Es una capa extra de defensa sobre la validación del DTO.
    """
    try:
        from pydantic import AnyHttpUrl

        AnyHttpUrl(url)
        return True
    except Exception:
        return False


def calculate_expires_at(ttl_hours: int | None) -> datetime:
    """Calcula la fecha de expiración basada en el TTL en horas.

    Args:
        ttl_hours: Horas de vida del short URL.
                   None → 720h (30 días, default).
                   Rango válido: 1 - 720.

    Returns:
        datetime con timezone UTC de la expiración.

    Raises:
        ValueError: si ttl_hours está fuera de rango.
    """
    if ttl_hours is None:
        ttl_hours = DEFAULT_TTL_HOURS

    if ttl_hours < MIN_TTL_HOURS:
        raise ValueError(
            f"El TTL mínimo es {MIN_TTL_HOURS} hora(s), "
            f"recibido: {ttl_hours}"
        )
    if ttl_hours > MAX_TTL_HOURS:
        raise ValueError(
            f"El TTL máximo es {MAX_TTL_HOURS} horas (30 días), "
            f"recibido: {ttl_hours}"
        )

    return datetime.now(timezone.utc) + timedelta(hours=ttl_hours)


def is_expired(expires_at: datetime) -> bool:
    """Indica si una fecha de expiración ya pasó.

    Args:
        expires_at: datetime con timezone UTC.

    Returns:
        True si expires_at < now (UTC).
    """
    return expires_at < datetime.now(timezone.utc)
