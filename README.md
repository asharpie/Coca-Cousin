# 🏆 Coca-Cola World Cup 2026 AI Command Center

**AI-powered brand protection platform for Coca-Cola's FIFA World Cup 2026 sponsorship.**

A full-stack prototype demonstrating four integrated AI modules for real-time brand protection: counterfeit detection, phishing domain monitoring, ambush marketing detection, and sentiment/crisis analysis — unified in an executive-ready command center dashboard.

---

## 🖥️ Screenshots

```
┌──────────────────────────────────────────────────────────────┐
│  COCA-COLA WORLD CUP AI COMMAND CENTER                       │
├───────────────┬──────────────┬────────────────────────────────┤
│ THREAT LEVEL  │ COUNTERFEITS │ SENTIMENT                      │
│   🟡 MEDIUM   │ 12 flagged   │ 72% positive (▼ 3%)            │
│               │ 1 removed    │ Trending: #CokeFIFA            │
├───────────────┴──────────────┴────────────────────────────────┤
│ PHISHING DOMAINS            │ AMBUSH MARKETING                │
│ 8 flagged                   │ 7 incidents detected            │
│ 1 takedown initiated        │ Pepsi ad flagged — Dallas       │
├─────────────────────────────┴─────────────────────────────────┤
│ LIVE MATCH FEED: USA vs Mexico — AT&T Stadium                 │
│ Social volume: 45K mentions/hr | Sentiment: 68% positive      │
│ ⚠ Spike in negative sentiment around halftime ad              │
└───────────────────────────────────────────────────────────────┘
```

---

## 📋 Four Modules

### Module 1: Counterfeit Merchandise Detection
- Scans eBay and Amazon for unauthorized Coca-Cola World Cup products
- AI computes image similarity against official product database
- Multi-factor risk scoring: price anomaly, seller reputation, trademark usage
- One-click DMCA takedown request generation

### Module 2: Fake Domain & Phishing Detection
- Monitors newly registered domains containing Coca-Cola/FIFA brand terms
- Typosquat detection using Levenshtein distance
- TLD risk analysis, WHOIS data, SSL checks
- AI content analysis identifying phishing and scam patterns

### Module 3: Ambush Marketing Detection
- Monitors Meta Ads, Twitter/X, Instagram, TikTok for competitor activity
- Detects Pepsi, Red Bull, Monster Energy ads in World Cup host cities
- NLP classifies whether content creates unauthorized brand association
- Evidence packaging with screenshots, timestamps, and reach metrics

