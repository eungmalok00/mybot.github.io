#!/bin/bash
# start.sh

# Start Flask app in background
python app.py &

# Start Telegram bot
python bot.py