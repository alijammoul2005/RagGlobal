from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableParallel, RunnableLambda
from langchain_core.messages import HumanMessage, AIMessage
from app.core.database import get_vector_store
from sqlalchemy.orm import Session
from app.models.model import Layer
import requests
from datetime import datetime
from typing import List, Dict, Any


def _format_chat_history(chat_history):
    """Convert chat history list to formatted string."""
    if not chat_history:
        return ""
    formatted = []
    for msg in chat_history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        formatted.append(f"{role}: {msg.get('content', '')}")
    return "\n".join(formatted)


def _fetch_layer_data(layer_name: str, db: Session, api_base_url: str) -> Dict[str, Any]:
    """
    Fetch layer data from API.

    Args:
        layer_name: Name of the layer to fetch
        db: Database session
        api_base_url: Base URL for the API

    Returns:
        Dictionary containing the layer data
    """
    try:
        layer = db.query(Layer).filter(Layer.layer_name == layer_name).first()
        if not layer:
            print(f"✗ Layer not found in database: {layer_name}")
            return {}

        # Use layer-specific endpoint or construct default
        endpoint = layer.api_endpoint or f"/api/layers/{layer_name}"
        url = f"{api_base_url}{endpoint}"

        print(f"→ Fetching data from API: {url}")
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        data = response.json()
        print(f"✓ Successfully fetched data for layer: {layer_name}")

        return data

    except requests.exceptions.RequestException as e:
        print(f"✗ Error fetching layer {layer_name}: {e}")
        return {}


def _format_layer_data(layer_data: Dict[str, Any], layer_name: str, max_records: int = 10) -> str:
    """
    Format layer API data into readable context for the LLM.

    Args:
        layer_data: Raw data from API
        layer_name: Name of the layer
        max_records: Maximum number of records to include

    Returns:
        Formatted string with layer information
    """
    if not layer_data or "data" not in layer_data:
        return f"No data available for layer: {layer_name}"

    data = layer_data.get("data", {})

    # Handle different data structures
    if isinstance(data, dict):
        # Data is keyed by layer name
        layer_records = data.get(layer_name, [])
    elif isinstance(data, list):
        # Data is a list of records
        layer_records = data
    else:
        return f"Unexpected data format for layer: {layer_name}"

    if not layer_records:
        return f"No records found in layer: {layer_name}"

    # Format records
    formatted_lines = [f"\n=== Layer: {layer_name} ==="]
    formatted_lines.append(f"Total records: {len(layer_records)}")
    formatted_lines.append(f"Showing first {min(max_records, len(layer_records))} records:\n")

    for i, record in enumerate(layer_records[:max_records], 1):
        props = record.get("properties", {})

        # Extract key fields
        formatted_lines.append(f"Record {i}:")
        formatted_lines.append(f"  ID: {props.get('id', 'N/A')}")
        formatted_lines.append(f"  Name: {props.get('name', 'N/A')}")
        formatted_lines.append(f"  Type: {props.get('type', 'N/A')}")
        formatted_lines.append(f"  Status: {props.get('status', 'N/A')}")
        formatted_lines.append(f"  Priority: {props.get('priority', 'N/A')}")
        formatted_lines.append(f"  Remaining Life: {props.get('remaining_life_category', 'N/A')}")
        formatted_lines.append(f"  Notes: {props.get('notes', 'N/A')}")
        formatted_lines.append(f"  Owner: {props.get('asset_owner', 'N/A')}")
        formatted_lines.append("")

    return "\n".join(formatted_lines)


