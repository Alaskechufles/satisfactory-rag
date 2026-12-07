# ADR-001: Arquitectura híbrida: RAG más herramientas deterministas

- **Estado:** Aceptado
- **Fecha:** 2026-12-07

## Contexto

El asistente responde cuatro tipos de pregunta ([docs/scope.md](../scope.md)): conceptuales, de consulta exacta, cuantitativas y de guía. Cada uno exige algo distinto:

- **Conceptuales y de guía:** piden explicar con lenguaje natural. Es lo que RAG hace bien.
- **Consultas exactas:** piden un dato concreto. Con RAG, el retriever puede traer la receta alternativa en vez de la estándar, o el documento equivocado.
- **Cuantitativas:** piden aritmética. Para saber cuántas máquinas hacen falta hay que convertir tiempos en tasas por minuto, dividir, redondear hacia arriba y, en cadenas, recorrer un grafo de dependencias. Un modelo local de 7–9B parámetros falla esto a menudo y con total confianza. El objetivo es 100% de exactitud.

Los datos del juego (Docs.json) ya son estructurados: cada receta tiene cantidades y duración. El presupuesto es de 0 a 10 USD al mes.

## Decisión

1. **Un modelo de dominio** construido desde Docs.json (JSON o SQLite) es la única fuente de verdad.
2. De él salen dos caminos:
   - **RAG:** plantillas generan un documento de texto por entidad, que se indexa en Pinecone para explicar.
   - **Herramientas deterministas:** `get_recipe` para datos exactos y `production_calculator` para cálculos, escritas en Python y probadas con pytest.
3. **Un router** decide por pregunta qué camino usar, o ambos.
4. **El LLM nunca hace aritmética:** la hace Python y el LLM la explica.

## Alternativas consideradas

- **RAG puro.** Es lo más simple, pero no garantiza números correctos y puede mezclar recetas estándar y alternativas. Incumpliría el objetivo del 100% en cuantitativas.
- **Que el LLM calcule razonando paso a paso.** Tiene menos piezas, pero sigue siendo probabilístico: no garantiza el resultado ni se puede probar con un test.
- **Solo herramientas o consultas estructuradas** (intenciones fijas o text-to-SQL). Es exacto, pero no cubre preguntas conceptuales ni de guía y se rompe con lenguaje informal ("varillas", "mod frames").
- **Fine-tuning de un modelo con los datos del juego.** No cabe en el presupuesto, se queda obsoleto con cada versión del juego y tampoco resuelve la aritmética.

## Consecuencias

- **Se gana:** los números son correctos por construcción y se prueban con tests. El texto indexado y los cálculos no pueden contradecirse, porque salen del mismo modelo de dominio.
- **Se paga:** hay más piezas, un router (F4.4) y dos herramientas (F4.3). Si el router se equivoca, la pregunta va por el camino incorrecto; el dataset lo detecta porque mide cada tipo por separado.
- **El modelo de dominio es crítico:** un error en él se propaga a los dos caminos. E1 debe validarlo contra el juego (F1.5).
- **Las herramientas dependen del tool calling del LLM.** Ver [ADR-002](002-stack-y-llm-provider.md).
