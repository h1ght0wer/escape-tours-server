const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const cors = require('cors');
const rateLimit = require('express-rate-limit');
const path = require('path');
const { storyOps, statsOps, lobbyOps, playerOps, gameStateOps, uuidv4 } = require('./db');
const { generateJoinCode } = require('./ws/lobby');

const app = express();
const server = http.createServer(app);
const wss = new WebSocket.Server({ server, path: '/ws' });
app.use(cors());
app.use(express.json({ limit: '1mb' }));
app.use(rateLimit({ windowMs: 15 * 60 * 1000, max: 100 }));
app.use('/admin', express.static(path.join(__dirname, 'admin')));
app.get('/health', (req, res) => { res.json({ status: 'ok', uptime: process.uptime() }); });

app.get('/api/stories', (req, res) => {
  const solo = req.query.solo === 'true', group = req.query.group === 'true';
  let stories = (solo && group) ? storyOps.findAll.all() : solo ? storyOps.findSolo.all() : group ? storyOps.findGroup.all() : storyOps.findAll.all();
  res.json(stories.map(s => ({ ...s, storyData: JSON.parse(s.storyData) })));
});
app.get('/api/stories/:id', (req, res) => {
  const story = storyOps.findById.get(req.params.id);
  if (!story) return res.status(404).json({ error: 'Story not found' });
  res.json({ ...story, storyData: JSON.parse(story.storyData) });
});
app.post('/api/stories', (req, res) => {
  const { name, description, minParticipants, maxParticipants, soloPlay, groupPlay, storyData } = req.body;
  if (!name || !description || !storyData) return res.status(400).json({ error: 'Missing required fields' });
  const id = uuidv4();
  storyOps.insert.run(id, name, description, minParticipants || 1, maxParticipants || 6, soloPlay !== false ? 1 : 0, groupPlay !== false ? 1 : 0, typeof storyData === 'object' ? JSON.stringify(storyData) : storyData);
  statsOps.insert.run(id);
  res.status(201).json({ id, name, description });
});
app.delete('/api/stories/:id', (req, res) => { storyOps.delete.run(req.params.id); res.json({ message: 'Story deleted' }); });
app.get('/api/stats', (req, res) => { res.json(statsOps.findAll.all()); });
app.post('/api/complete', (req, res) => {
  const { storyId, lobbyId, completionTimeMs, wrongGuesses, hintsUsed, mode } = req.body;
  if (!storyId || !mode) return res.status(400).json({ error: 'storyId and mode required' });
  if (mode !== 'solo' && mode !== 'group') return res.status(400).json({ error: 'mode must be solo or group' });
  if (mode === 'group' && !lobbyId) return res.status(400).json({ error: 'lobbyId required for group mode' });
  const story = storyOps.findById.get(storyId);
  if (!story) return res.status(404).json({ error: 'Story not found' });
  if (mode === 'solo') statsOps.recordSoloCompletion.run(storyId);
  else statsOps.recordGroupCompletion.run(storyId);
  const allStats = statsOps.findByStoryId.run(storyId);
  const totalGames = mode === 'solo' ? (allStats.soloGames || 0) : (allStats.groupGames || 0);
  const currentAvgTime = allStats.avgCompletionTimeMs || 0;
  const newAvgTime = currentAvgTime > 0
    ? Math.round((currentAvgTime * (totalGames - 1) + completionTimeMs) / totalGames)
    : completionTimeMs;
  let avgWrong = 0, avgHints = 0;
  if (wrongGuesses && typeof wrongGuesses === 'object') {
    const vals = Object.values(wrongGuesses);
    if (vals.length > 0) avgWrong = Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  }
  if (hintsUsed && typeof hintsUsed === 'object') {
    const vals = Object.values(hintsUsed);
    if (vals.length > 0) avgHints = Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  }
  if (!allStats.avgWrongGuesses) avgWrong = allStats.avgWrongGuesses || 0;
  if (!allStats.avgHintsUsed) avgHints = allStats.avgHintsUsed || 0;
  statsOps.updateAvgStats.run(newAvgTime, avgWrong, avgHints, storyId);
  res.json({ message: 'Completion recorded', stats: { totalGames, avgCompletionTimeMs: newAvgTime, avgWrongGuesses: avgWrong, avgHintsUsed: avgHints } });
});

