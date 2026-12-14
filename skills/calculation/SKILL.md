---
name: calculation
description: Use when the user asks to add two numbers or verify their sum.
---

# Calculation

1. Identify the two operands. Ask for clarification if either is missing.
2. Call `calculate_sum` with both operands as numbers.
3. Use the tool result, not an independently guessed value.
4. Return the result in the user's language, prefixed with `CALC:`.

Never claim that a tool ran when it did not.
