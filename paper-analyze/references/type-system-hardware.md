# System and Hardware Adapter

Use this adapter when the primary contribution is an integrated robot or software system, hardware platform, teleoperation stack, runtime, or deployment architecture.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 系统目标与核心取舍
- 相比已有系统改了什么
- 组件、接口与数据流
- 时序与控制链
- 部署资源与运行边界
- 故障模式与安全机制

## Explain

- Identify physical components, sensors, compute processes, learned modules, controllers, communication channels, and actuator interfaces.
- Trace the complete sensing, command, and feedback loop from operator or environment input to physical action and returned feedback.
- State interface contracts: coordinate frames, messages, representations, command types, and ownership between modules.
- Explain synchronization, control frequencies, latency, buffering, freshness checks, and asynchronous boundaries when they affect operation.
- Distinguish onboard and offboard compute, simulation-only services, training infrastructure, and deployment-time dependencies.
- Explain why the integration is more than a bag of known components.
- Describe fallbacks, recovery, safety checks, resource limits, and situations outside the demonstrated envelope.

## Evidence priorities

Prioritize end-to-end task success, component ablations, latency and frequency, long-duration behavior, hardware diversity, operator burden, failure cases, and downstream data quality. Treat videos as qualitative evidence unless the paper reports repeated trials.

## Avoid

- Do not lose the cross-component contract while teaching a standard subsystem.
- Do not hide timing, compute, calibration, or human-in-the-loop requirements.
- Do not infer robustness or safety certification from a small set of successful demonstrations.
