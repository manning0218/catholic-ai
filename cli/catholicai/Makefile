APP := catholicai
VERSION ?= 0.1.0
DIST := dist
PROTO_DIR := proto
PROTO_FILE := proto/catholicai/v1/catholic_ai.proto

.PHONY: proto build run clean test cross

proto:
	protoc \
		--go_out=. --go_opt=paths=source_relative \
		--go-grpc_out=. --go-grpc_opt=paths=source_relative \
		$(PROTO_FILE)

build:
	go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP) ./cmd/catholicai

run:
	go run ./cmd/catholicai ask "What does the Church teach about the Eucharist?" --stream

test:
	go test ./...

cross:
	mkdir -p $(DIST)
	GOOS=darwin GOARCH=amd64 go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP)-darwin-amd64 ./cmd/catholicai
	GOOS=darwin GOARCH=arm64 go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP)-darwin-arm64 ./cmd/catholicai
	GOOS=linux GOARCH=amd64 go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP)-linux-amd64 ./cmd/catholicai
	GOOS=linux GOARCH=arm64 go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP)-linux-arm64 ./cmd/catholicai
	GOOS=windows GOARCH=amd64 go build -ldflags "-X main.version=$(VERSION)" -o $(DIST)/$(APP)-windows-amd64.exe ./cmd/catholicai

clean:
	rm -rf $(DIST)
