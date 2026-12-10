"""Voice worker service. Phase 1: health endpoint + adapter interfaces only.

Step 1.5 adds the Pipecat pipeline and the browser "Talk to it" WebSocket.
"""

from fastapi import FastAPI

from voice_worker.adapters import registry
from voice_worker.adapters.registry import CAPABILITIES
from voice_worker.telephony import install as install_telephony

app = FastAPI(title="Nida voice-worker", version="0.1.0", docs_url=None, redoc_url=None)
install_telephony(app)  # phone bridge (Phase 2): /telephony/* + AudioSocket server


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "voice-worker",
        "adapters": {cap: registry.names(cap) for cap in CAPABILITIES},
    }
