#!/usr/bin/env bash
set -euo pipefail

uv run python -m grpc_tools.protoc \
  -I app/adapters/grpc \
  --python_out=app/adapters/grpc \
  --grpc_python_out=app/adapters/grpc \
  app/adapters/grpc/catholic_ai.proto

# Fix generated imports for package execution.
sed -i.bak 's/import catholic_ai_pb2/from app.adapters.grpc import catholic_ai_pb2/' app/adapters/grpc/catholic_ai_pb2_grpc.py
rm -f app/adapters/grpc/*.bak
