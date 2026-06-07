from tkinter import *
from datetime import  *
from time import *

import paho.mqtt.client as mqtt

import datetime as dt
import os
import random
import psutil
import time

root = Tk()

#root.geometry("300x900")
#root.configure(bg="#E7E7E7")

# The callback for when the client receives a CONNACK response from the server.
def on_connect(client, userdata, flags, rc):
    print("Connected with result code "+str(rc))

    # Subscribing in on_connect() means that if we lose the connection and
    # reconnect then subscriptions will be renewed.
    client.subscribe("CORE/status_LED")
    client.publish("system_status/VFS", 'Confirmed')

# The callback for when a PUBLISH message is received from the server.
def on_message(client, userdata, msg):
	print(msg.topic+" "+str(msg.payload))
	if msg.topic=="CORE/status_LED":
		strstat = str(msg.payload)
		statusLED_Update(strstat)


client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.username_pw_set(username=os.getenv("MQTT_USER","glados"), password=os.getenv("MQTT_PASS",""))

client.connect(os.getenv("MQTT_HOST","localhost"), int(os.getenv("MQTT_PORT","1883")), 60)

myCanvas = Canvas(root, width=300, height=900, background="#E7E7E7")
myCanvas.pack(side="bottom", fill="both", expand=True)

def create_circle(x, y, r, canvas, tag): #center coordinates, radius, tag
    x0 = x - r
    y0 = y - r
    x1 = x + r
    y1 = y + r
    return canvas.create_oval(x0, y0, x1, y1, tags=tag)

def create_Eye(x, y, r, canvas): #center coordinates, radius, tag
    x0 = x - r
    y0 = y - r
    x1 = x + r
    y1 = y + r
    return canvas.create_oval(x0, y0, x1, y1, tags="eye", width=20, fill="#303030", outline="#202020")

def create_Status(x, y, r, canvas): #center coordinates, radius, tag
    x0 = x - r
    y0 = y - r
    x1 = x + r
    y1 = y + r
    return canvas.create_oval(x0, y0, x1, y1, tags="status", width=0, fill="#303030")

def statusLED_Update(status):
	#Loading - Orange
	if 'loading' in status:
		myCanvas.itemconfig("status", fill="#FF8800")	
	#Triggered - yellow
	elif 'triggered' in status:
		myCanvas.itemconfig("status", fill="#EDFF00")	
	#Listening - green
	elif 'listening' in status:
		myCanvas.itemconfig("status", fill="#6AFF00")	
	#Thinking - light blue
	elif 'thinking' in status:
		myCanvas.itemconfig("status", fill="#00FFFF")	
	#Idle - dark blue
	elif 'idle' in status:
		myCanvas.itemconfig("status", fill="#0010FF")	
	#Error - red
	elif 'error' in status:
		myCanvas.itemconfig("status", fill="#FF87FF")
	elif 'angry' in status:
		myCanvas.itemconfig("status", fill="#FF0000")
	elif 'shutdown' in status:
		myCanvas.itemconfig("status", fill="#000000")				
	else: #white
		myCanvas.itemconfig("status", fill="#FFFFFF")	

create_Eye(150, 300, 50, myCanvas)
create_Status(200,500,10, myCanvas)


client.loop_start()
root.mainloop()
	
