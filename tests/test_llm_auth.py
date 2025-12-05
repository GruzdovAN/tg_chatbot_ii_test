import asyncio
import os
import pytest
from dotenv import load_dotenv
from src.core.ai_engine import AIEngine, create_credentials

# Load envs explicitly for test runner context if not already loaded
load_dotenv("/home/agruzdov/.envs/.env")

@pytest.mark.asyncio
async def test_llm_auth_and_gen():
    """
    Test explicit credential creation and LLM generation.
    """
    
    print("\n[TEST] Testing Credential Creation...")
    try:
        creds = create_credentials()
        print(f"[TEST] Credentials created. Project ID from creds: {creds.project_id}")
        assert creds.project_id == os.getenv("VERTEX_PROJECT_ID")
    except Exception as e:
        pytest.fail(f"Credential creation failed: {e}")
        
    print("[TEST] Initializing AIEngine...")
    engine = AIEngine()
    
    msg = "Hello Gemini!"
    print(f"[TEST] Sending message: {msg}")
    
    try:
        response = await engine.generate_response([], msg)
        print(f"[TEST] Response text: {response['text']}")
        print(f"[TEST] Thinking: {response['thinking'][:50]}...")
        
        assert response['text'], "Empty response text"
        assert response['usage']['model'], "Model info missing"
        
    except Exception as e:
        pytest.fail(f"Generation failed: {e}")

