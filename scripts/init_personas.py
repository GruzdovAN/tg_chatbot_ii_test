import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient
from src.core.prompts import PERSONAS_LEGACY, BASE_SYSTEM_INSTRUCTION

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def init_personas():
    """Initializes personas table with legacy hardcoded personas."""
    db = AsyncClickHouseClient()
    
    try:
        await db.init_db()
        
        logger.info("Initializing personas from legacy prompts...")
        
        for persona_id, prompt_template in PERSONAS_LEGACY.items():
            # Create full system prompt by combining base + persona
            full_prompt = BASE_SYSTEM_INSTRUCTION + "\n\n" + prompt_template
            
            await db.upsert_persona(
                persona_id=persona_id,
                name=persona_id.replace("_", " ").title(),
                description=f"Legacy persona: {persona_id}",
                system_prompt_template=full_prompt,
                style_guide="",
                engagement_policy="reactive" if persona_id != "scam_victim" else "proactive",
                proactive_delay_min_minutes=10,
                proactive_delay_max_minutes=60,
            )
            logger.info(f"Initialized persona: {persona_id}")
        
        logger.info("Personas initialization complete.")
        
    except Exception as e:
        logger.error(f"Error initializing personas: {e}", exc_info=True)
    finally:
        if db._client:
            db._client.close()

if __name__ == "__main__":
    asyncio.run(init_personas())
