-- Migration to Universal RolePlay Bot Platform
-- Creates new universal tables alongside legacy ones for backward compatibility

-- Table: personas (Dynamic Persona Configuration)
-- Replaces hardcoded PERSONAS dict from prompts.py
CREATE TABLE IF NOT EXISTS personas (
    id String,  -- Unique identifier (slug, e.g., 'default', 'scam_victim', 'caring_father')
    name String,  -- Display name
    description String DEFAULT '',  -- Short description
    system_prompt_template String DEFAULT '',  -- Main system prompt template
    style_guide String DEFAULT '',  -- Style instructions
    engagement_policy String DEFAULT 'reactive',  -- 'reactive' (wait for user) or 'proactive' (initiate)
    proactive_delay_min_minutes Int32 DEFAULT 10,  -- Min delay for proactive messages
    proactive_delay_max_minutes Int32 DEFAULT 60,  -- Max delay for proactive messages
    dynamic_context_fields String DEFAULT '{}',  -- JSON schema for context fields
    created_at DateTime DEFAULT now(),
    updated_at DateTime DEFAULT now()
) ENGINE = MergeTree()
ORDER BY id;

-- Table: conversations (Universal conversation sessions)
-- Replaces scam_targets
CREATE TABLE IF NOT EXISTS conversations (
    chat_id Int64,
    username String DEFAULT '',
    status Enum('active' = 1, 'paused' = 2, 'blocked' = 3) DEFAULT 'active',
    agent_persona String DEFAULT 'default',  -- References personas.id
    user_role String DEFAULT 'user',  -- Role of the user (e.g., 'student', 'client', 'scammer')
    context_log String DEFAULT '',  -- Mental map / context memory
    agent_style_analysis String DEFAULT '',  -- Analysis of agent's style
    user_style_analysis String DEFAULT '',  -- Analysis of user's style
    generated_system_prompt String DEFAULT '',  -- Dynamically generated prompt
    created_at DateTime DEFAULT now(),
    updated_at DateTime DEFAULT now(),
    notes String DEFAULT ''
) ENGINE = MergeTree()
ORDER BY chat_id;

-- Table: messages (Universal message history)
-- Replaces scam_messages
CREATE TABLE IF NOT EXISTS messages (
    timestamp DateTime,
    chat_id Int64,
    sender Enum('user' = 1, 'agent' = 2),  -- Universal: user (собеседник) / agent (бот)
    content String,
    media_type String DEFAULT 'text',
    thinking_process String DEFAULT '',
    tool_calls String DEFAULT '',
    input_tokens Int32 DEFAULT 0,
    output_tokens Int32 DEFAULT 0,
    cost Float64 DEFAULT 0.0,
    model String DEFAULT ''
) ENGINE = MergeTree()
ORDER BY (chat_id, timestamp);

-- Migrate existing bot_personas to personas if it exists
-- This will populate personas with existing data
-- Note: This migration will be handled by init_personas.py script instead
-- to avoid SQL complexity with conditional INSERT
