import asyncio
import sys

from pathlib import Path
from mcp import Client, StdioServerParameters


async def main():

    server_path = Path(__file__).resolve().with_name(
        "server.py"
    )

    print("Python executable:", sys.executable)
    print("Server path:", server_path)
    print("Server exists:", server_path.exists())

    if not server_path.is_file():
        raise FileNotFoundError(server_path)

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-u", str(server_path)]
    )

    print("Connecting to MCP Server...")

    async with Client(server_params) as client:

        print("Connected successfully!")

        tools = await client.list_tools()

        print("\nAvailable tools:")

        for tool in tools.tools:
            print("-", tool.name)

        result = await client.call_tool(
            "get_server_status",
            {}
        )

        print("\nServer status:")

        for content in result.content:
            print(content.text)

        result = await client.call_tool(
            "calculate_position",
            {
                "x": 10,
                "y": 20,
                "move_x": 5,
                "move_y": -3
            }
        )

        print("\nCalculated position:")

        for content in result.content:
            print(content.text)


if __name__ == "__main__":
    asyncio.run(main())