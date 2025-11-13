from Jarvis import JarvisAssistant
import re
import os
import random
import pprint
import datetime
import requests
import sys
import threading
import time

# Установим путь к плагинам PyQt5
plugin_path = os.path.join(sys.prefix, "Lib", "site-packages", "PyQt5", "Qt5", "plugins")
os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = plugin_path

print("Плагины Qt:", plugin_path)
print("qwindows.dll:", os.path.exists(os.path.join(plugin_path, "platforms", "qwindows.dll")))
import urllib.parse  
import pyjokes
# import time # Импортирован выше
import pyautogui
import pywhatkit
import wolframalpha
from PIL import Image
from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtCore import QTimer, QTime, QDate, Qt, QThread, pyqtSignal
from PyQt5.QtGui import QMovie
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *
from PyQt5.uic import loadUiType
from Jarvis.features.gui import Ui_MainWindow
from Jarvis.config import config
from gtts import gTTS
from pydub import AudioSegment
from pydub.playback import play

# Импорт Gemini AI
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    print("Warning: google-generativeai not installed. Install with: pip install google-generativeai")
    GEMINI_AVAILABLE = False

obj = JarvisAssistant()

# ================================ MEMORY ===========================================================================================================

GREETINGS = ["hello jarvis", "jarvis", "wake up jarvis", "you there jarvis", "time to work jarvis", "hey jarvis",
             "ok jarvis", "are you there"]
GREETINGS_RES = ["always there for you sir", "i am ready sir",
                 "your wish my command", "how can i help you sir?", "i am online and ready sir"]

EMAIL_DIC = {
    'myself': 'vermaxtj55@gmail.com',
    'my official email': 'vermaxtj55@gmail.com',
    'my second email': 'vermaxtj55@gmail.com',
    'my official mail': 'vermaxtj55@gmail.com',
    'my second mail': 'vermaxtj55@gmail.com'
}

CALENDAR_STRS = ["what do i have", "do i have plans", "am i busy"]

# ================================ SPEECH & SKIP CONTROL ==============================================================================================

# Глобальная переменная для управления состоянием воспроизведения
SPEAKING = threading.Event()
SPEAKING.clear() # Изначально речь не воспроизводится
SKIP_COMMAND = "skip"
CURRENT_AUDIO_THREAD = None

def speak_non_blocking(text):
    """
    Неблокирующая функция для воспроизведения речи с возможностью прерывания.
    
    ВНИМАНИЕ: Для pydub/play это *не* будет настоящим "скипом". 
    Это только отделяет процесс речи в поток, чтобы основной цикл мог работать.
    Для реального скипа нужно заменить 'play(audio)' на PyAudio с возможностью остановки потока.
    """
    global SPEAKING
    global CURRENT_AUDIO_THREAD
    
    # Если уже говорим, не начинаем новую речь (или можно добавить логику прерывания)
    if SPEAKING.is_set():
        print("Assistant is currently speaking. New speech request ignored.")
        return
    
    def actual_speak():
        global SPEAKING
        global CURRENT_AUDIO_THREAD
        SPEAKING.set()
        print(f"Speaking: {text}")
        
        try:
            tts = gTTS(text=text, lang='en')
            filename = "voice.mp3"
            tts.save(filename)
            audio = AudioSegment.from_mp3(filename)
            
            # ЭТО БЛОКИРУЮЩИЙ ВЫЗОВ, КОТОРЫЙ НЕЛЬЗЯ ОСТАНОВИТЬ pydub
            # Для немедленного скипа его нужно заменить.
            play(audio) 
            
            os.remove(filename)
        except Exception as e:
            if "file not found" not in str(e).lower(): # Игнорируем ошибку, если файл уже удален (при идеальном скипе)
                 print(f"Error in TTS: {e}")
        finally:
            SPEAKING.clear()
            CURRENT_AUDIO_THREAD = None

    CURRENT_AUDIO_THREAD = threading.Thread(target=actual_speak)
    CURRENT_AUDIO_THREAD.start()

