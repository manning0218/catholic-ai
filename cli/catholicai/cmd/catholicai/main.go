package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/manning0218/catholic-ai-mvp/cli/catholicai/internal/client"
	"github.com/manning0218/catholic-ai-mvp/cli/catholicai/internal/output"
	"github.com/manning0218/catholic-ai-mvp/cli/catholicai/internal/ui"
	pb "github.com/manning0218/catholic-ai-mvp/cli/catholicai/proto/catholicai/v1"
)

var version = "dev"

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}

func run(args []string) error {
	if len(args) == 0 {
		usage()
		return nil
	}

	switch args[0] {
	case "ask":
		return ask(args[1:])
	case "chat":
		return chat(args[1:])
	case "version":
		fmt.Println(version)
		return nil
	case "help", "-h", "--help":
		usage()
		return nil
	default:
		return fmt.Errorf("unknown command %q", args[0])
	}
}

func ask(args []string) error {
	opts, rest, err := parseOptions("ask", args)
	if err != nil {
		return err
	}

	question := strings.TrimSpace(strings.Join(rest, " "))
	if question == "" {
		return fmt.Errorf("question is required")
	}

	return askOnce(context.Background(), opts, question)
}

func chat(args []string) error {
	opts, rest, err := parseOptions("chat", args)
	if err != nil {
		return err
	}
	if len(rest) > 0 {
		return fmt.Errorf("chat does not accept a question argument; type questions at the prompt")
	}

	if opts.format != output.Text {
		return fmt.Errorf("chat only supports text output")
	}

	return ui.RunChat(context.Background(), ui.ChatConfig{
		Client: client.Config{
			Address:        opts.address,
			UseTLS:         opts.useTLS,
			Timeout:        opts.timeout,
			UserID:         opts.userID,
			ConversationID: opts.conversationID,
			Language:       opts.language,
			Domains:        opts.domains,
		},
		Stream: opts.stream,
	})
}

type options struct {
	address        string
	useTLS         bool
	stream         bool
	userID         string
	conversationID string
	language       string
	domains        []string
	format         output.Format
	timeout        time.Duration
	showLogo       bool
}

func parseOptions(name string, args []string) (options, []string, error) {
	fs := flag.NewFlagSet(name, flag.ContinueOnError)
	fs.SetOutput(os.Stderr)

	address := fs.String("addr", envOrDefault("CATHOLIC_AI_ADDR", "localhost:50051"), "gRPC backend address")
	useTLS := fs.Bool("tls", envBool("CATHOLIC_AI_TLS", false), "use TLS for gRPC")
	stream := fs.Bool("stream", false, "stream answer chunks")
	userID := fs.String("user", envOrDefault("CATHOLIC_AI_USER_ID", ""), "user id")
	conversationID := fs.String("conversation", "", "conversation id")
	language := fs.String("language", "en", "language code")
	domains := fs.String("domains", "", "comma-separated preferred domains, e.g. catechism,scripture")
	format := fs.String("format", "text", "output format: text or json")
	timeout := fs.Duration("timeout", 90*time.Second, "request timeout")
	showLogo := fs.Bool("logo", envBool("CATHOLIC_AI_LOGO", true), "show startup ASCII logo and animation")

	if err := fs.Parse(args); err != nil {
		return options{}, nil, err
	}

	outFormat := output.Format(*format)
	if outFormat != output.Text && outFormat != output.JSON {
		return options{}, nil, fmt.Errorf("unsupported format %q", *format)
	}

	return options{
		address:        *address,
		useTLS:         *useTLS,
		stream:         *stream,
		userID:         *userID,
		conversationID: *conversationID,
		language:       *language,
		domains:        splitCSV(*domains),
		format:         outFormat,
		timeout:        *timeout,
		showLogo:       *showLogo,
	}, fs.Args(), nil
}

func askOnce(ctx context.Context, opts options, question string) error {
	cfg := client.Config{
		Address:        opts.address,
		UseTLS:         opts.useTLS,
		Timeout:        opts.timeout,
		UserID:         opts.userID,
		ConversationID: opts.conversationID,
		Language:       opts.language,
		Domains:        opts.domains,
	}

	cli, err := client.New(ctx, cfg)
	if err != nil {
		return err
	}
	defer cli.Close()

	if ui.ShouldAnimate(opts.showLogo, string(opts.format), os.Stdout) {
		ui.AnimateStartup(os.Stdout, 110*time.Millisecond)
	}

	if opts.stream {
		var answer strings.Builder
		var lastQueryID string
		var lastAnswerID string
		return cli.Stream(ctx, question, func(chunk *pb.AnswerChunk) error {
			lastQueryID = chunk.GetQueryId()
			lastAnswerID = chunk.GetAnswerId()
			if opts.format == output.JSON {
				// For streaming JSON, emit newline-delimited chunks.
				fmt.Fprintf(os.Stdout, `{"answer_id":%q,"query_id":%q,"content_delta":%q,"done":%t}`+"\n", chunk.GetAnswerId(), chunk.GetQueryId(), chunk.GetContentDelta(), chunk.GetDone())
				return nil
			}
			fmt.Fprint(os.Stdout, chunk.GetContentDelta())
			answer.WriteString(chunk.GetContentDelta())
			if chunk.GetDone() {
				fmt.Fprintln(os.Stdout)
				_ = lastQueryID
				_ = lastAnswerID
			}
			return nil
		})
	}

	response, err := cli.Ask(ctx, question)
	if err != nil {
		return err
	}

	return output.PrintResponse(os.Stdout, response, opts.format)
}

func usage() {
	fmt.Println(`catholicai - CLI client for the Catholic AI backend

Usage:
  catholicai ask "What does the Church teach about the Eucharist?"
  catholicai ask --stream "Explain John 16:23-28"
  catholicai ask --domains canon_law,pastoral "What is canon law on marriage?"
  catholicai ask --logo=false "Explain John 16"
  catholicai chat --stream

Commands:
  ask       Ask the backend a question
  chat      Open the interactive TUI
  version   Print CLI version
  help      Show help

Environment:
  CATHOLIC_AI_ADDR      gRPC backend address, default localhost:50051
  CATHOLIC_AI_TLS       true/false
  CATHOLIC_AI_USER_ID   default user id
  CATHOLIC_AI_LOGO      true/false startup logo, default true`)
}

func splitCSV(value string) []string {
	if strings.TrimSpace(value) == "" {
		return nil
	}
	parts := strings.Split(value, ",")
	out := make([]string, 0, len(parts))
	for _, part := range parts {
		part = strings.TrimSpace(part)
		if part != "" {
			out = append(out, part)
		}
	}
	return out
}

func envOrDefault(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}

func envBool(key string, fallback bool) bool {
	value := strings.ToLower(strings.TrimSpace(os.Getenv(key)))
	if value == "true" || value == "1" || value == "yes" {
		return true
	}
	if value == "false" || value == "0" || value == "no" {
		return false
	}
	return fallback
}
