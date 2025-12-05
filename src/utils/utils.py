def calculate_llm_cost(input_tokens: int, output_tokens: int, model: str) -> float:
    """
    Централизованный расчет стоимости запроса к LLM.

    Функция содержит актуальные цены на токены для различных моделей.
    Заменяет дублированный код расчета стоимости по всему проекту.

    Args:
        input_tokens: Количество входных токенов
        output_tokens: Количество выходных токенов
        model: Название модели LLM

    Returns:
        float: Стоимость запроса в долларах США

    Note:
        Цены обновляются по мере изменения тарифов провайдеров.
        Для неизвестных моделей возвращается 0.0.
    """
    model_costs = {
        "deepseek/deepseek-r1-0528:free": {"input": 0.0, "output": 0.0},
        "deepseek/deepseek-r1-0528": {"input": 0.00055, "output": 0.00219},
        "deepseek/deepseek-v3.2-exp": {"input": 0.00027, "output": 0.0004},
        # DeepSeek V3 Pricing: $0.14/1M input, $0.28/1M output
        "deepseek/deepseek-chat-v3.1": {"input": 0.00014, "output": 0.00028},
        "deepseek/deepseek-chat-v3-0324": {"input": 0.000216, "output": 0.000896},
        "gpt-4o": {"input": 0.0025, "output": 0.01},
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
        "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
        "gpt-4-turbo": {"input": 0.01, "output": 0.03},
        "google/gemini-3-pro-preview": {"input": 0.002, "output": 0.012},
        # Gemini 2.0 Flash (Pricing approximate/preview, update as needed)
        # Assuming similar to Flash 1.5 or low cost
        "gemini-2.0-flash-thinking-exp": {"input": 0.0001, "output": 0.0004},
        "gemini-2.5-flash": {"input": 0.0001, "output": 0.0004}, # Same assumption as Flash Thinking
    }

    costs = model_costs.get(model, {"input": 0.0, "output": 0.0})

    return (input_tokens * costs["input"] + output_tokens * costs["output"]) / 1000

