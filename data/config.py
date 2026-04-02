# from environs import Env
#
# # Теперь используем вместо библиотеки python-dotenv библиотеку environs
# env = Env()
# env.read_env()


from dotenv import load_dotenv

load_dotenv()
import os

BOT_TOKEN = os.getenv("BOT_TOKEN")  # Забираем значение типа str
ADMINS = [int(x) for x in os.getenv("ADMINS", "").split(",") if x]
# ADMINS = [os.getenv("ADMINS")]  # Тут у нас будет список из админов
IP = os.getenv("ip")  # Тоже str, но для айпи адреса хоста
DB_HOST = os.getenv('DB_HOST')
DB_PORT = int(os.getenv('DB_PORT'))
DB_NAME = os.getenv('DB_NAME')
DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')
