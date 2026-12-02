"""Request dependencies: API-key auth and service lookup."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from sql_agent.service import AnalyticsService


def require_api_key(request: Request, x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = request.app.state.container.settings.api_key
    if expected is None:  # auth disabled (local development)
        return
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected.get_secret_value()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key")


def get_service(request: Request) -> AnalyticsService:
    service: AnalyticsService = request.app.state.container.service
    return service


ServiceDep = Annotated[AnalyticsService, Depends(get_service)]
Authenticated = Depends(require_api_key)
