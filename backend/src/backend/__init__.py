"""WhatElse backend package."""

import uvicorn


def main() -> None:
    """Run the FastAPI server locally."""
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
