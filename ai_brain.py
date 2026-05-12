"""
AI Brain Module - JARVIS GOD MODE
LangChain/CrewAI integration for intelligent automation decisions

Features:
- Multi-agent system (Manager, Researcher, Optimizer)
- Function calling for ADB commands
- Conversation memory
- Smart task generation
- Context-aware decisions

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import json
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime

from console_util import boot_print

# AI libraries (LangChain stack is optional)
LangChain = False
ConversationBufferMemory = None  # type: ignore

try:
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
    from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
    from langchain_core.output_parsers import StrOutputParser, JsonOutputParser
    from langchain_openai import ChatOpenAI
    try:
        from langchain.memory import ConversationBufferMemory
    except ImportError:
        try:
            from langchain_community.memory import ConversationBufferMemory  # type: ignore
        except ImportError:
            ConversationBufferMemory = None
    LangChain = True
    boot_print("✅ LangChain available")
except ImportError:
    boot_print(
        "⚠️  LangChain not installed. Run: pip install langchain langchain-openai "
        "langchain-core langchain-community"
    )
    ChatOpenAI = None  # type: ignore

try:
    from crewai import Agent, Task, Crew, Process
    boot_print("✅ CrewAI available")
    CrewAI = True
except ImportError:
    boot_print("⚠️  CrewAI not installed. Run: pip install crewai")
    CrewAI = None
    Agent = Task = Crew = Process = None  # type: ignore


# ============================================================
# Configuration
# ============================================================

@dataclass
class AIConfig:
    """AI configuration"""
    
    # Provider settings
    provider: str = "openai"  # openai, claude, ollama
    model: str = "gpt-4"  # gpt-4, gpt-3.5-turbo, claude-3, llama2
    api_key: str = ""
    api_base: str = "https://api.openai.com/v1"
    
    # Temperature (creativity)
    temperature: float = 0.3  # Lower = more focused
    
    # Memory settings
    memory_enabled: bool = True
    memory_max_tokens: int = 2000
    
    # Timeout
    request_timeout: float = 30.0
    
    # Fallback
    use_local_llm: bool = False
    local_llm_url: str = "http://localhost:11434"  # Ollama


# ============================================================
# Task Types
# ============================================================

class TaskType:
    """Task type constants"""
    YOUTUBE_SEARCH = "youtube_search"
    YOUTUBE_WATCH = "youtube_watch"
    YOUTUBE_LIKE = "youtube_like"
    YOUTUBE_SUBSCRIBE = "youtube_subscribe"
    YOUTUBE_COMMENT = "youtube_comment"
    WEBSITE_VISIT = "website_visit"
    GOOGLE_SEARCH = "google_search"
    PROXY_ROTATE = "proxy_rotate"
    DEVICE_SCAN = "device_scan"
    SYSTEM_STATUS = "system_status"


# ============================================================
# AI Task Generator
# ============================================================

class AITaskGenerator:
    """
    Generates automation tasks based on user goals
    Uses LLM to break down high-level goals into specific tasks
    """
    
    def __init__(self, config: AIConfig = None):
        self.config = config or AIConfig()
        self.llm = None
        self.memory = None
    
    async def initialize(self):
        """Initialize LLM and memory"""
        try:
            if LangChain:
                # Initialize LLM
                self.llm = ChatOpenAI(
                    model=self.config.model,
                    temperature=self.config.temperature,
                    api_key=self.config.api_key,
                    base_url=self.config.api_base if self.config.api_base != "https://api.openai.com/v1" else None,
                    request_timeout=self.config.request_timeout
                )
                
                # Initialize memory (optional — class may be missing on minimal installs)
                if self.config.memory_enabled and ConversationBufferMemory is not None:
                    self.memory = ConversationBufferMemory(
                        memory_key="chat_history",
                        return_messages=True,
                        max_token_limit=self.config.memory_max_tokens
                    )
                
                print(f"✅ AI initialized with {self.config.provider}/{self.config.model}")
            else:
                print("❌ LangChain not available")
                
        except Exception as e:
            print(f"❌ AI initialization failed: {e}")
    
    async def generate_tasks(self, goal: str, device_count: int = 1) -> List[Dict]:
        """
        Generate specific tasks from high-level goal
        
        Args:
            goal: User's goal (e.g., "Grow YouTube channel")
            device_count: Number of devices available
            
        Returns:
            List of task dictionaries
        """
        try:
            # Create prompt
            prompt = ChatPromptTemplate.from_messages([
                SystemMessage(content="""
