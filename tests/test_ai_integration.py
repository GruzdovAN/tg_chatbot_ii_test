import pytest
import json

@pytest.mark.asyncio
@pytest.mark.integration
async def test_vertex_connection(real_ai):
    """Test basic connectivity to Vertex AI."""
    history = [{"sender": "user", "content": "Hello"}]
    response = await real_ai.generate_response(history, "Hi", persona="default")
    
    assert response is not None
    assert "text" in response
    assert len(response["text"]) > 0

@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_style_structure(real_ai):
    """Test that style analysis returns the expected JSON structure."""
    history = [
        {"sender": "scammer", "content": "Здравствуйте, это капитан полиции."},
        {"sender": "bot", "content": "Ой, здравствуйте, а что случилось?"},
        {"sender": "scammer", "content": "На ваше имя взят кредит."}
    ]
    
    current_prompt = "Ты — обычная жертва."
    
    result = await real_ai.analyze_style_and_context(history, current_prompt)
    
    assert isinstance(result, dict)
    assert "bot_style" in result
    assert "target_style" in result
    assert "context_log" in result
    assert "suggested_prompt" in result
    
    # Check content sanity
    assert len(result["suggested_prompt"]) > 10

@pytest.mark.asyncio
@pytest.mark.integration
async def test_generation_with_context(real_ai):
    """Test generation with injected context and prompt override."""
    history = [{"sender": "scammer", "content": "Где деньги?"}]
    
    context_log = "Собеседник агрессивен. Мы тянем время."
    override_prompt = "Ты — уставший работник склада. Отвечай лениво."
    
    response = await real_ai.generate_response(
        history, 
        "Быстро переводи!", 
        context_log=context_log,
        system_prompt_override=override_prompt
    )
    
    assert response is not None
    text = response.get("text", "")
    assert len(text) > 0
    
    # Can't strictly assert content style without LLM evaluation, 
    # but we ensure no error occurred during injection.
    print(f"Generated with override: {text}")
