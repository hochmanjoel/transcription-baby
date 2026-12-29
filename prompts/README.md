# Prompts

System prompts for the LLM pipeline. Each pass has its own file, so you can edit them independently and version them in git. The app loads them at runtime.

- `extract.txt` — Pass 1: per-chunk structured JSON extraction (ideas, claims, quotes, tangents, etc.)
- `synthesize.txt` — Pass 2: merge extracts into the final markdown summary
- `slug.txt` — Pass 3: generate a 2–5 word kebab-case topic slug from the summary

The names in the examples (such as "Juniper") are fictional.

## Versioning

Each file starts with a `# prompt_version:` line. The version and a hash of the file are recorded in the summary frontmatter, so you can tell which prompt produced which output. If you change a prompt, bump the version.

## Using your own prompts

Set `prompt_dir` under `[paths]` in `~/.config/brainstorm-transcriber/config.toml`. Any prompt missing from that folder falls back to the version here.
