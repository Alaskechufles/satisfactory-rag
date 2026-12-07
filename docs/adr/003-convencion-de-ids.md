# ADR-003: Convención de IDs de entidad para documentos y dataset

- **Estado:** Aceptado
- **Fecha:** 2026-12-07

## Contexto

- El dataset de evaluación ([eval/dataset.jsonl](../../eval/dataset.jsonl), congelado con la huella `a1893d4fa17f`) referencia entidades por su ID de clase de Docs.json.
- recall@k compara esos IDs con los que devuelve el retriever. Si E1 genera los documentos con otros IDs, el recall será 0 aunque el retrieval encuentre el documento correcto.
- En Docs.json hay 280 nombres visibles compartidos por varias clases: "Rotor" es a la vez un ítem y una receta. Un edificio tiene a la vez una clase `Desc_`, una `Recipe_` y una `Build_`.

## Decisión

**Cada documento indexado usa el ID de una clase de Docs.json según su tipo, y el retriever devuelve esos IDs.**

| Documento | Prefijo | Ejemplo |
| --- | --- | --- |
| Ítem | `Desc_` | `Desc_Rotor_C` |
| Receta, estándar o alternativa | `Recipe_` | `Recipe_Rotor_C` |
| Edificio | `Build_` | `Build_AssemblerMk1_C` |
| Hito o mejora del HUB | `Schematic_` | `Schematic_2-1_C` |

**En el dataset:**

- `expected_entities` contiene el mínimo de documentos sin los que la pregunta no se puede responder. "¿Qué necesito para un Rotor?" espera solo `Recipe_Rotor_C`.
- En `expected_numbers`, cada número apunta a una entidad:
  - Máquinas: la receta que ejecutan (`Recipe_`).
  - Total de máquinas: el edificio (`Build_`).
  - Tasas por minuto y cantidades: el ítem (`Desc_`).
  - Segundos: la receta.

**El documento de un edificio incluye su coste de construcción,** aunque en Docs.json esté en su clase `Recipe_`. Lo necesita, por ejemplo, la pregunta Q031.

**Cómo se valida:** el esquema comprueba el formato y un test local comprueba que cada ID existe en el juego. En el CI ese test se salta, porque no tiene los datos.

## Alternativas consideradas

- **IDs propios legibles**, como `rotor` o `rotor-receta`. Son más claros, pero exigen una tabla de traducción que puede desincronizarse del juego en cada versión.
- **Nombres visibles.** Son ambiguos, porque hay 280 compartidos, y cambian según el idioma.
- **Un documento por nombre que junte ítem y recetas.** Habría menos documentos, pero mezclaría la receta estándar con las alternativas, justo lo que [ADR-001](001-arquitectura-hibrida.md) quiere evitar.

## Consecuencias

- **Se gana:** dataset y retriever se comparan directamente, sin traducciones.
- **E1 (F1.3) debe generar exactamente estos IDs.** Un test de E1 comprobará que cada entidad del dataset tiene su documento.
- **Las guías de la wiki (F1.4) no tienen ID de clase.** Necesitarán su propio formato y un ADR nuevo, porque el esquema actual exige el sufijo `_C`.
- **Cambiar esta convención obliga a cambiar el dataset congelado:** hará falta un ADR que sustituya a este y las métricas anteriores dejarán de ser comparables.
