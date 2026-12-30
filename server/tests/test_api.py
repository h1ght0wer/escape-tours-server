#!/usr/bin/env python3
"""
Escape Tours Server - API & WebSocket Test Suite

Tests all REST API endpoints and WebSocket communication.
Run with: python3 tests/test_api.py
"""

import requests
import json
import time
import sys
import os
import uuid
import asyncio
import subprocess
import websocket as ws_lib

BASE_URL = os.getenv("BASE_URL", "http://192.168.1.5:3001")
WS_URL = os.getenv("WS_URL", "ws://192.168.1.5:3001/ws")
TIMEOUT = 10
MAX_STARTUP_WAIT = 15


class Result:
    def __init__(self, name, passed=True, error=None):
        self.name = name
        self.passed = passed
        self.error = error

    def __str__(self):
        status = "[PASS]" if self.passed else f"[FAIL - {self.error}]"
        return f"  {status} {self.name}"


def _wait_for_server(base_url, timeout=MAX_STARTUP_WAIT):
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(f"{base_url}/api/health", timeout=2)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _start_server():
    # Use remote server (Unraid) — no local start needed
    print("[INFO] Connecting to remote server at " + BASE_URL)
    return _wait_for_server(BASE_URL)


def create_story(base_url, story_data=None):
    payload = story_data or {
        "name": f"Test Story {uuid.uuid4().hex[:8]}",
        "description": "Test description",
        "storyData": json.dumps({
            "steps": [
                {"text": "Step 1: Welcome", "correctGuesses": 3, "hints": ["hint1"]},
                {"text": "Step 2: Clue", "correctGuesses": 2, "hints": ["hint2"]},
            ]
        }),
    }
    r = requests.post(f"{base_url}/api/stories", json=payload, timeout=TIMEOUT)
    assert r.status_code == 201, f"Story creation failed: {r.text}"
    return r.json()


def create_lobby(base_url, story_id, nickname="TestHost", min_players=None):
    payload = {"storyId": story_id, "nickname": nickname}
    if min_players is not None:
        payload["minPlayers"] = min_players
    r = requests.post(f"{base_url}/api/lobbies", json=payload, timeout=TIMEOUT)
    assert r.status_code == 201, f"Lobby creation failed: {r.text}"
    return r.json()


class TestStoryCreate:
    @staticmethod
    def run(client):
        payload = {"name": "Test Story", "description": "Test description", "storyData": json.dumps({"steps": [{"text": "Welcome", "correctGuesses": 3, "hints": ["hint1"]}]})}
        r = client.post(f"{BASE_URL}/api/stories", json=payload, timeout=TIMEOUT)
        assert r.status_code == 201
        data = r.json()
        assert "id" in data and data["name"] == "Test Story"
        return Result("POST /api/stories")


class TestStoryList:
    @staticmethod
    def run(client):
        r = client.get(f"{BASE_URL}/api/stories", timeout=TIMEOUT)
        assert r.status_code == 200
        for s in r.json():
            assert "id" in s and "name" in s
        return Result("GET /api/stories")


class TestStoryFilterSolo:
    @staticmethod
    def run(client):
        client.post(f"{BASE_URL}/api/stories", json={"name": "Solo", "description": "Solo", "storyData": json.dumps({"steps": [{"text": "A", "correctGuesses": 1}]}), "soloPlay": True}, timeout=TIMEOUT)
        r = client.get(f"{BASE_URL}/api/stories?filter=solo", timeout=TIMEOUT)
        assert r.status_code == 200
        for s in r.json():
            assert s["soloPlay"] == 1
        return Result("GET /api/stories?filter=solo")


class TestStoryFilterGroup:
    @staticmethod
    def run(client):
        client.post(f"{BASE_URL}/api/stories", json={"name": "Group", "description": "Group", "storyData": json.dumps({"steps": [{"text": "A", "correctGuesses": 1}]}), "groupPlay": True}, timeout=TIMEOUT)
        r = client.get(f"{BASE_URL}/api/stories?filter=group", timeout=TIMEOUT)
        assert r.status_code == 200
        for s in r.json():
            assert s["groupPlay"] == 1
        return Result("GET /api/stories?filter=group")


