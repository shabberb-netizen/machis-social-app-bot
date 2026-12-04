import asyncio
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from google import genai
client = genai.Client()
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

client = genai.Client()

@dp.message(Command("image"))
async def generate_image_handler(message: Message):
    prompt = message.text.replace("/image", "").strip()
    response = client.models.generate_content(
        model='imagen-3.0-generate-002',
        contents=prompt,
    )
    generated_image = response.generated_images[0]
    image_bytes = generated_image.image.image_bytes
    photo = FSInputFile(io.BytesIO(image_bytes), filename="image.jpg")
    await message.answer_photo(photo=photo)
