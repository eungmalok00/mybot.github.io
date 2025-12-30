# bot.py
import os
import logging
import asyncio
from typing import Optional
from datetime import datetime
import aiohttp
from telegram import Update, InputFile
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from werkzeug.utils import secure_filename
import uuid
import whisper
from datetime import timedelta
import warnings

warnings.filterwarnings("ignore")

# Bot Configuration
BOT_TOKEN = "7638697613:AAHweT61kMgupTD3flLheNLx-DbkEDj5mtk"  # Replace with your bot token
FLASK_APP_URL = "http://localhost:5000"  # Change to your Flask app URL if hosted elsewhere

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Create upload directory
UPLOAD_FOLDER = 'telegram_uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Allowed file extensions
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm', 'm4v', 'mpg', 'mpeg'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def time_format(seconds):
    """Convert seconds to SRT time format"""
    td = timedelta(seconds=seconds)
    hours = td.seconds // 3600
    minutes = (td.seconds % 3600) // 60
    seconds = td.seconds % 60
    milliseconds = td.microseconds // 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

async def transcribe_video(video_path, language='en'):
    """
    Transcribe video using Whisper model
    language: 'en' for English, 'km' for Khmer
    """
    whisper_lang = 'en' if language == 'en' else 'km'
    
    # Load Whisper model
    model = whisper.load_model("small")
    
    # Transcribe with word-level timestamps
    result = model.transcribe(
        video_path, 
        language=whisper_lang,
        word_timestamps=True,
        verbose=False,
        fp16=False
    )
    
    segments = result["segments"]
    
    # Refine timing
    for segment in segments:
        if segment['start'] < 0:
            segment['start'] = 0
        if segment['end'] <= segment['start']:
            segment['end'] = segment['start'] + 1
    
    return segments

def create_srt(segments, output_path):
    """Create SRT file from transcription segments"""
    with open(output_path, 'w', encoding='utf-8') as f:
        for i, segment in enumerate(segments, 1):
            start_time = time_format(segment['start'])
            end_time = time_format(segment['end'])
            text = segment['text'].strip()
            text = text.replace('...', '…').replace('..', '.')
            
            f.write(f"{i}\n")
            f.write(f"{start_time} --> {end_time}\n")
            f.write(f"{text}\n\n")
    
    return output_path

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a welcome message when the command /start is issued."""
    welcome_text = """
🎬 *Video to SRT Converter Bot*

I can convert video files to SRT subtitle files with automatic transcription!

✨ *Features:*
• Support for MP4, AVI, MOV, MKV, and other video formats
• Automatic speech recognition
• Generate timed subtitles (SRT format)
• English and Khmer language support

📁 *How to use:*
1. Send me a video file
2. I'll process it and generate SRT subtitles
3. Download the SRT file

Or use /convert command with language option:
/convert en - for English subtitles
/convert km - for Khmer subtitles

📝 *Commands:*
/start - Show this message
/help - Show help information
/convert [language] - Set language for conversion (en/km)
/languages - Show available languages
/status - Check bot status

⚠️ *Note:* Maximum file size is 50MB (Telegram limitation)
    """
    await update.message.reply_text(welcome_text, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send help message."""
    help_text = """
🤖 *Help - Video to SRT Converter*

*Available Commands:*
/start - Welcome message
/help - This help message
/languages - Show supported languages
/convert [language] - Set language (en/km)
/status - Bot status

*Usage:*
1. Send a video file directly
2. Or use /convert en then send video

*Supported Languages:*
• 🇺🇸 English (en)
• 🇰🇭 Khmer (km)

*Supported Video Formats:*
MP4, AVI, MOV, MKV, WMV, FLV, WEBM, M4V, MPG, MPEG

*Tips:*
• For better accuracy, use clear audio
• Processing time depends on video length
• SRT files are compatible with most video players
    """
    await update.message.reply_text(help_text, parse_mode='Markdown')

async def languages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show available languages."""
    languages_text = """
🌐 *Supported Languages:*

*🇺🇸 English (en)*
• Code: `en`
• Command: `/convert en`
• Best for English content

*🇰🇭 Khmer (km)*
• Code: `km`
• Command: `/convert km`
• Best for Khmer/Cambodian content

*How to use:*
1. Set language: `/convert en`
2. Send video file
3. Receive SRT subtitles

*Default:* English (en)
    """
    await update.message.reply_text(languages_text, parse_mode='Markdown')

async def set_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set language for conversion."""
    user_id = update.effective_user.id
    
    if context.args:
        language = context.args[0].lower()
        if language in ['en', 'km']:
            context.user_data['language'] = language
            lang_name = 'English' if language == 'en' else 'Khmer'
            await update.message.reply_text(
                f"✅ Language set to *{lang_name}* ({language})\n\nNow send me a video file to convert!",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ Invalid language code. Use:\n• `en` for English\n• `km` for Khmer\n\nExample: `/convert en`",
                parse_mode='Markdown'
            )
    else:
        # Show current language if no argument
        current_lang = context.user_data.get('language', 'en')
        lang_name = 'English' if current_lang == 'en' else 'Khmer'
        await update.message.reply_text(
            f"🌐 *Current language:* {lang_name} ({current_lang})\n\n"
            f"To change language:\n`/convert en` - for English\n`/convert km` - for Khmer",
            parse_mode='Markdown'
        )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check bot status."""
    status_text = """
✅ *Bot Status: Online*

