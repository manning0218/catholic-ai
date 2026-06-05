package client

import (
	"context"
	"crypto/tls"
	"fmt"
	"io"
	"strings"
	"time"

	pb "github.com/manning0218/catholic-ai-mvp/cli/catholicai/proto/catholicai/v1"
	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials"
	"google.golang.org/grpc/credentials/insecure"
)

type Config struct {
	Address        string
	UseTLS         bool
	Timeout        time.Duration
	UserID         string
	ConversationID string
	Language       string
	Domains        []string
}

type Client struct {
	conn *grpc.ClientConn
	svc  pb.CatholicAiServiceClient
	cfg  Config
}

func New(ctx context.Context, cfg Config) (*Client, error) {
	if strings.TrimSpace(cfg.Address) == "" {
		cfg.Address = "localhost:50051"
	}
	if cfg.Timeout == 0 {
		cfg.Timeout = 60 * time.Second
	}
	if cfg.Language == "" {
		cfg.Language = "en"
	}

	dialOpts := []grpc.DialOption{}
	if cfg.UseTLS {
		dialOpts = append(dialOpts, grpc.WithTransportCredentials(credentials.NewTLS(&tls.Config{})))
	} else {
		dialOpts = append(dialOpts, grpc.WithTransportCredentials(insecure.NewCredentials()))
	}

	conn, err := grpc.NewClient(cfg.Address, dialOpts...)
	if err != nil {
		return nil, fmt.Errorf("create grpc client: %w", err)
	}

	return &Client{
		conn: conn,
		svc:  pb.NewCatholicAiServiceClient(conn),
		cfg:  cfg,
	}, nil
}

func (c *Client) Close() error {
	return c.conn.Close()
}

func (c *Client) Ask(ctx context.Context, question string) (*pb.AskQuestionResponse, error) {
	ctx, cancel := context.WithTimeout(ctx, c.cfg.Timeout)
	defer cancel()

	return c.svc.AskQuestion(ctx, c.request(question))
}

func (c *Client) Stream(ctx context.Context, question string, onChunk func(*pb.AnswerChunk) error) error {
	ctx, cancel := context.WithTimeout(ctx, c.cfg.Timeout)
	defer cancel()

	stream, err := c.svc.StreamAnswer(ctx, c.request(question))
	if err != nil {
		return err
	}

	for {
		chunk, err := stream.Recv()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}
		if err := onChunk(chunk); err != nil {
			return err
		}
		if chunk.Done {
			return nil
		}
	}
}

func (c *Client) request(question string) *pb.AskQuestionRequest {
	return &pb.AskQuestionRequest{
		UserId:           c.cfg.UserID,
		ConversationId:   c.cfg.ConversationID,
		Question:         question,
		PreferredDomains: c.cfg.Domains,
		Language:         c.cfg.Language,
	}
}
