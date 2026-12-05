from pathlib import Path
import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS groups (
  chat_id INTEGER PRIMARY KEY,
  title TEXT NOT NULL DEFAULT '',
  joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sudo_users (
  user_id INTEGER PRIMARY KEY,
  added_by INTEGER NOT NULL,
  added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS user_warnings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  reason TEXT NOT NULL,
  issued_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_warnings_chat_user ON user_warnings(chat_id, user_id);
CREATE TABLE IF NOT EXISTS global_bans (
  user_id INTEGER PRIMARY KEY,
  reason TEXT NOT NULL DEFAULT '',
  issued_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS global_ban_applied (
  user_id INTEGER NOT NULL,
  chat_id INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(user_id, chat_id)
);
CREATE INDEX IF NOT EXISTS idx_global_ban_applied_user ON global_ban_applied(user_id);
CREATE TABLE IF NOT EXISTS trusted_domains (
  chat_id INTEGER NOT NULL,
  domain TEXT NOT NULL,
  created_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(chat_id, domain)
);
CREATE TABLE IF NOT EXISTS fraud_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  message_id INTEGER NOT NULL,
  score INTEGER NOT NULL,
  reasons TEXT NOT NULL,
  action TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_fraud_events_chat ON fraud_events(chat_id, created_at);
CREATE TABLE IF NOT EXISTS group_daily_stats (
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  message_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(chat_id, user_id, day)
);
CREATE INDEX IF NOT EXISTS idx_group_daily_stats_day ON group_daily_stats(chat_id, day);
CREATE TABLE IF NOT EXISTS chatbot_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_chatbot_history ON chatbot_messages(chat_id, id);
CREATE TABLE IF NOT EXISTS member_activity (
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  last_message_at TEXT NOT NULL,
  warned_at TEXT,
  PRIMARY KEY(chat_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_member_activity_last_seen ON member_activity(chat_id, last_message_at);
CREATE TABLE IF NOT EXISTS help_tickets (
  ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  support_chat_id INTEGER NOT NULL,
  subject TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_help_tickets_user ON help_tickets(user_id, status);
CREATE TABLE IF NOT EXISTS help_ticket_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_id INTEGER NOT NULL,
  sender_id INTEGER NOT NULL,
  sender_type TEXT NOT NULL,
  message_text TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(ticket_id) REFERENCES help_tickets(ticket_id)
);
CREATE TABLE IF NOT EXISTS smart_poll_results (
  poll_id TEXT PRIMARY KEY,
  total_voters INTEGER NOT NULL DEFAULT 0,
  options_json TEXT NOT NULL DEFAULT '[]',
  is_closed INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS smart_polls (
  poll_id TEXT PRIMARY KEY,
  chat_id INTEGER NOT NULL,
  message_id INTEGER NOT NULL,
  question TEXT NOT NULL,
  created_by INTEGER,
  is_election INTEGER NOT NULL DEFAULT 0,
  closed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_smart_polls_chat ON smart_polls(chat_id, created_at);
CREATE TABLE IF NOT EXISTS blocked_words (
  chat_id INTEGER NOT NULL,
  word TEXT NOT NULL,
  created_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(chat_id, word)
);
CREATE TABLE IF NOT EXISTS game_sessions (
  game_id TEXT PRIMARY KEY,
  chat_id INTEGER NOT NULL,
  game_type TEXT NOT NULL,
  state_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'waiting',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_game_sessions_chat_type ON game_sessions(chat_id, game_type, status);
CREATE TABLE IF NOT EXISTS sm_feed_sources (
  chat_id INTEGER NOT NULL,
  platform TEXT NOT NULL,
  source_id TEXT NOT NULL,
  last_item_id TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(chat_id, platform, source_id)
);
CREATE INDEX IF NOT EXISTS idx_sm_feed_enabled ON sm_feed_sources(enabled, platform);
CREATE TABLE IF NOT EXISTS music_radio_stations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL COLLATE NOCASE UNIQUE,
  url TEXT NOT NULL,
  added_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS remote_control_groups (
  chat_id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  enabled_by INTEGER NOT NULL,
  enabled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS complaint_cases (
  case_id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  support_chat_id INTEGER NOT NULL,
  subject TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',
  is_anonymous INTEGER NOT NULL DEFAULT 0,
  action_details TEXT,
  acted_by INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_complaint_cases_user ON complaint_cases(user_id, status);
CREATE TABLE IF NOT EXISTS complaint_attachments (
  attachment_id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id INTEGER NOT NULL,
  source_chat_id INTEGER NOT NULL,
  source_message_id INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('pdf', 'evidence')),
  file_name TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(case_id) REFERENCES complaint_cases(case_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_complaint_attachments_case ON complaint_attachments(case_id);
CREATE TABLE IF NOT EXISTS complaint_responses (
  case_id INTEGER NOT NULL,
  field_key TEXT NOT NULL,
  answer TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(case_id, field_key),
  FOREIGN KEY(case_id) REFERENCES complaint_cases(case_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_complaint_responses_case ON complaint_responses(case_id);
CREATE TABLE IF NOT EXISTS join_safety_settings (
  chat_id INTEGER PRIMARY KEY,
  enabled INTEGER NOT NULL DEFAULT 0,
  updated_by INTEGER,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS group_security_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  message_id INTEGER NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_group_security_messages_user_time
  ON group_security_messages(chat_id, user_id, created_at);
CREATE TABLE IF NOT EXISTS group_security_joins (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  joined_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_group_security_joins_time
  ON group_security_joins(chat_id, joined_at);
CREATE TABLE IF NOT EXISTS group_security_captchas (
  challenge_id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  answer INTEGER NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  expires_at REAL NOT NULL,
  UNIQUE(chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS group_security_locks (
  chat_id INTEGER PRIMARY KEY,
  original_permissions TEXT NOT NULL,
  unlock_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS plugin_settings (
  chat_id INTEGER NOT NULL,
  plugin TEXT NOT NULL,
  setting TEXT NOT NULL,
  value TEXT NOT NULL,
  PRIMARY KEY(chat_id, plugin, setting)
);
"""

class Database:
    def __init__(self, path: str):
        self.path = path

    async def initialize(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            cursor = await db.execute('PRAGMA table_info(complaint_cases)')
            complaint_columns = {row[1] for row in await cursor.fetchall()}
            if 'is_anonymous' not in complaint_columns:
                await db.execute('ALTER TABLE complaint_cases ADD COLUMN is_anonymous INTEGER NOT NULL DEFAULT 0')
            await db.commit()

