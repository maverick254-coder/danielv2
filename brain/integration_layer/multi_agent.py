"""
Multi-Agent System for Daniel AI

This module enables Daniel to delegate specialized tasks to other AI agents.
Each agent is an expert in a specific domain and can be called when needed.
"""

import logging
from typing import Dict, Any, Optional, List
from brain.core_intelligence_layer.llm_interface import ask_ollama

logger = logging.getLogger("multi_agent")


class SpecializedAgent:
    """Base class for specialized AI agents"""
    
    def __init__(self, name: str, expertise: str, system_prompt: str):
        self.name = name
        self.expertise = expertise
        self.system_prompt = system_prompt
    
    def execute(self, task: str, context: Optional[Dict[str, Any]] = None) -> str:
        """Execute a task with this specialized agent"""
        try:
            # Build specialized prompt
            full_prompt = f"{self.system_prompt}\n\nTask: {task}"
            
            if context:
                full_prompt += f"\n\nContext: {context}"
            
            # Use the LLM with specialized system prompt
            response = ask_ollama(full_prompt)
            
            logger.info(f"Agent {self.name} completed task: {task[:50]}...")
            return response
        except Exception as e:
            logger.error(f"Agent {self.name} failed: {e}")
            return f"Agent {self.name} encountered an error: {str(e)}"


class AgentCoordinator:
    """Coordinates multiple specialized agents"""
    
    def __init__(self):
        self.agents: Dict[str, SpecializedAgent] = {}
        self._initialize_agents()
    
    def _initialize_agents(self):
        """Initialize all specialized agents"""
        
        # Research Agent - Expert at finding and synthesizing information
        self.agents["research"] = SpecializedAgent(
            name="Research Agent",
            expertise="information_gathering, web_search, fact_checking",
            system_prompt="""You are a Research Agent specialized in finding and synthesizing information.
Your expertise includes:
- Conducting thorough web searches
- Fact-checking and verification
- Summarizing research findings
- Identifying credible sources

Provide concise, accurate, and well-sourced information. Always cite sources when possible."""
        )
        
        # Location Agent - Expert at location-based queries
        self.agents["location"] = SpecializedAgent(
            name="Location Agent",
            expertise="maps, directions, places, geography",
            system_prompt="""You are a Location Agent specialized in geographic and location-based queries.
Your expertise includes:
- Finding places and businesses
- Providing directions and navigation
- Geographic information
- Local recommendations

Provide clear, actionable location information. Include specific addresses and coordinates when relevant."""
        )
        
        # Code Agent - Expert at programming and technical tasks
        self.agents["code"] = SpecializedAgent(
            name="Code Agent",
            expertise="programming, debugging, code_review, technical_solutions",
            system_prompt="""You are a Code Agent specialized in programming and technical problem-solving.
Your expertise includes:
- Writing clean, efficient code
- Debugging and troubleshooting
- Code review and optimization
- Technical architecture

Provide working code with explanations. Follow best practices and include error handling."""
        )
        
        # Data Agent - Expert at data analysis and calculations
        self.agents["data"] = SpecializedAgent(
            name="Data Agent",
            expertise="data_analysis, calculations, statistics, visualization",
            system_prompt="""You are a Data Agent specialized in data analysis and numerical computation.
Your expertise includes:
- Mathematical calculations
- Statistical analysis
- Data interpretation
- Pattern recognition

Provide accurate calculations with clear explanations. Show your work step-by-step."""
        )
        
        # Creative Agent - Expert at creative tasks
        self.agents["creative"] = SpecializedAgent(
            name="Creative Agent",
            expertise="writing, brainstorming, storytelling, design",
            system_prompt="""You are a Creative Agent specialized in creative and generative tasks.
Your expertise includes:
- Creative writing and storytelling
- Brainstorming and ideation
- Content creation
- Design suggestions

Be imaginative and engaging while staying helpful and relevant."""
        )
        
        logger.info(f"Initialized {len(self.agents)} specialized agents")
    
    def delegate_task(self, task: str, agent_type: Optional[str] = None, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Delegate a task to a specialized agent
        
        Args:
            task: The task to complete
            agent_type: Specific agent to use (research, location, code, data, creative)
                       If None, will auto-select based on task
            context: Additional context for the task
        
        Returns:
            Dict with agent response and metadata
        """
        try:
            # Auto-select agent if not specified
            if not agent_type:
                agent_type = self._select_agent(task)
            
            if agent_type not in self.agents:
                return {
                    "error": f"Unknown agent type: {agent_type}",
                    "available_agents": list(self.agents.keys())
                }
            
            agent = self.agents[agent_type]
            logger.info(f"Delegating to {agent.name}: {task[:50]}...")
            
            response = agent.execute(task, context)
            
            return {
                "agent": agent.name,
                "agent_type": agent_type,
                "task": task,
                "response": response,
                "success": True
            }
        except Exception as e:
            logger.error(f"Delegation failed: {e}")
            return {
                "error": str(e),
                "task": task,
                "success": False
            }
    
    def _select_agent(self, task: str) -> str:
        """
        Auto-select the best agent for a task based on keywords
        """
        task_lower = task.lower()
        
        # Location keywords
        if any(word in task_lower for word in ["where", "directions", "map", "find place", "near me", "location", "address", "navigate", "route"]):
            return "location"
        
        # Code keywords
        if any(word in task_lower for word in ["code", "program", "debug", "function", "script", "api", "algorithm", "python", "javascript"]):
            return "code"
        
        # Data/calculation keywords
        if any(word in task_lower for word in ["calculate", "math", "statistics", "data", "analyze", "count", "sum", "average", "percentage"]):
            return "data"
        
        # Creative keywords
        if any(word in task_lower for word in ["write", "story", "creative", "brainstorm", "idea", "design", "poem", "letter"]):
            return "creative"
        
        # Default to research for everything else
        return "research"
    
    def list_agents(self) -> List[Dict[str, str]]:
        """List all available agents and their expertise"""
        return [
            {
                "name": agent.name,
                "type": agent_type,
                "expertise": agent.expertise
            }
            for agent_type, agent in self.agents.items()
        ]


# Global coordinator instance
_coordinator = None

def get_coordinator() -> AgentCoordinator:
    """Get or create the global agent coordinator"""
    global _coordinator
    if _coordinator is None:
        _coordinator = AgentCoordinator()
    return _coordinator


def delegate_to_agent(task: str, agent_type: Optional[str] = None, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Convenience function to delegate a task to a specialized agent
    
    Example usage:
        result = delegate_to_agent("Find coffee shops near Times Square", agent_type="location")
        result = delegate_to_agent("Calculate compound interest", agent_type="data")
        result = delegate_to_agent("Write a function to sort a list")  # Auto-selects code agent
    """
    coordinator = get_coordinator()
    return coordinator.delegate_task(task, agent_type, context)
