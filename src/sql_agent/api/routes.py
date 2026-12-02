"""HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from sql_agent import __version__
from sql_agent.api.dependencies import Authenticated, ServiceDep
from sql_agent.api.schemas import HealthResponse, QueryRequest, QueryResponse, TableDoc

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["ops"])
def health() -> HealthResponse:
    return HealthResponse(version=__version__)


@router.get(
    "/v1/schema", response_model=list[TableDoc], tags=["analytics"], dependencies=[Authenticated]
)
def schema(service: ServiceDep) -> list[TableDoc]:
    return [TableDoc.model_validate(t) for t in service.describe_schema()]


@router.post(
    "/v1/query", response_model=QueryResponse, tags=["analytics"], dependencies=[Authenticated]
)
async def query(body: QueryRequest, service: ServiceDep) -> QueryResponse:
    # LLM + DB calls are blocking → run off the event loop.
    outcome = await run_in_threadpool(service.ask, body.question)
    return QueryResponse.model_validate(outcome, from_attributes=True)
