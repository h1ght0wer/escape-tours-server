# Escape Tours Server
FROM node:20-alpine

# Install tini for proper PID 1 handling
RUN apk add --no-cache tini

WORKDIR /app

# Copy package files and install dependencies
COPY server/package*.json ./
RUN npm ci --omit=dev && npm cache clean --force

# Copy application source
COPY server/ .

# Create data directory and set permissions
RUN mkdir -p data && chmod 777 data

# Expose port
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget --no-verbose --tries=1 --spider http://localhost:3000/api/admin/lobbies || exit 1

# Use tini as entrypoint
ENTRYPOINT ["/sbin/tini", "--"]
CMD ["node", "src/index.js"]
