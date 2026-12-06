from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from veritas import __version__
from veritas.api.routes import router

app = FastAPI(
    title="VERITAS",
    description="AI Voice Agent Safety & Invariant Verification",
    version=__version__,
)
app.include_router(router)


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "veritas", "version": __version__}


@app.get("/ready", tags=["operations"])
def readiness():
    # Keep a root-level readiness probe convenient for container orchestrators.
    from veritas.api.routes import readiness as api_readiness
    return api_readiness()


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    html_path = Path(__file__).parent / "static" / "index.html"
    return html_path.read_text(encoding="utf-8")
