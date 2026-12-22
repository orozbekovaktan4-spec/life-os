from fastapi import APIRouter

from app.api.v1.endpoints import auth, captures, chats, health, memories

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(captures.router)
api_v1_router.include_router(memories.router)
api_v1_router.include_router(chats.router)
