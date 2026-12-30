# Design Decisions — Escape Tours

> Last updated: 2026-12-25

---

## Phase 2 — Core Gameplay Scenes

### 11. Story Browser Architecture
**Decision:** Use a `TabBar` for filtering (All / Solo / Group) with `StoryCard` components dynamically instantiated from a template. `LocalStore` provides instant offline display; NetworkManager fetches fresh data on connection.

**Rationale:** Stories are the primary entry point for players. A filterable list with cached data gives immediate feedback even when the server is slow or unavailable. `StoryCard` is a reusable component to keep scene code clean.

### 12. Story Data Parsing Strategy
**Decision:** The server returns `storyData` as a parsed JSON `Dictionary`. The Godot client accesses it directly as `story["storyData"]`. If it's a string for some reason, the client attempts to parse it via `JSON.parse_string()`.


### 13. Step Data Structure
**Decision:** Each step in `storyData.steps` is a dictionary with the following keys:
- `text` — the puzzle/riddle text displayed to the player
- `answer` — the correct answer (case-insensitive comparison)
- `wrongAnswers` — array of strings that trigger a "wrong guess" feedback
- `hints` — array of strings displayed sequentially as hints

**Rationale:** This structure supports progressive hint disclosure, explicit wrong-answer feedback (better than generic "wrong" messages), and flexible puzzle content. The server does not validate guesses — all validation happens on the client for solo mode and via WebSocket for group mode.

### 14. Game Scene State Machine
**Decision:** The game scene uses an implicit state machine driven by `_game_completed` (bool) and `_current_step_index` (int). States are: playing, correct-guess-delayed, game-complete. Transitions happen via `await` timers and step index advancement.

**Rationale:** A simple boolean + integer approach avoids the complexity of a full FSM library while providing clear state transitions. The `await get_tree().create_timer()` pattern provides visual feedback ("Correct! Advancing...") before the next step loads.

### 15. Solo vs Group Mode Branching
**Decision:** The `Game` scene branches behavior based on `_mode`:
- **Solo:** The client validates guesses locally, advances steps automatically after correct answers, and records completions via HTTP POST to `/api/complete`.
- **Group:** Wrong guesses and hints are sent via WebSocket. Correct answers show an "Advance Step" button visible only to the host. The host advances steps via `advanceStep` WS message. All players receive state updates via `stateUpdate` WS broadcast.


### 16. WebSocket Auth Flow
**Decision:** After joining a lobby via HTTP POST `/api/lobbies/join`, the client calls `NetworkManager.connect_as_player(lobby_id, player_id)` which sends a `type: "auth"` WS message. This tells the server which WebSocket connection corresponds to which player in which lobby.

**Rationale:** The WebSocket server tracks `playerId` and `lobbyId` per connection to validate permissions (e.g., only the host can call `advanceStep`). Auth must happen after the HTTP join because the server needs to know the player exists in the lobby before accepting WS messages.

### 17. Lobby Scene Design
**Decision:** A single `Lobby` scene with two tabs: "Create" and "Join". The Create tab has nickname + min players inputs. The Join tab has nickname + join code input. Both tabs share the same nickname field (auto-filled from `DeviceManager`).

**Rationale:** Players either create a new lobby or join an existing one. Combining both into one scene with tabs avoids duplicating the nickname input and keeps the UI compact. Pre-filling the nickname from the device ID is a convenience feature.

### 18. Game Over / Results Screen
**Decision:** A dedicated `GameOver` scene displays completion time (formatted as M:SS), mode, wrong guesses count, hints used count, and a star rating (1-3 stars) based on performance thresholds.

**Rationale:** Players want to see their performance summary after completing a story. The star rating provides a quick gamified assessment:
- 3 stars: 0-1 wrong guesses AND 0-1 hints
- 2 stars: 2-3 wrong guesses OR 2 hints

### 19. Connection Toggle on Main Menu
**Decision:** The "Connect to Server" button toggles between connect and disconnect based on current status. If connected, clicking disconnects; if disconnected, clicking connects.

**Rationale:** A single button is cleaner than having separate connect/disconnect buttons. Players frequently need to switch server URLs in Settings, which requires reconnecting. The toggle pattern is familiar from apps like Discord.

