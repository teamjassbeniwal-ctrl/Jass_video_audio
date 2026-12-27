from fastapi import FastAPI

from database.mongodb import db

app = FastAPI(title="Media Converter Bot Health")


@app.get("/health")
async def health() -> dict:
    try:
        await db().command("ping")
        mongo = "ok"
    except Exception as e:  # noqa: BLE001
        mongo = f"error: {e.__class__.__name__}"
    return {"status": "ok", "mongo": mongo}
