"""
Portalcrane - Docker Registry Management Application
Main FastAPI application entry point.

Migration note: registry.py router and RegistryService have been removed.
All registry operations now route through the unified V2 provider layer via
external_registries.py (for browsing/tag management) and system.py (for
maintenance operations: GC, ghost repos, copy, ping).
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import DATA_DIR, STAGING_DIR, TRIVY_SERVER_LOCAL, app_settings
from .core.bootstrap import ensure_admin_credentials, ensure_secret_key
from .helpers import SafeFormatter, resolve_safe_path
from .routers import (
    about,
    auth,
    dashboard,
    folders,
    groups,
    network,
    oidc,
    personal_tokens,
    registries,
    registry_proxy,
    repositories,
    staging,
    system,
    transfer,
    trivy,
)
from .routers.folders import (
    ensure_root_folder_exists,
    migrate_folder_permissions_to_groups,
)
from .security import AuditMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from .services.proxy_service import (
    apply_proxy_to_os_environ,
    apply_syslog_config,
    resolve_proxy_settings,
    resolve_syslog_settings,
)
from .services.trivy_service import db_updater_loop

logger = logging.getLogger(__name__)
_log_handler = logging.StreamHandler()
_log_handler.setFormatter(
    SafeFormatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
)
logging.basicConfig(level=app_settings.log_level, handlers=[_log_handler])


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application startup and shutdown handler."""
    Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
    Path(STAGING_DIR).mkdir(parents=True, exist_ok=True)
    ensure_secret_key(app_settings)
    ensure_admin_credentials(app_settings)
    proxy_cfg = resolve_proxy_settings(app_settings)
    apply_proxy_to_os_environ(proxy_cfg)
    apply_syslog_config(resolve_syslog_settings(app_settings))
    ensure_root_folder_exists()
    migrate_folder_permissions_to_groups()
    # Only run the local Trivy DB updater when Trivy is enabled AND the client
    # targets the embedded server; a remote TRIVY_SERVER_URL manages its own DB
    # (see docker/entrypoint.sh, which likewise skips autostarting the embedded
    # server in that case), so downloading a DB nobody reads would be moot.
    db_task = (
        asyncio.create_task(db_updater_loop())
        if (app_settings.trivy_enabled and TRIVY_SERVER_LOCAL)
        else None
    )
    yield
    if db_task is not None:
        db_task.cancel()
        try:
            await db_task
        except asyncio.CancelledError:
            pass
        logger.info("Trivy DB updater task stopped.")


app = FastAPI(
    title="Portalcrane API",
    description="Docker Registry Management API",
    version=app_settings.app_version,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if app_settings.swagger_enabled else None,
)

# ── Middleware ───────────────────────────────────────────────────────────────
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(RateLimitMiddleware)


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(about.router, prefix="/api", tags=["About"])
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"])
app.include_router(folders.router, prefix="/api/folders", tags=["Folders"])
app.include_router(groups.router, prefix="/api/groups", tags=["Groups"])
app.include_router(repositories.router, prefix="/api/images", tags=["Images"])
app.include_router(network.router, prefix="/api/network", tags=["Network"])
app.include_router(oidc.router, prefix="/api/oidc", tags=["OIDC"])
app.include_router(
    personal_tokens.router, prefix="/api/auth", tags=["Personal Access Tokens"]
)
app.include_router(registries.router, prefix="/api/registries", tags=["Registries"])
app.include_router(staging.router, prefix="/api/staging", tags=["Staging"])
app.include_router(system.router, prefix="/api/system", tags=["System"])
app.include_router(transfer.router, prefix="/api/transfer", tags=["Transfer"])
app.include_router(trivy.router, prefix="/api/trivy", tags=["Trivy"])
# Registry Proxy routes implement the Docker Registry HTTP API v2 and are only
# meaningful to the docker CLI — hide them from the OpenAPI schema / Swagger UI.
app.include_router(
    registry_proxy.router, prefix="", tags=["Registry Proxy"], include_in_schema=False
)

# ── Self-hosted static assets (Swagger UI, no Internet dependency) ─────────────
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/api/static", StaticFiles(directory=static_dir), name="static")


@app.get("/api/docs", include_in_schema=False)
async def swagger_ui() -> HTMLResponse:
    if not app_settings.swagger_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/api/static/swagger/swagger-ui-bundle.js",
        swagger_css_url="/api/static/swagger/swagger-ui.css",
        swagger_favicon_url="/favicon.ico",
    )


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy", "app": app.title, "version": app.version}


# ── Angular SPA fallback ──────────────────────────────────────────────────────


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str) -> FileResponse:
    """
    Serve Angular static files with path traversal protection.

    Requests for existing static assets (JS, CSS, images) are served directly.
    All other paths fall back to index.html to support client-side SPA routing.
    Unknown or unsafe paths also fall back to index.html rather than 404-ing,
    letting the Angular router handle the error page.
    """
    # Resolve once at module load — avoids repeated filesystem calls per request.
    project_root = Path(__file__).resolve().parents[2]
    frontend_dist = (project_root / "frontend").resolve()
    frontend_index = frontend_dist / "index.html"

    if not frontend_index.is_file():
        logger.error("SPA index.html not found at %s", frontend_index)
        raise HTTPException(status_code=503, detail="Frontend not available.")

    safe = resolve_safe_path(full_path, frontend_dist)
    if safe is not None:
        return FileResponse(safe)

    # SPA fallback: Angular router handles unknown client-side routes.
    return FileResponse(frontend_index)
