"""
RAG Tool for retrieving infrastructure layer data.
"""
from contextvars import ContextVar
from langchain.tools import tool
from sqlalchemy.orm import Session
from api.core.rag import _retrieve_and_fetch_layers
from functools import partial

db_context: ContextVar[Session] = ContextVar('db_context')
def create_rag_tool( k: int = 20, project_id: int = 700):
    @tool
    def retrieve_layer_data(question: str) -> str:
        """Retrieve infrastructure layer data from GIS layers in a specific project.
        
        This tool will:
        1. Fetch layer IDs for the project from the API endpoint
        2. Filter the vectorstore search to only include those project layers
        3. Search for relevant infrastructure layers based on the question
        4. Fetch actual data from those layers via the external API
        5. Return formatted layer information with asset details
        
        Use this whenever you need to answer questions about assets, infrastructure status, maintenance needs, etc.
        
        Args:
            question: Your question about infrastructure layers or assets
            
        Returns:
            Formatted string with retrieved layer information and asset details
        """
        db = db_context.get()
        if not db:
            return "Error: Database session not provided to RAG tool"
        
        try:
            layer_info = _retrieve_and_fetch_layers({
                "input": question,
                "db": db,
                "k": k,
                "project_id": project_id
            })
            
            context     = layer_info["context"]
            layer_names = layer_info["layer_names"]
            output      = f"Retrieved Layers: {', '.join(layer_names) if layer_names else 'None'}\n\n"
            output += context
            
            return output
            
        except Exception as e:
            return f"Error executing RAG tool: {str(e)}"
    
    return retrieve_layer_data
