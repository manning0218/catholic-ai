package ui

import (
	"context"
	"fmt"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/textinput"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"github.com/manning0218/catholic-ai-mvp/cli/catholicai/internal/client"
	pb "github.com/manning0218/catholic-ai-mvp/cli/catholicai/proto/catholicai/v1"
)

// ──────────────────────────────────────────────────────────────
// Cross icon (Latin cross) used throughout the UI
// ──────────────────────────────────────────────────────────────

const crossIcon = "✝"

// ──────────────────────────────────────────────────────────────
// Colour palette — warm gold / ivory / deep navy
// ──────────────────────────────────────────────────────────────

var (
	gold    = lipgloss.Color("#D4A843")
	ivory   = lipgloss.Color("#F5F0E8")
	cream   = lipgloss.Color("#E8E0D0")
	navy    = lipgloss.Color("#1B2838")
	slate   = lipgloss.Color("#6B7D8E")
	dimGray = lipgloss.Color("#4A4A4A")
	warmRed = lipgloss.Color("#C05050")
	sage    = lipgloss.Color("#7CA982")
	sky     = lipgloss.Color("#6CA6CD")
	amber   = lipgloss.Color("#C4892A")
	moss    = lipgloss.Color("#5A7A5A")
)

// ──────────────────────────────────────────────────────────────
// Styles
// ──────────────────────────────────────────────────────────────

var (
	headerStyle = lipgloss.NewStyle().
			Background(navy).
			Foreground(gold).
			Bold(true).
			Padding(0, 2)

	headerSubtitleStyle = lipgloss.NewStyle().
				Background(navy).
				Foreground(slate).
				Padding(0, 1)

	headerBarStyle = lipgloss.NewStyle().
			Background(navy)

	viewportBorderStyle = lipgloss.NewStyle().
				Border(lipgloss.RoundedBorder()).
				BorderForeground(dimGray).
				Padding(0, 1)

	inputBorderStyle = lipgloss.NewStyle().
				Border(lipgloss.RoundedBorder()).
				BorderForeground(gold).
				Padding(0, 1)

	statusBarStyle = lipgloss.NewStyle().
			Background(lipgloss.Color("#2A2A2A")).
			Foreground(slate).
			Padding(0, 1)

	statusBusyStyle = lipgloss.NewStyle().
			Background(lipgloss.Color("#2A2A2A")).
			Foreground(gold).
			Bold(true).
			Padding(0, 1)

	userLabelStyle = lipgloss.NewStyle().
			Foreground(sky).
			Bold(true)

	assistantLabelStyle = lipgloss.NewStyle().
				Foreground(sage).
				Bold(true)

	systemLabelStyle = lipgloss.NewStyle().
				Foreground(slate).
				Italic(true)

	errorLabelStyle = lipgloss.NewStyle().
			Foreground(warmRed).
			Bold(true)

	userMsgStyle = lipgloss.NewStyle().
			Foreground(ivory)

	assistantMsgStyle = lipgloss.NewStyle().
				Foreground(cream)

	// Source panel styles
	sourcesHeaderStyle = lipgloss.NewStyle().
				Foreground(amber).
				Bold(true)

	sourcesHintStyle = lipgloss.NewStyle().
				Foreground(slate).
				Italic(true)

	sourceItemStyle = lipgloss.NewStyle().
			Foreground(cream)

	sourceRefStyle = lipgloss.NewStyle().
			Foreground(gold)

	sourceQuoteStyle = lipgloss.NewStyle().
				Foreground(slate).
				Italic(true)

	sourceUrlStyle = lipgloss.NewStyle().
			Foreground(sky)

	sourceDividerStyle = lipgloss.NewStyle().
				Foreground(lipgloss.Color("#3A3A3A"))

	confidenceHighStyle = lipgloss.NewStyle().
				Foreground(moss).
				Bold(true)

	confidenceMedStyle = lipgloss.NewStyle().
				Foreground(amber)

	confidenceLowStyle = lipgloss.NewStyle().
				Foreground(slate).
				Italic(true)

	doctrinalStyle = lipgloss.NewStyle().
			Foreground(dimGray).
			Italic(true)

	dividerStyle = lipgloss.NewStyle().
			Foreground(dimGray)

	scrollHintStyle = lipgloss.NewStyle().
			Foreground(slate).
			Italic(true)
)

