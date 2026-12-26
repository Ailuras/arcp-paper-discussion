"""按公开排期中的原始题名，为已有讨论班论文补充分类。"""

# 多方向论文优先按主要研究问题归类。保留原题的大小写、标点和拼写，
# 避免猜测新论文的分类，也不依赖特定数据库中的记录编号。
_TITLES_BY_CATEGORY = {
    'SAT 与 SMT': (
        'Incremental Inprocessing SAT Solving',
        'Simulate, Refine and Integrate: Strategy Synthesis for Efficient SMT Solving',
        'HardCore Generation: Generating Hard UNSAT Problems for Data Augmentation',
        'Exploiting Symmetries in MUS Computation',
        'Quantified Linear and Polynomial Arithmetic Satisfiability via Template-based '
        'Skolemization',
        'Decision Procedure for A Theory of String Sequences',
        'ddSMT 2.0: Better Delta Debugging for the SMT-LIBv2 Language and Friends',
        'Conflict-Driven XOR-Clause Learning',
        'Parallel SMT Solving via Iterative Tree Partitioning',
        'Extending CDCL to disjunctions of parity equations',
        'MCSAT Modulo Transcendental Arithmetics',
        'Bridging LLMs and SAT Solving: Automated Evolution of High-Performance Heuristics',
    ),
    '约束规划与优化': (
        'DRoC: Elevating Large Language Models for Complex Vehicle Routing via '
        'Decomposed Retrieval of Constraints',
        'ConstraintLLM: A Neuro-Symbolic Framework for Industrial-Level Constraint Programming',
        'Learning Valid Dual Bounds in Constraint Programming: Boosted Lagrangian '
        'Decomposition with Self-Supervised Learning',
        'SORREL: Suboptimal-Demonstration-Guided Reinforcement Learning for Learning to Branch',
        'Generative Branching for Mixed-Integer Linear Programming',
        'IMR-LLM: Industrial Multi-Robot Task Planning and Program Generation using '
        'Large Language Models',
    ),
    '模型计数与枚举': (
        'Disjoint projected enumeration for SAT and SMT without blocking clauses',
        'Enumerating All Boolean Matches',
        'Rounding Meets Approximate Model Counting',
    ),
    '定理证明与验证': (
        'Revelations: A Decidable Class of POMDPs with Omega-Regular Objectives',
        'Integrating Path Selection for Symbolic Execution and Variable Selection for '
        'Constraint Solving',
        'First-Order Theorem Proving and Vampire',
        'Constrained and Robust Policy Synthesis with '
        'Satisfiability-Modulo-Probabilistic-Model-Checking',
    ),
    '神经符号推理': (
        'Effcient Rectifcation of Neuro-Symbolic Reasoning Inconsistencies by '
        'Abductive Refection',
        'Aristotle: Mastering Logical Reasoning with A Logic-Complete '
        'Decompose-Search-Resolve Framework',
        'NAVER: A Neuro-Symbolic Compositional Automaton for Visual Grounding with '
        'Explicit Logic Reasoning',
        'Interactive Evolution: A Neural-Symbolic Self-Training Framework For Large '
        'Language Models',
        'CRANE: Reasoning with Constrained LLM Generation',
        'Neurosymbolic Language Reasoning as Satisfiability Modulo Theory',
    ),
    '大模型与机器学习': (
        'Streamlining Redundant Layers to Compress Large Language Models',
        'Demystifying Reasoning Dynamics with Mutual Information: Thinking Tokens are '
        'Information Peaks in LLM Reasoning',
        'Flexible and Efficient Grammar-Constrained Decoding',
        'Learning to Learn with Contrastive Meta-Objective',
        'Learning Theorem Rationale for Improving the Mathematical Reasoning '
        'Capability of Large Language Models',
        'VISUAL PLANNING: LET’S THINK ONLY WITH IMAGES',
        'MiniLLM: On-Policy Distillation of Large Language Models',
    ),
    '其他': (
        'Autonomous Code Evolution Meets NP-Completeness',
        'A simplified proof of ETH is false',
    ),
}

CATEGORIES = tuple(_TITLES_BY_CATEGORY)
_CATEGORY_BY_TITLE = {
    title: category
    for category, titles in _TITLES_BY_CATEGORY.items()
    for title in titles
}


def historical_category(title):
    """仅精确匹配历史题名。空标题、待定和未知论文均归入其他。"""
    return _CATEGORY_BY_TITLE.get(title, '其他')
