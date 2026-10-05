"""
Chain-of-Thought Reasoning Module

This module enables Daniel to show step-by-step thinking and reasoning.
Makes the AI's decision-making process transparent and explainable.
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger("reasoning")


@dataclass
class ThoughtStep:
    """A single step in the reasoning chain"""
    step_number: int
    thought: str
    action: Optional[str] = None
    observation: Optional[str] = None
    timestamp: str = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "step": self.step_number,
            "thought": self.thought,
            "action": self.action,
            "observation": self.observation,
            "timestamp": self.timestamp
        }


class ReasoningChain:
    """Manages a chain of reasoning steps"""
    
    def __init__(self, query: str):
        self.query = query
        self.steps: List[ThoughtStep] = []
        self.conclusion: Optional[str] = None
        self.started_at = datetime.now().isoformat()
        self.completed_at: Optional[str] = None
    
    def add_thought(self, thought: str) -> ThoughtStep:
        """Add a thinking step"""
        step = ThoughtStep(
            step_number=len(self.steps) + 1,
            thought=thought
        )
        self.steps.append(step)
        logger.debug(f"Thought {step.step_number}: {thought}")
        return step
    
    def add_action(self, action: str, step: Optional[ThoughtStep] = None):
        """Add an action to the last or specified step"""
        target_step = step or self.steps[-1] if self.steps else None
        if target_step:
            target_step.action = action
            logger.debug(f"Action {target_step.step_number}: {action}")
    
    def add_observation(self, observation: str, step: Optional[ThoughtStep] = None):
        """Add an observation to the last or specified step"""
        target_step = step or self.steps[-1] if self.steps else None
        if target_step:
            target_step.observation = observation
            logger.debug(f"Observation {target_step.step_number}: {observation[:100]}...")
    
    def conclude(self, conclusion: str):
        """Finalize the reasoning chain with a conclusion"""
        self.conclusion = conclusion
        self.completed_at = datetime.now().isoformat()
        logger.info(f"Reasoning complete: {len(self.steps)} steps")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "query": self.query,
            "steps": [step.to_dict() for step in self.steps],
            "conclusion": self.conclusion,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_steps": len(self.steps)
        }
    
    def format_for_display(self, include_thoughts: bool = True) -> str:
        """Format the reasoning chain for human-readable display"""
        lines = []
        
        if include_thoughts and self.steps:
            lines.append("🤔 **My Thinking Process:**\n")
            
            for step in self.steps:
                lines.append(f"**Step {step.step_number}:** {step.thought}")
                
                if step.action:
                    lines.append(f"  → *Action:* {step.action}")
                
                if step.observation:
                    obs_preview = step.observation[:150] + "..." if len(step.observation) > 150 else step.observation
                    lines.append(f"  → *Result:* {obs_preview}")
                
                lines.append("")  # Blank line between steps
            
            lines.append("---\n")
        
        if self.conclusion:
            lines.append(f"**Answer:** {self.conclusion}")
        
        return "\n".join(lines)
    
    def format_concise(self) -> str:
        """Format just the conclusion with minimal reasoning context"""
        if not self.conclusion:
            return "Processing..."
        
        # If there are key steps, show a brief summary
        if len(self.steps) > 2:
            summary = f"(Analyzed {len(self.steps)} aspects) "
        else:
            summary = ""
        
        return f"{summary}{self.conclusion}"


def create_reasoning_chain(query: str) -> ReasoningChain:
    """Factory function to create a new reasoning chain"""
    return ReasoningChain(query)


def format_with_reasoning(
    base_response: str,
    reasoning_chain: Optional[ReasoningChain],
    show_thoughts: bool = True
) -> str:
    """
    Combine base response with reasoning chain
    
    Args:
        base_response: The main response text
        reasoning_chain: Optional reasoning chain to include
        show_thoughts: Whether to show detailed thought process
    
    Returns:
        Formatted response with optional reasoning
    """
    if not reasoning_chain or not show_thoughts:
        return base_response
    
    # If chain has steps, prepend the reasoning
    if reasoning_chain.steps:
        reasoning_text = reasoning_chain.format_for_display(include_thoughts=True)
        return f"{reasoning_text}\n{base_response}"
    
    return base_response


# Example usage for orchestrator
def demonstrate_reasoning():
    """Example of how to use the reasoning chain"""
    chain = create_reasoning_chain("Where can I buy ethernet cables?")
    
    # Step 1: Understand the query
    chain.add_thought("User is looking for ethernet cable retailers")
    chain.add_action("Identify query type: shopping/location")
    chain.add_observation("This is a shopping query requiring location-based search")
    
    # Step 2: Determine approach
    chain.add_thought("Need to find nearby electronics stores")
    chain.add_action("Get user's current location")
    chain.add_observation("Location: New York, NY")
    
    # Step 3: Execute search
    chain.add_thought("Searching for electronics stores in the area")
    chain.add_action("find_places('ethernet cables store', 'New York')")
    chain.add_observation("Found 5 stores: Best Buy, Micro Center, B&H Photo, etc.")
    
    # Step 4: Conclude
    chain.conclude("Here are the nearby stores where you can buy ethernet cables: Best Buy (0.5 mi), Micro Center (1.2 mi), ...")
    
    # Display
    print(chain.format_for_display())
    print("\n---\nConcise version:")
    print(chain.format_concise())


if __name__ == "__main__":
    demonstrate_reasoning()