// ──────────────────────────────────────────────────────────────
// Public API
// ──────────────────────────────────────────────────────────────

type ChatConfig struct {
	Client client.Config
	Stream bool
}

func RunChat(ctx context.Context, cfg ChatConfig) error {
	input := textinput.New()
	input.Placeholder = "Ask about Scripture, doctrine, or Catholic teaching..."
	input.Prompt = crossIcon + " "
	input.Focus()
	input.CharLimit = 600

	model := chatModel{
		ctx:      ctx,
		cfg:      cfg,
		input:    input,
		viewport: viewport.New(80, 20),
		messages: []message{
			{role: "system", content: "Welcome to Catholic AI. Ask anything about Scripture, doctrine, Canon Law, or the Councils."},
		},
		histIdx: -1,
	}
	model.refreshViewport()

	_, err := tea.NewProgram(model, tea.WithAltScreen(), tea.WithMouseCellMotion()).Run()
	return err
}

// ──────────────────────────────────────────────────────────────
// Types
// ──────────────────────────────────────────────────────────────

type citationEntry struct {
	sourceTitle string
	sectionRef  string
	quote       string
	url         string
}

type message struct {
	role        string
	content     string // explanation (narrative only)
	citations   []citationEntry
	confidence  string
	doctrinal   string
	expanded    bool // whether the sources panel is shown
	err         bool
}

type chatModel struct {
	ctx      context.Context
	cfg      ChatConfig
	input    textinput.Model
	viewport viewport.Model
	messages []message
	history  []string
	histIdx  int
	draft    string
	width    int
	height   int
	busy     bool
	frame    int
}

type answerMsg struct {
	explanation string
	citations   []citationEntry
	confidence  string
	doctrinal   string
	err         error
}

type tickMsg time.Time

// ──────────────────────────────────────────────────────────────
// Bubble Tea lifecycle
// ──────────────────────────────────────────────────────────────

func (m chatModel) Init() tea.Cmd {
	return textinput.Blink
}

func (m chatModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	var cmds []tea.Cmd

	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height
		contentWidth := max(20, msg.Width-4)
		// Header(1) + border top(1) + border bottom(1) + input border(3) + status(1) + padding(1) = 8
		m.viewport.Width = contentWidth
		m.viewport.Height = max(4, msg.Height-10)
		m.input.Width = max(10, msg.Width-8)
		m.refreshViewport()

	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "esc":
			return m, tea.Quit
		case "pgup":
			m.viewport.HalfViewUp()
			return m, nil
		case "pgdown":
			m.viewport.HalfViewDown()
			return m, nil
		case "ctrl+u":
			m.viewport.HalfViewUp()
			return m, nil
		case "ctrl+d":
			m.viewport.HalfViewDown()
			return m, nil
		case "tab":
			// Toggle sources panel on the last assistant message
			if !m.busy {
				for i := len(m.messages) - 1; i >= 0; i-- {
					if m.messages[i].role == "assistant" {
						m.messages[i].expanded = !m.messages[i].expanded
						m.refreshViewport()
						break
					}
				}
			}
			return m, nil
		case "up":
			if m.busy || len(m.history) == 0 {
				return m, nil
			}
			if m.histIdx == -1 {
				m.draft = m.input.Value()
				m.histIdx = 0
			} else if m.histIdx < len(m.history)-1 {
				m.histIdx++
			}
			m.input.SetValue(m.history[len(m.history)-1-m.histIdx])
			m.input.CursorEnd()
			return m, nil
		case "down":
			if m.busy || m.histIdx == -1 {
				return m, nil
			}
			if m.histIdx > 0 {
				m.histIdx--
				m.input.SetValue(m.history[len(m.history)-1-m.histIdx])
				m.input.CursorEnd()
			} else {
				m.histIdx = -1
				m.input.SetValue(m.draft)
				m.input.CursorEnd()
			}
			return m, nil
		case "enter":
			if m.busy {
				return m, nil
			}
			question := strings.TrimSpace(m.input.Value())
			if question == "" {
				return m, nil
			}
			if question == "/quit" || question == "/exit" {
				return m, tea.Quit
			}
			if question == "/clear" {
				m.messages = m.messages[:0]
				m.input.SetValue("")
				m.refreshViewport()
				return m, nil
			}
			m.history = append(m.history, question)
			m.histIdx = -1
			m.draft = ""
			m.input.SetValue("")
			m.busy = true
			m.frame = 0
			m.messages = append(m.messages, message{role: "you", content: question})
			m.refreshViewport()
			return m, tea.Batch(m.ask(question), tick())
		}

	case answerMsg:
		m.busy = false
		if msg.err != nil {
			m.messages = append(m.messages, message{
				role:    "error",
				content: msg.err.Error(),
				err:     true,
			})
		} else {
			m.messages = append(m.messages, message{
				role:       "assistant",
				content:    msg.explanation,
				citations:  msg.citations,
				confidence: msg.confidence,
				doctrinal:  msg.doctrinal,
				expanded:   false,
			})
		}
		m.refreshViewport()

	case tickMsg:
		if m.busy {
			m.frame++
			return m, tick()
		}
	}

	var cmd tea.Cmd
	m.input, cmd = m.input.Update(msg)
	cmds = append(cmds, cmd)
	m.viewport, cmd = m.viewport.Update(msg)
	cmds = append(cmds, cmd)

	return m, tea.Batch(cmds...)
}

