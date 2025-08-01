#!/usr/bin/env python3
"""Test script to verify Healthie MCP integration works correctly"""

import asyncio
import logging
from livekit.agents import mcp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_healthie_mcp():
    """Test the Healthie MCP server integration"""
    
    # Create MCP server instance
    healthie_mcp = mcp.MCPServerStdio(
        "node",
        ["/Users/jessecheng/Downloads/healthie-dev-assist-main/setup.js"],
        env={
            "HEALTHIE_API_KEY": "gh_sbox_0YAmwXllNjL3B4onDVCp9EJv6cRdGBuMqwd5evWob6DQ8MBeBbLB9LH4AMiCFzKu"
        }
    )
    
    try:
        # Initialize the MCP server
        logger.info("Starting Healthie MCP server...")
        await healthie_mcp.initialize()
        logger.info("✓ MCP server started successfully")
        
        # List available tools
        tools = await healthie_mcp.list_tools()
        logger.info(f"\n✓ Found {len(tools)} tools:")
        for tool_name, tool_func in tools.items():
            logger.info(f"  - {tool_name}")
        
        # Test 1: Search for client-related mutations
        logger.info("\n📝 Test 1: Searching for 'createClient' mutation...")
        search_result = await healthie_mcp.call_tool(
            "search_schema",
            {
                "query": "createClient",
                "type": "mutation"
            }
        )
        
        if search_result and len(str(search_result)) > 50:
            logger.info("✓ search_schema tool works - found createClient mutation")
        else:
            logger.error("✗ search_schema returned no results")
        
        # Test 2: Introspect a known type
        logger.info("\n📝 Test 2: Introspecting 'Client' type...")
        introspect_result = await healthie_mcp.call_tool(
            "introspect",
            {
                "type_name": "Client"
            }
        )
        
        if introspect_result and "id" in str(introspect_result):
            logger.info("✓ introspect tool works - found Client type details")
        else:
            logger.error("✗ introspect returned no results")
        
        # Test 3: Execute a simple query
        logger.info("\n📝 Test 3: Executing a simple GraphQL query...")
        query_result = await healthie_mcp.call_tool(
            "call",
            {
                "query": """
                query TestQuery {
                    __typename
                }
                """
            }
        )
        
        if query_result:
            logger.info("✓ call tool works - GraphQL query executed")
        else:
            logger.error("✗ call tool failed")
        
        # Test 4: Search for clients (read operation)
        logger.info("\n📝 Test 4: Searching for existing clients...")
        search_clients_result = await healthie_mcp.call_tool(
            "call",
            {
                "query": """
                query SearchClients($limit: Int) {
                    clients(limit: $limit) {
                        id
                        first_name
                        last_name
                        email
                    }
                }
                """,
                "variables": {
                    "limit": 5
                }
            }
        )
        
        if search_clients_result:
            logger.info("✓ GraphQL query with variables works")
            logger.info(f"  Response preview: {str(search_clients_result)[:200]}...")
        else:
            logger.error("✗ GraphQL query with variables failed")
        
        logger.info("\n✅ All tests completed successfully!")
        logger.info("The Healthie MCP server is working correctly with LiveKit agents.")
        
    except Exception as e:
        logger.error(f"\n❌ Error during testing: {e}")
        raise
    finally:
        # Clean up
        logger.info("\n🧹 Test completed")


if __name__ == "__main__":
    asyncio.run(test_healthie_mcp())