CREATE TABLE IF NOT EXISTS scam_messages (
    timestamp DateTime,
    chat_id Int64,
    sender Enum('scammer' = 1, 'bot' = 2),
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

CREATE TABLE IF NOT EXISTS bot_personas (
    name String,
    description String,
    base_prompt String,
    created_at DateTime DEFAULT now()
) ENGINE = MergeTree()
ORDER BY name;

CREATE TABLE IF NOT EXISTS scam_targets (
    chat_id Int64,
    username String DEFAULT '',
    status Enum('active' = 1, 'paused' = 2, 'blocked' = 3) DEFAULT 'active',
    persona String DEFAULT 'default',
    target_role String DEFAULT 'scammer',
    context_log String DEFAULT '',
    bot_style_analysis String DEFAULT '',
    target_style_analysis String DEFAULT '',
    generated_system_prompt String DEFAULT '',
    created_at DateTime DEFAULT now(),
    notes String DEFAULT ''
) ENGINE = MergeTree()
ORDER BY chat_id;

