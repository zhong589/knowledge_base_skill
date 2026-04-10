from pipeline.classifier import classify_document

titles = [
    "化妆品标签管理办法",
    "食品安全国家标准 GB 2760",
    "关于加强化妆品监督管理的通知",
    "化妆品功效宣称评价规范"
]

for t in titles:
    print(t)
    print(classify_document(t))
    print("-" * 50)