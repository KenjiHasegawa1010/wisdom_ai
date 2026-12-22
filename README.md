# Wisdom AI

A local-first AI conversation app for thinking through questions about work and life. Explore perspectives from philosophy, ethics, and the human sciences, check references, and consider a practical next step.

[日本語版](README.ja.md)

## What you can do

- Ask questions in English or Japanese and continue a conversation from its local history.
- Explore relevant classical and Japanese thought through automatically retrieved reference explanations.
- Choose a local Ollama model or a supported cloud provider. Standard answers use one generation request. Deep Thinking adds an analysis request before the final answer.
- Optionally search OpenAlex and Wikipedia for web excerpts. Review the linked sources and check important claims yourself.
- Stop generation and delete a conversation after confirmation. You can also copy answers, request a continuation for a truncated answer, and collapse the side panels.

## Start on Windows

1. Install Python 3.12 or newer and Node.js 24. For local AI, install and start [Ollama](https://ollama.com/download/windows).
2. Open PowerShell in this folder and run

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-WisdomAI.ps1
```

The launcher prepares dependencies on first run and opens the browser at http://127.0.0.1:3001. The API runs on port 8001. Keep the launcher window open. Press Enter in that window to stop the services it started.

## Choose an AI service

Open **AI and answer settings**, select a service and model, and use **Check connections** if needed. The chat page explains missing settings, connection errors, and model preparation.

- **Ollama** runs models on your PC without cloud API fees. Choose an installed model, or select a catalog model and use **Download model**. Downloads need disk space; inference uses RAM or GPU memory and electricity. The catalog is curated and does not automatically track the whole Ollama library.
- **Cloud providers** require your own API key and account access. Copy `.env.example` to `.env` in the project folder, set the relevant key, and restart Wisdom AI. Examples include `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, and `SAKANA_API_KEY`. Check provider pricing and limits. Sakana AI key validity is checked when a request is made.

Local models can take time, especially on smaller PCs. Deep Thinking makes an additional generation request and can take longer or cost more with cloud services. AI answers may contain errors or bias.

### Ollama generation and thinking

Ollama requests use a default generation limit of 16,384 tokens per call. To change it, set `OLLAMA_MAX_OUTPUT_TOKENS` in the project’s `.env` file and restart Wisdom AI. Values are bounded to 1,024–65,536. Larger limits may take longer and need more memory. Cloud provider limits are unchanged.

For models named `gpt-oss` (including tags and namespaced variants), Standard requests low thinking effort and Deep Thinking requests medium. Deep Thinking still makes two generation calls. Other Ollama models retain their default thinking behavior. Custom aliases without the GPT-OSS name also retain the default. Use a recent Ollama version that supports named thinking levels. See [Ollama thinking controls](https://docs.ollama.com/capabilities/thinking).

## How answers are presented

Wisdom AI aims to start with a direct takeaway. Simple questions may receive a short answer. More complex consultations may include a few relevant perspectives, the reasons behind a suggestion, important trade-offs, and one to three practical steps. The structure varies with the question.

Relevant classical ideas are connected to present-day situations when useful. Historical teachings, modern applications, research findings, and value judgments may differ. Check the cited work and links when a claim matters. Sources and interpretations can be incomplete or mistaken.

Try asking “How can I give constructive feedback to a colleague?” and then add a constraint such as “We have only ten minutes.” Compare how the suggestions change. For sensitive decisions, seek qualified advice where appropriate.

## Learning and trade-offs

| Strength | What to consider |
| --- | --- |
| Local models can be used without cloud API fees. | Your PC needs enough memory and storage, and uses electricity. Larger models may respond slowly. |
| Comparing models, context, and answer modes can make LLM behavior easier to explore. | Outputs can vary even for the same question. Record the model and settings when comparing results. |
| Classical references can surface different ways to frame a decision. | Check the linked sources and their historical context. AI answers may contain errors or bias. |

Try the same question in Standard and Deep Thinking, then add one constraint such as a limited budget. Compare the suggestions and waiting times. Use nonconfidential examples when trying cloud services or web search.

## Privacy and safe use

Conversations are stored locally without encryption. There is no user login or enforced spending cap. Keep the app on your own PC and do not expose it to a network. Never share `.env`, local databases, or logs.

Cloud requests send conversation content to the selected provider. Optional web search sends up to 300 characters of the question to OpenAlex and Wikipedia. Avoid entering personal or confidential information when using external services.

## Reference library and logo

[The reference library](knowledge/README.md) contains 150 bilingual explanations. Interpretations and suggested applications are distinguished from source passages. Linked editions and translations have their own terms.

The header logo and launcher icon use the same geometric design. Run `python scripts/generate_icon.py` to regenerate the PNG and ICO assets.

## Development and publication

See [contributing](CONTRIBUTING.md) for development commands and [the publication checklist](docs/publication.md) before pushing. GitHub Actions is configured to check the backend and frontend on Windows.

See [security](SECURITY.md) and [licensing and provenance](THIRD_PARTY_NOTICES.md). Project-authored materials are offered under [MIT](LICENSE) to the extent of the contributors' rights. Dependencies and linked editions retain their own terms.

[Changelog](CHANGELOG.md)

### Web search context

When Web search is enabled, Wisdom AI sends up to four 800-character excerpts, two local references and up to eight recent messages (12,000 characters total). For Ollama, the web-request context window defaults to 32,768 tokens. Set OLLAMA_WEB_CONTEXT_TOKENS in .env to 8,192–131,072 and restart Wisdom AI to change it. The output budget for these calls is at most half the context window. Larger windows use more memory. Actual limits depend on the model and Ollama; very long questions can still exceed the window.

<!-- wisdom-ai-knowledge-2026-12:start -->
### Updated reference library

- **150 bilingual reference records** across 19 domains: classical philosophy, ethics, psychology, education, and practical work/life perspectives.
- Source synopsis, definition, interpretation, application, limitations and provenance are distinguished.
- Source review: 137 named passages checked, 12 abstracts checked, 1 other source or bibliographic review stages. Publication rights, specialist review and live LLM answer validation remain separate tasks.
- The application continues to load the single `knowledge/records.json` file. The runtime retrieval algorithm is unchanged.
<!-- wisdom-ai-knowledge-2026-12:end -->
