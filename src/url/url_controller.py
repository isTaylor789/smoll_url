from fastapi import APIRouter, Path, status
from starlette.responses import RedirectResponse

from src.conf.container import container
from src.mappers.response_mappers import to_created_response
from src.url.usecases.url_dtos import CreateShortUrlRequest, ShortUrlStatsResponse

router = APIRouter(
    prefix="/api/v1",
    tags=["URL Shortener"],
)

redirect_router = APIRouter(tags=["Redirect"])


@router.post(
    "/shorten",
    status_code=status.HTTP_201_CREATED,
    summary="Crear un short URL",
    description=(
        "Recibe una URL larga y un TTL opcional (horas). "
        "Retorna un short code de 7 caracteres y la fecha de expiración."
    ),
)
async def create_short_url(request: CreateShortUrlRequest):
    """Crea un short URL a partir de una URL larga.

    El short code se genera con nanoid (7 caracteres, alfabeto de 62 chars).
    El TTL por defecto es 720 horas (30 días).
    """
    result = await container.url_service.create_short_url(request)

    return to_created_response(
        data=result,
        message="Short URL created successfully",
    )


@redirect_router.get(
    "/{short_code}",
    summary="Redirigir a la URL larga",
    description=(
        "Resuelve un short code de 7 caracteres, incrementa el contador "
        "de clicks y redirige con 302 Found a la URL original."
    ),
)
async def redirect_to_long_url(
    short_code: str = Path(..., pattern=r"^[0-9a-zA-Z]{7}$"),
):
    """Redirige un short code a su URL larga original.

    El short code debe tener exactamente 7 caracteres alfanuméricos.
    """
    long_url = await container.url_service.resolve(short_code)
    return RedirectResponse(url=long_url, status_code=302)


@router.get(
    "/shorten/{short_code}",
    summary="Obtener estadísticas de un short URL",
    description=(
        "Devuelve los datos del short URL incluyendo el click count en vivo "
        "desde Redis. Cache-aside con reconciliación de contadores."
    ),
    response_model=ShortUrlStatsResponse,
)
async def get_short_url_stats(
    short_code: str = Path(..., pattern=r"^[0-9a-zA-Z]{7}$"),
):
    """Obtiene estadísticas de un short URL por su short code."""
    return await container.url_service.get_stats(short_code)
