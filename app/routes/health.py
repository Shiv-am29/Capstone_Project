from fastapi import APIRouter

# Public on purpose: load balancers and uptime checks call it without credentials.
# It reports nothing about devices, users or configuration.
router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
