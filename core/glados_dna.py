#CORE Loader and System Verification
from datetime import  *
from time import *

import paho.mqtt.client as mqtt



import datetime as dt
import os
import subprocess
import random
import psutil
import time

facial_time = time.time()
facial_id = 'unknown'

from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.dirname(os.path.abspath(__file__))+'/settings.env')

FIRST_RECONNECT_DELAY = 1
RECONNECT_RATE = 2
MAX_RECONNECT_COUNT = 12
MAX_RECONNECT_DELAY = 60

# The callback for when the client receives a CONNACK response from the server.
def on_connect(client, userdata, flags, rc):
    print("Connected with result code "+str(rc))

    # Subscribing in on_connect() means that if we lose the connection and
    # reconnect then subscriptions will be renewed.
    client.subscribe("system_status/#")
    client.subscribe("GLaDOS/#")
    client.subscribe("CORE/#")
    client.publish("system_status/DNA", 'Confirmed')
    print("MQTT Connection Confirmed")

# The callback for when a PUBLISH message is received from the server.
def on_message(client, userdata, msg):
		
	if msg.topic=='GLaDOS/facial_id':
		msg.payload = msg.payload.decode("utf-8")
		if 'unknown' in str(msg.payload):
			print(msg.topic+" "+str(msg.payload))
		else:
			facial_id = str(msg.payload)
			facial_time = time.time()
			time.clock()			

def on_disconnect(client, userdata, rc):
	print("Disconnected with result code: %s", rc)
	reconnect_count, reconnect_delay = 0, FIRST_RECONNECT_DELAY
	while reconnect_count < MAX_RECONNECT_COUNT:
		print("Reconnecting in %d seconds...", reconnect_delay)
		time.sleep(reconnect_delay)

		try:
			client.reconnect()
			print("Reconnected successfully!")
			return
		except Exception as err:
		
			print("%s. Reconnect failed. Retrying...", err)
	
			reconnect_delay *= RECONNECT_RATE
			reconnect_delay = min(reconnect_delay, MAX_RECONNECT_DELAY)
			reconnect_count += 1

	print("Reconnect failed after %s attempts. Exiting...", reconnect_count)		



	client = mqtt.Client()
	client.on_connect = on_connect
	client.on_message = on_message
	client.username_pw_set(username=os.getenv("MQTT_USER","glados"), password=os.getenv("MQTT_PASS",""))
	client.connect(os.getenv("MQTT_HOST","localhost"), int(os.getenv("MQTT_PORT","1883")), 60)


	
	client.loop_start()

	while True:
		#Main Check Loop
		print("Cycle......")
		time.sleep(6)
		
	
