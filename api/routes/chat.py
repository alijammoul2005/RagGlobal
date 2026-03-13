from fastapi import APIRouter, Depends, HTTPException, status
from requests import request, session
from sqlalchemy.orm import Session
from typing import List, Dict
from datetime import datetime
from fastapi.responses import StreamingResponse
import json
from api.core.rag import query_with_metadata
from agent_system.agents.react_agent import ReActAgent
from agent_system.tools.rag_tool import create_rag_tool
from api.models.model import User, ChatSession, ChatMessage
from api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionWithMessages,
    ChatHistoryResponse
)
from api.dependencies import get_current_user, get_db
from agent_system.tools.rag_tool import db_context

router = APIRouter(prefix="/chat", tags=["Chat"])

# Cache to store agent instances per session and project
# Key: (session_id, project_id), Value: ReActAgent
_agent_cache: Dict[tuple, ReActAgent] = {}


@router.post("/")
async def chat_agent_stream(
    request:      ChatRequest,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    """
    Chat endpoint with streaming response (Server-Sent Events).
    
    - **question**: User's question about infrastructure layers
    - **session_id**: (Optional) Existing session ID, creates new if not provided
    - **project_id**: (Required) Project ID for filtering layers
    
    Returns tokens as Server-Sent Events stream.
    """
    
    if request.session_id is not None and request.session_id > 0:
        session = db.query(ChatSession).filter(
            ChatSession.id      == request.session_id,
            ChatSession.user_id == current_user.id
        ).first()
        if not session:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail      = f"Chat session {request.session_id} not found or does not belong to you"
            )
    else:
        session = ChatSession(
            user_id = current_user.id,
            title   = request.question[:100] if len(request.question) > 100 else request.question
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Get chat history
    previous_messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id
    ).order_by(ChatMessage.timestamp.asc()).all()

    chat_history = [{"role": msg.role, "content": msg.content} for msg in previous_messages]

    user_message = ChatMessage(
        session_id = session.id,
        role       = "user",
        content=request.question
    )
    db.add(user_message)
    db.commit()

    # Get or create agent for this session and project
    cache_key = (session.id, request.project_id)
    if cache_key not in _agent_cache:
        rag_tool = create_rag_tool(k=20, project_id=request.project_id)
        _agent_cache[cache_key] = ReActAgent(tools=[rag_tool], k=20, project_id=request.project_id)
    agent = _agent_cache[cache_key]
    
    async def generate():
        db_context.set(db)
        full_answer = ""
        try:
            async for token in agent.astream(
                question     = request.question,
                chat_history = chat_history
            ):
                full_answer += token
                
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"    

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

        finally:
            if full_answer:
                assistant_message = ChatMessage(
                    session_id    = session.id,
                    role          ="assistant",
                    content       = full_answer
                )
                db.add(assistant_message)
                session.updated_at = datetime.utcnow()
                db.commit()
        yield f"event: final\ndata: {json.dumps({'done': True, 'session_id': session.id})}\n\n"
    return StreamingResponse(generate(), media_type="text/event-stream")


@router.post("/sync", response_model=ChatResponse)
async def chat_agent_sync(
    request:      ChatRequest,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    """
    Chat endpoint that returns the full response immediately (non-streaming).
    
    - **question**: User's question about infrastructure layers
    - **session_id**: (Optional) Existing session ID, creates new if not provided
    - **project_id**: (Required) Project ID for filtering layers
    
    Returns the complete answer in one response instead of streaming tokens.
    """
    
    # Load or create chat session
    if request.session_id is not None and request.session_id > 0:
        session = db.query(ChatSession).filter(
            ChatSession.id      == request.session_id,
            ChatSession.user_id == current_user.id
        ).first()
        if not session:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail      = f"Chat session {request.session_id} not found or does not belong to you"
            )
    else:
        session = ChatSession(
            user_id = current_user.id,
            title   = request.question[:100] if len(request.question) > 100 else request.question
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Get chat history
    previous_messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id
    ).order_by(ChatMessage.timestamp.asc()).all()

    chat_history = [{"role": msg.role, "content": msg.content} for msg in previous_messages]

    # Create user message
    user_message = ChatMessage(
        session_id = session.id,
        role       = "user",
        content    = request.question
    ) 
    db.add(user_message)
    db.commit()

    # Get or create agent for this session and project
    cache_key = (session.id, request.project_id)
    if cache_key not in _agent_cache:
        rag_tool = create_rag_tool(k=20, project_id=request.project_id)
        _agent_cache[cache_key] = ReActAgent(tools=[rag_tool], k=20, project_id=request.project_id)
    agent = _agent_cache[cache_key]
    
    # Process question and collect full response
    db_context.set(db)
    full_answer = ""
    
    try:
        async for token in agent.astream(
            question     = request.question,
            chat_history = chat_history
        ):
            full_answer += token
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing question: {str(e)}"
        )
    
    # Save assistant response
    assistant_message = ChatMessage(
        session_id = session.id,
        role       = "assistant",
        content    = full_answer
    )
    db.add(assistant_message)
    session.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(assistant_message)
    
    return ChatResponse(
        answer=full_answer,
        session_id=session.id,
        message_id=assistant_message.id,
        created_at=assistant_message.timestamp
    )


@router.post("/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    session_data: ChatSessionCreate,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    """
    Create a new chat session.
    
    - **title**: (Optional) Custom title for the session
    """
    new_session = ChatSession(
        user_id = current_user.id,
        title   = session_data.title or "New Chat"
    )

    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    return new_session


@router.get("/sessions", response_model=ChatHistoryResponse)
async def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0
):
    """
    Get all chat sessions for the current user.
    
    - **limit**: Maximum number of sessions to return (default 50)
    - **offset**: Number of sessions to skip (for pagination)
    """
    # Get total count
    total = db.query(ChatSession).filter(
        ChatSession.user_id == current_user.id
    ).count()
    
    # Get sessions ordered by most recent first
    sessions = db.query(ChatSession).filter(
        ChatSession.user_id == current_user.id
    ).order_by(
        ChatSession.updated_at.desc()
    ).limit(limit).offset(offset).all()
    
    return ChatHistoryResponse(
        sessions=sessions,
        total=total
    )


@router.get("/sessions/{session_id}", response_model=ChatSessionWithMessages)
async def get_session_with_messages(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session        = Depends(get_db)
):
    """
    Get a specific chat session with full message history.
    
    - **session_id**: ID of the chat session
    """
    session = db.query(ChatSession).filter(
        ChatSession.id      == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    # Get all messages for this session ordered chronologically
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.timestamp.asc()).all()
    
    return ChatSessionWithMessages(
        id=session.id,
        session_id=session.session_id,
        user_id=session.user_id,
        document_id=session.document_id,
        title=session.title,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=messages
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a chat session and all its messages.
    
    - **session_id**: ID of the chat session to delete
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    # Delete all messages in the session (cascade should handle this automatically)
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    
    # Delete the session
    db.delete(session)
    db.commit()
    
    # Remove all agents from cache for this session (across all projects)
    cache_keys_to_delete = [key for key in _agent_cache.keys() if key[0] == session_id]
    for key in cache_keys_to_delete:
        del _agent_cache[key]
    
    return None


@router.patch("/sessions/{session_id}/title", response_model=ChatSessionResponse)
async def update_session_title(
    session_id: int,
    title: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update the title of a chat session.
    
    - **session_id**: ID of the chat session
    - **title**: New title for the session
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    session.title = title[:200]  # Limit to 200 chars
    session.updated_at = datetime.utcnow()
    
    db.commit()
    db.refresh(session)
    
    return session


