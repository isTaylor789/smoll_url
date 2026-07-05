from src.url.url_controller import router as url_router
from src.url.url_controller import redirect_router


def register_routers(app):
    app.include_router(url_router)
    app.include_router(redirect_router)