app.get('/api/lobbies', (req, res) => {
  const lobbies = lobbyOps.findActive.all();
  res.json(lobbies.map(l => ({ ...l, players: playerOps.findByLobby.all(l.id).map(p => ({ id: p.id, nickname: p.nickname, role: p.role })), currentStep: (gameStateOps.findByLobby.get(l.id) || { currentStep: 0 }).currentStep })));
});
app.get('/api/lobbies/:id', (req, res) => {
  const lobby = lobbyOps.findById.get(req.params.id);
  if (!lobby) return res.status(404).json({ error: 'Lobby not found' });
  res.json({ ...lobby, players: playerOps.findByLobby.all(lobby.id).map(p => ({ id: p.id, nickname: p.nickname, role: p.role })), currentStep: (gameStateOps.findByLobby.get(lobby.id) || { currentStep: 0 }).currentStep });
});
app.post('/api/lobbies', (req, res) => {
  const { storyId, minPlayers } = req.body;
  if (!storyId) return res.status(400).json({ error: 'storyId required' });
  const story = storyOps.findById.get(storyId);
  if (!story) return res.status(404).json({ error: 'Story not found' });
  const hostId = uuidv4(), lobbyId = uuidv4();
  lobbyOps.insert.run(lobbyId, storyId, generateJoinCode(), hostId, minPlayers || story.minParticipants);
  playerOps.insert.run(uuidv4(), lobbyId, hostId, req.body.nickname || 'Host', 'host');
  gameStateOps.insert.run(lobbyId);
  const created = lobbyOps.findById.get(lobbyId);
  res.status(201).json({ lobbyId, joinCode: created.joinCode, storyName: story.name, minPlayers: minPlayers || story.minParticipants });
});
app.post('/api/lobbies/join', (req, res) => {
  const { joinCode, nickname, userId } = req.body;
  if (!joinCode || !nickname) return res.status(400).json({ error: 'joinCode and nickname required' });
  const lobby = lobbyOps.findByJoinCode.get(joinCode);
  if (!lobby) return res.status(404).json({ error: 'Invalid join code' });
  if (lobby.status !== 'waiting') return res.status(400).json({ error: 'Lobby not accepting players' });
  const uid = userId || uuidv4();
  if (playerOps.findByLobbyAndUser.get(lobby.id, uid)) return res.status(409).json({ error: 'User already in lobby' });
  playerOps.insert.run(uuidv4(), lobby.id, uid, nickname, 'player');
  const players = playerOps.findByLobby.all(lobby.id);
  const gs = gameStateOps.findByLobby.get(lobby.id);
  res.json({ lobbyId: lobby.id, lobbyStatus: lobby.status, userId: uid, players: players.map(p => ({ id: p.id, nickname: p.nickname, role: p.role })), currentStep: gs ? gs.currentStep : 0, hostId: lobby.hostId, canStart: players.length >= lobby.minPlayers });
});
app.post('/api/lobbies/:id/leave', (req, res) => {
  const { userId } = req.body;
  if (!userId) return res.status(400).json({ error: 'userId required' });
  playerOps.deleteById.run(req.params.id, userId);
  const players = playerOps.findByLobby.all(req.params.id);
  const lobby = lobbyOps.findById.get(req.params.id);
  if (players.length === 0) { lobbyOps.delete.run(req.params.id); gameStateOps.delete.run(req.params.id); return res.json({ message: 'Lobby destroyed', players: [] }); }
  if (lobby.hostId === userId) { const nh = players[0]; lobbyOps.update.run(nh.userId, req.params.id); playerOps.updateRole.run('host', req.params.id, nh.userId); }
  res.json({ players: players.map(p => ({ id: p.id, nickname: p.nickname, role: p.role })) });
});
app.get('/api/admin/lobbies', (req, res) => {
  const lobbies = lobbyOps.findActive.all();
  res.json(lobbies.map(l => {
    const players = playerOps.findByLobby.all(l.id);
    const gs = gameStateOps.findByLobby.get(l.id);
    const story = storyOps.findById.get(l.storyId);
    return { lobbyId: l.id, joinCode: l.joinCode, storyName: story ? story.name : 'Unknown', status: l.status, currentStep: gs ? gs.currentStep : 0, totalSteps: story?.storyData ? (JSON.parse(story.storyData).steps?.length || 0) : 0, players: players.map(p => ({ nickname: p.nickname, role: p.role })), playerCount: players.length, createdAt: l.createdAt, startedAt: l.startedAt };
  }));
});

