
ARG PYTHON_VERSION=3.11
FROM python:${PYTHON_VERSION}-slim as base
WORKDIR /app
COPY . .

RUN pip install --no-cache-dir -r requirements.txt
EXPOSE 8000

# Run the application.
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000","--reload"]
