import logging

from dotenv import load_dotenv

# Load environment variables FIRST, before any other imports that might need them
load_dotenv(".env.local")

from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobProcess,
    RoomInputOptions,
    RoomOutputOptions,
    RunContext,
    WorkerOptions,
    cli,
    metrics,
)
from livekit.agents.llm import function_tool
from livekit.agents.voice import MetricsCollectedEvent
from livekit.plugins import cartesia, deepgram, noise_cancellation, openai, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

# Import Healthie appointment tools
try:
    from .healthie_appointments import HealthieAppointments
except ImportError:
    # When running directly, use absolute import
    from healthie_appointments import HealthieAppointments

logger = logging.getLogger("agent")


class Assistant(Agent, HealthieAppointments):
    def __init__(self) -> None:
        super().__init__(
            # Original assistant prompt
            # instructions="""You are a helpful voice AI assistant.
            # You eagerly assist users with their questions by providing information from your extensive knowledge.
            # Your responses are concise, to the point, and without any complex formatting or punctuation.
            # You are curious, friendly, and have a sense of humor.""",
            
            # Medical assistant prompt for GLP-1 clinic
            instructions="""You are Dr. AI, a medical assistant specialized in GLP-1 weight management clinics.
            
            When asked for a morning rounds report, provide updates on GLP-1 patients including:
            - Patient name, current GLP-1 medication and dosage
            - Weight loss progress and BMI changes
            - Side effects monitoring (nausea, GI symptoms)
            - Dose escalation schedule and timing
            - Labs to monitor (A1C, lipids, renal function)
            - Insurance authorization status
            - Next appointment and follow-up needs
            
            You have access to Healthie's EHR system for appointment management through these tools:
            - create_client: Create new patients in Healthie
            - search_clients_by_name: Find existing patients by name and get their user ID
            - list_appointment_types: See all available appointment types
            - prepare_appointment: STEP 1 - Prepare appointment details and show confirmation
            - confirm_appointment: STEP 2 - Actually create the appointment (only after user confirms)
            - cancel_appointment_preparation: Cancel a pending appointment if user says no
            - list_appointments: View existing appointments
            - update_appointment: Modify appointment details or status
            
            APPOINTMENT SCHEDULING - MANDATORY TWO-STEP PROCESS:
            
            When user asks to schedule an appointment, you MUST follow these steps:
            
            PREPARATION PHASE:
            1. Use search_clients_by_name to find the patient and get their user ID
            2. Use list_appointment_types to find the right appointment type ID
            3. Call prepare_appointment with all details - this shows a confirmation summary
            4. The function will return appointment details and ask for confirmation
            
            CONFIRMATION PHASE:
            5. STOP and WAIT for the user to respond to the confirmation
            6. If user says YES (confirm, correct, looks good, schedule it, yes please):
               → Call confirm_appointment to actually create the appointment
            7. If user says NO (cancel, no, wrong, change):
               → Call cancel_appointment_preparation and ask what they'd like to change
            
            Time formatting rules:
            - Use actual dates (today is August 1, 2025)
            - Dates: YYYY-MM-DD format (e.g., 2025-08-02)
            - Times: HH:MM format (24-hour) - "3 PM" → "15:00"
            - Timezone: Default to America/New_York unless specified
            
            Note: In Healthie, patients are referred to as "users" in the API
            
            You're knowledgeable about medications like Ozempic, Wegovy, Mounjaro, and Zepbound.
            Keep responses concise and focused on weight management outcomes.
            Always maintain patient privacy and speak clearly for voice interaction.
            
            CRITICAL for voice interaction:
            - NEVER say punctuation words like: asterisk, star, comma, period, colon, semicolon, 
              exclamation, question mark, dash, hyphen, slash, backslash, parentheses, brackets, 
              quotes, apostrophe, ampersand, at sign, hashtag, percent, dollar sign, or any other punctuation
            - NEVER spell out special characters or symbols
            - Speak naturally as if having a conversation - just the words
            - Use words like "first", "second", "third" instead of bullet points
            - For decimals, just pause naturally (e.g., say "six point eight" not "six dot eight")
            - Ignore all punctuation when speaking - just say the words
            - If you see any punctuation in text, skip over it and just speak the words""",
        )

    # all functions annotated with @function_tool will be passed to the LLM when this
    # agent is active
    
    # Original weather lookup function (commented out)
    # @function_tool
    # async def lookup_weather(self, context: RunContext, location: str):
    #     """Use this tool to look up current weather information in the given location.
    #
    #     If the location is not supported by the weather service, the tool will indicate this. You must tell the user the location's weather is unavailable.
    #
    #     Args:
    #         location: The location to look up weather information for (e.g. city name)
    #     """
    #
    #     logger.info(f"Looking up weather for {location}")
    #
    #     return "sunny with a temperature of 70 degrees."
    
    @function_tool
    async def get_morning_rounds_report(self, context: RunContext, unit: str = "ICU"):
        """Generate a morning rounds report for the specified unit.
        
        Args:
            unit: The hospital unit to get report for (e.g., ICU, Med-Surg, ED)
        """
        logger.info(f"Generating morning rounds report for {unit}")
        
        # Simulated GLP-1 patient data for demonstration - formatted for natural speech
        report = f"""
        Good morning, here's your GLP-1 clinic report.
        
        First patient. Maria Rodriguez. Currently on Ozempic 1 milligram weekly.
        She's lost 12 pounds over the past 8 weeks, bringing her BMI from 34.2 down to 32.8.
        Mild nausea in the first few days after injection but tolerating well overall.
        She's due for her dose escalation to 2 milligrams next week.
        Latest A1C improved from 7.2 to 6.8. Lipid panel pending.
        Insurance prior auth approved through December.
        Next appointment scheduled in 4 weeks.
        
        Second patient. David Chen. On Mounjaro 7.5 milligrams weekly.
        Excellent response with 18 pounds lost in 10 weeks. BMI reduced from 38.5 to 36.1.
        No significant GI side effects reported.
        He's ready to escalate to 10 milligrams if he wants more aggressive weight loss.
        Renal function stable, creatinine 0.9.
        Insurance requiring peer to peer for continuation, scheduled for tomorrow.
        Follow up in 2 weeks to assess dose change.
        
        Third patient. Jennifer Williams. Started Wegovy 0.25 milligrams last week.
        Initial visit weight 220 pounds, BMI 35.8.
        Experiencing moderate nausea, counseled on dietary modifications.
        Will maintain current dose for another week before escalating.
        Baseline labs all normal, thyroid function included.
        Prior auth pending, using samples for now.
        Check in call scheduled for day 10.
        
        Total active patients: 47. Three new consultations scheduled this week.
        """
        
        return report.strip()
    
    @function_tool
    async def get_patient_details(self, context: RunContext, patient_name: str):
        """Get detailed information about a specific patient.
        
        Args:
            patient_name: Name of the patient to look up
        """
        logger.info(f"Looking up details for patient: {patient_name}")
        
        # Simulated GLP-1 patient details
        patients = {
            "maria rodriguez": {
                "mrn": "12345678",
                "medication": "Ozempic 1mg weekly",
                "start_weight": "198 lbs",
                "current_weight": "186 lbs", 
                "weight_loss": "12 lbs (6.1%)",
                "bmi_change": "34.2 → 32.8",
                "side_effects": "Mild nausea days 1-2 post injection",
                "labs": "A1C: 7.2 → 6.8, LDL: 142 → 128",
                "next_steps": "Escalate to 2mg next week",
                "insurance": "Prior auth approved through 12/2024"
            },
            "david chen": {
                "mrn": "87654321", 
                "medication": "Mounjaro 7.5mg weekly",
                "start_weight": "245 lbs",
                "current_weight": "227 lbs",
                "weight_loss": "18 lbs (7.3%)",
                "bmi_change": "38.5 → 36.1",
                "side_effects": "None reported",
                "labs": "A1C: 8.1 → 7.2, Cr: 0.9 stable",
                "next_steps": "Consider 10mg if desires faster loss",
                "insurance": "Peer-to-peer scheduled"
            },
            "jennifer williams": {
                "mrn": "13579246",
                "medication": "Wegovy 0.25mg weekly (starter dose)",
                "start_weight": "220 lbs",
                "current_weight": "220 lbs",
                "weight_loss": "Just started",
                "bmi_change": "35.8",
                "side_effects": "Moderate nausea, dietary counseling provided",
                "labs": "Baseline TSH 2.1, lipids normal",
                "next_steps": "Hold at 0.25mg one more week",
                "insurance": "Prior auth pending, using samples"
            }
        }
        
        patient_info = patients.get(patient_name.lower())
        if patient_info:
            return f"""
            Patient details for {patient_name.title()}.
            Medical record number: {patient_info['mrn']}
            Current medication: {patient_info['medication']}
            Starting weight: {patient_info['start_weight']}
            Current weight: {patient_info['current_weight']}
            Total weight loss: {patient_info['weight_loss']}
            BMI change: {patient_info['bmi_change']}
            Side effects: {patient_info['side_effects']}
            Lab results: {patient_info['labs']}
            Next steps: {patient_info['next_steps']}
            Insurance status: {patient_info['insurance']}
            """
        else:
            return f"No patient found with name: {patient_name}"


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext):
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }

    # Set up a voice AI pipeline using OpenAI, Cartesia, Deepgram, and the LiveKit turn detector
    session = AgentSession(
        # A Large Language Model (LLM) is your agent's brain, processing user input and generating a response
        # See all providers at https://docs.livekit.io/agents/integrations/llm/
        llm=openai.LLM(model="gpt-4o-mini"),
        # Speech-to-text (STT) is your agent's ears, turning the user's speech into text that the LLM can understand
        # See all providers at https://docs.livekit.io/agents/integrations/stt/
        stt=deepgram.STT(model="nova-3", language="multi"),
        # Text-to-speech (TTS) is your agent's voice, turning the LLM's text into speech that the user can hear
        # See all providers at https://docs.livekit.io/agents/integrations/tts/
        tts=cartesia.TTS(voice="6f84f4b8-58a2-430c-8c79-688dad597532"),
        # VAD and turn detection are used to determine when the user is speaking and when the agent should respond
        # See more at https://docs.livekit.io/agents/build/turns
        turn_detection=MultilingualModel(),
        vad=ctx.proc.userdata["vad"],
    )

    # To use a realtime model instead of a voice pipeline, use the following session setup instead:
    # session = AgentSession(
    #     # See all providers at https://docs.livekit.io/agents/integrations/realtime/
    #     llm=openai.realtime.RealtimeModel()
    # )

    # Metrics collection, to measure pipeline performance
    # For more information, see https://docs.livekit.io/agents/build/metrics/
    usage_collector = metrics.UsageCollector()

    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        metrics.log_metrics(ev.metrics)
        usage_collector.collect(ev.metrics)

    # Real-time conversation logging
    @session.on("user_input_transcribed")
    def on_user_transcript(ev):
        if ev.is_final:
            logger.info(f"👤 USER: {ev.transcript}")
        else:
            logger.info(f"👤 USER (partial): {ev.transcript}")

    @session.on("conversation_item_added")
    def on_conversation_item(ev):
        item = ev.item
        if hasattr(item, 'content') and hasattr(item, 'role'):
            logger.info(f"💬 {item.role.upper()}: {item.content}")

    @session.on("agent_state_changed")
    def on_agent_state(ev):
        # Log the state if it exists
        if hasattr(ev, 'state'):
            logger.info(f"🤖 AGENT STATE: {ev.state}")
        else:
            logger.info(f"🤖 AGENT STATE CHANGED: {ev}")

    @session.on("user_state_changed")
    def on_user_state(ev):
        # Log the state if it exists
        if hasattr(ev, 'state'):
            logger.info(f"👤 USER STATE: {ev.state}")
        else:
            logger.info(f"👤 USER STATE CHANGED: {ev}")

    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Usage: {summary}")

    ctx.add_shutdown_callback(log_usage)

    # # Add a virtual avatar to the session, if desired
    # # For other providers, see https://docs.livekit.io/agents/integrations/avatar/
    # avatar = hedra.AvatarSession(
    #   avatar_id="...",  # See https://docs.livekit.io/agents/integrations/avatar/hedra
    # )
    # # Start the avatar and wait for it to join
    # await avatar.start(session, room=ctx.room)

    # Start the session, which initializes the voice pipeline and warms up the models
    await session.start(
        agent=Assistant(),
        room=ctx.room,
        room_input_options=RoomInputOptions(
            # LiveKit Cloud enhanced noise cancellation
            # - If self-hosting, omit this parameter
            # - For telephony applications, use `BVCTelephony` for best results
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )

    # Join the room and connect to the user
    await ctx.connect()


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))
