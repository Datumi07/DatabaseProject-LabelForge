import logging
import os

import mysql.connector
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_offline import FastAPIOffline

from . import auth, catalog, workflows, reporting
from .db import DB, one

app = FastAPIOffline(
    title="LabelForge API",
    version="0.1.0",
    description="Authorize with your email as username. All timestamps are UTC. "
                "Use dataset_id together with image_no when addressing an image.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("LF_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174").split(","),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)
app.include_router(catalog.router, prefix="/api", tags=["Catalog"])
for router in (auth.router, catalog.admin_routes, workflows.router, reporting.router):
    app.include_router(router, prefix="/api")


@app.get("/health", tags=["System"])
def health(db: DB):
    one(db, "SELECT COUNT(*) AS users FROM AppUser")
    return {"status": "ok", "database": "connected"}


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    # Never echo passwords or other input in error responses.
    return JSONResponse(status_code=422, content={"detail": [
        {key: entry[key] for key in ("loc", "msg", "type")} for entry in error.errors()
    ]})


@app.exception_handler(mysql.connector.Error)
async def database_error(request: Request, error: mysql.connector.Error):
    if error.errno in (1062, 1451, 1452, 1205, 1213):
        return JSONResponse({"detail": "Duplicate, referenced or conflicting record. Refresh and retry."}, 409)
    if error.errno == 1644:
        if error.msg == "Unknown image":
            return JSONResponse({"detail": error.msg}, 404)
        forbidden = {"Active project role required", "Expected own live assignment",
                     "Annotators cannot review their own submissions"}
        return JSONResponse({"detail": error.msg}, 403 if error.msg in forbidden else 409)
    if error.errno in (3819, 1406, 1264):
        return JSONResponse({"detail": "Invalid value for this record"}, 422)
    logging.error("MySQL error %s on %s", error.errno, request.url.path)
    return JSONResponse({"detail": "Database operation unavailable"}, 503)