### Module 4: Real-Time Sentiment & Crisis Monitoring
- Tracks social media conversation about Coca-Cola during the World Cup
- 72-hour sentiment trend visualization
- Automatic crisis detection when sentiment drops below threshold
- Live match feed with per-match sentiment analysis
- Trending topic tracking

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| **Frontend** | React 18, Tailwind CSS 3, Recharts, Lucide Icons |
| **Build** | Vite 5 |
| **AI/ML** | HuggingFace Transformers, CLIP, spaCy (ready for integration) |
| **APIs** | OpenAI, Anthropic, Twitter/X, eBay, SecurityTrails, VirusTotal (optional) |

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.10+** — [python.org](https://python.org)
- **Node.js 18+** — [nodejs.org](https://nodejs.org)

### Option A: One-Command Start (Recommended)

```bash
# Make the script executable and run it
chmod +x run.sh
./run.sh
```

This installs all dependencies and starts both servers automatically.

### Option B: Manual Start

**Terminal 1 — Backend:**
```bash
cd backend

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate       # macOS/Linux
# .\venv\Scripts\activate      # Windows

# Install dependencies
pip install -r requirements.txt

# Start the API server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 — Frontend:**
```bash
cd frontend

# Install dependencies
npm install

# Start the dev server
npm run dev
```

### Access the Application

| URL | Description |
|-----|-------------|
| **http://localhost:5173** | 🖥️ Command Center Dashboard |
| **http://localhost:8000** | ⚙️ Backend API |
| **http://localhost:8000/docs** | 📖 Interactive API Documentation (Swagger) |

---

## 📁 Project Structure

```
coca-cola-command-center/
├── backend/
│   ├── main.py                  # FastAPI application entry point
│   ├── config.py                # Configuration & settings
│   ├── database.py              # SQLAlchemy database setup
│   ├── models.py                # Database models (ORM)
│   ├── requirements.txt         # Python dependencies
│   ├── .env                     # Environment variables
│   ├── modules/
│   │   ├── counterfeit_detector.py   # Module 1: Counterfeit detection
│   │   ├── domain_monitor.py         # Module 2: Domain monitoring
│   │   ├── ambush_detector.py        # Module 3: Ambush marketing
│   │   └── sentiment_monitor.py      # Module 4: Sentiment analysis
│   └── routers/
│       ├── dashboard.py         # Unified dashboard API
│       ├── counterfeit.py       # Counterfeit API endpoints
│       ├── domains.py           # Domain monitoring endpoints
│       ├── ambush.py            # Ambush marketing endpoints
│       └── sentiment.py         # Sentiment monitoring endpoints
├── frontend/
│   ├── package.json
│   ├── vite.config.js
│   ├── tailwind.config.js
│   ├── index.html
│   └── src/
│       ├── main.jsx            # React entry point
│       ├── App.jsx             # Route configuration
│       ├── index.css           # Global styles + Tailwind
│       ├── api/
│       │   └── client.js       # API client (Axios)
│       ├── components/
│       │   ├── Layout.jsx      # App shell with sidebar navigation
│       │   ├── StatCard.jsx    # Reusable stat card
│       │   ├── ThreatLevel.jsx # Threat level indicator
│       │   ├── LiveMatchFeed.jsx  # Live match sentiment widget
│       │   └── Badges.jsx      # Risk/status badge components
│       ├── pages/
│       │   ├── Dashboard.jsx           # Main command center
│       │   ├── CounterfeitDetection.jsx # Module 1 detail page
│       │   ├── DomainMonitoring.jsx     # Module 2 detail page
│       │   ├── AmbushMarketing.jsx      # Module 3 detail page
│       │   └── SentimentMonitoring.jsx  # Module 4 detail page
│       └── utils/
│           └── helpers.js      # Utility functions
├── .env.example                # Template for environment variables
├── run.sh                      # One-command start script
├── start-backend.sh            # Backend-only start
├── start-frontend.sh           # Frontend-only start
└── README.md                   # This file
```

---

## 🔌 API Endpoints

### Dashboard
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/dashboard/overview` | Unified dashboard overview |

### Counterfeit Detection
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/counterfeit/listings` | All flagged counterfeits |
| GET | `/api/v1/counterfeit/summary` | Summary statistics |
| GET | `/api/v1/counterfeit/official-products` | Official product database |
| GET | `/api/v1/counterfeit/scan` | Trigger marketplace scan |
| POST | `/api/v1/counterfeit/takedown/{id}` | Generate takedown request |
| POST | `/api/v1/counterfeit/analyze` | Analyze a single product |

### Domain Monitoring
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/domains/flagged` | All flagged domains |
| GET | `/api/v1/domains/summary` | Summary statistics |
| GET | `/api/v1/domains/analyze?domain=` | Analyze a specific domain |
| GET | `/api/v1/domains/report/{id}` | Full investigation report |

### Ambush Marketing
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/ambush/incidents` | All detected incidents |
| GET | `/api/v1/ambush/summary` | Summary statistics |
| GET | `/api/v1/ambush/timeline` | Competitor activity timeline |
| POST | `/api/v1/ambush/analyze` | Analyze content for ambush |

### Sentiment Monitoring
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/sentiment/posts` | Recent posts with sentiment |
| GET | `/api/v1/sentiment/summary` | Summary statistics |
| GET | `/api/v1/sentiment/timeseries` | Sentiment trend data |
| GET | `/api/v1/sentiment/crisis` | Crisis detection check |
| GET | `/api/v1/sentiment/live-match` | Live match feed |
| GET | `/api/v1/sentiment/trending` | Trending topics |

---

## ⚙️ Configuration

### Demo Mode (Default)
The app runs in **demo mode** by default, using realistic simulated data. No API keys are required. This is ideal for pitching and demonstrations.

### Live Mode
To connect real APIs, copy `.env.example` to `backend/.env` and add your keys:

```bash
cp .env.example backend/.env
```

Then set `DEMO_MODE=false` and provide the relevant API keys.

| API | Purpose | Free Tier |
|-----|---------|-----------|
| OpenAI | CLIP embeddings, Vision API | $5 credit |
| Anthropic | Claude Vision, NLP analysis | $5 credit |
| Twitter/X | Real-time sentiment streaming | Free basic tier |
| eBay Browse | Marketplace product scraping | Free |
| SecurityTrails | Domain intelligence | 50 queries/mo |
| VirusTotal | Domain malware scanning | 500 lookups/day |
| Meta Ad Library | Competitor ad monitoring | Free, public |

---

## 🎯 Demo Walkthrough

1. **Command Center Dashboard** — Overview of all four modules with threat level, key metrics, sentiment chart, and live match feed
2. **Counterfeits** — Browse 12 flagged listings across eBay and Amazon. Click any listing to see risk flags, seller info, and image match. Generate a takedown request with one click
3. **Domains** — Review 8 flagged phishing domains with typosquat detection, SSL status, and AI content analysis. Generate full investigation reports
4. **Ambush Marketing** — View 7 competitor incidents from Pepsi, Red Bull, Monster Energy, and Dr Pepper across Meta Ads, Twitter/X, Instagram, TikTok, and outdoor advertising
5. **Sentiment** — Real-time sentiment monitoring with 72-hour trend, crisis detection, trending topics, and post-by-post sentiment analysis

---

## 📄 License

This is a prototype / demonstration project. Not intended for production use.

Built for educational and pitch presentation purposes.
