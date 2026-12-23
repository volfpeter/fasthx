"""Show the same forecast as a JSON document or a refreshable HTMX fragment."""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, Response

from fasthx import hx


def render_forecast(result: dict[str, Any], *, context: dict[str, Any], request: Request) -> str:
    if result["state"] == "ready":
        return '<button hx-post="/forecast" hx-swap="outerHTML">Start forecast</button>'
    if result["state"] == "pending":
        return '<button hx-get="/forecast" hx-swap="outerHTML">Check forecast</button>'
    if result["state"] == "succeeded":
        output = result["result"]
        return f"<p>Stockouts in {int(output['stockouts'])} of {int(output['trials'])} months.</p>"
    return "<p>Forecast unavailable.</p>"


def create_app(submit: Callable[[], dict[str, Any]], read: Callable[[], dict[str, Any]]) -> FastAPI:
    app = FastAPI()

    def load(request: Request, response: Response) -> dict[str, Any]:
        response.headers["Vary"] = "HX-Request"
        response.headers["Cache-Control"] = "private, no-store"
        if request.method == "GET":
            return read()

        report = submit()
        if report["state"] == "pending":
            response.status_code = 202
            response.headers["Location"] = "/forecast"
        return report

    @app.post("/forecast")
    @app.get("/forecast")
    @hx(render_forecast)
    def forecast(report: Annotated[dict[str, Any], Depends(load)]) -> dict[str, Any]:
        return report

    return app
