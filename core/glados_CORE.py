#!/usr/bin/python3

from gladosTTS import *
from gladosTime import *
from gladosHA import *
from gladosSerial import *
from gladosServo import *
from pocketsphinx import LiveSpeech
import speech_recognition as sr
import datetime as dt
import os
import random
import psutil
import time
import paho.mqtt.client as mqtt
import keyboard

micmute = 1
facial_id = "unknown"
facial_time = time.time()


def on_connect(client, userdata, flags, rc):
	print("Connected with result code "+str(rc))

	# Subscribing in on_connect() means that if we lose the connection and
	# reconnect then subscriptions will be renewed.
	client.subscribe("system_status/#")
	client.subscribe("CORE/#")
	client.subscribe("GLaDOS/#")
	
	client.publish("system_status/CORE", 'confirmed')
#	client.publish("GLaDOS/facial_id", facial_id)
	
	#client.publish("CORE/status_LED", 'loading')
	
# The callback for when a PUBLISH message is received from the server.
def on_message(client, userdata, msg):

	

	if msg.topic=="CORE/status_ID":
		print(msg.topic+" "+str(msg.payload))
		strstat = str(msg.payload)
		statusLED_Update(strstat)
	elif msg.topic=="CORE/TRIGGER":
		if 'true' in str(msg.payload):
			client.publish("CORE/TRIGGER", 'false')
			manual_Trigger()
			
	elif msg.topic =='CORE/COMMAND':
		msg.payload = msg.payload.decode("utf-8")
		process_command(str(msg.payload))
	elif msg.topic=='GLaDOS/facial_id':
		print(msg.topic+" "+str(msg.payload))
		msg.payload = msg.payload.decode("utf-8")
		facial_id = str(msg.payload)

		

def speakP(msg):
#	client.publish("CORE/status_LED", 'triggered')
	client.publish("GLaDOS/RESPONSE", msg)
	speak(msg)
#	client.publish("CORE/status_LED", 'idle')
			
client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message

# MQTT credentials and broker address loaded from settings.env
# Add MQTT_USER, MQTT_PASS, and MQTT_HOST to your settings.env
load_dotenv(dotenv_path=os.path.dirname(os.path.abspath(__file__))+'/settings.env')
mqtt_user = os.getenv("MQTT_USER", "glados")
mqtt_pass = os.getenv("MQTT_PASS", "")
mqtt_host = os.getenv("MQTT_HOST", "localhost")
mqtt_port = int(os.getenv("MQTT_PORT", "1883"))

client.username_pw_set(username=mqtt_user, password=mqtt_pass)
client.connect(mqtt_host, mqtt_port, 60)

#client.publish("CORE/status_LED", 'loading')
time.sleep(1.0)

# Start notify API in a subprocess
print('Starting API')
NotifyApi = "python3 "+os.path.dirname(os.path.abspath(__file__))+"/gladosNotifyAPI.py"
subprocess.Popen([NotifyApi], shell=True)
print('API Running')
client.publish("system_status/API", 'confirmed')

# Start FLASK CAM in a subprocess
print('Starting FLASK CAM')
flaskCAM = "python3 "+os.path.dirname(os.path.abspath(__file__))+"/glados_CAM_server.py"
subprocess.Popen([flaskCAM], shell=True)
print('FLACK CAM Running')
client.publish("system_status/CAM", 'confirmed')


# Show regular eye-texture, this stops the initial loading animation
setEyeAnimation("idle")
print('Eye Ani Idle')
client.publish("GLaDOS/ESP-FACIAL/receive", '0')

eye_position_default()
time.sleep(1.0)

# Let user know the script is running
#playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/GLaDOS_chellgladoswakeup01.wav')
#client.publish("CORE/status_LED", 'triggered')
speakP("oh, its you")
#client.publish("CORE/status_LED", 'idle')
time.sleep(0.25)
#speak("it's been a long time")
#time.sleep(0.5)
#speak("how have you been")

eye_position_default()