// ──────────────────────────────────────────────────────────────
// View
// ──────────────────────────────────────────────────────────────

func (m chatModel) View() string {
	width := max(40, m.width)
	contentWidth := max(20, width-4)

	// ── Header bar ──
	title := headerStyle.Render(crossIcon + "  Catholic AI")
	subtitle := headerSubtitleStyle.Render("doctrine-grounded local assistant")
	headerContent := lipgloss.JoinHorizontal(lipgloss.Center, title, subtitle)
	headerPad := max(0, width-lipgloss.Width(headerContent))
	header := headerBarStyle.Width(width).Render(headerContent + strings.Repeat(" ", headerPad))

	// ── Conversation viewport ──
	panel := viewportBorderStyle.Width(contentWidth).Render(m.viewport.View())

	// ── Scroll indicator ──
	scrollInfo := ""
	if m.viewport.TotalLineCount() > m.viewport.Height {
		pct := m.viewport.ScrollPercent()
		if pct < 1.0 {
			scrollInfo = scrollHintStyle.Render(
				fmt.Sprintf("  %s scroll: PgUp/PgDn  Ctrl+U/D  Mouse  (%d%%)", crossIcon, int(pct*100)))
		}
	}

	// ── Input ──
	inputBox := inputBorderStyle.Width(contentWidth).Render(m.input.View())

	// ── Status bar ──
	var status string
	if m.busy {
		spinner := thinkingFrames[m.frame%len(thinkingFrames)]
		status = statusBusyStyle.Width(width - 2).Render(
			fmt.Sprintf(" %s %s  Consulting sources...", crossIcon, spinner))
	} else {
		status = statusBarStyle.Width(width - 2).Render(
			" Enter send  |  Tab toggle sources  |  PgUp/PgDn scroll  |  ↑↓ history  |  /clear  /quit")
	}

	parts := []string{header, panel}
	if scrollInfo != "" {
		parts = append(parts, scrollInfo)
	}
	parts = append(parts, inputBox, status)

	return lipgloss.JoinVertical(lipgloss.Left, parts...)
}

// ──────────────────────────────────────────────────────────────
// Viewport content rendering
// ──────────────────────────────────────────────────────────────

