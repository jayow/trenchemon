# Web app build (Privy app id is baked into the bundle at build time)
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
ARG VITE_PRIVY_APP_ID
RUN VITE_PRIVY_APP_ID=$VITE_PRIVY_APP_ID npm run build

# Game server + daily data job. Mount a Railway volume at /app/data.
FROM python:3.14-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY game/ game/
COPY inventory/ inventory/
COPY seed/ seed/
COPY start.sh .
COPY --from=web /web/dist web/dist
CMD ["sh", "start.sh"]
