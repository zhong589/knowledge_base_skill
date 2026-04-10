from __future__ import annotations


DOC_TYPE_LAW = "\u6cd5\u5f8b\u6cd5\u89c4"
DOC_TYPE_RULE = "\u89c4\u7ae0\u5236\u5ea6"
DOC_TYPE_NOTICE = "\u884c\u653f\u901a\u77e5"
DOC_TYPE_NATIONAL_STANDARD = "\u56fd\u5bb6\u6807\u51c6"
DOC_TYPE_INDUSTRY_STANDARD = "\u884c\u4e1a\u6807\u51c6"
DOC_TYPE_INTERPRETATION = "\u5b98\u65b9\u89e3\u8bfb"
DOC_TYPE_UNKNOWN = "\u672a\u5206\u7c7b"

TOPIC_GENERAL = "\u901a\u7528"
TOPIC_LABEL = "\u6807\u7b7e\u89c4\u8303"
TOPIC_INGREDIENT = "\u539f\u6599\u89c4\u8303"
TOPIC_CLAIM = "\u529f\u6548\u5ba3\u79f0"
TOPIC_ADDITIVE = "\u6dfb\u52a0\u5242"
TOPIC_PRODUCT_SAFETY = "\u4ea7\u54c1\u5b89\u5168"


def classify_document(title: str) -> dict[str, str]:
    title = title.strip()

    doc_rules = {
        DOC_TYPE_LAW: ["\u6cd5", "\u6761\u4f8b", "\u89c4\u5b9a"],
        DOC_TYPE_RULE: ["\u529e\u6cd5", "\u7ec6\u5219", "\u89c4\u8303", "\u89c4\u5219"],
        DOC_TYPE_NOTICE: ["\u901a\u77e5", "\u516c\u544a", "\u901a\u544a", "\u6279\u590d", "\u610f\u89c1"],
        DOC_TYPE_NATIONAL_STANDARD: ["GB/T", "GB"],
        DOC_TYPE_INDUSTRY_STANDARD: [
            "\u884c\u4e1a\u6807\u51c6",
            "\u5730\u65b9\u6807\u51c6",
            "\u56e2\u4f53\u6807\u51c6",
            "\u6280\u672f\u89c4\u8303",
            "\u5bfc\u5219",
        ],
        DOC_TYPE_INTERPRETATION: ["\u95ee\u7b54", "\u89e3\u8bfb", "\u6307\u5357"],
    }

    doc_type = DOC_TYPE_UNKNOWN
    sub_type = DOC_TYPE_UNKNOWN

    for main_type, keywords in doc_rules.items():
        for keyword in keywords:
            if keyword in title:
                doc_type = main_type
                sub_type = keyword
                break
        if doc_type != DOC_TYPE_UNKNOWN:
            break

    industry = "general"
    topic = TOPIC_GENERAL

    if "\u5316\u5986\u54c1" in title:
        industry = "cosmetics"
        if "\u6807\u7b7e" in title:
            topic = TOPIC_LABEL
        elif "\u539f\u6599" in title:
            topic = TOPIC_INGREDIENT
        elif "\u529f\u6548" in title:
            topic = TOPIC_CLAIM
    elif "\u98df\u54c1" in title:
        industry = "food"
        if "\u6dfb\u52a0\u5242" in title:
            topic = TOPIC_ADDITIVE
        elif "\u6807\u7b7e" in title:
            topic = "\u6807\u7b7e\u6807\u51c6"
    elif "\u836f\u54c1" in title:
        industry = "medicine"
    elif "\u79fb\u52a8\u7535\u6e90" in title:
        topic = TOPIC_PRODUCT_SAFETY

    return {
        "doc_type": doc_type,
        "sub_type": sub_type,
        "industry": industry,
        "topic": topic,
    }


def ai_enhanced_classify(title: str, content: str = "") -> dict[str, str]:
    return classify_document(title)