func (m *chatModel) refreshViewport() {
	w := max(40, m.viewport.Width-2)
	lines := make([]string, 0, len(m.messages)*6)

	for i, msg := range m.messages {
		if i > 0 {
			lines = append(lines, "")
		}

		switch msg.role {
		case "you":
			lines = append(lines, userLabelStyle.Render("  You"))
			lines = append(lines, userMsgStyle.Render(indent(wrap(msg.content, w-4), "  ")))

		case "assistant":
			lines = append(lines, assistantLabelStyle.Render(crossIcon+"  Catholic AI"))
			// ── Main answer (narrative only) ──
			lines = append(lines, assistantMsgStyle.Render(indent(wrap(msg.content, w-4), "  ")))

			// ── Confidence + doctrinal status ──
			if msg.confidence != "" || msg.doctrinal != "" {
				lines = append(lines, "")
				meta := renderMeta(msg.confidence, msg.doctrinal)
				lines = append(lines, indent(meta, "  "))
			}

			// ── Sources toggle ──
			if len(msg.citations) > 0 {
				lines = append(lines, "")
				if msg.expanded {
					lines = append(lines, sourcesHeaderStyle.Render("  ▼ Sources"))
					lines = append(lines, renderSources(msg.citations, w)...)
					lines = append(lines, sourcesHintStyle.Render("  Tab to collapse sources"))
				} else {
					hint := fmt.Sprintf("  ▶ Sources  (%d)", len(msg.citations))
					lines = append(lines, sourcesHeaderStyle.Render(hint))
					lines = append(lines, sourcesHintStyle.Render("  Tab to expand"))
				}
			}

		case "system":
			lines = append(lines, systemLabelStyle.Render("  "+crossIcon+" "+msg.content))

		case "error":
			lines = append(lines, errorLabelStyle.Render("  Error"))
			lines = append(lines, errorLabelStyle.Render(indent(wrap(msg.content, w-4), "  ")))
		}

		if i < len(m.messages)-1 {
			lines = append(lines, dividerStyle.Render("  "+strings.Repeat("─", max(12, w-6))))
		}
	}

	// Show thinking indicator inline
	if m.busy {
		lines = append(lines, "")
		lines = append(lines, dividerStyle.Render("  "+strings.Repeat("─", max(12, w-6))))
		spinner := thinkingFrames[m.frame%len(thinkingFrames)]
		lines = append(lines, assistantLabelStyle.Render(crossIcon+"  Catholic AI"))
		lines = append(lines, assistantMsgStyle.Render(
			fmt.Sprintf("  %s Searching Scripture, Catechism, Canon Law, Councils...", spinner)))
	}

	m.viewport.SetContent(strings.Join(lines, "\n"))
	m.viewport.GotoBottom()
}

// renderSources formats the expandable sources panel.
func renderSources(citations []citationEntry, w int) []string {
	lines := []string{}

	// Group by source title for cleaner presentation
	type group struct {
		title string
		items []citationEntry
	}
	var groups []group
	seen := map[string]int{}
	for _, c := range citations {
		if idx, ok := seen[c.sourceTitle]; ok {
			groups[idx].items = append(groups[idx].items, c)
		} else {
			seen[c.sourceTitle] = len(groups)
			groups = append(groups, group{title: c.sourceTitle, items: []citationEntry{c}})
		}
	}

	for gi, g := range groups {
		if gi > 0 {
			lines = append(lines, sourceDividerStyle.Render("  "+strings.Repeat("·", max(8, w/3))))
		}
		// Source title
		lines = append(lines, sourceRefStyle.Render("  "+g.title))

		for _, c := range g.items {
			// Section reference
			lines = append(lines, sourceItemStyle.Render("    "+c.sectionRef))
			// Quote excerpt
			if c.quote != "" {
				q := strings.TrimSpace(c.quote)
				if len(q) > 160 {
					q = q[:157] + "..."
				}
				lines = append(lines, sourceQuoteStyle.Render(indent(wrap("\""+q+"\"", w-8), "    ")))
			}
			// URL
			if c.url != "" {
				lines = append(lines, sourceUrlStyle.Render("    "+c.url))
			}
		}
	}

	return lines
}

// renderMeta renders the confidence + doctrinal status line.
func renderMeta(confidence, doctrinal string) string {
	var parts []string

	if confidence != "" {
		var s string
		switch confidence {
		case "high":
			s = confidenceHighStyle.Render(crossIcon + " High confidence")
		case "medium":
			s = confidenceMedStyle.Render(crossIcon + " Medium confidence")
		default:
			s = confidenceLowStyle.Render(crossIcon + " Low confidence")
		}
		parts = append(parts, s)
	}

	if doctrinal != "" {
		parts = append(parts, doctrinalStyle.Render(humanizeStatus(doctrinal)))
	}

	return strings.Join(parts, "  ·  ")
}