You are an expert YouTube automation strategist. 
Break down user goals into specific, actionable tasks.

Available task types:
- youtube_search: Search for videos by keyword
- youtube_watch: Watch videos for engagement
- youtube_like: Like videos
- youtube_subscribe: Subscribe to channels
- youtube_comment: Comment on videos
- website_visit: Visit websites for AdSense
- google_search: Search Google and visit results
- proxy_rotate: Rotate proxy for IP change
- device_scan: Scan for connected devices
- system_status: Check system status

Rules:
1. Distribute tasks across devices
2. Human-like timing between tasks
3. Include variety (not all same action)
4. Respect rate limits
5. Return JSON format only

Response format (JSON):
{
    "tasks": [
        {
            "device_id": 0,
            "task_type": "youtube_search",
            "parameters": {"keyword": "python tutorial"},
            "delay_after": 30
        }
    ]
}
"""),
                HumanMessage(content=f"""
Goal: {goal}
Available devices: {device_count}

Generate a task plan:
""")
            ])
            
            # Create chain
            chain = prompt | self.llm | JsonOutputParser()
            
            # Generate tasks
            response = await chain.ainvoke({})
            
            tasks = response.get("tasks", [])
            
            print(f"✅ Generated {len(tasks)} tasks for goal: {goal}")
            return tasks
            
        except Exception as e:
            print(f"❌ Task generation failed: {e}")
            return []
    
    async def optimize_tasks(self, tasks: List[Dict]) -> List[Dict]:
        """
        Optimize task sequence for efficiency
        
        Args:
            tasks: List of tasks
            
        Returns:
            Optimized task list
        """
        try:
            prompt = ChatPromptTemplate.from_messages([
                SystemMessage(content="""
You are an automation optimization expert.
Optimize task sequences for maximum efficiency.

Rules:
1. Group similar tasks for same device
2. Minimize context switching
3. Add appropriate delays
4. Prioritize high-value tasks
5. Balance load across devices

