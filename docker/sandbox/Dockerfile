FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir "pytest>=8,<9"

WORKDIR /workspace
# The task worktree is mounted at runtime; no host home, secrets or Docker socket.
CMD ["python", "-m", "pytest", "-q"]