function broadcastState(lobbyId, excludeWs) {
  const lobby = lobbyOps.findById.get(lobbyId);
  if (!lobby) return;
  const players = playerOps.findByLobby.all(lobbyId);
  const gs = gameStateOps.findByLobby.get(lobbyId);
  wss.clients.forEach(c => {
    if (c.readyState === WebSocket.OPEN && c !== excludeWs) c.send(JSON.stringify({ type: 'stateUpdate', lobbyId, status: lobby.status, currentStep: gs ? gs.currentStep : 0, players: players.map(p => ({ id: p.id, nickname: p.nickname, role: p.role })), wrongGuesses: gs ? gs.wrongGuesses : '{}', hintsUsed: gs ? gs.hintsUsed : '{}' }));
  });
}
let wsCounter = 0;
wss.on('connection', (ws) => {
  let playerId = null, lobbyId = null;
  ws.isAlive = true;
  ws.on('pong', () => { ws.isAlive = true; });
  ws.on('message', (data) => {
    try {
      const msg = JSON.parse(data);
      if (msg.type === 'auth') { playerId = msg.playerId; lobbyId = msg.lobbyId; }
      else if (msg.type === 'advanceStep' && playerId && lobbyId) {
        const l = lobbyOps.findById.get(lobbyId);
        if (l && l.status === 'active') {
          const p = playerOps.findByLobbyAndUser.get(lobbyId, playerId);
          if (p && p.role === 'host') {
            const gs = gameStateOps.findByLobby.get(lobbyId);
            const ns = (gs ? gs.currentStep : 0) + 1;
            const nh = JSON.stringify([...(gs ? JSON.parse(gs.stepHistory) : []), { step: ns, timestamp: new Date().toISOString() }]);
            gameStateOps.updateStep.run(ns, nh, lobbyId);
            broadcastState(lobbyId, ws);
          }
        }
      }
      else if (msg.type === 'wrongGuess' && playerId && lobbyId) {
        wsCounter++;
        gameStateOps.incrementWrongGuesses.run('$.' + playerId + '_' + wsCounter, '$.' + playerId + '_' + wsCounter, lobbyId);
        broadcastState(lobbyId, ws);
      }
      else if (msg.type === 'hintUsed' && playerId && lobbyId) {
        wsCounter++;
        gameStateOps.incrementHintsUsed.run('$.' + playerId + '_' + wsCounter, '$.' + playerId + '_' + wsCounter, lobbyId);
        broadcastState(lobbyId, ws);
      }
      else if (msg.type === 'startStory' && playerId && lobbyId) {
        const l = lobbyOps.findById.get(lobbyId);
        if (l && l.hostId === playerId) { lobbyOps.updateStatus.run('active', 'active', 'finished', lobbyId); broadcastState(lobbyId, ws); }
      }
      else if (msg.type === 'gameComplete' && playerId && lobbyId) {
        const l = lobbyOps.findById.get(lobbyId);
        const gs = gameStateOps.findByLobby.get(lobbyId);
        if (!gs) { broadcastState(lobbyId, ws); return; }
        const ns = (gs.currentStep || 0) + 1;
        const story = l ? storyOps.findById.get(l.storyId) : null;
        const totalSteps = story && story.storyData ? (JSON.parse(story.storyData).steps?.length || 0) : 0;
        if (ns > totalSteps) {
          lobbyOps.updateStatus.run('finished', '', 'finished', lobbyId);
          wss.clients.forEach(c => {
            if (c.readyState === WebSocket.OPEN) {
              c.send(JSON.stringify({ type: 'gameComplete', lobbyId, stats: { currentStep: gs.currentStep, totalSteps, wrongGuesses: gs.wrongGuesses, hintsUsed: gs.hintsUsed, playerCount: playerOps.findByLobby.all(lobbyId).length } }));
            }
          });
        } else {
          const nh = JSON.stringify([...JSON.parse(gs.stepHistory), { step: ns, timestamp: new Date().toISOString() }]);
          gameStateOps.updateStep.run(ns, nh, lobbyId);
          broadcastState(lobbyId, ws);
        }
      }
    } catch (err) { console.error('WS error:', err); }
  });
  ws.on('close', () => { if (lobbyId) broadcastState(lobbyId, null); });
});
const heartbeat = setInterval(() => { wss.clients.forEach(c => { if (c.isAlive === false) return c.terminate(); c.isAlive = false; c.ping(); }); }, 30000);
const PORT = process.env.PORT || 3001;
server.listen(PORT, () => { console.log('Escape Tours Server running on port ' + PORT); console.log('Admin panel: http://localhost:' + PORT + '/admin'); });
process.on('SIGTERM', () => { clearInterval(heartbeat); server.close(); process.exit(0); });
process.on('SIGINT', () => { clearInterval(heartbeat); server.close(); process.exit(0); });
module.exports = { app, server, wss };
