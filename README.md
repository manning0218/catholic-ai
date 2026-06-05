# Catholic AI MVP

Initial backend MVP for a Catholic AI assistant using:

- Python 3.12
- `uv`
- gRPC
- Postgres + pgvector
- Docker
- Helm
- A simplified hexagonal boundary
- An in-process orchestration saga for specialist SLMs

## Design direction

This version avoids the fake-clean-architecture trap where every table, action, and adjective gets its own interface because apparently folders are morality now.

The code follows a more practical shape inspired by *A Philosophy of Software Design*:

- Prefer **deep modules** with simple interfaces.
- Hide implementation details inside the module that owns them.
- Avoid pass-through classes that only rename another class.
- Keep the core workflow readable.
- Use boundaries only where they protect the system from real volatility: databases, model providers, and gRPC.

## Architecture

```text
Mobile App
  ↓
gRPC adapter
  ↓
AssistantWorkflow
  ↓
PostgresKnowledgeStore + ModelGateway
  ↓
Postgres / pgvector + specialist SLM providers
```

The main application module is:

```text
backend/app/assistant/workflow.py
```

It owns the saga:

```text
route question
  ↓
record question
  ↓
retrieve passages
  ↓
run specialist drafts concurrently
  ↓
verify/synthesize
  ↓
record answer
```

## Project layout

```text
backend/
  app/
    assistant/
      types.py           # core request/result objects
      dependencies.py    # two real boundaries: KnowledgeStore and ModelGateway
      workflow.py        # deep module containing orchestration saga

    adapters/
      db/
        models.py        # SQLAlchemy models
        session.py       # async session factory
        store.py         # PostgresKnowledgeStore
      models/
        stub_gateway.py  # deterministic model adapter for MVP
      grpc/
        catholic_ai.proto
        service.py       # gRPC adapter
        server.py        # gRPC + HTTP health server

    config/
      settings.py

  db/
    001_init.sql

  scripts/
    generate_proto.sh

  Dockerfile
  docker-compose.yml
  pyproject.toml

helm/
  catholic-ai-backend/
```

## Why this is cleaner

The previous shape had many thin concepts:

```text
AskQuestionUseCase
QueryRepository
AnswerRepository
Retriever
SLMClient
SLMOrchestrationSaga
```

That looked clean from far away, like a city skyline. Then you opened the files and saw a bunch of one-method wrappers politely handing data to each other like bureaucrats at the DMV.

This version has fewer, deeper concepts:

```text
AssistantWorkflow
KnowledgeStore
ModelGateway
```

The workflow describes the business process. The store hides persistence and retrieval. The gateway hides model behavior.

## Local run

From the repository root, use Task to build and run both applications:

```bash
task tools:check
task deps
task proto
task build
task up
```

Then, in another shell:

```bash
task cli:run
```

Common local commands:

```bash
task --list
task tools:install:mac
task lint
task test
task backend:build
task backend:seed
task cli:build
task cli:cross VERSION=0.1.0
task down
```

Task definitions are split by area under `taskfiles/`:

```text
taskfiles/backend.yml
taskfiles/cli.yml
taskfiles/tools.yml
```

Manual backend workflow:

```bash
cd backend
uv sync
./scripts/generate_proto.sh
docker compose up --build
```

Health check:

```bash
curl http://localhost:8080/healthz
```

## Generate proto manually

```bash
cd backend
./scripts/generate_proto.sh
```

## Build image

```bash
docker build -t ghcr.io/YOUR_ORG/catholic-ai-backend:0.1.0 ./backend
```

## Helm install

```bash
helm install catholic-ai ./helm/catholic-ai-backend \
  --set image.repository=ghcr.io/YOUR_ORG/catholic-ai-backend \
  --set image.tag=0.1.0 \
  --set secrets.DATABASE_URL="postgresql+asyncpg://user:pass@postgres:5432/catholic_ai" \
  --set secrets.OPENAI_API_KEY="your-key"
```

## What is stubbed

The model gateway is currently local and deterministic:

```text
backend/app/adapters/models/local_gateway.py
```

It now includes a first source-bound Bible specialist:

```text
backend/app/adapters/models/bible.py
```

Fresh local databases create the source schema automatically. To import the downloaded Project Gutenberg Douay-Rheims Bible, local Catechism data, and public-domain Apostolic Fathers writings into an existing local database, start Postgres and run:

```bash
task backend:seed
```

The Catechism importer is also manifest-driven:

```text
backend/data/catechism/sources.json
backend/scripts/import_catechism.py
```

The cached local source is the `ccc.json` release from `nossbigg/catechism-ccc-json`, whose README attributes the principal text to the Vatican Catechism archive. To import only the Catechism:

```bash
task backend:import:catechism
```

The Church Fathers importer is manifest-driven:

```text
backend/data/church-fathers/sources.json
backend/scripts/import_church_fathers.py
```

The initial source is Project Gutenberg ebook #77576, *The Writings of the Apostolic Fathers*. To import only those writings:

```bash
task backend:import:fathers
```

Replace the remaining generic specialists with OpenAI, local SLMs, or a model-router implementation later.

The database store currently uses simple domain-filtered retrieval:

```text
backend/app/adapters/db/store.py
```

Replace `find_passages` internals with hybrid pgvector + full-text retrieval when embeddings are generated. The workflow does not need to change.

## Next steps

1. Add Alembic migrations.
2. Add ingestion scripts for public-domain and licensed Catholic texts.
3. Add embedding generation and pgvector search.
4. Replace `StubModelGateway` with real specialist SLM calls.
5. Add automated tests around `AssistantWorkflow`.
6. Add CI for lint, tests, Docker build, and Helm lint.

## Go CLI client

The MVP now includes a Go-based CLI client at:

```text
cli/catholicai
```

It calls the backend through the same gRPC contract that the mobile app will use. That gives us a fast cross-platform test client without binding local workflows to Flutter or mobile simulators, because apparently suffering should be optional.

Typical usage:

```bash
cd cli/catholicai
make proto
make build
./dist/catholicai ask "What does the Church teach about the Eucharist?" --stream
```

Or from the repository root:

```bash
task cli:build
task cli:run
```

Cross-platform binaries:

```bash
task cli:cross VERSION=0.1.0
```
