# Perfil replicado: Qwen2.5-Coder-7B-Instruct dentro de JARVIS-H

El usuario adjuntó los archivos de configuración de **Qwen/Qwen2.5-Coder-7B-Instruct**
(Alibaba, Apache-2.0) y pidió replicar sus habilidades/procesamiento/inteligencia
en JARVIS-H, guiándose por ese modelo. Esto es lo que se extrajo y cómo quedó
integrado **sin tocar la base**.

## Qué venía adjunto (y qué no)

| Adjunto | Qué es |
|---|---|
| `config.json` | Arquitectura Qwen2 (7,61B params, 28 capas, hidden 3584, GQA 28/4, vocab 152064, contexto 32768, RoPE θ=1e6, bf16) |
| `generation_config.json` | Muestreo por defecto: temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.1 |
| `tokenizer_config.json` | ChatML (`<\|im_start\|>`/`<\|im_end\|>`), plantilla con herramientas, `model_max_length` 32768 |
| `README.md` | Tarjeta del modelo: código (generación/razonamiento/corrección), agentes de código, matemáticas, contexto largo 131072 con YaRN |
| `model.safetensors.index.json` | Índice de pesos: 15.231.233.024 bytes en 4 shards |
| `vocab.json` / `merges.txt` / `tokenizer.json` | Tokenizador BPE Qwen2 (152064 tokens) |

**No venían los pesos** (`model-0000x-of-00004.safetensors`, ~15,2 GB), y este
entorno no puede descargarlos (Hugging Face no está entre los hosts permitidos).
Por eso la réplica es de **configuración, formato y comportamiento** — el ADN del
modelo — no de sus neuronas. La inteligencia real se activa enchufando el modelo
como proveedor (abajo).

## Qué se copió a JARVIS-H

| Pieza | Dónde | Detalle |
|---|---|---|
| ADN del modelo | `config/model_profile.json` | Valores verbatim de sus configs + procedencia. Editable y recargable (`JARVIS_MODEL_PROFILE`). |
| Perfil en código | `core/brain/model_profile.py` | Carga/fusión con el builtin, `generation_params()` por dominio, `estimate_tokens()`, `profile_brief()`, `render_chatml()` |
| Muestreo copiado | `generation_params` | Base: temp 0.7 / top_p 0.8 / top_k 20 / rep 1.1 (su `generation_config.json`). Ajuste por dominio: código temp 0.3 rep 1.05; razonamiento 0.35; investigación 0.5; chat = base |
| Cableado real | `agent.py` + `llm_manager.py` | `cognitive_data["model_profile"]` en cada turno; **`top_p` se reenvía al proveedor** en chat/chat_stream (solo si el agente lo pasa; la temperatura sigue mandando desde `task_temperatures` de config). `top_k`/`repetition_penalty` van en el `options` nativo de Ollama (ver abajo) |
| Formato ChatML | `render_chatml()` | Reimplementación fiel de su plantilla Jinja: system único primero, bloque `<tools>` si hay herramientas, respuestas `<tool_call>` JSON, resultados `<tool_response>` agrupados por turno de usuario, prompt de generación `<\|im_start\|>assistant` |
| Fortalezas como directivas | `profile_brief()` en el brief | Modo agente de código (generar→razonar casos límite→corregir→declarar lo no probado) y contexto largo por secciones con citas |
| Tokens/contexto | `prompt_craft` | `estimated_tokens` por mensaje; ≥2000 tokens añade directiva de contexto extenso (su espíritu 32k→131k YaRN, sin cambiar los presupuestos actuales) |
| Cerebro técnico | `config/config.yaml` | `models.technical: qwen2.5-coder:7b` (antes codellama:7b) |

## Cómo correr el modelo REAL en tu PC (los pesos)

JARVIS-H habla con Ollama por su API compatible (`http://127.0.0.1:11434/v1`).
En tu computadora:

```bash
ollama pull qwen2.5-coder:7b
```

y JARVIS-H ya lo usará para tareas técnicas/código (`models.technical`).
Si prefieres importar los GGUF descargados desde Hugging Face, un `Modelfile`
con **los parámetros copiados de tu `generation_config.json`**:

```text
FROM ./qwen2.5-coder-7b-instruct-q4_k_m.gguf

PARAMETER temperature 0.7
PARAMETER top_p 0.8
PARAMETER top_k 20
PARAMETER repeat_penalty 1.1
PARAMETER num_ctx 32768

SYSTEM """
Eres JARVIS-H, un asistente personal de IA. Responde en el idioma del usuario.
"""
```

```bash
ollama create jarvis-qwen-coder -f Modelfile
# luego en config/config.yaml:  technical: jarvis-qwen-coder
```

Notas del propio modelo (de su README): contexto nativo 32768; para llegar a
131072 se habilita YaRN (`rope_scaling.factor 4.0`) — solo cuando proceses
textos largos, porque en algunos motores afecta al rendimiento corto.

## Límites honestos

- Sin los pesos, JARVIS-H **no contiene** la inteligencia de Qwen: contiene su
  configuración, su formato de chat/herramientas y directivas derivadas de sus
  fortalezas documentadas. La calidad real llega al conectar el modelo (arriba).
- `top_k` y `repetition_penalty` no viajan por la API compatible-OpenAI que usa
  JARVIS-H; viven en `options` de Ollama/Modelfile. `temperature` sigue
  gobernada por `task_temperatures` (config del usuario manda sobre el perfil).
- El estimador de tokens es la heurística ÷4 ya usada por el manager, no el
  tokenizador BPE real (los 7 MB de `tokenizer.json` no se copiaron al repo).

## Tests

`tests/test_112_model_profile.py` (7 tests): valores copiados exactos en
`config/model_profile.json`, override por entorno, parámetros por dominio,
tokens/directiva de contexto largo, render ChatML (system por defecto,
herramientas, `<tool_call>`, agrupación `<tool_response>`), integración en el
stream (`model_profile` + `top_p` reenviado) y reenvío condicional en el manager.
Suite total: **502 passed** + frontend `.cjs` en verde.
