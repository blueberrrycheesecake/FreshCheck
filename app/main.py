
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request

from app.schemas.api import (
    AnalyzeRequest,
    AnalyzeResponse,
    HealthResponse,
)

from app.services.pipeline import (
    analyze_text,
    PipelineError,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("freshcheck.api")
logger.setLevel(logging.INFO)
logging.getLogger("freshcheck").setLevel(logging.INFO)


app = FastAPI(
    title="FreshCheck API",
    description=(
        "An evidence-based framework for assessing "
        "the temporal freshness of AI-generated content."
    ),
    version="0.2.0",
)


@app.middleware("http")
async def log_request_duration(request: Request, call_next):
    start_time = perf_counter()

    response = await call_next(request)

    duration = perf_counter() - start_time

    logger.info(
        "HTTP request completed | method=%s | path=%s | status=%d | duration=%.2fs",
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )

    return response


@app.get(
    "/health",
    response_model=HealthResponse,
)
def health_check():
    return HealthResponse(
        status="healthy",
        application="FreshCheck",
    )


@app.post(
    "/analyze",
    response_model=AnalyzeResponse,
    status_code=200,
)
def analyze(request: AnalyzeRequest):

    analysis_id = str(uuid4())

    logger.info(
        "Analysis started | job_id=%s | evaluation_date=%s | input_characters=%d",
        analysis_id,
        request.evaluation_date,
        len(request.text),
    )

    try:
        result = analyze_text(
            text=request.text,
            evaluation_date=request.evaluation_date,
        )

    except PipelineError as exc:
        logger.exception(
            "Analysis failed | job_id=%s | stage=%s",
            analysis_id,
            exc.stage,
        )

        raise HTTPException(
            status_code=502,
            detail={
                "stage": exc.stage,
                "message": exc.message,
            },
        ) from exc

    except Exception:
        logger.exception(
            "Unexpected analysis failure | job_id=%s",
            analysis_id,
        )

        raise HTTPException(
            status_code=500,
            detail={
                "message": (
                    "An unexpected error occurred. "
                    "Please try again later."
                ),
            },
        )

    logger.info(
        "Analysis completed | job_id=%s",
        analysis_id,
    )

    return AnalyzeResponse(
        job_id=analysis_id,
        status="completed",
        message="FreshCheck analysis completed successfully.",
        result=result.model_dump(mode="json"),
    )
