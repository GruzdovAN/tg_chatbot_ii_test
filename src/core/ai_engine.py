import logging
from typing import Any

from google import genai
from google.genai import types
from google.oauth2 import service_account

from src.core.config import config
from src.core.prompts import BASE_SYSTEM_INSTRUCTION, PERSONAS

logger = logging.getLogger(__name__)

def create_credentials():
    """Создает объект credentials из конфига"""
    envs_dict = {
        'type': config.VERTEX_TYPE,
        'project_id': config.VERTEX_PROJECT_ID,
        'private_key_id': config.VERTEX_PRIVATE_KEY_ID,
        'private_key': config.VERTEX_PRIVATE_KEY,
        'client_email': config.VERTEX_CLIENT_EMAIL,
        'client_id': config.VERTEX_CLIENT_ID,
        'auth_uri': config.VERTEX_AUTH_URI,
        'token_uri': config.VERTEX_TOKEN_URI,
        'auth_provider_x509_cert_url': config.VERTEX_AUTH_PROVIDER_X509_CERT_URL,
        'client_x509_cert_url': config.VERTEX_CLIENT_X509_CERT_URL,
        'universe_domain': config.VERTEX_UNIVERSE_DOMAIN
    }
    
    try:
        credentials = service_account.Credentials.from_service_account_info(
            envs_dict,
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
        return credentials
    except Exception as e:
        logger.error(f"Failed to create credentials from config: {e}")
        raise

class AIEngine:
    def __init__(self, db_client=None):
        self.project_id = config.VERTEX_PROJECT_ID
        self.location = config.VERTEX_LOCATION
        self.db_client = db_client  # Optional DB client for dynamic personas
        
        if not self.project_id:
            logger.warning("VERTEX_PROJECT_ID not set. AI Engine might fail.")

        try:
            self.credentials = create_credentials()
        except Exception as e:
            logger.error(f"Credential creation failed: {e}")
            self.credentials = None

        self.client = genai.Client(
            vertexai=True,
            project=self.project_id,
            location=self.location,
            credentials=self.credentials
        )
        
        self.model_id = config.MODEL_ID
        self.analysis_model_id = getattr(config, "ANALYSIS_MODEL_ID", "gemini-1.5-pro-002")
        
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

    async def analyze_style_and_context(self, 
                                           history: list[dict[str, Any]], 
                                           current_persona_prompt: str) -> dict[str, str]:
        """
        Analyzes chat history using a strong model to determine styles and refine the prompt.
        Returns dict with keys: 'bot_style', 'target_style', 'suggested_prompt', 'context_log'.
        """
        if not history:
            return {}

        # Prepare history text
        history_text = ""
        for msg in history[-50:]: 
            sender = msg.get('sender', 'user')
            sender_label = "AGENT" if sender in ('agent', 'bot') else "USER"
            history_text += f"{sender_label}: {msg['content']}\n"

        prompt = f"""
Ты — эксперт по психологии общения.
Проанализируй историю переписки и адаптируй поведение БОТА.

ТЕКУЩИЙ ПРОМПТ БОТА:
{current_persona_prompt}

ИСТОРИЯ ПЕРЕПИСКИ:
{history_text}

ЗАДАНИЕ:
1.  **Анализ Стиля Собеседника (Target)**: Психотип, эмоциональное состояние.
2.  **Анализ Стиля Бота**: Насколько он соответствует роли?
3.  **Ментальная Карта (Context)**: Факты, страхи, рычаги.
4.  **Генерация Нового Промпта**: Напиши ОБНОВЛЕННЫЙ Системный Промпт от первого лица ("Ты — ...").

ФОРМАТ ОТВЕТА (JSON):
{{
  "bot_style": "...",
  "target_style": "...",
  "context_log": "...",
  "suggested_prompt": "..."
}}
"""
        config = types.GenerateContentConfig(
            temperature=0.5,
            top_p=0.95,
            response_mime_type="application/json"
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.analysis_model_id,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=config
            )
            
            if response.candidates and response.candidates[0].content.parts:
                import json
                text = response.candidates[0].content.parts[0].text.strip()
                if text.startswith("```json"):
                    text = text[7:-3]
                return json.loads(text)
            
        except Exception as e:
            logger.error(f"Error analyzing style: {e}")
            
        return {}

    async def generate_response(self, 
                                history: list[dict[str, Any]], 
                                new_message: str,
                                media_content: Any | None = None,
                                persona: str = 'default',
                                context_log: str = "",
                                system_prompt_override: str = "") -> dict[str, Any] | None:
        """
        Generates a response from Gemini with thinking and code execution.
        Returns None or empty dict if generation fails.
        """
        
        # Construct System Instruction
        base_instruction = system_prompt_override or PERSONAS.get(persona, PERSONAS['default'])

        # 1. Base Technical Instructions (Always active)
        system_instruction = BASE_SYSTEM_INSTRUCTION + "\n\n"
        
        # 2. Persona / Long-Term Prompt
        system_instruction += f"### ТВОЯ РОЛЬ И ИНСТРУКЦИИ:\n{base_instruction}\n\n"
        
        # 3. Current Context / Short-Term Memory
        if context_log:
            system_instruction += (
                f"### АКТУАЛЬНЫЙ КОНТЕКСТ (ПАМЯТЬ):\n{context_log}\n\n"
                "Используй этот контекст, чтобы не терять нить разговора."
            )

        # System Prompt injection
        formatted_history = []
        for msg in history:
            # Universal: 'user' (собеседник) or 'agent'/'bot' (бот) -> 'user' or 'model' for Gemini
            sender = msg.get('sender', 'user')
            role = "user" if sender in ('user', 'scammer') else "model"
            parts = [types.Part(text=msg['content'])]
            formatted_history.append(types.Content(role=role, parts=parts))
            
        # Add new message
        new_parts = [types.Part(text=new_message)]
        if media_content:
             new_parts.append(media_content)
             
        formatted_history.append(types.Content(role="user", parts=new_parts))

        config = types.GenerateContentConfig(
            tools=self.tools,
            safety_settings=self.safety_settings,
            thinking_config=self.thinking_config,
            system_instruction=system_instruction,
            temperature=1.3,
            top_p=0.95
        )

        try:
            # Use async generation
            response = await self.client.aio.models.generate_content(
                model=self.model_id,
                contents=formatted_history,
                config=config
            )
            
            # Extract Thinking Process
            thinking = ""
            text_response = ""
            tool_calls_log = ""
            
            if response.candidates:
                candidate = response.candidates[0]
                for part in candidate.content.parts:
                    if hasattr(part, 'thought') and part.thought:
                        thinking += part.text + "\n"
                    elif part.text:
                         text_response += part.text
                    elif part.executable_code:
                         tool_calls_log += f"Code: {part.executable_code.code}\n"
                    elif part.code_execution_result:
                         tool_calls_log += f"Result: {part.code_execution_result.output}\n"
            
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
            # Return empty dict to indicate failure without fallback text
            return {}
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
            # Return empty dict to indicate failure without fallback text
            return {}
