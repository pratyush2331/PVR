"""Launch an isolated API for Playwright, retaining the run directory for the browser."""

import os
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    os.chdir(base)
    sys.path.insert(0, str(base))
    directory = Path(tempfile.mkdtemp(prefix="pvr-browser-"))
    os.environ.update(
        PVR_DATA_DIR=str(directory),
        DATABASE_URL="sqlite:///" + (directory / "test.db").as_posix(),
        LOCAL_STORAGE_PATH=str(directory / "documents"),
        APP_ENV="test",
        LLM_PROVIDER="mock",
        STORAGE_PROVIDER="local",
        DOCUMENT_PROCESSOR_PROVIDER="local",
    )
    import uvicorn
    from alembic.config import Config

    from alembic import command
    from app import db as m
    from app.seed import seed

    command.upgrade(Config("alembic.ini"), "head")
    with m.DB() as db:
        seed(db, "Browser-fixture-only")
    from app.main import app, origins

    origins.append("http://127.0.0.1:5174")

    @app.get("/api/v1/test-fixture")
    def sample():
        from fastapi.responses import FileResponse

        return FileResponse(directory / "samples" / "Capital-Arcade-Fire-Safety.pdf")

    uvicorn.run(app, host="127.0.0.1", port=8011)
