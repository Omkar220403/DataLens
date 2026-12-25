import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

import duckdb
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from app.services.analytics import chart, dashboard_query
from app.services.charts import ChartRequest
from app.services.dashboard import DashboardRequest
from app.services.duplicates import DuplicatePlan
from app.services.export import ExportOptions
from app.services.imputation import Rule
from app.services.warehouse import duplicates, profile_data, write_export
from app.services.workspace import (
    MAX_UPLOAD, Query, Session, StorageFull, acquire, expire, ingest, page, prepare,
)

router = APIRouter(prefix="/datasets", tags=["Local datasets"])


@asynccontextmanager
async def lifecycle(app):
    async def sweep():
        while True:
            await asyncio.sleep(60)
            await run_in_threadpool(expire)

    task = asyncio.create_task(sweep())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def compute(request: Request, work):
    job = Query()

    async def monitor():
        while not await request.is_disconnected():
            await asyncio.sleep(0.15)
        job.cancel()

    watcher = asyncio.create_task(monitor())
    try:
        return await run_in_threadpool(work, job)
    except StorageFull as exc:
        raise HTTPException(507, str(exc)) from exc
    except InterruptedError as exc:
        raise HTTPException(499, "Query cancelled.") from exc
    except LookupError as exc:
        raise HTTPException(410, "Dataset expired or removed. Upload the CSV again.") from exc
    except ValidationError as exc:
        raise HTTPException(422, "Check your columns and settings.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except duckdb.OutOfMemoryException as exc:
        raise HTTPException(422, "Query reached the memory limit. Reduce the number of columns or groups.") from exc
    except duckdb.Error as exc:
        if job.cancelled.is_set():
            raise HTTPException(499, "Query cancelled.") from exc
        raise HTTPException(422, "Check CSV formatting, numeric ranges and selected column types.") from exc
    finally:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher


@router.post("/import", status_code=201)
async def import_csv(request: Request):
    if request.headers.get("content-type", "").partition(";")[0] != "text/csv":
        raise HTTPException(415, "Send a UTF-8 CSV as text/csv.")
    length = request.headers.get("content-length")
    if length is not None:
        if not length.isdecimal() or len(length) > 20:
            raise HTTPException(400, "Invalid Content-Length.")
        if int(length) > MAX_UPLOAD:
            raise HTTPException(413, f"Choose a CSV up to {MAX_UPLOAD // 1024**2} MiB.")
    try:
        dataset = await run_in_threadpool(Session)
    except StorageFull as exc:
        raise HTTPException(507, str(exc)) from exc
    try:
        size = 0
        with (dataset.path / "input.csv").open("wb") as stream:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, f"Choose a CSV up to {MAX_UPLOAD // 1024**2} MiB.")
                if b"\x00" in chunk:
                    raise HTTPException(422, "Choose a CSV without null bytes.")
                await run_in_threadpool(stream.write, chunk)

        def convert(job):
            ingest(dataset, job)
            with job.connect(dataset) as db:
                prepare(db, dataset.header, None)
                count = db.execute("SELECT count(*) FROM records").fetchone()[0]
                if not count:
                    raise ValueError("Provide at least one data row.")
                return dict(dataset_id=dataset.id, rows=count, header=dataset.header,
                            preview=page(db, dataset.header, {}))

        return await compute(request, convert)
    except BaseException:
        await run_in_threadpool(dataset.discard)
        raise


@router.delete("/session/{token}")
def remove(token: str):
    try:
        with acquire(token) as session:
            session.discard()
    except LookupError:
        pass
    return {"removed": True}


class PageRequest(BaseModel):
    offset: int = Field(ge=0, default=0)
    limit: int = Field(default=10, ge=1, le=100)
    fills: dict[str, str] = Field(default_factory=dict)
    deduplicate: DuplicatePlan | None = None


class Download(FileResponse):
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await run_in_threadpool(Path(self.path).unlink, missing_ok=True)


def run_query(token, action, spec, rules, deduplicate, job):
    with acquire(token) as dataset, job.connect(dataset) as db:
        header = dataset.header
        if action == "upload":
            plan = TypeAdapter(dict[str, Rule]).validate_json(rules)
            cleaning = DuplicatePlan.model_validate_json(deduplicate) if deduplicate else None
            return profile_data(db, header, job, plan, cleaning).model_dump(exclude_unset=True)
        if action == "chart":
            return chart(db, header, ChartRequest.model_validate_json(spec))
        if action == "dashboard":
            return dashboard_query(db, header, DashboardRequest.model_validate_json(spec))
        if action == "duplicates":
            return duplicates(db, header, DuplicatePlan.model_validate_json(spec))
        if action == "page":
            options = PageRequest.model_validate_json(spec)
            prepare(db, header, options.deduplicate)
            raw = page(db, header, {}, options.offset, options.limit)
            return {"preview": raw, "offset": options.offset}
        if action == "export":
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".csv", dir=dataset.path, delete=False) as stream:
                path = Path(stream.name)
            try:
                write_export(db, header, ExportOptions.model_validate_json(spec), path, job)
                return Download(path, media_type="text/csv", filename="datalens-cleaned.csv",
                                headers={"Cache-Control": "no-store"})
            except BaseException:
                path.unlink(missing_ok=True)
                raise
        raise ValueError("Unknown dataset operation.")


@router.post("/query/{action}")
async def query(
    request: Request, action: Literal["upload", "chart", "dashboard", "duplicates", "page", "export"],
    dataset_id: str = Form(), spec: str = Form("{}"), rules: str = Form("{}"),
    deduplicate: str | None = Form(None),
):
    return await compute(request, lambda job: run_query(dataset_id, action, spec, rules, deduplicate, job))
