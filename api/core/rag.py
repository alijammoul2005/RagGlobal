from langchain_core.documents import Document
from api.core.database import get_vector_store
from sqlalchemy.orm import Session
from api.models.model import Layer
import requests
import logging
from datetime import datetime
from typing import List, Dict, Any


def _get_project_layers_from_api(project_id: int = 700) -> List[str]:
    """
    Get the list of layer names available for a specific project from the API.
    These are the ONLY layers that can be queried for data in that project.
    """
    try:
        url = f"https://rndapi.inframappa.com/api/integrations/ai/layers/{project_id}"
        print(f"→ Fetching available layers for project {project_id} from API: {url}")
        
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        data = response.json()
        print(f"✓ API Response status: {response.status_code}")
        
        if isinstance(data, list):
            layer_names = [layer.get("layerName") for layer in data if layer.get("layerName")]
            print(f"✓ Retrieved {len(layer_names)} layers for project {project_id}")
            print(f"  Sample: {layer_names[:5]}")
            return layer_names
        
        print(f"Unexpected API response format: {type(data)}")
        return []
        
    except requests.RequestException as e:
        print(f"Error fetching project layers from API: {e}")
        return []
    except Exception as e:
        print(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return []


def _format_chat_history(chat_history):
    """Convert chat history list to formatted string."""
    if not chat_history:
        return ""
    formatted = []
    for msg in chat_history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        formatted.append(f"{role}: {msg.get('content', '')}")
    return "\n".join(formatted)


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
            
            if "invalid or not available" in error_response.lower():
                print(f"  ⚠️ Some layers are invalid. Attempting to extract valid layers...")
                 
                import json as json_lib
                try:
                    error_data = json_lib.loads(error_response)
                    error_msg  = error_data.get("resultMessage", "")
                    if ":" in error_msg:
                        invalid_str    = error_msg.split(":")[-1].strip()
                        invalid_layers = [l.strip() for l in invalid_str.split(",")]
                        valid_layers   = [l for l in layer_names if l not in invalid_layers]
                        
                        if valid_layers:
                            print(f"Retrying with valid layers: {valid_layers}")
                            payload["layers"] = valid_layers
                            response          = requests.post(url, json=payload, timeout=30)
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
        print(f"Successfully fetched data")
        print(f"Response keys: {data.keys()}")

        return data

    except requests.exceptions.RequestException as e:
        print(f"Error fetching layer data: {e}")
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
    
    Process:
    1. Get list of layers AVAILABLE IN THE PROJECT from the API
    2. Filter vectorstore to only search within those project layers
    3. Find semantic matches for the user's query
    4. Fetch detailed data from the API for those matches

    Args:
        input_data: Dictionary containing:
            - 'input': Query string
            - 'db': Database session
            - 'k': Number of layers to retrieve 
            - 'project_id': Project ID for filtering (default: 700)
            - 'layer_names': Optional pre-filtered list of layer names

    Returns:
        Dictionary with context, layer_names, and raw_data
    """
    query          = input_data["input"]
    db             = input_data["db"]
    k              = input_data.get("k", 20) 
    project_id     = input_data.get("project_id", 700)
    layer_names    = input_data.get("layer_names")
    

    vector_store = get_vector_store()
    
    if layer_names is None:
        layer_names = _get_project_layers_from_api(project_id)
    
    search_kwargs = {"k": k}
    if layer_names:
        print(f"Filtering vectorstore by {len(layer_names)} layers available in project {project_id}")
        print(f"Layer names: {layer_names[:5]}{'...' if len(layer_names) > 5 else ''}")

        try:
            search_kwargs["filter"] = {"layerName": {"$in": layer_names}}
        except Exception as e:
            print(f"Failed to set filter: {e}, searching without filter")
    else:
        print(f" No layers available for project {project_id}, searching all layers")
    
    retriever = vector_store.as_retriever(search_kwargs=search_kwargs)

    relevant_docs = retriever.invoke(query)
    
    print(f"\nQuery: {query}")
    print(f" Retrieved {len(relevant_docs)} documents from vector store")
    for i, doc in enumerate(relevant_docs):
        print(f"  Doc {i+1}: {doc.metadata}")

    if not relevant_docs:
        return {
            "context": "No relevant layers found for this query.",
            "layer_names": [],
            "raw_data": {}
        }


    layer_names = [doc.metadata.get("layerName") for doc in relevant_docs if doc.metadata.get("layerName")]
    
    # Remove duplicates while preserving order
    seen = set()
    unique_layer_names = []
    for name in layer_names:
        if name not in seen:
            seen.add(name)
            unique_layer_names.append(name)
    layer_names = unique_layer_names
    
    print(f"Extracted layer names: {layer_names}")

    print(f"\nRetrieved {len(layer_names)} relevant layers: {layer_names}")

    # Fetch data for all layers at once using batch API
    all_layer_data = _fetch_layer_data_batch(layer_names, project_id)
    
    print(f"API Response keys: {all_layer_data.keys() if all_layer_data else 'Empty'}")
    if all_layer_data and "data" in all_layer_data:
        print(f"Data keys: {all_layer_data['data'].keys() if isinstance(all_layer_data['data'], dict) else 'List'}")
    
    formatted_contexts = []
    
    if all_layer_data and "data" in all_layer_data:

        for layer_name in layer_names:
            try:
                formatted_context = _format_layer_data(all_layer_data, layer_name)
                print(f"Formatted context for {layer_name}: {len(formatted_context)} chars")
                formatted_contexts.append(formatted_context)
            except Exception as e:
                print(f" Error formatting context for {layer_name}: {e}")

    combined_context = "\n\n".join(formatted_contexts) if formatted_contexts else "No data retrieved from layers."
    
   
    if not combined_context or combined_context == "No data retrieved from layers.":
        print(f"⚠ No formatted data available, using layer names as fallback")
        combined_context = f"Found relevant layers: {', '.join(layer_names) if layer_names else 'None'}\nNote: Unable to fetch detailed data from API at this time."
    
    print(f"✅ Final context length: {len(combined_context)}")

    return {
        "context": combined_context,
        "layer_names": layer_names,
        "raw_data": all_layer_data
    }


#no actual use of this function yet, but can be called by agents to get data with metadata
def query_with_metadata(
        question: str,
        chat_history: List[Dict[str, str]],
        db: Session,
        k: int = 20,
        project_id: int = 700
) -> Dict[str, Any]:
    """
    Query the RAG system using ReAct agent and return answer with metadata.
    
    The agent decides whether to use the RAG tool based on the question.

    Args:
        question: User's question
        chat_history: Previous conversation messages
        db: Database session
        k: Number of layers to retrieve (default: 20)
        project_id: Project ID for filtering (default: 700)

    Returns:
        Dictionary with 'answer', 'layer_names', and 'data_summary'
    """
    from agent_system.tools.rag_tool import create_rag_tool
    from agent_system.agents.react_agent import ReActAgent
    
    rag_tool = create_rag_tool(k=k, project_id=project_id)
    agent = ReActAgent(tools=[rag_tool], k=k, project_id=project_id)
    answer = agent.process(question=question, chat_history=chat_history)

    try:
        layer_info = _retrieve_and_fetch_layers({
            "input": question,
            "db": db,
            "k": k,
            "project_id": project_id
        })
    except Exception as e:
        print(f"Could not retrieve layer info for metadata: {e}")
        layer_info = {"layer_names": [], "raw_data": {}}

    data_summary = {}
    if "data" in layer_info.get("raw_data", {}):
        for layer_name in layer_info.get("layer_names", []):
            records = layer_info["raw_data"].get("data", {}).get(layer_name, [])
            data_summary[layer_name] = {
                "total_records": len(records),
                "retrieved_at": datetime.utcnow().isoformat()
            }

    return {
        "answer": answer,
        "layer_names": layer_info.get("layer_names", []),
        "data_summary": data_summary,
        "raw_data": layer_info.get("raw_data", {})
    }