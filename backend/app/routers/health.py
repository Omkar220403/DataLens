from fastapi import APIRouter, Request

router = APIRouter(tags=["Health"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    return {
        "status": "healthy",
        "service": request.app.title,
        "version": request.app.version,
    }
