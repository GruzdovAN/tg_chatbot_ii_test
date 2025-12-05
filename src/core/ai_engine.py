import logging
import os
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv("/home/agruzdov/.envs/.env")

logger = logging.getLogger(__name__)

class AIEngine:
    def __init__(self):
        self.project_id = os.getenv("VERTEX_PROJECT_ID")
        self.location = os.getenv("VERTEX_LOCATION", "us-central1")
        
        if not self.project_id:
            logger.warning("VERTEX_PROJECT_ID not set. AI Engine might fail if not using default credentials.")

        self.client = genai.Client(
            vertexai=True,
            project=self.project_id,
            location=self.location
        )
        
        self.model_id = "gemini-2.0-flash-thinking-exp" # Or gemini-2.5-flash if available/aliased
        
        # Configure tools (Code Execution)
        self.tools = [
            types.Tool(code_execution=types.ToolCodeExecution())
        ]
        
        # Configure Safety Settings (Block None/Low)
        self.safety_settings = [
            types.SafetySetting(
                category="HARM_CATEGORY_HATE_SPEECH",
                threshold="BLOCK_NONE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_DANGEROUS_CONTENT",
                threshold="BLOCK_NONE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_HARASSMENT",
                threshold="BLOCK_NONE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                threshold="BLOCK_NONE"
            ),
        ]
        
        # Thinking Config
        self.thinking_config = types.ThinkingConfig(include_thoughts=True)

    async def generate_response(self, 
                                history: list[dict[str, Any]], 
                                new_message: str,
                                media_content: Any | None = None) -> dict[str, Any]:
        """
        Generates a response from Gemini with thinking and code execution.
        
        Args:
            history: List of previous messages [{'role': 'user'|'model', 'parts': [...]}]
            new_message: The new user message text.
            media_content: Optional image/audio bytes or object.
            
        Returns:
            Dict with 'text', 'thinking', 'tool_calls', 'usage'
        """
        
        # Prepare content
        # contents = []
        
        # Convert history to Gemini format if needed
        # Assuming history is already in a compatible format or simplified
        # Simplification: we reconstruct the chat history for the request
        
        # System Prompt injection (as the first message or system instruction)
        system_instruction = """
        Ты — наивный пользователь Telegram, который общается с мошенником (скамером).
        Твоя цель — максимально затянуть диалог, притворяться глупым, задавать уточняющие вопросы, 
        "путать" кнопки и данные. 
        НИКОГДА не признавайся, что ты бот.
        Ты можешь придумывать фейковые данные (имена, номера карт), чтобы скамер верил.
        Используй Code Execution для генерации валидных данных (например, номер карты с правильным Luhn algorithm), 
        чтобы скамер не заподозрил неладное.
        """
        
        formatted_history = []
        for msg in history:
            role = "user" if msg['sender'] == 'scammer' else "model"
            parts = [types.Part(text=msg['content'])]
            # If there was media in history, we might skip re-uploading it for now due to complexity,
            # or assume text context is enough. Ideally we'd cache content.
            formatted_history.append(types.Content(role=role, parts=parts))
            
        # Add new message
        new_parts = [types.Part(text=new_message)]
        if media_content:
             # Assuming media_content is a Part object or similar
             new_parts.append(media_content)
             
        formatted_history.append(types.Content(role="user", parts=new_parts))

        config = types.GenerateContentConfig(
            tools=self.tools,
            safety_settings=self.safety_settings,
            thinking_config=self.thinking_config,
            system_instruction=system_instruction,
            temperature=0.7
        )

        try:
            # Use async generation
            # google-genai SDK supports async via .aio
            response = await self.client.aio.models.generate_content(
                model=self.model_id,
                contents=formatted_history,
                config=config
            )
            
            # Extract Thinking Process
            thinking = ""
            # In 2.5/Thinking models, thoughts might be in candidates[0].content.parts 
            # marked with thought=True or distinct part type.
            # Need to check SDK specific response structure for thinking.
            # For now, we'll iterate parts and check for 'thought' attribute if available, or text.
            
            text_response = ""
            tool_calls_log = ""
            
            if response.candidates:
                candidate = response.candidates[0]
                for part in candidate.content.parts:
                    if hasattr(part, 'thought') and part.thought: # Hypothetical attribute based on description
                        thinking += part.text + "\n"
                    elif part.text:
                         text_response += part.text
                    elif part.executable_code:
                         tool_calls_log += f"Code: {part.executable_code.code}\n"
                    elif part.code_execution_result:
                         tool_calls_log += f"Result: {part.code_execution_result.output}\n"
            
            # Fallback if thought is not separated (sometimes it's just text)
            # But thinking models usually return a specific structure. 
            # If 'thinking' is empty, we might assume it wasn't captured or mixed.
            
            # usage metadata extraction
            input_tokens = 0
            output_tokens = 0
            if response.usage_metadata:
                input_tokens = response.usage_metadata.prompt_token_count or 0
                output_tokens = response.usage_metadata.candidates_token_count or 0
            
            return {
                "text": text_response.strip(),
                "thinking": thinking.strip(),
                "tool_calls": tool_calls_log.strip(),
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "model": self.model_id
                }
            }

        except Exception as e:
            logger.error(f"Error generating response: {e}")
            return {
                "text": "Ой, что-то интернет тупит... Сейчас перепроверю.",
                "thinking": f"Error: {e}",
                "tool_calls": "",
                "usage": {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "model": self.model_id
                }
            }
