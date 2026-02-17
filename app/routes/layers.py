# app/api/routes/admin.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.layer_service import LayerService
from pydantic import BaseModel, HttpUrl
from typing import List, Dict, Any

router = APIRouter(prefix="/admin", tags=["admin"])


class PopulateFromAPIRequest(BaseModel):
    api_url: HttpUrl


class PopulateFromJSONRequest(BaseModel):
    layers: List[Dict[str, str]]


class PopulateResponse(BaseModel):
    success: bool
    total_layers: int
    layers: List[Dict[str, Any]] = []
    error: str = None


@router.post("/layers/populate-from-api", response_model=PopulateResponse)
async def populate_layers_from_api(
        request: PopulateFromAPIRequest,
        db: Session = Depends(get_db)
):
    """
    Fetch layers from external API and populate database.
    This will DELETE all existing layers and replace them.
    """
    layer_service = LayerService(db)
    result = layer_service.populate_from_api(str(request.api_url))

    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result["error"]
        )

    return result

@router.get("/layers/list")
async def list_all_layers(db: Session = Depends(get_db)):
    """Get all layers currently in the database."""
    from app.models.model import Layer

    layers = db.query(Layer).all()

    return {
        "total": len(layers),
        "layers": [
            {
                "id": layer.id,
                "layer_name": layer.layer_name,
                "p_class": layer.p_class,
                "s_class": layer.s_class,
            }
            for layer in layers
        ]
    }