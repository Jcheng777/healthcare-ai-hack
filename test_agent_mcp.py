#!/usr/bin/env python3
"""Test agent to verify Healthie MCP integration"""

import logging
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    WorkerOptions,
    cli,
    mcp,
)
from livekit.agents.llm import function_tool
from livekit.plugins import openai, silero

logger = logging.getLogger("test_agent")
load_dotenv(".env.local")


class TestAssistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""You are a test agent for verifying Healthie MCP integration.
            
            You have access to these Healthie tools:
            - search_schema: Search for GraphQL queries/mutations
            - introspect: Get details about GraphQL types
            - call: Execute GraphQL queries
            
            When asked to test, perform these steps:
            1. Use search_schema to find "clients" query
            2. Use introspect on "Client" type
            3. Use call to execute a simple query
            
            Report the results of each step.""",
        )
    
    @function_tool
    async def run_mcp_tests(self, context: RunContext):
        """Run a series of tests on the MCP integration"""
        
        results = []
        
        # The agent should have access to MCP tools through the LLM
        # This function just triggers the agent to use them
        return """Please test the Healthie MCP integration by:
        1. Searching for the 'clients' query using search_schema
        2. Getting details about the 'Client' type using introspect
        3. Executing a simple GraphQL query using call
        
        Report what you find at each step."""


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext):
    # Set up Healthie MCP server
    healthie_mcp = mcp.MCPServerStdio(
        "node",
        ["/Users/jessecheng/Downloads/healthie-dev-assist-main/setup.js"],
        env={
            "HEALTHIE_API_KEY": "gh_sbox_0YAmwXllNjL3B4onDVCp9EJv6cRdGBuMqwd5evWob6DQ8MBeBbLB9LH4AMiCFzKu"
        }
    )
    
    # Simple session with just LLM and MCP
    session = AgentSession(
        llm=openai.LLM(model="gpt-4o-mini"),
        vad=ctx.proc.userdata["vad"],
        mcp_servers=[healthie_mcp],
    )
    
    # Log when tools are called
    @session.on("function_calls_started")
    def on_function_call(ev):
        logger.info(f"🔧 Calling function: {ev}")
    
    @session.on("function_calls_finished")
    def on_function_done(ev):
        logger.info(f"✅ Function completed: {ev}")
    
    await session.start(
        agent=TestAssistant(),
        room=ctx.room,
    )
    
    await ctx.connect()
    
    # Automatically trigger the test after connection
    logger.info("🚀 Starting MCP integration test...")
    await session.generate_reply(instructions="Please run the MCP tests now")


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))