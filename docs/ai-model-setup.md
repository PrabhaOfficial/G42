# AI Model Setup

One connector talks to any service that offers the OpenAI chat-completions API. Switching between local Ollama, OpenAI, Azure OpenAI and Google Gemini only changes settings; workflow code never names a vendor. The connector uses only the Python standard library.

**Status:** settings, connector and connection check are done. M2 document extraction calls the
connector from an application service and requires an active profile; LangGraph orchestration
begins in M3.

## Set up

1. Copy `config\ai.example.toml` to `config\ai.toml` (git-ignored) and edit the profile you will use.
2. Choose it with `active = "<profile>"`, or set `$env:CLAIMS_AI_PROFILE = "<profile>"` for one terminal.
3. For a cloud profile, put the key in the environment variable that the profile names. Never write keys in the TOML file.
4. Check the settings, then the connection:

```powershell
python -m claims ai-config                       # Selected profile; shows only whether the key is set
python -m claims ai-check                        # Tiny JSON request; no case data is sent
python -m claims ai-check --image page.png       # Also confirms the model can read images
python -m claims ai-check --profile gemini       # Try another profile without editing the file
```

`$env:CLAIMS_AI_CONFIG` can point to a settings file stored elsewhere.

## Profiles in the template

| Profile | `base_url` | `auth` | Key variable | Notes |
|---|---|---|---|---|
| `ollama` (active) | `http://localhost:11434/v1` | `none` | — | Pull a model that can read images, e.g. `ollama pull qwen2.5vl:7b` |
| `openai` | `https://api.openai.com/v1` | `bearer` | `OPENAI_API_KEY` | Paid API key |
| `azure` | `https://YOUR-RESOURCE.openai.azure.com/openai/v1` | `api-key` | `AZURE_OPENAI_API_KEY` | `model` is the deployment name; replace both placeholders |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai` | `bearer` | `GEMINI_API_KEY` | Free tier available |

Optional per profile: `timeout_seconds` (default 120), `temperature`, `max_tokens` and `structured_output`. `temperature` and `max_tokens` are sent only when set, because some newer models reject them.

`structured_output` controls how the JSON reply is requested:

- `json_schema` (default): the service enforces the schema.
- `json_object`: the service returns JSON, and the schema is placed in the instructions.
- `off`: the schema goes only in the instructions. Use this for servers that reject `response_format`.

## Ollama on another machine

On the Ollama machine:

1. Set `OLLAMA_HOST=0.0.0.0` and restart Ollama.
2. Allow TCP port 11434 through its firewall.

On this machine:

- Set the profile's `base_url` to `http://<host-or-ip>:11434/v1`.
- If a corporate proxy is configured, add the host to `NO_PROXY`.

Use this only on a trusted network: Ollama has no authentication of its own.

## Safety rules built into the connector

- Settings are validated strictly. Unknown keys and leftover `YOUR-` placeholders are rejected.
- An API key is sent only over `https`, or `http` to localhost.
- `api_key_env` must be a variable name. A pasted key is refused.
- Redirects are refused, so a key is never forwarded to another host.
- `ai-config` and error messages never print the key.
- A reply that is cut off, empty or not valid JSON is an error. It is never silently accepted.

## Code layout

- `application\ports.py`: `LanguageModel` interface, plus `ModelRequest`, `ModelReply` and `LanguageModelError`.
- `application\model_check.py`: the connection-check use case.
- `infrastructure\ai\settings.py`: TOML profiles, environment-variable keys and validation.
- `infrastructure\ai\openai_compatible.py`: the HTTP client.
- `infrastructure\ai\images.py`: PNG/JPEG/WebP input, up to 10 MB.
- `infrastructure\ai\__init__.py`: `build_language_model()` factory.