def _retrieve_and_fetch_layers(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Retrieve relevant layers from vector store and fetch their data from API.

    Args:
        input_data: Dictionary containing 'input', 'db', 'api_base_url', and optionally 'k'

    Returns:
        Dictionary with context, layer_names, and raw_data
    """
    query = input_data["input"]
    db = input_data["db"]
    api_base_url = input_data["api_base_url"]
    k = input_data.get("k", 3)  # Number of layers to retrieve

    # Get vector store and retriever
    vector_store = get_vector_store()
    retriever = vector_store.as_retriever(search_kwargs={"k": k})

    # Retrieve relevant layer documents
    relevant_docs = retriever.get_relevant_documents(query)

    if not relevant_docs:
        return {
            "context": "No relevant layers found for this query.",
            "layer_names": [],
            "raw_data": {}
        }

    # Extract layer names from metadata
    layer_names = [doc.metadata.get("layerName") for doc in relevant_docs if doc.metadata.get("layerName")]

    print(f"\n🔍 Retrieved {len(layer_names)} relevant layers: {layer_names}")

    # Fetch data for each layer
    all_layer_data = {}
    formatted_contexts = []

    for layer_name in layer_names:
        layer_data = _fetch_layer_data(layer_name, db, api_base_url)
        if layer_data:
            all_layer_data[layer_name] = layer_data
            formatted_context = _format_layer_data(layer_data, layer_name)
            formatted_contexts.append(formatted_context)

    # Combine all contexts
    combined_context = "\n\n".join(formatted_contexts) if formatted_contexts else "No data retrieved from layers."

    return {
        "context": combined_context,
        "layer_names": layer_names,
        "raw_data": all_layer_data
    }


def get_rag_chain(db: Session, api_base_url: str):
    """
    Create a RAG chain for layer-based queries.

    Args:
        db: Database session for fetching layers
        api_base_url: Base URL for the layer data API

    Returns:
        Configured RAG chain
    """
    llm = ChatOpenAI(model="gpt-4o", temperature=0)

    # Enhanced prompt for layer-based queries
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an asset management assistant with access to infrastructure layer data.

Your role is to:
1. Analyze the provided layer data carefully
2. Answer questions about asset status, maintenance needs, and operational information
3. Identify assets that need attention based on priority, status, and remaining life
4. Provide specific IDs, names, and locations when recommending actions
5. Consider the conversation history for context

Previous conversation:
{chat_history}

Available layer data:
{context}

Guidelines:
- Focus on actionable insights (e.g., which specific assets need replacement)
- Prioritize based on status fields like "priority", "remaining_life_category", "status"
- Reference specific asset IDs when making recommendations
- If data is insufficient, clearly state what information is missing
- Be concise but thorough in your analysis"""),
        ("human", "{input}"),
    ])

    # Create the chain with layer retrieval and API fetching
    rag_chain = (
            RunnableParallel(
                layer_info=RunnableLambda(lambda x: _retrieve_and_fetch_layers({
                    "input": x["input"],
                    "db": x["db"],
                    "api_base_url": x["api_base_url"],
                    "k": x.get("k", 3)
                })),
                input=lambda x: x["input"],
                chat_history=lambda x: _format_chat_history(x.get("chat_history", []))
            )
            | RunnableLambda(lambda x: {
        "context": x["layer_info"]["context"],
        "input": x["input"],
        "chat_history": x["chat_history"],
        "_layer_names": x["layer_info"]["layer_names"],  # Pass through for metadata
        "_raw_data": x["layer_info"]["raw_data"]  # Pass through for metadata
    })
            | prompt
            | llm
            | StrOutputParser()
    )

    return rag_chain


# Wrapper function that returns both answer and metadata
def query_with_metadata(
        question: str,
        chat_history: List[Dict[str, str]],
        db: Session,
        api_base_url: str,
        k: int = 3
) -> Dict[str, Any]:
    """
    Query the RAG system and return answer with metadata.

    Args:
        question: User's question
        chat_history: Previous conversation messages
        db: Database session
        api_base_url: API base URL
        k: Number of layers to retrieve

    Returns:
        Dictionary with 'answer', 'layer_names', and 'data_summary'
    """
    # Get layer info first
    layer_info = _retrieve_and_fetch_layers({
        "input": question,
        "db": db,
        "api_base_url": api_base_url,
        "k": k
    })

    # Get the RAG chain
    chain = get_rag_chain(db, api_base_url)

    # Execute chain
    answer = chain.invoke({
        "input": question,
        "chat_history": chat_history,
        "db": db,
        "api_base_url": api_base_url,
        "k": k
    })

    # Create data summary
    data_summary = {}
    for layer_name, data in layer_info["raw_data"].items():
        records = data.get("data", {}).get(layer_name, [])
        data_summary[layer_name] = {
            "total_records": len(records),
            "retrieved_at": datetime.utcnow().isoformat()
        }

    return {
        "answer": answer,
        "layer_names": layer_info["layer_names"],
        "data_summary": data_summary,
        "raw_data": layer_info["raw_data"]  # Include for saving to layer_context
    }