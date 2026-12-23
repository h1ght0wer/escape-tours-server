# Escape Tours Server

Real-time multiplayer escape room game server with WebSocket support and admin dashboard.

## Features

- REST API for story and lobby management
- WebSocket-based real-time game synchronization
- Admin dashboard at `/admin` showing active lobbies and progress
- SQLite database for persistence
- Docker support for easy deployment on Unraid

## Unraid Installation

### Prerequisites

- Unraid OS 6.10+ recommended
- [Community Applications](https://forums.unraid.net/topic/78770-plugin-community-applications/) plugin installed (recommended)

### Option 1: Community Applications Plugin (Recommended)

1. Open **Community Applications** from the Unraid plugins
2. Search for **Escape Tours Server**
3. Click **Install**
4. Configure your settings in the dialog:

   | Setting | Value |
   |---------|-------|
   | Host Port 1 | `3001` |
   | Path 1 | `/mnt/user/appdata/escape-tours/data` |

5. Click **Apply** to deploy

### Option 2: Manual Docker Installation

#### Via Unraid WebUI

1. Go to **Unraid WebUI > Docker > Add Container**
2. Select **Manual** (not Template)
3. Configure:

| Setting | Value |
|---------|-------|
| Repository | `ghcr.io/h1ght0wer/escape-tours-server:latest` |
| Network Type | `bridge` |
| Port 1 | `3001:3001` (TCP) |
| Extra Parameters | `--restart unless-stopped` |
| Container Name | `escape-tours-server` |

4. Add Volume mapping:
   - **Path:** `/mnt/user/appdata/escape-tours/data`
   - **Container:** `/app/data`
   - **Access Mode:** `RW`

5. Click **Apply**

### Option 3: Docker Compose

Create `/mnt/user/appdata/escape-tours/docker-compose.yml`:

```yaml
version: '3.8'
services:
  escape-tours:
    image: ghcr.io/h1ght0wer/escape-tours-server:latest
    ports:
      - "3001:3001"
    volumes:
      - /path/to/data:/app/data
    environment:
      - PORT=3001
    restart: unless-stopped
```

Run `docker compose up -d` from that directory.

## Usage

- **API Base URL:** `http://192.168.1.5:3001/api`
- **Admin Dashboard:** `http://192.168.1.5:3001/admin`
- **WebSocket Endpoint:** `ws://192.168.1.5:3001/ws`

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `3001` | Port the server listens on |

## Volume Persistence

The `/app/data` directory contains the SQLite database (`escape_tours.db`). Map this to a persistent path on your Unraid array to preserve data across container restarts.

## Building Locally

```bash
cd /path/to/Escape\ Tours
docker build -t escape-tours-server .
docker run -p 3001:3001 -v ./data:/app/data escape-tours-server
```

## Development

```bash
cd server
npm install
npm start          # Start the server
npm run dev        # Start with auto-reload (file watching)
npm test           # Run the test suite
```

## License

Private / All rights reserved
