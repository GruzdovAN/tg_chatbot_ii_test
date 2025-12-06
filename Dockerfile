# Use Python 3.11 slim as base
FROM python:3.11-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Set working directory
WORKDIR /app

# Set environment variables
# - PYTHONUNBUFFERED: Force stdout/stderr to be unbuffered (logs appear immediately)
# - PYTHONDONTWRITEBYTECODE: Prevent writing .pyc files
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies
# --system: Install into system python (no venv needed in container)
# --frozen: Ensure lockfile is respected
RUN uv sync --frozen --no-install-project

# Copy source code
COPY src/ src/
COPY scripts/ scripts/
COPY README.md .

# Copy session file (Note: ideally this should be mounted, but copying serves as a fallback if present)
# In production, mount via volume: -v ./scam_defender_session.session:/app/scam_defender_session.session

# Command to run the bot
CMD ["uv", "run", "scripts/main.py"]



