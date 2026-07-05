from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, field_validator

from src.url.domain.utils import MIN_TTL_HOURS, MAX_TTL_HOURS


class CreateShortUrlRequest(BaseModel):
    """DTO de entrada para el endpoint POST /api/v1/shorten.

    La URL se valida con AnyHttpUrl de Pydantic v2 (formato http/https).
    ttl_hours es opcional; si no se provee, el servicio usará 720h (30 días).
    """

    long_url: AnyHttpUrl
    ttl_hours: int | None = None

    @field_validator("ttl_hours")
    @classmethod
    def check_ttl_range(cls, v: int | None) -> int | None:
        if v is not None and (v < MIN_TTL_HOURS or v > MAX_TTL_HOURS):
            raise ValueError(
                f"ttl_hours debe estar entre {MIN_TTL_HOURS} y "
                f"{MAX_TTL_HOURS} horas"
            )
        return v


class CreateShortUrlResponse(BaseModel):
    """DTO de salida del endpoint POST /api/v1/shorten.

    Se construye desde la entidad Url persistida.
    """

    short_code: str
    long_url: str
    created_at: datetime
    expires_at: datetime

    model_config = {"from_attributes": True}


class ShortUrlStatsResponse(BaseModel):
    """DTO de respuesta para GET /api/v1/shorten/{short_code}.

    Incluye el contador de clicks en vivo (desde Redis).
    """

    short_code: str
    long_url: str
    click_count: int
    created_at: datetime
    expires_at: datetime

    model_config = {"from_attributes": True}
