# Theory and Formal Result Adapter

Use this adapter when the primary contribution is a theorem, formal framework, guarantee, bound, characterization, impossibility result, or proof technique.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 核心问题与主要结论
- 研究对象、定义与关键假设
- 定理的直觉含义
- 证明思路与依赖关系
- 相比已有理论的变化
- 理论影响、反例与边界

## Explain

- Define the studied object and only the notation needed for the main result.
- Put assumptions next to the conclusion they enable; distinguish technical assumptions from physical or modeling assumptions.
- State the main theorem in plain language before a formal expression. Explain what becomes possible, impossible, bounded, invariant, stable, safe, or identifiable.
- Summarize the proof as a dependency chain of definitions, lemmas, constructions, and contradiction or induction. Do not reproduce line-by-line algebra.
- Compare assumptions and conclusions with the closest prior theorem.
- Explain tightness, counterexamples, edge cases, and whether the result is sufficient, necessary, asymptotic, local, or global.
- Treat simulations and applications as illustrations, not as proof.

## Evidence priorities

Prioritize logical completeness, assumption transparency, proof dependencies, tightness, and boundary-revealing examples. If the paper also gives an executable controller, use the algorithm/control adapter secondarily.

## Avoid

- Do not replace theorem intuition with a notation dump.
- Do not turn empirical demonstrations into stronger guarantees than the assumptions provide.
- Do not call a sufficient condition necessary or a local result global.