class TestStoryGetById:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        r = client.get(f'{BASE_URL}/api/stories/{story["id"]}', timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert data["id"] == story["id"]
        return Result("GET /api/stories/:id")


class TestStoryNotFound:
    @staticmethod
    def run(client):
        r = client.get(f"{BASE_URL}/api/stories/00000000-0000-0000-0000-000000000000", timeout=TIMEOUT)
        assert r.status_code == 404
        assert "error" in r.json()
        return Result("GET /api/stories/:id -> 404")


class TestStoryValidation:
    @staticmethod
    def run(client):
        r = client.post(f"{BASE_URL}/api/stories", json={"name": "No desc"}, timeout=TIMEOUT)
        assert r.status_code == 400
        return Result("POST /api/stories -> 400 on missing fields")


class TestStoryDelete:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        client.delete(f'{BASE_URL}/api/stories/{story["id"]}', timeout=TIMEOUT)
        r = client.get(f'{BASE_URL}/api/stories/{story["id"]}', timeout=TIMEOUT)
        assert r.status_code == 404
        return Result("DELETE /api/stories/:id")


class TestLobbyList:
    @staticmethod
    def run(client):
        r = client.get(f"{BASE_URL}/api/lobbies", timeout=TIMEOUT)
        assert r.status_code == 200
        for lobby in r.json():
            assert "id" in lobby and "players" in lobby
        return Result("GET /api/lobbies")


class TestLobbyCreate:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        r = client.post(f"{BASE_URL}/api/lobbies", json={"storyId": story["id"], "nickname": "TestHost"}, timeout=TIMEOUT)
        assert r.status_code == 201
        data = r.json()
        assert "lobbyId" in data and "joinCode" in data
        return Result("POST /api/lobbies")


class TestLobbyCreateNoStory:
    @staticmethod
    def run(client):
        r = client.post(f"{BASE_URL}/api/lobbies", json={"nickname": "NoStory"}, timeout=TIMEOUT)
        assert r.status_code == 400
        return Result("POST /api/lobbies -> 400 on missing storyId")


class TestLobbyGetById:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"])
        r = client.get(f'{BASE_URL}/api/lobbies/{lobby["lobbyId"]}', timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert data["id"] == lobby["lobbyId"]
        assert "players" in data
        return Result("GET /api/lobbies/:id")


class TestLobbyJoin:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"])
        r = client.post(f"{BASE_URL}/api/lobbies/join", json={"joinCode": lobby["joinCode"], "nickname": "Player1"}, timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert data["lobbyStatus"] == "waiting" and len(data["players"]) == 2
        return Result("POST /api/lobbies/join")


class TestLobbyJoinInvalidCode:
    @staticmethod
    def run(client):
        r = client.post(f"{BASE_URL}/api/lobbies/join", json={"joinCode": "INVALID", "nickname": "Player"}, timeout=TIMEOUT)
        assert r.status_code == 404
        return Result("POST /api/lobbies/join -> 404 on invalid code")


class TestLobbyJoinMissingFields:
    @staticmethod
    def run(client):
        r = client.post(f"{BASE_URL}/api/lobbies/join", json={"joinCode": "ABC123"}, timeout=TIMEOUT)
        assert r.status_code == 400
        return Result("POST /api/lobbies/join -> 400 on missing nickname")


class TestLobbyLeave:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        client.post(f"{BASE_URL}/api/lobbies/join", json={"joinCode": lobby["joinCode"], "nickname": "Player1"}, timeout=TIMEOUT)
        lid = lobby["lobbyId"]
        lobby_detail = client.get(f"{BASE_URL}/api/lobbies/{lid}", timeout=TIMEOUT)
        player = next(p for p in lobby_detail.json()["players"] if p["role"] == "player")
        r = client.post(f"{BASE_URL}/api/lobbies/{lid}/leave", json={"userId": player["id"]}, timeout=TIMEOUT)
        assert r.status_code == 200
        assert len(r.json()["players"]) == 1
        return Result("POST /api/lobbies/:id/leave")


class TestCompleteSolo:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        r = client.post(f"{BASE_URL}/api/complete", json={
            "storyId": story["id"],
            "mode": "solo",
            "completionTimeMs": 180000,
            "wrongGuesses": {"device-1": 2},
            "hintsUsed": {"device-1": 1},
        }, timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert data["message"] == "Completion recorded"
        assert "stats" in data
        assert "totalGames" in data["stats"]
        return Result("POST /api/complete (solo)")


class TestCompleteGroup:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], nickname="TestHost")
        r = client.post(f"{BASE_URL}/api/complete", json={
            "storyId": story["id"],
            "lobbyId": lobby["lobbyId"],
            "mode": "group",
            "completionTimeMs": 240000,
            "wrongGuesses": {"device-1": 1, "device-2": 3},
            "hintsUsed": {"device-1": 2, "device-2": 0},
        }, timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert data["message"] == "Completion recorded"
        assert "stats" in data
        return Result("POST /api/complete (group)")


class TestCompleteValidation:
    @staticmethod
    def run(client):
        # Missing storyId
        r = client.post(f"{BASE_URL}/api/complete", json={"mode": "solo"}, timeout=TIMEOUT)
        assert r.status_code == 400
        # Missing mode
        r = client.post(f"{BASE_URL}/api/complete", json={"storyId": "some-id"}, timeout=TIMEOUT)
        assert r.status_code == 400
        # Invalid mode
        r = client.post(f"{BASE_URL}/api/complete", json={"storyId": "some-id", "mode": "invalid"}, timeout=TIMEOUT)
        assert r.status_code == 400
        # Group mode without lobbyId
        story = create_story(BASE_URL)
        r = client.post(f"{BASE_URL}/api/complete", json={"storyId": story["id"], "mode": "group"}, timeout=TIMEOUT)
        assert r.status_code == 400
        # Non-existent story
        r = client.post(f"{BASE_URL}/api/complete", json={"storyId": "00000000-0000-0000-0000-000000000000", "mode": "solo"}, timeout=TIMEOUT)
        assert r.status_code == 404
        return Result("POST /api/complete -> validation errors")


class TestCompleteGroupWithoutLobbyId:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        r = client.post(f"{BASE_URL}/api/complete", json={"storyId": story["id"], "mode": "group"}, timeout=TIMEOUT)
        assert r.status_code == 400
        return Result("POST /api/complete (group without lobbyId) -> 400")


class TestLobbyDestroyEmpty:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], nickname="Solo", min_players=1)
        lid = lobby["lobbyId"]
        lobby_detail = client.get(f"{BASE_URL}/api/lobbies/{lid}", timeout=TIMEOUT)
        player = lobby_detail.json()["players"][0]
        r = client.post(f"{BASE_URL}/api/lobbies/{lid}/leave", json={"userId": player["id"]}, timeout=TIMEOUT)
        assert r.status_code == 200
        assert r.json()["players"] == []
        return Result("POST /api/lobbies/:id/leave -> destroy empty lobby")


class TestLobbyJoinReturnsUserId:
    @staticmethod
    def run(client):
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        test_user_id = str(uuid.uuid4())
        r = client.post(f"{BASE_URL}/api/lobbies/join", json={
            "joinCode": lobby["joinCode"],
            "nickname": "TestPlayer",
            "userId": test_user_id,
        }, timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert "userId" in data, "Join response must include userId"
        assert data["userId"] == test_user_id, "userId must match the one sent"
        return Result("POST /api/lobbies/join returns userId")


class TestAdminLobbies:
    @staticmethod
    def run(client):
        r = client.get(f"{BASE_URL}/api/admin/lobbies", timeout=TIMEOUT)
        assert r.status_code == 200
        for entry in r.json():
            assert "lobbyId" in entry and "joinCode" in entry and "storyName" in entry
            assert "status" in entry and "playerCount" in entry
        return Result("GET /api/admin/lobbies")


async def _ws_test_auth():
    try:
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        lid = lobby["lobbyId"]
        
        # Get hostId from lobby details (required for auth)
        lobby_detail = requests.get(f'{BASE_URL}/api/lobbies/{lid}', timeout=TIMEOUT)
        host_id = lobby_detail.json()["hostId"]
        
        # Host connects and authenticates
        host_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        host_ws.send(json.dumps({"type": "auth", "playerId": host_id, "lobbyId": lid}))
        
        # Spectator connects and authenticates
        spectator_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        spec_id = str(uuid.uuid4())
        spectator_ws.send(json.dumps({"type": "auth", "playerId": spec_id, "lobbyId": lid}))
        
        # Host starts story - spectator should receive stateUpdate
        host_ws.send(json.dumps({"type": "startStory"}))
        resp = json.loads(spectator_ws.recv())
        
        host_ws.close()
        spectator_ws.close()
        assert resp.get("type") == "stateUpdate"
        assert resp.get("status") == "active"
        return True, None
    except Exception as e:
        return False, str(e)


async def _ws_test_advanceStep():
    try:
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        lid = lobby["lobbyId"]
        
        # Get hostId from lobby details
        lobby_detail = requests.get(f'{BASE_URL}/api/lobbies/{lid}', timeout=TIMEOUT)
        host_id = lobby_detail.json()["hostId"]
        
        host_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        host_ws.send(json.dumps({"type": "auth", "playerId": host_id, "lobbyId": lid}))
        
        spectator_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        spec_id = str(uuid.uuid4())
        spectator_ws.send(json.dumps({"type": "auth", "playerId": spec_id, "lobbyId": lid}))
        
        # Start the story first
        host_ws.send(json.dumps({"type": "startStory"}))
        json.loads(spectator_ws.recv())  # consume startStory stateUpdate
        
        # Host advances step
        host_ws.send(json.dumps({"type": "advanceStep"}))
        resp = json.loads(spectator_ws.recv())
        
        host_ws.close()
        spectator_ws.close()
        assert resp.get("type") == "stateUpdate"
        assert resp.get("currentStep", 0) == 1
        return True, None
    except Exception as e:
        return False, str(e)


async def _ws_test_wrongGuess():
    try:
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        lid = lobby["lobbyId"]
        
        # Get hostId from lobby details
        lobby_detail = requests.get(f'{BASE_URL}/api/lobbies/{lid}', timeout=TIMEOUT)
        host_id = lobby_detail.json()["hostId"]
        
        host_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        host_ws.send(json.dumps({"type": "auth", "playerId": host_id, "lobbyId": lid}))
        
        spectator_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        spec_id = str(uuid.uuid4())
        spectator_ws.send(json.dumps({"type": "auth", "playerId": spec_id, "lobbyId": lid}))
        
        # Start the story first
        host_ws.send(json.dumps({"type": "startStory"}))
        json.loads(spectator_ws.recv())
        
        # Host makes a wrong guess
        host_ws.send(json.dumps({"type": "wrongGuess", "guess": "wronganswer"}))
        resp = json.loads(spectator_ws.recv())
        
        host_ws.close()
        spectator_ws.close()
        assert resp.get("type") == "stateUpdate"
        return True, None
    except Exception as e:
        return False, str(e)


async def _ws_test_hintUsed():
    try:
        story = create_story(BASE_URL)
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        lid = lobby["lobbyId"]
        
        # Get hostId from lobby details
        lobby_detail = requests.get(f'{BASE_URL}/api/lobbies/{lid}', timeout=TIMEOUT)
        host_id = lobby_detail.json()["hostId"]
        
        host_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        host_ws.send(json.dumps({"type": "auth", "playerId": host_id, "lobbyId": lid}))
        
        spectator_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        spec_id = str(uuid.uuid4())
        spectator_ws.send(json.dumps({"type": "auth", "playerId": spec_id, "lobbyId": lid}))
        
        # Start the story first
        host_ws.send(json.dumps({"type": "startStory"}))
        json.loads(spectator_ws.recv())
        
        # Host uses a hint
        host_ws.send(json.dumps({"type": "hintUsed"}))
        resp = json.loads(spectator_ws.recv())
        
        host_ws.close()
        spectator_ws.close()
        assert resp.get("type") == "stateUpdate"
        return True, None
    except Exception as e:
        return False, str(e)


async def _ws_test_gameComplete():
    try:
        story = create_story(BASE_URL, story_data={
            "name": "Complete Test",
            "description": "Test",
            "storyData": json.dumps({
                "steps": [
                    {"text": "Step 1", "correctGuesses": 3, "hints": ["h1"]},
                    {"text": "Step 2", "correctGuesses": 2, "hints": ["h2"]},
                ]
            }),
        })
        lobby = create_lobby(BASE_URL, story["id"], min_players=2)
        lid = lobby["lobbyId"]
        
        lobby_detail = requests.get(f'{BASE_URL}/api/lobbies/{lid}', timeout=TIMEOUT)
        host_id = lobby_detail.json()["hostId"]
        
        host_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        host_ws.send(json.dumps({"type": "auth", "playerId": host_id, "lobbyId": lid}))
        
        spectator_ws = ws_lib.create_connection(WS_URL, timeout=TIMEOUT, header={"Origin": "http://192.168.1.5:3001"})
        spec_id = str(uuid.uuid4())
        spectator_ws.send(json.dumps({"type": "auth", "playerId": spec_id, "lobbyId": lid}))
        
        # Start the story
        host_ws.send(json.dumps({"type": "startStory"}))
        json.loads(spectator_ws.recv())
        
        # Advance to step 1
        host_ws.send(json.dumps({"type": "advanceStep"}))
        json.loads(spectator_ws.recv())
        
        # Advance past last step (step 2 -> complete)
        host_ws.send(json.dumps({"type": "advanceStep"}))
        json.loads(spectator_ws.recv())
        
        # Now send gameComplete - server should broadcast gameComplete to all
        host_ws.send(json.dumps({"type": "gameComplete"}))
        resp = json.loads(spectator_ws.recv())
        
        host_ws.close()
        spectator_ws.close()
        
        assert resp.get("type") == "gameComplete", f"Expected gameComplete, got {resp.get('type')}"
        assert "stats" in resp
        assert resp["stats"]["currentStep"] == 2
        assert resp["stats"]["totalSteps"] == 2
        return True, None
    except Exception as e:
        return False, str(e)


def _run_class_tests(cls):
    results = []
    client = requests.Session()
    for attr_name in dir(cls):
        if attr_name.startswith("run"):
            method = getattr(cls, attr_name)
            try:
                results.append(method(client))
            except Exception as e:
                results.append(Result(f"{cls.__name__}.{attr_name}", False, str(e)))
    return results


def main():
    print("=" * 60)
    print("  Escape Tours Server - Test Suite")
    print("=" * 60)
    print(f"  Base URL : {BASE_URL}")
    print(f"  WS URL   : {WS_URL}")
    print("=" * 60)
    print()
    if _start_server():
        print("[INFO] Server started.")
    else:
        print("[INFO] Server already running.")
    print()
    rest_classes = [
        TestStoryCreate, TestStoryList, TestStoryFilterSolo, TestStoryFilterGroup,
        TestStoryGetById, TestStoryNotFound, TestStoryValidation, TestStoryDelete,
        TestCompleteSolo, TestCompleteGroup, TestCompleteValidation, TestCompleteGroupWithoutLobbyId,
        TestLobbyList, TestLobbyCreate, TestLobbyCreateNoStory, TestLobbyGetById,
        TestLobbyJoin, TestLobbyJoinInvalidCode, TestLobbyJoinMissingFields,
        TestLobbyJoinReturnsUserId,
        TestLobbyLeave, TestLobbyDestroyEmpty, TestAdminLobbies,
    ]
    print("--- REST API Tests ---")
    all_results = []
    for cls in rest_classes:
        results = _run_class_tests(cls)
        all_results.extend(results)
        for r in results:
            print(f"  {r}")
    print()
    print("--- WebSocket Tests ---")
    ws_tests = [
        ("WebSocket auth", _ws_test_auth),
        ("WebSocket advanceStep", _ws_test_advanceStep),
        ("WebSocket wrongGuess", _ws_test_wrongGuess),
        ("WebSocket hintUsed", _ws_test_hintUsed),
        ("WebSocket gameComplete", _ws_test_gameComplete),
    ]
    for name, test_fn in ws_tests:
        try:
            passed, error = asyncio.run(test_fn())
            all_results.append(Result(name, passed, error))
            print(f"  {Result(name, passed, error)}")
        except Exception as e:
            all_results.append(Result(name, False, str(e)))
            print(f"  {Result(name, False, error=str(e))}")
    print()
    passed = sum(1 for r in all_results if r.passed)
    total = len(all_results)
    print("=" * 60)
    print(f"  {passed}/{total} passed")
    print("=" * 60)
    failed = [r for r in all_results if not r.passed]
    if failed:
        print("\nFailed tests:")
        for r in failed:
            print(f"  - {r.name}: {r.error}")
        sys.exit(1)
    else:
        print("\nAll tests passed!")


if __name__ == "__main__":
    main()
