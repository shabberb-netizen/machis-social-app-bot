import os
import io
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
from google import genai
from google.genai import types

TELEGRAM_BOT_TOKEN = "9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4"

bot = Bot(token="9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4")
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Hello! I am your bot. How can I help you today?")
 
@dp.message()
async def cmd_start(message: types.Message):
     if not message.text:
         return
     try:
      response = client.models.generate_content (
          model="gemini-3.5-flash-lite",
          contents=message.text,
      )
      await message.answer(response.text or "No response generated.") 
     except Exception as e:
       await message.answer(f"Sorry, an error occurred:{e}")

async def main():
 await dp.start_polling(bot)

if __name__== "__main__":
  asyncio.run(main())
