#!/usr/bin/env python3
"""
Test script for the Browser Use REST API
"""

import requests
import json
import time
import sys

# API base URL
BASE_URL = "http://127.0.0.1:8000"

def test_health():
    """Test health endpoint."""
    print("🔍 Testing health endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/health")
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        return response.status_code == 200
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return False

def test_submit_task():
    """Test task submission."""
    print("\n📝 Testing task submission...")
    
    task_request = {
        "task": "Search for 'Python programming' on Google and tell me the first result title",
        "llm_provider": "openai",  # Change this based on your setup
        "llm_model_name": "gpt-3.5-turbo",  # Change this based on your setup
        "llm_temperature": 0.6,
        "headless": True,
        "max_steps": 10,
        "use_vision": True
    }
    
    try:
        response = requests.post(
            f"{BASE_URL}/submit_task",
            json=task_request,
            headers={"Content-Type": "application/json"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        
        if response.status_code == 200:
            return response.json().get("task_id")
        else:
            print(f"❌ Task submission failed: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Task submission error: {e}")
        return None

def test_task_status(task_id):
    """Test task status checking."""
    if not task_id:
        print("❌ No task ID provided")
        return False
    
    print(f"\n📊 Checking task status for: {task_id}")
    
    max_wait_time = 300  # 5 minutes
    start_time = time.time()
    
    while time.time() - start_time < max_wait_time:
        try:
            response = requests.get(f"{BASE_URL}/task_status/{task_id}")
            print(f"Status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"Task status: {data['status']}")
                print(f"Progress: {data.get('progress', {})}")
                
                if data['status'] in ['completed', 'failed']:
                    if data['status'] == 'completed':
                        print("✅ Task completed successfully!")
                        print(f"Result: {json.dumps(data.get('result', {}), indent=2)}")
                    else:
                        print("❌ Task failed!")
                        print(f"Error: {data.get('error', 'Unknown error')}")
                    return True
                else:
                    print("⏳ Task still running...")
                    time.sleep(5)  # Wait 5 seconds before checking again
            else:
                print(f"❌ Status check failed: {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Status check error: {e}")
            return False
    
    print("⏰ Task timed out")
    return False

def test_list_tasks():
    """Test listing all tasks."""
    print("\n📋 Testing task listing...")
    try:
        response = requests.get(f"{BASE_URL}/tasks")
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"❌ Task listing failed: {e}")
        return False

def main():
    """Run all tests."""
    print("🚀 Testing Browser Use REST API")
    print(f"Base URL: {BASE_URL}")
    print("=" * 50)
    
    # Test health
    if not test_health():
        print("❌ Server is not responding. Please make sure the API server is running.")
        sys.exit(1)
    
    # Test task submission
    task_id = test_submit_task()
    if not task_id:
        print("❌ Could not submit task")
        sys.exit(1)
    
    # Test task status
    if not test_task_status(task_id):
        print("❌ Task monitoring failed")
        sys.exit(1)
    
    # Test task listing
    test_list_tasks()
    
    print("\n✅ All tests completed!")

if __name__ == "__main__":
    main()
