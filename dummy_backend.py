import asyncio
import time

connection_count = 0

async def handle_client(reader, writer):
    global connection_count
    connection_count += 1
    # Simple echo
    try:
        while True:
            data = await asyncio.wait_for(reader.read(1024), timeout=1.0)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except:
        pass
    finally:
        writer.close()

async def stats():
    last_count = 0
    while True:
        await asyncio.sleep(1.0)
        rate = connection_count - last_count
        last_count = connection_count
        print(f"[BACKEND] Connections/sec: {rate}")

async def main():
    server = await asyncio.start_server(handle_client, '127.0.0.1', 8080)
    print("Dummy Backend running on port 8080")
    
    asyncio.create_task(stats())
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    asyncio.run(main())
