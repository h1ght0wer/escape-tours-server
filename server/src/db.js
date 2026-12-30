const Database = require('better-sqlite3');
const path = require('path');
const { v4: uuidv4 } = require('uuid');
const fs = require('fs');

const DB_PATH = path.join(__dirname, '..', 'data', 'escape_tours.db');
const dataDir = path.dirname(DB_PATH);
if (!fs.existsSync(dataDir)) {
  fs.mkdirSync(dataDir, { recursive: true });
}

const db = new Database(DB_PATH);
db.pragma('journal_mode = WAL');
db.pragma('foreign_keys = ON');

function initializeSchema() {
  db.exec(`
    CREATE TABLE IF NOT EXISTS stories (
      id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
      minParticipants INTEGER NOT NULL DEFAULT 1, maxParticipants INTEGER NOT NULL DEFAULT 6,
      soloPlay BOOLEAN NOT NULL DEFAULT 1, groupPlay BOOLEAN NOT NULL DEFAULT 1,
      storyData TEXT NOT NULL,
      createdAt TEXT NOT NULL DEFAULT (datetime('now')), updatedAt TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS storyStats (
      id INTEGER PRIMARY KEY AUTOINCREMENT, storyId TEXT NOT NULL UNIQUE,
      soloGames INTEGER NOT NULL DEFAULT 0, groupGames INTEGER NOT NULL DEFAULT 0,
      totalCompletions INTEGER NOT NULL DEFAULT 0,
      avgCompletionTimeMs INTEGER NOT NULL DEFAULT 0,
      avgWrongGuesses INTEGER NOT NULL DEFAULT 0, avgHintsUsed INTEGER NOT NULL DEFAULT 0,
      FOREIGN KEY (storyId) REFERENCES stories(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS lobbies (
      id TEXT PRIMARY KEY, storyId TEXT NOT NULL, joinCode TEXT NOT NULL UNIQUE,
      status TEXT NOT NULL DEFAULT 'waiting', hostId TEXT NOT NULL, minPlayers INTEGER NOT NULL,
      createdAt TEXT NOT NULL DEFAULT (datetime('now')), updatedAt TEXT NOT NULL DEFAULT (datetime('now')), startedAt TEXT, finishedAt TEXT,
      FOREIGN KEY (storyId) REFERENCES stories(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS lobbyPlayers (
      id TEXT PRIMARY KEY, lobbyId TEXT NOT NULL, userId TEXT NOT NULL,
      nickname TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'player',
      joinedAt TEXT NOT NULL DEFAULT (datetime('now')),
      FOREIGN KEY (lobbyId) REFERENCES lobbies(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS lobbyGameState (
      lobbyId TEXT PRIMARY KEY, currentStep INTEGER NOT NULL DEFAULT 0,
      stepHistory TEXT NOT NULL DEFAULT '[]', wrongGuesses TEXT NOT NULL DEFAULT '{}',
      hintsUsed TEXT NOT NULL DEFAULT '{}',
      FOREIGN KEY (lobbyId) REFERENCES lobbies(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS messageQueue (
      id TEXT PRIMARY KEY, lobbyId TEXT NOT NULL, playerId TEXT NOT NULL,
      action TEXT NOT NULL, data TEXT NOT NULL, timestamp TEXT NOT NULL,
      processed BOOLEAN NOT NULL DEFAULT 0,
      createdAt TEXT NOT NULL DEFAULT (datetime('now')),
      FOREIGN KEY (lobbyId) REFERENCES lobbies(id) ON DELETE CASCADE
    );
    CREATE INDEX IF NOT EXISTS idx_lobbies_status ON lobbies(status);
    CREATE INDEX IF NOT EXISTS idx_lobbies_joincode ON lobbies(joinCode);
    CREATE INDEX IF NOT EXISTS idx_lobbyplayers_lobby ON lobbyPlayers(lobbyId);
    CREATE INDEX IF NOT EXISTS idx_messagequeue_lobby ON messageQueue(lobbyId, processed);
    CREATE INDEX IF NOT EXISTS idx_storystats_story ON storyStats(storyId);
  `);
}

initializeSchema();

initializeSchema();

const storyOps = {
  insert: db.prepare('INSERT INTO stories (id, name, description, minParticipants, maxParticipants, soloPlay, groupPlay, storyData) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'),
  findById: db.prepare('SELECT * FROM stories WHERE id = ?'),
  findAll: db.prepare('SELECT * FROM stories ORDER BY createdAt DESC'),
  findSolo: db.prepare('SELECT * FROM stories WHERE soloPlay = 1 ORDER BY createdAt DESC'),
  findGroup: db.prepare('SELECT * FROM stories WHERE groupPlay = 1 ORDER BY createdAt DESC'),
  update: db.prepare('UPDATE stories SET name=?, description=?, minParticipants=?, maxParticipants=?, soloPlay=?, groupPlay=?, storyData=?, updatedAt=datetime(\'now\') WHERE id=?'),
  delete: db.prepare('DELETE FROM stories WHERE id = ?')
};

