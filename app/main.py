from fastapi import FastAPI

from app.routers import deliveries, events, webhooks

app = FastAPI(
    title="HookFlow",
    description="A small event delivery and webhook platform: register webhooks, "
    "send signed events to them, and track delivery results and retries.",
    version="1.0.0",
)

app.include_router(webhooks.router)
app.include_router(events.router)
app.include_router(deliveries.router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok"}
