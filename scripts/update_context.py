import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.core.ai_engine import AIEngine
from src.core.database import AsyncClickHouseClient
from src.core.prompts import PERSONAS

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def update_context(days: int, target_id: int | None):
    """Updates the mental map context for targets."""
    
    db = AsyncClickHouseClient()
    ai = AIEngine()
    
    logger.info(f"Starting context update (Days: {days}, Target: {target_id or 'ALL'})...")
    
    try:
        # Initialize DB (to ensure schemas are ready if run standalone)
        await db.init_db() # Might not be needed if DB exists, but safer.
        
        targets = []
        if target_id:
            info = await db.get_target_info(target_id)
            if info:
                targets.append({'chat_id': target_id, **info})
        else:
            # Get all active targets (we need target_role and persona, so let's fetch full info)
            # get_active_targets only returns chat_id and persona.
            # We need to iterate and fetch info or update get_active_targets.
            # Let's query DB directly for efficiency here.
            query = "SELECT chat_id, persona, target_role FROM scam_targets WHERE status = 'active'"
            rows = await db.query(query)
            targets = [{'chat_id': r[0], 'persona': r[1], 'target_role': r[2]} for r in rows]
            
        logger.info(f"Found {len(targets)} targets to analyze.")
        
        for target in targets:
            chat_id = target['chat_id']
            persona_key = target['persona']
            target_role = target['target_role']
            
            # Get human readable persona name if key exists in PERSONAS dict keys
            # Actually the prompt expects the persona description or name.
            # Let's pass the key, AI Engine knows PERSONAS? 
            # No, analyze_conversation_context uses the string passed as bot_persona.
            # So we should pass the description or the key?
            # In ai_engine.py: prompt = f"Ты — **{bot_persona}**..."
            # If we pass 'caring_father', it's just a string. Better pass the description or a nice name.
            # Let's pass "Persona: {key}" or use the dictionary content?
            # Ideally we pass the full persona description from PERSONAS[key]
            bot_persona_desc = PERSONAS.get(persona_key, "Обычный человек")
            
            logger.info(f"Analyzing Target {chat_id} (Role: {target_role})...")
            
            # Fetch History
            # Calculate limit based on days? No, get_history uses limit count.
            # We need history by date. get_history is by limit.
            # Let's fetch 100 messages and filter by date in python or add method to DB.
            # For simplicity, let's fetch last 100 messages.
            history = await db.get_history(chat_id, limit=100)
            
            if not history:
                logger.info(f"No history for {chat_id}. Skipping.")
                continue
                
            # Filter by days
            cutoff = datetime.now() - timedelta(days=days)
            recent_history = [msg for msg in history if msg['timestamp'] >= cutoff]
            
            if not recent_history:
                logger.info(f"No recent history (last {days} days) for {chat_id}. Skipping.")
                continue
                
            # Analyze
            # We use the new style analysis method
            # It returns a dict: bot_style, target_style, context_log, suggested_prompt
            
            analysis_result = await ai.analyze_style_and_context(
                history=recent_history,
                current_persona_prompt=bot_persona_desc
            )
            
            if analysis_result:
                # Update Style Analysis
                await db.update_target_style(
                    chat_id, 
                    analysis_result.get('bot_style', ''), 
                    analysis_result.get('target_style', '')
                )
                
                # Update Context Log
                context_log = analysis_result.get('context_log', '')
                if context_log:
                     await db.update_target_context(chat_id, context_log)
                
                # Update Generated Prompt
                suggested_prompt = analysis_result.get('suggested_prompt', '')
                if suggested_prompt:
                    await db.update_generated_prompt(chat_id, suggested_prompt)
                    logger.info(f"New System Prompt Generated for {chat_id}.")
                    
                logger.info(f"Analysis complete for {chat_id}.")
            else:
                logger.warning(f"AI returned empty analysis for {chat_id}.")
                
    except Exception as e:
        logger.error(f"Error updating context: {e}", exc_info=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Update mental map context for targets.")
    parser.add_argument("--days", type=int, default=3, help="Number of days of history to analyze (default: 3)")
    parser.add_argument("--target_id", type=int, help="Specific target ID to analyze (optional)")
    
    args = parser.parse_args()
    
    asyncio.run(update_context(args.days, args.target_id))
