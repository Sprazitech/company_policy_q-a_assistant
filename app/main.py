import logging

import chromadb
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import load_settings

logger = logging.getLogger("company_policy_assistant")


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)

    @app.on_event("startup")
    def warn_if_store_empty() -> None:
        try:
            client = chromadb.PersistentClient(path=settings.chroma_path)
            collection = client.get_collection(settings.collection_name)
            count = collection.count()
        except Exception:
            logger.warning("chroma collection missing; ingest before asking questions")
            return
        if count == 0:
            logger.warning("chroma collection empty; ingest before asking questions")

    @app.exception_handler(Exception)
    async def unhandled(_request, exc: Exception):
        if isinstance(exc, HTTPException):
            raise exc
        logger.error("unhandled error_type=%s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"error": "Internal error"})

    return app


app = create_app()


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
