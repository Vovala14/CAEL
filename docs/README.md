# CAEL documentation

## Current
- [RELEASE_0_4_5.md](RELEASE_0_4_5.md): release notes for 0.4.5 (chess, story world model, question-guided arithmetic, ARC solver)
- [ARCHITECTURE_0_4_4.md](ARCHITECTURE_0_4_4.md): how a message is answered, the swarm layers and the ARC solver
- [STORY_MODEL.md](STORY_MODEL.md), [STORY_MODEL_CARD.md](STORY_MODEL_CARD.md): the story model
- [IMAGE_MODEL.md](IMAGE_MODEL.md): the picture and emoji tools
- [LOCAL_TOOLS.md](LOCAL_TOOLS.md), [INTERNET_SOURCES.md](INTERNET_SOURCES.md): local tools and the public sources CAEL may use

## Release notes
[0.4.5](RELEASE_0_4_5.md) · [0.4.4](RELEASE_0_4_4.md) · [0.4.3](RELEASE_0_4_3.md) · [0.4.2](RELEASE_0_4_2.md) ·
[0.4.1](RELEASE_0_4_1.md) · [0.4.0](RELEASE_0_4_0.md) · [0.3.9.1](RELEASE_0_3_9_1.md) · [0.3.9](RELEASE_0_3_9.md) ·
[0.3.7](RELEASE_0_3_7.md) · [0.3.6](RELEASE_0_3_6.md) · [0.2.9](RELEASE_0_2_9.md)

## Development history
Per-version notes on how each part was built and measured: chat and reasoning (`CHAT_*`, `CORE_0_4`, `REASONING_*`,
`CODE_SYNTHESIS_*`, `CREATIVE_GENERATION_0_3_7`), knowledge (`LOCAL_KNOWLEDGE_0_2_3`, `KNOWLEDGE_ACCURACY_FIX_0_2_4`,
`NEWS_AND_FACTS_0_2_2`), language and training (`LANGUAGE_PROGRESS_0_2_6`, `MATH_PYTHON_TRAINING_0_3_2`, `TINY_TOM_*`,
`BENCHMARK_TRAINING_*`, `UNIFIED_*`, `SHARED_0_2_1`), images (`IMAGE_*`, `PORTRAIT_V*`), leaderboards and comparisons
(`LEADERBOARD_*`, `COMPARISON_QWEN_0_5B`, `REPORT`).

Older experiment and training scripts that no longer run as part of CAEL were taken out of the source tree on
2026-11-30. They are still in the git history: check out the tag `pre-cleanup-0.4.5` to see them.
