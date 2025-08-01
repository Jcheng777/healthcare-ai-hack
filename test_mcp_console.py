#!/usr/bin/env python3
"""Console test for Healthie MCP integration"""

import asyncio
import subprocess
import json
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_mcp_direct():
    """Test MCP server directly using subprocess"""
    
    # Start the MCP server
    process = await asyncio.create_subprocess_exec(
        "node",
        "/Users/jessecheng/Downloads/healthie-dev-assist-main/setup.js",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={
            **subprocess.os.environ,
            "HEALTHIE_API_KEY": "gh_sbox_0YAmwXllNjL3B4onDVCp9EJv6cRdGBuMqwd5evWob6DQ8MBeBbLB9LH4AMiCFzKu"
        }
    )
    
    logger.info("🚀 MCP server started")
    
    # Wait for server to initialize
    await asyncio.sleep(2)
    
    # Send initialize request
    init_request = {
        "jsonrpc": "2.0",
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {
                "name": "test-client",
                "version": "1.0.0"
            }
        },
        "id": 1
    }
    
    process.stdin.write((json.dumps(init_request) + "\n").encode())
    await process.stdin.drain()
    
    # Read response
    response = await asyncio.wait_for(process.stdout.readline(), timeout=5)
    logger.info(f"Initialize response: {response.decode().strip()}")
    
    # Send initialized notification
    initialized_notif = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {}
    }
    
    process.stdin.write((json.dumps(initialized_notif) + "\n").encode())
    await process.stdin.drain()
    
    # Wait a moment for initialization to complete
    await asyncio.sleep(1)
    
    # List tools
    list_tools_request = {
        "jsonrpc": "2.0",
        "method": "tools/list",
        "params": {},
        "id": 2
    }
    
    process.stdin.write((json.dumps(list_tools_request) + "\n").encode())
    await process.stdin.drain()
    
    # Read until we get a valid response
    while True:
        try:
            response = await asyncio.wait_for(process.stdout.readline(), timeout=2)
            if response:
                response_str = response.decode().strip()
                if response_str and response_str.startswith('{'):
                    tools_response = json.loads(response_str)
                    break
        except asyncio.TimeoutError:
            logger.error("Timeout waiting for tools list")
            break
    
    if "result" in tools_response and "tools" in tools_response["result"]:
        tools = tools_response["result"]["tools"]
        logger.info(f"\n✅ Found {len(tools)} tools:")
        for tool in tools:
            logger.info(f"  - {tool['name']}: {tool.get('description', 'No description')[:80]}...")
    
    # Test search_schema
    search_request = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": "search_schema",
            "arguments": {
                "query": "clients",
                "type": "query"
            }
        },
        "id": 3
    }
    
    process.stdin.write((json.dumps(search_request) + "\n").encode())
    await process.stdin.drain()
    
    response = await asyncio.wait_for(process.stdout.readline(), timeout=5)
    search_response = json.loads(response.decode())
    
    if "result" in search_response:
        logger.info("\n✅ search_schema tool works!")
        content = search_response["result"]["content"][0]["text"]
        logger.info(f"  Found: {content[:200]}...")
    
    # Cleanup
    process.terminate()
    await process.wait()
    logger.info("\n🧹 Test completed successfully!")


if __name__ == "__main__":
    asyncio.run(test_mcp_direct())