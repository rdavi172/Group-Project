import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .routers import index as indexRoute
from .models import model_loader
from .dependencies.config import conf


app = FastAPI()

origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================================================================
# PRESENTATION SECTION [AJ - App Lifecycle]: Startup Table Creation
# Talking point: Runs model_loader.index() on FastAPI startup instead of
# module import time so pytest can import app without a live MySQL DB.
# =====================================================================
@app.on_event("startup")
def on_startup():
    model_loader.index()


indexRoute.load_routes(app)


if __name__ == "__main__":
    uvicorn.run(app, host=conf.app_host, port=conf.app_port)