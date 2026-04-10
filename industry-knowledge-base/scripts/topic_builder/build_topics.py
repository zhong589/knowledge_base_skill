import pandas as pd
from pathlib import Path

META_FILE = Path("../../metadata/index.csv")
TOPIC_DIR = Path("../../docs/topics")

def main():
    df = pd.read_csv(META_FILE)

    for topic in df["topic"].dropna().unique():
        topic_file = TOPIC_DIR / f"{topic}.md"
        topic_file.parent.mkdir(parents=True, exist_ok=True)

        rows = df[df["topic"] == topic]

        content = f"# {topic}\n\n"
        for _, row in rows.iterrows():
            content += f"- [{row['title']}]({row['file_path']})\n"

        with open(topic_file, "w", encoding="utf-8") as f:
            f.write(content)

    print("专题页生成完成")

if __name__ == "__main__":
    main()