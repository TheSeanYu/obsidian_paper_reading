#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from category_classifier import classify_categories, normalize_text  # noqa: E402


PIXEL_WAM = "Robotics/世界模型-WAM/像素-视频空间-World-Action Generation"
LATENT_WAM = "Robotics/世界模型-WAM/潜空间-结构化-WAM"
WAM_SURVEY = "Robotics/世界模型-WAM/综述-观点-Surveys"
VLA_CONTINUOUS = "Robotics/视觉语言动作-VLA/连续-扩散-流匹配"
VLA_RL = "Robotics/视觉语言动作-VLA/VLA-RL-强化后训练"
VLA_GENERALIST = "Robotics/视觉语言动作-VLA/通用基础模型-Generalist-Foundation"
VLA_MEMORY = "Robotics/视觉语言动作-VLA/记忆-上下文-Memory-Context"
VLA_FRAMEWORK = "Robotics/视觉语言动作-VLA/框架-工具-Frameworks"
VLA_MULTI_SYSTEM = "Robotics/视觉语言动作-VLA/分层-多系统"
RL_ALGORITHM = "Robotics/强化学习-RL/RL算法"
ACTION_GENERATION = "Robotics/动作生成-Motion Generate"
DATASETS = "Robotics/数据集-Datasets"
TELEOP = "Robotics/遥操作-Teleoperation/全身-灵巧手-Humanoid"
MOTION_TRACKING = "Robotics/强化学习-RL/行走-Locomotion/Motion Tracking"
OTHER = "其他"

CATEGORIES = [
    ACTION_GENERATION,
    DATASETS,
    "Robotics/世界模型-WAM/WAM as Simulator",
    PIXEL_WAM,
    "Robotics/世界模型-WAM/动作预测-Action-Centered WAM",
    LATENT_WAM,
    WAM_SURVEY,
    RL_ALGORITHM,
    VLA_RL,
    VLA_GENERALIST,
    VLA_MEMORY,
    VLA_FRAMEWORK,
    VLA_MULTI_SYSTEM,
    "Robotics/视觉语言动作-VLA/人类示教-zero-one-shot",
    VLA_CONTINUOUS,
    TELEOP,
    MOTION_TRACKING,
    OTHER,
]


def classify(title: str, abstract: str, cfg=None):
    return classify_categories(
        title=title,
        abstract=abstract,
        categories=CATEGORIES,
        cfg=cfg or {"unknown_category": OTHER},
    )


