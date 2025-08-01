import os
import logging
import httpx
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from livekit.agents.llm import function_tool

logger = logging.getLogger("healthie_appointments")

# Healthie API configuration
# Using sandbox endpoint based on the gh_sbox_ prefix in the API key
HEALTHIE_API_URL = "https://staging-api.gethealthie.com/graphql"  # Try staging endpoint
# HEALTHIE_API_URL = "https://api.gethealthie.com/graphql"  # Production endpoint
# Use the API key from environment or the one you provided
HEALTHIE_API_KEY = os.getenv("HEALTHIE_API_KEY")

# Log if API key is loaded
if HEALTHIE_API_KEY:
    logger.info(f"Healthie API key loaded successfully (starts with: {HEALTHIE_API_KEY[:10]}...)")
else:
    logger.error("HEALTHIE_API_KEY not found in environment variables!")


async def execute_graphql(query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Execute a GraphQL query against Healthie API"""
    if not HEALTHIE_API_KEY:
        raise Exception("HEALTHIE_API_KEY is not set. Please check your .env.local file.")
    
    headers = {
        "Authorization": f"Basic {HEALTHIE_API_KEY}",
        "AuthorizationSource": "API",
        "Content-Type": "application/json"
    }
    
    # Log the request for debugging (without exposing the full API key)
    logger.debug(f"Making GraphQL request with API key starting with: {HEALTHIE_API_KEY[:10]}...")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            HEALTHIE_API_URL,
            json={"query": query, "variables": variables or {}},
            headers=headers
        )
        
        if response.status_code != 200:
            logger.error(f"GraphQL request failed: {response.status_code} - {response.text}")
            logger.error(f"Headers sent: {headers}")
            raise Exception(f"GraphQL request failed: {response.status_code}")
        
        data = response.json()
        if "errors" in data:
            logger.error(f"GraphQL errors: {data['errors']}")
            # Check if it's an authentication error
            for error in data['errors']:
                if 'API Key is Invalid' in error.get('message', ''):
                    logger.error("API Key authentication failed. Please check:")
                    logger.error("1. Your API key is valid and not expired")
                    logger.error("2. The API key format is correct")
                    logger.error("3. You may need to include a shard authorization header")
            raise Exception(f"GraphQL errors: {data['errors']}")
        
        return data.get("data", {})


class HealthieAppointments:
    """Function tools for Healthie appointment management"""
    
    @function_tool
    async def create_client(
        self,
        first_name: str,
        last_name: str,
        email: Optional[str] = None,
        phone_number: Optional[str] = None,
        date_of_birth: Optional[str] = None,
        gender: Optional[str] = None
    ):
        """Create a new client/patient in Healthie.
        
        Args:
            first_name: Client's first name
            last_name: Client's last name
            email: Client's email address (optional)
            phone_number: Client's phone number (optional)
            date_of_birth: Date of birth in YYYY-MM-DD format (optional)
            gender: Gender (Male, Female, Other) (optional)
        
        Returns the new client's ID and details.
        """
        logger.info(f"Creating new client: {first_name} {last_name}")
        
        mutation = """
        mutation CreateClient($input: CreateClientInput!) {
            createClient(input: $input) {
                client {
                    id
                    first_name
                    last_name
                    email
                    phone_number
                    dob
                }
                messages {
                    field
                    message
                }
            }
        }
        """
        
        # Build the input object
        input_data = {
            "first_name": first_name,
            "last_name": last_name
        }
        
        if email:
            input_data["email"] = email
        if phone_number:
            input_data["phone_number"] = phone_number
        if date_of_birth:
            input_data["dob"] = date_of_birth
        if gender:
            input_data["gender"] = gender
        
        try:
            result = await execute_graphql(mutation, {"input": input_data})
            
            if result.get("createClient", {}).get("client"):
                client = result["createClient"]["client"]
                return f"""Successfully created new client:
                Name: {client['first_name']} {client['last_name']}
                ID: {client['id']}
                Email: {client.get('email', 'Not provided')}
                Phone: {client.get('phone_number', 'Not provided')}
                DOB: {client.get('dob', 'Not provided')}
                
                You can now schedule appointments for this client using ID: {client['id']}"""
            else:
                messages = result.get("createClient", {}).get("messages", [])
                if messages:
                    errors = [f"{m['field']}: {m['message']}" for m in messages]
                    return f"Failed to create client. Errors: {', '.join(errors)}"
                return "Failed to create client - no data returned"
                
        except Exception as e:
            logger.error(f"Error creating client: {e}")
            return f"Failed to create client: {str(e)}"
    
    @function_tool
    async def search_clients_by_name(
        self,
        client_name: str
    ):
        """Search for clients/patients by name to get their user ID.
        
        Args:
            client_name: The client's name to search for (e.g., "John Smith" or just "John")
        
        Returns a list of matching clients with their IDs and details.
        """
        logger.info(f"Searching for clients with name: {client_name}")
        
        query = """
        query SearchClients($keywords: String!) {
            users(keywords: $keywords) {
                id
                first_name
                last_name
                legal_name
                email
                phone_number
                dob
            }
        }
        """
        
        try:
            result = await execute_graphql(query, {"keywords": client_name})
            users = result.get("users", [])
            
            if not users:
                return f"No clients found matching '{client_name}'."
            
            response = f"Found {len(users)} client(s) matching '{client_name}':\n\n"
            for user in users:
                full_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
                if user.get('legal_name'):
                    full_name = f"{full_name} (Legal: {user['legal_name']})"
                
                response += f"Client name: {full_name}\n"
                response += f"  ID: {user['id']}\n"
                response += f"  Email: {user.get('email', 'Not provided')}\n"
                response += f"  Phone: {user.get('phone_number', 'Not provided')}\n"
                response += f"  Date of birth: {user.get('dob', 'Not provided')}\n\n"
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error searching for clients: {e}")
            return f"Failed to search for clients: {str(e)}"
    
    @function_tool
    async def list_appointment_types(self):
        """List all available appointment types in the system.
        
        Returns information about appointment types including:
        - ID
        - Name
        - Duration (in minutes)
        - Availability
        """
        logger.info("Listing appointment types")
        
        query = """
        query ListAppointmentTypes {
            appointmentTypes {
                id
                name
                is_group
                available_contact_types
            }
        }
        """
        
        try:
            result = await execute_graphql(query)
            types = result.get("appointmentTypes", [])
            
            if not types:
                return "No appointment types found in the system."
            
            response = "Available appointment types:\n\n"
            for i, apt_type in enumerate(types, 1):
                response += f"Type {i}: {apt_type['name']} with ID {apt_type['id']}\n"
                response += f"  Group appointment: {'Yes' if apt_type.get('is_group') else 'No'}\n"
                if apt_type.get('available_contact_types'):
                    response += f"  Contact types: {', '.join(apt_type['available_contact_types'])}\n"
                response += "\n"
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error listing appointment types: {e}")
            return f"Failed to list appointment types: {str(e)}"
    
    @function_tool
    async def create_appointment(
        self,
        user_id: str,
        appointment_type_id: str,
        date: str,
        time: str,
        contact_type: str = "Phone Call",
        other_party_id: Optional[str] = None,
        timezone: str = "America/New_York"
    ):
        """Create a new appointment for an existing client.
        
        Args:
            user_id: The client's user ID (get this using search_clients_by_name)
            appointment_type_id: The appointment type ID (use list_appointment_types to find)
            date: Appointment date in YYYY-MM-DD format
            time: Appointment time in HH:MM format (24-hour)
            contact_type: How the appointment will be conducted (e.g., "Phone Call", "Video Call", "In Person")
            other_party_id: Provider ID (optional, defaults to authenticated user)
            timezone: Timezone for the appointment (default: America/New_York for EDT/EST)
        """
        logger.info(f"Creating appointment for user {user_id} on {date} at {time} in {timezone}")
        
        # Parse the datetime in the specified timezone
        dt = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
        dt_with_tz = dt.replace(tzinfo=ZoneInfo(timezone))
        
        # Convert to UTC for the API (assuming Healthie API expects UTC)
        dt_utc = dt_with_tz.astimezone(ZoneInfo("UTC"))
        
        # Format for the API
        datetime_str = dt_utc.strftime("%Y-%m-%dT%H:%M:%S")
        
        logger.info(f"Converted {date} {time} {timezone} to UTC: {datetime_str}")
        
        mutation = """
        mutation CreateAppointment(
            $user_id: String
            $appointment_type_id: String
            $contact_type: String
            $other_party_id: String
            $datetime: String
        ) {
            createAppointment(
                input: {
                    user_id: $user_id
                    appointment_type_id: $appointment_type_id
                    contact_type: $contact_type
                    other_party_id: $other_party_id
                    datetime: $datetime
                }
            ) {
                appointment {
                    id
                    date
                    contact_type
                    pm_status
                    provider {
                        id
                        full_name
                    }
                    user {
                        id
                        full_name
                    }
                    appointment_type {
                        id
                        name
                    }
                }
                messages {
                    field
                    message
                }
            }
        }
        """
        
        variables = {
            "user_id": user_id,
            "appointment_type_id": appointment_type_id,
            "datetime": datetime_str,
            "contact_type": contact_type
        }
        
        if other_party_id:
            variables["other_party_id"] = other_party_id
        
        try:
            result = await execute_graphql(mutation, variables)
            
            if result.get("createAppointment", {}).get("appointment"):
                apt = result["createAppointment"]["appointment"]
                return f"""Successfully created appointment:
                Client: {apt['user']['full_name']}
                Type: {apt['appointment_type']['name']}
                Date: {apt['date']}
                Contact Type: {apt['contact_type']}
                Provider: {apt.get('provider', {}).get('full_name', 'Default provider')}
                ID: {apt['id']}"""
            else:
                messages = result.get("createAppointment", {}).get("messages", [])
                errors = [f"{m['field']}: {m['message']}" for m in messages]
                return f"Failed to create appointment. Errors: {', '.join(errors)}"
                
        except Exception as e:
            logger.error(f"Error creating appointment: {e}")
            return f"Failed to create appointment: {str(e)}"
    
    @function_tool
    async def list_appointments(
        self,
        client_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 10
    ):
        """List appointments with optional filters.
        
        Args:
            client_id: Filter by specific client ID (optional)
            start_date: Filter appointments after this date YYYY-MM-DD (optional)
            end_date: Filter appointments before this date YYYY-MM-DD (optional)
            status: Filter by status: scheduled, occurred, cancelled (optional)
            limit: Maximum number of appointments to return (default: 10)
        """
        logger.info(f"Listing appointments with filters: client={client_id}, dates={start_date} to {end_date}")
        
        query = """
        query ListAppointments($client_id: ID, $start_date: String, $end_date: String, $status: String, $limit: Int) {
            appointments(
                client_id: $client_id,
                start_date: $start_date,
                end_date: $end_date,
                status: $status,
                limit: $limit,
                order_by: "date",
                order: "desc"
            ) {
                id
                date
                start_time
                end_time
                status
                appointment_type {
                    name
                }
                attendee {
                    id
                    full_name
                }
                provider {
                    id
                    full_name
                }
            }
        }
        """
        
        variables = {
            "limit": limit
        }
        
        if client_id:
            variables["client_id"] = client_id
        if start_date:
            variables["start_date"] = start_date
        if end_date:
            variables["end_date"] = end_date
        if status:
            variables["status"] = status
        
        try:
            result = await execute_graphql(query, variables)
            appointments = result.get("appointments", [])
            
            if not appointments:
                return "No appointments found matching the criteria."
            
            response = f"Found {len(appointments)} appointment(s):\n\n"
            for i, apt in enumerate(appointments, 1):
                response += f"Appointment {i}: {apt['appointment_type']['name']} with {apt['attendee']['full_name']}\n"
                response += f"  Date: {apt['date']}\n"
                response += f"  Time: {apt['start_time']} to {apt['end_time']}\n"
                response += f"  Status: {apt['status']}\n"
                response += f"  Provider: {apt.get('provider', {}).get('full_name', 'Not assigned')}\n"
                response += f"  ID: {apt['id']}\n\n"
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error listing appointments: {e}")
            return f"Failed to list appointments: {str(e)}"
    
    @function_tool
    async def update_appointment(
        self,
        appointment_id: str,
        status: Optional[str] = None,
        date: Optional[str] = None,
        time: Optional[str] = None,
        notes: Optional[str] = None
    ):
        """Update an existing appointment.
        
        Args:
            appointment_id: The appointment ID to update
            status: New status: scheduled, occurred, cancelled (optional)
            date: New date in YYYY-MM-DD format (optional)
            time: New time in HH:MM format (optional)
            notes: Updated notes (optional)
        """
        logger.info(f"Updating appointment {appointment_id}")
        
        mutation = """
        mutation UpdateAppointment($id: ID!, $input: UpdateAppointmentInput!) {
            updateAppointment(id: $id, input: $input) {
                appointment {
                    id
                    date
                    start_time
                    end_time
                    status
                    appointment_type {
                        name
                    }
                    attendee {
                        full_name
                    }
                }
                messages {
                    field
                    message
                }
            }
        }
        """
        
        variables = {
            "id": appointment_id,
            "input": {}
        }
        
        if status:
            variables["input"]["status"] = status
        if date and time:
            variables["input"]["datetime"] = f"{date}T{time}:00"
        if notes:
            variables["input"]["notes"] = notes
        
        if not variables["input"]:
            return "No updates provided. Please specify at least one field to update."
        
        try:
            result = await execute_graphql(mutation, variables)
            
            if result.get("updateAppointment", {}).get("appointment"):
                apt = result["updateAppointment"]["appointment"]
                return f"""Successfully updated appointment:
                Client: {apt['attendee']['full_name']}
                Type: {apt['appointment_type']['name']}
                Date: {apt['date']}
                Time: {apt['start_time']} - {apt['end_time']}
                Status: {apt['status']}"""
            else:
                messages = result.get("updateAppointment", {}).get("messages", [])
                errors = [f"{m['field']}: {m['message']}" for m in messages]
                return f"Failed to update appointment. Errors: {', '.join(errors)}"
                
        except Exception as e:
            logger.error(f"Error updating appointment: {e}")
            return f"Failed to update appointment: {str(e)}"
    
    # Note: availableSlots query not available in sandbox API
    # @function_tool
    async def get_available_slots(
        self,
        provider_id: str,
        appointment_type_id: str,
        date: str,
        timezone: str = "America/New_York"
    ):
        """Get available time slots for a specific provider and appointment type.
        
        Args:
            provider_id: The provider's ID
            appointment_type_id: The appointment type ID
            date: Date to check availability in YYYY-MM-DD format
            timezone: Timezone for the slots (default: America/New_York)
        """
        logger.info(f"Getting available slots for provider {provider_id} on {date}")
        
        query = """
        query GetAvailableSlots($provider_id: ID!, $appointment_type_id: ID!, $date: String!, $timezone: String!) {
            availableSlots(
                provider_id: $provider_id,
                appointment_type_id: $appointment_type_id,
                date: $date,
                timezone: $timezone
            ) {
                start_time
                end_time
            }
        }
        """
        
        variables = {
            "provider_id": provider_id,
            "appointment_type_id": appointment_type_id,
            "date": date,
            "timezone": timezone
        }
        
        try:
            result = await execute_graphql(query, variables)
            slots = result.get("availableSlots", [])
            
            if not slots:
                return f"No available slots found for {date}."
            
            response = f"Available slots on {date}:\n\n"
            for i, slot in enumerate(slots, 1):
                response += f"Slot {i}: {slot['start_time']} to {slot['end_time']}\n"
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error getting available slots: {e}")
            return f"Failed to get available slots: {str(e)}"