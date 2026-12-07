---
title: Benchmark
description: Benchmark scores as bars, with your model highlighted.
sidebar:
  order: 8
---

`:::bench[Title]` draws a bar for every `Label: score` line. Bars scale to `max`, or to the best
score when there is no `max`. `highlight` marks one line.

```md
:::bench[Made-up eval, accuracy]{max="100" highlight="Acme Large 2"}
Acme Large 2: 88.4%
Acme Small 2: 79.1%
Baseline: 61.0%
:::
```

:::bench[Made-up eval, accuracy]{max="100" highlight="Acme Large 2"}
Acme Large 2: 88.4%
Acme Small 2: 79.1%
Baseline: 61.0%
:::

The score is a number with an optional unit, such as `%` or `ms`. Bars are plain CSS, with no
JavaScript and no chart library.
