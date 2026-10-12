"""HTTP entry point for the housing tracker API."""

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Confirm that the API is running without accessing external services."""
    return func.HttpResponse('{"status": "ok"}', mimetype="application/json")
