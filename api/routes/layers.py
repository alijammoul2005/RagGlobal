# app/api/endpoints/admin.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from api.core.database import get_db
from api.core.layer_service import LayerService
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

router = APIRouter(prefix="/admin", tags=["admin"])


class PopulateFromJSONRequest(BaseModel):
    layers: List[Dict[str, str]]


class PopulateResponse(BaseModel):
    success: bool
    total_layers: int
    layers: List[Dict[str, Any]] = []
    error: Optional[str] = None


@router.get("/layers/populate-from-api", response_model=PopulateResponse)
async def populate_layers_from_api(
        db: Session = Depends(get_db)
):
    """
    Fetch layers from external API and populate database.
    This will DELETE all existing layers and replace them.
    """
    api_url = "https://rndapi.inframappa.com/api/integrations/ai/layers"
    layer_service = LayerService(db)
    result = layer_service.populate_from_api(api_url)

    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result["error"]
        )

    return result

@router.get("/layers/list")
async def list_all_layers(db: Session = Depends(get_db)):
    """Get all layers currently in the database."""
    from api.models.model import Layer

    layers = db.query(Layer).limit(10).all()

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


@router.post("/layers/refresh-embeddings", response_model=PopulateResponse)
async def refresh_layer_embeddings(db: Session = Depends(get_db)):
    """
    Refresh/populate vector store embeddings for all layers in the database.
    This is useful if layers exist but embeddings are missing.
    """
    try:
        from api.models.model import Layer
        
        # Get all layers from database
        layers = db.query(Layer).all()
        
        if not layers:
            return PopulateResponse(
                success=False,
                total_layers=0,
                error="No layers found in database"
            )
        
        # Use LayerService to create embeddings
        layer_service = LayerService(db)
        layer_service._create_layer_embeddings(layers)
        
        return PopulateResponse(
            success=True,
            total_layers=len(layers),
            error=None
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error refreshing embeddings: {str(e)}"
        )