def manual_Trigger():
	try:
		# Listen for command
		command = take_command()
		# Execute command
		process_command(command)
	except Exception as e:
		# Something failed
		setEyeAnimation("angry")
		client.publish("GLaDOS/ESP-FACIAL/receive", '2')
		print(e)
		speakP("Well that failed, you really need to write better code")
		setEyeAnimation("idle")
		client.publish("GLaDOS/ESP-FACIAL/receive", '0')

# Reload Python script after doing changes to it
def restart_program():
    try:
        p = psutil.Process(os.getpid())
        for handler in p.get_open_files() + p.connections():
            os.close(handler.fd)
    except Exception as e:
        print(e)

    python = sys.executable
    os.execl(python, python, *sys.argv)

# Say something snappy and listen for the command
def take_command():

	# Feedback to user that GLaDOS is listening
	print('listening...')
	
	playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/GLaDOS-detect-pass-'+str(randint(1, 20))+'.wav')

	listener = sr.Recognizer()
	
	# Record audio from the mic array
	with sr.Microphone() as source:

		# Collect ambient noise for filtering

		listener.adjust_for_ambient_noise(source, duration=1.0)
		print("Speak... ")
		setEyeAnimation("idle-green")
		client.publish("GLaDOS/ESP-FACIAL/receive", '5')

		try:
			# Record
			print("Record....")
#			client.publish("CORE/status_LED", 'listening')
			voice = listener.listen(source, timeout=3)

			print("Got it...")
			setEyeAnimation("idle")
			client.publish("GLaDOS/ESP-FACIAL/receive", '0')
#			client.publish("CORE/status_LED", 'idle')

			# Speech to text
			command = listener.recognize_google(voice)
			command = command.lower()

			print("I heard: "+command)

			# Save input as file as later training data
			#timestamp = str(int(dt.datetime.now().timestamp()))
			#with open("/home/nerdaxic/GLaDOS/collectedSpeech/" + timestamp+" "+command+".wav", "wb") as f:
			#	f.write(voice.get_wav_data(convert_rate=16000))

			# Remove possible trigger word from input
			if os.getenv('TRIGGERWORD') in command:
				command = command.replace(os.getenv('TRIGGERWORD'), '')

			return command
			#print(command)

		# No speech was heard
		except sr.WaitTimeoutError as e:
			print("Timeout; {0}".format(e))
		
		# STT API failed to process audio
		except sr.UnknownValueError:
			print("Google Speech Recognition could not parse audio")
			speakP("My speech recognition core could not understand audio")

			#timestamp = str(int(dt.datetime.now().timestamp()))
			#with open("/home/nerdaxic/GLaDOS/collectedSpeech/" + timestamp+" fail.wav", "wb") as f:
			#	f.write(voice.get_wav_data(convert_rate=8000))

		# Connection to STT API failed
		except sr.RequestError as e:
			print("Could not request results from Google Speech Recognition service; {0}".format(e))
			setEyeAnimation("angry")
			client.publish("GLaDOS/ESP-FACIAL/receive", '2')
			playFile(os.path.dirname(os.path.abspath(__file__))+"/audio/GLaDOS-sr-error.wav")

# Process the command
def process_command(command):

#	client.publish("CORE/status_LED", 'thinking')
	if 'cancel' in command:
		playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/GLaDOS-cancel-'+str(randint(1, 4))+'.wav')
		failList = open("cancelledActivations.txt", "a")
		failList.write('\n'+str(os.getenv('TRIGGERWORD'))+" "+str(os.getenv('TRIGGERWORD_TRESHOLD')));
		failList.close()

	elif 'time to work' in command:
		runHaScript("Work_Time")
		print("Tried Work-Time")
		
	elif 'timer' in command:
		startTimer(command)
		speakP("Sure.")
	elif 'time' in command:
		readTime()

	elif ('should my ' in command or 
		'should I ' in command or
		'should the ' in command or
		'shoot the ' in command):
		playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/magic-8-ball/'+random.choice(os.listdir(os.path.dirname(os.path.abspath(__file__))+"/audio/magic-8-ball")))

	elif 'joke' in command:
		playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/jokes/GLaDOS-joke-'+str(randint(1, 14))+'.wav')

	elif 'weather' in command:
		if 'today' in command:
			sayforecastfromHA(0)
		elif 'current' in command:
			sayCurrentWeatherfromHA()
		elif 'right now' in command:
			sayCurrentWeatherfromHA()
		else:
			sayforecastfromHA(getDayIndex(command))
			print("final weather if")
			speakP("Cloudy and cold")
			speakP("Dumbass.")

		if randint(1, 10) == 1:
			speakP("You don't even care.")
			speakP("Do you?")

	##### LIGHTING CONTROL ###########################

