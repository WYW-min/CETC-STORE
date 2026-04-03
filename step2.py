import asyncio
from tools import AsyncDatabaseImporter,SyncDatabaseImporter


async def main(is_async = False):
    config_path = "./config.yaml"
    
    if not is_async:
        with SyncDatabaseImporter(config_path) as importer:
            importer()
    else:
        async with AsyncDatabaseImporter(config_path) as importer:
            await importer()


if __name__ == "__main__":
        
    asyncio.run(main(is_async=False))