# Browser Use REST API

This document describes the REST API that runs alongside the Gradio WebUI for the Browser Use system.

## Overview

The REST API provides a clean, non-streaming interface for submitting browser automation tasks and retrieving results. This is particularly useful for integration with systems like n8n that expect standard REST responses rather than Gradio's streaming SSE format.

## Architecture

- **Gradio WebUI**: Continues to work as before on port 7788
- **REST API**: Runs on port 8000 (default) using FastAPI
- **Both services**: Can run simultaneously using `run_both.py`

## Installation

1. Install the additional dependencies:
```bash
pip install fastapi uvicorn pydantic
```

Or update requirements.txt:
```bash
pip install -r requirements.txt
```

## Running the Services

### Option 1: Run Both Services Together
```bash
python run_both.py
```

This will start:
- Gradio WebUI at `http://127.0.0.1:7788`
- REST API at `http://127.0.0.1:8000`

### Option 2: Run Services Separately

**Gradio WebUI only:**
```bash
python webui.py --ip 127.0.0.1 --port 7788
```

**REST API only:**
```bash
python api_server.py
```

### Option 3: Custom Ports
```bash
python run_both.py --gradio-ip 0.0.0.0 --gradio-port 7788 --api-ip 0.0.0.0 --api-port 8000
```

## API Endpoints

### Base URL
`http://127.0.0.1:8000`

### 1. Health Check
```http
GET /health
```

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-29T12:00:00.000000"
}
```

### 2. Submit Task
```http
POST /submit_task
Content-Type: application/json
```

**Request Body:**
```json
{
  "task": "Search for 'Python programming' on Google",
  "llm_provider": "openai",
  "llm_model_name": "gpt-3.5-turbo",
  "llm_temperature": 0.6,
  "llm_base_url": null,
  "llm_api_key": null,
  "use_vision": true,
  "max_steps": 100,
  "max_actions": 10,
  "max_input_tokens": 128000,
  "tool_calling_method": "auto",
  "override_system_prompt": null,
  "extend_system_prompt": null,
  "headless": true,
  "window_w": 1280,
  "window_h": 1100,
  "keep_browser_open": false,
  "save_agent_history_path": "./tmp/agent_history",
  "save_recording_path": null,
  "save_trace_path": null,
  "save_download_path": "./tmp/downloads"
}
```

**Response:**
```json
{
  "success": true,
  "task_id": "12345678-1234-1234-1234-123456789abc",
  "message": "Task submitted successfully"
}
```

### 3. Get Task Status
```http
GET /task_status/{task_id}
```

**Response (Running):**
```json
{
  "task_id": "12345678-1234-1234-1234-123456789abc",
  "status": "running",
  "progress": {
    "message": "Running task...",
    "step": 1
  },
  "result": null,
  "error": null
}
```

**Response (Completed):**
```json
{
  "task_id": "12345678-1234-1234-1234-123456789abc",
  "status": "completed",
  "progress": {
    "message": "Task completed",
    "step": "completed"
  },
  "result": {
    "task": "Search for 'Python programming' on Google",
    "final_result": "Successfully found search results",
    "duration_seconds": 45.2,
    "input_tokens": 1500,
    "output_tokens": 800,
    "steps": 12,
    "errors": null,
    "success": true
  },
  "error": null
}
```

**Response (Failed):**
```json
{
  "task_id": "12345678-1234-1234-1234-123456789abc",
  "status": "failed",
  "progress": {
    "message": "Task failed: Connection timeout",
    "step": "failed"
  },
  "result": null,
  "error": "Connection timeout"
}
```

### 4. List All Tasks
```http
GET /tasks
```

**Response:**
```json
{
  "tasks": [
    {
      "task_id": "12345678-1234-1234-1234-123456789abc",
      "status": "completed",
      "created_at": "2024-01-29T12:00:00.000000",
      "task": "Search for 'Python programming' on Google"
    }
  ]
}
```

### 5. Delete Task
```http
DELETE /task/{task_id}
```

**Response:**
```json
{
  "message": "Task deleted successfully"
}
```

## API Documentation

Once the API server is running, you can access interactive API documentation at:
- **Swagger UI**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`

## Testing

Use the provided test script to verify the API functionality:

```bash
python test_api.py
```

This script will:
1. Test the health endpoint
2. Submit a sample task
3. Monitor the task until completion
4. List all tasks

## Integration with n8n

### Example n8n HTTP Request Node

**Method:** POST
**URL:** `http://your-server:8000/submit_task`
**Headers:**
```
Content-Type: application/json
```

**Body:**
```json
{
  "task": "{{ $json.task }}",
  "llm_provider": "openai",
  "llm_model_name": "gpt-3.5-turbo",
  "headless": true,
  "max_steps": 50
}
```

### Example n8n Workflow

1. **HTTP Request (POST)**: Submit task to `/submit_task`
2. **Set Node**: Extract `task_id` from response
3. **HTTP Request (GET)**: Poll `/task_status/{task_id}` in a loop
4. **IF Node**: Check if status is "completed" or "failed"
5. **Process Results**: Handle the final result

## Configuration

The API uses the same configuration as the Gradio WebUI. Make sure your `.env` file contains the necessary LLM provider settings:

```env
OPENAI_API_KEY=your_openai_key
# Or other provider settings
```

## Key Differences from Gradio

| Feature | Gradio WebUI | REST API |
|---------|--------------|----------|
| Response Format | Streaming SSE | JSON |
| User Interaction | Supports user assistance prompts | No user interaction |
| Task Monitoring | Real-time UI updates | Poll `/task_status` |
| Use Case | Interactive browsing | Programmatic integration |
| Browser Visibility | Can show browser view | Always headless by default |

## Troubleshooting

### Common Issues

1. **Port Conflicts**: Make sure ports 7788 and 8000 are available
2. **LLM Configuration**: Verify your LLM provider settings in `.env`
3. **Browser Dependencies**: Ensure Chrome/Chromium is installed
4. **Memory Usage**: Monitor system memory with multiple concurrent tasks

### Logs

Check the console output for detailed error messages. The API logs include:
- Task submission details
- Agent execution progress
- Error messages and stack traces

## Security Considerations

- The API runs without authentication by default
- Consider adding API keys or authentication for production use
- Network access should be restricted as needed
- Review browser security settings for your use case