*System Information:*
• Bot: Video to SRT Converter
• Version: 1.0
• Status: Operational
• Upload folder: Ready

*Features:*
• Video to SRT conversion
• Automatic transcription
• Multi-language support
• Timed subtitles

*Usage Statistics:*
• Users: Active
• Processing: Ready
• Storage: Available

Need help? Use /help command
    """
    await update.message.reply_text(status_text, parse_mode='Markdown')

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle video files sent by users."""
    user = update.effective_user
    message = update.message
    
    # Check if message contains video
    if message.video:
        file = await message.video.get_file()
        file_ext = "mp4"
        original_filename = f"video_{message.video.file_id}.mp4"
    elif message.document:
        file = await message.document.get_file()
        original_filename = message.document.file_name
        file_ext = original_filename.rsplit('.', 1)[-1].lower() if '.' in original_filename else ''
        
        # Check if it's a video file
        if file_ext not in ALLOWED_EXTENSIONS:
            await message.reply_text(
                f"❌ Unsupported file format. Please send a video file.\n"
                f"Supported formats: {', '.join(ALLOWED_EXTENSIONS)}"
            )
            return
    else:
        return
    
    # Get language from user data or default to English
    language = context.user_data.get('language', 'en')
    lang_name = 'English' if language == 'en' else 'Khmer'
    
    # Send processing message
    processing_msg = await message.reply_text(
        f"⏳ Processing your video...\n"
        f"• Language: {lang_name}\n"
        f"• Format: {file_ext.upper()}\n"
        f"• Please wait..."
    )
    
    try:
        # Generate unique filename
        file_id = str(uuid.uuid4())[:8]
        safe_filename = secure_filename(original_filename)
        video_path = os.path.join(UPLOAD_FOLDER, f"{file_id}_{safe_filename}")
        srt_filename = f"{os.path.splitext(safe_filename)[0]}_{language}.srt"
        srt_path = os.path.join(UPLOAD_FOLDER, f"{file_id}_{srt_filename}")
        
        # Download video file
        await file.download_to_drive(video_path)
        
        # Update status
        await processing_msg.edit_text("🎬 Video downloaded. Starting transcription...")
        
        # Transcribe video
        segments = await transcribe_video(video_path, language)
        
        # Update status
        await processing_msg.edit_text("📝 Creating SRT subtitles...")
        
        # Create SRT file
        create_srt(segments, srt_path)
        
        # Calculate statistics
        total_duration = segments[-1]['end'] if segments else 0
        subtitle_count = len(segments)
        
        # Update status
        await processing_msg.edit_text("✅ Processing complete! Sending SRT file...")
        
        # Send SRT file
        with open(srt_path, 'rb') as srt_file:
            await message.reply_document(
                document=InputFile(srt_file, filename=srt_filename),
                caption=(
                    f"✅ *Subtitles Generated Successfully!*\n\n"
                    f"📄 *File:* {srt_filename}\n"
                    f"🌐 *Language:* {lang_name}\n"
                    f"⏱️ *Duration:* {total_duration:.1f} seconds\n"
                    f"📝 *Subtitles:* {subtitle_count} segments\n\n"
                    f"✨ *Usage:*\n"
                    f"1. Download this SRT file\n"
                    f"2. Rename to match your video file\n"
                    f"3. Place in same folder as video\n"
                    f"4. Play video with subtitles enabled\n\n"
                    f"🔧 *Need to convert another video?*\n"
                    f"Just send another video file!"
                ),
                parse_mode='Markdown'
            )
        
        # Cleanup
        if os.path.exists(video_path):
            os.remove(video_path)
        if os.path.exists(srt_path):
            os.remove(srt_path)
        
        # Delete processing message
        await processing_msg.delete()
        
    except Exception as e:
        logger.error(f"Error processing video: {e}")
        
        # Cleanup on error
        for path in [video_path, srt_path]:
            if 'path' in locals() and os.path.exists(path):
                os.remove(path)
        
        # Send error message
        error_msg = (
            f"❌ *Conversion Failed*\n\n"
            f"Error: {str(e)}\n\n"
            f"⚠️ *Possible issues:*\n"
            f"• Video too long\n"
            f"• Audio not clear\n"
            f"• Unsupported format\n\n"
            f"Please try again with a different video."
        )
        
        if 'processing_msg' in locals():
            await processing_msg.edit_text(error_msg, parse_mode='Markdown')
        else:
            await message.reply_text(error_msg, parse_mode='Markdown')

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages."""
    text = update.message.text
    
    if text.startswith('/'):
        # Unknown command
        await update.message.reply_text(
            "🤔 Unknown command. Use /help to see available commands."
        )
    else:
        # General text
        await update.message.reply_text(
            "👋 Send me a video file to convert to SRT subtitles!\n\n"
            "Use /help for instructions or /convert to set language."
        )

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors."""
    logger.error(f"Update {update} caused error {context.error}")
    
    if update and update.effective_message:
        await update.effective_message.reply_text(
            "❌ An error occurred. Please try again later or contact support."
        )

def main():
    """Start the bot."""
    # Create the Application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("languages", languages))
    application.add_handler(CommandHandler("convert", set_language))
    application.add_handler(CommandHandler("status", status))
    
    # Add message handlers
    application.add_handler(MessageHandler(filters.VIDEO, handle_video))
    application.add_handler(MessageHandler(filters.Document.VIDEO, handle_video))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start the bot
    print("🤖 Bot starting...")
    print("Press Ctrl+C to stop")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()