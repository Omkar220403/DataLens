from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.concurrency import run_in_threadpool

from pydantic import TypeAdapter, ValidationError

from app.services.dashboard import DashboardData, DashboardRequest, dashboard
from app.services.export import ExportOptions, export_csv
from app.services.charts import ChartData, ChartRequest, chart_data
from app.services.duplicates import DuplicatePlan, Review, review_duplicates
from app.services.imputation import Rule
from app.services.csv_validation import MAX_BYTES, validate_csv

from app.services.profiling import DatasetProfile

router = APIRouter(tags=["Datasets"])


async def read_csv(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Choose a .csv file.")
    if file.size is not None and file.size > MAX_BYTES:
        raise HTTPException(413, "Choose a file up to 10 MiB.")
    content = await file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Choose a file up to 10 MiB.")
    return content


@router.post("/datasets/upload", response_model_exclude_unset=True)
async def upload_csv(
    file: UploadFile, rules: str = Form("{}"), deduplicate: str | None = Form(None),
) -> DatasetProfile:
    content = await read_csv(file)
    try:
        plan = TypeAdapter(dict[str, Rule]).validate_json(rules)
        cleaning = DuplicatePlan.model_validate_json(deduplicate) if deduplicate is not None else None
        return await run_in_threadpool(validate_csv, content, plan, cleaning)
    except ValidationError as exc:
        raise HTTPException(422, "Check the duplicate settings, fill methods and custom values (up to 1,024 characters).") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/datasets/chart")
async def chart(file: UploadFile, spec: str = Form()) -> ChartData:
    content = await read_csv(file)
    try:
        options = ChartRequest.model_validate_json(spec)
        return await run_in_threadpool(chart_data, content, options)
    except ValidationError as exc:
        raise HTTPException(422, "Check your chart settings.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/datasets/duplicates")
async def duplicates(file: UploadFile, spec: str = Form("{}")) -> Review:
    content = await read_csv(file)
    try:
        options = DuplicatePlan.model_validate_json(spec)
        return await run_in_threadpool(review_duplicates, content, options)
    except ValidationError as exc:
        raise HTTPException(422, "Check your duplicate settings.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/datasets/export", response_class=Response)
async def download_csv(file: UploadFile, spec: str = Form("{}")) -> Response:
    content = await read_csv(file)
    try:
        options = ExportOptions.model_validate_json(spec)
        data = await run_in_threadpool(export_csv, content, options)
    except ValidationError as exc:
        raise HTTPException(422, "Check your export settings.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="datalens-cleaned.csv"',
        "Cache-Control": "no-store",
    })


@router.post("/datasets/dashboard")
async def dashboard_view(file: UploadFile, spec: str = Form("{}")) -> DashboardData:
    content = await read_csv(file)
    try:
        settings = DashboardRequest.model_validate_json(spec)
        return await run_in_threadpool(dashboard, content, settings)
    except ValidationError as exc:
        raise HTTPException(422, "Check the dashboard columns and dates.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