class ClassificationRegressionTests(unittest.TestCase):
    def test_mem_prefers_vla_memory_not_pixel_wam(self):
        decision = classify(
            "MEM: Multi-Scale Embodied Memory for Vision Language Action Models",
            "We combine video-based short-term memory with text-based long-term memory for robot policies.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_MEMORY)
        self.assertFalse(any(
            candidate.category == PIXEL_WAM and candidate.eligible
            for candidate in decision.candidates
        ))

    def test_world_action_model_survey_is_not_pixel_method(self):
        decision = classify(
            "World Action Models: A Survey",
            "This survey provides a taxonomy of rendered, latent, and video-generation-free methods.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, WAM_SURVEY)

    def test_next_frontier_position_paper_prefers_survey_leaf(self):
        decision = classify(
            "World Action Models: The Next Frontier in Embodied AI",
            "We organize the fragmented literature and compare architectures for embodied control.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, WAM_SURVEY)

    def test_generic_future_prediction_does_not_imply_pixel_space(self):
        decision = classify(
            "A World Action Model for Robot Control",
            "The model predicts compact future states and scores candidate actions.",
        )
        pixel = next(item for item in decision.candidates if item.category == PIXEL_WAM)
        self.assertFalse(pixel.eligible)

    def test_generalist_foundation_model_is_not_action_head_category(self):
        decision = classify(
            "pi0.7: a Steerable Generalist Robotic Foundation Model with Emergent Capabilities",
            "This VLA uses multimodal context to steer a robot foundation model across embodiments.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_GENERALIST)

    def test_vla_codebase_prefers_framework_leaf(self):
        decision = classify(
            "StarVLA: A Lego-like Codebase for Vision-Language-Action Model Developing",
            "A unified Vision-Language-Action research framework supports modular training and evaluation.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_FRAMEWORK)

    def test_human_video_corpus_prefers_dataset_leaf(self):
        decision = classify(
            "HumanNet: Scaling Human-centric Video Learning to One Million Hours",
            "We present a video corpus, dataset, and data infrastructure for embodied learning.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, DATASETS)

    def test_behavior_composition_prefers_multi_system_leaf(self):
        decision = classify(
            "CoStream: Composing Simple Behaviors for Generalizable Complex Manipulation",
            "A Vision-Language-Action system combines semantic, predictive, and reactive parallel behavior streams.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_MULTI_SYSTEM)

    def test_full_embodiment_teleoperation_has_own_branch(self):
        decision = classify(
            "Teleopit: A Full-Embodiment Humanoid Teleoperation System",
            "VR teleoperation maps body, dexterous hand, and head signals for demonstration collection.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, TELEOP)

    def test_future_rtc_prefers_vla_continuous_control(self):
        decision = classify(
            "FutureRTC: Real-Time Robot Execution with Anticipatory-Conditioned Action Chunking",
            "A plug-and-play framework for asynchronous Vision-Language-Action policies predicts execution-time visual representations.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_CONTINUOUS)

    def test_flow_model_title_outweighs_incidental_zero_shot_claim(self):
        decision = classify(
            "pi0: A Vision-Language-Action Flow Model for General Robot Control",
            "The flow matching policy shows zero-shot generalization on a subset of tasks.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, VLA_CONTINUOUS)

    def test_motion_tracking_title_satisfies_locomotion_branch(self):
        decision = classify(
            "Robust and Generalized Humanoid Motion Tracking",
            "We train a whole-body tracking controller for diverse humanoid motions.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, MOTION_TRACKING)

    def test_gigabrain_is_ambiguous_across_vla_and_rl(self):
        decision = classify(
            "GigaBrain-0.5M: a VLA That Learns From World Model-Based Reinforcement Learning",
            "A vision-language-action policy integrates world model-based reinforcement learning for cross-task adaptation.",
        )
        self.assertEqual(decision.status, "ambiguous")
        self.assertEqual(decision.recommended_category, VLA_RL)
        self.assertIn(RL_ALGORITHM, [item.category for item in decision.candidates])

    def test_lda_prefers_structured_latent_wam(self):
        decision = classify(
            "LDA-1B: Scaling Latent Dynamics Action Model via Universal Embodied Data Ingestion",
            "A Unified World Model jointly learns dynamics and visual forecasting in a structured DINO latent space.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, LATENT_WAM)

    def test_fast_wam_stays_in_pixel_video_wam(self):
        decision = classify(
            "Fast-WAM: Do World Action Models Need Test-time Future Imagination?",
            "The WAM keeps video co-training but skips future video generation at inference.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, PIXEL_WAM)

    def test_cosmos_stays_in_pixel_video_wam(self):
        decision = classify(
            "Cosmos World Foundation Model Platform for Physical AI",
            "The platform provides pre-trained world models, a video curation pipeline, and video tokenizers.",
        )
        self.assertEqual(decision.status, "confident")
        self.assertEqual(decision.recommended_category, PIXEL_WAM)

    def test_real_world_wording_does_not_create_world_model_evidence(self):
        decision = classify(
            "A Real-World Model for Reliable Robot Deployment",
            "We deploy a behavior cloning policy on physical robots and study operational reliability.",
        )
        self.assertNotEqual(decision.recommended_category, PIXEL_WAM)
        pixel = next(item for item in decision.candidates if item.category == PIXEL_WAM)
        self.assertEqual(pixel.branch_score, 0)

    def test_config_required_and_negative_evidence(self):
        cfg = {
            "unknown_category": OTHER,
            "classification": {"min_score": 6, "min_margin": 3},
            "category_profiles": {
                VLA_CONTINUOUS: {
                    "required_any": ["asynchronous execution"],
                    "negative": ["discrete action"],
                }
            },
        }
        accepted = classify(
            "A Vision-Language-Action Flow Policy",
            "We use flow matching for asynchronous execution.",
            cfg,
        )
        self.assertEqual(accepted.recommended_category, VLA_CONTINUOUS)
        rejected = classify(
            "A Vision-Language-Action Flow Policy",
            "We use flow matching without asynchronous control.",
            cfg,
        )
        candidate = next(item for item in rejected.candidates if item.category == VLA_CONTINUOUS)
        self.assertFalse(candidate.eligible)

    def test_normalization_preserves_real_world_as_nontechnical(self):
        self.assertEqual(normalize_text("real-world model"), "realworld model")


if __name__ == "__main__":
    unittest.main()
