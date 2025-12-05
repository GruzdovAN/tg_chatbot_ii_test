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
ORDER BY (chat_id, timestamp)

