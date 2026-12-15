FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[dashboard]"
COPY config ./config
COPY app ./app
RUN useradd --create-home appuser && mkdir -p data outputs && chown -R appuser /app
USER appuser
EXPOSE 8501
# Mount ./data and ./outputs, pass ANTHROPIC_API_KEY with --env-file .env
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0"]
