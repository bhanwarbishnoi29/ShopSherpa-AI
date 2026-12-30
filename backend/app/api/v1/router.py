from fastapi import APIRouter

from app.api.v1.endpoints import (account, agent_gateway, agent_profiles, auth, b2b, catalogue, checkout, feeds, health,
                                  integrations, merchant, operations, search)

api_router = APIRouter()
for module in (health, auth, account, catalogue, search, checkout, integrations, merchant, feeds, agent_profiles, b2b, operations):
    api_router.include_router(module.router, prefix="/api/v1")
api_router.include_router(agent_gateway.router)  # agents have their own address: /agent/v1
