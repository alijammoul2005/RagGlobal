"""
ReAct (Reasoning + Acting) Agent implementation.
"""
from typing import Dict, Any, List
from datetime import datetime
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, AIMessage
from sqlalchemy.orm import Session


class ReActAgent:
    """ReAct Agent for reasoning and acting with tools."""
    
    agent_type = "react"
    
    def __init__(
        self,
        tools: List = None,
        k: int = 5,
        project_id: int = 700,
        name: str = "ReActAgent",
        model: str = "gpt-4o",
        temperature: float = 0.1
    ):
        """
        Initialize ReAct Agent.
        
        Args:
            tools: List of langchain tools to use
            k: Number of layers to retrieve per query
            project_id: Project ID for filtering GIS layers
            name: Agent name
            model: LLM model to use
            temperature: Model temperature
        """
        self.name = name
        self.created_at = datetime.utcnow()
        self.agent_type = "react"
        self.tools = tools or []
        self.k = k
        self.project_id = project_id
        self.model = model
        self.temperature = temperature
        self.llm = ChatOpenAI(model=model, temperature=temperature,  streaming=True)
        self.agent = None
    
    def _setup_agent(self) -> None:
        """Setup the ReAct agent with LangGraph."""
        
        if not self.tools:
            raise ValueError("No tools provided for agent")
        
        self.agent = create_agent(
        model=self.llm,
        tools=self.tools
    )
    
    def process(
        self,
        question: str,
        chat_history: List[Dict[str, str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Process a question using ReAct reasoning.
        
        Args:
            question: User's question
            chat_history: Previous conversation messages
            **kwargs: Additional arguments (e.g., k for retrieval limit)
            
        Returns:
            Dictionary with answer and metadata
        """
        try:

            if self.agent is None:
                self._setup_agent()
            
            k = kwargs.get('k', self.k)
            project_id = kwargs.get('project_id', self.project_id)
            
            messages = []
            if chat_history:
                for msg in chat_history:
                    if msg.get("role") == "user":
                        messages.append(HumanMessage(content=msg.get("content", "")))
                    else:
                        messages.append(AIMessage(content=msg.get("content", "")))
            
            question_with_context = f"{question}\n\n[System: Using k={k}, project_id={project_id}]"
            messages.append(HumanMessage(content=question_with_context))
            
            response = self.agent.invoke({
                "messages": messages,
                "k": k,
                "project_id": project_id
            })
            
            
            if isinstance(response, dict) and "messages" in response:
                final_messages = response["messages"]
                answer         = final_messages[-1].content if final_messages else ""
            else:
                answer = str(response)
            
            return {
                "answer": answer,
                "agent_type": self.agent_type,
                "tools_used": [tool.name if hasattr(tool, 'name') else str(tool) for tool in self.tools],
                "timestamp": datetime.utcnow().isoformat(),
                "success": True,
                "k": k,
                "project_id": project_id
            }
            
        except Exception as e:
            return {
                "answer": f"Error processing query: {str(e)}",
                "agent_type": self.agent_type,
                "tools_used": [],
                "timestamp": datetime.utcnow().isoformat(),
                "success": False,
                "error": str(e)
            }
    async def astream(
        self,
        question: str,
        chat_history: List[Dict[str, str]] = None,
        **kwargs
    ):
        if self.agent is None:
            self._setup_agent()

        k = kwargs.get('k', self.k)
        project_id = kwargs.get('project_id', self.project_id)

        messages = []
        if chat_history:
            for msg in chat_history:
                if msg.get("role") == "user":
                    messages.append(HumanMessage(content=msg.get("content", "")))
                else:
                    messages.append(AIMessage(content=msg.get("content", "")))

        question_with_context = f"{question}\n\n[System: Using k={k}, project_id={project_id}]"
        messages.append(HumanMessage(content=question_with_context))

        async for chunk in self.agent.astream(
            {
                "messages"  : messages,
                "k"         : k,
                "project_id": project_id
            },
            stream_mode="messages"  # token-level streaming
        ):
           
            if isinstance(chunk, tuple):
                message_chunk, metadata = chunk
               
                if (
                    hasattr(message_chunk, "content")
                    and message_chunk.content
                    and not message_chunk.additional_kwargs.get("tool_calls")
                    and message_chunk.type != "tool"
                ):
                    yield message_chunk.content