from fastapi import FastAPI

from verifier import __version__ as verifier_version

app = FastAPI(title="Regents Tutor Backend")


@app.get("/health")
def health():
    return {"ok": True, "verifier_version": verifier_version}
