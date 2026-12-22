/*
  HarmonyHub Synth  -  the little keyboard that HarmonyHub listens to
  Board: Arduino Nano (ATmega328P)

  8 buttons  -> D2 .. D9   (Sa Re Ga Ma Pa Dha Ni Sa, one octave of C major)
  speaker    -> D10, through the small class-D amp board
  knobs      -> A0 octave, A1 pitch bend, A2 transpose, A3 sustain, A4 tremolo

  Buttons use the Nano's internal pull-ups, so a pressed button reads LOW.
  Only one note plays at a time: the lowest pressed button wins.
*/

#include <math.h>

const int buttonPins[] = {2,3,4,5,6,7,8,9};
const int buzzerPin = 10;

const float baseNotes[] = {
  261.63, // Sa
  293.66, // Re
  329.63, // Ga
  349.23, // Ma
  392.00, // Pa
  440.00, // Dha
  493.88, // Ni
  523.25  // Sa
};

float currentFrequency = 0;
unsigned long sustainEndTime = 0;

void setup()
{
  Serial.begin(9600);

  for(int i=0;i<8;i++)
  {
    pinMode(buttonPins[i], INPUT_PULLUP);
  }

  pinMode(buzzerPin, OUTPUT);
}

void loop()
{
  // --------------------
  // A0 = OCTAVE
  // --------------------
  int octaveValue = analogRead(A0);

  float octaveMultiplier;

  if(octaveValue < 341)
    octaveMultiplier = 0.5;
  else if(octaveValue < 682)
    octaveMultiplier = 1.0;
  else
    octaveMultiplier = 2.0;

  // --------------------
  // A1 = PITCH BEND
  // --------------------
  int bendValue = analogRead(A1);

  float bendMultiplier =
      0.90 + ((float)bendValue / 1023.0) * 0.20;

  // --------------------
  // A2 = TRANSPOSE
  // --------------------
  int transposeValue = analogRead(A2);

  int transposeSteps =
      map(transposeValue,0,1023,-3,3);

  // --------------------
  // A3 = SUSTAIN
  // --------------------
  int sustainValue = analogRead(A3);

  int sustainTime =
      map(sustainValue,0,1023,0,1500);

  // --------------------
  // A4 = TREMOLO SPEED
  // --------------------
  int tremoloValue = analogRead(A4);

  float tremoloSpeed =
      map(tremoloValue,0,1023,0,20);

  bool keyPressed = false;

  for(int i=0;i<8;i++)
  {
    if(digitalRead(buttonPins[i]) == LOW)
    {
      float frequency =
          baseNotes[i] *
          octaveMultiplier *
          bendMultiplier;

      frequency *=
          pow(1.05946, transposeSteps);

      currentFrequency = frequency;

      sustainEndTime =
          millis() + sustainTime;

      keyPressed = true;

      Serial.print("Frequency = ");
      Serial.println(frequency);

      break;
    }
  }

  bool playSound = false;

  if(keyPressed)
  {
    playSound = true;
  }
  else if(millis() < sustainEndTime)
  {
    playSound = true;
  }

  if(playSound)
  {
    if(tremoloSpeed == 0)
    {
      tone(buzzerPin,currentFrequency);
    }
    else
    {
      unsigned long phase =
          millis() / (25 + (20 - tremoloSpeed)*5);

      if(phase % 2 == 0)
      {
        tone(buzzerPin,currentFrequency);
      }
      else
      {
        noTone(buzzerPin);
      }
    }
  }
  else
  {
    noTone(buzzerPin);
  }
}
