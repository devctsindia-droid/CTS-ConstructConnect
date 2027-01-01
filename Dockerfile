FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN cat media/1005.part[0-4] > static/property-1005-full.mp4 && echo "45a55689902ec52bf61f37c12355e4f17d4a2185f983ef6578a2cffea85b4034  static/property-1005-full.mp4" | sha256sum -c -
ENV PORT=8000
CMD ["sh","-c","uvicorn greenapp:app --host 0.0.0.0 --port ${PORT}"]
