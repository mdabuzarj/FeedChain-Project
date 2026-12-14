from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import config
from app.routers import admin, auth, claims, distribution, food_posts, impact

app = FastAPI(title="FeedChain API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(food_posts.router)
app.include_router(claims.router)
app.include_router(distribution.router)
app.include_router(impact.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {"status": "ok"}
