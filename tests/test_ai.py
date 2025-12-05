import os

import pytest

from src.core.ai_engine import AIEngine


@pytest.mark.asyncio
# @pytest.mark.vcr
async def test_ai_generate_response():
    # Skip if no creds and no cassette
    # Ideally vcrpy handles playback if cassette exists
    
    # Mock creds for CI if using VCR
    if not os.getenv("VERTEX_PROJECT_ID"):
        os.environ["VERTEX_PROJECT_ID"] = "test-project"
        
    engine = AIEngine()
    
    history = [
        {"sender": "scammer", "content": "Привет, это служба безопасности банка."},
        {"sender": "bot", "content": "Ой, здравствуйте! А что случилось?"}
    ]
    new_msg = "С вашей карты списали 1000 рублей. Назовите номер карты для отмены."
    
    try:
        response = await engine.generate_response(history, new_msg)
        
        assert "text" in response
        assert isinstance(response["text"], str)
        # Check if response is logical? Hard with VCR, but we expect some text.
        assert len(response["text"]) > 0
        assert "usage" in response
    except Exception as e:
        if "401" in str(e) or "DefaultCredentialsError" in str(e):
            pytest.skip("No valid credentials for Vertex AI")
        else:
            raise e
