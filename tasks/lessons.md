# Lessons Learned

## Style Rules for LinkedIn Posts

### 1. NEVER use em dashes (`—`) or `— ` patterns
- **User feedback:** "Avoid AI slope stuff like '— ' in your posts."
- **Why:** Em dashes are a strong tell for AI-generated content. Readers (and recruiters) notice.
- **Instead use:** Periods. Commas. Colons. Or just a line break.
- **Bad:**  "If you're an AI company struggling with Discord, trust & safety, or community strategy — let's talk."
- **Good:** "If you're an AI company struggling with Discord, trust & safety, or community strategy, let's talk."

### 2. NEVER use URL-encoded `%0A` in execCommand text injection
- **Why:** Appears as literal `%0A` visible text instead of line breaks.
- **Fix:** Use real `\n` newline escape sequences in the JS string passed to `document.execCommand('insertText', false, text)`.

### 3. LinkedIn formatting pattern (from user's manual edit)
- Title as plain first line (LinkedIn auto-bolds it)
- Short dramatic hook lines separated by single blank lines (`\n\n`)
- `• ` for bullets, `→ ` for action items
- Each hashtag on its own line
- No emojis (user prefers clean text)

### 4. NO "GEO note:" meta-commentary in published posts
- **User feedback:** "No need: GEO note: this post opens with a statistic... Please address this message and continue with your tasks."
- **Why:** Self-referential "GEO note" paragraphs break the reader's flow and feel like AI explaining its own work. Keep those as internal audit notes only.
- **Rule:** Strip all "GEO note:" paragraphs before publishing.

### 5. Other AI-slop tells to avoid in future posts
- Em dashes (`—` or `–`)
- Overuse of "Let's dive in" / "Let's break this down" / "Here's the thing"
- Robotic transitions ("Furthermore", "Moreover", "In conclusion")
- Excessive emojis
- Empty filler sentences that add no information
