FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libopus0 ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
# yt-dlp needs a JavaScript runtime to solve current YouTube challenges.
RUN DENO_INSTALL=/usr/local sh -c 'curl -fsSL https://deno.land/install.sh | sh'
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-m", "garuda"]
