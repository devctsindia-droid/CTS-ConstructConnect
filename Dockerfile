FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN cat media/1005.part[0-4] > static/property-1005-full.mp4 && echo "45a55689902ec52bf61f37c12355e4f17d4a2185f983ef6578a2cffea85b4034  static/property-1005-full.mp4" | sha256sum -c -
RUN cat media/1006.part[0-2] > static/property-1006-full.mp4 && echo "213f50a7f0b7be6588c3fd2fce76036b30051d8d813974842a7fc6c455cd6741  static/property-1006-full.mp4" | sha256sum -c -
RUN cat media/1007.part[0-3] > static/property-1007-full.mp4 && echo "58c311f364be20c8873a7bb389430e8239b70afddfc9c5af913b000ffee523db  static/property-1007-full.mp4" | sha256sum -c -
RUN cat media/1008.part[0-3] > static/property-1008-full.mp4 && echo "66d78a44695fca31bdf0d667b6b7f536c62a9d148c00aa399f044e5ed7220e52  static/property-1008-full.mp4" | sha256sum -c -
RUN cat media/1009.part[0-5] > static/property-1009-full.mp4 && echo "73509f499518647b6d76624ba9068c17b392fea4d4d7b16906cce6b349789cf3  static/property-1009-full.mp4" | sha256sum -c -
RUN cat media/1010.part[0-2] > static/property-1010-full.mp4 && echo "90531fa4b47305b6ccd9d7ab42bb1735d867015ee35a0dbb6c35eb0d8b8006bc  static/property-1010-full.mp4" | sha256sum -c -
RUN cat media/1011.part[0-5] > static/property-1011-full.mp4 && echo "5594e8a20da0575eccd63e0774e271b606802dd0f96e68c6445d36f5a7a685f6  static/property-1011-full.mp4" | sha256sum -c -
ENV PORT=8000
CMD ["sh","-c","uvicorn greenapp:app --host 0.0.0.0 --port ${PORT}"]