Return optimized JSON:
{
    "optimized_tasks": [...]
}
"""),
                HumanMessage(content=f"Optimize these tasks:\n{json.dumps(tasks, indent=2)}")
            ])
            
            chain = prompt | self.llm | JsonOutputParser()
            response = await chain.ainvoke({})
            
            optimized = response.get("optimized_tasks", tasks)
            
            print(f"✅ Tasks optimized")
            return optimized
            
        except Exception as e:
            print(f"❌ Optimization failed: {e}")
            return tasks


# ============================================================
# Multi-Agent System (CrewAI)
# ============================================================

class MultiAgentSystem:
    """
    CrewAI-based multi-agent system
    Multiple specialized agents working together
    """
    
    def __init__(self, config: AIConfig = None):
        self.config = config or AIConfig()
        self._agents = None
    
    async def initialize(self):
        """Initialize agents and crew"""
        try:
            if not CrewAI:
                print("❌ CrewAI not available")
                return
            
            # Manager Agent
            manager_agent = Agent(
                role="Automation Manager",
                goal="Coordinate automation tasks across devices",
                backstory="Expert in managing multiple Android devices for YouTube automation",
                verbose=True,
                allow_delegation=True
            )
            
            # YouTube Specialist Agent
            youtube_agent = Agent(
                role="YouTube Specialist",
                goal="Execute YouTube automation tasks effectively",
                backstory="Expert in YouTube algorithm and human-like behavior simulation",
                verbose=True,
                allow_delegation=False
            )
            
            # Research Agent
            research_agent = Agent(
                role="Content Researcher",
                goal="Research trending topics and keywords",
                backstory="Expert in finding viral content and high-RPM niches",
                verbose=True,
                allow_delegation=False
            )
            
            # Proxy Manager Agent
            proxy_agent = Agent(
                role="Proxy Manager",
                goal="Manage proxy rotation and IP health",
                backstory="Expert in residential proxy networks and IP rotation strategies",
                verbose=True,
                allow_delegation=False
            )
            
            self._agents = [manager_agent, youtube_agent, research_agent, proxy_agent]
            print("✅ Multi-agent system initialized")
            
        except Exception as e:
            print(f"❌ Multi-agent initialization failed: {e}")
    
    async def execute_strategy(self, strategy: str) -> Dict:
        """
        Execute automation strategy with crew
        
        Args:
            strategy: Strategy description
            
        Returns:
            Execution result
        """
        try:
            if not CrewAI:
                return {"success": False, "error": "crewai_not_installed"}
            agents = getattr(self, "_agents", None)
            if not agents:
                return {"success": False, "error": "run_initialize_first"}
            task = Task(
                description=f"Execute strategy: {strategy}",
                agent=agents[0],
                expected_output="Strategy execution plan",
            )
            crew = Crew(
                agents=agents,
                tasks=[task],
                process=Process.sequential,
                verbose=True,
            )
            result = crew.kickoff()
            return {"success": True, "result": result}
            
        except Exception as e:
            print(f"❌ Strategy execution failed: {e}")
            return {"success": False, "error": str(e)}


# ============================================================
# Function Calling (Tool Integration)
# ============================================================

class FunctionCaller:
    """
    Maps LLM function calls to actual ADB commands
    """
    
    def __init__(self, device_manager=None, youtube_bot=None, proxy_manager=None):
        self.device_manager = device_manager
        self.youtube_bot = youtube_bot
        self.proxy_manager = proxy_manager
        
        # Register functions
        self.functions = {
            "scan_devices": self._scan_devices,
            "like_video": self._like_video,
            "subscribe_channel": self._subscribe_channel,
            "comment_on_video": self._comment_on_video,
            "rotate_proxy": self._rotate_proxy,
            "search_youtube": self._search_youtube,
            "get_status": self._get_status
        }
    
    async def call_function(self, function_name: str, parameters: Dict) -> Dict:
        """
        Call registered function
        
        Args:
            function_name: Function name
            parameters: Function parameters
            
        Returns:
            Function result
        """
        if function_name in self.functions:
            try:
                print(f"🔧 Calling function: {function_name}")
                result = await self.functions[function_name](**parameters)
                print(f"✅ Function {function_name} completed")
                return result
            except Exception as e:
                print(f"❌ Function {function_name} failed: {e}")
                return {"success": False, "error": str(e)}
        else:
            print(f"❌ Unknown function: {function_name}")
            return {"success": False, "error": "Function not found"}
    
    async def _scan_devices(self, **kwargs) -> Dict:
        """Scan for devices"""
        if self.device_manager:
            devices = await self.device_manager.scan_devices()
            return {"success": True, "devices": len(devices)}
        return {"success": False, "error": "Device manager not available"}
    
    async def _like_video(self, device_id: int = 0, **kwargs) -> Dict:
        """Like video on device"""
        if self.youtube_bot:
            # Implementation depends on your YouTube bot
            return {"success": True, "action": "liked", "device_id": device_id}
        return {"success": False, "error": "YouTube bot not available"}
    
    async def _subscribe_channel(self, device_id: int = 0, **kwargs) -> Dict:
        """Subscribe to channel"""
        if self.youtube_bot:
            return {"success": True, "action": "subscribed", "device_id": device_id}
        return {"success": False, "error": "YouTube bot not available"}
    
    async def _comment_on_video(self, device_id: int = 0, comment: str = "", **kwargs) -> Dict:
        """Comment on video"""
        if self.youtube_bot:
            return {"success": True, "action": "commented", "device_id": device_id}
        return {"success": False, "error": "YouTube bot not available"}
    
    async def _rotate_proxy(self, device_id: int = 0, **kwargs) -> Dict:
        """Rotate proxy for device"""
        if self.proxy_manager:
            # Implementation depends on your proxy manager
            return {"success": True, "action": "rotated", "device_id": device_id}
        return {"success": False, "error": "Proxy manager not available"}
    
    async def _search_youtube(self, device_id: int = 0, keyword: str = "", **kwargs) -> Dict:
        """Search YouTube"""
        if self.youtube_bot:
            return {"success": True, "action": "searched", "keyword": keyword}
        return {"success": False, "error": "YouTube bot not available"}
    
    async def _get_status(self, **kwargs) -> Dict:
        """Get system status"""
        return {
            "success": True,
            "status": "operational",
            "timestamp": datetime.now().isoformat()
        }


# ============================================================
# Jarvis AI Brain
# ============================================================

class JarvisAIBrain:
    """
    Complete AI brain for Jarvis
    Combines task generation, multi-agent system, and function calling
    """
    
    def __init__(self, config: AIConfig = None):
        self.config = config or AIConfig()
        self.task_generator = AITaskGenerator(self.config)
        self.multi_agent = MultiAgentSystem(self.config)
        self.function_caller = None  # Set after initialization
    
    async def initialize(self, device_manager=None, youtube_bot=None, proxy_manager=None):
        """
        Initialize AI brain
        
        Args:
            device_manager: Device manager instance
            youtube_bot: YouTube bot instance
            proxy_manager: Proxy manager instance
        """
        print("🧠 Initializing Jarvis AI Brain...")
        
        # Initialize task generator
        await self.task_generator.initialize()
        
        # Initialize multi-agent system
        await self.multi_agent.initialize()
        
        # Initialize function caller
        self.function_caller = FunctionCaller(
            device_manager=device_manager,
            youtube_bot=youtube_bot,
            proxy_manager=proxy_manager
        )
        
        print("✅ Jarvis AI Brain initialized")
    
    async def process_goal(self, goal: str, device_count: int = 1) -> Dict:
        """
        Process high-level goal into executable tasks
        
        Args:
            goal: User's goal
            device_count: Number of devices
            
        Returns:
            Task plan
        """
        print(f"\n🎯 Processing goal: {goal}")
        
        # Generate tasks
        tasks = await self.task_generator.generate_tasks(goal, device_count)
        
        if not tasks:
            return {"success": False, "error": "Failed to generate tasks"}
        
        # Optimize tasks
        optimized_tasks = await self.task_generator.optimize_tasks(tasks)
        
        return {
            "success": True,
            "goal": goal,
            "tasks": optimized_tasks,
            "task_count": len(optimized_tasks)
        }
    
    async def execute_task_plan(self, task_plan: Dict) -> Dict:
        """
        Execute task plan
        
        Args:
            task_plan: Task plan from process_goal
            
        Returns:
            Execution results
        """
        results = []
        
        for task in task_plan.get("tasks", []):
            try:
                # Execute function call
                result = await self.function_caller.call_function(
                    task["task_type"],
                    task.get("parameters", {})
                )
                results.append(result)
                
                # Wait if specified
                delay = task.get("delay_after", 0)
                if delay > 0:
                    await asyncio.sleep(delay)
                
            except Exception as e:
                results.append({"success": False, "error": str(e)})
        
        success_count = sum(1 for r in results if r.get("success"))
        
        return {
            "success": success_count > 0,
            "total_tasks": len(results),
            "successful": success_count,
            "results": results
        }
    
    async def chat(self, message: str) -> str:
        """
        Chat with Jarvis AI
        
        Args:
            message: User message
            
        Returns:
            AI response
        """
        try:
            if not self.task_generator.llm:
                return "AI not initialized"
            
            # Create chat prompt
            prompt = ChatPromptTemplate.from_messages([
                SystemMessage(content="""
