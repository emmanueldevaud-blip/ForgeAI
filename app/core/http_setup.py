import os
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi import middleware as slowapi_middleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.routing import Match

from app.core.limiter import limiter
from app.services.photo.service import PhotoServiceError


# Les assets du frontend ne sont pas de l'API et ne doivent pas consommer le
# quota global (10 requêtes / 60 s par défaut). Les StaticFiles n'ont pas
# d'attribut ``endpoint`` : sans exemption explicite, _find_route_handler
# retombe sur spa_catchall et chaque JS/CSS chargé au démarrage compte dans le
# quota, ce qui renvoie des 429 et rend la page inutilisable.
_STATIC_RATE_LIMIT_PATHS = ("/", "/favicon.ico", "/manifest.webmanifest", "/sw.js")
_STATIC_RATE_LIMIT_PREFIXES = ("/js/", "/css/", "/images/", "/icons/", "/vendor/", "/music/")
# Le polling du statut de publication est un GET léger appelé en rafale (2 jobs
# x 10 tentatives espacées de 1,2 s). Avec le quota global 10/60 s, la 11e
# requête renvoyait 429 et l'UI concluait à tort « Publication impossible »
# alors que le job avait réussi. Seul ce GET est exempté : POST /publish et
# /auth restent limités.
_PUBLISH_POLL_RATE_LIMIT_PREFIX = "/community-manager/studio/publish-job/"

SPA_PREFIXES = (
    "api/",
    "auth/",
    "admin/",
    "docs",
    "redoc",
    "openapi",
    "health/",
    "css/",
    "js/",
    "images/",
    "modules/",
    "dashboard/",
    "notifications/",
    "files/",
    "community-manager/",
)

_original_find_route_handler = slowapi_middleware._find_route_handler


def _find_route_handler_compat(routes, scope):
    path = scope.get("path", "")
    if (
        path in _STATIC_RATE_LIMIT_PATHS
        or path.startswith(_STATIC_RATE_LIMIT_PREFIXES)
        or path.startswith(_PUBLISH_POLL_RATE_LIMIT_PREFIX)
    ):
        return None
    handler = _original_find_route_handler(routes, scope)
    if handler is not None:
        return handler
    for route in routes:
        effective_routes = getattr(route, "effective_route_contexts", None)
        if effective_routes is None:
            continue
        for context in effective_routes():
            match, _ = context.matches(scope)
            if match == Match.FULL and getattr(context, "endpoint", None):
                return context.endpoint
    return None


def configure_rate_limiting(app: FastAPI) -> None:
    slowapi_middleware._find_route_handler = _find_route_handler_compat
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    # Sans ce middleware, les default_limits du Limiter ne sont jamais évalués.
    app.add_middleware(SlowAPIMiddleware)


async def _photo_service_error_handler(request: Request, exc: PhotoServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


def configure_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PhotoServiceError, _photo_service_error_handler)


def _is_spa_navigation(request: Request, spa_index: str | None) -> bool:
    return (
        request.method == "GET"
        and bool(spa_index)
        and request.headers.get("accept", "").startswith("text/html")
        and not any(request.url.path.startswith(f"/{prefix}") for prefix in SPA_PREFIXES)
        and not request.url.path.startswith("/housing/public/")
        and not request.url.path.startswith("/sport/publications/meta/")
    )


def configure_spa(app: FastAPI, frontend_path: str, spa_index: str | None) -> None:
    @app.middleware("http")
    async def spa_fallback_middleware(request: Request, call_next):
        if _is_spa_navigation(request, spa_index):
            return FileResponse(spa_index)

        response = await call_next(request)
        if response.status_code in (401, 404, 422) and _is_spa_navigation(request, spa_index):
            return FileResponse(spa_index)
        return response

    os.makedirs(os.path.join(frontend_path, "images"), exist_ok=True)

    if os.path.exists(frontend_path):
        app.mount("/css", StaticFiles(directory=os.path.join(frontend_path, "css")), name="css")
        app.mount("/js", StaticFiles(directory=os.path.join(frontend_path, "js")), name="js")
        app.mount("/images", StaticFiles(directory=os.path.join(frontend_path, "images")), name="images")
        vendor_path = os.path.join(frontend_path, "vendor")
        icons_path = os.path.join(frontend_path, "icons")
        music_path = os.path.join(frontend_path, "music")
        if os.path.exists(vendor_path):
            app.mount("/vendor", StaticFiles(directory=vendor_path), name="vendor")
        if os.path.exists(icons_path):
            app.mount("/icons", StaticFiles(directory=icons_path), name="icons")
        if os.path.exists(music_path):
            app.mount("/music", StaticFiles(directory=music_path), name="music")

    @app.get("/")
    async def serve_index():
        if spa_index:
            return FileResponse(spa_index)
        return {"error": "Frontend not found"}

    @app.get("/manifest.webmanifest")
    async def serve_manifest():
        manifest_path = os.path.join(frontend_path, "manifest.webmanifest")
        if os.path.exists(manifest_path):
            return FileResponse(manifest_path, media_type="application/manifest+json")
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.get("/sw.js")
    async def serve_service_worker():
        # Service worker des notifications telephone : doit etre servi avec
        # un type MIME JavaScript (le catchall SPA renverrait index.html).
        sw_path = os.path.join(frontend_path, "sw.js")
        if os.path.exists(sw_path):
            return FileResponse(sw_path, media_type="application/javascript")
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.get("/files/{full_path:path}")
    async def reject_file_path(full_path: str):
        """Ne jamais laisser le fallback SPA traiter un chemin de fichiers arbitraire."""
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.get("/{full_path:path}")
    async def spa_catchall(full_path: str):
        if spa_index:
            return FileResponse(spa_index)
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
