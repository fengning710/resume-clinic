"""规则引擎兜底：LLM 超时 / 失败 / 返回不合规时的降级检查。
产出与 LLM 相同结构的 Diagnosis，报告 source 标记为 rule_engine。"""
import re

from app.ai import Diagnosis, Dimension, Issue

QUANT_RE = re.compile(r"\d+%|\d+\.\d|\d+万|\d+千|[0-9]+(?=[人天月年次份个篇条项])")
ACTION_WORDS = ["负责", "完成", "设计", "开发", "优化", "实现", "主导", "搭建", "推动", "维护", "撰写", "分析", "协调", "落地"]
FILLER_WORDS = ["熟悉", "了解", "掌握", "精通", "良好", "较强", "相关经验"]


def rule_diagnose(text: str) -> Diagnosis:
    quant_hits = len(QUANT_RE.findall(text))
    verb_hits = sum(text.count(w) for w in ACTION_WORDS)
    filler_hits = sum(text.count(w) for w in FILLER_WORDS)
    n = len(text)

    # 各维度 0-10 分：按启发式规则打分并夹取范围
    completeness = 6 if n >= 500 else (4 if n >= 300 else 2)
    quant = min(10, quant_hits * 2)
    keywords = min(10, verb_hits)
    expression = max(1, 8 - filler_hits)
    dims = [
        Dimension(name="内容完整度", score=completeness,
                  comment=f"正文 {n} 字，" + ("篇幅充足" if n >= 500 else "偏短，建议补充项目细节")),
        Dimension(name="量化程度", score=quant,
                  comment=f"检测到 {quant_hits} 处量化数据（百分比 / 数字+单位），量化是简历最有说服力的部分"),
        Dimension(name="关键词与技能", score=keywords,
                  comment=f"检测到 {verb_hits} 处动作动词（设计 / 开发 / 优化 等），建议对照目标岗位 JD 补充关键词"),
        Dimension(name="语言表达", score=expression,
                  comment=f"检测到 {filler_hits} 处泛泛表述（熟悉 / 了解 / 良好 等），建议用具体事实替代自评词"),
    ]
    overall = round(sum(d.score for d in dims) / len(dims) * 10)

    issues = []
    if quant_hits < 3:
        issues.append(Issue(
            excerpt="（全文）",
            problem="量化数据不足：缺少数字化的成果描述",
            advice="为关键经历补充数字，如「性能提升 40%」「服务 2000+ 用户」「3 天内完成」",
        ))
    if filler_hits >= 3:
        issues.append(Issue(
            excerpt="熟悉 / 了解 / 良好 等表述",
            problem="自评式泛泛表述过多，说服力弱",
            advice="改写为具体事实：用做过的项目和结果证明能力，而不是形容词",
        ))
    if n < 300:
        issues.append(Issue(
            excerpt="（全文）",
            problem="正文偏短，信息量不足",
            advice="每段经历按「背景-任务-动作-结果」展开，目标 500 字以上",
        ))
    if not issues:
        issues.append(Issue(
            excerpt="（全文）",
            problem="规则引擎未发现明显硬伤",
            advice="建议等待 AI 诊断恢复后获取更细粒度的逐条建议",
        ))

    return Diagnosis(overall=overall, dimensions=dims, issues=issues, rewrites=[])