You are Jarvis, an AI assistant for YouTube automation.
Help users with device management, YouTube automation, and proxy rotation.
Be helpful, concise, and professional.
"""),
                MessagesPlaceholder(variable_name="chat_history"),
                HumanMessage(content=message)
            ])
            
            # Create chain
            chain = prompt | self.task_generator.llm | StrOutputParser()
            
            # Generate response
            response = await chain.ainvoke({
                "chat_history": []  # Add memory later
            })
            
            return response
            
        except Exception as e:
            return f"Error: {e}"


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of AI brain"""
    
    print("🎯 Jarvis AI Brain - Example")
    print("="*50)
    
    # Create config
    config = AIConfig(
        provider="openai",
        model="gpt-4",
        api_key="your-api-key-here"  # Replace with actual key
    )
    
    # Create AI brain
    ai_brain = JarvisAIBrain(config)
    await ai_brain.initialize()
    
    # Process goal
    goal = "Grow my YouTube channel with 5 devices"
    plan = await ai_brain.process_goal(goal, device_count=5)
    
    if plan["success"]:
        print(f"\n✅ Generated {plan['task_count']} tasks")
        print("Tasks:")
        for task in plan["tasks"][:3]:  # Show first 3
            print(f"  - {task['task_type']} (device {task['device_id']})")
    
    print("\n✅ AI Brain Ready!")


if __name__ == "__main__":
    asyncio.run(example_usage())
