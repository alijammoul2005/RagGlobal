# app/services/layer_service.py

from sqlalchemy.orm import Session
from app.models.model import Layer, LangchainCollection, LangchainEmbedding
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document
from langchain_postgres import PGVector
from app.core.database import get_vector_store
import requests
from typing import List, Dict, Any
import uuid


class LayerService:

    def __init__(self, db: Session):
        self.db = db
        self.embeddings = OpenAIEmbeddings()

    def _generate_description(self, layer_data: Dict[str, str]) -> str:
        """
        Generate a rich description for the layer to improve retrieval.
        """
        layer_name = layer_data.get("layerName", "")
        p_class = layer_data.get("pClass", "")
        s_class = layer_data.get("sClass", "")

        description = f"""
Layer: {layer_name}
Primary Class: {p_class}
Secondary Class: {s_class}

This layer contains {s_class} assets within the {p_class} category. 
It includes information about asset locations, operational status, maintenance requirements, 
priority levels, remaining lifespan, and other relevant infrastructure data.

Common use cases:
- Finding {s_class.lower()} locations and status
- Identifying assets requiring maintenance or replacement
- Analyzing {s_class.lower()} distribution and coverage
- Tracking operational performance of {p_class.lower()} infrastructure
- Managing {s_class.lower()} lifecycle and replacement planning
        """.strip()

        return description

    def _clear_existing_layers(self):
        """Remove all existing layers and their embeddings."""
        print("🗑️  Clearing existing layers...")

        # Delete layer embeddings from vector store
        collection = self.db.query(LangchainCollection).filter(
            LangchainCollection.name == "layers"
        ).first()

        if collection:
            self.db.query(LangchainEmbedding).filter(
                LangchainEmbedding.collection_id == collection.uuid
            ).delete()

        # Delete all layers
        self.db.query(Layer).delete()
        self.db.commit()
        print("✓ Existing layers cleared")

    def _create_layer_embeddings(self, layers: List[Layer]):
        """
        Create vector embeddings for layers in the vector store.
        """
        print(f"📝 Creating embeddings for {len(layers)} layers...")

        collection = self.db.query(LangchainCollection).filter(
            LangchainCollection.name == "layers"
        ).first()

        if not collection:
            collection = LangchainCollection(
                uuid=uuid.uuid4(),
                name="layers",
                cmetadata={"description": "Layer metadata for RAG retrieval"}
            )
            self.db.add(collection)
            self.db.flush()

        documents = []
        for layer in layers:
            # Synonyms logic removed; using clean description
            doc = Document(
                page_content=layer.description,
                metadata={
                    "layerName": layer.layer_name,
                    "p_class": layer.p_class,
                    "s_class": layer.s_class,
                    "layer_id": layer.id
                }
            )
            documents.append(doc)

        try:
            vector_store = PGVector(
                embeddings=self.embeddings,
                collection_name="layers",
                connection=self.db.bind,
                use_jsonb=True,
            )

            vector_store.add_documents(documents)
            print(f"✓ Created embeddings for {len(documents)} layers")
        except Exception as e:
            print(f"✗ Error creating embeddings: {e}")
            raise

    def populate_from_api(self, api_url: str) -> Dict[str, Any]:
        """
        Fetch layers from API and populate the database.
        """
        try:
            print(f"🌐 Fetching layers from API: {api_url}")

            response = requests.get(api_url, timeout=30)
            response.raise_for_status()
            layers_data = response.json()

            if not isinstance(layers_data, list):
                raise ValueError("API response must be a list of layer objects")

            self._clear_existing_layers()

            created_layers = []
            for layer_data in layers_data:
                description = self._generate_description(layer_data)

                layer = Layer(
                    layer_name=layer_data.get("layerName"),
                    p_class=layer_data.get("pClass"),
                    s_class=layer_data.get("sClass"),
                    description=description,

                )
                self.db.add(layer)
                self.db.flush()
                created_layers.append(layer)

            self.db.commit()
            self._create_layer_embeddings(created_layers)

            return {
                "success": True,
                "total_layers": len(created_layers)
            }

        except Exception as e:
            print(f"✗ Error populating layers: {e}")
            self.db.rollback()
            return {"success": False, "error": str(e)}

    def populate_from_json(self, layers_data: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Populate layers from a JSON list.
        """
        try:
            self._clear_existing_layers()

            created_layers = []
            for layer_data in layers_data:
                description = self._generate_description(layer_data)

                layer = Layer(
                    layer_name=layer_data.get("layerName"),
                    p_class=layer_data.get("pClass"),
                    s_class=layer_data.get("sClass"),
                    description=description,
                )
                self.db.add(layer)
                self.db.flush()
                created_layers.append(layer)

            self.db.commit()
            self._create_layer_embeddings(created_layers)

            return {
                "success": True,
                "total_layers": len(created_layers)
            }

        except Exception as e:
            print(f"✗ Error populating layers: {e}")
            self.db.rollback()
            return {"success": False, "error": str(e)}