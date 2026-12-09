CREATE TABLE IF NOT EXISTS campaigns (
  id                TEXT PRIMARY KEY,
  host_name         TEXT NOT NULL,
  host_token_hash   TEXT NOT NULL,
  title             TEXT NOT NULL,
  description       TEXT NOT NULL,
  ruleset           TEXT NOT NULL DEFAULT 'standard',
  castalia_version  TEXT NOT NULL,
  current_level     INTEGER NOT NULL DEFAULT 1,
  current_wp        TEXT NOT NULL DEFAULT 'a1n',
  has_cube          INTEGER NOT NULL DEFAULT 0,
  host_progress_b64 TEXT,
  shared_stash      INTEGER NOT NULL DEFAULT 0,
  atmosphere_addon  INTEGER NOT NULL DEFAULT 0,
  campaign_mode     TEXT NOT NULL DEFAULT 'pilgrimage',
  pilgrimage_scope  TEXT NOT NULL DEFAULT 'full',
  expedition_mode   INTEGER NOT NULL DEFAULT 0,
  total_play_seconds INTEGER NOT NULL DEFAULT 0,
  host_char_name    TEXT,
  host_char_hash    TEXT,
  pilgrimage_invalidated_reason TEXT,
  max_seats         INTEGER NOT NULL DEFAULT 5,
  schedule_text     TEXT NOT NULL,
  recurrence_days   INTEGER DEFAULT 7,
  next_session_utc  TEXT,
  status            TEXT NOT NULL DEFAULT 'recruiting',
  live_join_info    TEXT,
  live_state        TEXT,
  discord_msg_id    TEXT,
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rsvps (
  id                TEXT PRIMARY KEY,
  campaign_id       TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  session_utc       TEXT NOT NULL,
  player_name       TEXT NOT NULL,
  rsvp_token_hash   TEXT NOT NULL,
  join_mode         TEXT NOT NULL DEFAULT 'returning',
  char_name         TEXT NOT NULL,
  char_class        TEXT NOT NULL,
  char_level        INTEGER NOT NULL DEFAULT 1,
  char_wp           TEXT NOT NULL DEFAULT 'a1n',
  build_summary     TEXT NOT NULL DEFAULT '',
  char_hash         TEXT,
  status            TEXT NOT NULL DEFAULT 'confirmed',
  created_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chronicles (
  id                TEXT PRIMARY KEY,
  campaign_id       TEXT NOT NULL REFERENCES campaigns(id),
  completed_at      TEXT NOT NULL,
  sessions_played   INTEGER NOT NULL DEFAULT 1,
  death_count       INTEGER NOT NULL DEFAULT 0,
  total_play_seconds INTEGER NOT NULL DEFAULT 0,
  pilgrimage_scope  TEXT NOT NULL DEFAULT 'full',
  party_roster_json TEXT NOT NULL,
  summary           TEXT NOT NULL,
  screenshot_url    TEXT
);

CREATE TABLE IF NOT EXISTS telemetry_sessions (
  id                TEXT PRIMARY KEY,
  install_id        TEXT NOT NULL,
  event_type        TEXT NOT NULL DEFAULT 'session_end',
  mode              TEXT NOT NULL DEFAULT 'solo',
  campaign_id       TEXT,
  mod_version       TEXT NOT NULL DEFAULT '',
  expedition_mode   INTEGER NOT NULL DEFAULT 0,
  atmosphere_addon  INTEGER NOT NULL DEFAULT 0,
  os_platform       TEXT NOT NULL DEFAULT '',
  char_class        TEXT,
  is_hardcore       INTEGER NOT NULL DEFAULT 0,
  start_level       INTEGER,
  end_level         INTEGER,
  start_gold        INTEGER,
  end_gold          INTEGER,
  start_wp          TEXT,
  end_wp            TEXT,
  quest_position    TEXT,
  quests_completed  INTEGER,
  has_died          INTEGER NOT NULL DEFAULT 0,
  session_deaths    INTEGER NOT NULL DEFAULT 0,
  build_summary     TEXT,
  session_seconds   INTEGER NOT NULL DEFAULT 0,
  timeline_json     TEXT,
  feedback_rating   TEXT,
  feedback_note     TEXT,
  created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telem_install ON telemetry_sessions(install_id);
CREATE INDEX IF NOT EXISTS idx_telem_created ON telemetry_sessions(created_at);

CREATE TABLE IF NOT EXISTS difficulty_index_snapshots (
  mod_version TEXT NOT NULL,
  diff        TEXT NOT NULL,
  zone_name   TEXT NOT NULL,
  idx         REAL NOT NULL,
  burst       REAL NOT NULL,
  attr        REAL NOT NULL,
  endur       REAL NOT NULL,
  mix         REAL NOT NULL,
  alvl        INTEGER NOT NULL DEFAULT 0,
  clvl        INTEGER NOT NULL DEFAULT 0,
  updated_at  TEXT NOT NULL,
  PRIMARY KEY (mod_version, diff, zone_name)
);
CREATE INDEX IF NOT EXISTS idx_diff_snap_ver ON difficulty_index_snapshots(mod_version);
