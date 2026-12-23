FROM mcr.microsoft.com/playwright/python:v1.66.1-noble

WORKDIR /app
COPY pyproject.toml README.md ./
COPY hireloop ./hireloop
COPY experiments ./experiments
COPY profiles ./profiles
COPY tests ./tests
RUN pip install --no-cache-dir -e ".[dev]"