func indent(text string, prefix string) string {
	lines := strings.Split(text, "\n")
	for i, line := range lines {
		if line != "" {
			lines[i] = prefix + line
		}
	}
	return strings.Join(lines, "\n")
}

// ──────────────────────────────────────────────────────────────
// Backend communication
// ──────────────────────────────────────────────────────────────

func (m chatModel) ask(question string) tea.Cmd {
	return func() tea.Msg {
		cli, err := client.New(m.ctx, m.cfg.Client)
		if err != nil {
			return answerMsg{err: err}
		}
		defer cli.Close()

		if m.cfg.Stream {
			var explanation strings.Builder
			var citations []citationEntry
			var confidence, doctrinal string
			err := cli.Stream(m.ctx, question, func(chunk *pb.AnswerChunk) error {
				if chunk.GetExplanation() != "" {
					explanation.Reset()
					explanation.WriteString(chunk.GetExplanation())
				} else {
					explanation.WriteString(chunk.GetContentDelta())
				}
				if chunk.GetDone() {
					citations = toCitationEntries(chunk.GetCitations())
				}
				return nil
			})
			if err != nil {
				return answerMsg{err: err}
			}
			return answerMsg{
				explanation: strings.TrimSpace(explanation.String()),
				citations:   citations,
				confidence:  confidence,
				doctrinal:   doctrinal,
			}
		}

		response, err := cli.Ask(m.ctx, question)
		if err != nil {
			return answerMsg{err: err}
		}
		return answerMsg{
			explanation: explanationText(response),
			citations:   toCitationEntries(response.GetCitations()),
			confidence:  response.GetConfidenceLevel(),
			doctrinal:   response.GetDoctrinalStatus(),
		}
	}
}

// explanationText returns the clean narrative text, preferring the
// dedicated explanation field and falling back to answer.
func explanationText(r *pb.AskQuestionResponse) string {
	if e := strings.TrimSpace(r.GetExplanation()); e != "" {
		return e
	}
	return strings.TrimSpace(r.GetAnswer())
}

func toCitationEntries(citations []*pb.Citation) []citationEntry {
	if len(citations) == 0 {
		return nil
	}
	entries := make([]citationEntry, 0, len(citations))
	for _, c := range citations {
		entries = append(entries, citationEntry{
			sourceTitle: c.GetSourceTitle(),
			sectionRef:  c.GetSectionRef(),
			quote:       c.GetQuote(),
			url:         c.GetUrl(),
		})
	}
	return entries
}

// ──────────────────────────────────────────────────────────────
// Helpers
// ──────────────────────────────────────────────────────────────

func humanizeStatus(status string) string {
	switch status {
	case "defined_doctrine":
		return "Defined doctrine"
	case "authoritative_teaching":
		return "Authoritative teaching"
	case "disciplinary_practice":
		return "Disciplinary practice"
	case "theological_opinion":
		return "Theological opinion"
	case "pastoral_guidance":
		return "Pastoral guidance"
	case "catechism_grounded_draft":
		return "Catechism-grounded draft"
	case "scripture_grounded_draft":
		return "Scripture-grounded draft"
	case "local_draft":
		return "Local draft"
	case "mvp_stub":
		return "MVP stub"
	default:
		return strings.ReplaceAll(status, "_", " ")
	}
}

var thinkingFrames = []string{"⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"}

func tick() tea.Cmd {
	return tea.Tick(120*time.Millisecond, func(t time.Time) tea.Msg {
		return tickMsg(t)
	})
}

func wrap(value string, width int) string {
	var out []string
	for _, paragraph := range strings.Split(value, "\n") {
		words := strings.Fields(paragraph)
		if len(words) == 0 {
			out = append(out, "")
			continue
		}

		line := words[0]
		for _, word := range words[1:] {
			if len(line)+1+len(word) > width {
				out = append(out, line)
				line = word
				continue
			}
			line += " " + word
		}
		out = append(out, line)
	}
	return strings.Join(out, "\n")
}

func max(a int, b int) int {
	if a > b {
		return a
	}
	return b
}
