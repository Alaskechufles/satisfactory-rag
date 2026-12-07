# ADR-002: Stack e interfaz `LLMProvider` con un solo proveedor compatible con OpenAI

- **Estado:** Aceptado
- **Fecha:** 2026-12-07

## Contexto

- **Presupuesto:** de 0 a 10 USD al mes. Producción es una demo pública de bajo tráfico: decenas de usuarios al día.
- **Desarrollo:** un Mac con Apple M5 Pro y 24 GB de memoria, con LM Studio instalado. Ollama no está instalado.
- **LM Studio** sirve una API compatible con OpenAI en `http://localhost:1234/v1`: chat, tool calling, streaming, salida estructurada y embeddings. No pide autenticación por defecto, y desde la versión 0.4.0 puede exigir un token.
- **El plan original** preveía Ollama en desarrollo y una API en producción, con dos implementaciones. El 2026-11-30 se decidió usar LM Studio en desarrollo.
- **Alojar un LLM 24/7** necesita varios GB de RAM y, para respuestas fluidas, GPU. No cabe en el presupuesto.

## Decisión

**LLM**

- Una interfaz `LLMProvider` con **una sola implementación compatible con OpenAI**, configurada por variables de entorno: URL base, modelo y clave.
- **Desarrollo:** LM Studio local, sin autenticación y con una clave de relleno, porque el cliente exige una no vacía. Si el servidor se expone a la red, se activa la autenticación y el token va en la misma variable.
- **Producción:** una API con plan gratuito y compatible con OpenAI. El candidato es Groq.
- **Tests:** un proveedor falso; el CI nunca llama a un LLM.
- **El modelo concreto se elige en S6 (F4.1)** comparándolo con el dataset de evaluación. El primer candidato local es Qwen 3.5 9B.

**Resto del stack**

- **Embeddings:** un modelo multilingüe de HuggingFace ejecutado en Python, sin pasar por LM Studio. Se elige en S3 entre `multilingual-e5` y `bge-m3` por recall@5.
- **Base vectorial:** Pinecone, plan gratuito (Starter), con búsqueda híbrida.
- **Backend:** FastAPI, con streaming por SSE.
- **Herramientas:** Python 3.13 con uv, ruff, mypy strict y pytest.

## Alternativas consideradas

- **Ollama con su API nativa, como implementación aparte.** Duplicaría código sin ganar nada: Ollama también sirve una API compatible con OpenAI, así que, si se usa algún día, entra por la misma implementación.
- **El SDK de un proveedor concreto, sin interfaz.** Es más rápido al principio, pero cambiar de proveedor obligaría a reescribir el código que lo llama.
- **Alojar el LLM en producción** con Ollama o LM Studio en un servidor. No cabe en el presupuesto.
- **Embeddings servidos por LM Studio.** El modelo instalado, `nomic-embed-text-v1.5`, está orientado al inglés. Además, el índice y el CI dependerían de una aplicación abierta.

## Consecuencias

- **Se gana:** cambiar de proveedor, de LM Studio a la API o al revés, es cambiar variables de entorno.
- **Las métricas de desarrollo y de producción no son intercambiables,** porque los modelos son distintos. El log de evaluación tendrá que registrar qué modelo se usó.
- **Los modelos pequeños a veces devuelven la llamada a una herramienta como texto.** El código tiene que detectarlo y recuperarse.
- **Pendiente para F4.1:** añadir `LLM_BASE_URL` y `LLM_MODEL` a `.env.example`, donde `LLM_PROVIDER=ollama` queda obsoleto.
- **El plan gratuito de Pinecone pausa los índices tras 3 semanas sin actividad.** En semanas sin avance hará falta una consulta periódica.
