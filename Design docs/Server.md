Server for this app should provide connection between users of the app
Host both the lobbies for active stories and the catalogue of stories available to the users to choose from
Server should be hosted via a docker container running on Unraid
It would be preferable to reuse existing features from whatever engine is used for the app, such as a package manager for the catalogue of stories or JSON on no built-in feature exist.

Server should a simple GUI to monitor active stories which step they are on and who is in the lobby

Server handles lobbies:

*   Generating join codes
    
*   Validating join codes
    
*   Adding user to the correct lobby based on join code
    
*   Updating story state to the whole lobby when host updates the state
    

Server handles story catalogue:

*   Stores all available stories
    
*   Handles different types of request, such as get all solo stories or get all group stories
    
*   Validating format of new stories added
    
*   Storing statistics about story usage
    

### Error Handling

*   Server downtime recovery
    
*   Connection loss and retry logic
    
*   Validation failures for story submissions

*   Validation failures for story submissions

---

## Implementation Decisions & Session Notes

> This section documents decisions, configurations, and implementation details made during the deployment and setup of this project.

### Deployment Architecture

- **Hosting:** Docker container running on Unraid (IP: `192.168.1.5`)
- **Container image:** Published to GitHub Container Registry (`ghcr.io/h1ght0wer/escape-tours-server`)
- **CI/CD:** GitHub Actions workflow (`.github/workflows/docker.yml`) triggers on push to `main`/`master` branches
- **Image tags:** Each build publishes `latest` (on default branch), semver tags (`v1.2.3`, `1.2`), and branch/ref tags

### Port Configuration

- **Server default port:** `3001` (configurable via `PORT` environment variable)
- **Host-to-container mapping:** `3001:3001` (Unraid host port 3001 maps to container port 3001)
- **Why 3001?** Default port was 3000; changed to 3001 to avoid conflicts with other services on the host

### Git & Authentication

- **Remote repository:** `git@github.com:h1ght0wer/escape-tours-server.git` (SSH)
- **SSH key:** Ed25519 key pair generated at `~/.ssh/id_ed25519`, public key registered in GitHub Settings → SSH keys
- **Alternative auth:** Personal Access Token (PAT) with `repo` scope can also be used for HTTPS access

### Unraid Docker Setup

When adding the container in Unraid, use these settings:

| Setting | Value |
|---------|-------|
| Repository | `ghcr.io/h1ght0wer/escape-tours-server:latest` |
| Port 1 | `3001:3001` (TCP) |
| Path 1 | `/mnt/user/appdata/escape-tours/data` (or your preferred path) |
| Container name | `escape-tours-server` |
| Extra parameters | `--restart unless-stopped` |

#### How Updates Work in Unraid

1. Push a commit to `main` → GitHub Actions builds and pushes new image with `:latest` tag
2. Unraid's **"Check for Updates"** detects the new image digest for `ghcr.io/h1ght0wer/escape-tours-server:latest`
3. An update notification appears in the Unraid Docker tab
4. Click **Update** on the container to pull the new image and restart

To enable automatic updates:
- Add `--auto-update` to the container's Extra Parameters, or
- Enable auto-update globally in **Settings → Docker**

### Test Suite

- **Location:** `server/tests/test_api.py`
- **Target:** Remote server at `http://192.168.1.5:3001` (configurable via `BASE_URL` and `WS_URL` env vars)
- **Runs:** 22 tests (18 REST API + 4 WebSocket)
- **Run command:** `python3 tests/test_api.py` (from `server/` directory)
- **Overriding target:** `BASE_URL=http://other:3001 WS_URL=ws://other:3001/ws python3 tests/test_api.py`

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `3001` | Port the server listens on |

### Volume Persistence

Data is stored in `/app/data` inside the container. On Unraid, mount a host path to this location for persistence across container updates:

```
Host path: /mnt/user/appdata/escape-tours/data
Container path: /app/data
```

### Files Created During Setup

| File | Purpose |
|------|---------|
| `Dockerfile` | Root-level Dockerfile for building the image |
| `.gitignore` | Excludes `node_modules`, `.env`, and other non-essential files |
| `.github/workflows/docker.yml` | GitHub Actions CI/CD pipeline |
| `README.md` | Project documentation with Unraid installation instructions |
| `server/docker-compose.yml` | Development Docker compose (includes healthcheck and named volume) |
| `server/Dockerfile` | Server-level Dockerfile for development use |

### Server Health Endpoint

- **Endpoint:** `GET /api/health` (returns 200 when server is running)
- **Docker healthcheck:** Uses `GET /api/admin/lobbies` to verify full API functionality