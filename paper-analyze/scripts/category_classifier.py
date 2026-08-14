#!/usr/bin/env python3
from __future__ import annotations

"""Explainable, conservative classification for the paper archive taxonomy."""

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ClassificationCandidate:
    category: str
    score: int
    branch_score: int
    leaf_score: int
    eligible: bool
    hits: list[str]
    missing: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClassificationDecision:
    recommended_category: str
    status: str
    score: int
    margin: int
    rationale: str
    candidates: list[ClassificationCandidate]

    def to_dict(self) -> dict[str, Any]:
        return {
            "recommended_category": self.recommended_category,
            "status": self.status,
            "score": self.score,
            "margin": self.margin,
            "rationale": self.rationale,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


GENERIC_TERMS = {
    "robotics", "robot", "robots", "embodied", "manipulation", "world",
    "action", "actions", "generation", "model", "models", "video", "learning",
    "real", "real world", "paper", "method", "system", "framework",
}


# Profiles attach semantic phrases to taxonomy labels. A matching branch and a
# matching leaf are both required, so shared words from ancestors cannot make a
# leaf win by accumulation.
BRANCH_PROFILES: list[tuple[str, list[str]]] = [
    ("世界模型-wam", [
        "world model", "world-model", "world models", "world foundation model",
        "world foundation models", "world action model", "world action models",
        "world-action model", "world-action models", "world action modeling",
        "wam", "unified world model",
    ]),
    ("视觉语言动作-vla", [
        "vision-language-action", "vision language action", "vision-language action",
        "vla", "general robot control", "generalist robot", "robot foundation model",
    ]),
    ("强化学习-rl", [
        "reinforcement learning", "online rl", "offline rl", "policy optimization",
        "actor critic", "ppo", "sac", "reward learning",
    ]),
    ("行走-locomotion", [
        "locomotion", "humanoid motion", "motion tracking", "humanoid tracking",
        "motion generation", "motion retargeting", "whole-body tracking",
        "whole body tracking",
    ]),
    ("重定向-retargeting", ["retargeting", "motion retargeting"]),
    ("遥操作-teleoperation", [
        "teleoperation", "teleop", "remote operation", "vr control",
    ]),
]


LEAF_PROFILES: list[tuple[str, list[str]]] = [
    ("综述-观点-surveys", [
        "survey", "taxonomy", "systematic review", "literature review",
        "position paper", "perspective", "world action models the next frontier",
    ]),
    ("像素-视频空间-world-action generation", [
        "pixel-space world model", "pixel space world model", "video world model",
        "video generation", "world video", "future frame prediction",
        "future visual prediction", "visual forecasting", "video tokenizer", "video tokenizers",
        "rendered future", "rendered futures", "future imagination",
    ]),
    ("潜空间-结构化-wam", [
        "latent dynamics", "latent world model", "structured latent", "dino latent",
        "latent space", "structured world model",
    ]),
    ("action-centered wam", [
        "action-centered world model", "action centered world model",
        "action-conditioned world model", "action conditioned world model",
        "action prediction", "predict actions",
    ]),
    ("wam as simulator", [
        "world model simulator", "world model as simulator", "simulation environment",
        "synthetic rollout", "counterfactual rollout", "policy evaluation",
    ]),
    ("连续-扩散-流匹配", [
        "flow matching", "flow model", "flow policy", "diffusion policy", "action chunking",
        "continuous action", "action expert", "real-time chunking", "realtime chunking",
    ]),
    ("通用基础模型-generalist-foundation", [
        "generalist robotic foundation model", "generalist robot foundation model",
        "generalist humanoid", "open foundation model", "open-world generalization",
        "open world generalization", "robot foundation model",
    ]),
    ("记忆-上下文-memory-context", [
        "embodied memory", "long-term memory", "long term memory",
        "short-term memory", "short term memory", "context scaling",
        "long-context", "long context", "test-time training", "fast weights",
    ]),
    ("框架-工具-frameworks", [
        "codebase", "unified codebase", "research framework", "software framework",
        "developer framework", "toolkit", "reproducibility framework",
    ]),
    ("vla-rl-强化后训练", [
        "reinforcement learning", "online rl", "offline rl", "policy improvement",
        "learns from experience", "post-training", "post training", "human correction",
        "advantage conditioned", "advantage-conditioned",
    ]),
    ("inthewild数据采集-umi-egocentric", [
        "egocentric", "in-the-wild", "in the wild", "umi", "human video",
        "video-to-robot", "video to robot", "robot data synthesis",
    ]),
    ("人类示教-zero-one-shot", [
        "zero-shot", "zero shot", "one-shot", "one shot", "few-shot", "few shot",
        "human demonstration", "single human video", "human-to-robot",
    ]),
    ("全身控制-wbc", [
        "whole-body", "whole body", "whole body control", "wbc", "humanoid control",
    ]),
    ("分层-多系统", [
        "hierarchical policy", "hierarchical planning", "multi-system", "multi system",
        "high-level policy", "low-level policy", "behavior composition",
        "composable behaviors", "composing simple behaviors", "parallel behavior streams",
        "semantic predictive reactive streams", "three streams",
    ]),
    ("导航-vla-vln", [
        "vision-language navigation", "vision language navigation", "vln", "navigation",
    ]),
    ("离散-动作token", [
        "action token", "action-token", "action tokenizer", "action tokenization",
        "discrete action", "bpe",
    ]),
    ("触觉-vtla", [
        "tactile", "vision-tactile", "visuo-tactile", "contact-rich", "force feedback",
    ]),
    ("rl算法", [
        "reinforcement learning", "online rl", "offline rl", "ppo", "sac",
        "actor critic", "policy optimization",
    ]),
    ("sim2real", ["sim2real", "sim-to-real", "sim to real", "domain randomization"]),
    ("动作模仿-mimic", [
        "imitation learning", "behavior cloning", "behaviour cloning", "motion imitation",
        "mimic",
    ]),
    ("行为基础模型-bfm", [
        "behavior foundation model", "behaviour foundation model", "bfm",
        "robot foundation model",
    ]),
    ("motion tracking", [
        "motion tracking", "humanoid tracking", "whole-body tracking", "whole body tracking",
        "fall recovery",
    ]),
    ("motion generation", [
        "motion generation", "robot-native motion", "humanoid motion generation",
        "latent motion", "generative motion",
    ]),
    ("motion retargeting", [
        "motion retargeting", "retargeting", "physics-aware retargeting",
    ]),
    ("全身重定向-humanoid", [
        "whole-body retargeting", "whole body retargeting", "humanoid retargeting",
    ]),
    ("手臂-arms", ["arm retargeting", "robot arm retargeting"]),
    ("灵巧手-dexterous", [
        "dexterous hand retargeting", "hand retargeting", "dexterous retargeting",
    ]),
    ("全身-灵巧手-humanoid", [
        "full-embodiment", "full embodiment", "humanoid teleoperation",
        "whole-body teleoperation", "whole body teleoperation", "vr teleoperation",
        "dexterous hand control", "demonstration collection",
    ]),
    ("动作生成-motion generate", ["action generation", "robot motion generation"]),
    ("数据集-datasets", [
        "dataset", "benchmark dataset", "data corpus", "video corpus",
        "data infrastructure", "corpus",
    ]),
    ("测试基准", ["benchmark", "evaluation benchmark", "challenge benchmark"]),
]


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").lower()
    # Keep the ordinary adjective "real-world" from becoming the technical
    # phrase "world model" after punctuation normalization.
    value = re.sub(r"\breal[\s-]+world\b", "realworld", value)
    value = value.replace("π", " pi ")
    value = re.sub(r"\\[a-zA-Z]+", " ", value)
    value = re.sub(r"[_/—–-]+", " ", value)
    value = re.sub(r"[^\w\u3400-\u9fff+.]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def phrase_in_text(phrase: str, text: str) -> bool:
    phrase_norm = normalize_text(phrase)
    if not phrase_norm:
        return False
    return re.search(rf"(?<!\w){re.escape(phrase_norm)}(?!\w)", text) is not None


def _dedup(values: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        clean = re.sub(r"\s+", " ", str(value)).strip()
        key = normalize_text(clean)
        if clean and key and key not in seen:
            out.append(clean)
            seen.add(key)
    return out


def _profile_signals(component: str, profiles: list[tuple[str, list[str]]]) -> list[str]:
    normalized = normalize_text(component)
    signals: list[str] = []
    for needle, aliases in profiles:
        if normalize_text(needle) in normalized:
            signals.extend(aliases)
    return _dedup(signals)


def _derived_signals(component: str) -> list[str]:
    cleaned = re.sub(r"[()（）]+", " ", component or "")
    pieces = re.split(r"[/_—–:：-]+", cleaned)
    signals: list[str] = []
    for piece in pieces:
        piece = re.sub(r"\s+", " ", piece).strip()
        normalized = normalize_text(piece)
        if not normalized or normalized in GENERIC_TERMS:
            continue
        words = normalized.split()
        if len(words) > 1 or len(normalized) >= 4:
            signals.append(piece)
    return _dedup(signals)


def _config_profile(category: str, cfg: dict[str, Any]) -> dict[str, list[str]]:
    result = {"required_any": [], "positive": [], "negative": []}
    profiles = cfg.get("category_profiles") or {}
    if isinstance(profiles, dict):
        for key, raw in profiles.items():
            if str(key) != category and str(key).lower() not in category.lower():
                continue
            if isinstance(raw, dict):
                for field in result:
                    values = raw.get(field) or []
                    if isinstance(values, (list, tuple)):
                        result[field].extend(str(value) for value in values)
                    elif values:
                        result[field].append(str(values))
    aliases = cfg.get("category_aliases") or {}
    if isinstance(aliases, dict):
        for key, raw in aliases.items():
            if str(key) != category and str(key).lower() not in category.lower():
                continue
            if isinstance(raw, (list, tuple)):
                result["positive"].extend(str(value) for value in raw)
            elif raw:
                result["positive"].append(str(raw))
    return {field: _dedup(values) for field, values in result.items()}


def _score_signals(
    signals: list[str], title: str, abstract: str, prefix: str
) -> tuple[int, list[str]]:
    score = 0
    hits: list[str] = []
    for signal in _dedup(signals):
        if phrase_in_text(signal, title):
            score += 6
            hits.append(f"{prefix}:{signal}[title]")
        elif phrase_in_text(signal, abstract):
            score += 2
            hits.append(f"{prefix}:{signal}[abstract]")
    return score, hits


def major_branch(category: str) -> str:
    parts = [part for part in category.split("/") if part]
    return parts[1] if len(parts) > 2 else (parts[0] if parts else category)


def classify_categories(
    *,
    title: str,
    abstract: str,
    categories: list[str],
    cfg: dict[str, Any],
) -> ClassificationDecision:
    unknown = str(cfg.get("unknown_category") or "其他").strip() or "其他"
    classification_cfg = cfg.get("classification") or {}
    min_score = int(classification_cfg.get("min_score", 6)) if isinstance(classification_cfg, dict) else 6
    min_margin = int(classification_cfg.get("min_margin", 3)) if isinstance(classification_cfg, dict) else 3
    title_norm = normalize_text(title)
    abstract_norm = normalize_text(abstract)
    candidates: list[ClassificationCandidate] = []

    for category in categories:
        if category == unknown:
            continue
        parts = [part for part in category.split("/") if part]
        leaf = parts[-1] if parts else category
        ancestors = parts[:-1]
        branch_signals: list[str] = []
        branch_profile_found = False
        for component in ancestors:
            found = _profile_signals(component, BRANCH_PROFILES)
            if found:
                branch_profile_found = True
                branch_signals.extend(found)

        leaf_signals = _profile_signals(leaf, LEAF_PROFILES)
        leaf_profile_found = bool(leaf_signals)
        if not leaf_profile_found:
            leaf_signals.extend(_derived_signals(leaf))

        custom = _config_profile(category, cfg)
        leaf_signals.extend(custom["positive"])
        branch_score, branch_hits = _score_signals(branch_signals, title_norm, abstract_norm, "branch")
        leaf_score, leaf_hits = _score_signals(leaf_signals, title_norm, abstract_norm, "leaf")
        required_score, required_hits = _score_signals(custom["required_any"], title_norm, abstract_norm, "required")
        negative_score, negative_hits = _score_signals(custom["negative"], title_norm, abstract_norm, "negative")

        # Explicit contribution types in the title (survey, dataset, benchmark,
        # or framework) should outrank components merely discussed in an abstract.
        role_markers = ("综述 观点 surveys", "数据集 datasets", "测试基准", "框架 工具 frameworks")
        leaf_norm = normalize_text(leaf)
        if any(marker in leaf_norm for marker in role_markers) and any(
            hit.endswith("[title]") for hit in leaf_hits
        ):
            leaf_score += 4
            leaf_hits.append("role:primary-contribution[title]")

        missing: list[str] = []
        if branch_profile_found and branch_score <= 0:
            missing.append("branch-specific evidence")
        if leaf_score <= 0:
            missing.append("leaf-specific evidence")
        if custom["required_any"] and required_score <= 0:
            missing.append("configured required_any evidence")
        eligible = not missing
        score = max(0, branch_score + leaf_score + required_score - negative_score)
        hits = branch_hits + leaf_hits + required_hits + negative_hits
        candidates.append(
            ClassificationCandidate(category, score, branch_score, leaf_score, eligible, hits, missing)
        )

    candidates.sort(key=lambda candidate: (-int(candidate.eligible), -candidate.score, candidate.category))
    eligible = [candidate for candidate in candidates if candidate.eligible and candidate.score > 0]
    visible = (eligible + [candidate for candidate in candidates if candidate not in eligible])[:5]
    if not eligible:
        return ClassificationDecision(
            unknown,
            "no-match",
            0,
            0,
            "no leaf category has both branch-specific and leaf-specific evidence",
            visible,
        )

    best = eligible[0]
    second = eligible[1] if len(eligible) > 1 else None
    margin = best.score - second.score if second else best.score
    cross_branch_margin = max(min_margin * 2, 6)
    strong_cross_branch_competition = bool(
        second
        and second.score >= min_score
        and best.score - second.score < cross_branch_margin
        and major_branch(best.category) != major_branch(second.category)
    )
    if best.score < min_score:
        status = "ambiguous"
        rationale = f"best score {best.score} is below minimum {min_score}"
    elif margin < min_margin:
        status = "ambiguous"
        rationale = f"top-two margin {margin} is below minimum {min_margin}"
    elif strong_cross_branch_competition:
        status = "ambiguous"
        rationale = "multiple major taxonomy branches have strong semantic evidence"
    else:
        status = "confident"
        rationale = "; ".join(best.hits[:8]) or "leaf-specific semantic evidence"

    return ClassificationDecision(best.category, status, best.score, margin, rationale, visible)
