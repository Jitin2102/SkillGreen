import os
import logging
from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from auth.dependencies import get_current_user, get_current_user_optional
from auth.routes import router as auth_router
from config.constants import (
    ENVIRONMENTAL_PROJECT_BONUS,
    GOVERNANCE_EXPOSURE_BONUS,
    MAX_RELEVANT_SKILLS,
    SKILLS_COUNT_WEIGHT,
    SOCIAL_IMPACT_BONUS,
    VALID_EDUCATION_LEVELS,
    VALID_INDUSTRIES,
)
from config.settings import APP_ENV, CORS_ORIGINS
from db.database import engine, get_db
from db.models import Assessment, User
from middleware.security import apply_security
from model.explain import explain_score
from model.predict import MODEL_VERSION, model, predict_output
from observability import configure_logging, init_sentry
from routes.profile import router as profile_router
from routes.resume import router as resume_router
from schema.response_model import PredictionResponse
from schema.user_input import UserInput

configure_logging()
init_sentry()
logger = logging.getLogger("skillgreen")

is_prod = APP_ENV == "production"

show_docs = APP_ENV != "production" or os.getenv("ENABLE_DOCS", "").lower() in ("1", "true")
app = FastAPI(
    title="SkillGreen",
    description="Predicts ESG (Environmental, Social, Governance) career readiness "
    "from a professional's background.",
    version="1.0.0",
    docs_url="/docs" if show_docs else None,
    redoc_url="/redoc" if show_docs else None,
    openapi_url="/openapi.json" if show_docs else None,
)

app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(resume_router)

# Added before CORSMiddleware so CORS stays outermost and decorates 413/429 responses too
apply_security(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/")
def root():
    return {"message": "Welcome to SkillGreen — ESG Readiness Prediction API"}


@app.get("/health")
def health_check():
    status = "OK" if model else "Error"
    return {
        "status": status,
        "message": "Model loaded" if model else "Model not available",
        "version": MODEL_VERSION,
    }


@app.get("/ready", include_in_schema=False)
def readiness_check(response: Response):
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ok"}


@app.get("/options")
def get_valid_options():
    return {
        "industries": VALID_INDUSTRIES,
        "education_levels": VALID_EDUCATION_LEVELS,
    }


@app.get("/me")
def read_me(current_user: User = Depends(get_current_user)):  # noqa: B008
    return {"email": current_user.email, "id": current_user.id}


@app.post("/predict", response_model=PredictionResponse)
def predict_readiness(
    data: UserInput,
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    user_input = {
        "years_experience": data.years_experience,
        "relevant_skills_count": data.relevant_skills_count,
        "environmental_score": data.environmental_score,
        "social_score": data.social_score,
        "governance_score": data.governance_score,
        "esg_readiness_score": data.esg_readiness_score,
        "current_industry": data.current_industry,
        "education_level": data.education_level,
        "has_esg_certification": data.has_esg_certification,
        "environmental_project_exposure": data.environmental_project_exposure,
        "social_impact_exposure": data.social_impact_exposure,
        "governance_exposure": data.governance_exposure,
    }

    try:
        prediction = predict_output(user_input)

        max_env = MAX_RELEVANT_SKILLS * SKILLS_COUNT_WEIGHT + ENVIRONMENTAL_PROJECT_BONUS
        pillar_breakdown = {
            "environmental": round((data.environmental_score / max_env) * 100, 1),
            "social": round((data.social_score / SOCIAL_IMPACT_BONUS) * 100, 1),
            "governance": round((data.governance_score / GOVERNANCE_EXPOSURE_BONUS) * 100, 1),
        }
        weakest_pillar = min(pillar_breakdown, key=pillar_breakdown.get)

        if current_user is not None:
            assessment = Assessment(
                user_id=current_user.id,
                predicted_category=prediction["category"],
                confidence=prediction["confidence"],
                pillar_breakdown=pillar_breakdown,
                weakest_pillar=weakest_pillar,
            )
            db.add(assessment)
            db.commit()

        return JSONResponse(
            status_code=200,
            content={
                "predicted_category": prediction["category"],
                "confidence": prediction["confidence"],
                "pillar_breakdown": pillar_breakdown,
                "weakest_pillar": weakest_pillar,
            },
        )
    except Exception:
        logger.exception("Prediction failed")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Prediction failed. Please try again or contact support."
            },
        )


@app.post("/predict/explain")
def explain_prediction(data: UserInput):
    user_input = {
        "years_experience": data.years_experience,
        "relevant_skills_count": data.relevant_skills_count,
        "environmental_project_exposure": data.environmental_project_exposure,
        "social_impact_exposure": data.social_impact_exposure,
        "governance_exposure": data.governance_exposure,
        "has_esg_certification": data.has_esg_certification,
    }
    return explain_score(user_input)
