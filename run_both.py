from dotenv import load_dotenv
load_dotenv()
import argparse
import threading
import asyncio
import time
import logging

import gradio as gr
import uvicorn
from fastapi import FastAPI

from src.webui.interface import theme_map, create_ui
from api_server import app as fastapi_app

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def run_gradio(ip: str, port: int, theme: str):
    """Run Gradio WebUI."""
    try:
        demo = create_ui(theme_name=theme)
        demo.queue().launch(
            server_name=ip, 
            server_port=port,
            prevent_thread_lock=False,  # Allow other threads to run
            show_error=True,
            quiet=False
        )
        logger.info(f"Gradio WebUI started on http://{ip}:{port}")
    except Exception as e:
        logger.error(f"Failed to start Gradio: {e}")

def run_fastapi(ip: str, port: int):
    """Run FastAPI server."""
    try:
        config = uvicorn.Config(
            fastapi_app,
            host=ip,
            port=port,
            log_level="info"
        )
        server = uvicorn.Server(config)
        logger.info(f"FastAPI server started on http://{ip}:{port}")
        server.run()
    except Exception as e:
        logger.error(f"Failed to start FastAPI: {e}")

def main():
    parser = argparse.ArgumentParser(description="Run both Gradio WebUI and FastAPI server")
    parser.add_argument("--gradio-ip", type=str, default="127.0.0.1", help="Gradio IP address")
    parser.add_argument("--gradio-port", type=int, default=7788, help="Gradio port")
    parser.add_argument("--api-ip", type=str, default="127.0.0.1", help="FastAPI IP address")
    parser.add_argument("--api-port", type=int, default=8000, help="FastAPI port")
    parser.add_argument("--theme", type=str, default="Ocean", choices=theme_map.keys(), help="Theme for Gradio UI")
    args = parser.parse_args()

    logger.info("Starting Browser Use WebUI with REST API...")
    logger.info(f"Gradio UI will be available at: http://{args.gradio_ip}:{args.gradio_port}")
    logger.info(f"REST API will be available at: http://{args.api_ip}:{args.api_port}")
    logger.info("API Documentation: http://{}:{}/docs".format(args.api_ip, args.api_port))

    # Start Gradio in a separate thread
    gradio_thread = threading.Thread(
        target=run_gradio,
        args=(args.gradio_ip, args.gradio_port, args.theme),
        daemon=True
    )
    gradio_thread.start()

    # Give Gradio a moment to start
    time.sleep(2)

    # Start FastAPI in the main thread
    try:
        run_fastapi(args.api_ip, args.api_port)
    except KeyboardInterrupt:
        logger.info("Shutting down servers...")
    except Exception as e:
        logger.error(f"Server error: {e}")

if __name__ == '__main__':
    main()
