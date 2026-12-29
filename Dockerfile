FROM python:3.12-slim

WORKDIR /app

COPY bin/ ./bin/
COPY skills/ ./skills/

ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "bin/mcp_server.py"]