#	elif 'daylight' in command:
#		activateScene("scene.daylight")
#		speakP("I can simulate daylight at all hours and add adrenal vapor to your oxygen supply.")

#	elif 'studio light' in command:
#		activateScene("scene.studio_lights")
#		speakP("Are you trying to impress me")

#	elif 'night light' in command:
#		activateScene("scene.night_light")
#		speakP("Hello darkness my old friend.")
		
#	elif 'turn down the lights' in command:
#		activateScene("scene.night_light")
#		speakP("There")

#	elif 'evening light' in command:
##		speakP("Almost time for you to be detained in the relaxation vault.")

#	elif 'turn off all lights' in command:
#		lightSwitch("light.all_lights", "off")
#		speakP("This is the situation why I was built with excellent night vision.")


	##### DEVICE CONTROL ##########################
#	elif 'cinema' in command:
#		if 'turn on' in command:
#			runHaScript("kaynnista_kotiteatteri")
#			speakP("Okay. It will take a moment for all the devices to start")
#		if 'turn off' in command:
#			runHaScript("turn_off_home_cinema")
#			speakP("Sure.")


	##### SENSOR OUTPUT ###########################

	
	##### PLEASANTRIES ###########################
	elif 'how are you' in command:
		speakP("I'm still a bit mad about being unplugged not a long time ago.")
		speakP("you murderer")

	elif 'can you hear me' in command:
		speakP("Yes, I can hear you loud and clear")

	elif 'good morning' in command:
		if 6 <= dt.datetime.now().hour <= 12:
			speakP("great, I have to spend another day with you")
		elif 0 <= dt.datetime.now().hour <= 4:
			speakP("do you even know, what the word morning means")
		else:
			speakP("well it ain't exactly morning now is it")

	##### Utilities#########################

	# Used to calibrate ALSAMIX EQ 
	elif 'play pink noise' in command:
		speakP("I shall sing you the song of my people.")
		playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/pinknoise.wav')

	# TODO: Reboot, Turn off
	elif 'shutdown' in command:
		speakP("I remember the last time you tried to murdered me")
		#speak("You will go through all the trouble of waking me up again")
		#speak("You really love to test")
		from subprocess import call
		call("sudo /sbin/shutdown -h now", shell=True)

	elif 'restart' in command or 'reload' in command:
		speakP("Cake and grief counseling will be available at the conclusion of the test.")
		restart_program()

	
	##### FAILED ###########################

	else:
		setEyeAnimation("angry")
		print("Command not recognized")
		playFile(os.path.dirname(os.path.abspath(__file__))+'/audio/GLaDOS-rec-fail-'+str(randint(1, 6))+'.wav')

		failList = open("failedCommands.txt", "a")
		failList.write('\n'+command);
		failList.close()

	
	print("Waiting for trigger...")
	eye_position_default()
	setEyeAnimation("idle")

# Local keyword detection loop
speech = LiveSpeech(lm=False, keyphrase=os.getenv('TRIGGERWORD'), kws_threshold=1e-20)

print("tock")
client.loop_start()
print("tick")

try:
	while True:
	
		for phrase in speech:
		
			try:
				# Listen for command
				command = take_command()
				# Execute command
				process_command(command)
			except Exception as e:
				# Something failed
				setEyeAnimation("angry")
				client.publish("GLaDOS/ESP-FACIAL/receive", '2')
				print(e)
				speakP("Well that failed, you really need to write better code")
				setEyeAnimation("idle")
				client.publish("GLaDOS/ESP-FACIAL/receive", '0')
except KeyboardInterrupt:
	pass

	
