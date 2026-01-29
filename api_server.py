from dotenv import load_dotenv
load_dotenv()
import asyncio
import json
import logging
import os
import uuid
from typing import Any, Dict, Optional, List
from datetime import datetime

from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import uvicorn

from browser_use.agent.views import AgentHistoryList
from browser_use.browser.browser import BrowserConfig
from browser_use.browser.context import BrowserContext, BrowserContextConfig
from browser_use.browser.views import BrowserState
from langchain_core.language_models.chat_models import BaseChatModel

from src.agent.browser_use.browser_use_agent import BrowserUseAgent
from src.browser.custom_browser import CustomBrowser
from src.browser.custom_context import CustomBrowserContext
from src.controller.custom_controller import CustomController
from src.utils import llm_provider
from src.webui.webui_manager import WebuiManager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Pydantic models for API requests/responses
class TaskRequest(BaseModel):
    task: str
    # Agent settings
    llm_provider: Optional[str] = None
    llm_model_name: Optional[str] = None
    llm_temperature: float = 0.6
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None
    use_vision: bool = True
    max_steps: int = 100
    max_actions: int = 10
    max_input_tokens: int = 128000
    tool_calling_method: Optional[str] = "auto"
    override_system_prompt: Optional[str] = None
    extend_system_prompt: Optional[str] = None
    
    # Browser settings
    headless: bool = True
    window_w: int = 1280
    window_h: int = 1100
    keep_browser_open: bool = False
    
    # Optional paths
    save_agent_history_path: Optional[str] = "./tmp/agent_history"
    save_recording_path: Optional[str] = None
    save_trace_path: Optional[str] = None
    save_download_path: Optional[str] = "./tmp/downloads"

class TaskResponse(BaseModel):
    success: bool
    task_id: str
    message: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class TaskStatusResponse(BaseModel):
    task_id: str
    status: str  # "running", "completed", "failed"
    progress: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

# Global variables to track tasks
task_store: Dict[str, Dict[str, Any]] = {}
app = FastAPI(title="Browser Use API", version="1.0.0")

class APITaskManager:
    def __init__(self):
        self.browser: Optional[CustomBrowser] = None
        self.browser_context: Optional[CustomBrowserContext] = None
        self.controller: Optional[CustomController] = None

api_manager = APITaskManager()

async def _initialize_llm(
    provider: Optional[str],
    model_name: Optional[str],
    temperature: float,
    base_url: Optional[str],
    api_key: Optional[str],
    num_ctx: Optional[int] = None,
) -> Optional[BaseChatModel]:
    """Initialize LLM based on settings."""
    if not provider or not model_name:
        logger.info("LLM Provider or Model Name not specified.")
        return None
    try:
        logger.info(f"Initializing LLM: Provider={provider}, Model={model_name}, Temp={temperature}")
        llm = llm_provider.get_llm_model(
            provider=provider,
            model_name=model_name,
            temperature=temperature,
            base_url=base_url or None,
            api_key=api_key or None,
            num_ctx=num_ctx if provider == "ollama" else None,
        )
        return llm
    except Exception as e:
        logger.error(f"Failed to initialize LLM: {e}", exc_info=True)
        return None

async def _setup_browser_and_context(
    headless: bool,
    window_w: int,
    window_h: int,
    keep_browser_open: bool,
    save_trace_path: Optional[str],
    save_recording_path: Optional[str],
    save_download_path: Optional[str],
) -> tuple[CustomBrowser, CustomBrowserContext]:
    """Setup browser and context."""
    global api_manager
    
    # Close existing resources if not keeping open
    if not keep_browser_open:
        if api_manager.browser_context:
            await api_manager.browser_context.close()
            api_manager.browser_context = None
        if api_manager.browser:
            await api_manager.browser.close()
            api_manager.browser = None

    # Create browser if needed
    if not api_manager.browser:
        logger.info("Launching new browser instance.")
        api_manager.browser = CustomBrowser(
            config=BrowserConfig(
                headless=headless,
                disable_security=False,
                browser_binary_path=None,
                extra_browser_args=[],
                wss_url=None,
                cdp_url=None,
                new_context_config=BrowserContextConfig(
                    window_width=window_w,
                    window_height=window_h,
                )
            )
        )

    # Create context if needed
    if not api_manager.browser_context:
        logger.info("Creating new browser context.")
        context_config = BrowserContextConfig(
            trace_path=save_trace_path if save_trace_path else None,
            save_recording_path=save_recording_path if save_recording_path else None,
            save_downloads_path=save_download_path if save_download_path else None,
            window_height=window_h,
            window_width=window_w,
        )
        api_manager.browser_context = await api_manager.browser.new_context(config=context_config)

    return api_manager.browser, api_manager.browser_context

