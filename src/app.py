from fastapi import FastAPI

app = FastAPI(title="ai-apps")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