# Замена функции mic_input для имитации проверки skip, если ассистент говорит
def mic_input_with_skip():
    """Имитация проверки skip."""
    # Если ассистент говорит, то мы можем слушать команду 'skip'.
    # В реальном коде obj.mic_input() блокирует, поэтому это не сработает
    # без серьезной переделки.
    if SPEAKING.is_set():
        # Это место, где должен быть неблокирующий ввод
        print("Listening for 'skip'...")
        # Предполагаем, что mic_input вернет "skip", если его сказать
        # В этом примере мы просто вызываем блокирующий mic_input, 
        # который будет работать, только если SPEAKING.is_set() ложно.
        pass

    command = obj.mic_input()
    
    # Если во время разговора, пользователь сказал skip, и mic_input
    # каким-то чудом это распознал, мы бы его обработали.
    if SPEAKING.is_set() and SKIP_COMMAND in command.lower():
        print(f"[{SKIP_COMMAND}] command received. Trying to interrupt (will only work with non-blocking audio engine).")
        # Тут должна быть логика остановки CURRENT_AUDIO_THREAD (невозможно с pydub)
        SPEAKING.clear()
        return SKIP_COMMAND
        
    return command

# ================================ GEMINI AI SETUP ===========================================================================================================

# ВАЖНО: Замените на ваш API ключ от Google AI Studio
GEMINI_API_KEY = "AIzaSyC9DlaqhmZWrc1h-yRc1KmI8bK3dQWx7_8" 

# ДЕФОЛТНЫЙ ПРОМПТ ДЛЯ КРАТКИХ ОТВЕТОВ (МАКСИМУМ ~100 СЛОВ)
GEMINI_SYSTEM_PROMPT = (
    "You are Jarvis, a helpful AI assistant. Your responses must be concise, direct, "
    "and professional. **Keep your answers to a maximum of 100 words** unless a detailed "
    "explanation is explicitly requested. Use contractions and maintain a slightly informal, "
    "yet respectful, tone."
)

if GEMINI_AVAILABLE and GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        # Инициализация с системным промптом
        gemini_model = genai.GenerativeModel(
            model_name='gemini-2.5-flash',
            system_instruction=GEMINI_SYSTEM_PROMPT
        )
        print("Gemini AI successfully initialized with system prompt for brevity.")
    except Exception as e:
        print(f"Error initializing Gemini: {e}")
        GEMINI_AVAILABLE = False
else:
    GEMINI_AVAILABLE = False
    print("Gemini AI not available. Please set your API key.")

# =======================================================================================================================================================


def ask_gemini(question):
    """Функция для получения ответа от Gemini AI"""
    if not GEMINI_AVAILABLE:
        return None
    
    try:
        print(f"Asking Gemini: {question}")
        response = gemini_model.generate_content(question)
        answer = response.text
        print(f"Gemini response: {answer}")
        return answer
    except Exception as e:
        print(f"Error with Gemini AI: {e}")
        return None


app_id = "WVH952A8RV"


def computational_intelligence(question):
    try:
        client = wolframalpha.Client(app_id)
        answer = client.query(question)
        answer = next(answer.results).text
        print(answer)
        return answer
    except Exception as e:
        print(f"Error in WolframAlpha: {e}")
        return None
    
def startup():
    text = "Initializing Jarvis. Starting all systems applications. Installing and checking all drivers. Caliberating and examining all the core processors. Checking the internet connection. Wait a moment sir. All drivers are up and running. All systems have been activated. Now I am online."
    hour = int(datetime.datetime.now().hour)
    if hour>=0 and hour<=12:
        text += " Good Morning."
    elif hour>12 and hour<18:
        text += " Good afternoon."
    else:
        text += " Good evening."
    c_time = obj.tell_time()
    text += f" Currently it is {c_time}. I am Jarvis. Online and ready sir. Please tell me how may I help you"
    
    speak_non_blocking(text)


