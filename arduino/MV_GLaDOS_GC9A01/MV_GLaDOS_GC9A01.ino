// Provided without warranty of any kind :)

#include <Audio.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <SerialFlash.h>
#include "Adafruit_GFX.h"
#include "Adafruit_GC9A01A.h" // modified for Teensy 4.0 at 40MHz SPI
#include "Aperture.h"
#include <Adafruit_NeoPixel.h>

#define LED_PIN     11
#define PIN_LED_ENABLE 7
#define TFT_DC 9
#define TFT_CS 10
// RST must be pulled high to 3V3
#define LED_COUNT  16
#define LOGO_HEIGHT  240
#define LOGO_WIDTH   240
// GC9A01A_YELLOW renders as white
// GC9A01A_GREEN renders as yellow
// NeoPixel brightness, 0 (min) to 255 (max)
#define BRIGHTNESS 255

// Hardware SPI on Feather or other boards
Adafruit_GC9A01A tft(TFT_CS, TFT_DC);
Adafruit_NeoPixel strip(LED_COUNT, LED_PIN, NEO_GRBW + NEO_KHZ800);
AudioInputUSB            usb1;           //xy=432,414
AudioOutputI2S2           i2s1;           //xy=600,322
AudioConnection          patchCord1(usb1, 0, i2s1, 0);
AudioConnection          patchCord2(usb1, 1, i2s1, 1);

void setup() {
  pinMode(PIN_LED_ENABLE, OUTPUT); //led buffer
  digitalWrite(PIN_LED_ENABLE, HIGH);
  strip.begin();           // INITIALIZE NeoPixel strip object (REQUIRED)
  strip.show();            // Turn OFF all pixels ASAP
  strip.setBrightness(BRIGHTNESS);
  colorWipe(strip.Color(0, 0, 0, 255), 50);
  digitalWrite(PIN_LED_ENABLE, LOW);
  AudioMemory(40);
  pinMode(22, OUTPUT);
  digitalWrite(22, HIGH);
  tft.begin();
  tft.fillScreen(GC9A01A_BLACK);
  tft.setRotation(0);
  tft.setCursor(0, 116);
  tft.setTextColor(GC9A01A_YELLOW);  
  tft.setTextSize(3);
  tft.println("G.L.a.D.O.S.");
  delay(1200);
  tft.fillScreen(GC9A01A_BLACK);

 logoSpin(2);
 tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
 delay(1000);
 for (int rad; rad < 120; rad+=2){
  tft.drawCircle(119, 119, rad, GC9A01A_WHITE);
  delay(1   5);   
 }
 delay(500);
 tft.fillScreen(GC9A01A_WHITE); 
}

void loop(void) {

 // handle usb audio
        
}

void logoSpin(int numSpins){
  
  for(int ii = 0; ii < numSpins; ii++){
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture1, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80); 
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture2, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture3, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture4, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture5, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture6, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture7, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
    tft.drawBitmap(0, 0, Aperture0, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_WHITE);
    tft.drawBitmap(0, 0, Aperture8, LOGO_WIDTH, LOGO_HEIGHT, GC9A01A_BLACK);
    delay(80);
  }
  
}

void colorWipe(uint32_t color, int wait) {
  for(int i=0; i<strip.numPixels(); i++) { // For each pixel in strip...
    strip.setPixelColor(i, color);         //  Set pixel's color (in RAM)
    strip.show();                          //  Update strip to match
    delay(wait);                           //  Pause for a moment
  }
}
