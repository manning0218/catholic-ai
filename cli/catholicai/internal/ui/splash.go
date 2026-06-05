package ui

import (
	"fmt"
	"io"
	"os"
	"strings"
	"time"
)

const Logo = "\n" +
	"   ______      __  __          ___        ______\n" +
	"  / ____/___ _/ /_/ /_  ____  / (_)____  / ____/___ ___\n" +
	" / /   / __ `/ __/ __ \\/ __ \\/ / / ___/ / /   / __ `__ \\\n" +
	"/ /___/ /_/ / /_/ / / / /_/ / / / /__  / /___/ / / / / /\n" +
	"\\____/\\__,_/\\__/_/ /_/\\____/_/_/\\___/  \\____/_/ /_/ /_/\n\n" +
	"        doctrine-grounded AI, with fewer hallucinations\n"

var frames = []string{
	"consulting the router",
	"retrieving sources",
	"summoning specialist models",
	"checking citations",
}

// ShouldAnimate returns true when startup animation should be shown.
// It stays quiet for JSON output, redirected stdout, and automation scripts because
// machines hate confetti even more than people claim to.
func ShouldAnimate(enabled bool, format string, out *os.File) bool {
	if !enabled || strings.EqualFold(format, "json") {
		return false
	}
	info, err := out.Stat()
	if err != nil {
		return false
	}
	return (info.Mode() & os.ModeCharDevice) != 0
}

func PrintLogo(w io.Writer) {
	fmt.Fprint(w, Logo)
}

func AnimateStartup(w io.Writer, delay time.Duration) {
	PrintLogo(w)
	for _, frame := range frames {
		fmt.Fprintf(w, "\r%-48s", "• "+frame+"...")
		time.Sleep(delay)
	}
	fmt.Fprintf(w, "\r%-48s\n\n", "• ready")
}
