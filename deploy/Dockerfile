# Backend image for hosts other than Vercel. The frontend is a static export (frontend/out) and can be served by any static host.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY configs ./configs
COPY api ./api
ENV API_HOST=0.0.0.0
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
