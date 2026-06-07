import paho.mqtt.client as mqtt
from tkinter import *
from datetime import  *
from time import *

root = Tk() #Draws the window

rectangleId = None
   
def whiteRectangle():
    global rectangleId
    LEDCanvas.itemconfigure(rectangleId,fill="white")
    print ('white should be on now')

def redRectangle():
    global rectangleId
    print ('red should be on now')
    rectangleId = LEDCanvas.create_rectangle(20, 20, 80, 80, width=0, fill='red')
    #sleep(2)
    root.after(2000,whiteRectangle)
    print ('red should have been on now')
    
# The callback for when the client receives a CONNACK response from the server.
def on_connect(client, userdata, flags, rc):
    print("Connected with result code "+str(rc))

    # Subscribing in on_connect() means that if we lose the connection and
    # reconnect then subscriptions will be renewed.
    client.subscribe("vDisp")

# The callback for when a PUBLISH message is received from the server.
def on_message(client, userdata, msg):
    print(msg.topic+" "+str(msg.payload))
    redRectangle()

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.username_pw_set(username=os.getenv("MQTT_USER","glados"), password=os.getenv("MQTT_PASS",""))

client.connect(os.getenv("MQTT_HOST","localhost"), int(os.getenv("MQTT_PORT","1883")), 60)

# These next lines define size, position and title of tkinter window
root.geometry('350x550+20+100') # width x height + xpos + ypos
root.title("Change Colours")

#Frame and its contents
mainFrame = Frame(root, width=200, height = 200)
mainFrame.grid(row=0, column=0, padx=10, pady=2)

LEDCanvas = Canvas(mainFrame, width=200, height=100, bg='gray85')
LEDCanvas.grid(row=0, column=0, padx=10, pady=2)

btnFrame = Frame(mainFrame, width=200, height = 200)
btnFrame.grid(row=1, column=0, padx=10, pady=2)

#resultlog = Text(mainFrame, width = 40, height = 24, takefocus=0)
#resultlog.grid(row=3, column=0, padx=10, pady=0)

testBtn = Button(btnFrame, text="Test", command=redRectangle)
testBtn.grid(row=0, column=1, padx=10, pady=2)

# Blocking call that processes network traffic, dispatches callbacks and
# handles reconnecting.
# Other loop*() functions are available that give a threaded interface and a
# manual interface.

client.loop_start()
root.mainloop()