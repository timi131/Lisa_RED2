#!/bin/zsh
cd "$(dirname "$0")" || exit 1
export PATH="/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
if ! docker info >/dev/null 2>&1; then
  open -a Docker
  echo "Ожидаю запуска Docker Desktop…"
  for i in {1..60}; do
    docker info >/dev/null 2>&1 && break
    sleep 2
  done
fi
docker compose up -d --build --wait && open http://127.0.0.1:8080/ || read "?Не удалось запустить сервис. Нажмите Enter"
