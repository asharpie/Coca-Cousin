import os
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(usecwd=True))


class Settings:
    PROJECT_NAME: str = "Coca-Cola World Cup AI Command Center"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./command_center.db")

    # API Keys (optional — demo works without them)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    TWITTER_BEARER_TOKEN: str = os.getenv("TWITTER_BEARER_TOKEN", "")
    EBAY_APP_ID: str = os.getenv("EBAY_APP_ID", "")
    SECURITYTRAILS_API_KEY: str = os.getenv("SECURITYTRAILS_API_KEY", "")
    VIRUSTOTAL_API_KEY: str = os.getenv("VIRUSTOTAL_API_KEY", "")

    # Demo mode — uses realistic mock data when API keys aren't set
    DEMO_MODE: bool = os.getenv("DEMO_MODE", "true").lower() == "true"

    # CORS
    CORS_ORIGINS: list = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ]

    def __init__(self):
        # In production (Vercel), allow the deployed domain
        vercel_url = os.getenv("VERCEL_URL")
        if vercel_url:
            self.CORS_ORIGINS += [
                f"https://{vercel_url}",
                "https://*.vercel.app",
            ]
        # Also allow any explicit FRONTEND_URL override
        frontend_url = os.getenv("FRONTEND_URL")
        if frontend_url:
            self.CORS_ORIGINS.append(frontend_url)

    # Stadium cities for geo-filtering
    STADIUM_CITIES = [
        {"city": "Dallas", "state": "TX", "stadium": "AT&T Stadium", "lat": 32.7473, "lng": -97.0945},
        {"city": "Los Angeles", "state": "CA", "stadium": "SoFi Stadium", "lat": 33.9535, "lng": -118.3392},
        {"city": "Miami", "state": "FL", "stadium": "Hard Rock Stadium", "lat": 25.9580, "lng": -80.2389},
        {"city": "New York", "state": "NJ", "stadium": "MetLife Stadium", "lat": 40.8128, "lng": -74.0742},
        {"city": "Houston", "state": "TX", "stadium": "NRG Stadium", "lat": 29.6847, "lng": -95.4107},
        {"city": "Atlanta", "state": "GA", "stadium": "Mercedes-Benz Stadium", "lat": 33.7553, "lng": -84.4006},
        {"city": "Philadelphia", "state": "PA", "stadium": "Lincoln Financial Field", "lat": 39.9008, "lng": -75.1675},
        {"city": "Seattle", "state": "WA", "stadium": "Lumen Field", "lat": 47.5952, "lng": -122.3316},
        {"city": "San Francisco", "state": "CA", "stadium": "Levi's Stadium", "lat": 37.4033, "lng": -121.9694},
        {"city": "Kansas City", "state": "MO", "stadium": "Arrowhead Stadium", "lat": 39.0489, "lng": -94.4839},
        {"city": "Boston", "state": "MA", "stadium": "Gillette Stadium", "lat": 42.0909, "lng": -71.2643},
        {"city": "Mexico City", "state": "MX", "stadium": "Estadio Azteca", "lat": 19.3029, "lng": -99.1505},
        {"city": "Guadalajara", "state": "MX", "stadium": "Estadio Akron", "lat": 20.6821, "lng": -103.4627},
        {"city": "Monterrey", "state": "MX", "stadium": "Estadio BBVA", "lat": 25.6698, "lng": -100.2454},
        {"city": "Toronto", "state": "CA", "stadium": "BMO Field", "lat": 43.6332, "lng": -79.4186},
        {"city": "Vancouver", "state": "CA", "stadium": "BC Place", "lat": 49.2768, "lng": -123.1118},
    ]


settings = Settings()
