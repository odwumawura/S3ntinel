# S3ntinel: Installation & Setup Guide
**Step-by-Step Instructions for Windows, macOS, and Linux**

---

## Prerequisites
Before installing, ensure you have these two tools installed on your computer:
1. **Python (version 3.11 or higher):** Download from [python.org](https://www.python.org/downloads/). *(Windows: Be sure to check "Add Python to PATH" during installation).*
2. **Node.js (version 20 or higher):** Download the LTS version from [nodejs.org](https://nodejs.org/).

---

## Path A: 1-Click Setup on Windows (Easiest)

If you are using Windows:

1. **Download / Clone the Repository:**
   ```powershell
   git clone https://github.com/odwumawura/S3ntinel.git
   cd S3ntinel
   ```
2. **Launch S3ntinel:**
   Double-click **`run_s3ntinel.bat`** in the project folder.
   * It automatically builds the Python environment, installs dependencies, boots the REST API bridge (port 8000), starts the background market daemon, and launches the web terminal (port 3000).
   * Your default web browser will automatically open to `http://localhost:3000`.
3. **Shutting Down:**
   Double-click **`stop_s3ntinel.bat`** or close the terminal window.

---

## Path B: Manual Setup (Windows, macOS, or Linux)

If you prefer using the command line or are on Mac/Linux:

### 1. Setup the Python Engine
```bash
# Navigate to the engine directory
cd S3ntinel/engine

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate       # On Windows: .\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment (Optional)
```bash
cp .env.example .env
```
*Note: S3ntinel runs immediately with **zero API keys** using its built-in rule-based Mock Brain and free public feeds.*

### 3. Verify System Health
Run the automated test suite to ensure all 13 quantitative and risk checks pass:
```bash
PYTHONPATH=. python -m unittest discover -s tests
```

### 4. Start the S3ntinel Background Services
```bash
# Terminal 1: Start the REST API Bridge (port 8000)
PYTHONPATH=. python s3ntinel/api.py

# Terminal 2: Start the Background Hourly Daemon
PYTHONPATH=. python s3ntinel/daemon.py --interval 3600
```

### 5. Setup & Launch the Web Dashboard
```bash
# Open a new terminal and navigate to the dashboard directory
cd S3ntinel/dashboard

# Install web packages
npm install

# Start the local terminal preview
npm run dev
```
Open your browser to `http://localhost:3000`.

---

## Optional: Connecting DeepSeek & Telegram

### A. Connect Your Real DeepSeek Brain
1. Get an API key from [platform.deepseek.com](https://platform.deepseek.com/).
2. Open your `engine/.env` file and set:
   ```env
   LLM_PROVIDER=deepseek
   LLM_API_KEY=sk-your-real-key-here
   ```
3. Verify the connection with one command:
   ```bash
   python test_brain.py
   ```

### B. Connect Real-Time Telegram Alerts
1. Message `@BotFather` on Telegram to create a bot and get your **Bot Token**.
2. Message `@userinfobot` to get your numeric **Chat ID**.
3. In `engine/.env`, add:
   ```env
   TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
   TELEGRAM_CHAT_ID=your_numeric_chat_id_here
   ```
4. S3ntinel will now buzz your phone whenever a breakout occurs or a macro contradiction triggers.
