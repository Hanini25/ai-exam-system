#!/bin/bash
# Starts the services the AI Exam System needs on this Mac (safe to run many times):
#   * MongoDB  (database)  – ~/mongodb/bin/mongod, data in ~/mongodb/data, port 27017
#   * Ollama   (free local AI) – /Applications/Ollama.app, port 11434 (optional)
MONGO_HOME="${MONGO_HOME:-$HOME/mongodb}"
mongo_up() { nc -z 127.0.0.1 27017 >/dev/null 2>&1; }

if ! mongo_up; then
  if [ -x "$MONGO_HOME/bin/mongod" ]; then
    mkdir -p "$MONGO_HOME/data" "$MONGO_HOME/logs"
    nohup "$MONGO_HOME/bin/mongod" --dbpath "$MONGO_HOME/data" --logpath "$MONGO_HOME/logs/mongod.log" --logappend \
      --bind_ip 127.0.0.1 --port 27017 >/dev/null 2>&1 &
    disown
    for i in $(seq 1 30); do mongo_up && break; sleep 0.5; done
  fi
fi
mongo_up && echo "MongoDB: running" || echo "MongoDB: NOT running (install it in ~/mongodb or set MONGODB_URI to MongoDB Atlas)"

if ! curl -s -m 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1 && [ -d /Applications/Ollama.app ]; then
  open -g -a Ollama >/dev/null 2>&1
fi
