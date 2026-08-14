# Informe de arquitectura

Fixture de `ingest-markdown-json-and-decompression-bound`. Existe para que
`test_markdown_syntax_survives_verbatim` tenga **sintaxis markdown real** que
verificar: la versión anterior de ese test reusaba `sample_utf8.txt`, que no
contiene ni un `#`, así que su aserción no probaba nada sobre markdown.

## Decisión

El parser de `text/markdown` es el **mismo** `TXTParser` que `text/plain`: no se
stripea el formato. Los marcadores de abajo tienen que sobrevivir *verbatim*.

- Ítem de lista con `código inline`
- Segundo ítem con [un link](https://example.test/ruta)

1. Lista ordenada
2. Segundo elemento

> Cita en bloque, que también es sintaxis.

```python
def bloque_de_codigo() -> str:
    return "las code fences no se tocan"
```

| Columna | Otra |
| --- | --- |
| celda | celda |

Texto con **negrita**, *itálica* y `backticks`, más acentuación UTF-8:
áéíóú ñ ¿¡ — y un emoji: 🧱