class MainThread(QThread):
    def __init__(self):
        super(MainThread, self).__init__()

    def run(self):
        self.TaskExecution()

    def TaskExecution(self):
        startup()

        while True:
            # Используем измененный ввод для имитации 'skip'
            command = mic_input_with_skip().lower()
            command_handled = False  # Флаг для отслеживания обработки команды

            # Проверка на команду "skip"
            if command == SKIP_COMMAND:
                # Если здесь была распознана команда 'skip', 
                # то SPEAKING.is_set() должно было быть True в mic_input_with_skip().
                print("Skip command handled. Waiting for next instruction.")
                continue

            if command.startswith("jarvis"):
                command = command.replace("jarvis", "", 1).strip()

            print(f"Processed command: {command}")

            if re.search('date', command):
                date = obj.tell_me_date()
                print(date)
                speak_non_blocking(date)
                command_handled = True

            elif "time" in command:
                time_c = obj.tell_time()
                print(time_c)
                speak_non_blocking(f"Sir the time is {time_c}")
                command_handled = True

            elif re.search('launch', command):
                dict_app = {
                    'chrome': 'C:/Program Files/Google/Chrome/Application/chrome'
                }
                app = command.split(' ', 1)[1]
                path = dict_app.get(app)
                if path is None:
                    speak_non_blocking('Application path not found')
                    print('Application path not found')
                else:
                    speak_non_blocking('Launching: ' + app + 'for you sir!')
                    obj.launch_any_app(path_of_app=path)
                command_handled = True

            elif command in GREETINGS:
                speak_non_blocking(random.choice(GREETINGS_RES))
                command_handled = True

            elif re.search('open', command):
                domain = command.split(' ')[-1]
                open_result = obj.website_opener(domain)
                speak_non_blocking(f'Alright sir !! Opening {domain}')
                print(open_result)
                command_handled = True

            elif re.search('weather', command):
                city = command.split(' ')[-1]
                weather_res = obj.weather(city=city)
                print(weather_res)
                speak_non_blocking(weather_res)
                command_handled = True

            elif re.search('tell me about', command):
                topic = command.split(' ')[-1]
                if topic:
                    wiki_res = obj.tell_me(topic)
                    print(wiki_res)
                    speak_non_blocking(wiki_res)
                else:
                    speak_non_blocking("Sorry sir. I couldn't load your query from my database. Please try again")
                command_handled = True

            elif "buzzing" in command or "news" in command or "headlines" in command:
                news_res = obj.news()
                speak_non_blocking('Source: The Times Of India')
                speak_non_blocking('Todays Headlines are..')
                for index, articles in enumerate(news_res):
                    pprint.pprint(articles['title'])
                    speak_non_blocking(articles['title'])
                    if index == len(news_res)-2:
                        break
                speak_non_blocking('These were the top headlines, Have a nice day Sir!!..')
                command_handled = True

            elif 'search google for' in command:
                obj.search_anything_google(command)
                command_handled = True
            
            elif "play music" in command or "hit some music" in command:
                music_dir = "F://Songs//Imagine_Dragons"
                songs = os.listdir(music_dir)
                song = random.choice(songs)
                speak_non_blocking(f"Playing {song}")
                os.startfile(os.path.join(music_dir, song))
                command_handled = True

            elif 'youtube' in command:
                video = command.replace('youtube', '').strip()
                speak_non_blocking(f"Okay sir, playing {video} on youtube")
                pywhatkit.playonyt(video)
                command_handled = True

            elif "email" in command or "send email" in command:
                sender_email = config.email
                sender_password = config.password
                try:
                    speak_non_blocking("Whom do you want to email sir ?")
                    recipient = obj.mic_input()
                    receiver_email = EMAIL_DIC.get(recipient)
                    if receiver_email:
                        speak_non_blocking("What is the subject sir ?")
                        subject = obj.mic_input()
                        speak_non_blocking("What should I say?")
                        message = obj.mic_input()
                        msg = 'Subject: {}\n\n{}'.format(subject, message)
                        obj.send_mail(sender_email, sender_password, receiver_email, msg)
                        speak_non_blocking("Email has been successfully sent")
                    else:
                        speak_non_blocking("I coudn't find the requested person's email in my database. Please try again")
                except:
                    speak_non_blocking("Sorry sir. Couldn't send your mail. Please try again")
                command_handled = True

            elif "calculate" in command:
                question = command.replace("calculate", "").strip()
                answer = computational_intelligence(question)
                if answer:
                    speak_non_blocking(answer)
                    command_handled = True

            elif "what is" in command or "who is" in command:
                question = command
                answer = computational_intelligence(question)
                if answer:
                    speak_non_blocking(answer)
                    command_handled = True

            elif any(phrase in command for phrase in CALENDAR_STRS):
                speak_non_blocking("Функция календаря отключена. Настройте credentials.json для включения.")
                command_handled = True

            elif "make a note" in command or "write this down" in command or "remember this" in command:
                speak_non_blocking("What would you like me to write down?")
                note_text = obj.mic_input()
                obj.take_note(note_text)
                speak_non_blocking("I've made a note of that")
                command_handled = True

            elif "close the note" in command or "close notepad" in command:
                speak_non_blocking("Okay sir, closing notepad")
                os.system("taskkill /f /im notepad++.exe")
                command_handled = True

            elif "joke" in command:
                joke = pyjokes.get_joke()
                print(joke)
                speak_non_blocking(joke)
                command_handled = True

            elif "system" in command:
                sys_info = obj.system_info()
                print(sys_info)
                speak_non_blocking(sys_info)
                command_handled = True

            elif "where is" in command:
                place = command.split('where is ', 1)[1]
                current_loc, target_loc, distance = obj.location(place)
                city = target_loc.get('city', '')
                state = target_loc.get('state', '')
                country = target_loc.get('country', '')
                try:
                    if city:
                        res = f"{place} is in {state} state and country {country}. It is {distance} km away from your current location"
                        print(res)
                        speak_non_blocking(res)
                    else:
                        res = f"{state} is a state in {country}. It is {distance} km away from your current location"
                        print(res)
                        speak_non_blocking(res)
                except:
                    res = "Sorry sir, I couldn't get the co-ordinates of the location you requested. Please try again"
                    speak_non_blocking(res)
                command_handled = True

            elif "ip address" in command:
                ip = requests.get('https://api.ipify.org').text
                print(ip)
                speak_non_blocking(f"Your ip address is {ip}")
                command_handled = True

            elif "switch the window" in command or "switch window" in command:
                speak_non_blocking("Okay sir, Switching the window")
                pyautogui.keyDown("alt")
                pyautogui.press("tab")
                pyautogui.keyUp("alt")
                command_handled = True

            elif "where i am" in command or "current location" in command or "where am i" in command:
                try:
                    city, state, country = obj.my_location()
                    print(city, state, country)
                    speak_non_blocking(f"You are currently in {city} city which is in {state} state and country {country}")
                except Exception as e:
                    speak_non_blocking("Sorry sir, I coundn't fetch your current location. Please try again")
                command_handled = True

            elif "take screenshot" in command or "take a screenshot" in command or "capture the screen" in command:
                speak_non_blocking("By what name do you want to save the screenshot?")
                name = obj.mic_input()
                speak_non_blocking("Alright sir, taking the screenshot")
                img = pyautogui.screenshot()
                name = f"{name}.png"
                img.save(name)
                speak_non_blocking("The screenshot has been succesfully captured")
                command_handled = True

            elif "show me the screenshot" in command:
                try:
                    img = Image.open(name)
                    img.show(img)
                    speak_non_blocking("Here it is sir")
                except IOError:
                    speak_non_blocking("Sorry sir, I am unable to display the screenshot")
                command_handled = True

            elif "hide all files" in command or "hide this folder" in command:
                os.system("attrib +h /s /d")
                speak_non_blocking("Sir, all the files in this folder are now hidden")
                command_handled = True

            elif "visible" in command or "make files visible" in command:
                os.system("attrib -h /s /d")
                speak_non_blocking("Sir, all the files in this folder are now visible to everyone. I hope you are taking this decision in your own peace")
                command_handled = True

            elif "goodbye" in command or "offline" in command or "bye" in command:
                speak_non_blocking("Alright sir, going offline. It was nice working with you")
                sys.exit()

            # Если команда не была обработана, отправляем в Gemini AI
            if not command_handled and command.strip():
                print("Command not recognized, asking Gemini AI...")
                
                if GEMINI_AVAILABLE:
                    gemini_answer = ask_gemini(command)
                    if gemini_answer:
                        speak_non_blocking(gemini_answer)
                    else:
                        speak_non_blocking("Sorry sir, I couldn't process your request. Please try again.")
                else:
                    speak_non_blocking("Sorry sir, I don't have access to Gemini AI at the moment. Please try a different command.")
                
            # Конец цикла TaskExecution. Ожидание следующей команды.


startExecution = MainThread()


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.ui.pushButton.clicked.connect(self.startTask)
        self.ui.pushButton_2.clicked.connect(self.close)

    def __del__(self):
        sys.stdout = sys.__stdout__

    def startTask(self):
        self.ui.movie = QtGui.QMovie("Jarvis/utils/images/live_wallpaper.gif")
        self.ui.label.setMovie(self.ui.movie)
        self.ui.movie.start()
        self.ui.movie = QtGui.QMovie("Jarvis/utils/images/initiating.gif")
        self.ui.label_2.setMovie(self.ui.movie)
        self.ui.movie.start()
        timer = QTimer(self)
        timer.timeout.connect(self.showTime)
        timer.start(1000)
        startExecution.start()

    def showTime(self):
        current_time = QTime.currentTime()
        current_date = QDate.currentDate()
        label_time = current_time.toString('hh:mm:ss')
        label_date = current_date.toString(Qt.ISODate)
        self.ui.textBrowser.setText(label_date)
        self.ui.textBrowser_2.setText(label_time)


app = QApplication(sys.argv)
jarvis = Main()
jarvis.show()
exit(app.exec_())