# Paper taxonomy and decision rules

Use this reference for agent review and for changes to classifier profiles. The live directory tree remains the source of valid leaf paths; this document defines how to choose among those leaves.

## Decision order

Classify the paper's primary contribution, not every component it contains.

1. Identify contribution type first: survey/position paper, dataset/data infrastructure, benchmark, framework/tooling, algorithm/model, or integrated system.
2. Choose the major research branch from the problem the paper solves and the artifact it evaluates.
3. Choose the leaf from the primary prediction target, training objective, control interface, or system role.
4. Treat architectures, pretrained backbones, cited baselines, data sources, and deployment settings as secondary evidence unless the paper's main claims and experiments center on them.
5. If two leaves remain plausible across major branches, preserve `ambiguous` and request agent/manual review instead of forcing a confident result.

A title-level contribution statement normally outweighs a component mentioned only in the abstract. Terms such as `world`, `action`, `video`, `robot`, `future`, `humanoid`, or `foundation model` are never sufficient on their own.

## World Action Model gate

Place a method under `Robotics/世界模型-WAM/...` only when all applicable evidence is present:

- It explicitly learns or uses a predictive representation of a future environment or embodied state.
- That predicted future participates directly in action generation, action scoring, policy learning, validation, or controlled data generation.
- The selected leaf matches the predictive substrate that carries the paper's main contribution.

Use the leaves as follows:

- `像素-视频空间-World-Action Generation`: generated frames, video, rendered futures, or pixel-space rollouts are the central predictive interface. Mentioning a video backbone or forecasting an execution-time feature is insufficient.
- `潜空间-结构化-WAM`: the central future target is a learned latent, structured state, feature field, geometry, or another non-rendered predictive representation.
- `动作预测-Action-Centered WAM`: action-conditioned prediction or action decoding is the main contribution. The empty legacy `Action-Centered WAM` duplicate was consolidated into this bilingual canonical leaf during the 2026-08 audit.
- `WAM as Simulator`: the learned model primarily supplies interactive/counterfactual rollouts for simulation, policy evaluation, or synthetic experience.
- `综述-观点-Surveys`: surveys, taxonomies, reviews, and position papers about WAMs; these are not method leaves even when they discuss video generation extensively.

Common exclusions:

- VLA memory over past observations -> `视觉语言动作-VLA/记忆-上下文-Memory-Context`.
- Asynchronous action-chunk execution or latency correction -> `视觉语言动作-VLA/连续-扩散-流匹配` when continuous chunking is central.
- A VLA trained or refined with world-model-based RL -> `视觉语言动作-VLA/VLA-RL-强化后训练` when policy improvement is the primary contribution.
- A multi-stream system containing one predictive/video component -> classify by the overall composition if that is the main claim.
- Video generation used mainly to create humanoid motion references may remain motion generation when the paper evaluates generated behavior and tracking rather than the predictive model itself.

## VLA leaves added by the 2026-08 audit

- `通用基础模型-Generalist-Foundation`: a base VLA/foundation model whose main contribution is cross-task, cross-environment, or cross-embodiment generality, steerability, open-world generalization, or scalable foundation-model training. Do not place a paper here merely because it calls itself a foundation model.
- `记忆-上下文-Memory-Context`: long/short-term memory, context scaling, recurrent deployment state, test-time fast weights, or explicit use of long visuomotor histories.
- `框架-工具-Frameworks`: reusable codebases, modular training/evaluation stacks, developer frameworks, and interoperability/reproducibility infrastructure.
- `分层-多系统`: hierarchical or parallel composition of multiple planners, policies, or behavior streams. A sensory modality used by one stream does not override the composition contribution.
- `人类示教-zero-one-shot`: transfer from human demonstrations or single/few demonstrations without task-specific retraining. Generic open-world generalization belongs in the generalist leaf.
- `InTheWild数据采集-UMI-EgoCentric`: methods for collecting, synthesizing, converting, or exploiting in-the-wild/egocentric data for robot learning. If the released corpus and benchmark are the main artifact, prefer `Robotics/数据集-Datasets`.

## Cross-cutting leaves

- `Robotics/数据集-Datasets`: the primary artifact is a dataset, corpus, annotations, data pipeline, or dataset benchmark.
- `测试基准-`: the primary artifact is a method-agnostic evaluation protocol, benchmark suite, challenge, or standardized metric set.
- `Robotics/遥操作-Teleoperation/全身-灵巧手-Humanoid`: integrated humanoid teleoperation, operator interfaces, full-body/hand/head mapping, and demonstration collection. Motion tracking and retargeting inside the system are components unless they are the paper's principal evaluated method.

## Archive consistency

The main note's `domain` must equal the physical leaf category containing its paper folder. Reclassification moves the whole paper folder, updates the note's classification metadata, and repairs vault-relative links. Preserve duplicate archives unless deletion is explicitly authorized; place duplicates in the correct physical leaf with a distinct folder suffix and record `duplicate_of`.
