# Learned Model Adapter

Use this adapter when the primary contribution is a learned predictive, generative, representation, policy, or decision model. Use it secondarily only when another artifact includes a materially new learned method.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 核心直觉
- 相比已有方法改了什么
- 模型与信息流
- 训练目标与阶段
- 实际推理流程
- 关键目标或公式

## Explain

- Name the actual inputs, outputs, conditioning signals, and prediction target.
- Compare the closest baseline's information path with the new path. Identify exactly which module, condition, loss, or representation changed.
- Trace data from raw observations through innovative modules to the output. Mention standard backbones only to establish their role.
- Identify each supervision source and training stage, including which parameters are updated, frozen, pretrained, or shared.
- Separate training-only signals from deployment inputs. Explain how privileged state, future frames, critics, teachers, or human interventions are removed, predicted, fixed, or bypassed at inference.
- State whether generation is autoregressive, iterative, chunked, closed-loop, or one-shot when it changes behavior or latency.
- Explain no more than three objectives or equations necessary to understand the innovation.

## Evidence priorities

Prioritize matched baselines, component ablations, data-scale effects, generalization, robustness, and real deployment. Report latency, memory, control frequency, or sampling cost when the inference path changes. Do not treat better training loss, visual quality, or value prediction as automatic proof of downstream improvement.

## Avoid

- Do not expand generic Transformer, MLP, VAE, diffusion, flow matching, GRU, or optimizer details unless modified.
- Do not call every auxiliary model a world model, policy, or planner; use its functional contract.
- Do not merge teacher or critic inputs with actor inputs, or training rollouts with inference-time operation.
