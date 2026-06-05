package output

import (
	"encoding/json"
	"fmt"
	"io"
	"strings"

	pb "github.com/manning0218/catholic-ai-mvp/cli/catholicai/proto/catholicai/v1"
)

type Format string

const (
	Text Format = "text"
	JSON Format = "json"
)

func PrintResponse(w io.Writer, response *pb.AskQuestionResponse, format Format) error {
	if format == JSON {
		enc := json.NewEncoder(w)
		enc.SetIndent("", "  ")
		return enc.Encode(response)
	}

	// Prefer the explanation (narrative-only) over the full answer blob
	text := strings.TrimSpace(response.Explanation)
	if text == "" {
		text = strings.TrimSpace(response.Answer)
	}
	fmt.Fprintln(w, text)

	if len(response.Citations) > 0 {
		fmt.Fprintln(w, "\nSources:")
		for i, citation := range response.Citations {
			fmt.Fprintf(w, "  [%d] %s — %s", i+1, citation.SourceTitle, citation.SectionRef)
			if citation.Url != "" {
				fmt.Fprintf(w, "\n      %s", citation.Url)
			}
			if citation.Quote != "" {
				q := citation.Quote
				if len(q) > 120 {
					q = q[:117] + "..."
				}
				fmt.Fprintf(w, "\n      \"%s\"", q)
			}
			fmt.Fprintln(w)
		}
	}
	if response.ConfidenceLevel != "" || response.DoctrinalStatus != "" {
		fmt.Fprintf(w, "\n%s confidence  ·  %s\n", response.ConfidenceLevel, response.DoctrinalStatus)
	}
	return nil
}
