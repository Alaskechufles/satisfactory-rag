# Decisiones de arquitectura (ADR)

Un ADR (Architecture Decision Record) es una nota corta que registra una decisión importante: el problema, lo que se decidió, lo que se descartó y lo que implica. Sirve para justificar la decisión o para revertirla con conocimiento de causa.

## Reglas

- **Uno por decisión**, numerado en orden: `NNN-titulo-corto.md`.
- **Un ADR aceptado no se edita.** Si la decisión cambia, se escribe un ADR nuevo que la sustituye y se cambia el estado del antiguo a "Sustituido por ADR-NNN". Así se conserva por qué se pensó lo que se pensó.
- **Se escribe cuando se decide**, no al final. Una decisión que cambia datos, plantillas, embeddings, prompts o retrieval se mide además con `eval/run_eval.py`.

## Plantilla

```markdown
# ADR-NNN: Título en forma de decisión

- **Estado:** Propuesto | Aceptado | Sustituido por ADR-NNN
- **Fecha:** AAAA-MM-DD

## Contexto
Qué problema hay y qué restricciones lo condicionan.

## Decisión
Qué se hace, en frases concretas.

## Alternativas consideradas
Cada opción descartada y por qué.

## Consecuencias
Qué se gana, qué se paga y qué queda pendiente.
```

## Índice

| ADR | Decisión | Estado |
| --- | --- | --- |
| [001](001-arquitectura-hibrida.md) | Arquitectura híbrida: RAG más herramientas deterministas | Aceptado |
| [002](002-stack-y-llm-provider.md) | Stack e interfaz `LLMProvider` con un solo proveedor compatible con OpenAI | Aceptado |
| [003](003-convencion-de-ids.md) | Convención de IDs de entidad para documentos y dataset | Aceptado |