const statsOps = {
  findByStoryId: db.prepare('SELECT * FROM storyStats WHERE storyId = ?'),
  insert: db.prepare('INSERT OR IGNORE INTO storyStats (storyId) VALUES (?)'),
  recordSoloCompletion: db.prepare('INSERT INTO storyStats (storyId, soloGames, totalCompletions) VALUES (?, 1, 1) ON CONFLICT(storyId) DO UPDATE SET soloGames = soloGames + 1, totalCompletions = totalCompletions + 1'),
  recordGroupCompletion: db.prepare('INSERT INTO storyStats (storyId, groupGames, totalCompletions) VALUES (?, 1, 1) ON CONFLICT(storyId) DO UPDATE SET groupGames = groupGames + 1, totalCompletions = totalCompletions + 1'),
  updateAvgStats: db.prepare('UPDATE storyStats SET avgCompletionTimeMs=?, avgWrongGuesses=?, avgHintsUsed=? WHERE storyId=?'),
  findAll: db.prepare('SELECT ss.*, s.name as storyName FROM storyStats ss JOIN stories s ON ss.storyId = s.id ORDER BY ss.totalCompletions DESC')
};

const lobbyOps = {
  insert: db.prepare('INSERT INTO lobbies (id, storyId, joinCode, hostId, minPlayers) VALUES (?, ?, ?, ?, ?)'),
  findById: db.prepare('SELECT * FROM lobbies WHERE id = ?'),
  findByJoinCode: db.prepare('SELECT * FROM lobbies WHERE joinCode = ?'),
  findActive: db.prepare("SELECT * FROM lobbies WHERE status = 'waiting' OR status = 'active' ORDER BY createdAt DESC"),
  updateStatus: db.prepare('UPDATE lobbies SET status = ?, startedAt = CASE WHEN ? = \'active\' AND status = \'waiting\' THEN datetime(\'now\') ELSE startedAt END, finishedAt = CASE WHEN ? = \'finished\' AND status != \'finished\' THEN datetime(\'now\') ELSE finishedAt END WHERE id = ?'),
  update: db.prepare('UPDATE lobbies SET hostId = ?, updatedAt = datetime(\'now\') WHERE id = ?'),
  delete: db.prepare('DELETE FROM lobbies WHERE id = ?')
};

const playerOps = {
  insert: db.prepare('INSERT INTO lobbyPlayers (id, lobbyId, userId, nickname, role) VALUES (?, ?, ?, ?, ?)'),
  findByLobby: db.prepare('SELECT * FROM lobbyPlayers WHERE lobbyId = ? ORDER BY joinedAt'),
  findByLobbyAndUser: db.prepare('SELECT * FROM lobbyPlayers WHERE lobbyId = ? AND userId = ?'),
  deleteById: db.prepare('DELETE FROM lobbyPlayers WHERE lobbyId = ? AND id = ?'),
  delete: db.prepare('DELETE FROM lobbyPlayers WHERE lobbyId = ? AND userId = ?'),
  updateRole: db.prepare('UPDATE lobbyPlayers SET role = ? WHERE lobbyId = ? AND userId = ?')
};

const gameStateOps = {
  findByLobby: db.prepare('SELECT * FROM lobbyGameState WHERE lobbyId = ?'),
  insert: db.prepare('INSERT INTO lobbyGameState (lobbyId, currentStep) VALUES (?, 0)'),
  updateStep: db.prepare('UPDATE lobbyGameState SET currentStep = ?, stepHistory = ? WHERE lobbyId = ?'),
  incrementWrongGuesses: db.prepare('UPDATE lobbyGameState SET wrongGuesses = json_set(wrongGuesses, ?, COALESCE(json_extract(wrongGuesses, ?), 0) + 1) WHERE lobbyId = ?'),
  incrementHintsUsed: db.prepare('UPDATE lobbyGameState SET hintsUsed = json_set(hintsUsed, ?, COALESCE(json_extract(hintsUsed, ?), 0) + 1) WHERE lobbyId = ?'),
  delete: db.prepare('DELETE FROM lobbyGameState WHERE lobbyId = ?')
};

const queueOps = {
  insert: db.prepare('INSERT INTO messageQueue (id, lobbyId, playerId, action, data, timestamp) VALUES (?, ?, ?, ?, ?, ?)'),
  getUnprocessed: db.prepare('SELECT mq.*, lg.currentStep FROM messageQueue mq JOIN lobbyGameState lg ON mq.lobbyId = lg.lobbyId WHERE mq.lobbyId = ? AND mq.processed = 0 ORDER BY mq.timestamp ASC'),
  markProcessed: db.prepare('UPDATE messageQueue SET processed = 1 WHERE id = ?'),
  deleteProcessed: db.prepare('DELETE FROM messageQueue WHERE lobbyId = ? AND processed = 1')
};

module.exports = { db, storyOps, statsOps, lobbyOps, playerOps, gameStateOps, queueOps, uuidv4 };

