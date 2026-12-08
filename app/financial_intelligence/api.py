from fastapi import FastAPI

from app.financial_intelligence.routes import router


app = FastAPI(
    title="Financial Intelligence API",
    description="Dynamic document-backed financial analysis datasets.",
    version="1.0.0",
)


@app.get("/")
def home():
    return {
        "message": "Financial Intelligence API is running.",
        "status": "success",
    }


app.include_router(router)