### 20. Progress Bar in Game Scene
**Decision:** A `ProgressBar` shows step progress as `current_step / total_steps`. The bar fills from left to right as steps are completed. It's visible in both solo and group modes.

**Rationale:** Visual progress feedback is important for player motivation. A progress bar is universally understood and requires no additional explanation.

### 21. Node Reference Pattern with `%` Syntax
**Decision:** All UI scenes use Godot 4's `%NodeName` syntax for onready variables (e.g., `@onready var puzzle_text: Label = %PuzzleText`). This requires child nodes to be named (not just typed) and uses the engine's node path lookup.


### 22. Scene Navigation via Parent Replacement
**Decision:** When navigating between scenes (e.g., Home -> StoryBrowser -> StoryDetail -> Game), the current scene is removed from its parent and replaced with the new scene node. This keeps all scenes as direct children of a common root.

**Rationale:** `change_scene_to_file()` reloads the entire scene tree, which loses state. Using `add_child()` / `remove_child()` preserves the app's state (autoloads, connections) while swapping out the visible content. This is the pattern used by Godot's SceneTree for custom navigation.

### 23. Completion Recording via HTTP POST
**Decision:** After game completion (both solo and group), the client sends an HTTP POST to `/api/complete` with `storyId`, `mode`, `lobbyId` (group only), `completionTimeMs`, `wrongGuesses`, and `hintsUsed`. The server calculates running averages.

**Rationale:** The server is the source of truth for statistics. Recording completions on the server ensures data integrity and enables the stats API to return accurate averages.

### 24. Player Nickname Generation
**Decision:** The nickname is auto-generated from the first 10 characters of the `DeviceManager`'s persistent UUID. Players can override it, but the auto-fill is the default.

**Rationale:** Players shouldn't have to type a name every session. Using a truncated device ID provides a consistent identifier while remaining somewhat anonymous. The device ID persists across sessions via `LocalStore`.

---

## Phase 3 — Planned

- Game Over screen with shareable results
- Animated transitions between scenes
- Loading spinners and error states
- Story creation UI (admin panel for game masters)
- Multi-step puzzle support (riddle chains with interdependent answers)
- Sound effects and background music
- Android export configuration

---

## Files Created (Phase 2)

### Godot Client
- `escape_tours_client/scenes/story_browser/StoryBrowser.gd` — Story listing and filtering
- `escape_tours_client/scenes/story_browser/StoryBrowser.tscn` — Story browser UI
- `escape_tours_client/scenes/story_browser/StoryCard.gd` — Reusable story card component
- `escape_tours_client/scenes/story_browser/StoryCard.tscn` — Story card UI
- `escape_tours_client/scenes/story_detail/StoryDetail.gd` — Story detail view
- `escape_tours_client/scenes/story_detail/StoryDetail.tscn` — Story detail UI
- `escape_tours_client/scenes/lobby/Lobby.gd` — Lobby creation and joining
- `escape_tours_client/scenes/lobby/Lobby.tscn` — Lobby UI
- `escape_tours_client/scenes/game/Game.gd` — Core gameplay scene
- `escape_tours_client/scenes/game/Game.tscn` — Game UI
- `escape_tours_client/scenes/game_over/GameOver.gd` — Results screen
- `escape_tours_client/scenes/game_over/GameOver.tscn` — Results UI
- `escape_tours_client/scenes/home/Home.gd` — Updated with connect toggle
- `escape_tours_client/autoload/NetworkManager.gd` — Added WS helper methods
- `escape_tours_client/project.godot` — Set main scene
- `server/package.json` — Fixed test script to use pytest

---

## Phase 1 (Continued)

### 1-10: See previous entries

### 8. Mobile-First Rendering
**Decision:** `project.godot` uses `renderer/rendering_method = "mobile"`.

**Rationale:** The target audience includes Android devices. The mobile renderer is more performant on low-end hardware.

### 9. Local-First Data Access
**Decision:** `LocalStore` caches all fetched data. UI reads from cache; NetworkManager updates cache on fresh data.

**Rationale:** Provides instant UI updates and offline browsing capability.

### 10. No Main Scene Yet
**Decision:** `run/main_scene` was empty in `project.godot`. **FIXED:** Now set to `res://scenes/home/Home.tscn`.

**Rationale:** The app needs a starting point. Home scene with auto-connect is the correct entry point.