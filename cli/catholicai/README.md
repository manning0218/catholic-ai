# catholicai CLI

A small Go client for the Catholic AI backend gRPC flow.

The backend stays Python because the AI/RAG ecosystem lives there. The CLI is Go because fast cross-platform binaries are nice, and apparently we are allowed to make one good tooling decision per project.

## Features

- Unary question/answer calls
- Server-streaming answer calls
- Interactive terminal UI for local chat
- Text or newline-delimited JSON output
- TLS or plaintext gRPC
- Cross-platform build targets
- Environment-variable defaults for local/dev usage
- Startup ASCII logo and lightweight terminal animation

## Layout

```text
cli/catholicai/
  cmd/catholicai/        # CLI entrypoint
  internal/client/       # gRPC client wrapper
  internal/output/       # text/json output formatting
  internal/ui/           # startup logo and animation
  proto/catholicai/v1/   # shared proto contract
  scripts/               # proto generation helpers
```

## Generate Go protobuf files

Install protoc and plugins:

```bash
go install google.golang.org/protobuf/cmd/protoc-gen-go@latest
go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@latest
```

Then:

```bash
cd cli/catholicai
make proto
```

This generates:

```text
proto/catholicai/v1/catholic_ai.pb.go
proto/catholicai/v1/catholic_ai_grpc.pb.go
```

## Build

```bash
cd cli/catholicai
go mod tidy
make proto
make build
```

Binary:

```text
dist/catholicai
```

## Cross-platform builds

```bash
make cross VERSION=0.1.0
```

Outputs:

```text
dist/catholicai-darwin-amd64
dist/catholicai-darwin-arm64
dist/catholicai-linux-amd64
dist/catholicai-linux-arm64
dist/catholicai-windows-amd64.exe
```

## Usage

Start the backend first:

```bash
cd backend
uv run python -m app.main
```

Ask a question:

```bash
cd cli/catholicai
./dist/catholicai ask "What does the Church teach about the Eucharist?"
```

Stream an answer:

```bash
./dist/catholicai ask --stream "Explain John 16:23-28"
```

Keep the CLI open for repeated local questions:

```bash
./dist/catholicai chat --stream
```

The chat command opens a full-screen terminal UI with message history, a focused
input line, loading status, and quit controls. Press `Enter` to send a question,
type `/quit`, or press `Esc` / `Ctrl+C` to exit.

Use specific domains:

```bash
./dist/catholicai ask --domains canon_law,pastoral "What does canon law say about marriage?"
```

Use JSON output:

```bash
./dist/catholicai ask "What is grace?" --format json
```

Disable the startup logo for scripts or plain output:

```bash
./dist/catholicai ask --logo=false "Explain John 16"
```

The logo is automatically skipped for JSON output and redirected stdout, because terminals deserve pageantry and pipes deserve silence.

Connect to another backend:

```bash
./dist/catholicai ask "What is baptism?" --addr api.example.com:50051 --tls
```

## Environment variables

```text
CATHOLIC_AI_ADDR      default backend address, e.g. localhost:50051
CATHOLIC_AI_TLS       true/false
CATHOLIC_AI_USER_ID   default user id
CATHOLIC_AI_LOGO      true/false startup logo, default true
```

## Design note

This CLI intentionally has a narrow interface. It does not know about Postgres, retrieval, model routing, or saga details. It only knows the public gRPC contract. This keeps it portable and prevents the CLI from becoming a second backend wearing a trench coat.
