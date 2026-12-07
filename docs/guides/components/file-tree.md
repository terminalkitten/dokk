---
title: File tree
description: A folder structure drawn from a bulleted list.
sidebar:
  order: 6
---

Write a bulleted list inside `:::filetree`. A nested list or a trailing `/` makes a folder.
`**bold**` highlights an entry. Text after the name is a comment, and `…` is a placeholder. Use
backticks for names with spaces or underscores.

```md
:::filetree
- dokk.toml
- **docs**
  - index.md the home page
  - guides/
  - …
- `my file.txt`
:::
```

:::filetree
- dokk.toml
- **docs**
  - index.md the home page
  - guides/
  - …
- `my file.txt`
:::