async def _setup_controller():
    """Setup controller."""
    global api_manager
    
    if not api_manager.controller:
        api_manager.controller = CustomController(
            ask_assistant_callback=None  # No user interaction in API mode
        )
        await api_manager.controller.setup_mcp_client(None)

async def run_task_async(task_id: str, request: TaskRequest):
    """Run browser task in background."""
    try:
        task_store[task_id]["status"] = "running"
        task_store[task_id]["progress"] = {"message": "Initializing...", "step": 0}
        
        # Initialize LLM
        main_llm = await _initialize_llm(
            request.llm_provider,
            request.llm_model_name,
            request.llm_temperature,
            request.llm_base_url,
            request.llm_api_key,
        )
        
        if not main_llm:
            raise ValueError("Failed to initialize LLM")
        
        # Setup browser and context
        browser, browser_context = await _setup_browser_and_context(
            request.headless,
            request.window_w,
            request.window_h,
            request.keep_browser_open,
            request.save_trace_path,
            request.save_recording_path,
            request.save_download_path,
        )
        
        # Setup controller
        await _setup_controller()
        
        # Create directories
        if request.save_agent_history_path:
            os.makedirs(request.save_agent_history_path, exist_ok=True)
        
        # Create agent
        agent = BrowserUseAgent(
            task=request.task,
            llm=main_llm,
            browser=browser,
            browser_context=browser_context,
            controller=api_manager.controller,
            register_new_step_callback=None,  # No streaming in API mode
            register_done_callback=None,
            use_vision=request.use_vision,
            override_system_message=request.override_system_prompt,
            extend_system_message=request.extend_system_prompt,
            max_input_tokens=request.max_input_tokens,
            max_actions_per_step=request.max_actions,
            tool_calling_method=request.tool_calling_method if request.tool_calling_method != "None" else None,
            planner_llm=None,
            use_vision_for_planner=False,
            source="api",
        )
        
        agent.state.agent_id = task_id
        
        # Run the agent
        task_store[task_id]["progress"] = {"message": "Running task...", "step": 1}
        history = await agent.run(max_steps=request.max_steps)
        
        # Get final result
        final_result = history.final_result()
        errors = history.errors()
        
        # Prepare result
        result = {
            "task": request.task,
            "final_result": final_result,
            "duration_seconds": history.total_duration_seconds(),
            "input_tokens": history.total_input_tokens(),
            "output_tokens": history.total_output_tokens() if hasattr(history, 'total_output_tokens') else 0,
            "steps": len(history.model_actions) if hasattr(history, 'model_actions') else 0,
            "errors": list(errors) if errors and any(errors) else None,
            "success": not (errors and any(errors))
        }
        
        task_store[task_id]["status"] = "completed"
        task_store[task_id]["result"] = result
        task_store[task_id]["progress"] = {"message": "Task completed", "step": "completed"}
        
        logger.info(f"Task {task_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Task {task_id} failed: {e}", exc_info=True)
        task_store[task_id]["status"] = "failed"
        task_store[task_id]["error"] = str(e)
        task_store[task_id]["progress"] = {"message": f"Task failed: {str(e)}", "step": "failed"}

@app.post("/submit_task", response_model=TaskResponse)
async def submit_task(request: TaskRequest, background_tasks: BackgroundTasks):
    """Submit a new browser task."""
    if not request.task.strip():
        raise HTTPException(status_code=400, detail="Task cannot be empty")
    
    task_id = str(uuid.uuid4())
    
    # Initialize task in store
    task_store[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "request": request.dict(),
        "created_at": datetime.now().isoformat(),
        "progress": {"message": "Task queued", "step": 0}
    }
    
    # Run task in background
    background_tasks.add_task(run_task_async, task_id, request)
    
    return TaskResponse(
        success=True,
        task_id=task_id,
        message="Task submitted successfully"
    )

@app.get("/task_status/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """Get status of a specific task."""
    if task_id not in task_store:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task_data = task_store[task_id]
    
    return TaskStatusResponse(
        task_id=task_id,
        status=task_data["status"],
        progress=task_data.get("progress"),
        result=task_data.get("result"),
        error=task_data.get("error")
    )

@app.get("/tasks")
async def list_tasks():
    """List all tasks."""
    return {
        "tasks": [
            {
                "task_id": task_id,
                "status": data["status"],
                "created_at": data["created_at"],
                "task": data["request"]["task"]
            }
            for task_id, data in task_store.items()
        ]
    }

@app.delete("/task/{task_id}")
async def delete_task(task_id: str):
    """Delete a task from the store."""
    if task_id not in task_store:
        raise HTTPException(status_code=404, detail="Task not found")
    
    del task_store[task_id]
    return {"message": "Task deleted successfully"}

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
