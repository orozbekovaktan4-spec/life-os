from pydantic import BaseModel


class DependencyHealth(BaseModel):
    status: str
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    dependencies: dict[str, DependencyHealth]
