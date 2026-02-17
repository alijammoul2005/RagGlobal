from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableParallel, RunnableLambda
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.documents import Document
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


def populate_vector_store_with_layers(db: Session) -> None:
    """
    Populate the vector store with layer descriptions for semantic search.
    
    Args:
        db: Database session
    """
    try:
        # Get all layers from database
        layers = db.query(Layer).all()
        
        if not layers:
            print("No layers found to populate vector store")
            return
        
        # Create documents for each layer
        documents = []
        for layer in layers:
            # Use description if available, otherwise use layer_name
            content = f"Layer: {layer.layer_name}\n"
            if layer.description:
                content += f"Description: {layer.description}\n"
            content += f"Primary Class: {layer.p_class}\n"
            content += f"Secondary Class: {layer.s_class}"
            
            doc = Document(
                page_content=content,
                metadata={
                    "layerName": layer.layer_name,
                    "p_class": layer.p_class,
                    "s_class": layer.s_class,
                    "layer_id": layer.id
                }
            )
            documents.append(doc)
        
        # Add documents to vector store
        vector_store = get_vector_store()
        vector_store.add_documents(documents)
        
        print(f"✓ Successfully populated vector store with {len(documents)} layers")
        
    except Exception as e:
        print(f"✗ Error populating vector store: {e}")
        raise


def _fetch_layer_data_batch(layer_names: List[str], project_id: int = 700) -> Dict[str, Any]:
    """
    Fetch data for multiple layers using the batch API endpoint.
    Handles invalid layers by retrying without them.

    Args:
        layer_names: List of layer names to fetch
        project_id: Project ID for the API request

    Returns:
        Dictionary containing the layer data
    """
    try:
        if not layer_names:
            return {}

        url = "https://rndapi.inframappa.com/api/integrations/ai/layers/data"
        payload = {
            "projectId": project_id,
            "layers": layer_names
        }

        print(f"→ Fetching data from API: {url}")
        print(f"  Payload: {payload}")
        response = requests.post(url, json=payload, timeout=30)
        
        print(f"  Status Code: {response.status_code}")
        
        if response.status_code != 200:
            error_response = response.text
            print(f"  Error Response: {error_response}")
            
            # Check if error is about invalid layers
            if "invalid or not available" in error_response.lower():
                print(f"  ⚠️ Some layers are invalid. Attempting to extract valid layers...")
                
                # Try to extract which layers are invalid from error message
                import json as json_lib
                try:
                    error_data = json_lib.loads(error_response)
                    error_msg = error_data.get("resultMessage", "")
                    
                    # Parse layer names from error message: "The following layer(s) are invalid or not available for this project: layer1, layer2"
                    if ":" in error_msg:
                        invalid_str = error_msg.split(":")[-1].strip()
                        invalid_layers = [l.strip() for l in invalid_str.split(",")]
                        
                        # Filter out invalid layers
                        valid_layers = [l for l in layer_names if l not in invalid_layers]
                        
                        if valid_layers:
                            print(f"  ✓ Retrying with valid layers: {valid_layers}")
                            payload["layers"] = valid_layers
                            response = requests.post(url, json=payload, timeout=30)
                            print(f"  Retry Status Code: {response.status_code}")
                            response.raise_for_status()
                        else:
                            print(f"  ✗ No valid layers to fetch")
                            return {}
                except Exception as parse_err:
                    print(f"  Could not parse error, aborting: {parse_err}")
                    response.raise_for_status()
            else:
                response.raise_for_status()

        data = response.json()
        print(f"✓ Successfully fetched data")
        print(f"  Response keys: {data.keys()}")

        return data

    except requests.exceptions.RequestException as e:
        print(f"✗ Error fetching layer data: {e}")
        return {}


