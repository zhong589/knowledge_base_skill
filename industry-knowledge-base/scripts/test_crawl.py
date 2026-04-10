from crawl4ai import AsyncWebCrawler
import asyncio

async def main():
    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun(url="https://std.samr.gov.cn/gb/search/gbDetailed?id=4E64ADE731098554E06397BE0A0AB633")
        print(result.markdown[:1000])

asyncio.run(main())