def _format_layer_data(layer_data: Dict[str, Any], layer_name: str, max_records: int = 10) -> str:
    """
    Format layer API data into readable context for the LLM.

    Args:
        layer_data: Raw response from API containing data dict
        layer_name: Name of the layer
        max_records: Maximum number of records to include

    Returns:
        Formatted string with layer information
    """
    if not layer_data or "data" not in layer_data:
        return f"No data available for layer: {layer_name}"

    data = layer_data.get("data", {})

    # Extract records for this specific layer
    if isinstance(data, dict):
        layer_records = data.get(layer_name, [])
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
        input_data: Dictionary containing 'input', 'db', and optionally 'k'

    Returns:
        Dictionary with context, layer_names, and raw_data
    """
    query = input_data["input"]
    db = input_data["db"]
    k = input_data.get("k", 3)  # Number of layers to retrieve

    # Get vector store and retriever
    vector_store = get_vector_store()
    retriever = vector_store.as_retriever(search_kwargs={"k": k})

    # Retrieve relevant layer documents
    relevant_docs = retriever.invoke(query)
    
    print(f"\n🔍 Query: {query}")
    print(f"🔍 Retrieved {len(relevant_docs)} documents from vector store")
    for i, doc in enumerate(relevant_docs):
        print(f"  Doc {i+1}: {doc.metadata}")

    if not relevant_docs:
        return {
            "context": "No relevant layers found for this query.",
            "layer_names": [],
            "raw_data": {}
        }

    # Extract layer names from metadata
    layer_names = [doc.metadata.get("layerName") for doc in relevant_docs if doc.metadata.get("layerName")]
    
    # Remove duplicates while preserving order
    seen = set()
    unique_layer_names = []
    for name in layer_names:
        if name not in seen:
            seen.add(name)
            unique_layer_names.append(name)
    layer_names = unique_layer_names
    
    print(f"📋 Extracted layer names: {layer_names}")

    print(f"\n🔍 Retrieved {len(layer_names)} relevant layers: {layer_names}")

    # Fetch data for all layers at once using batch API
    all_layer_data = _fetch_layer_data_batch(layer_names)
    
    print(f"📦 API Response keys: {all_layer_data.keys() if all_layer_data else 'Empty'}")
    if all_layer_data and "data" in all_layer_data:
        print(f"📦 Data keys: {all_layer_data['data'].keys() if isinstance(all_layer_data['data'], dict) else 'List'}")
    
    formatted_contexts = []
    
    if all_layer_data and "data" in all_layer_data:
        # Format data for each layer
        for layer_name in layer_names:
            formatted_context = _format_layer_data(all_layer_data, layer_name)
            print(f"📄 Formatted context for {layer_name}:\n{formatted_context[:100]}...")
            formatted_contexts.append(formatted_context)

    # Combine all contexts
    combined_context = "\n\n".join(formatted_contexts) if formatted_contexts else "No data retrieved from layers."
    
    print(f"✅ Final context length: {len(combined_context)}")

    return {
        "context": combined_context,
        "layer_names": layer_names,
        "raw_data": all_layer_data
    }


def get_rag_chain(db: Session):
    """
    Create a RAG chain for layer-based queries.

    Args:
        db: Database session for fetching layers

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
        k: int = 3
) -> Dict[str, Any]:
    """
    Query the RAG system and return answer with metadata.

    Args:
        question: User's question
        chat_history: Previous conversation messages
        db: Database session
        k: Number of layers to retrieve

    Returns:
        Dictionary with 'answer', 'layer_names', and 'data_summary'
    """
    # Get layer info first
    layer_info = _retrieve_and_fetch_layers({
        "input": question,
        "db": db,
        "k": k
    })

    # Get the RAG chain
    chain = get_rag_chain(db)

    # Execute chain
    answer = chain.invoke({
        "input": question,
        "chat_history": chat_history,
        "db": db,
        "k": k
    })

    # Create data summary
    data_summary = {}
    if "data" in layer_info["raw_data"]:
        for layer_name in layer_info["layer_names"]:
            records = layer_info["raw_data"].get("data", {}).get(layer_name, [])
            data_summary[layer_name] = {
                "total_records": len(records),
                "retrieved_at": datetime.utcnow().isoformat()
            }

    return {
        "answer": answer,
        "layer_names": layer_info["layer_names"],
        "data_summary": data_summary,
        "raw_data": layer_info["raw_data"]  # Include for reference
    }